import datetime as dt
import math

import numpy as np
import pytest

from app import archive, trajectories as tj
from app.grib import Field
from app.models.base import Domain

R = 6.371e6
LATS = np.arange(30.0, 50.01, 0.5)
LONS = np.arange(-30.0, 0.01, 0.5)
P = np.array([1000, 925, 850, 700, 500, 300, 200, 100], dtype=float)


def make_w(u=0.0, v=0.0, w=0.0, sp=1050.0, nt=6, step_h=6):
    """Synthetic winds; u, v, w may be callables f(t_h, lat2d, lon2d) or constants."""
    T, L, ny, nx = nt, len(P), len(LATS), len(LONS)
    LA, LO = np.meshgrid(LATS, LONS, indexing="ij")
    out = {"hours": np.arange(nt) * float(step_h), "lats": LATS, "lons": LONS, "P": P}
    for name, val in (("u", u), ("v", v), ("w", w)):
        a = np.zeros((T, L, ny, nx), np.float32)
        for k in range(T):
            a[k] = (val(out["hours"][k], LA, LO) if callable(val) else val)
        out[name] = a
    gh = (8000 * np.log(1000 / P))[None, :, None, None] * np.ones((T, 1, ny, nx))
    out["gh"] = gh.astype(np.float32)
    out["sp"] = np.full((T, ny, nx), sp, np.float32)
    return out


def test_uniform_ascent():
    W = make_w(w=-0.5)
    tr = tj.integrate(W, np.array([[-15.0, 40.0, 900.0]]), hours=24)
    assert abs(tr["p"][24, 0] - (900 - 0.5 * 24 * 3600 / 100)) < 1
    assert abs(tr["lon"][24, 0] + 15) < 1e-6 and abs(tr["lat"][24, 0] - 40) < 1e-6
    assert tr["end"][0] == 0


def test_solid_rotation_closes():
    lat0, lon0, period = 40.0, -15.0, 24 * 3600.0
    om = 2 * math.pi / period

    def u(t, LA, LO):
        return -om * (LA - lat0) * math.pi / 180 * R

    def v(t, LA, LO):
        return om * (LO - lon0) * math.pi / 180 * R * np.cos(np.radians(lat0))

    W = make_w(u=u, v=v)
    seed = np.array([[lon0 + 3.0, lat0, 850.0]])
    tr = tj.integrate(W, seed, hours=24)
    d = math.hypot((tr["lon"][24, 0] - seed[0, 0]) * 111.2 * math.cos(math.radians(lat0)),
                   (tr["lat"][24, 0] - seed[0, 1]) * 111.2)
    assert d < 30, d


def test_time_interpolation():
    W = make_w(u=lambda t, LA, LO: np.full_like(LA, 10.0 if t < 6 else 0.0))
    tr = tj.integrate(W, np.array([[-20.0, 40.0, 850.0]]), hours=12)
    # u = 10 m/s at 0 h, 0 at 6 h, linear: distance = 10 * 6 h / 2 = 108 km
    km = (tr["lon"][12, 0] + 20) * 111.2 * math.cos(math.radians(40))
    assert abs(km - 108) / 108 < 0.02, km


def test_leaves_domain():
    W = make_w(u=30.0)
    tr = tj.integrate(W, np.array([[-2.0, 40.0, 850.0]]), hours=24)
    assert tr["end"][0] == 1
    valid = ~np.isnan(tr["lon"][:, 0])
    assert valid[0] and not valid[-1]
    assert np.nanmax(tr["lon"][:, 0]) <= LONS[-1] + 1e-9


def test_ground_clamp():
    W = make_w(w=1.0, sp=950.0)
    tr = tj.integrate(W, np.array([[-15.0, 40.0, 900.0]]), hours=24)
    assert np.nanmax(tr["p"][:, 0]) <= 949.0 + 1e-6
    assert tr["end"][0] == 2


def test_z_follows_gh():
    W = make_w()
    tr = tj.integrate(W, np.array([[-15.0, 40.0, 500.0]]), hours=6)
    assert abs(tr["z"][0, 0] - 8000 * math.log(2)) < 60


def test_load_winds_reads_archive_only(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "FIELDS_DIR", tmp_path)
    runs = [dt.datetime(2026, 11, 11, 0), dt.datetime(2026, 11, 11, 6)]
    shape = (len(LATS), len(LONS))
    for r in runs:
        for name in ("u", "v", "w", "gh"):
            for p in P:
                archive.save_field("gfs", r, 0, (name, int(p)), Field(LATS, LONS, np.ones(shape, np.float32), ""))
        archive.save_field("gfs", r, 0, ("sp", 0), Field(LATS, LONS, np.full(shape, 101000.0, np.float32), "Pa"))
    times = [{"time": r.isoformat(), "run": f"{r:%Y%m%d%H}", "step": 0} for r in runs]
    W = tj.load_winds("gfs", times, Domain(-29.0, -1.0, 31.0, 49.0))
    assert W["u"].shape[:2] == (2, len(P)) and list(W["hours"]) == [0.0, 6.0]
    assert W["P"][0] > W["P"][-1] and W["lats"][0] < W["lats"][-1]
    assert abs(float(np.nanmean(W["sp"])) - 1010.0) < 0.5
    # w missing at one instant → ValueError
    (tmp_path / "gfs" / "2026111106" / "000" / "w_500.npz").unlink()
    for p in P:
        f = tmp_path / "gfs" / "2026111106" / "000" / f"w_{int(p)}.npz"
        if f.exists():
            f.unlink()
    with pytest.raises(ValueError):
        tj.load_winds("gfs", times, Domain(-29.0, -1.0, 31.0, 49.0))


# ------------------------------------------------------------------ classification
KX = 111.2 * math.cos(math.radians(40))


def _traj(rows):
    """rows: list of per-parcel lists of (lon, lat, p) for hours 0..H."""
    H = max(len(r) for r in rows)
    out = {k: np.full((H, len(rows)), np.nan, np.float32) for k in ("lon", "lat", "p", "z")}
    for n, r in enumerate(rows):
        for h, (x, y, p) in enumerate(r):
            out["lon"][h, n], out["lat"][h, n], out["p"][h, n] = x, y, p
    out["end"] = np.zeros(len(rows), np.uint8)
    return out


def _centre(H, moving=True):
    hrs = np.arange(H, dtype=float)
    return np.full(H, 40.0), -15.0 + (0.05 * hrs if moving else 0 * hrs)


def _rot(deg_total, r_km, H, p=900.0):
    clat, clon = _centre(H)
    rows = []
    for h in range(H):
        th = math.radians(deg_total * h / (H - 1))
        rows.append((clon[h] + r_km * math.cos(th) / KX, 40 + r_km * math.sin(th) / 111.2, p))
    return rows


def test_classify_synthetic():
    H = 49
    clat, clon = _centre(H)
    wcb = [(clon[h] + 800 / KX, 40.0, max(250.0, 900 - 650 * h / 30)) for h in range(H)]
    di = [(clon[h] - 500 / KX, 40.0, min(750.0, 300 + 450 * h / 30)) for h in range(H)]
    far = [(clon[h] + 1800 / KX, 40.0, max(350.0, 900 - 550 * h / 30)) for h in range(H)]
    tr = _traj([wcb, di, _rot(200, 600, H), _rot(120, 600, H), far])
    c = tj.classify(tr, clat, clon)
    assert list(c["wcb"]) == [True, False, False, False, False]
    assert list(c["di"]) == [False, True, False, False, False]
    assert list(c["ccb"]) == [False, False, True, False, False]


def test_classify_zero_di():
    H = 49
    clat, clon = _centre(H)
    flat = [(clon[h] + 300 / KX, 40.0, 400.0) for h in range(H)]
    c = tj.classify(_traj([flat, flat]), clat, clon)
    assert c["di"].sum() == 0 and c["wcb"].sum() == 0


def test_centre_unknown_hours_ignored():
    H = 49
    clat, clon = _centre(H)
    clat, clon = clat.copy(), clon.copy()
    clat[37:] = np.nan
    clon[37:] = np.nan
    # 200° in the first 36 h, then the parcel keeps turning while the centre is unknown
    rows = _rot(200, 600, 37) + _rot(200, 600, 37)[-1:] * 12
    c = tj.classify(_traj([rows]), clat, clon)
    assert c["ccb"][0]


def test_centre_at_interpolates_and_masks():
    import datetime as dt
    track = [{"time": "2026-11-11T00:00:00", "lat": 34.0, "lon": -20.0},
             {"time": "2026-11-11T06:00:00", "lat": 36.0, "lon": -14.0}]
    la, lo = tj.centre_at(track, dt.datetime(2026, 11, 10, 21), np.array([0.0, 3.0, 6.0, 9.0, 12.0]))
    assert np.isnan(la[0]) and abs(la[1] - 34) < 1e-9 and abs(lo[2] + 17) < 1e-9 and np.isnan(la[4])


def test_thin_spreads_and_caps():
    rng = np.random.default_rng(1)
    dense = np.c_[rng.uniform(-15.9, -15.1, 1000), rng.uniform(40.1, 40.9, 1000), np.full(1000, 900.0)]
    other = np.c_[np.full(10, -5.5), np.full(10, 46.5), np.full(10, 900.0)]
    seeds = np.r_[dense, other]
    mask = np.ones(len(seeds), bool)
    a = tj.thin(seeds, mask, k=150)
    assert len(a) <= 150 and (a >= 1000).any()
    assert np.array_equal(a, tj.thin(seeds, mask, k=150))
    assert len(tj.thin(seeds, np.zeros(len(seeds), bool))) == 0


# ------------------------------------------------------------------ release times, compute, endpoint
import asyncio  # noqa: E402

from app import cases, scene3d  # noqa: E402
from app.models import MODELS  # noqa: E402


def _times(start="2026-11-27T00:00:00", n=11, step=6):
    import datetime as dt
    t0 = dt.datetime.fromisoformat(start)
    out = []
    for k in range(n):
        t = t0 + dt.timedelta(hours=step * k)
        out.append({"time": t.isoformat(), "run": f"{t:%Y%m%d%H}", "step": 0})
    return out


def _track(t_first, t_last, lat=40.0, lon=-15.0):
    import datetime as dt
    a, b = dt.datetime.fromisoformat(t_first), dt.datetime.fromisoformat(t_last)
    out, t = [], a
    while t <= b:
        out.append({"time": t.isoformat(), "lat": lat, "lon": lon, "p": 990.0})
        t += dt.timedelta(hours=3)
    return out


def test_release_options():
    times = _times(n=11)                                   # 27/11 00Z … 29/11 12Z
    track = _track("2026-11-27T21:00:00", "2026-11-29T03:00:00")
    opts, default = tj.release_options(times, track, "2026-11-28T18:00:00")
    # centre known (≥ 21Z) and ≥ 36 h of analyses after (≤ 28/11 00Z)
    assert opts == ["2026-11-28T00:00:00"]
    assert default == "2026-11-28T00:00:00"
    opts2, d2 = tj.release_options(times, _track("2026-11-27T00:00:00", "2026-11-29T12:00:00"), None)
    assert opts2[0] == "2026-11-27T00:00:00" and opts2[-1] == "2026-11-28T00:00:00" and d2 == opts2[0]
    assert tj.release_options(times, [], None) == ([], None)


@pytest.fixture
def fake_case(monkeypatch):
    times = _times(n=11)
    monkeypatch.setattr(scene3d, "scene_times", lambda model_id, ev: times)

    async def track(model, ev, system, ref=None):
        return _track("2026-11-27T00:00:00", "2026-11-29T12:00:00")
    monkeypatch.setattr(cases, "track_analysis", track)
    monkeypatch.setattr(cases, "_domain", lambda model=None: Domain(-30.0, 0.0, 30.0, 50.0))

    def winds(model_id, sel, domain):
        W = make_w(w=lambda t, LA, LO: np.where(LO > -15, -0.6, 0.3).astype(float), nt=len(sel))
        return W
    monkeypatch.setattr(tj, "load_winds", winds)
    return {"id": "x", "name": "X", "region": "nea", "start": times[0]["time"], "end": times[-1]["time"],
            "updated": "1"}


def test_compute_json_shape(fake_case):
    d = asyncio.run(tj.compute(MODELS["gfs"], fake_case, {"name": "X", "lat": 40, "lon": -15,
                                                          "time": "2026-11-27T00:00"}, "2026-11-27T12:00:00"))
    assert set(d) >= {"release", "hours", "step_h", "streams", "counts", "criteria"}
    assert d["release"] == "2026-11-27T12:00:00" and d["step_h"] == 6
    assert set(d["streams"]) == {"wcb", "ccb", "di"}
    assert d["counts"]["wcb"] > 0 and d["counts"]["di"] > 0
    for s in d["streams"].values():
        assert len(s) <= 150
        for t in s:
            assert t["end"] in ("ok", "left", "ground")
            for pt in t["pts"]:
                assert len(pt) == 4 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in pt)
    assert d["counts"]["wcb"] >= len(d["streams"]["wcb"])
    with pytest.raises(ValueError):
        asyncio.run(tj.compute(MODELS["gfs"], fake_case, {"name": "X", "lat": 40, "lon": -15,
                                                          "time": "2026-11-27T00:00"}, "2026-11-29T00:00:00"))


def _client_event(monkeypatch):
    from app import main
    ev = {"id": "x", "name": "X", "region": "nea", "start": "2026-11-27T00:00:00", "end": "2026-11-29T12:00:00",
          "updated": "1", "systems": [{"name": "X", "lat": 40, "lon": -15, "time": "2026-11-27T00:00"}]}
    monkeypatch.setattr(archive, "get_event", lambda eid: ev if eid == "x" else None)
    return main


def test_endpoint_404_bad_release(fake_case, monkeypatch):
    from fastapi.testclient import TestClient
    main = _client_event(monkeypatch)
    r = TestClient(main.app).get("/api/cases/x/scene3d/trajectories",
                                 params={"model": "gfs", "release": "2026-11-29T06:00:00"})
    assert r.status_code == 404 and "partida" in r.json()["detail"]


def test_endpoint_cached(fake_case, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    main = _client_event(monkeypatch)
    monkeypatch.setattr(main, "IMG_CACHE", tmp_path)
    calls = []

    async def fake(model, ev, sysd, release):
        calls.append(1)
        return {"release": release, "hours": [], "step_h": 6, "streams": {"wcb": [], "ccb": [], "di": []},
                "counts": {"seeds": 0, "wcb": 0, "ccb": 0, "di": 0}, "criteria": {}}
    monkeypatch.setattr(tj, "compute", fake)
    c = TestClient(main.app)
    q = {"model": "gfs", "release": "2026-11-27T12:00:00"}
    assert c.get("/api/cases/x/scene3d/trajectories", params=q).status_code == 200
    assert c.get("/api/cases/x/scene3d/trajectories", params=q).status_code == 200
    assert len(calls) == 1


def test_meta_lists_releases(fake_case, monkeypatch):
    from fastapi.testclient import TestClient
    main = _client_event(monkeypatch)
    monkeypatch.setattr(scene3d, "coastlines", lambda box: [])
    d = TestClient(main.app).get("/api/cases/x/scene3d/meta", params={"model": "gfs"}).json()
    assert d["releases"][0] == "2026-11-27T00:00:00" and d["release"] in d["releases"]


def test_thin_any_prefix_is_spread():
    la, lo = np.meshgrid(np.arange(25.0, 45.0, 0.5), np.arange(-35.0, -5.0, 0.5), indexing="ij")
    seeds = np.c_[lo.ravel(), la.ravel(), np.full(la.size, 900.0)]
    a = tj.thin(seeds, np.ones(len(seeds), bool), k=150)
    lat_all, lat_60 = seeds[a, 1], seeds[a[:60], 1]
    # the first 60 cover (almost) the same latitudes as all 150, not only the south
    assert lat_60.max() - lat_60.min() >= 0.8 * (lat_all.max() - lat_all.min())


def test_ccb_ignores_hours_with_unknown_centre():
    H = 49
    clat, clon = _centre(H)
    clat, clon = clat.copy(), clon.copy()
    clat[10:20] = np.nan
    clon[10:20] = np.nan
    # 260° in 48 h: > 180° even counting only the hours with a known centre
    c = tj.classify(_traj([_rot(260, 600, H)]), clat, clon)
    assert c["ccb"][0]


def test_pts_stop_at_the_first_gap():
    tr = {"lon": np.array([[1.0], [2.0], [3.0], [4.0]], np.float32), "lat": np.full((4, 1), 40.0, np.float32),
          "p": np.full((4, 1), 900.0, np.float32), "z": np.array([[1000.0], [1100.0], [np.nan], [1300.0]], np.float32)}
    pts = tj._points(tr, 0)
    assert [p[0] for p in pts] == [1.0, 2.0]          # pts[k] is always hour k
