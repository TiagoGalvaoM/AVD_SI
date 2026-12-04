"""
Anomalias climatológicas: compara cada valor recente com o que é normal para a
MESMA ÉPOCA DO ANO nos anos anteriores.

Substitui o z-score sobre a janela recente, que não serve para chuva (série
quase sempre zero, muito assimétrica: qualquer chuvisco virava "crítico").

- Chuva diária (ERA5): percentil na distribuição dos anos anteriores, janela de
  ±15 dias do ano. Anomalia: ≥ P95 e ≥ 10 mm. Severidade: P95 moderada,
  P99 alta, acima do máximo histórico da época crítica.
- Temperatura média diária (ERA5): z-score na mesma janela. |z| ≥ 2 moderada,
  2,5 alta, 3 crítica.
- Casos semanais (InfoDengue casos_est): percentil frente às mesmas semanas
  (±1) dos anos anteriores. ≥ P90 moderada, P95 alta, acima do máximo crítica.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

DAY_WINDOW = 15
WEEK_WINDOW = 1
MIN_RAIN_MM = 10.0


@dataclass
class Rule:
    code: str
    name: str
    unit: str
    kind: str  # 'rain' | 'temp' | 'cases'
    source: str


RULES = [
    Rule("rain_daily", "Chuva diária", "mm", "rain", "open_meteo_archive"),
    Rule("temp_mean_daily", "Temperatura média diária", "°C", "temp", "open_meteo_archive"),
    Rule("dengue_casos_est", "Dengue (casos estimados/semana)", "casos", "cases", "infodengue"),
    Rule("chik_casos_est", "Chikungunya (casos estimados/semana)", "casos", "cases", "infodengue"),
]


def _doy_distance(a: np.ndarray, b: int) -> np.ndarray:
    d = np.abs(a - b)
    return np.minimum(d, 366 - d)


def _woy_distance(a: np.ndarray, b: int) -> np.ndarray:
    d = np.abs(a - b)
    return np.minimum(d, 53 - d)


def climatology_sample(series: pd.Series, when: pd.Timestamp, weekly: bool) -> np.ndarray:
    """Valores dos anos anteriores na mesma época (janela em dias ou semanas)."""
    past = series[series.index.year < when.year]
    if weekly:
        woy = np.minimum((past.index.dayofyear.values - 1) // 7 + 1, 53)
        target = min((when.dayofyear - 1) // 7 + 1, 53)
        mask = _woy_distance(woy, target) <= WEEK_WINDOW
    else:
        mask = _doy_distance(past.index.dayofyear.values, when.dayofyear) <= DAY_WINDOW
    return past.values[mask].astype(float)


def _br(v: float, nd: int = 1) -> str:
    """Número no formato pt-BR (vírgula decimal)."""
    return f"{v:.{nd}f}".replace(".", ",")


def evaluate(value: float, sample: np.ndarray, kind: str) -> dict | None:
    """Classifica um valor frente à amostra climatológica. None = não é anomalia."""
    if len(sample) < 30 or value is None or np.isnan(value):
        return None
    mean, std = float(np.mean(sample)), float(np.std(sample))
    pct = float((sample < value).mean())
    hist_max = float(np.max(sample))
    out = {
        "percentile": round(pct * 100, 1),
        "reference_mean": round(mean, 2),
        "reference_std": round(std, 2),
        "reference_p95": round(float(np.quantile(sample, 0.95)), 2),
        "reference_max": round(hist_max, 2),
        "z_score": round((value - mean) / std, 2) if std > 0 else None,
    }
    if kind == "rain":
        if value < MIN_RAIN_MM or pct < 0.95:
            return None
        sev = "crítica" if value > hist_max else "alta" if pct >= 0.99 else "moderada"
        out["reference_label"] = f"P95 da época: {_br(out['reference_p95'])} mm · máx.: {_br(hist_max)} mm"
    elif kind == "temp":
        z = out["z_score"]
        if z is None or abs(z) < 2:
            return None
        sev = "crítica" if abs(z) >= 3 else "alta" if abs(z) >= 2.5 else "moderada"
        out["reference_label"] = f"média da época: {_br(mean)} ± {_br(std)} °C"
        out["direction"] = "acima" if z > 0 else "abaixo"
    else:
        if pct < 0.90:
            return None
        sev = "crítica" if value > hist_max else "alta" if pct >= 0.95 else "moderada"
        out["reference_label"] = f"mediana da época: {_br(float(np.median(sample)), 0)} · máx.: {_br(hist_max, 0)}"
    out["severity"] = sev
    out["magnitude"] = round(pct * 100, 1) if kind != "temp" else abs(out["z_score"])
    return out


SEV_RANK = {"moderada": 0, "alta": 1, "crítica": 2}


def group_episodes(hits: list[dict], max_gap_days: int) -> list[dict]:
    """Junta anomalias consecutivas (mesmo indicador e direção) em um episódio:
    início, fim, duração, pico e a severidade máxima."""
    episodes: list[dict] = []
    for h in sorted(hits, key=lambda x: x["timestamp"]):
        t = pd.Timestamp(h["timestamp"])
        last = episodes[-1] if episodes else None
        if (
            last is not None
            and (t - pd.Timestamp(last["end"])).days <= max_gap_days
            and last.get("direction") == h.get("direction")
        ):
            last["end"] = h["timestamp"]
            last["count"] += 1
            if abs(h["value"] - last["_ref"]) > abs(last["value"] - last["_ref"]):
                keep = {k: last[k] for k in ("timestamp", "end", "count", "_ref")}
                last.clear()
                last.update({**h, **keep})
            if SEV_RANK[h["severity"]] > SEV_RANK[last["severity"]]:
                last["severity"] = h["severity"]
        else:
            episodes.append({**h, "end": h["timestamp"], "count": 1, "_ref": h["reference_mean"]})
    for e in episodes:
        e.pop("_ref")
    return episodes


async def _load(db: AsyncSession, rule: Rule) -> pd.Series:
    res = await db.execute(
        text(
            """
            SELECT m.reference_time AS ts, m.value AS val
            FROM measurements m
            JOIN indicators i ON i.id = m.indicator_id
            JOIN data_sources s ON s.id = m.source_id
            WHERE i.code = :code AND s.name = :source
            ORDER BY m.reference_time
            """
        ),
        {"code": rule.code, "source": rule.source},
    )
    rows = res.fetchall()
    if not rows:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([r.ts for r in rows], utc=True).tz_localize(None)
    return pd.Series([float(r.val) for r in rows], index=idx)


async def detect(db: AsyncSession, days_back: int = 90) -> dict:
    end = datetime.utcnow()
    start = end - timedelta(days=days_back)
    anomalies: list[dict] = []
    summary: dict[str, int] = {}
    analyzed = 0

    for rule in RULES:
        series = await _load(db, rule)
        recent = series[series.index >= start]
        analyzed += len(recent)
        weekly = rule.kind == "cases"
        hits: list[dict] = []
        for when, value in recent.items():
            res = evaluate(value, climatology_sample(series, when, weekly), rule.kind)
            if res is None:
                continue
            hits.append(
                {
                    "indicator_code": rule.code,
                    "indicator_name": rule.name,
                    "indicator_unit": rule.unit,
                    "timestamp": when.isoformat(),
                    "value": round(float(value), 2),
                    "unit": rule.unit,
                    **res,
                }
            )
        episodes = group_episodes(hits, max_gap_days=7 if weekly else 1)
        for e in episodes:
            e["period_label"] = "semanas" if weekly else "dias"
        anomalies.extend(episodes)
        summary[rule.name] = len(episodes)

    anomalies.sort(key=lambda a: a["timestamp"], reverse=True)
    dist = {s: sum(a["severity"] == s for a in anomalies) for s in ("crítica", "alta", "moderada")}
    return {
        "period_days": days_back,
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "method": "climatological",
        "total_analyzed_indicators": len(RULES),
        "total_values_analyzed": analyzed,
        "total_anomalies_found": len(anomalies),
        "total_anomalous_values": sum(a["count"] for a in anomalies),
        "significant_anomalies_count": len(anomalies),
        "significant_anomalies": anomalies[:30],
        "summary": summary,
        "severity_distribution": dist,
    }
