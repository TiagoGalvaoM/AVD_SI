"""
Clima × arboviroses por distrito sanitário (DS I–VIII) de Recife.

Pergunta: a relação entre clima e casos é igual em toda a cidade, ou alguns distritos
respondem mais à chuva ou ao calor?

Dados: notificações semanais por distrito de residência (microdados dos Dados Abertos do
Recife, 2015 → último ano publicado; fonte `recife_arbo_ds`). O clima é o mesmo para
todos os distritos (reanálise ERA5 para o ponto de Recife): não há série histórica de chuva
por bairro. As diferenças entre distritos refletem, portanto, como cada população e
território responde ao mesmo clima (drenagem, morros, saneamento, imunidade), não
diferenças de chuva entre eles.

Para cada distrito, aplica o mesmo método da correlação da cidade (climate_correlation):
Spearman sem sazonalidade, defasagens 0–12, p com N efetivo, BH dentro do distrito,
correlação parcial chuva × temperatura. A chuva das últimas 24/72 h por distrito vem das
estações da APAC localizadas dentro de cada polígono.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.climate_correlation import (
    ALPHA,
    VAR,
    best_by_variable,
    build_frame,
    correlation_grid,
    partial_weekly,
)
from app.analytics.climate_health import _woy, load_daily_climate, weekly_climate
from app.ingestion.recife_arbo_microdata import DISTRICTS

PREFIX = {"dengue": "dengue", "chikungunya": "chik", "zika": "zika"}
LABEL = {"dengue": "Dengue", "chikungunya": "Chikungunya", "zika": "Zika"}
KEY_VARS = ("rain_4w", "heavy_days", "temp", "temp_max")
GEOJSON = Path(__file__).resolve().parents[3] / "frontend" / "public" / "recife_districts.geojson"
CACHE_TTL_SECONDS = 1800
_CACHE: dict[str, tuple[float, dict]] = {}
DS_BY_NUMBER = {num: code for code, (num, _) in DISTRICTS.items()}


# --------------------------------------------------------------------------- #
# Dados
# --------------------------------------------------------------------------- #
async def load_district_weekly(db: AsyncSession, disease: str, series: str = "notificados") -> pd.DataFrame:
    """Semanal: uma coluna por distrito (código SINAN) e 'all' para a cidade."""
    rows = (
        await db.execute(
            text(
                """
                SELECT t.code AS territory, t.type, m.reference_time AS ts, m.value AS val
                FROM measurements m
                JOIN indicators i ON i.id = m.indicator_id
                JOIN data_sources s ON s.id = m.source_id
                JOIN territories t ON t.id = m.territory_id
                WHERE s.name = 'recife_arbo_ds' AND i.code = :code
                """
            ),
            {"code": f"{PREFIX[disease]}_casos_{series}"},
        )
    ).fetchall()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["territory", "type", "ts", "val"])
    df["col"] = np.where(df["type"] == "health_district", df["territory"].str.replace("recife_ds_", ""), "all")
    df["week"] = pd.to_datetime(df["ts"]).dt.tz_localize(None).dt.normalize()
    return df.pivot_table(index="week", columns="col", values="val", aggfunc="sum").sort_index()


# --------------------------------------------------------------------------- #
# Geometria: estação → distrito
# --------------------------------------------------------------------------- #
def _in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def district_of(lon: float, lat: float, features: list[dict]) -> int | None:
    """Número do DS cujo polígono contém o ponto (buracos respeitados)."""
    for f in features:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for poly in polys:
            if _in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, h) for h in poly[1:]):
                return int(f["properties"]["cdistscodi"])
    return None


def _features() -> list[dict]:
    try:
        return json.loads(GEOJSON.read_text())["features"]
    except (OSError, ValueError, KeyError):
        return []


async def current_rain(db: AsyncSession) -> dict:
    """Chuva das últimas 24 h e 72 h por distrito, pelas estações APAC dentro de cada polígono."""
    feats = _features()
    if not feats:
        return {"stations": [], "districts": {}}
    rows = (
        await db.execute(
            text(
                """
                SELECT DISTINCT ON (t.id, i.code) t.name, t.latitude, t.longitude, i.code, m.value, m.reference_time
                FROM measurements m
                JOIN indicators i ON i.id = m.indicator_id
                JOIN territories t ON t.id = m.territory_id
                WHERE t.type = 'weather_station' AND t.metadata->>'municipality' = 'Recife'
                  AND i.code IN ('rain_24h_obs', 'rain_72h_obs')
                  AND m.reference_time > now() - interval '6 hours'
                ORDER BY t.id, i.code, m.reference_time DESC
                """
            )
        )
    ).fetchall()
    stations: dict[str, dict] = {}
    for name, lat, lon, code, val, ts in rows:
        if lat is None or lon is None:
            continue
        st = stations.setdefault(
            name, {"name": name, "lat": lat, "lon": lon, "ds_number": district_of(lon, lat, feats), "at": ts.isoformat()}
        )
        st["rain_24h" if code == "rain_24h_obs" else "rain_72h"] = round(float(val), 1)
    by_ds: dict[str, dict] = {}
    for st in stations.values():
        code = DS_BY_NUMBER.get(st["ds_number"])
        if not code:
            continue
        d = by_ds.setdefault(code, {"stations": 0, "rain_24h": [], "rain_72h": []})
        d["stations"] += 1
        for k in ("rain_24h", "rain_72h"):
            if st.get(k) is not None:
                d[k].append(st[k])
    out = {
        code: {
            "stations": d["stations"],
            **{
                f"{k}_{agg}": (round(float(fn(d[k])), 1) if d[k] else None)
                for k in ("rain_24h", "rain_72h")
                for agg, fn in (("mean", np.mean), ("max", np.max))
            },
        }
        for code, d in by_ds.items()
    }
    return {"stations": sorted(stations.values(), key=lambda s: s["name"]), "districts": out}


# --------------------------------------------------------------------------- #
# Análise
# --------------------------------------------------------------------------- #
def _district_stats(cases: pd.Series, wclim: pd.DataFrame) -> dict:
    df = build_frame(cases, wclim)
    cells = correlation_grid(df)
    best = best_by_variable(cells)
    partial = {r["variable"]: r for r in partial_weekly(df, best)["rows"]}
    out = {}
    for v in KEY_VARS:
        b = best.get(v)
        if not b:
            continue
        p = partial.get(v, {})
        out[v] = {
            "rho": b["rho_adj"],
            "lag": b["lag_adj"],
            "p": b["p_adj"],
            "q": b["q_adj"],
            "tier": b["tier_adj"],
            "rho_partial": p.get("rho_partial"),
            "tier_partial": p.get("tier"),
            "profile": [
                c["rho_adj"] for c in cells if c["variable"] == v and c.get("rho_adj") is not None
            ],
        }
    return out


def _annual(cases: pd.Series, wclim: pd.DataFrame) -> dict:
    d = pd.DataFrame({"cases": cases}).join(wclim[["rain", "temp"]], how="left")
    years = d.groupby(d.index.year)
    complete = [y for y, g in years if len(g) >= 50]
    tab = pd.DataFrame({"cases": years["cases"].sum(), "rain": years["rain"].sum(), "temp": years["temp"].mean()})
    tab = tab.loc[complete]
    out = {"years": {int(y): int(c) for y, c in tab["cases"].items()}}
    if len(tab) >= 6:
        for k in ("rain", "temp"):
            rho, p = spearmanr(tab[k], tab["cases"])
            out[k] = {"rho": round(float(rho), 3), "p": round(float(p), 4), "n": int(len(tab))}
    return out


def _peak_week(cases: pd.Series, min_year_cases: int = 20) -> int | None:
    """
    Semana do ano em que o distrito costuma ter mais casos: média, entre os anos com pelo
    menos `min_year_cases` notificações, da curva semanal normalizada pelo total do ano
    (cada ano pesa igual; uma epidemia não domina), suavizada em 3 semanas.
    """
    s = cases.dropna()
    shapes = []
    for _, g in s.groupby(s.index.year):
        if g.sum() >= min_year_cases:
            shapes.append(pd.Series(g.values / g.sum(), index=_woy(g.index)).groupby(level=0).sum())
    if not shapes:
        return None
    prof = pd.concat(shapes, axis=1).fillna(0).mean(axis=1).sort_index()
    prof = prof.rolling(3, center=True, min_periods=1).mean()
    return int(prof.idxmax())


async def analyze(db: AsyncSession, disease: str, refresh: bool = False) -> dict:
    if disease not in PREFIX:
        raise ValueError(f"Doença inválida para análise por distrito: {disease}")
    cached = _CACHE.get(disease)
    if cached and not refresh and time.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]
    notified = await load_district_weekly(db, disease, "notificados")
    if notified.empty:
        raise ValueError("Sem dados por distrito. Execute scripts/load_recife_arbo_districts.py.")
    confirmed = await load_district_weekly(db, disease, "confirmados")
    wclim = weekly_climate(await load_daily_climate(db))

    city_total = float(notified["all"].sum()) if "all" in notified else float(notified.sum().sum())
    columns = [c for c in DISTRICTS if c in notified.columns] + (["all"] if "all" in notified else [])
    districts = []
    for code in columns:
        cases = notified[code].astype(float)
        num, label = DISTRICTS.get(code, (0, "Recife (cidade)"))
        stats = _district_stats(cases, wclim)
        annual = _annual(cases, wclim)
        conf = float(confirmed[code].sum()) if code in confirmed else None
        districts.append(
            {
                "code": code,
                "ds_number": num or None,
                "label": label,
                "notified": int(cases.sum()),
                "confirmed": int(conf) if conf is not None else None,
                "share": round(float(cases.sum()) / city_total, 4) if code != "all" and city_total else None,
                "peak_week": _peak_week(cases),
                "climate": stats,
                "annual": annual,
            }
        )

    by_code = {d["code"]: d for d in districts}
    result = {
        "disease": disease,
        "label": LABEL[disease],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "coverage": {
            "first_week": notified.index.min().date().isoformat(),
            "last_week": notified.index.max().date().isoformat(),
            "weeks": int(len(notified)),
        },
        "variables": [{"key": k, "label": VAR[k].label, "unit": VAR[k].unit} for k in KEY_VARS],
        "alpha": ALPHA,
        "districts": districts,
        "weekly": [
            {"week_start": w.date().isoformat(), **{c: (None if pd.isna(v) else int(v)) for c, v in row.items()}}
            for w, row in notified[columns].iterrows()
        ],
        "current_rain": await current_rain(db),
        "summary": summarize(LABEL[disease], [by_code[c] for c in DISTRICTS if c in by_code], by_code.get("all")),
    }
    _CACHE[disease] = (time.time(), result)
    return result


def _f(v: float) -> str:
    return f"{v:+.2f}".replace(".", ",").replace("-", "−")


def summarize(label: str, ds: list[dict], city: dict | None) -> list[str]:
    lines = []
    if not ds:
        return lines
    top = sorted(ds, key=lambda d: d["notified"], reverse=True)[:2]
    lines.append(
        f"{top[0]['label']} e {top[1]['label']} concentram "
        f"{(top[0]['share'] + top[1]['share']) * 100:.0f}% das notificações de {label.lower()} desde 2015."
    )
    for var, what in (("rain_4w", "chuva acumulada em 4 semanas"), ("temp", "temperatura média")):
        sig = [d for d in ds if d["climate"].get(var, {}).get("tier") == "significativa"]
        city_tier = (city or {}).get("climate", {}).get(var, {}).get("tier")
        if sig:
            names = ", ".join(f"{d['label'].split(' · ')[0]} ({_f(d['climate'][var]['rho'])})" for d in sig)
            lines.append(
                f"Sem sazonalidade, a associação com {what} é significativa em {len(sig)} de {len(ds)} distritos: {names}."
            )
        elif city_tier != "significativa":
            lines.append(f"Nenhum distrito tem associação significativa com {what} (sem sazonalidade).")
    rhos = [(d, d["climate"].get("rain_4w", {}).get("rho")) for d in ds]
    rhos = [(d, r) for d, r in rhos if r is not None]
    any_sig = any(d["climate"].get(v, {}).get("tier") == "significativa" for d in ds for v in KEY_VARS)
    if len(rhos) >= 2:
        lo, hi = min(rhos, key=lambda x: x[1]), max(rhos, key=lambda x: x[1])
        span = f"de {_f(lo[1])} ({lo[0]['label'].split(' · ')[0]}) a {_f(hi[1])} ({hi[0]['label'].split(' · ')[0]})"
        if any_sig:
            lines.append(
                f"A associação com a chuva vai {span}. Como o clima é o mesmo para todos, diferenças "
                "significativas refletem o território e a população (drenagem, morros, saneamento, imunidade)."
            )
        else:
            lines.append(
                f"A associação com a chuva vai {span}, mas nenhuma é significativa: com estes dados não dá "
                "para afirmar que algum distrito responde mais ao clima do que outro."
            )
    for k, what in (("rain", "mais chuvosos"), ("temp", "mais quentes")):
        sig = [d for d in ds if d["annual"].get(k, {}).get("p", 1) < ALPHA]
        if sig:
            sign = "menos" if np.median([d["annual"][k]["rho"] for d in sig]) < 0 else "mais"
            lines.append(
                f"Escala anual: anos {what} tiveram {sign} notificações em {len(sig)} de {len(ds)} distritos "
                f"(p < 0,05, {sig[0]['annual'][k]['n']} anos)."
            )
    peaks = [d["peak_week"] for d in ds if d["peak_week"]]
    if peaks:
        lines.append(
            f"O pico típico vai da semana {min(peaks)} à {max(peaks)} do ano entre os distritos."
        )
    return lines
