"""3-D model of a depression (Casos → «Modelo 3D»).

The analysis fields of one instant are read as (level, lat, lon) cubes, derived quantities are
computed on the model grid (temperature anomaly against the mean of each latitude row,
isobaric Ertel PV, wind speed), the grid is coarsened to ~0.5° and every column is
resampled to a regular grid in geometric height (0–16 km every 500 m) using the geopotential
height of each level. The result is sent to the browser as one binary «FW3D» frame per
instant (see :func:`encode_frame`), where Three.js builds the scene.
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter

Z_LEVELS = np.arange(0, 16001, 500, dtype=np.float32)
GRID_DEG = 0.5
SHEET_LEVELS = (850, 500, 300)
SCENE_VERSION = 1

RD = 287.05
G = 9.80665


# ------------------------------------------------------------------ numerics
def lat_row_anomaly(a: np.ndarray) -> np.ndarray:
    """(level, lat, lon) minus the mean of each latitude row (removes the north–south gradient)."""
    a = np.asarray(a, float)
    return a - np.nanmean(a, axis=-1, keepdims=True)


def _fill(a: np.ndarray) -> np.ndarray:
    """NaN replaced by the mean of their 2-D slice (for smoothing only)."""
    flat = a.reshape((-1,) + a.shape[-2:]).copy()
    for s in flat:
        m = np.isnan(s)
        if m.any() and not m.all():
            s[m] = np.nanmean(s)
    return flat.reshape(a.shape)


def coarsen(a: np.ndarray, factor: int) -> np.ndarray:
    """Gaussian smoothing (σ = factor/2 grid points) on the last two axes, then every
    ``factor``-th point; points that were NaN stay NaN."""
    a = np.asarray(a, float)
    if factor <= 1:
        return a.copy()
    nan = np.isnan(a)
    sigma = (0,) * (a.ndim - 2) + (factor / 2, factor / 2)
    out = gaussian_filter(_fill(a), sigma, mode="nearest")[..., ::factor, ::factor]
    out[nan[..., ::factor, ::factor]] = np.nan
    return out


def to_height_grid(field: np.ndarray, gh: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Resample (level, lat, lon) to (len(z), lat, lon), linearly in height, column by column,
    with the geopotential height ``gh`` of each level; NaN outside each column's range.
    Interior levels missing from a column are bridged linearly; nothing is extrapolated."""
    f = np.array(field, float)
    h = np.array(gh, float)
    if np.nanmean(h[0]) > np.nanmean(h[-1]):          # make height increase with the index
        f, h = f[::-1].copy(), h[::-1].copy()
    L = h.shape[0]
    bad = ~(np.isfinite(h) & np.isfinite(f))
    if bad.any():
        h[bad] = np.nan
        f[bad] = np.nan
        lev = np.arange(L)
        for j, i in zip(*np.where(bad.any(axis=0))):
            ok = ~bad[:, j, i]
            if ok.sum() < 2:
                continue
            inner = (lev > lev[ok][0]) & (lev < lev[ok][-1]) & ~ok
            h[inner, j, i] = np.interp(lev[inner], lev[ok], h[ok, j, i])
            f[inner, j, i] = np.interp(lev[inner], lev[ok], f[ok, j, i])
    idx = np.arange(L)[:, None, None]
    out = np.full((len(z),) + h.shape[1:], np.nan)
    for n, zz in enumerate(np.asarray(z, float)):
        with np.errstate(invalid="ignore"):
            k = np.where(h <= zz, idx, -1).max(axis=0)   # last level at or below zz
        found = k >= 0
        k = np.clip(k, 0, L - 2)
        h0 = np.take_along_axis(h, k[None], 0)[0]
        h1 = np.take_along_axis(h, (k + 1)[None], 0)[0]
        f0 = np.take_along_axis(f, k[None], 0)[0]
        f1 = np.take_along_axis(f, (k + 1)[None], 0)[0]
        with np.errstate(invalid="ignore", divide="ignore"):
            w = (zz - h0) / (h1 - h0)
            v = f0 + w * (f1 - f0)
            ok = found & np.isfinite(v) & (w >= 0) & (w <= 1)
        out[n] = np.where(ok, v, np.nan)
    return out


def terrain_hypsometric(msl_hpa: np.ndarray, sp_hpa: np.ndarray, t2m_k: np.ndarray) -> np.ndarray:
    """Surface height (m) from mean-sea-level and surface pressure (hypsometric equation, mean
    layer temperature = T2m + half the standard lapse over the layer)."""
    msl, sp, t2m = (np.asarray(x, float) for x in (msl_hpa, sp_hpa, t2m_k))
    tm = t2m
    h = np.zeros_like(msl)
    for _ in range(2):
        with np.errstate(invalid="ignore", divide="ignore"):
            h = RD * tm / G * np.log(msl / sp)
        tm = t2m + 0.0065 * h / 2
    return np.maximum(h, 0.0)


# ------------------------------------------------------------------ FW3D frame format (v1)
_NAN_Q = 65535


def encode_frame(header: dict, arrays: dict) -> bytes:
    """``FW3D`` + uint32 LE header length + JSON header (padded so the data start is even) +
    uint16 LE arrays (C order); 65535 = NaN, value = lo + q·scale."""
    import json
    import struct
    fields, chunks, offset = [], [], 0
    for name, a in arrays.items():
        a = np.asarray(a, np.float64)
        ok = np.isfinite(a)
        lo = float(a[ok].min()) if ok.any() else 0.0
        hi = float(a[ok].max()) if ok.any() else 0.0
        scale = (hi - lo) / 65534.0 if hi > lo else 1.0
        q = np.full(a.shape, _NAN_Q, np.uint16)
        q[ok] = np.rint((a[ok] - lo) / scale).astype(np.uint16)
        data = q.astype("<u2").tobytes(order="C")
        fields.append({"name": name, "shape": list(a.shape), "lo": lo, "scale": scale, "offset": offset})
        chunks.append(data)
        offset += len(data)
    head = json.dumps({**header, "fields": fields}, separators=(",", ":")).encode()
    if (8 + len(head)) % 2:
        head += b" "
    return b"FW3D" + struct.pack("<I", len(head)) + head + b"".join(chunks)


def decode_frame(b: bytes) -> tuple[dict, dict]:
    """Inverse of :func:`encode_frame` (tests)."""
    import json
    import struct
    if b[:4] != b"FW3D":
        raise ValueError("not a FW3D frame")
    n = struct.unpack("<I", b[4:8])[0]
    head = json.loads(b[8:8 + n].decode())
    base = 8 + n
    out = {}
    for f in head["fields"]:
        size = int(np.prod(f["shape"]))
        q = np.frombuffer(b, "<u2", count=size, offset=base + f["offset"]).reshape(f["shape"])
        a = f["lo"] + q.astype(np.float64) * f["scale"]
        a[q == _NAN_Q] = np.nan
        out[f["name"]] = a
    return head, out


# ------------------------------------------------------------------ one instant
def _regrid(f, lats, lons) -> np.ndarray:
    """Bilinear resampling of a Field onto (lats, lons)."""
    from scipy.ndimage import map_coordinates
    fl_lats, fl_lons = np.asarray(f.lats, float), np.asarray(f.lons, float)
    if len(fl_lats) == len(lats) and len(fl_lons) == len(lons) and \
            np.allclose(fl_lats, lats) and np.allclose(fl_lons, lons):
        return np.asarray(f.values, float)
    fi = (np.asarray(lats, float) - fl_lats[0]) / (fl_lats[1] - fl_lats[0])
    fj = (np.asarray(lons, float) - fl_lons[0]) / (fl_lons[1] - fl_lons[0])
    FI, FJ = np.meshgrid(fi, fj, indexing="ij")
    return map_coordinates(np.asarray(f.values, float), [FI, FJ], order=1, mode="nearest")


async def _one(model, run, step, key, box):
    from .models import FieldUnavailable
    try:
        return (await model.fetch(run, step, [key], box)).get(key)
    except FieldUnavailable:
        return None


def _gfs_orography(run, box):
    """GFS orography from the event archive only (static field: any archived run will do)."""
    from . import archive
    f = archive.load_field("gfs", run, 0, ("orog", 0), box)
    if f is not None:
        return f
    runs = sorted(archive.archived_runs("gfs"), key=lambda r: abs((r - run).total_seconds()))
    for r in runs[:6]:
        f = archive.load_field("gfs", r, 0, ("orog", 0), box)
        if f is not None:
            return f
    return None


async def _terrain(model, run, step, box, g) -> np.ndarray:
    """Surface height (m) on the grid of ``g``: the model's orography, else GFS orography from
    the event archive, else the hypsometric estimate from msl, sp and T2m."""
    lats, lons = g["lats"], g["lons"]
    if model.has("orog"):
        f = await _one(model, run, step, ("orog", 0), box)
        if f is not None:
            return _regrid(f, lats, lons)
    if model.id != "gfs":
        f = _gfs_orography(run, box)
        if f is not None:
            return _regrid(f, lats, lons)
    t2m = await _one(model, run, step, ("t2m", 0), box)
    if t2m is not None and g.get("sp") is not None and g.get("msl") is not None:
        return terrain_hypsometric(g["msl"], g["sp"], _regrid(t2m, lats, lons))
    return np.zeros((len(lats), len(lons)))


def _frame_bytes(model_id: str, run, step: int, g: dict, terrain: np.ndarray) -> bytes:
    import datetime as dt
    from .xsection import _fill_nan, ertel_pv
    lats, lons = np.asarray(g["lats"], float), np.asarray(g["lons"], float)
    P = np.asarray(g["levels"], float)
    T = np.asarray(g["t"], np.float64)
    U, V = np.asarray(g["u"], np.float64), np.asarray(g["v"], np.float64)
    dlat = abs(float(lats[1] - lats[0]))
    # PV as in the cross-sections (fields smoothed to ~0.25° first)
    sig = max(0.6, 0.25 / dlat)
    sm = lambda a: gaussian_filter(_fill_nan(a), (0, sig, sig), mode="nearest")  # noqa: E731
    th = T * (1000.0 / P[:, None, None]) ** 0.2857
    pv = ertel_pv(sm(U), sm(V), sm(th), P, lats, lons)
    vol = {"tanom": lat_row_anomaly(T), "pv": pv, "wspd": np.hypot(U, V), "rh": g["rh"]}
    if g.get("w") is not None:
        vol["omega"] = g["w"]
    k = max(1, int(round(GRID_DEG / dlat)))
    gh = coarsen(g["gh"], k)
    terr = coarsen(terrain, k)
    below = Z_LEVELS[:, None, None] < terr[None]
    arrays = {}
    for name, a in vol.items():
        a3 = to_height_grid(coarsen(a, k), gh, Z_LEVELS)
        a3[below] = np.nan
        if np.isfinite(a3).any():                      # a field missing from the archive is left out
            arrays[name] = a3
    arrays["terrain"] = terr
    if g.get("msl") is not None:
        arrays["msl"] = coarsen(g["msl"], k)
    sheets = [p for p in SHEET_LEVELS if p in P]
    tan_c, u_c, v_c = coarsen(vol["tanom"], k), coarsen(U, k), coarsen(V, k)
    for p in sheets:
        i = int(np.where(P == p)[0][0])
        arrays[f"gh_{p}"], arrays[f"tanom_{p}"] = gh[i], tan_c[i]
        arrays[f"u_{p}"], arrays[f"v_{p}"] = u_c[i], v_c[i]
    header = {"version": SCENE_VERSION, "model": model_id, "run": f"{run:%Y%m%d%H}", "step": int(step),
              "valid": (run + dt.timedelta(hours=int(step))).isoformat(),
              "lats": [round(float(x), 4) for x in lats[::k]], "lons": [round(float(x), 4) for x in lons[::k]],
              "z": [float(z) for z in Z_LEVELS], "sheets": sheets}
    return encode_frame(header, arrays)


_BUILD_LOCK = (None, None)          # (event loop, lock): one lock per running loop


async def build_frame(model, run, step: int, box) -> bytes:
    """FW3D frame of one analysis/forecast step over ``box`` (see the module docstring).

    One frame is built at a time: a fine grid (ICON-EU) needs ~0.8 GB while it is computed,
    and the browser asks for three frames at once."""
    import asyncio
    from . import xsection
    global _BUILD_LOCK
    loop = asyncio.get_running_loop()
    if _BUILD_LOCK[0] is not loop:
        _BUILD_LOCK = (loop, asyncio.Lock())
    async with _BUILD_LOCK[1]:
        g = await xsection.fetch_grids(model, run, step, box)
        terrain = await _terrain(model, run, step, box, g)
        return await asyncio.to_thread(_frame_bytes, model.id, run, step, g, terrain)


# ------------------------------------------------------------------ case metadata
def _full_levels(model_id: str, run, step: int, minimum: int = 8) -> bool:
    from . import archive
    d = archive._path(model_id, run, step, ("t", 500)).parent
    return d.exists() and sum(1 for _ in d.glob("t_*.npz")) >= minimum


def scene_times(model_id: str, ev: dict) -> list[dict]:
    """Analyses of the event that hold every pressure level: step 0 of each 6-hourly run, plus
    the intermediate steps archived with all levels (ERA5 +3 h)."""
    import datetime as dt
    from . import archive
    t0 = archive.parse_t(ev["start"])
    t1 = min(archive.parse_t(ev["end"]), archive._utcnow())
    t = t0.replace(hour=(t0.hour // 6) * 6, minute=0, second=0, microsecond=0)
    if t < t0:
        t += dt.timedelta(hours=6)
    out = []
    while t <= t1:
        steps = archive.archived_steps(model_id, t)
        for h in range(0, 6):
            v = t + dt.timedelta(hours=h)
            if h in steps and v <= t1 and _full_levels(model_id, t, h):
                out.append({"time": v.isoformat(), "run": f"{t:%Y%m%d%H}", "step": h})
        t += dt.timedelta(hours=6)
    return out


async def scene_box(model, ev: dict, sysd: dict | None, margin: float = 10.0):
    """Fixed box for the whole event: the system's analysed track ± ``margin`` degrees, clipped
    to the archived domain; the whole domain when there is no track."""
    from . import cases
    from .models.base import Domain
    cases._use(ev)
    dom = cases._domain(model)
    track = await cases.track_analysis(model, ev, sysd) if sysd else []
    if not track:
        return dom, []
    la = [p["lat"] for p in track]
    lo = [p["lon"] for p in track]
    box = Domain(max(dom.lon0, min(lo) - margin), min(dom.lon1, max(lo) + margin),
                 max(dom.lat0, min(la) - margin), min(dom.lat1, max(la) + margin))
    if box.lat1 - box.lat0 < 4 or box.lon1 - box.lon0 < 4:
        return dom, track
    return box, track


def coastlines(box) -> list:
    """Natural Earth 1:50m coastline clipped to the box, as [[lon, lat], …] polylines."""
    import cartopy.io.shapereader as shpreader
    from shapely.geometry import box as sbox
    clip = sbox(box.lon0, box.lat0, box.lon1, box.lat1)
    out = []
    path = shpreader.natural_earth(resolution="50m", category="physical", name="coastline")
    for geom in shpreader.Reader(path).geometries():
        if not geom.intersects(clip):
            continue
        g = geom.intersection(clip)
        parts = getattr(g, "geoms", [g])
        for part in parts:
            if part.geom_type != "LineString" or len(part.coords) < 2:
                continue
            out.append([[round(x, 3), round(y, 3)] for x, y in part.coords])
    return out


def pressure_ref() -> list[dict]:
    """Standard-atmosphere height (m) of the reference pressure levels (axis labels)."""
    import math

    def z(p):
        if p >= 226.32:                                   # troposphere (6.5 K/km)
            return 44330.8 * (1 - (p / 1013.25) ** 0.190263)
        return 11000 + RD * 216.65 / G * math.log(226.32 / p)   # isothermal stratosphere
    return [{"p": p, "z": round(z(p))} for p in (1000, 850, 700, 500, 400, 300, 250, 200, 150, 100)]
