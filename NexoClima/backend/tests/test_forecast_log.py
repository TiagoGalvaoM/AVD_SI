from datetime import date, timedelta

from app.analytics import forecast_log as fl


def _row(target: date, h: int, cases: float, lo: float, hi: float, risk: str = "esperado"):
    return {
        "origin_week": target - timedelta(weeks=h),
        "target_week": target,
        "horizon": h,
        "issued_at": None,
        "variant": "rain",
        "cases": cases,
        "lower": lo,
        "upper": hi,
        "risk": risk,
        "endemic_q1": 10.0,
        "endemic_q2": 20.0,
        "endemic_q3": 30.0,
    }


def test_status_and_metrics_autoregressive():
    last = date(2026, 11, 22)
    old = last - timedelta(weeks=5)
    recent = last - timedelta(weeks=1)
    future = last + timedelta(weeks=2)
    rows = [
        _row(old, 1, 25.0, 15.0, 35.0, "alerta"),  # obs 28 -> erro -3, na faixa, nível alerta: acerto
        _row(old, 4, 10.0, 5.0, 20.0, "esperado"),  # obs 28 -> erro -18, fora da faixa, alarme perdido
        _row(recent, 1, 50.0, 40.0, 60.0),  # dentro da janela de revisão: provisória
        _row(future, 2, 40.0, 30.0, 50.0),  # ainda sem dado
    ]
    observed = {old: 28.0, recent: 45.0}
    r = fl.score(rows, observed, last, "autoregressive")
    assert r["counts"] == {"avaliada": 2, "provisoria": 1, "aguardando": 1}
    o = r["overall"]
    assert o["n"] == 2
    assert o["mae"] == 10.5
    assert o["bias"] == -10.5
    assert o["coverage80"] == 0.5
    assert o["risk_hit"] == 0.5
    assert o["n_alarm"] == 2 and o["alarm_detected"] == 0.5
    assert [m["horizon"] for m in r["by_horizon"]] == [1, 4]


def test_climate_driven_has_no_weekly_risk_and_no_settle_window():
    last = date(2026, 9, 6)
    rows = [_row(last, 1, 3.0, 1.0, 8.0, "alerta")]
    r = fl.score(rows, {last: 2.0}, last, "climate_driven")
    p = r["points"][0]
    assert p["status"] == "avaliada"
    assert p["risk_observed"] is None
    assert r["overall"]["risk_hit"] is None
    assert p["in_band"] is True


def test_rows_from_analysis_keeps_normal_scenario():
    a = {
        "disease": "dengue",
        "model": {"chosen": "rain"},
        "projection": {
            "origin_week": "2026-11-22",
            "mode": "autoregressive",
            "scenarios": {
                "normal": [{"horizon": 1, "week_start": "2026-11-29", "cases": 60.6, "lower": 47.1, "upper": 81.0,
                            "risk": "alerta", "endemic_q1": 40, "endemic_q2": 56, "endemic_q3": 97.5,
                            "rain_accumulated_mm": 16.0}],
                "wet": [{"horizon": 1, "week_start": "2026-11-29", "cases": 99}],
            },
        },
    }
    rows = fl.rows_from_analysis(a)
    assert len(rows) == 1
    assert rows[0]["origin_week"] == date(2026, 11, 22) and rows[0]["cases"] == 60.6 and rows[0]["rain_mm"] == 16.0
