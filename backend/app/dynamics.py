"""Dynamic and thermodynamic diagnostics on lat/lon grids, computed with MetPy.

Thin wrappers around :mod:`metpy.calc` for the 2-D (lat, lon) and 3-D (level, lat, lon)
numpy arrays the rest of the application uses: SI inputs (m/s, K, geopotential height in m,
pressure in hPa), latitudes and longitudes ascending, and plain numpy arrays out in the units
each function names. Derivatives use MetPy's nominal lat/lon spacings with the geographic CRS,
so the spherical map-factor terms are included.
"""
from __future__ import annotations

import inspect
from functools import lru_cache

import metpy.calc as mpcalc
import numpy as np
from metpy.calc.tools import nominal_lat_lon_grid_deltas
from metpy.units import units
from pyproj import CRS
from scipy.ndimage import gaussian_filter

G = 9.80665
TROPICS = 10.0          # |lat| below which geostrophic quantities are masked
_CRS = CRS("EPSG:4326")


# ------------------------------------------------------------------ grid
@lru_cache(maxsize=32)
def _grid(ny, nx, la0, la1, lo0, lo1):
    lats = np.linspace(la0, la1, ny)
    lons = np.linspace(lo0, lo1, nx)
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    ndx, ndy = nominal_lat_lon_grid_deltas(lons * units.degree, lats * units.degree)
    # nominal spacings + the geographic CRS: MetPy applies the full spherical map-factor
    # corrections (u·tanφ/R terms), matching the analytic solutions on the sphere
    return {"dx": ndx, "dy": ndy, "latitude": LA * units.degree, "longitude": LO * units.degree,
            "crs": _CRS}


def grid_kw(lats, lons) -> dict:
    """Keyword arguments (dx, dy, latitude, longitude, crs) for MetPy's horizontal derivatives
    on a regular, ascending lat/lon grid."""
    lats, lons = np.asarray(lats, float), np.asarray(lons, float)
    return _grid(len(lats), len(lons), round(float(lats[0]), 6), round(float(lats[-1]), 6),
                 round(float(lons[0]), 6), round(float(lons[-1]), 6))


@lru_cache(maxsize=64)
def _accepts(func) -> frozenset:
    return frozenset(inspect.signature(func).parameters)


def _call(func, *args, lats, lons, **extra):
    kw = grid_kw(lats, lons)
    ok = _accepts(func)
    return func(*args, **{k: v for k, v in kw.items() if k in ok}, **extra)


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
    return _call(mpcalc.vorticity, _q(u, "m/s"), _q(v, "m/s"), lats=lats, lons=lons).m_as("1/s")


def abs_vorticity(u, v, lats, lons) -> np.ndarray:
    return _call(mpcalc.absolute_vorticity, _q(u, "m/s"), _q(v, "m/s"),
                 lats=lats, lons=lons).m_as("1/s")


def divergence(u, v, lats, lons) -> np.ndarray:
    return _call(mpcalc.divergence, _q(u, "m/s"), _q(v, "m/s"), lats=lats, lons=lons).m_as("1/s")


def advection(s, u, v, lats, lons) -> np.ndarray:
    """−V·∇s in [s]/s (positive where higher values are being advected in)."""
    out = _call(mpcalc.advection, _q(s, "dimensionless"), _q(u, "m/s"), _q(v, "m/s"),
                lats=lats, lons=lons)
    return out.m_as("1/s")


def _mask_tropics(a, lats, lons):
    a = np.array(a, np.float64)
    a[np.abs(_lat2d(lats, lons)) < TROPICS] = np.nan
    return a


def geostrophic(gh, lats, lons):
    """Geostrophic wind (m/s) from geopotential height (m); NaN where |lat| < 10°."""
    with np.errstate(divide="ignore", invalid="ignore"):
        ug, vg = _call(mpcalc.geostrophic_wind, _q(gh, "m"), lats=lats, lons=lons)
    return _mask_tropics(ug.m_as("m/s"), lats, lons), _mask_tropics(vg.m_as("m/s"), lats, lons)


def ageostrophic(gh, u, v, lats, lons):
    """Ageostrophic wind (m/s) = V − Vg; NaN where |lat| < 10°."""
    ug, vg = geostrophic(gh, lats, lons)
    return np.asarray(u, np.float64) - ug, np.asarray(v, np.float64) - vg


def q_vector(u, v, t, p_hpa, lats, lons):
    """Q-vector components (m² kg⁻¹ s⁻¹), MetPy's default static stability."""
    q1, q2 = _call(mpcalc.q_vector, _q(u, "m/s"), _q(v, "m/s"), _q(t, "K"),
                   float(p_hpa) * units.hPa, lats=lats, lons=lons)
    return q1.m_as("m^2/kg/s"), q2.m_as("m^2/kg/s")


def qvec_forcing(q1, q2, lats, lons) -> np.ndarray:
    """−2∇·Q (m kg⁻¹ s⁻¹): positive where ascent is forced."""
    d = _call(mpcalc.divergence, _q(q1, "m^2/kg/s"), _q(q2, "m^2/kg/s"), lats=lats, lons=lons)
    return -2.0 * d.m_as("m/kg/s")


def frontogenesis(theta, u, v, lats, lons) -> np.ndarray:
    """Petterssen frontogenesis (K m⁻¹ s⁻¹): positive = front strengthening."""
    return _call(mpcalc.frontogenesis, _q(theta, "K"), _q(u, "m/s"), _q(v, "m/s"),
                 lats=lats, lons=lons).m_as("K/m/s")


# ------------------------------------------------------------------ thermodynamics and PV
def theta(t, p_hpa) -> np.ndarray:
    """Potential temperature (K)."""
    return mpcalc.potential_temperature(float(p_hpa) * units.hPa, _q(t, "K")).m_as("K")


def theta_w(t, td_c, p_hpa) -> np.ndarray:
    """Wet-bulb potential temperature θw (°C)."""
    tw = mpcalc.wet_bulb_potential_temperature(float(p_hpa) * units.hPa, _q(t, "K"),
                                               _q(td_c, "degC"))
    return tw.m_as("degC")


def q_from_rh(t_k, rh_pct, p_hpa) -> np.ndarray:
    """Specific humidity (kg/kg) from relative humidity — the inverse of ``products.rh_from_q``."""
    tc = np.asarray(t_k, np.float64) - 273.15
    e = np.clip(np.asarray(rh_pct, np.float64), 0, 100) / 100 * 6.112 * np.exp(17.67 * tc / (tc + 243.5))
    return 0.622 * e / (np.asarray(p_hpa, np.float64) - 0.378 * e)


def pv_isobaric(th3, u3, v3, p3_hpa, lats, lons) -> np.ndarray:
    """Isobaric (baroclinic) Ertel PV in PVU at the middle of three levels.

    ``th3``, ``u3``, ``v3``: (3, lat, lon) at [below, level, above]; ``p3_hpa``: those levels."""
    P = np.asarray(p3_hpa, np.float64)[:, None, None] * units.hPa
    pv = _call(mpcalc.potential_vorticity_baroclinic, _q(th3, "K"), P, _q(u3, "m/s"),
               _q(v3, "m/s"), lats=lats, lons=lons)
    return pv[1].m_as("K*m^2/kg/s") * 1e6


# ------------------------------------------------------------------ moisture
def moisture_flux_convergence(q, u, v, lats, lons) -> np.ndarray:
    """−∇·(qV) in g kg⁻¹ (12 h)⁻¹: positive = convergence. ``q`` in kg/kg."""
    q = np.asarray(q, np.float64)
    d = divergence(q * np.asarray(u, np.float64), q * np.asarray(v, np.float64), lats, lons)
    return -d * 1000.0 * 43200.0


def ivt(q3, u3, v3, p_hpa, sp_hpa):
    """Integrated vapour transport (kg m⁻¹ s⁻¹): ∫ q·V dp / g over the given levels.

    Levels in decreasing pressure; the part of each layer below the surface (p > sp) is left
    out, the layer cut by the surface counting only from sp upwards."""
    P = np.asarray(p_hpa, np.float64)
    q3 = np.asarray(q3, np.float64)
    fu, fv = q3 * np.asarray(u3, np.float64), q3 * np.asarray(v3, np.float64)
    sp = np.asarray(sp_hpa, np.float64) if sp_hpa is not None else np.full(q3.shape[1:], np.inf)
    out_u = np.zeros(q3.shape[1:])
    out_v = np.zeros(q3.shape[1:])
    for k in range(len(P) - 1):
        p0, p1 = P[k], P[k + 1]                       # p0 > p1
        bot = np.minimum(p0, sp)
        dp = np.clip(bot - p1, 0, None)               # hPa of the layer above ground
        w = np.clip((p0 - bot) / (p0 - p1), 0, 1)     # where the bottom moved up to the surface
        for f, out in ((fu, out_u), (fv, out_v)):
            fb = f[k] + w * (f[k + 1] - f[k])
            out += np.nan_to_num(0.5 * (fb + f[k + 1]) * dp)
    return out_u * 100.0 / G, out_v * 100.0 / G


def apparent_temp(t2m_k, rh2m_pct, wind10_ms) -> np.ndarray:
    """Apparent temperature (°C): heat index when hot, wind chill when cold, else T."""
    ta = mpcalc.apparent_temperature(_q(t2m_k, "K"), _q(rh2m_pct, "percent"),
                                     _q(wind10_ms, "m/s"), mask_undefined=False)
    return np.asarray(ta.m_as("degC"), np.float64)
