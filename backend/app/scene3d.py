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
    with the geopotential height ``gh`` of each level; NaN outside each column's range."""
    f = np.asarray(field, float)
    h = np.asarray(gh, float)
    if np.nanmean(h[0]) > np.nanmean(h[-1]):          # make height increase with the index
        f, h = f[::-1], h[::-1]
    L = h.shape[0]
    out = np.full((len(z),) + h.shape[1:], np.nan)
    for n, zz in enumerate(np.asarray(z, float)):
        k = (h <= zz).sum(axis=0) - 1                    # level just below zz
        top = k == L - 1
        k = np.clip(k, 0, L - 2)
        h0 = np.take_along_axis(h, k[None], 0)[0]
        h1 = np.take_along_axis(h, (k + 1)[None], 0)[0]
        f0 = np.take_along_axis(f, k[None], 0)[0]
        f1 = np.take_along_axis(f, (k + 1)[None], 0)[0]
        with np.errstate(invalid="ignore", divide="ignore"):
            w = (zz - h0) / (h1 - h0)
        v = f0 + w * (f1 - f0)
        ok = (zz >= h[0]) & ((zz <= h[-1]) | ~top) & np.isfinite(w)
        v[top & (zz == h[-1])] = f[-1][top & (zz == h[-1])]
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
