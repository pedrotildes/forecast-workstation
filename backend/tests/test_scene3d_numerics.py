import math

import numpy as np

from app import scene3d


def test_lat_row_anomaly_removes_meridional_gradient():
    lats = np.arange(30, 50.01, 1.0)
    nx = 20
    t = np.empty((3, len(lats), nx))
    t[:] = (250 + 0.5 * lats)[None, :, None]
    t[1, 10, 7] += 4.0
    a = scene3d.lat_row_anomaly(t)
    assert a.shape == t.shape
    far = np.ones_like(a, bool)
    far[1, 10, :] = False
    assert np.abs(a[far]).max() < 1e-9
    assert abs(a[1, 10, 7] - (4 - 4 / nx)) < 1e-9


def test_to_height_grid_linear_profile():
    P = np.array([1000, 925, 850, 700, 500, 300, 200], dtype=float)
    gh = (300 + 8000 * np.log(1000 / P))[:, None, None] * np.ones((1, 2, 3))
    field = gh / 1000.0
    z = scene3d.Z_LEVELS
    out = scene3d.to_height_grid(field, gh, z)
    assert out.shape == (len(z), 2, 3)
    inside = (z >= gh[0, 0, 0]) & (z <= gh[-1, 0, 0])
    np.testing.assert_allclose(out[inside], (z[inside] / 1000.0)[:, None, None] * np.ones((1, 2, 3)), atol=1e-3)
    assert np.isnan(out[z < gh[0, 0, 0]]).all()          # below the lowest level (z = 0)
    assert np.isnan(out[z > gh[-1, 0, 0]]).all()         # above 200 hPa


def test_coarsen_keeps_nan_mask_and_mean():
    a = np.full((2, 9, 11), 5.0)
    a[1, 2, 4] = np.nan
    c = scene3d.coarsen(a, 2)
    assert c.shape == (2, math.ceil(9 / 2), math.ceil(11 / 2))
    assert np.isnan(c[1, 1, 2])
    valid = ~np.isnan(c)
    assert valid.sum() == c.size - 1
    np.testing.assert_allclose(c[valid], 5.0, atol=1e-9)
    np.testing.assert_array_equal(scene3d.coarsen(a, 1)[~np.isnan(a)], a[~np.isnan(a)])


def test_terrain_hypsometric():
    msl = np.array([1013.0, 1013.0])
    t2m = np.array([288.15, 288.15])
    tm = 288.15 + 0.0065 * 1500 / 2
    sp = np.array([1013.0, 1013.0 * math.exp(-9.80665 * 1500 / (287.05 * tm))])
    h = scene3d.terrain_hypsometric(msl, sp, t2m)
    assert abs(h[0]) < 1e-6
    assert abs(h[1] - 1500) < 15


def test_to_height_grid_missing_level_no_extrapolation():
    gh = np.array([100.0, 800.0, np.nan, 3000.0, 5500.0])[:, None, None]
    field = np.array([1.0, 2.0, np.nan, 4.0, 5.5])[:, None, None]
    z = np.array([500.0, 2000.0, 5500.0, 6000.0, 8000.0], dtype=np.float32)
    out = scene3d.to_height_grid(field, gh, z)[:, 0, 0]
    np.testing.assert_allclose(out[:3], [1 + 400 / 700, 2 + 1200 / 2200 * 2, 5.5], atol=1e-6)
    assert np.isnan(out[3]) and np.isnan(out[4])        # above the top: no extrapolation
