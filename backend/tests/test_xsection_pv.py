import math
from pathlib import Path

import numpy as np

from app import xsection

FIXTURE = Path(__file__).parent / "fixtures" / "xsection_pv_golden.npy"
P = np.array([1000, 850, 700, 500, 300], dtype=float)


def _synthetic_grid():
    """Deterministic smooth 3-D fields on a 0.5° grid (a baroclinic zone with a trough)."""
    lats = np.arange(30, 50.01, 0.5)
    lons = np.arange(-10, 10.01, 0.5)
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    Pc = P[:, None, None]
    t = (288.0 - 0.006 * 8000 * np.log(1000 / Pc) - 0.6 * (LA - 40)
         + 3 * np.exp(-((LA - 40) ** 2 + (LO + 2) ** 2) / 20)).astype(np.float32)
    u = (10 + 25 * np.log(1000 / Pc) * np.exp(-((LA - 42) ** 2) / 30) * np.ones_like(LO)).astype(np.float32)
    v = (8 * np.sin(np.radians(LO * 9)) * np.log(1000 / Pc) * np.ones_like(LA)).astype(np.float32)
    gh = (8000 * np.log(1000 / Pc) * np.ones_like(LA)).astype(np.float32)
    rh = (60 + 30 * np.cos(np.radians(LO * 9)) * np.ones_like(Pc)).astype(np.float32)
    return {"lats": lats, "lons": lons, "levels": P, "t": t, "u": u, "v": v, "gh": gh, "rh": rh,
            "w": None, "sp": None, "msl": None}


def test_pv_at_rest_is_f_times_static_stability():
    lats = np.arange(30, 50.01, 0.5)
    lons = np.arange(-10, 10.01, 0.5)
    shape = (len(P), len(lats), len(lons))
    th = (300.0 * (1000.0 / P) ** 0.2)[:, None, None] * np.ones(shape)
    zero = np.zeros(shape)
    pv = xsection.ertel_pv(zero, zero, th, P, lats, lons)
    f = 2 * 7.292e-5 * np.sin(np.radians(lats))[None, :, None]
    dth_dp = np.gradient(th, P * 100.0, axis=0)
    expected = -9.80665 * f * dth_dp * 1e6
    np.testing.assert_allclose(pv, expected, rtol=1e-6)
    assert (pv > 0).all()


def test_compute_uses_ertel_pv():
    sec = xsection.compute(_synthetic_grid(), 32.0, -8.0, 48.0, 8.0)
    golden = np.load(FIXTURE)
    np.testing.assert_allclose(sec["pv"], golden, atol=1e-6)
    assert math.isfinite(float(np.nanmax(np.abs(sec["pv"]))))
