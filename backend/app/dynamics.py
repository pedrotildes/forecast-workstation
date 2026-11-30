"""Dynamic and thermodynamic diagnostics on lat/lon grids, computed with MetPy.

Thin wrappers around :mod:`metpy.calc` for the 2-D (lat, lon) and 3-D (level, lat, lon)
numpy arrays the rest of the application uses: SI inputs (m/s, K, geopotential height in m,
pressure in hPa), latitudes and longitudes ascending, and plain numpy arrays out in the units
each function names. Grid spacings come from :func:`metpy.calc.lat_lon_grid_deltas`.
"""
from __future__ import annotations

from functools import lru_cache

import metpy.calc as mpcalc
import numpy as np
from metpy.units import units
from scipy.ndimage import gaussian_filter

G = 9.80665
TROPICS = 10.0          # |lat| below which geostrophic quantities are masked


# ------------------------------------------------------------------ grid
@lru_cache(maxsize=32)
def _deltas(ny, nx, la0, la1, lo0, lo1):
    lats = np.linspace(la0, la1, ny)
    lons = np.linspace(lo0, lo1, nx)
    dx, dy = mpcalc.lat_lon_grid_deltas(lons, lats)
    return dx, dy


def grid_deltas(lats, lons):
    """(dx, dy) as pint quantities in metres for a regular, ascending lat/lon grid."""
    lats, lons = np.asarray(lats, float), np.asarray(lons, float)
    return _deltas(len(lats), len(lons), round(float(lats[0]), 6), round(float(lats[-1]), 6),
                   round(float(lons[0]), 6), round(float(lons[-1]), 6))


def _lat2d(lats, lons):
    return np.repeat(np.asarray(lats, float)[:, None], len(lons), axis=1)


def _q(a, u):
    return np.asarray(a, np.float64) * units(u)


def smooth(a, sigma_025: float, lats) -> np.ndarray:
    """Gaussian smoothing with ``sigma_025`` grid points on a 0.25° grid, scaled to the grid's
    resolution (the same rule as ``products.evaluate``); NaNs are kept."""
    a = np.asarray(a, np.float64)
    if not sigma_025:
        return a
    lats = np.asarray(lats, float)
    res = abs(float(lats[1] - lats[0])) if len(lats) > 1 else 0.25
    sigma = sigma_025 * max(1.0, 0.25 / res)
    nan = np.isnan(a)
    fill = np.nanmean(a) if (~nan).any() else 0.0
    out = gaussian_filter(np.where(nan, fill, a), sigma, mode="nearest")
    out[nan] = np.nan
    return out


# ------------------------------------------------------------------ kinematics
def rel_vorticity(u, v, lats, lons) -> np.ndarray:
    dx, dy = grid_deltas(lats, lons)
    return mpcalc.vorticity(_q(u, "m/s"), _q(v, "m/s"), dx=dx, dy=dy).m_as("1/s")


def abs_vorticity(u, v, lats, lons) -> np.ndarray:
    dx, dy = grid_deltas(lats, lons)
    lat = _lat2d(lats, lons) * units.degree
    return mpcalc.absolute_vorticity(_q(u, "m/s"), _q(v, "m/s"), dx=dx, dy=dy,
                                     latitude=lat).m_as("1/s")


def divergence(u, v, lats, lons) -> np.ndarray:
    dx, dy = grid_deltas(lats, lons)
    return mpcalc.divergence(_q(u, "m/s"), _q(v, "m/s"), dx=dx, dy=dy).m_as("1/s")


def advection(s, u, v, lats, lons) -> np.ndarray:
    """−V·∇s in [s]/s (positive where higher values are being advected in)."""
    dx, dy = grid_deltas(lats, lons)
    out = mpcalc.advection(_q(s, "dimensionless"), _q(u, "m/s"), _q(v, "m/s"), dx=dx, dy=dy)
    return out.m_as("1/s")


def _mask_tropics(a, lats, lons):
    a = np.array(a, np.float64)
    a[np.abs(_lat2d(lats, lons)) < TROPICS] = np.nan
    return a


def geostrophic(gh, lats, lons):
    """Geostrophic wind (m/s) from geopotential height (m); NaN where |lat| < 10°."""
    dx, dy = grid_deltas(lats, lons)
    lat = _lat2d(lats, lons) * units.degree
    with np.errstate(divide="ignore", invalid="ignore"):
        ug, vg = mpcalc.geostrophic_wind(_q(gh, "m"), dx=dx, dy=dy, latitude=lat)
    return _mask_tropics(ug.m_as("m/s"), lats, lons), _mask_tropics(vg.m_as("m/s"), lats, lons)


def ageostrophic(gh, u, v, lats, lons):
    """Ageostrophic wind (m/s) = V − Vg; NaN where |lat| < 10°."""
    ug, vg = geostrophic(gh, lats, lons)
    return np.asarray(u, np.float64) - ug, np.asarray(v, np.float64) - vg


def q_vector(u, v, t, p_hpa, lats, lons):
    """Q-vector components (m² kg⁻¹ s⁻¹), MetPy's default static stability."""
    dx, dy = grid_deltas(lats, lons)
    q1, q2 = mpcalc.q_vector(_q(u, "m/s"), _q(v, "m/s"), _q(t, "K"), float(p_hpa) * units.hPa,
                             dx=dx, dy=dy)
    return q1.m_as("m^2/kg/s"), q2.m_as("m^2/kg/s")


def qvec_forcing(q1, q2, lats, lons) -> np.ndarray:
    """−2∇·Q (m kg⁻¹ s⁻¹): positive where ascent is forced."""
    dx, dy = grid_deltas(lats, lons)
    d = mpcalc.divergence(_q(q1, "m^2/kg/s"), _q(q2, "m^2/kg/s"), dx=dx, dy=dy)
    return -2.0 * d.m_as("m/kg/s")


def frontogenesis(theta, u, v, lats, lons) -> np.ndarray:
    """Petterssen frontogenesis (K m⁻¹ s⁻¹): positive = front strengthening."""
    dx, dy = grid_deltas(lats, lons)
    return mpcalc.frontogenesis(_q(theta, "K"), _q(u, "m/s"), _q(v, "m/s"),
                                dx=dx, dy=dy).m_as("K/m/s")
