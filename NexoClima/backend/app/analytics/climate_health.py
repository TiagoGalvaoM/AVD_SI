"""
Análise Clima × Doenças (Recife): dengue, chikungunya, zika e leptospirose.

Responde três perguntas, por doença:

1. **Como chuva e casos se relacionam no tempo?**
   Perfil de defasagem: Spearman entre a chuva acumulada (janela por doença) e
   os casos k semanas depois, na série bruta e na dessazonalizada (anomalias
   em relação à mediana da mesma semana do ano).

2. **Chuva e temperatura ajudam a antecipar casos?**
   Quatro variantes de regressão ridge em log(casos+1), avaliadas na mesma
   validação temporal (rolling origin, 2022→hoje): base, +chuva, +temperatura,
   +chuva+temperatura. Só entra na projeção a variante que reduzir o erro médio
   (MAE) da base em mais de 1%; entre as que passam, a de menor erro.

   Dois modos de modelo, conforme a disponibilidade dos dados:
   - *autorregressivo* (arboviroses, InfoDengue semanal quase em tempo real):
     casos recentes + sazonalidade (+ clima), um modelo por horizonte h = 1…8.
   - *dirigido pelo clima* (leptospirose, SINAN com ~2 meses de atraso):
     sazonalidade (+ chuva das semanas t, t-1, t-2 e temperatura recente),
     sem casos recentes — assim o modelo estima as notificações esperadas das
     semanas que o SINAN ainda não publicou e das próximas, só a partir do clima.

3. **Qual o risco nas próximas semanas, conforme a chuva que vier?**
   Projeção com intervalos empíricos (erros da validação), comparada ao canal
   endêmico (quartis históricos da mesma semana). Cenários de chuva: previsão
   Open-Meteo para os dias conhecidos + quantis climatológicos (seco / normal /
   chuvoso) para o restante.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

HORIZONS = range(1, 9)
TRANSMISSION_MONTHS = (2, 3, 4, 5, 6)  # fev–jun: fase de crescimento das arboviroses em Recife
PAST_RAIN_WEEKS = 10
TEMP_WEEKS = 8  # temperatura média das 8 semanas anteriores (ciclo do vetor + incubação extrínseca)
RIDGE_LAMBDA = 5.0
BACKTEST_START = "2022-01-01"
ENDEMIC_YEARS = 7  # anos anteriores usados no canal endêmico
SCENARIO_QUANTILES = {"seco": 0.2, "normal": 0.5, "chuvoso": 0.8}
MIN_IMPROVEMENT_PCT = 1.0
VARIANTS = ("base", "rain", "temp", "both")

_CACHE: dict[str, tuple[float, dict]] = {}
CACHE_TTL_SECONDS = 1800


@dataclass(frozen=True)
class DiseaseSpec:
    key: str
    label: str
    source: str
    codes: dict  # coluna -> código do indicador
    cases_label: str
    mode: str  # 'autoregressive' | 'climate_driven'
    season_months: tuple | None  # meses em que a chuva entra no modelo (None = ano todo)
    past_rain_weeks: int
    lag_window: int
    max_lag: int
    incomplete_weeks: int  # semanas finais descartadas (atraso de notificação)
    risk_window: int  # semanas somadas para classificar o risco (contagens pequenas → 4)
    stale_days: int
    source_note: dict


def _arbo(key: str, label: str, prefix: str) -> DiseaseSpec:
    return DiseaseSpec(
        key=key,
        label=label,
        source="infodengue",
        codes={
            "cases": f"{prefix}_casos_est",
            "cases_lo": f"{prefix}_casos_est_min",
            "cases_hi": f"{prefix}_casos_est_max",
            "notified": f"{prefix}_casos",
            "alert": f"{prefix}_nivel_alerta",
        },
        cases_label="Casos estimados (InfoDengue)",
        mode="autoregressive",
        season_months=TRANSMISSION_MONTHS,
        past_rain_weeks=PAST_RAIN_WEEKS,
        lag_window=4,
        max_lag=16,
        incomplete_weeks=0,
        risk_window=1,
        stale_days=60,
        source_note={"name": "InfoDengue (Fiocruz/FGV)", "field": "casos_est (nowcasting)", "url": "https://info.dengue.mat.br"},
    )


SPECS: dict[str, DiseaseSpec] = {
    "dengue": _arbo("dengue", "Dengue", "dengue"),
    "chikungunya": _arbo("chikungunya", "Chikungunya", "chik"),
    "zika": _arbo("zika", "Zika", "zika"),
    "leptospirose": DiseaseSpec(
        key="leptospirose",
        label="Leptospirose",
        source="sinan_datasus",
        codes={
            "cases": "lepto_notificados",
            "confirmed": "lepto_confirmados",
            "flood": "lepto_enchente",
            "deaths": "lepto_obitos",
        },
        cases_label="Notificações (SINAN)",
        mode="climate_driven",
        season_months=None,
        past_rain_weeks=3,
        lag_window=1,
        max_lag=8,
        incomplete_weeks=4,
        risk_window=4,
        stale_days=400,
        source_note={
            "name": "SINAN / DATASUS",
            "field": "notificações por SE de início dos sintomas (residentes)",
            "url": "https://datasus.saude.gov.br/transferencia-de-arquivos/",
        },
    ),
}
DISEASE_LABEL = {k: s.label for k, s in SPECS.items()}
DENGUE = SPECS["dengue"]


# --------------------------------------------------------------------------- #
# Carga de dados
# --------------------------------------------------------------------------- #
def week_start(ts: pd.Series | pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Domingo que inicia a semana epidemiológica de cada data."""
    idx = pd.DatetimeIndex(ts)
    return (idx - pd.to_timedelta((idx.weekday + 1) % 7, unit="D")).normalize()


async def _query(db: AsyncSession, sql: str, **params) -> pd.DataFrame:
    result = await db.execute(text(sql), params)
    df = pd.DataFrame(result.fetchall(), columns=list(result.keys()))
    if not df.empty:
        df["t"] = pd.to_datetime(df["t"], utc=True).dt.tz_localize(None)
        df["v"] = df["v"].astype(float)
    return df


async def load_daily_climate(db: AsyncSession) -> pd.DataFrame:
    """Clima diário ERA5: rain_daily, temp_mean_daily, temp_max_daily, humidity_mean_daily."""
    clim = await _query(
        db,
        """
        SELECT i.code AS code, m.reference_time AS t, m.value AS v
        FROM measurements m
        JOIN indicators i ON i.id = m.indicator_id
        JOIN data_sources s ON s.id = m.source_id
        WHERE s.name = 'open_meteo_archive'
        """,
    )
    if clim.empty:
        return pd.DataFrame()
    return clim.pivot_table(index="t", columns="code", values="v")


async def load_cases(db: AsyncSession, spec: DiseaseSpec) -> pd.DataFrame:
    epi = await _query(
        db,
        """
        SELECT i.code AS code, m.reference_time AS t, m.value AS v
        FROM measurements m
        JOIN indicators i ON i.id = m.indicator_id
        JOIN data_sources s ON s.id = m.source_id
        WHERE s.name = :source AND i.code = ANY(:codes)
        """,
        source=spec.source,
        codes=list(spec.codes.values()),
    )
    if epi.empty:
        return pd.DataFrame()
    names = {code: col for col, code in spec.codes.items()}
    w = epi.pivot_table(index="t", columns="code", values="v").rename(columns=names)
    w.index = week_start(w.index)
    w = w.groupby(level=0).last()
    for col in ("cases", "cases_lo", "cases_hi", "notified", "alert", "confirmed", "flood", "deaths"):
        if col not in w:
            w[col] = np.nan
    if spec.incomplete_weeks:
        last = w["cases"].last_valid_index()
        w = w[w.index <= last - pd.Timedelta(weeks=spec.incomplete_weeks)]
    return w


async def load_forecast_rain(db: AsyncSession, after: pd.Timestamp) -> pd.Series:
    """Previsão horária Open-Meteo (mm/h) → soma diária no fuso de Recife."""
    fc = await _query(
        db,
        """
        SELECT m.reference_time AS t, m.value AS v
        FROM measurements m
        JOIN indicators i ON i.id = m.indicator_id
        JOIN data_sources s ON s.id = m.source_id
        WHERE s.name = 'open_meteo' AND i.code = 'precipitation'
          AND m.measurement_type = 'forecast'
          AND m.reference_time >= now() - interval '2 days'
        """,
    )
    if fc.empty:
        return pd.Series(dtype=float)
    local = fc.set_index("t")["v"].tz_localize("UTC").tz_convert("America/Recife")
    out = local.groupby(local.index.date).sum()
    out.index = pd.to_datetime(out.index)
    return out[out.index > after]


def weekly_climate(daily: pd.DataFrame) -> pd.DataFrame:
    rain = daily["rain_daily"].dropna()
    wk_r = week_start(rain.index)
    wk = week_start(daily.index)
    out = pd.DataFrame(
        {
            "rain": rain.groupby(wk_r).sum(),
            "rain_days": rain.groupby(wk_r).count(),
            "rain_max": rain.groupby(wk_r).max(),
            "heavy_days": (rain >= 20).groupby(wk_r).sum(),
            "temp": daily["temp_mean_daily"].groupby(wk).mean(),
        }
    )
    for code, col in (("temp_max_daily", "temp_max"), ("humidity_mean_daily", "humidity")):
        if code in daily:
            out[col] = daily[code].groupby(wk).mean()
    # Semana incompleta de chuva observada não entra como total semanal
    out.loc[out["rain_days"] < 7, ["rain", "rain_max", "heavy_days"]] = np.nan
    return out.drop(columns="rain_days")


async def load_weekly(db: AsyncSession, spec: DiseaseSpec) -> tuple[pd.DataFrame, pd.Series, pd.Timestamp]:
    """
    Retorna:
      weekly: DataFrame semanal (índice = início da SE) com casos e clima
      daily_rain: chuva diária (observada + prevista), para os cenários
      last_obs: último dia de chuva observada
    """
    cases = await load_cases(db, spec)
    daily = await load_daily_climate(db)
    if cases.empty or daily.empty:
        raise ValueError("Sem dados históricos. Execute os scripts de carga (backfill/SINAN).")
    observed_rain = daily["rain_daily"].dropna()
    last_obs = observed_rain.index.max()
    forecast = await load_forecast_rain(db, last_obs)
    daily_rain = pd.concat([observed_rain, forecast]).sort_index()

    weekly = cases.join(weekly_climate(daily), how="outer").sort_index()
    weekly = weekly[weekly.index >= cases.index.min()]
    weekly["woy"] = _woy(weekly.index)
    return weekly, daily_rain, last_obs


def _woy(idx: pd.DatetimeIndex) -> np.ndarray:
    """Semana do ano 1..53 (aproximação suficiente para sazonalidade)."""
    return np.minimum((idx.dayofyear.values - 1) // 7 + 1, 53)


def _seasonal_anomaly(series: pd.Series, woy: np.ndarray) -> pd.Series:
    return series - series.groupby(woy).transform("median")


# --------------------------------------------------------------------------- #
# 1. Perfil de defasagem e sazonalidade
# --------------------------------------------------------------------------- #
def lag_profile(weekly: pd.DataFrame, max_lag: int = 16, window: int = 4) -> list[dict]:
    df = weekly.dropna(subset=["cases"])
    rain_acc = weekly["rain"].rolling(window).sum()
    y = np.log1p(weekly["cases"])
    y_anom = _seasonal_anomaly(y, weekly["woy"].values)
    r_anom = _seasonal_anomaly(np.log1p(rain_acc), weekly["woy"].values)

    out = []
    for lag in range(max_lag + 1):
        pair = pd.concat([rain_acc.shift(lag), y], axis=1).loc[df.index].dropna()
        pair_a = pd.concat([r_anom.shift(lag), y_anom], axis=1).loc[df.index].dropna()
        rho, p = spearmanr(pair.iloc[:, 0], pair.iloc[:, 1])
        rho_a, p_a = spearmanr(pair_a.iloc[:, 0], pair_a.iloc[:, 1])
        out.append(
            {
                "lag_weeks": lag,
                "rho": round(float(rho), 3),
                "p_value": float(p),
                "rho_adjusted": round(float(rho_a), 3),
                "p_value_adjusted": float(p_a),
                "n": int(len(pair)),
            }
        )
    return out


def seasonal_profile(weekly: pd.DataFrame) -> list[dict]:
    """Mediana e quartis por semana do ano: casos e chuva, mais o último ano com casos."""
    this_year = weekly.dropna(subset=["cases"]).index.max().year
    hist = weekly[weekly.index.year < this_year]
    cur = weekly[weekly.index.year == this_year]
    prev = weekly[weekly.index.year == this_year - 1]
    g = hist.groupby("woy")
    out = []
    for w in range(1, 53):
        if w not in g.groups:
            continue
        grp = g.get_group(w)
        c = cur[cur["woy"] == w]
        pv = prev[prev["woy"] == w]
        out.append(
            {
                "week": w,
                "cases_p25": _r(grp["cases"].quantile(0.25)),
                "cases_median": _r(grp["cases"].median()),
                "cases_p75": _r(grp["cases"].quantile(0.75)),
                "rain_median": _r(grp["rain"].median()),
                "rain_p25": _r(grp["rain"].quantile(0.25)),
                "rain_p75": _r(grp["rain"].quantile(0.75)),
                "temp_median": _r(grp["temp"].median(), 2),
                "cases_current": _r(c["cases"].iloc[0]) if len(c) else None,
                "rain_current": _r(c["rain"].iloc[0]) if len(c) else None,
                "temp_current": _r(c["temp"].iloc[0], 2) if len(c) else None,
                "cases_previous": _r(pv["cases"].iloc[0]) if len(pv) else None,
            }
        )
    return out


def endemic_thresholds(weekly: pd.DataFrame, window: int = 1) -> pd.DataFrame:
    """Canal endêmico por semana do ano (quartis dos últimos ENDEMIC_YEARS anos completos).
    Com window > 1, os quartis são da soma móvel de `window` semanas terminando na semana."""
    last_year = weekly.dropna(subset=["cases"]).index.max().year
    w = weekly.copy()
    if window > 1:
        w["cases"] = w["cases"].rolling(window).sum()
    hist = w[(w.index.year < last_year) & (w.index.year >= last_year - ENDEMIC_YEARS)]
    g = hist.groupby("woy")["cases"]
    return pd.DataFrame({"q1": g.quantile(0.25), "q2": g.median(), "q3": g.quantile(0.75)})


def classify(value: float, thr: pd.Series | None) -> str:
    if thr is None or np.isnan(value):
        return "indefinido"
    if value <= thr.q1:
        return "baixo"
    if value <= thr.q2:
        return "esperado"
    if value <= thr.q3:
        return "alerta"
    return "epidemia"


# --------------------------------------------------------------------------- #
# 2. Modelos
# --------------------------------------------------------------------------- #
@dataclass
class Ridge:
    mu: np.ndarray
    sd: np.ndarray
    beta: np.ndarray
    cols: list[str]

    @classmethod
    def fit(cls, X: pd.DataFrame, y: pd.Series, lam: float = RIDGE_LAMBDA) -> "Ridge":
        A = X.values.astype(float)
        mu, sd = A.mean(0), A.std(0) + 1e-9
        Z = np.c_[np.ones(len(A)), (A - mu) / sd]
        P = lam * np.eye(Z.shape[1])
        P[0, 0] = 0.0
        beta = np.linalg.solve(Z.T @ Z + P, Z.T @ y.values.astype(float))
        return cls(mu, sd, beta, list(X.columns))

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        A = X[self.cols].values.astype(float)
        return np.c_[np.ones(len(A)), (A - self.mu) / self.sd] @ self.beta


def _season_mask(index: pd.DatetimeIndex, spec: DiseaseSpec) -> np.ndarray:
    if spec.season_months is None:
        return np.ones(len(index))
    return np.isin(index.month, spec.season_months).astype(float)


def _harmonics(woy: np.ndarray, shift: int = 0) -> dict:
    phase = 2 * np.pi * (woy + shift) / 52.18
    return {"s1": np.sin(phase), "c1": np.cos(phase), "s2": np.sin(2 * phase), "c2": np.cos(2 * phase)}


def temp_feature(weekly: pd.DataFrame) -> pd.Series:
    """Anomalia (°C) da temperatura média das TEMP_WEEKS semanas até t, frente à mesma época."""
    t = weekly["temp"].rolling(TEMP_WEEKS, min_periods=TEMP_WEEKS - 2).mean()
    return _seasonal_anomaly(t, weekly["woy"].values)


def rain_features(
    weekly: pd.DataFrame, h: int, future_rain: pd.Series | None = None, spec: DiseaseSpec = DENGUE
) -> pd.DataFrame:
    """
    (modo autorregressivo) Anomalias (log) da chuva passada e da futura (h semanas),
    multiplicadas pelo indicador do período de transmissão na semana de origem.
    `future_rain` permite substituir a chuva futura (cenários).
    """
    woy = weekly["woy"].values
    past = np.log1p(weekly["rain"].rolling(spec.past_rain_weeks).sum())
    fut = np.log1p(weekly["rain"].rolling(h).sum().shift(-h))
    clim_past = past.groupby(woy).transform("median")
    clim_fut = fut.groupby(woy).transform("median")
    if future_rain is not None:
        fut = np.log1p(future_rain.reindex(weekly.index))
    in_season = _season_mask(weekly.index, spec)
    return pd.DataFrame(
        {"rain_past": (past - clim_past) * in_season, "rain_future": (fut - clim_fut) * in_season},
        index=weekly.index,
    )


def base_features(weekly: pd.DataFrame, h: int) -> pd.DataFrame:
    y = np.log1p(weekly["cases"])
    return pd.DataFrame(
        {"y0": y, "y1": y.shift(1), "y2": y.shift(2), "y4": y.shift(4), **_harmonics(weekly["woy"].values, h)},
        index=weekly.index,
    )


def _variant(with_rain: bool | str) -> str:
    if isinstance(with_rain, str):
        return with_rain
    return "rain" if with_rain else "base"


def design(weekly: pd.DataFrame, h: int, with_rain: bool | str, spec: DiseaseSpec = DENGUE) -> pd.DataFrame:
    """Matriz do modo autorregressivo. `with_rain` aceita bool (legado) ou variante."""
    v = _variant(with_rain)
    X = base_features(weekly, h)
    if v in ("rain", "both"):
        X = X.join(rain_features(weekly, h, spec=spec))
    if v in ("temp", "both"):
        X["temp_past"] = temp_feature(weekly)
    X["target"] = np.log1p(weekly["cases"]).shift(-h)
    return X


def climate_design(weekly: pd.DataFrame, variant: str) -> pd.DataFrame:
    """Matriz do modo dirigido pelo clima: casos da semana t ~ sazonalidade + clima recente."""
    woy = weekly["woy"].values
    X = pd.DataFrame(_harmonics(woy), index=weekly.index)
    if variant in ("rain", "both"):
        r = _seasonal_anomaly(np.log1p(weekly["rain"]), woy)
        for k in range(3):
            X[f"rain_{k}"] = r.shift(k)
    if variant in ("temp", "both"):
        X["temp_past"] = temp_feature(weekly).shift(1)
    X["target"] = np.log1p(weekly["cases"])
    return X


def _design_for(weekly, spec, variant, h):
    return design(weekly, h, variant, spec) if spec.mode == "autoregressive" else climate_design(weekly, variant)


def backtest(weekly: pd.DataFrame, h: int, with_rain: bool | str, spec: DiseaseSpec = DENGUE) -> dict:
    """
    Validação temporal: para cada origem t ≥ BACKTEST_START, treina só com o passado.
    No modo dirigido pelo clima, o treino exclui as últimas 8 semanas (atraso do SINAN).
    """
    v = _variant(with_rain)
    D = _design_for(weekly, spec, v, h).dropna()
    feats = [c for c in D.columns if c != "target"]
    gap = 7 * int(h) if spec.mode == "autoregressive" else 7 * 8
    test_idx = D.index[D.index >= BACKTEST_START]
    preds, actual, log_resid = [], [], []
    for t in test_idx:
        train = D[D.index <= t - np.timedelta64(gap, "D")]
        m = Ridge.fit(train[feats], train["target"])
        p = m.predict(D.loc[[t], feats])[0]
        preds.append(np.expm1(p))
        actual.append(np.expm1(D.at[t, "target"]))
        log_resid.append(D.at[t, "target"] - p)
    preds, actual = np.array(preds), np.array(actual)
    return {"mae": float(np.mean(np.abs(preds - actual))), "log_resid": np.array(log_resid), "n": len(test_idx)}


def persistence_mae(weekly: pd.DataFrame, h: int) -> float:
    y = weekly["cases"]
    e = (y.shift(-h) - y).abs()
    return float(e[e.index >= BACKTEST_START].mean())


def climatology_mae(weekly: pd.DataFrame) -> float:
    """Referência ingênua do modo clima: mediana da mesma semana nos anos anteriores."""
    y = weekly["cases"].dropna()
    errs = []
    for t, v in y[y.index >= BACKTEST_START].items():
        past = y[(y.index.year < t.year)]
        same = past[_woy(past.index) == _woy(pd.DatetimeIndex([t]))[0]]
        if len(same):
            errs.append(abs(v - same.median()))
    return float(np.mean(errs)) if errs else float("nan")


def choose_variant(mae: dict[str, float]) -> tuple[str, dict[str, float]]:
    """Melhora (%) de cada variante sobre a base; escolhe a menor MAE entre as que ganham >1%."""
    imp = {v: (mae["base"] - mae[v]) / mae["base"] * 100 for v in VARIANTS}
    ok = [v for v in VARIANTS if v != "base" and imp[v] > MIN_IMPROVEMENT_PCT]
    return (min(ok, key=lambda v: mae[v]) if ok else "base"), imp


# --------------------------------------------------------------------------- #
# 3. Projeção e cenários
# --------------------------------------------------------------------------- #
def rain_week_scenarios(
    daily_rain: pd.Series, last_obs: pd.Timestamp, weeks: list[pd.Timestamp]
) -> tuple[dict[str, dict[pd.Timestamp, float]], list[dict]]:
    """
    Chuva de cada semana, por cenário. Dias observados ou previstos entram como
    conhecidos; os demais recebem o quantil climatológico da mesma época do ano.
    """
    hist = daily_rain[daily_rain.index <= last_obs]
    doy = hist.index.dayofyear
    totals = {s: {} for s in SCENARIO_QUANTILES}
    info = []
    for ws in weeks:
        days = pd.date_range(ws, ws + pd.Timedelta(days=6), freq="D")
        known = daily_rain.reindex(days).dropna()
        observed = known[known.index <= last_obs]
        unknown = 7 - len(known)
        center = ws + pd.Timedelta(days=3)
        dist = np.minimum(abs(doy - center.dayofyear), 366 - abs(doy - center.dayofyear))
        sample = hist[dist <= 10]
        week_sums = sample.groupby(sample.index.year).mean() * 7
        clim = {s: float(week_sums.quantile(q)) if len(week_sums) else 0.0 for s, q in SCENARIO_QUANTILES.items()}
        for s in SCENARIO_QUANTILES:
            totals[s][ws] = float(known.sum()) + clim[s] * unknown / 7
        info.append(
            {
                "week_start": ws.date().isoformat(),
                "observed_days": int(len(observed)),
                "known_days": int(len(known)),
                "observed_rain_mm": _r(observed.sum()),
                "known_rain_mm": _r(known.sum()),
                "climatology_mm": {s: _r(v) for s, v in clim.items()} if len(week_sums) else None,
            }
        )
    return totals, info


def _point(h, week, p, lo_q, hi_q, rain, thr, risk: str | None = None) -> dict:
    point = max(np.expm1(p), 0.0)
    return {
        "horizon": h,
        "week_start": week.date().isoformat(),
        "cases": round(float(point), 1),
        "lower": round(float(max(np.expm1(p + lo_q), 0.0)), 1),
        "upper": round(float(max(np.expm1(p + hi_q), 0.0)), 1),
        "rain_accumulated_mm": _r(rain),
        "risk": risk if risk is not None else classify(point, thr),
        "endemic_q1": _r(thr.q1) if thr is not None else None,
        "endemic_q2": _r(thr.q2) if thr is not None else None,
        "endemic_q3": _r(thr.q3) if thr is not None else None,
    }


def project(
    weekly: pd.DataFrame,
    daily_rain: pd.Series,
    variant: str | bool,
    skill: dict,
    spec: DiseaseSpec = DENGUE,
    last_obs: pd.Timestamp | None = None,
) -> dict:
    variant = _variant(variant)
    last_obs = last_obs if last_obs is not None else daily_rain.index.max()
    origin = weekly.dropna(subset=["cases"]).index.max()
    thresholds = endemic_thresholds(weekly)

    if spec.mode == "autoregressive":
        weeks = [origin + pd.Timedelta(weeks=h) for h in HORIZONS]
    else:  # até a semana do último dia de previsão de chuva
        end = week_start(pd.DatetimeIndex([daily_rain.index.max()]))[0]
        weeks = list(pd.date_range(origin + pd.Timedelta(weeks=1), end, freq="7D"))
    rain_totals, rain_weeks = rain_week_scenarios(daily_rain, last_obs, weeks)

    ext = weekly.reindex(weekly.index.union(pd.DatetimeIndex(weeks)))
    ext["woy"] = _woy(ext.index)
    scenarios: dict[str, list[dict]] = {s: [] for s in SCENARIO_QUANTILES}

    if spec.mode == "autoregressive":
        for h, target_week in zip(HORIZONS, weeks):
            D = design(ext, h, variant, spec)
            feats = [c for c in D.columns if c != "target"]
            train = D.dropna()
            model = Ridge.fit(train[feats], train["target"])
            lo_q, hi_q = np.quantile(skill[h]["log_resid"], [0.1, 0.9])
            w = _woy(pd.DatetimeIndex([target_week]))[0]
            thr = thresholds.loc[w] if w in thresholds.index else None
            for s in SCENARIO_QUANTILES:
                acc = sum(rain_totals[s][wk] for wk in weeks[:h])
                row = D.loc[[origin], feats].copy()
                if variant in ("rain", "both"):
                    fut = pd.Series({origin: acc})
                    row["rain_future"] = rain_features(ext, h, future_rain=fut, spec=spec).at[origin, "rain_future"]
                scenarios[s].append(_point(h, target_week, float(model.predict(row)[0]), lo_q, hi_q, acc, thr))
    else:
        D = climate_design(weekly, variant).dropna()
        feats = [c for c in D.columns if c != "target"]
        model = Ridge.fit(D[feats], D["target"])
        lo_q, hi_q = np.quantile(skill[0]["log_resid"], [0.1, 0.9])
        thr_sum = endemic_thresholds(weekly, spec.risk_window)
        observed_cases = weekly["cases"].dropna()
        for s in SCENARIO_QUANTILES:
            ext_s = ext.copy()
            for wk in weeks:
                ext_s.at[wk, "rain"] = rain_totals[s][wk]
            X = climate_design(ext_s, variant)
            # temperatura de semanas futuras: mantém a última anomalia conhecida
            if "temp_past" in X:
                X["temp_past"] = X["temp_past"].ffill()
            est = observed_cases.copy()
            for h, wk in enumerate(weeks, start=1):
                w = _woy(pd.DatetimeIndex([wk]))[0]
                thr = thresholds.loc[w] if w in thresholds.index else None
                p = float(model.predict(X.loc[[wk], feats])[0])
                est.loc[wk] = max(np.expm1(p), 0.0)
                # risco pela soma das últimas `risk_window` semanas (observadas + estimadas)
                window_sum = float(est.sort_index().iloc[-spec.risk_window:].sum())
                ts = thr_sum.loc[w] if w in thr_sum.index else None
                pt = _point(h, wk, p, lo_q, hi_q, rain_totals[s][wk], thr, classify(window_sum, ts))
                pt["risk_window_sum"] = round(window_sum, 1)
                pt["risk_window_q3"] = _r(ts.q3) if ts is not None else None
                scenarios[s].append(pt)

    return {
        "origin_week": origin.date().isoformat(),
        "mode": spec.mode,
        "risk_window": spec.risk_window,
        "scenarios": scenarios,
        "rain_weeks": rain_weeks,
    }


def sensitivity(weekly: pd.DataFrame, spec: DiseaseSpec, variant: str, h: int = 4) -> dict:
    """
    Efeito estimado, mantendo todo o resto igual:
      - chuva 50% acima/abaixo do normal (no período em que a chuva entra no modelo)
      - temperatura 1 °C acima do normal
    """
    out: dict = {}
    full = "both"
    D = _design_for(weekly, spec, full, h).dropna()
    feats = [c for c in D.columns if c != "target"]
    m = Ridge.fit(D[feats], D["target"])
    rows = D[_season_mask(D.index, spec) == 1] if spec.mode == "autoregressive" else D
    if rows.empty:
        return out
    rain_cols = [c for c in feats if c.startswith("rain")]
    base = rows[feats].copy()
    base[rain_cols] = 0.0
    base["temp_past"] = 0.0

    def change(mod: pd.DataFrame) -> float:
        return round((float(np.median(np.exp(m.predict(mod) - m.predict(base)))) - 1) * 100, 1)

    wet, dry, hot = base.copy(), base.copy(), base.copy()
    wet[rain_cols] = np.log(1.5)
    dry[rain_cols] = np.log(0.5)
    hot["temp_past"] = 1.0
    out = {
        "horizon_weeks": h if spec.mode == "autoregressive" else 0,
        "wet_50pct_change": change(wet),
        "dry_50pct_change": change(dry),
        "temp_plus1_change": change(hot),
    }
    return out


# --------------------------------------------------------------------------- #
# Orquestração
# --------------------------------------------------------------------------- #
async def analyze(db: AsyncSession, disease: str, refresh: bool = False) -> dict:
    if disease not in SPECS:
        raise ValueError(f"Doença inválida: {disease}")
    spec = SPECS[disease]
    cached = _CACHE.get(disease)
    if cached and not refresh and time.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]

    weekly, daily_rain, last_obs = await load_weekly(db, spec)
    hist = weekly.dropna(subset=["cases"])
    last_week = hist.index.max()
    stale = (pd.Timestamp.now() - last_week).days > spec.stale_days

    hs = list(HORIZONS) if spec.mode == "autoregressive" else [0]
    skill = {v: {h: backtest(weekly, h, v, spec) for h in hs} for v in VARIANTS}
    key_h = (2, 4, 8) if spec.mode == "autoregressive" else (0,)
    mae = {v: float(np.mean([skill[v][h]["mae"] for h in key_h])) for v in VARIANTS}
    chosen, improvement = choose_variant(mae)

    projection = None
    if not stale:
        projection = project(weekly, daily_rain, chosen, skill[chosen], spec, last_obs)

    lags = lag_profile(weekly, max_lag=spec.max_lag, window=spec.lag_window)
    best = max(lags, key=lambda r: r["rho"])
    sens = sensitivity(weekly, spec, chosen)

    flood_share = None
    if spec.key == "leptospirose" and hist["cases"].sum() > 0:
        flood_share = round(float(hist["flood"].sum() / hist["cases"].sum() * 100), 1)

    series = [
        {
            "week_start": t.date().isoformat(),
            "cases": _r(r.cases),
            "cases_lower": _r(r.cases_lo),
            "cases_upper": _r(r.cases_hi),
            "notified": _r(r.notified),
            "confirmed": _r(r.confirmed),
            "flood": _r(r.flood),
            "rain_mm": _r(r.rain),
            "temp_c": _r(r.temp, 2),
            "alert_level": int(r.alert) if pd.notna(r.alert) else None,
        }
        for t, r in weekly.iterrows()
        if pd.notna(r.cases) or pd.notna(r.rain)
    ]

    baseline = (
        {h: persistence_mae(weekly, h) for h in hs}
        if spec.mode == "autoregressive"
        else {0: climatology_mae(weekly)}
    )
    result = {
        "disease": disease,
        "label": spec.label,
        "cases_label": spec.cases_label,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "coverage": {
            "first_week": hist.index.min().date().isoformat(),
            "last_week": last_week.date().isoformat(),
            "weeks": int(len(hist)),
            "rain_last_day": daily_rain.index.max().date().isoformat(),
            "rain_last_observed_day": last_obs.date().isoformat(),
            "stale": stale,
            "dropped_recent_weeks": spec.incomplete_weeks,
        },
        "series": series,
        "lag_profile": lags,
        "lag_window": spec.lag_window,
        "best_lag": best,
        "seasonal_profile": seasonal_profile(weekly),
        "model": {
            "mode": spec.mode,
            "chosen": chosen,
            "uses_rain": chosen in ("rain", "both"),
            "uses_temp": chosen in ("temp", "both"),
            "improvement_pct": {v: round(float(improvement[v]), 1) for v in VARIANTS if v != "base"},
            "rain_improvement_pct": round(float(improvement["rain"]), 1),
            "backtest_start": BACKTEST_START,
            "baseline_label": "Repetir última semana" if spec.mode == "autoregressive" else "Mediana histórica da semana",
            "horizons": [
                {
                    "horizon": h,
                    "mae_persistence": round(baseline[h], 2),
                    "mae_base": round(skill["base"][h]["mae"], 2),
                    "mae_rain": round(skill["rain"][h]["mae"], 2),
                    "mae_temp": round(skill["temp"][h]["mae"], 2),
                    "mae_both": round(skill["both"][h]["mae"], 2),
                    "n": skill["base"][h]["n"],
                }
                for h in hs
            ],
            "rain_sensitivity": sens,
            "transmission_months": list(spec.season_months) if spec.season_months else None,
        },
        "flood_contact_pct": flood_share,
        "projection": projection,
        "summary": _summary(spec, best, improvement, chosen, sens, projection, stale, flood_share),
        "sources": [
            spec.source_note,
            {"name": "Open-Meteo Archive (ERA5/ECMWF)", "field": "chuva e temperatura diárias", "url": "https://open-meteo.com/en/docs/historical-weather-api"},
            {"name": "Open-Meteo Forecast", "field": "chuva prevista", "url": "https://open-meteo.com"},
        ],
    }
    _CACHE[disease] = (time.time(), result)
    return result


VARIANT_TEXT = {
    "rain": "a chuva",
    "temp": "a temperatura",
    "both": "a chuva e a temperatura",
}


def _summary(spec, best, improvement, chosen, sens, projection, stale, flood_share) -> list[str]:
    label = spec.label.lower()
    lines = []
    window = "da semana" if spec.lag_window == 1 else f"acumulada em {spec.lag_window} semanas"
    if best["rho"] >= 0.1:
        when = (
            "na mesma semana"
            if best["lag_weeks"] == 0
            else f"com cerca de {best['lag_weeks']} semana{'s' if best['lag_weeks'] > 1 else ''} de atraso"
        )
        lines.append(f"Os casos de {label} acompanham a chuva {window} {when} (correlação ρ = {best['rho']:.2f}).")
        if best["rho_adjusted"] < 0.1:
            lines.append(
                f"Descontada a sazonalidade, a associação praticamente desaparece (ρ = {best['rho_adjusted']:.2f}): "
                "a chuva marca QUANDO a temporada começa, mas anos mais chuvosos não tiveram, por si só, mais casos — "
                "o tamanho das epidemias depende também de imunidade da população e sorotipos circulantes."
            )
        else:
            lines.append(
                f"A associação se mantém mesmo descontada a sazonalidade (ρ = {best['rho_adjusted']:.2f}): "
                "semanas mais chuvosas que o normal para a época são seguidas de mais casos."
            )
    else:
        lines.append(f"Não há associação consistente entre chuva e casos de {label} na série histórica.")
    if flood_share is not None:
        lines.append(
            f"{flood_share:.0f}% das notificações relatam contato com água ou lama de enchente nos 30 dias "
            "anteriores aos sintomas — o elo direto entre chuva forte e leptospirose."
        )

    start = BACKTEST_START[:4]
    if chosen != "base":
        lines.append(
            f"Incluir {VARIANT_TEXT[chosen]} reduziu o erro de previsão em {improvement[chosen]:.0f}% "
            f"na validação desde {start}; a projeção usa {VARIANT_TEXT[chosen]}."
        )
    else:
        lines.append(
            f"Nem chuva nem temperatura melhoraram a previsão na validação desde {start}; "
            "a projeção usa só " + ("tendência recente e sazonalidade." if spec.mode == "autoregressive" else "a sazonalidade.")
        )
    others = [v for v in ("rain", "temp") if v != chosen and chosen != "both"]
    for v in others:
        if improvement[v] <= MIN_IMPROVEMENT_PCT:
            lines.append(
                f"Sozinha, {VARIANT_TEXT[v]} não ajudou ({'+' if improvement[v] < 0 else '−'}"
                f"{abs(improvement[v]):.0f}% de erro)."
            )
    if sens and chosen != "base":
        season = " numa temporada (fev–jun)" if spec.season_months else ""
        parts = []
        if chosen in ("rain", "both"):
            parts.append(
                f"chuva 50% acima do normal{season} → {sens['wet_50pct_change']:+.0f}% de casos; 50% abaixo → "
                f"{sens['dry_50pct_change']:+.0f}%"
            )
        if chosen in ("temp", "both"):
            parts.append(f"temperatura 1 °C acima do normal → {sens['temp_plus1_change']:+.0f}%")
        lines.append("Sensibilidade estimada pelo modelo: " + "; ".join(parts) + ".")

    if stale:
        lines.append("A série de casos está desatualizada; projeção desativada.")
    elif projection:
        sc = projection["scenarios"]["normal"]
        if spec.mode == "autoregressive":
            nxt = sc[3] if len(sc) > 3 else sc[-1]
            lines.append(
                f"Para a semana de {datetime.fromisoformat(nxt['week_start']).strftime('%d/%m')}, "
                f"a projeção é de ~{nxt['cases']:.0f} casos (faixa {nxt['lower']:.0f}–{nxt['upper']:.0f}), "
                f"nível «{nxt['risk']}» frente ao canal endêmico."
            )
            if chosen in ("rain", "both") and spec.season_months and not any(
                datetime.fromisoformat(p["week_start"]).month in spec.season_months for p in sc
            ):
                lines.append(
                    "As próximas semanas estão fora do período de transmissão: os cenários de chuva "
                    "pouco alteram a projeção agora; o efeito volta a pesar a partir de fevereiro."
                )
        else:
            last = sc[-1]
            peak = max(sc, key=lambda p: p["cases"])
            lines.append(
                f"Os dados do SINAN estão consolidados até a SE de "
                f"{datetime.fromisoformat(projection['origin_week']).strftime('%d/%m')} (as {spec.incomplete_weeks} semanas "
                "seguintes ainda estão incompletas por atraso de notificação). Para as semanas sem dado, a estimativa "
                "vem só da chuva observada e prevista."
            )
            lines.append(
                f"Na semana de {datetime.fromisoformat(last['week_start']).strftime('%d/%m')}, a estimativa é de "
                f"~{last['cases']:.0f} notificações (faixa {last['lower']:.0f}–{last['upper']:.0f}); nas últimas "
                f"{spec.risk_window} semanas somadas, ~{last['risk_window_sum']:.0f}, nível «{last['risk']}» frente ao "
                f"canal endêmico. Maior valor estimado no período: ~{peak['cases']:.0f} "
                f"(semana de {datetime.fromisoformat(peak['week_start']).strftime('%d/%m')})."
            )
    return lines


def _r(v, nd: int = 1):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(f) else round(f, nd)
