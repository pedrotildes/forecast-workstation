import asyncio

import pytest

from app import archive, cases, scene3d
from app.models import MODELS
from app.models.base import Domain


def _touch(root, model, run, step, levels):
    d = root / model / run / f"{step:03d}"
    d.mkdir(parents=True, exist_ok=True)
    for p in levels:
        (d / f"t_{p}.npz").write_bytes(b"x")


def test_scene_times_full_levels_only(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "FIELDS_DIR", tmp_path)
    full23 = list(range(100, 1001, 40))[:23]
    _touch(tmp_path, "gfs", "2026111100", 0, full23)
    _touch(tmp_path, "gfs", "2026111100", 3, [850, 700, 500, 250])          # key levels only
    _touch(tmp_path, "era5", "2026111100", 0, list(range(100, 1001, 34))[:27])
    _touch(tmp_path, "era5", "2026111100", 3, list(range(100, 1001, 34))[:27])
    ev = {"start": "2026-11-11T00:00", "end": "2026-11-11T05:00"}
    gfs = scene3d.scene_times("gfs", ev)
    assert gfs == [{"time": "2026-11-11T00:00:00", "run": "2026111100", "step": 0}]
    era5 = scene3d.scene_times("era5", ev)
    assert [t["time"] for t in era5] == ["2026-11-11T00:00:00", "2026-11-11T03:00:00"]
    assert era5[1]["run"] == "2026111100" and era5[1]["step"] == 3


@pytest.fixture
def event_domain(monkeypatch):
    monkeypatch.setattr(cases, "_domain", lambda model=None: Domain(-42.0, 14.0, 24.0, 52.0))


def test_scene_box_from_track(event_domain, monkeypatch):
    track = [{"time": "2026-11-11T00:00:00", "lat": 34.0, "lon": -21.0, "p": 990.0},
             {"time": "2026-11-12T12:00:00", "lat": 43.0, "lon": 5.0, "p": 989.0}]

    async def fake_track(model, ev, system, ref=None):
        return track
    monkeypatch.setattr(cases, "track_analysis", fake_track)
    box, tr = asyncio.run(scene3d.scene_box(MODELS["gfs"], {"id": "x", "region": "nea"},
                                            {"name": "Charles", "lat": 34, "lon": -21, "time": "2026-11-11T00:00"}))
    assert (box.lat0, box.lat1, box.lon0, box.lon1) == (24.0, 52.0, -31.0, 14.0)
    assert tr == track


def test_scene_box_fallback_without_track(event_domain, monkeypatch):
    async def no_track(model, ev, system, ref=None):
        return []
    monkeypatch.setattr(cases, "track_analysis", no_track)
    ev = {"id": "x", "region": "nea"}
    for sysd in ({"name": "X", "lat": 40, "lon": -10, "time": "2026-11-11T00:00"}, None):
        box, tr = asyncio.run(scene3d.scene_box(MODELS["aifs"], ev, sysd))
        assert (box.lat0, box.lat1, box.lon0, box.lon1) == (24.0, 52.0, -42.0, 14.0)
        assert tr == []


def test_coastlines_inside_box():
    box = Domain(-10.0, 0.0, 36.0, 44.0)
    lines = scene3d.coastlines(box)
    assert len(lines) > 0
    for ln in lines:
        assert len(ln) >= 2
        for lon, lat in ln:
            assert -10.001 <= lon <= 0.001 and 35.999 <= lat <= 44.001


def test_pressure_ref_standard_atmosphere():
    ref = {r["p"]: r["z"] for r in scene3d.pressure_ref()}
    assert abs(ref[500] - 5574) < 5 and abs(ref[1000] - 111) < 5 and ref[100] > 16000


def test_meta_endpoint_unknown_event():
    from fastapi.testclient import TestClient

    from app.main import app
    r = TestClient(app).get("/api/cases/nao-existe/scene3d/meta")
    assert r.status_code == 404
    assert r.json()["detail"] == "evento desconhecido"


def _fake_event(monkeypatch):
    from app import main
    ev = {"id": "x", "name": "X", "region": "nea", "start": "2026-11-11T00:00", "end": "2026-11-11T06:00"}
    monkeypatch.setattr(archive, "get_event", lambda eid: ev if eid == "x" else None)
    monkeypatch.setattr(cases, "_domain", lambda model=None: Domain(-42.0, 14.0, 24.0, 52.0))

    async def no_track(model, ev, system, ref=None):
        return []
    monkeypatch.setattr(cases, "track_analysis", no_track)
    monkeypatch.setattr(scene3d, "coastlines", lambda box: [])
    return main


def test_meta_box_override_is_clipped_to_the_archive(monkeypatch):
    from fastapi.testclient import TestClient
    main = _fake_event(monkeypatch)
    r = TestClient(main.app).get("/api/cases/x/scene3d/meta",
                                 params={"model": "gfs", "lat0": 20, "lat1": 60, "lon0": -50, "lon1": 140})
    assert r.status_code == 200
    assert r.json()["box"] == {"lat0": 24.0, "lat1": 52.0, "lon0": -42.0, "lon1": 14.0}


def test_meta_box_override_outside_the_archive_is_rejected(monkeypatch):
    from fastapi.testclient import TestClient
    main = _fake_event(monkeypatch)
    r = TestClient(main.app).get("/api/cases/x/scene3d/meta",
                                 params={"model": "gfs", "lat0": 51, "lat1": 60, "lon0": -10, "lon1": 0})
    assert r.status_code == 400
    assert "caixa" in r.json()["detail"]
