import asyncio
import datetime as dt

import numpy as np
import pytest

from app import archive, scene3d, xsection
from app.grib import Field
from app.models.base import Domain

RUN = dt.datetime(2026, 11, 11, 12)
BOX = Domain(-10.0, 0.0, 35.0, 45.0)
P = np.array([1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100], dtype=float)
LATS = np.arange(34.5, 45.51, 0.25)
LONS = np.arange(-10.5, 0.51, 0.25)


def _grids(with_w=True):
    LA = LATS[None, :, None] * np.ones((len(P), 1, len(LONS)))
    Pc = P[:, None, None]
    gh = (8000 * np.log(1000 / Pc) + 0 * LA).astype(np.float32)
    t = (288.0 - 6.5e-3 * gh - 0.5 * (LA - 40)).astype(np.float32)      # pure N–S gradient
    u = (10 + 20 * np.log(1000 / Pc) + 0 * LA).astype(np.float32)
    v = np.zeros_like(u)
    rh = np.full_like(u, 70.0)
    w = np.full_like(u, -0.2) if with_w else None
    sp = np.full((len(LATS), len(LONS)), 1000.0, np.float32)
    sp[:, :8] = 920.0                                                    # a plateau in the west
    msl = np.full((len(LATS), len(LONS)), 1008.0, np.float32)
    return {"lats": LATS, "lons": LONS, "levels": P, "t": t, "u": u, "v": v, "gh": gh, "rh": rh,
            "w": w, "sp": sp, "msl": msl}


class StubModel:
    def __init__(self, mid="ecmwf", orog=False, w=True):
        self.id, self._orog, self._w = mid, orog, w
        self.levels = [int(p) for p in P]
        self.fetched = []

    def has(self, name, level=0):
        return {"orog": self._orog, "w": self._w}.get(name, True)

    async def fetch(self, run, step, keys, dom):
        self.fetched += keys
        out = {}
        for k in keys:
            if k == ("t2m", 0):
                out[k] = Field(LATS, LONS, np.full((len(LATS), len(LONS)), 288.15, np.float32), "K")
            elif k == ("orog", 0) and self._orog:
                out[k] = Field(LATS, LONS, np.full((len(LATS), len(LONS)), 333.0, np.float32), "m")
        return out


@pytest.fixture
def patched(monkeypatch):
    state = {"w": True}

    async def fake_fetch_grids(model, run, step, dom):
        return _grids(state["w"])
    monkeypatch.setattr(xsection, "fetch_grids", fake_fetch_grids)
    monkeypatch.setattr(archive, "load_field", lambda *a, **k: None)
    return state


def _build(model):
    head, arrays = scene3d.decode_frame(asyncio.run(scene3d.build_frame(model, RUN, 0, BOX)))
    return head, arrays


def test_build_frame_fields(patched):
    head, a = _build(StubModel())
    names = set(a)
    expected = {"tanom", "pv", "wspd", "rh", "omega", "terrain", "msl"}
    for p in (850, 500, 300):
        expected |= {f"gh_{p}", f"tanom_{p}", f"u_{p}", f"v_{p}"}
    assert names == expected
    nz, ny, nx = a["tanom"].shape
    assert nz == len(scene3d.Z_LEVELS) and head["z"] == [float(z) for z in scene3d.Z_LEVELS]
    assert ny == len(head["lats"]) and nx == len(head["lons"])
    assert abs(ny - len(LATS) / 2) <= 1
    assert head["lats"] == sorted(head["lats"])
    assert head["sheets"] == [850, 500, 300] and head["run"] == "2026111112" and head["step"] == 0
    assert np.nanmax(np.abs(a["tanom"])) < 0.1          # only a N–S gradient: no anomaly
    assert np.nanmax(np.abs(a["tanom_500"])) < 0.1


def test_build_frame_without_omega(patched):
    patched["w"] = False
    _, a = _build(StubModel(w=False))
    assert "omega" not in a
    assert "tanom" in a


def test_terrain_fallbacks(patched, monkeypatch):
    # 1. the model's own orography
    _, a = _build(StubModel(mid="gfs", orog=True))
    np.testing.assert_allclose(a["terrain"], 333.0, atol=0.01)
    # 2. no orography in the model: GFS orography from the event archive (no network)
    gfs_orog = Field(LATS, LONS, np.full((len(LATS), len(LONS)), 777.0, np.float32), "m")
    calls = []

    def fake_load(model_id, run, step, key, dom):
        calls.append((model_id, key))
        return gfs_orog if (model_id, key) == ("gfs", ("orog", 0)) else None
    monkeypatch.setattr(archive, "load_field", fake_load)
    m = StubModel(mid="ecmwf")
    _, a = _build(m)
    np.testing.assert_allclose(a["terrain"], 777.0, atol=0.02)
    assert ("orog", 0) not in m.fetched
    # 3. nothing archived: hypsometric estimate from msl, sp and t2m
    monkeypatch.setattr(archive, "load_field", lambda *x, **k: None)
    monkeypatch.setattr(archive, "archived_runs", lambda model_id: [])
    _, a = _build(StubModel(mid="aifs"))
    west, east = a["terrain"][:, 0], a["terrain"][:, -1]
    assert (west > 600).all() and (np.abs(east - 66) < 15).all()     # 1008 vs 920 / 1000 hPa


def test_terrain_masks_below_ground(patched):
    _, a = _build(StubModel())
    z = scene3d.Z_LEVELS
    terr = a["terrain"]
    below = z[:, None, None] < terr[None]
    assert np.isnan(a["tanom"][below]).all()


def test_frame_endpoint_bad_box():
    from fastapi.testclient import TestClient

    from app.main import app
    r = TestClient(app).get("/api/scene3d/frame.bin", params={
        "model": "gfs", "run": "2026111112", "step": 0, "lat0": 45, "lat1": 40, "lon0": -10, "lon1": 0})
    assert r.status_code == 400
    assert "caixa" in r.json()["detail"]


def test_frame_endpoint_cached(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from app import main
    calls = []

    async def fake_build(model, run, step, box):
        calls.append(1)
        return scene3d.encode_frame({"version": 1}, {"x": np.zeros(2)})
    monkeypatch.setattr(scene3d, "build_frame", fake_build)
    monkeypatch.setattr(main, "IMG_CACHE", tmp_path)
    client = TestClient(main.app)
    q = {"model": "gfs", "run": "2026111112", "step": 0, "lat0": 35, "lat1": 45, "lon0": -10, "lon1": 0}
    r1 = client.get("/api/scene3d/frame.bin", params=q)
    r2 = client.get("/api/scene3d/frame.bin", params=q)
    assert r1.status_code == r2.status_code == 200
    assert r1.content[:4] == b"FW3D" and r2.content == r1.content
    assert len(calls) == 1


def test_all_nan_fields_are_dropped(patched, monkeypatch):
    async def nan_w(model, run, step, dom):
        g = _grids(True)
        g["w"] = np.full_like(g["w"], np.nan)          # ω missing from the archive
        return g
    monkeypatch.setattr(xsection, "fetch_grids", nan_w)
    _, a = _build(StubModel())
    assert "omega" not in a


def test_builds_run_one_at_a_time(patched, monkeypatch):
    active, peak = [0], [0]
    real = scene3d._frame_bytes

    def counting(*args):
        import time
        active[0] += 1
        peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        try:
            return real(*args)
        finally:
            active[0] -= 1
    monkeypatch.setattr(scene3d, "_frame_bytes", counting)

    async def three():
        await asyncio.gather(*(scene3d.build_frame(StubModel(), RUN, 0, BOX) for _ in range(3)))
    asyncio.run(three())
    assert peak[0] == 1

