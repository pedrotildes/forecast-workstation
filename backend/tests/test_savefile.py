from fastapi.testclient import TestClient

from app import main, savefile


def test_save_requires_desktop(monkeypatch):
    monkeypatch.setattr(savefile, "is_desktop", lambda: False)
    c = TestClient(main.app)
    assert c.get("/api/export/mode").json() == {"desktop": False}
    r = c.post("/api/export/save", params={"name": "x.png"}, content=b"abc")
    assert r.status_code == 409
    assert "app" in r.json()["detail"]


def test_save_writes_file(monkeypatch, tmp_path):
    target = tmp_path / "x.png"
    monkeypatch.setattr(savefile, "is_desktop", lambda: True)
    monkeypatch.setattr(savefile, "ask_path", lambda name: str(target))
    c = TestClient(main.app)
    assert c.get("/api/export/mode").json() == {"desktop": True}
    r = c.post("/api/export/save", params={"name": "x.png"}, content=b"\x89PNGdata")
    assert r.status_code == 200 and r.json() == {"path": str(target)}
    assert target.read_bytes() == b"\x89PNGdata"


def test_save_cancelled(monkeypatch):
    monkeypatch.setattr(savefile, "is_desktop", lambda: True)
    monkeypatch.setattr(savefile, "ask_path", lambda name: None)
    r = TestClient(main.app).post("/api/export/save", params={"name": "x.png"}, content=b"a")
    assert r.status_code == 200 and r.json() == {"path": None}


def test_save_rejects_bad_name(monkeypatch):
    monkeypatch.setattr(savefile, "is_desktop", lambda: True)
    monkeypatch.setattr(savefile, "ask_path", lambda name: "/tmp/never")
    r = TestClient(main.app).post("/api/export/save", params={"name": "../x"}, content=b"a")
    assert r.status_code == 400
