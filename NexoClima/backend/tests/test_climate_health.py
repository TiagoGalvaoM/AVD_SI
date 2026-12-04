"""
Testes das funções puras da análise Chuva × Arboviroses (sem banco).
"""
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from app.analytics import climate_health as ch
from app.ingestion.infodengue_connector import epiweek
from app.transformation.infodengue_transformer import InfoDengueTransformer


# ------------------------------------------------------------------ epiweek
@pytest.mark.parametrize(
    "d, expected",
    [
        (date(2026, 11, 22), (2026, 47)),  # domingo, SE 47 (conferido na API InfoDengue)
        (date(2026, 11, 28), (2026, 47)),  # sábado da mesma SE
        (date(2026, 1, 4), (2026, 1)),
        (date(2025, 1, 1), (2025, 1)),  # SE 1/2025 começa em 29/12/2024
        (date(2024, 12, 29), (2025, 1)),
        (date(2021, 1, 2), (2020, 53)),  # 2020 teve 53 SEs
    ],
)
def test_epiweek(d, expected):
    assert epiweek(datetime(d.year, d.month, d.day)) == expected


def test_week_start_is_sunday():
    idx = ch.week_start(pd.to_datetime(["2026-11-22", "2026-11-25", "2026-11-28", "2026-11-29"]))
    assert [d.isoformat()[:10] for d in idx] == ["2026-11-22"] * 3 + ["2026-11-29"]


# ------------------------------------------------------- dados sintéticos
def synthetic_weekly(rain_drives_cases: bool, years: int = 9, seed: int = 0) -> pd.DataFrame:
    """Série semanal com sazonalidade; opcionalmente, casos respondem à chuva 4 semanas antes."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2015-01-04", periods=52 * years, freq="7D")
    woy = ch._woy(idx)
    season = np.sin(2 * np.pi * (woy - 10) / 52)
    rain = np.exp(3 + season + rng.normal(0, 0.5, len(idx)))
    log_cases = 3 + 0.8 * np.sin(2 * np.pi * (woy - 14) / 52) + rng.normal(0, 0.15, len(idx))
    if rain_drives_cases:
        anomaly = np.log(rain) - pd.Series(np.log(rain)).groupby(woy).transform("median").values
        log_cases += 0.9 * pd.Series(anomaly).rolling(4).mean().shift(4).fillna(0).values
    df = pd.DataFrame({"cases": np.expm1(log_cases), "rain": rain}, index=idx)
    df["woy"] = woy
    return df


def test_lag_profile_finds_driving_lag():
    weekly = synthetic_weekly(rain_drives_cases=True)
    prof = ch.lag_profile(weekly)
    assert len(prof) == 17
    # efeito real em lags 4–7 → a correlação dessazonalizada deve ser máxima ali
    best = max(prof, key=lambda r: r["rho_adjusted"])
    assert 3 <= best["lag_weeks"] <= 8
    assert best["rho_adjusted"] > 0.3


def test_lag_profile_no_signal_when_independent():
    weekly = synthetic_weekly(rain_drives_cases=False)
    prof = ch.lag_profile(weekly)
    assert max(abs(r["rho_adjusted"]) for r in prof) < 0.15


def test_ridge_recovers_linear_relation():
    rng = np.random.default_rng(1)
    X = pd.DataFrame({"a": rng.normal(size=300), "b": rng.normal(size=300)})
    y = 2 + 3 * X["a"] - 1 * X["b"]
    m = ch.Ridge.fit(X, y, lam=1e-6)
    np.testing.assert_allclose(m.predict(X), y.values, atol=1e-3)


def test_backtest_beats_persistence_on_seasonal_series():
    weekly = synthetic_weekly(rain_drives_cases=False, seed=3)
    bt = ch.backtest(weekly, 8, "base")
    assert bt["n"] > 50
    assert bt["mae"] < ch.persistence_mae(weekly, 8)


def test_rain_features_only_active_in_transmission_months():
    weekly = synthetic_weekly(rain_drives_cases=False)
    f = ch.rain_features(weekly, h=4).dropna()
    off = f[~np.isin(f.index.month, ch.TRANSMISSION_MONTHS)]
    assert (off == 0).all().all()
    on = f[np.isin(f.index.month, ch.TRANSMISSION_MONTHS)]
    assert on["rain_past"].abs().sum() > 0


def test_classify_against_endemic_channel():
    thr = pd.Series({"q1": 10.0, "q2": 20.0, "q3": 40.0})
    assert ch.classify(5, thr) == "baixo"
    assert ch.classify(15, thr) == "esperado"
    assert ch.classify(30, thr) == "alerta"
    assert ch.classify(80, thr) == "epidemia"
    assert ch.classify(5, None) == "indefinido"


# ------------------------------------------------------------ transformer
def test_infodengue_transformer_marks_observed_and_maps_fields():
    payload = {
        "data": {
            "dengue": [
                {
                    "SE": 202647,
                    "data_iniSE": 1795305600000,  # 2026-11-22T00:00Z
                    "casos_est": 58.0,
                    "casos": 0,
                    "nivel": 2,
                    "Rt": 0.53,
                    "tempmed": "28.27",
                    "umidmed": None,
                }
            ]
        }
    }
    ids = {"dengue_casos_est": 1, "dengue_casos": 2, "dengue_nivel_alerta": 3, "dengue_rt": 4, "temp_media_epi": 5}
    out = InfoDengueTransformer().transform(payload, 9, ids, 1, "raw")
    by_ind = {m["indicator_id"]: m for m in out}
    assert set(by_ind) == {1, 2, 3, 4, 5}
    assert all(m["measurement_type"] == "observed" for m in out)
    assert by_ind[1]["reference_time"].isoformat() == "2026-11-22T00:00:00+00:00"
    assert by_ind[3]["metadata"]["nivel_color"] == "amarelo"
    assert by_ind[5]["value"] == pytest.approx(28.27)


def test_epiweek_start_roundtrip():
    from app.ingestion.infodengue_connector import epiweek_start

    for y, w in [(2024, 1), (2025, 1), (2026, 47), (2020, 53)]:
        start = epiweek_start(y, w)
        assert start.weekday() == 6  # domingo
        assert epiweek(start) == (y, w)


# ------------------------------------------------------- anomalias climatológicas
def _daily(values_by_year: dict[int, float], noise: float = 0.0) -> pd.Series:
    rng = np.random.default_rng(0)
    parts = []
    for y, base in values_by_year.items():
        idx = pd.date_range(f"{y}-01-01", f"{y}-12-31", freq="D")
        parts.append(pd.Series(base + rng.gamma(1.0, 3.0, len(idx)) * (noise > 0), index=idx))
    return pd.concat(parts)


def test_climatology_sample_uses_only_past_years_same_season():
    from app.analytics.climate_anomalies import climatology_sample

    s = _daily({2020: 1.0, 2021: 2.0, 2022: 3.0})
    sample = climatology_sample(s, pd.Timestamp("2022-06-15"), weekly=False)
    assert len(sample) == 2 * 31  # 2 anos × (±15 dias)
    assert set(np.unique(sample)) == {1.0, 2.0}


def test_small_rain_is_not_an_anomaly_but_record_rain_is_critical():
    from app.analytics.climate_anomalies import evaluate

    sample = np.r_[np.zeros(300), np.random.default_rng(1).gamma(1.0, 4.0, 200)]
    assert evaluate(0.8, sample, "rain") is None  # o caso que antes era "crítico"
    big = evaluate(float(sample.max()) + 20, sample, "rain")
    assert big and big["severity"] == "crítica"


def test_temperature_uses_zscore_both_directions():
    from app.analytics.climate_anomalies import evaluate

    sample = np.random.default_rng(2).normal(27, 0.5, 400)
    assert evaluate(27.3, sample, "temp") is None
    hot = evaluate(28.6, sample, "temp")
    assert hot and hot["severity"] == "crítica" and hot["direction"] == "acima"
    cold = evaluate(25.9, sample, "temp")
    assert cold and cold["direction"] == "abaixo"


def test_consecutive_anomalies_become_one_episode():
    from app.analytics.climate_anomalies import group_episodes

    def hit(day, v, sev):
        return {"timestamp": f"2026-11-{day:02d}T00:00:00", "value": v, "severity": sev,
                "reference_mean": 26.6, "direction": "acima"}

    eps = group_episodes([hit(1, 28.0, "moderada"), hit(2, 28.9, "crítica"), hit(3, 28.1, "alta"),
                          hit(10, 28.2, "alta")], max_gap_days=1)
    assert len(eps) == 2
    first = eps[0]
    assert first["count"] == 3 and first["timestamp"].startswith("2026-11-01")
    assert first["end"].startswith("2026-11-03")
    assert first["value"] == 28.9 and first["severity"] == "crítica"


# ------------------------------------------------- variantes, modo clima, risco
def test_choose_variant_requires_minimum_gain():
    v, imp = ch.choose_variant({"base": 100, "rain": 99.5, "temp": 97, "both": 96})
    assert v == "both" and imp["rain"] == pytest.approx(0.5)
    v, _ = ch.choose_variant({"base": 100, "rain": 99.5, "temp": 101, "both": 100.2})
    assert v == "base"


def test_temp_feature_is_seasonal_anomaly():
    weekly = synthetic_weekly(rain_drives_cases=False)
    weekly["temp"] = 26 + 2 * np.sin(2 * np.pi * weekly["woy"] / 52)  # só sazonalidade
    weekly.loc[weekly.index[-10:], "temp"] += 1.5  # onda de calor no fim
    f = ch.temp_feature(weekly).dropna()
    assert f.iloc[:-12].abs().max() < 0.3  # resíduo da aproximação de semana do ano
    assert f.iloc[-1] > 1.0


def test_climate_driven_model_uses_contemporaneous_rain():
    """Leptospirose sintética: casos respondem à chuva da própria semana e da anterior."""
    weekly = synthetic_weekly(rain_drives_cases=False, seed=5)
    rng = np.random.default_rng(5)
    r = np.log(weekly["rain"])
    anom = r - r.groupby(weekly["woy"]).transform("median")
    weekly["cases"] = np.expm1(1.2 + 0.6 * anom + 0.4 * anom.shift(1).fillna(0) + rng.normal(0, 0.1, len(weekly)))
    weekly["temp"] = 27.0
    spec = ch.SPECS["leptospirose"]
    mae_base = ch.backtest(weekly, 0, "base", spec)["mae"]
    mae_rain = ch.backtest(weekly, 0, "rain", spec)["mae"]
    assert mae_rain < 0.8 * mae_base


def test_endemic_thresholds_on_rolling_window():
    idx = pd.date_range("2015-01-04", periods=52 * 8, freq="7D")
    weekly = pd.DataFrame({"cases": 1.0, "woy": ch._woy(idx)}, index=idx)
    assert ch.endemic_thresholds(weekly).q2.median() == 1.0
    assert ch.endemic_thresholds(weekly, window=4).q2.median() == 4.0
