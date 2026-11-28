"""Air trajectories and airstreams for the 3-D model (Casos → «Modelo 3D» → «Correntes de ar»).

Winds (u, v, ω) of the archived full-level analyses only — no downloads — are integrated in
(longitude, latitude, pressure) with Heun's scheme and a 1-h step, interpolating trilinearly in
space and linearly in time. Seeds around the system's centre are classified into the warm
conveyor belt, the cold conveyor belt and the dry intrusion (simplified literature criteria)
and a spread-out sample of each is sent to the browser.
"""
from __future__ import annotations

import math

import numpy as np

R_EARTH = 6.371e6
D2R = math.pi / 180.0


# ------------------------------------------------------------------ archived winds
def load_winds(model_id: str, times: list[dict], domain) -> dict:
    """u, v, w, gh (time, level, lat, lon) and sp (hPa) of the analyses ``times`` (entries of
    ``scene3d.scene_times``), read from the event archive only."""
    import datetime as dt
    from . import archive
    # the levels the archive holds for u at the first instant (≥ 100 hPa)
    r0 = dt.datetime.strptime(times[0]["run"], "%Y%m%d%H")
    d0 = archive._path(model_id, r0, int(times[0]["step"]), ("u", 500)).parent
    levels = sorted((int(f.stem.split("_")[1]) for f in d0.glob("u_*.npz") if int(f.stem.split("_")[1]) >= 100),
                    reverse=True)
    if len(levels) < 5:
        raise ValueError("o arquivo não tem o vento em níveis suficientes para calcular trajetórias")
    t0 = dt.datetime.fromisoformat(times[0]["time"])
    hours, cubes, sps = [], {n: [] for n in ("u", "v", "w", "gh")}, []
    lats = lons = None
    for tm in times:
        run = dt.datetime.strptime(tm["run"], "%Y%m%d%H")
        step = int(tm["step"])
        per = {}
        for n in ("u", "v", "w", "gh"):
            per[n] = []
            for p in levels:
                f = archive.load_field(model_id, run, step, (n, p), domain)
                per[n].append(f)
        ok = [i for i, p in enumerate(levels)
              if all(per[n][i] is not None for n in ("u", "v", "w"))]
        if len(ok) < len(levels):
            raise ValueError(f"o arquivo não tem o vento em todos os níveis às {tm['time'][:13]}h "
                             f"({len(ok)} de {len(levels)} níveis)")
        ref = per["u"][0]
        if lats is None:
            lats, lons = np.asarray(ref.lats, float), np.asarray(ref.lons, float)
        shape = (len(lats), len(lons))

        def grid(f):
            if f is None:
                return np.full(shape, np.nan, np.float32)
            v = np.asarray(f.values, np.float32)
            if v.shape != shape:
                from .scene3d import _regrid
                v = _regrid(f, lats, lons).astype(np.float32)
            return v
        for n in ("u", "v", "w", "gh"):
            cubes[n].append(np.stack([grid(f) for f in per[n]]))
        spf = archive.load_field(model_id, run, step, ("sp", 0), domain)
        sps.append(grid(spf) / 100.0 if spf is not None else np.full(shape, 1100.0, np.float32))
        hours.append((dt.datetime.fromisoformat(tm["time"]) - t0).total_seconds() / 3600.0)
    out = {"hours": np.array(hours), "lats": lats, "lons": lons, "P": np.array(levels, float),
           "sp": np.stack(sps).astype(np.float32)}
    for n in cubes:
        out[n] = np.stack(cubes[n]).astype(np.float32)
    return out


# ------------------------------------------------------------------ interpolation
class _Sampler:
    """Trilinear (lon, lat, p) + linear-in-time sampling of the wind cubes."""

    def __init__(self, W: dict):
        self.hours = np.asarray(W["hours"], float)
        self.lats, self.lons = np.asarray(W["lats"], float), np.asarray(W["lons"], float)
        P = np.asarray(W["P"], float)
        order = np.argsort(P)                       # ascending pressure internally
        self.P = P[order]
        self.f = {n: np.asarray(W[n], np.float32)[:, order] for n in ("u", "v", "w", "gh")}
        self.sp = np.asarray(W["sp"], np.float32)
        self.dlat = self.lats[1] - self.lats[0]
        self.dlon = self.lons[1] - self.lons[0]

    def inside(self, lon, lat):
        return (lat >= self.lats[0]) & (lat <= self.lats[-1]) & (lon >= self.lons[0]) & (lon <= self.lons[-1])

    def _h(self, lon, lat, t):
        fi = np.clip((lat - self.lats[0]) / self.dlat, 0, len(self.lats) - 1.000001)
        fj = np.clip((lon - self.lons[0]) / self.dlon, 0, len(self.lons) - 1.000001)
        i, j = np.floor(fi).astype(int), np.floor(fj).astype(int)
        T = len(self.hours)
        if T == 1:
            k = np.zeros_like(i); wt = np.zeros_like(fi)
            k1 = k
        else:
            k = np.clip(np.searchsorted(self.hours, t, side="right") - 1, 0, T - 2)
            wt = np.clip((t - self.hours[k]) / (self.hours[k + 1] - self.hours[k]), 0, 1)
            k1 = k + 1
        return i, j, fi - i, fj - j, k, k1, wt

    def surface(self, lon, lat, t):
        i, j, a, b, k, k1, wt = self._h(lon, lat, t)
        sp0 = (self.sp[k, i, j] * (1 - a) * (1 - b) + self.sp[k, i + 1, j] * a * (1 - b)
               + self.sp[k, i, j + 1] * (1 - a) * b + self.sp[k, i + 1, j + 1] * a * b)
        sp1 = (self.sp[k1, i, j] * (1 - a) * (1 - b) + self.sp[k1, i + 1, j] * a * (1 - b)
               + self.sp[k1, i, j + 1] * (1 - a) * b + self.sp[k1, i + 1, j + 1] * a * b)
        return sp0 * (1 - wt) + sp1 * wt

    def sample(self, names, lon, lat, p, t):
        i, j, a, b, k, k1, wt = self._h(lon, lat, t)
        L = len(self.P)
        m = np.clip(np.searchsorted(self.P, p, side="right") - 1, 0, L - 2)
        c = np.clip((p - self.P[m]) / (self.P[m + 1] - self.P[m]), 0, 1)
        out = []
        for n in names:
            F = self.f[n]
            acc = 0.0
            for kk, wk in ((k, 1 - wt), (k1, wt)):
                for mm, wm in ((m, 1 - c), (m + 1, c)):
                    acc = acc + wk * wm * (F[kk, mm, i, j] * (1 - a) * (1 - b) + F[kk, mm, i + 1, j] * a * (1 - b)
                                           + F[kk, mm, i, j + 1] * (1 - a) * b + F[kk, mm, i + 1, j + 1] * a * b)
            out.append(acc)
        return out


# ------------------------------------------------------------------ integration
def integrate(W: dict, seeds: np.ndarray, hours: int = 48, dt_h: float = 1.0) -> dict:
    """Heun (RK2) trajectories from ``seeds`` [[lon, lat, p], …] for up to ``hours`` hours.

    Returns lon, lat, p, z (height of the parcel, from gh) as (hours+1, N) arrays — NaN after a
    parcel leaves the area or the data end — and ``end`` per parcel: 0 ok, 1 left the area,
    2 held at the ground at the end."""
    S = _Sampler(W)
    seeds = np.asarray(seeds, float)
    N = len(seeds)
    H = int(round(hours / dt_h))
    lon = np.full((H + 1, N), np.nan); lat = lon.copy(); pp = lon.copy(); zz = lon.copy()
    x, y, p = seeds[:, 0].copy(), seeds[:, 1].copy(), seeds[:, 2].copy()
    alive = S.inside(x, y)
    end = np.where(alive, 0, 1).astype(np.uint8)
    ground = np.zeros(N, bool)
    dt = dt_h * 3600.0
    t_end = S.hours[-1]

    def vel(x, y, p, t):
        u, v, w = S.sample(("u", "v", "w"), x, y, p, t)
        dx = u / (R_EARTH * np.cos(y * D2R)) / D2R
        dy = v / R_EARTH / D2R
        return np.nan_to_num(dx), np.nan_to_num(dy), np.nan_to_num(w) / 100.0

    def clamp(x, y, p, t):
        lim = np.minimum(S.surface(x, y, t), S.P[-1]) - 1.0
        g = p > lim
        return np.where(g, lim, np.maximum(p, S.P[0])), g

    def store(h, t):
        a = alive
        lon[h, a], lat[h, a], pp[h, a] = x[a], y[a], p[a]
        if a.any():
            zz[h, a] = S.sample(("gh",), x[a], y[a], p[a], np.full(a.sum(), t))[0]

    p, ground = clamp(x, y, p, 0.0)
    store(0, 0.0)
    for h in range(1, H + 1):
        t = (h - 1) * dt_h
        if t + dt_h > t_end + 1e-9:
            break
        a = alive
        if not a.any():
            break
        u1, v1, w1 = vel(x[a], y[a], p[a], t)
        x1, y1, p1 = x[a] + dt * u1, y[a] + dt * v1, p[a] + dt * w1
        ok1 = S.inside(x1, y1)
        u2, v2, w2 = vel(np.where(ok1, x1, x[a]), np.where(ok1, y1, y[a]), p1, t + dt_h)
        nx_ = x[a] + dt / 2 * (u1 + u2)
        ny_ = y[a] + dt / 2 * (v1 + v2)
        np_ = p[a] + dt / 2 * (w1 + w2)
        idx = np.where(a)[0]
        left = ~S.inside(nx_, ny_) | ~ok1
        x[idx], y[idx], p[idx] = nx_, ny_, np_
        alive[idx[left]] = False
        end[idx[left]] = 1
        stay = idx[~left]
        if len(stay):
            p[stay], ground[stay] = clamp(x[stay], y[stay], p[stay], t + dt_h)
        store(h, t + dt_h)
    end[(end == 0) & ground] = 2
    return {"lon": lon.astype(np.float32), "lat": lat.astype(np.float32), "p": pp.astype(np.float32),
            "z": zz.astype(np.float32), "end": end}
