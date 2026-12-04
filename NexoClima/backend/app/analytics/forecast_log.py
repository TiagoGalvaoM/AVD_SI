"""
Registro de previsões: grava as projeções no dia em que são emitidas e, quando os
casos da semana-alvo são publicados, mede o acerto real do sistema.

O backtest (climate_health.backtest) estima o erro esperado refazendo o passado com
os dados de hoje. O registro mede o erro do que foi de fato publicado, que inclui
o que o backtest não vê: a previsão de chuva errada, a revisão dos casos estimados
(nowcasting do InfoDengue) e o atraso de notificação do SINAN.

Regras:
- Uma linha por (doença, semana de origem, semana-alvo); a primeira emissão de cada
  semana de origem é mantida (ON CONFLICT DO NOTHING), sem retoques posteriores.
- Só o cenário de chuva normal é registrado.
- Uma previsão é avaliada quando a semana-alvo já tem casos e saiu da janela de
  revisão (SETTLE_WEEKS semanas antes do último dado). Antes disso, ela fica como
  "provisória" (mostrada, mas fora das métricas).
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.climate_health import SPECS, analyze, classify
from app.domain.models import ForecastLog

# Semanas finais ainda sujeitas a revisão. Arboviroses: o nowcasting do InfoDengue
# revisa ~3 semanas. Leptospirose: a análise já descarta as semanas incompletas.
SETTLE_WEEKS = {"autoregressive": 3, "climate_driven": 0}
RECORDED_DISEASES = ("dengue", "chikungunya", "leptospirose")


# --------------------------------------------------------------------------- #
# Gravação
# --------------------------------------------------------------------------- #
def rows_from_analysis(a: dict) -> list[dict]:
    proj = a.get("projection")
    if not proj:
        return []
    origin = date.fromisoformat(proj["origin_week"])
    out = []
    for p in proj["scenarios"]["normal"]:
        out.append(
            {
                "disease": a["disease"],
                "origin_week": origin,
                "target_week": date.fromisoformat(p["week_start"]),
                "horizon": int(p["horizon"]),
                "mode": proj["mode"],
                "variant": a["model"]["chosen"],
                "cases": float(p["cases"]),
                "lower": p.get("lower"),
                "upper": p.get("upper"),
                "risk": p.get("risk"),
                "endemic_q1": p.get("endemic_q1"),
                "endemic_q2": p.get("endemic_q2"),
                "endemic_q3": p.get("endemic_q3"),
                "rain_mm": p.get("rain_accumulated_mm"),
                "payload": p,
            }
        )
    return out


async def record(db: AsyncSession, disease: str) -> int:
    """Grava a projeção atual da doença. Retorna quantas linhas novas entraram."""
    a = await analyze(db, disease, refresh=True)
    rows = rows_from_analysis(a)
    if not rows:
        return 0
    stmt = (
        insert(ForecastLog)
        .values(rows)
        .on_conflict_do_nothing(constraint="uq_forecast_log_issue")
        .returning(ForecastLog.id)
    )
    inserted = len((await db.execute(stmt)).fetchall())
    await db.commit()
    return inserted


async def record_all(db: AsyncSession) -> dict[str, int | str]:
    out: dict[str, int | str] = {}
    for d in RECORDED_DISEASES:
        try:
            out[d] = await record(db, d)
        except Exception as e:  # uma doença sem dados não impede as outras
            await db.rollback()
            out[d] = f"erro: {e}"
    return out


# --------------------------------------------------------------------------- #
# Avaliação
# --------------------------------------------------------------------------- #
def score(rows: list[dict], observed: dict[date, float], last_week: date | None, mode: str) -> dict:
    """
    Compara previsões registradas com os casos observados.

    rows: linhas do registro (dicts com target_week, horizon, cases, lower, upper, risk, endemic_q*).
    observed: casos atuais por semana. last_week: último dado publicado.
    """
    settle = SETTLE_WEEKS.get(mode, 0)
    mature_until = last_week - timedelta(weeks=settle) if last_week else None
    points = []
    for r in rows:
        obs = observed.get(r["target_week"])
        if obs is None or mature_until is None or r["target_week"] > last_week:
            status = "aguardando"
        elif r["target_week"] > mature_until:
            status = "provisoria"
        else:
            status = "avaliada"
        pt = {
            "origin_week": r["origin_week"].isoformat(),
            "target_week": r["target_week"].isoformat(),
            "horizon": r["horizon"],
            "issued_at": r["issued_at"].isoformat() if r.get("issued_at") else None,
            "variant": r["variant"],
            "cases": r["cases"],
            "lower": r["lower"],
            "upper": r["upper"],
            "risk": r["risk"],
            "observed": obs,
            "status": status,
            "error": None,
            "in_band": None,
            "risk_observed": None,
        }
        if obs is not None and status != "aguardando":
            pt["error"] = round(r["cases"] - obs, 1)
            if r["lower"] is not None and r["upper"] is not None:
                pt["in_band"] = bool(r["lower"] <= obs <= r["upper"])
            # o nível semanal só é comparável no modo autorregressivo (na leptospirose o
            # nível é dado pela soma de 4 semanas)
            if mode == "autoregressive" and r.get("endemic_q3") is not None:
                thr = pd.Series({"q1": r["endemic_q1"], "q2": r["endemic_q2"], "q3": r["endemic_q3"]})
                pt["risk_observed"] = classify(obs, thr)
        points.append(pt)

    evaluated = [p for p in points if p["status"] == "avaliada"]
    by_h: dict[int, list[dict]] = {}
    for p in evaluated:
        by_h.setdefault(p["horizon"], []).append(p)

    def metrics(ps: list[dict]) -> dict:
        err = np.array([p["error"] for p in ps], float)
        band = [p["in_band"] for p in ps if p["in_band"] is not None]
        risk = [p for p in ps if p["risk_observed"] not in (None, "indefinido")]
        alarm = [p for p in risk if p["risk_observed"] in ("alerta", "epidemia")]
        return {
            "n": len(ps),
            "mae": round(float(np.abs(err).mean()), 2) if len(err) else None,
            "bias": round(float(err.mean()), 2) if len(err) else None,
            "coverage80": round(sum(band) / len(band), 3) if band else None,
            "risk_hit": round(sum(p["risk"] == p["risk_observed"] for p in risk) / len(risk), 3) if risk else None,
            # das semanas que de fato ficaram em alerta/epidemia, quantas foram antecipadas
            "alarm_detected": (
                round(sum(p["risk"] in ("alerta", "epidemia") for p in alarm) / len(alarm), 3) if alarm else None
            ),
            "n_alarm": len(alarm),
        }

    return {
        "points": points,
        "overall": metrics(evaluated),
        "by_horizon": [{"horizon": h, **metrics(ps)} for h, ps in sorted(by_h.items())],
        "counts": {s: sum(p["status"] == s for p in points) for s in ("avaliada", "provisoria", "aguardando")},
    }


async def evaluation(db: AsyncSession, disease: str) -> dict:
    if disease not in SPECS:
        raise ValueError(f"Doença inválida: {disease}")
    a = await analyze(db, disease)
    q = await db.execute(
        select(ForecastLog).where(ForecastLog.disease == disease).order_by(ForecastLog.origin_week, ForecastLog.horizon)
    )
    logs = q.scalars().all()
    rows = [
        {
            c: getattr(r, c)
            for c in (
                "origin_week", "target_week", "horizon", "issued_at", "variant", "cases", "lower", "upper",
                "risk", "endemic_q1", "endemic_q2", "endemic_q3",
            )
        }
        for r in logs
    ]
    observed = {date.fromisoformat(s["week_start"]): s["cases"] for s in a["series"] if s.get("cases") is not None}
    last_week = date.fromisoformat(a["coverage"]["last_week"]) if a.get("coverage") else None
    mode = a["model"]["mode"]
    result = score(rows, observed, last_week, mode)
    # erro esperado pelo backtest, para comparar com o erro real
    chosen = a["model"]["chosen"]
    expected = {h["horizon"]: h.get(f"mae_{chosen}") for h in a["model"]["horizons"]}
    for m in result["by_horizon"]:
        m["mae_backtest"] = expected.get(m["horizon"] if mode == "autoregressive" else 0)
    return {
        "disease": disease,
        "label": a["label"],
        "cases_label": a["cases_label"],
        "mode": mode,
        "last_week": a["coverage"]["last_week"],
        "settle_weeks": SETTLE_WEEKS.get(mode, 0),
        "first_issue": rows[0]["origin_week"].isoformat() if rows else None,
        "issues": len({r["origin_week"] for r in rows}),
        "mae_backtest_overall": (
            None
            if not expected
            else round(float(np.mean([v for v in expected.values() if v is not None])), 2)
        ),
        **result,
    }
