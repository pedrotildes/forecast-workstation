import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from app import dynamics

R = 6371000.0
OMEGA = 7.292e-5
G = 9.80665
LATS = np.arange(30, 60.01, 0.25)
LONS = np.arange(-30, 10.01, 0.25)
LA, LO = np.meshgrid(LATS, LONS, indexing="ij")


def _local_xy(lat0=45.0, lon0=-10.0):
    x = R * np.cos(np.radians(LA)) * np.radians(LO - lon0)      # metric distance along each parallel
    y = R * np.radians(LA - lat0)
    return x, y


def _sph_xy(lat0=45.0, lon0=-10.0):
    """X, Y such that (−ω·Y, ω·X) has vorticity exactly 2ω and (−D·X, −D·Y) divergence exactly
    −2D on the sphere (spherical operators with the tanφ/R terms)."""
    phi, phi0 = np.radians(LA), np.radians(lat0)
    X = R * np.cos(phi) * np.radians(LO - lon0)
    Y = R * (np.sin(phi) - np.sin(phi0)) / np.cos(phi)
    return X, Y


def _interior(a, n=4):
    return a[n:-n, n:-n]


# ------------------------------------------------------------------ Task 1: kinematics
def test_rel_vorticity_solid_rotation():
    w0 = 1e-5
    x, y = _sph_xy()
    z = dynamics.rel_vorticity(-w0 * y, w0 * x, LATS, LONS)
    near = np.hypot(x, y) < 300e3
    np.testing.assert_allclose(z[near], 2 * w0, rtol=0.02)


def test_abs_vorticity_at_rest_is_f():
    zero = np.zeros_like(LA)
    eta = dynamics.abs_vorticity(zero, zero, LATS, LONS)
    np.testing.assert_allclose(eta, 2 * OMEGA * np.sin(np.radians(LA)), rtol=1e-4)


def test_advection_sign():
    adv = dynamics.advection(LA.copy(), np.zeros_like(LA), np.full_like(LA, 10.0), LATS, LONS)
    assert (_interior(adv) < 0).all()


def test_geostrophic_masks_tropics():
    lats = np.arange(0, 30.01, 0.5)
    lons = np.arange(-20, 0.01, 0.5)
    la, lo = np.meshgrid(lats, lons, indexing="ij")
    gh = 5500 + 50 * np.sin(np.radians(lo * 8)) * np.cos(np.radians(la * 6))
    ug, vg = dynamics.geostrophic(gh, lats, lons)
    assert np.isnan(ug[np.abs(la) < 10]).all() and np.isnan(vg[np.abs(la) < 10]).all()
    assert np.isfinite(ug[la >= 10]).all()


def test_geostrophic_of_zonal_gh_gradient():
    _, y = _local_xy(lat0=45.0)
    gh = 5500 - 0.01 * y
    ug, vg = dynamics.geostrophic(gh, LATS, LONS)
    f = 2 * OMEGA * np.sin(np.radians(LA))
    np.testing.assert_allclose(_interior(ug), _interior(G * 0.01 / f), rtol=0.03)
    assert np.abs(_interior(vg)).max() < 0.05


def test_frontogenesis_pure_deformation():
    D = 1e-5
    x, y = _local_xy()
    th = 300 - 2e-5 * y
    F = dynamics.frontogenesis(th, D * x, -D * y, LATS, LONS)
    near = (np.hypot(x, y) < 500e3)
    assert (F[near] > 0).all()
    # stretching deformation 2D along the isentropes, β = 0: F = ½·|∇θ|·2D = |∇θ|·D
    np.testing.assert_allclose(F[near], 2e-5 * D, rtol=0.10)


def test_qvec_forcing_finite_and_shape():
    from test_xsection_pv import _synthetic_grid
    g = _synthetic_grid()
    k = list(g["levels"]).index(700)
    q1, q2 = dynamics.q_vector(g["u"][k], g["v"][k], g["t"][k], 700.0, g["lats"], g["lons"])
    fq = dynamics.qvec_forcing(q1, q2, g["lats"], g["lons"])
    assert fq.shape == g["t"][k].shape
    assert np.isfinite(_interior(fq, 2)).all()


def test_smooth_scales_with_resolution():
    rng = np.random.default_rng(0)
    fine = np.arange(40, 45.001, 0.0625)
    coarse = np.arange(40, 45.001, 0.25)
    a_f = rng.standard_normal((len(fine), len(fine)))
    a_c = rng.standard_normal((len(coarse), len(coarse)))
    s_f = dynamics.smooth(a_f, 1.0, fine).std() / a_f.std()
    s_c = dynamics.smooth(a_c, 1.0, coarse).std() / a_c.std()
    assert s_f <= s_c


def test_smooth_keeps_nan():
    a = np.ones((20, 20))
    a[5, 5] = np.nan
    out = dynamics.smooth(a, 1.0, np.arange(40, 45, 0.25))
    assert np.isnan(out[5, 5]) and np.isfinite(out[6, 6])


# ------------------------------------------------------------------ Task 2: thermodynamics, PV, moisture
def test_theta_w_equals_t_at_1000_saturated():
    tw = dynamics.theta_w(np.array([285.0]), np.array([285.0 - 273.15]), 1000.0)
    np.testing.assert_allclose(tw, 285.0 - 273.15, atol=0.05)


def test_pv_at_rest():
    P = np.array([850.0, 700.0, 500.0])
    th = (300.0 + 0.05 * (1000.0 - P))[:, None, None] * np.ones((3,) + LA.shape)
    zero = np.zeros_like(th)
    pv = dynamics.pv_isobaric(th, zero, zero, P, LATS, LONS)
    f = 2 * OMEGA * np.sin(np.radians(LA))
    expected = G * f * 0.05 / 100.0 * 1e6          # −g·f·∂θ/∂p, ∂θ/∂p = −0.05 K/hPa
    assert pv.shape == LA.shape
    np.testing.assert_allclose(pv, expected, rtol=0.02)
    assert (pv > 0).all()


def _profile(val):
    P = np.array([1000.0, 925.0, 850.0, 700.0, 500.0, 300.0])
    return P, np.full((len(P),) + LA.shape, val)


def test_ivt_uniform_profile():
    P, q = _profile(0.005)
    _, u = _profile(10.0)
    _, v = _profile(0.0)
    iu, iv = dynamics.ivt(q, u, v, P, np.full(LA.shape, 1013.0))
    np.testing.assert_allclose(iu, 0.005 * 10 * 70000 / G, rtol=1e-6)
    np.testing.assert_allclose(iv, 0.0, atol=1e-9)


def test_ivt_ignores_levels_below_ground():
    P, q = _profile(0.005)
    _, u = _profile(10.0)
    iu, _ = dynamics.ivt(q, u, np.zeros_like(u), P, np.full(LA.shape, 800.0))
    np.testing.assert_allclose(iu, 0.005 * 10 * (80000 - 30000) / G, rtol=0.02)


def test_mfc_sign():
    D = 1e-5
    x, y = _sph_xy()
    mfc = dynamics.moisture_flux_convergence(np.full_like(LA, 0.008), -D * x, -D * y, LATS, LONS)
    assert (_interior(mfc) > 0).all()
    np.testing.assert_allclose(_interior(mfc), 0.008 * 2 * D * 1000 * 43200, rtol=0.05)


def test_q_from_rh_roundtrip():
    from app.products import rh_from_q
    t = np.array([280.0])
    q = dynamics.q_from_rh(t, np.array([70.0]), 850.0)
    np.testing.assert_allclose(rh_from_q(t, q, 850.0), 70.0, atol=0.5)


def test_apparent_temp_mild_is_t():
    ta = dynamics.apparent_temp(np.array([288.15]), np.array([50.0]), np.array([2.0]))
    np.testing.assert_allclose(ta, 15.0, atol=0.1)


def test_theta():
    np.testing.assert_allclose(dynamics.theta(np.array([280.0]), 1000.0), 280.0, rtol=1e-6)
