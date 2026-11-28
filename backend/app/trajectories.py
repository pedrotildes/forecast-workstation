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


# ------------------------------------------------------------------ airstreams
WCB_DP = 600.0       # warm conveyor belt: ascent ≥ 600 hPa in ≤ 48 h (Madonna et al., 2014)
DI_DP = 400.0        # dry intrusion: descent ≥ 400 hPa in ≤ 48 h (Raveh-Rubin, 2017)
R_SEED = 1500.0      # km from the centre at the release time
CCB_R = 1000.0       # cold conveyor belt: within 1000 km of the centre …
CCB_ROT = 180.0      # … turning ≥ 180° cyclonically around it …
CCB_PMIN = 700.0     # … below 700 hPa …
CCB_HOURS = 24       # … for the first 24 h
LOW_P0, HIGH_P0 = 800.0, 500.0
MAX_SHOWN = 150


def centre_at(track: list[dict], t0, hours: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Centre of the system (lat, lon) at t0 + hours, interpolated along the analysed track;
    NaN outside the tracked interval."""
    import datetime as dt
    if not track:
        n = len(hours)
        return np.full(n, np.nan), np.full(n, np.nan)
    th = np.array([(dt.datetime.fromisoformat(p["time"]) - t0).total_seconds() / 3600.0 for p in track])
    la = np.array([p["lat"] for p in track], float)
    lo = np.array([p["lon"] for p in track], float)
    o = np.argsort(th)
    th, la, lo = th[o], la[o], lo[o]
    h = np.asarray(hours, float)
    out = (h < th[0] - 1e-9) | (h > th[-1] + 1e-9)
    clat = np.interp(h, th, la)
    clon = np.interp(h, th, lo)
    clat[out] = np.nan
    clon[out] = np.nan
    return clat, clon


def _km(lon, lat, clon, clat):
    kx = 111.2 * np.cos(np.radians((lat + clat) / 2))
    return (lon - clon) * kx, (lat - clat) * 111.2


def classify(tr: dict, clat: np.ndarray, clon: np.ndarray) -> dict:
    """Boolean masks of the warm conveyor belt, cold conveyor belt and dry intrusion."""
    lon, lat, p = (np.asarray(tr[k], float) for k in ("lon", "lat", "p"))
    H = lon.shape[0]
    clat = np.asarray(clat, float)[:H, None]
    clon = np.asarray(clon, float)[:H, None]
    p0 = p[0]
    dx, dy = _km(lon, lat, clon, clat)
    dist = np.hypot(dx, dy)
    d0 = dist[0]
    near = np.isfinite(d0) & (d0 <= R_SEED)
    w = min(H, 49)
    with np.errstate(invalid="ignore"):
        rise = p0 - np.nanmin(p[:w], axis=0)
        sink = np.nanmax(p[:w], axis=0) - p0
    wcb = near & (p0 >= LOW_P0) & (rise >= WCB_DP)
    di = near & (p0 <= HIGH_P0) & (sink >= DI_DP)
    # cold conveyor belt: ahead of the moving centre, low, close and turning cyclonically
    k1 = next((k for k in range(min(6, H - 1), 0, -1) if np.isfinite(clat[k, 0]) and np.isfinite(clat[0, 0])), None)
    if k1 is None:
        ahead = np.ones_like(near)
    else:
        mx, my = _km(clon[k1, 0], clat[k1, 0], clon[0, 0], clat[0, 0])
        ahead = (dx[0] * mx + dy[0] * my) >= 0
    hh = min(H, CCB_HOURS + 1)
    with np.errstate(invalid="ignore"):
        valid = np.isfinite(p[:hh])
        known = np.isfinite(dist[:hh])
        bad = valid & ((p[:hh] < CCB_PMIN) | (known & (dist[:hh] > CCB_R)))
    steady = (valid.sum(axis=0) >= CCB_HOURS) & ~bad.any(axis=0)
    ang = np.arctan2(dy, dx)
    d = np.diff(ang, axis=0)
    d = (d + np.pi) % (2 * np.pi) - np.pi
    rot = np.degrees(np.nansum(d, axis=0))
    ccb = (np.isfinite(d0) & (d0 <= CCB_R) & (p0 >= LOW_P0) & ahead & steady & (rot >= CCB_ROT) & ~wcb)
    return {"wcb": wcb, "ccb": ccb, "di": di}


def thin(seeds: np.ndarray, mask: np.ndarray, k: int = MAX_SHOWN) -> np.ndarray:
    """Up to k indices of the selected trajectories, spread over the area: one per 2°×2° cell
    and layer first, then the rest at random (fixed seed)."""
    idx = np.where(np.asarray(mask, bool))[0]
    if len(idx) == 0:
        return idx
    rng = np.random.default_rng(0)
    idx = idx[rng.permutation(len(idx))]
    s = np.asarray(seeds, float)[idx]
    cell = (np.floor(s[:, 1] / 2) * 1000 + np.floor(s[:, 0] / 2)) * 2 + (s[:, 2] >= 650)
    _, first = np.unique(cell, return_index=True)
    pick = list(idx[np.sort(first)])
    pick = [pick[i] for i in rng.permutation(len(pick))]   # one per cell, in random order:
    if len(pick) > k:                                        # any prefix is spread over the area
        return np.array(pick[:k], int)
    rest = np.setdiff1d(idx, pick)
    if len(rest):
        pick += list(rng.choice(rest, min(k - len(pick), len(rest)), replace=False))
    return np.array(pick, int)


# ------------------------------------------------------------------ release times and the whole computation
MIN_AFTER_H = 36
TRAJ_VERSION = 2
_LOCK = (None, None)


def _dt(s):
    import datetime as dt
    return dt.datetime.fromisoformat(str(s)[:19])


def release_options(times: list[dict], track: list[dict], focus: str | None) -> tuple[list[str], str | None]:
    """Release times offered: analyses with a known centre and ≥ 36 h of analyses after them;
    the default is the one nearest to the system's reference time − 24 h."""
    import datetime as dt
    if not times or not track:
        return [], None
    tt = [_dt(p["time"]) for p in track]
    first, last = min(tt), max(tt)
    end = _dt(times[-1]["time"])
    opts = [t["time"] for t in times
            if first <= _dt(t["time"]) <= last and end - _dt(t["time"]) >= dt.timedelta(hours=MIN_AFTER_H)]
    if not opts:
        return [], None
    if not focus:
        return opts, opts[0]
    target = _dt(focus) - dt.timedelta(hours=24)
    return opts, min(opts, key=lambda s: abs((_dt(s) - target).total_seconds()))


def _seeds(clat: float, clon: float, domain) -> np.ndarray:
    lats = np.arange(np.ceil((clat - 14) * 2) / 2, clat + 14, 0.5)
    lons = np.arange(np.ceil((clon - 20) * 2) / 2, clon + 20, 0.5)
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    dx, dy = _km(LO, LA, clon, clat)
    keep = (np.hypot(dx, dy) <= R_SEED) & (LA >= domain.lat0) & (LA <= domain.lat1) & \
        (LO >= domain.lon0) & (LO <= domain.lon1)
    pts = np.c_[LO[keep], LA[keep]]
    levels = np.r_[np.arange(1000, 799, -25), np.arange(500, 249, -50)].astype(float)
    return np.array([[x, y, p] for x, y in pts for p in levels])


def _points(tr: dict, n: int) -> list:
    """[[lon, lat, p, z], …] of trajectory n, hour by hour, up to its first gap (pts[k] = hour k)."""
    ok = np.isfinite(tr["lon"][:, n]) & np.isfinite(tr["lat"][:, n]) & np.isfinite(tr["p"][:, n]) & \
        np.isfinite(tr["z"][:, n])
    last = int(np.argmin(ok)) if not ok.all() else len(ok)
    return [[round(float(tr["lon"][h, n]), 3), round(float(tr["lat"][h, n]), 3),
             int(round(float(tr["p"][h, n]))), int(round(float(tr["z"][h, n])))] for h in range(last)]


def _compute_sync(model_id: str, times: list[dict], track: list[dict], release: str, domain) -> dict:
    import datetime as dt
    t0 = _dt(release)
    sel = [t for t in times if t0 <= _dt(t["time"]) <= t0 + dt.timedelta(hours=48)]
    W = load_winds(model_id, sel, domain)
    clat0, clon0 = centre_at(track, t0, np.array([0.0]))
    if not np.isfinite(clat0[0]):
        raise ValueError("o centro do sistema não é conhecido à hora de partida")
    seeds = _seeds(float(clat0[0]), float(clon0[0]), domain)
    H = int(min(48, W["hours"][-1]))
    tr = integrate(W, seeds, hours=H)
    clat, clon = centre_at(track, t0, np.arange(H + 1, dtype=float))
    masks = classify(tr, clat, clon)
    ends = {0: "ok", 1: "left", 2: "ground"}
    streams = {}
    for name, m in masks.items():
        out = []
        for n in thin(seeds, m):
            pts = _points(tr, n)
            if len(pts) >= 2:
                out.append({"pts": pts, "end": ends[int(tr["end"][n])]})
        streams[name] = out
    step = float(np.median(np.diff(W["hours"]))) if len(W["hours"]) > 1 else 6.0
    return {"release": release, "hours": [(t0 + dt.timedelta(hours=h)).isoformat() for h in range(H + 1)],
            "step_h": int(round(step)), "streams": streams,
            "counts": {"seeds": int(len(seeds)), **{k: int(m.sum()) for k, m in masks.items()}},
            "criteria": {"wcb_dp": WCB_DP, "di_dp": DI_DP, "r_seed_km": R_SEED, "ccb_r_km": CCB_R,
                         "ccb_rot_deg": CCB_ROT, "ccb_pmin": CCB_PMIN, "ccb_hours": CCB_HOURS}}


async def compute(model, ev: dict, sysd: dict, release: str) -> dict:
    """Airstream trajectories of the event for one release time (archive only)."""
    import asyncio
    from . import cases, scene3d
    global _LOCK
    loop = asyncio.get_running_loop()
    if _LOCK[0] is not loop:
        _LOCK = (loop, asyncio.Lock())
    cases._use(ev)
    times = scene3d.scene_times(model.id, ev)
    track = await cases.track_analysis(model, ev, sysd) if sysd else []
    opts, _ = release_options(times, track, None)
    if release not in opts:
        raise ValueError("hora de partida não disponível: é preciso o centro do sistema conhecido e pelo menos "
                         f"{MIN_AFTER_H} h de análises depois")
    domain = cases._domain(model)
    async with _LOCK[1]:
        return await asyncio.to_thread(_compute_sync, model.id, times, track, release, domain)
