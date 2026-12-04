"""
Correlação Clima × Doenças (Recife) — chuva, temperatura e umidade × arboviroses e leptospirose.

Para cada doença, variável climática e defasagem k = 0…12 semanas (o clima
vem ANTES dos casos):

- ρ bruto: Spearman entre a variável na semana t-k e os casos na semana t.
- ρ sem sazonalidade: o mesmo, sobre anomalias (valor − mediana da mesma
  semana do ano). Responde "semanas mais chuvosas/quentes QUE O NORMAL PARA A
  ÉPOCA têm mais casos depois?", que é o que interessa para antecipar risco —
  o ρ bruto mistura isso com o fato de clima e casos terem a mesma estação.
- Significância corrigida para autocorrelação: séries semanais não são
  observações independentes. O p-valor usa o tamanho efetivo de amostra de
  Pyper & Peterman (1998): 1/N* = 1/N + (2/N)·Σ_j ((N−j)/N)·r_xx(j)·r_yy(j).
- Comparações múltiplas: q-valor de Benjamini–Hochberg sobre a grade inteira
  (variáveis × defasagens) de cada doença.
- Escala anual: Spearman entre totais/médias do ano e casos do ano.
- Correlação parcial: o efeito próprio de cada variável com a outra família
  fixada (temperatura controlando a chuva, e vice-versa), nas duas escalas.
  Responde "o calor importa mesmo, ou só aparece porque os anos quentes foram
  secos?".

Correlação não é causalidade: ver também o modelo validado em climate_health.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.stats import rankdata, spearmanr, t as t_dist
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.climate_health import SPECS, _woy, load_cases, load_daily_climate, weekly_climate

MAX_LAG = 12
ACF_MAX_LAG = 26
ALPHA = 0.05
_CACHE: dict[str, tuple[float, dict]] = {}
CACHE_TTL_SECONDS = 1800


@dataclass(frozen=True)
class Variable:
    key: str
    label: str
    unit: str
    group: str  # 'chuva' | 'temperatura' | 'umidade'
    log: bool  # usar log1p antes de calcular anomalias (variáveis assimétricas)
    annual: str | None  # agregação anual: 'sum' | 'mean' | None


VARIABLES = [
    Variable("rain", "Chuva da semana", "mm", "chuva", True, "sum"),
    Variable("rain_4w", "Chuva acumulada (4 semanas)", "mm", "chuva", True, None),
    Variable("heavy_days", "Dias de chuva forte (≥ 20 mm)", "dias", "chuva", False, "sum"),
    Variable("temp", "Temperatura média", "°C", "temperatura", False, "mean"),
    Variable("temp_max", "Temperatura máxima", "°C", "temperatura", False, "mean"),
    Variable("humidity", "Umidade relativa", "%", "umidade", False, "mean"),
]
VAR = {v.key: v for v in VARIABLES}


# --------------------------------------------------------------------------- #
# Estatística
# --------------------------------------------------------------------------- #
def _acf(x: np.ndarray, max_lag: int) -> np.ndarray:
    x = x - x.mean()
    denom = float(x @ x)
    if denom == 0:
        return np.zeros(max_lag + 1)
    return np.array([1.0] + [float(x[:-j] @ x[j:]) / denom for j in range(1, max_lag + 1)])


def effective_n(x: np.ndarray, y: np.ndarray, max_lag: int = ACF_MAX_LAG) -> float:
    """Tamanho efetivo de amostra (Pyper & Peterman 1998), limitado a [3, N]."""
    n = len(x)
    J = min(max_lag, n // 5)
    if J < 1:
        return float(n)
    rx, ry = _acf(x, J), _acf(y, J)
    s = sum((n - j) / n * rx[j] * ry[j] for j in range(1, J + 1))
    inv = 1 / n + 2 / n * s
    return float(min(max(1 / inv if inv > 0 else n, 3.0), n))


def spearman_eff(x: np.ndarray, y: np.ndarray) -> dict:
    """Spearman com p-valor pelo N efetivo (calculado sobre os postos)."""
    rx, ry = rankdata(x), rankdata(y)
    rho = float(np.corrcoef(rx, ry)[0, 1]) if np.std(rx) and np.std(ry) else 0.0
    n_eff = effective_n(rx, ry)
    df = max(n_eff - 2, 1)
    tstat = rho * np.sqrt(df / max(1 - rho**2, 1e-12))
    p = float(2 * t_dist.sf(abs(tstat), df))
    return {"rho": rho, "p": p, "n": int(len(x)), "n_eff": n_eff}


def bh_qvalues(p: np.ndarray) -> np.ndarray:
    """Benjamini–Hochberg (FDR)."""
    p = np.asarray(p, float)
    n = len(p)
    if n == 0:
        return p
    order = np.argsort(p)
    ranked = p[order] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(q, 1.0)
    return out


def seasonal_anomaly(s: pd.Series, woy: np.ndarray) -> pd.Series:
    return s - s.groupby(woy).transform("median")


# --------------------------------------------------------------------------- #
# Montagem das séries
# --------------------------------------------------------------------------- #
def build_frame(cases: pd.Series, wclim: pd.DataFrame) -> pd.DataFrame:
    """Semanal: casos + variáveis climáticas, com anomalias sazonais (sufixo _a)."""
    df = wclim.copy()
    df["rain_4w"] = df["rain"].rolling(4).sum()
    df = df.join(cases.rename("cases"), how="left")
    first, last = pd.Timestamp(cases.dropna().index.min()), pd.Timestamp(cases.dropna().index.max())
    df = df[(df.index >= first - pd.Timedelta(weeks=MAX_LAG)) & (df.index <= last)]
    woy = _woy(df.index)
    df["woy"] = woy
    df["cases_t"] = np.log1p(df["cases"])
    df["cases_a"] = seasonal_anomaly(df["cases_t"], woy)
    for v in VARIABLES:
        if v.key not in df:
            df[v.key] = np.nan
        base = np.log1p(df[v.key]) if v.log else df[v.key]
        df[f"{v.key}_a"] = seasonal_anomaly(base, woy)
    return df


def correlation_grid(df: pd.DataFrame, max_lag: int = MAX_LAG) -> list[dict]:
    cells = []
    for v in VARIABLES:
        for lag in range(max_lag + 1):
            row = {"variable": v.key, "lag": lag}
            for kind, xcol, ycol in (("raw", v.key, "cases"), ("adj", f"{v.key}_a", "cases_a")):
                pair = pd.concat([df[xcol].shift(lag), df[ycol]], axis=1).dropna()
                if len(pair) < 30:
                    row.update({f"rho_{kind}": None, f"p_{kind}": None, f"n_eff_{kind}": None})
                    continue
                r = spearman_eff(pair.iloc[:, 0].values, pair.iloc[:, 1].values)
                row.update(
                    {f"rho_{kind}": r["rho"], f"p_{kind}": r["p"], f"n_eff_{kind}": r["n_eff"], "n": r["n"]}
                )
            cells.append(row)
    for kind in ("raw", "adj"):
        idx = [i for i, c in enumerate(cells) if c[f"p_{kind}"] is not None]
        q = bh_qvalues(np.array([cells[i][f"p_{kind}"] for i in idx]))
        for i, qi in zip(idx, q):
            cells[i][f"q_{kind}"] = float(qi)
            cells[i][f"sig_{kind}"] = bool(qi < ALPHA)
    for c in cells:
        for k in list(c):
            if isinstance(c[k], float):
                c[k] = round(c[k], 4 if k.startswith(("p_", "q_")) else 3)
    return cells


def annual_table(df: pd.DataFrame) -> tuple[list[dict], dict]:
    """Totais/médias por ano civil completo (casos e clima) e Spearman anual."""
    d = df[df["cases"].notna()]
    years = d.groupby(d.index.year)
    complete = [y for y, g in years if len(g) >= 50]
    agg = {"cases": years["cases"].sum()}
    for v in VARIABLES:
        if v.annual:
            agg[v.key] = years[v.key].sum() if v.annual == "sum" else years[v.key].mean()
    tab = pd.DataFrame(agg).loc[complete]
    rows = [
        {"year": int(y), **{k: (None if pd.isna(val) else round(float(val), 2)) for k, val in r.items()}}
        for y, r in tab.iterrows()
    ]
    corr = {}
    for v in VARIABLES:
        if v.annual and len(tab) >= 5:
            rho, p = spearmanr(tab[v.key], tab["cases"], nan_policy="omit")
            corr[v.key] = {"rho": round(float(rho), 3), "p": round(float(p), 4), "n": int(len(tab))}
    if len(tab) >= 5 and "rain" in tab and "temp" in tab:
        corr["_rain_temp"] = round(float(spearmanr(tab["rain"], tab["temp"])[0]), 3)
    return rows, corr


# --------------------------------------------------------------------------- #
# Correlação parcial
# --------------------------------------------------------------------------- #
# Para cada variável, o que fixar: a variável-chave da outra família climática.
CONTROLS: dict[str, tuple[str, ...]] = {
    "rain": ("temp",),
    "rain_4w": ("temp",),
    "heavy_days": ("temp",),
    "temp": ("rain_4w",),
    "temp_max": ("rain_4w",),
    "humidity": ("rain_4w", "temp"),
}
ANNUAL_CONTROLS: dict[str, str] = {"rain": "temp", "heavy_days": "temp", "temp": "rain"}


def _residualize(y: np.ndarray, Z: np.ndarray) -> np.ndarray:
    X = np.column_stack([np.ones(len(y)), Z])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return y - X @ beta


def partial_spearman(x: np.ndarray, y: np.ndarray, Z: np.ndarray, autocorr: bool = True) -> dict:
    """
    Spearman parcial: correlação entre os resíduos dos postos de x e de y após regressão
    linear nos postos das variáveis de controle Z. Graus de liberdade = N(efetivo) − 2 − k.
    Com autocorr=False (dados anuais), usa N simples.
    """
    Z = np.asarray(Z, float).reshape(len(x), -1)
    rz = np.column_stack([rankdata(c) for c in Z.T])
    ex, ey = _residualize(rankdata(x), rz), _residualize(rankdata(y), rz)
    rho = float(np.corrcoef(ex, ey)[0, 1]) if np.std(ex) and np.std(ey) else 0.0
    n_eff = effective_n(ex, ey) if autocorr else float(len(x))
    df = max(n_eff - 2 - rz.shape[1], 1)
    tstat = rho * np.sqrt(df / max(1 - rho**2, 1e-12))
    return {"rho": rho, "p": float(2 * t_dist.sf(abs(tstat), df)), "n": int(len(x)), "n_eff": n_eff}


def partial_weekly(df: pd.DataFrame, best: dict) -> dict:
    """
    Efeito próprio semanal (sem sazonalidade): cada variável na defasagem em que mais se
    associou aos casos, controlando a(s) variável(is) da outra família, cada uma na sua
    própria melhor defasagem. Mesma amostra para o ρ simples e o parcial.
    """
    rows = []
    for v in VARIABLES:
        b = best.get(v.key)
        ctrls = [c for c in CONTROLS[v.key] if c in best]
        if not b or not ctrls:
            continue
        cols = {"x": df[f"{v.key}_a"].shift(b["lag_adj"]), "y": df["cases_a"]}
        for c in ctrls:
            cols[c] = df[f"{c}_a"].shift(best[c]["lag_adj"])
        d = pd.DataFrame(cols).dropna()
        if len(d) < 30:
            continue
        simple = spearman_eff(d["x"].values, d["y"].values)
        part = partial_spearman(d["x"].values, d["y"].values, d[ctrls].values)
        rows.append(
            {
                "variable": v.key,
                "lag": b["lag_adj"],
                "controls": [{"variable": c, "lag": best[c]["lag_adj"]} for c in ctrls],
                "rho": round(simple["rho"], 3),
                "p": round(simple["p"], 4),
                "rho_partial": round(part["rho"], 3),
                "p_partial": part["p"],
                "n": part["n"],
                "n_eff": round(part["n_eff"], 1),
            }
        )
    q = bh_qvalues(np.array([r["p_partial"] for r in rows]))
    for r, qi in zip(rows, q):
        r["q_partial"] = round(float(qi), 4)
        r["p_partial"] = round(r["p_partial"], 4)
        r["tier"] = tier(r["p_partial"], r["q_partial"])
        r["retained"] = _retained(r["rho"], r["rho_partial"])
    # quão juntas andam chuva e temperatura semana a semana (anomalias, mesma semana)
    pair = df[["rain_4w_a", "temp_a"]].dropna()
    rt = spearman_eff(pair["rain_4w_a"].values, pair["temp_a"].values) if len(pair) > 30 else None
    return {"rows": rows, "rain_temp_rho": None if rt is None else round(rt["rho"], 3)}


def partial_annual(df: pd.DataFrame) -> dict:
    """Parciais na escala anual (poucos anos: só associações muito fortes sobrevivem)."""
    d = df[df["cases"].notna()]
    years = d.groupby(d.index.year)
    complete = [y for y, g in years if len(g) >= 50]
    tab = pd.DataFrame(
        {
            "cases": years["cases"].sum(),
            "rain": years["rain"].sum(),
            "heavy_days": years["heavy_days"].sum(),
            "temp": years["temp"].mean(),
        }
    ).loc[complete].dropna()
    out = {}
    if len(tab) < 6:
        return out
    for key, ctrl in ANNUAL_CONTROLS.items():
        simple = spearmanr(tab[key], tab["cases"])
        part = partial_spearman(tab[key].values, tab["cases"].values, tab[[ctrl]].values, autocorr=False)
        out[key] = {
            "control": ctrl,
            "rho": round(float(simple[0]), 3),
            "p": round(float(simple[1]), 4),
            "rho_partial": round(part["rho"], 3),
            "p_partial": round(part["p"], 4),
            "n": part["n"],
            "retained": _retained(float(simple[0]), part["rho"]),
        }
    return out


def _retained(rho: float, rho_partial: float) -> float | None:
    """Fração do ρ simples que sobra após o controle (mesmo sinal; None se ρ ~ 0)."""
    if abs(rho) < 0.05:
        return None
    return round(max(rho_partial / rho, 0.0), 2)


TIER_WORD = {"significativa": "significativa", "indicio": "indício", "nao_significativa": "não significativa"}


def _f(v: float) -> str:
    return f"{v:+.2f}".replace(".", ",").replace("-", "−")


def summarize_partial(label: str, pw: dict, pa: dict, best: dict) -> list[str]:
    lines = []
    for r in pw["rows"]:
        v = VAR[r["variable"]]
        before = best[r["variable"]]["tier_adj"]
        if before == "nao_significativa" and r["tier"] == "nao_significativa":
            continue
        ctrl = " e ".join(VAR[c["variable"]].label.lower() for c in r["controls"])
        kept = r["retained"]
        verdict = (
            "mantém efeito próprio"
            if r["tier"] == "significativa"
            else f"passa de {TIER_WORD[before]} a {TIER_WORD[r['tier']]}"
            if before != r["tier"]
            else f"continua {TIER_WORD[r['tier']]}"
        )
        fixed = "fixadas" if len(r["controls"]) > 1 else "fixada"
        lines.append(
            f"{v.label}, com {ctrl} {fixed}: ρ {_f(r['rho'])} → {_f(r['rho_partial'])}"
            + (f" (sobram {kept * 100:.0f}%)" if kept is not None else "")
            + f"; {verdict}."
        )
    rt = pw.get("rain_temp_rho")
    if rt is not None and lines:
        how = "pouco" if abs(rt) < 0.3 else "moderadamente" if abs(rt) < 0.5 else "fortemente"
        lines.append(
            f"Semana a semana, chuva e temperatura fora do normal andam {how} juntas (ρ = {_f(rt)}); "
            "com centenas de semanas, isso ainda permite separar boa parte dos dois efeitos."
        )
    rain, temp = pa.get("rain"), pa.get("temp")
    if rain and temp and (rain["p"] < ALPHA or temp["p"] < ALPHA):
        def word(a):
            if a["p"] >= ALPHA:
                return "significativa só após o controle" if a["p_partial"] < ALPHA else "não significativa"
            return "continua significativa" if a["p_partial"] < ALPHA else "deixa de ser significativa"
        lines.append(
            f"Escala anual ({rain['n']} anos), uma fixando a outra: chuva {_f(rain['rho'])} → {_f(rain['rho_partial'])} "
            f"({word(rain)}); temperatura {_f(temp['rho'])} → {_f(temp['rho_partial'])} ({word(temp)}). "
            "Com tão poucos anos, é um resultado frágil."
        )
    return lines


def best_by_variable(cells: list[dict]) -> dict:
    out = {}
    for v in VARIABLES:
        cs = [c for c in cells if c["variable"] == v.key and c.get("rho_adj") is not None]
        if not cs:
            continue
        b_adj = max(cs, key=lambda c: abs(c["rho_adj"]))
        b_raw = max(cs, key=lambda c: abs(c["rho_raw"]))
        out[v.key] = {
            "lag_adj": b_adj["lag"],
            "rho_adj": b_adj["rho_adj"],
            "q_adj": b_adj.get("q_adj"),
            "sig_adj": b_adj.get("sig_adj", False),
            "p_adj": b_adj.get("p_adj"),
            "n_eff_adj": b_adj.get("n_eff_adj"),
            "lag_raw": b_raw["lag"],
            "rho_raw": b_raw["rho_raw"],
            "q_raw": b_raw.get("q_raw"),
            "sig_raw": b_raw.get("sig_raw", False),
            "p_raw": b_raw.get("p_raw"),
        }
        out[v.key]["tier_adj"] = tier(out[v.key]["p_adj"], out[v.key]["q_adj"])
    return out


def tier(p: float | None, q: float | None) -> str:
    """'significativa' (q < α após Benjamini–Hochberg), 'indicio' (p < α, não sobrevive à
    correção para comparações múltiplas) ou 'nao_significativa'."""
    if q is not None and q < ALPHA:
        return "significativa"
    if p is not None and p < ALPHA:
        return "indicio"
    return "nao_significativa"


def strength(r: float) -> str:
    a = abs(r)
    return "desprezível" if a < 0.1 else "fraca" if a < 0.3 else "moderada" if a < 0.5 else "forte"


def summarize(label: str, best: dict, annual_corr: dict, collinearity: float | None = None) -> list[str]:
    lines = []
    label_l = label.lower()
    for v in VARIABLES:
        b = best.get(v.key)
        if not b:
            continue
        raw = f"bruta {strength(b['rho_raw'])} (ρ = {b['rho_raw']:+.2f}, {b['lag_raw']} sem.)"
        direction = "mais" if b["rho_adj"] > 0 else "menos"
        lag = f"{b['lag_adj']} sem. de defasagem"
        if b["tier_adj"] == "significativa":
            adj = (
                f"sem sazonalidade, {strength(b['rho_adj'])} e significativa (ρ = {b['rho_adj']:+.2f}, {lag}): "
                f"valores acima do normal para a época vêm seguidos de {direction} casos"
            )
        elif b["tier_adj"] == "indicio":
            adj = (
                f"sem sazonalidade, há indício (ρ = {b['rho_adj']:+.2f}, {lag}, p = {b['p_adj']:.3f}), "
                "mas não resiste à correção para comparações múltiplas"
            )
        else:
            adj = f"sem sazonalidade, não significativa (maior |ρ| = {abs(b['rho_adj']):.2f})"
        lines.append(f"{v.label}: {raw}; {adj}.")

    def annual_line(key: str, what: str) -> str | None:
        a = annual_corr.get(key)
        if not a:
            return None
        if a["p"] < ALPHA:
            more = "mais" if a["rho"] > 0 else "menos"
            return f"Na escala anual ({a['n']} anos), anos {what} tiveram {more} casos de {label_l} (ρ = {a['rho']:+.2f}, p = {a['p']:.3f})."
        return f"Na escala anual ({a['n']} anos), anos {what} não tiveram mais nem menos casos de {label_l} de forma consistente (ρ = {a['rho']:+.2f})."

    for line in (annual_line("rain", "mais chuvosos"), annual_line("temp", "mais quentes")):
        if line:
            lines.append(line)
    sig_both = all(annual_corr.get(k, {}).get("p", 1) < ALPHA for k in ("rain", "temp"))
    if collinearity is not None and abs(collinearity) >= 0.5 and sig_both:
        lines.append(
            f"Atenção: nesses anos, chuva e temperatura andaram juntas (ρ = {collinearity:+.2f}; anos secos foram "
            "mais quentes, como em episódios de El Niño). Com tão poucos anos, não dá para separar o efeito do calor "
            "do efeito da seca — e imunidade e sorotipos também mudam de um ano para outro."
        )
    return lines


# --------------------------------------------------------------------------- #
# Orquestração
# --------------------------------------------------------------------------- #
async def _climate(db: AsyncSession) -> pd.DataFrame:
    daily = await load_daily_climate(db)
    if daily.empty:
        raise ValueError("Sem clima histórico. Execute scripts/backfill_climate_health.py.")
    return weekly_climate(daily)


async def correlations(db: AsyncSession, disease: str, refresh: bool = False) -> dict:
    if disease not in SPECS:
        raise ValueError(f"Doença inválida: {disease}")
    cached = _CACHE.get(disease)
    if cached and not refresh and time.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]
    spec = SPECS[disease]
    cases = (await load_cases(db, spec))["cases"]
    df = build_frame(cases, await _climate(db))
    cells = correlation_grid(df)
    best = best_by_variable(cells)
    annual, annual_corr = annual_table(df)
    collinearity = annual_corr.get("_rain_temp")
    pw, pa = partial_weekly(df, best), partial_annual(df)
    weekly = [
        {
            "week_start": t.date().isoformat(),
            "cases": _r(r.cases),
            "cases_a": _r(r.cases_a, 3),
            **{v.key: _r(getattr(r, v.key), 2) for v in VARIABLES},
            **{f"{v.key}_a": _r(getattr(r, f"{v.key}_a"), 3) for v in VARIABLES},
        }
        for t, r in df.iterrows()
    ]
    covered = df["cases"].dropna()
    result = {
        "disease": disease,
        "label": spec.label,
        "cases_label": spec.cases_label,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "coverage": {
            "first_week": covered.index.min().date().isoformat(),
            "last_week": covered.index.max().date().isoformat(),
            "weeks": int(len(covered)),
        },
        "variables": [
            {"key": v.key, "label": v.label, "unit": v.unit, "group": v.group, "log": v.log} for v in VARIABLES
        ],
        "max_lag": MAX_LAG,
        "alpha": ALPHA,
        "cells": cells,
        "best": best,
        "annual": annual,
        "annual_correlation": annual_corr,
        "weekly": weekly,
        "annual_rain_temp_rho": annual_corr.pop("_rain_temp", None),
        "partial": {"weekly": pw["rows"], "weekly_rain_temp_rho": pw["rain_temp_rho"], "annual": pa},
        "partial_summary": summarize_partial(spec.label, pw, pa, best),
        "summary": summarize(spec.label, best, {k: v for k, v in annual_corr.items() if k != "_rain_temp"}, collinearity),
    }
    _CACHE[disease] = (time.time(), result)
    return result


async def overview(db: AsyncSession, refresh: bool = False) -> dict:
    """Melhor associação (sem sazonalidade) por doença × variável, para o mapa geral."""
    rows = []
    partial_annual_rows = []
    for disease in SPECS:
        try:
            r = await correlations(db, disease, refresh)
        except ValueError:
            continue
        partial = {p["variable"]: p for p in r["partial"]["weekly"]}
        for key, b in r["best"].items():
            p = partial.get(key, {})
            rows.append(
                {
                    "disease": disease,
                    "label": r["label"],
                    "variable": key,
                    **b,
                    "rho_partial": p.get("rho_partial"),
                    "tier_partial": p.get("tier"),
                }
            )
        partial_annual_rows.append({"disease": disease, **r["partial"]["annual"]})
        for key, a in r["annual_correlation"].items():
            rows_annual = {"disease": disease, "variable": key, **a}
            rows.append({"kind": "annual", **rows_annual})
    return {
        "diseases": [{"key": k, "label": s.label} for k, s in SPECS.items()],
        "variables": [{"key": v.key, "label": v.label, "unit": v.unit, "group": v.group} for v in VARIABLES],
        "rows": [r for r in rows if r.get("kind") != "annual"],
        "annual": [r for r in rows if r.get("kind") == "annual"],
        "partial_annual": partial_annual_rows,
    }


def _r(v, nd: int = 1):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(f) else round(f, nd)
