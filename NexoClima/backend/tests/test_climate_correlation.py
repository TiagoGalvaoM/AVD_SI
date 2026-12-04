import numpy as np
import pandas as pd

from app.analytics import climate_correlation as cc
from app.analytics.climate_health import _woy


def _ar1(n, phi, rng):
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + rng.normal()
    return x


def test_effective_n_white_noise_close_to_n():
    rng = np.random.default_rng(0)
    n_eff = cc.effective_n(rng.normal(size=600), rng.normal(size=600))
    assert 450 < n_eff <= 600


def test_effective_n_shrinks_with_autocorrelation():
    rng = np.random.default_rng(1)
    x, y = _ar1(600, 0.95, rng), _ar1(600, 0.95, rng)
    # teoria: N* ≈ N (1 - φ²) / (1 + φ²) ≈ 15 → bem menor que N
    assert cc.effective_n(x, y) < 80


def test_spearman_eff_is_conservative_for_autocorrelated_noise():
    """Duas séries independentes e muito persistentes: o p-valor ingênuo daria falsos positivos."""
    rng = np.random.default_rng(2)
    false_pos = 0
    for _ in range(40):
        r = cc.spearman_eff(_ar1(500, 0.95, rng), _ar1(500, 0.95, rng))
        false_pos += r["p"] < 0.05
    assert false_pos <= 6  # ~5% esperado; o teste ingênuo passaria de 50%


def test_bh_qvalues_known_example():
    p = np.array([0.01, 0.04, 0.03, 0.20])
    q = cc.bh_qvalues(p)
    # ordem: 0.01→0.04, 0.03→0.06→min(0.06,0.0533)=0.0533, 0.04→0.0533, 0.20→0.20
    np.testing.assert_allclose(q, [0.04, 0.05333333, 0.05333333, 0.2], atol=1e-6)


def test_tier():
    assert cc.tier(0.001, 0.01) == "significativa"
    assert cc.tier(0.01, 0.2) == "indicio"
    assert cc.tier(0.3, 0.6) == "nao_significativa"


def test_grid_recovers_lag_on_synthetic_data():
    rng = np.random.default_rng(3)
    idx = pd.date_range("2015-01-04", periods=52 * 10, freq="7D")
    woy = _woy(idx)
    season = np.sin(2 * np.pi * (woy - 15) / 52)
    rain = np.exp(3 + season + rng.normal(0, 0.6, len(idx)))
    anom = pd.Series(np.log1p(rain), index=idx)
    anom = anom - anom.groupby(woy).transform("median")
    cases = np.expm1(2 + season + 0.8 * anom.shift(2).fillna(0) + rng.normal(0, 0.2, len(idx)))
    clim = pd.DataFrame(
        {"rain": rain, "heavy_days": 0.0, "temp": 27 + season, "temp_max": 30 + season, "humidity": 80.0},
        index=idx,
    )
    df = cc.build_frame(pd.Series(cases, index=idx), clim)
    best = cc.best_by_variable(cc.correlation_grid(df))
    assert best["rain"]["lag_adj"] == 2
    assert best["rain"]["sig_adj"]
    # temperatura só tem sazonalidade: correlação bruta alta, ajustada nula
    assert abs(best["temp"]["rho_raw"]) > 0.5
    assert not best["temp"]["sig_adj"]


def test_partial_removes_confounded_association():
    """x só se associa a y por causa de z: o ρ parcial deve cair para ~0."""
    rng = np.random.default_rng(7)
    z = rng.normal(size=600)
    x = 0.8 * z + 0.6 * rng.normal(size=600)
    y = 0.8 * z + 0.6 * rng.normal(size=600)
    simple = cc.spearman_eff(x, y)
    part = cc.partial_spearman(x, y, z[:, None])
    assert simple["rho"] > 0.5
    assert abs(part["rho"]) < 0.1
    assert part["p"] > 0.05


def test_partial_keeps_own_effect():
    """x tem efeito próprio em y além de z: o ρ parcial continua relevante e significativo."""
    rng = np.random.default_rng(11)
    z = rng.normal(size=600)
    x = 0.5 * z + rng.normal(size=600)
    y = 0.6 * x + 0.6 * z + rng.normal(size=600)
    part = cc.partial_spearman(x, y, z[:, None])
    assert part["rho"] > 0.3
    assert part["p"] < 0.001


def test_partial_annual_uses_plain_n():
    rng = np.random.default_rng(3)
    x, y, z = rng.normal(size=(3, 11))
    part = cc.partial_spearman(x, y, z[:, None], autocorr=False)
    assert part["n_eff"] == 11.0
