import subprocess
import time
from urllib.parse import quote, unquote

import pytest
from fastapi.testclient import TestClient

from app import main
from app.recipes import runner, store
from test_recipes_data import CASE_REQ, REQ, fake_env, tmp_archive  # noqa: F401

EXAMPLE = ("# Receita: Exemplo\n# Descrição: Um exemplo\n# Dados: regiao\n"
           "# Parâmetro: nivel = 500\n"
           "import matplotlib.pyplot as plt\nplt.plot([1, 2])\n")
ACCENTED = "Análise θ"
SLEEPER = "# Receita: Dorminhoco\nimport time\ntime.sleep(60)\n"


@pytest.fixture
def recipes_tmp(tmp_path, monkeypatch):
    ex = tmp_path / "exemplos"
    ex.mkdir()
    (ex / "Exemplo.py").write_text(EXAMPLE, encoding="utf-8")
    monkeypatch.setattr(store, "examples_dir", lambda: ex)
    rec = tmp_path / "receitas"          # ainda não existe: a listagem cria-a
    monkeypatch.setenv("FORECAST_RECEITAS", str(rec))
    monkeypatch.setattr(runner, "JOBS_DIR", tmp_path / "jobs")
    yield rec
    for j in list(runner._jobs):
        runner.stop_job(j)
    runner._jobs.clear()


@pytest.fixture
def client():
    return TestClient(main.app)


def poll(client, job, s=60):
    end = time.monotonic() + s
    while time.monotonic() < end:
        st = client.get(f"/api/recipes/job/{job}").json()
        if st["estado"] != "a correr":
            return st
        time.sleep(0.1)
    client.post(f"/api/recipes/job/{job}/stop")
    raise AssertionError("não terminou")


def test_list_creates_folder_and_examples(client, recipes_tmp):
    assert not recipes_tmp.exists()
    r = client.get("/api/recipes")
    assert r.status_code == 200 and recipes_tmp.is_dir()
    assert unquote(r.headers["X-Receitas-Pasta"]) == str(recipes_tmp)
    [info] = r.json()
    assert info["id"] == "Exemplo" and info["nome"] == "Exemplo" and info["dados"] == "regiao"
    assert [(q["nome"], q["valor"]) for q in info["params"]] == [("nivel", 500)]
    assert info["avisos"] == []


def test_folder_header_is_url_encoded(client, recipes_tmp, tmp_path, monkeypatch):
    pasta = tmp_path / "Receitas Forecast ç"
    monkeypatch.setenv("FORECAST_RECEITAS", str(pasta))
    r = client.get("/api/recipes")
    assert r.headers["X-Receitas-Pasta"] == quote(str(pasta))
    r.headers["X-Receitas-Pasta"].encode("ascii")


def test_run_and_poll_and_fig(client, recipes_tmp, fake_env):
    client.get("/api/recipes")
    r = client.post("/api/recipes/run", json={**REQ, "id": "Exemplo", "p": {"nivel": 500}})
    assert r.status_code == 200, r.text
    j = r.json()["job"]
    st = poll(client, j)
    assert st["estado"] == "terminado", st
    assert client.get(f"/api/recipes/job/{j}/fig/1.png").content[:4] == b"\x89PNG"
    assert client.get(f"/api/recipes/job/{j}/fig/1.png?dpi=300").status_code == 200
    assert client.get(f"/api/recipes/job/{j}/fig/1.pdf").content[:4] == b"%PDF"
    assert client.get(f"/api/recipes/job/{j}/fig/9.png").status_code == 404
    assert client.get(f"/api/recipes/job/{j}/fig/1.png?dpi=72").status_code == 400


def test_run_case_point_outside_region(client, recipes_tmp, fake_env, tmp_archive):
    client.get("/api/recipes")
    body = {**CASE_REQ, "id": "Exemplo", "ponto": {"lat": 60, "lon": 40, "nome": ""},
            "p": {}}
    r = client.post("/api/recipes/run", json=body)
    assert r.status_code == 400
    assert "fora da região do evento" in r.json()["detail"]


def test_run_busy_409(client, recipes_tmp, fake_env):
    client.get("/api/recipes")
    (recipes_tmp / "Dorminhoco.py").write_text(SLEEPER, encoding="utf-8")
    j = client.post("/api/recipes/run", json={**REQ, "id": "Dorminhoco", "p": {}}).json()["job"]
    r = client.post("/api/recipes/run", json={**REQ, "id": "Exemplo", "p": {}})
    assert r.status_code == 409 and r.json() == {"detail": "Já está a correr uma receita."}
    assert client.post(f"/api/recipes/job/{j}/stop").json() == {"ok": True}
    assert poll(client, j)["estado"] == "parado"
    assert client.post(f"/api/recipes/job/{j}/stop").json() == {"ok": False}


def test_routes_accented_id(client, recipes_tmp, monkeypatch):
    client.get("/api/recipes")
    (recipes_tmp / f"{ACCENTED}.py").write_text(f"# Receita: {ACCENTED}\n", encoding="utf-8")
    r = client.post(f"/api/recipes/{quote(ACCENTED)}/duplicate")
    assert r.status_code == 200 and r.json()["id"] == "Análise θ (cópia)"
    ids = [i["id"] for i in client.get("/api/recipes").json()]
    assert "Análise θ (cópia)" in ids
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, *a, **k: calls.append(cmd))
    r = client.post(f"/api/recipes/{quote('Análise θ (cópia)')}/open")
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert calls == [store.editor_command(recipes_tmp / "Análise θ (cópia).py")]


def test_unknown_recipe_404(client, recipes_tmp, fake_env, monkeypatch):
    client.get("/api/recipes")
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("não devia abrir"))
    assert client.post("/api/recipes/run", json={**REQ, "id": "Nada", "p": {}}).status_code == 404
    assert client.post("/api/recipes/Nada/open").status_code == 404
    assert client.post("/api/recipes/Nada/duplicate").status_code == 404
    assert client.post(f"/api/recipes/{quote('../x')}/open").status_code in (404, 405)
    assert client.get("/api/recipes/job/000000000000").status_code == 404
    assert client.post("/api/recipes/job/000000000000/stop").status_code == 404
    assert client.get("/api/recipes/job/000000000000/fig/1.png").status_code == 404


def test_folder_open_and_restore_not_shadowed(client, recipes_tmp, monkeypatch):
    client.get("/api/recipes")
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, *a, **k: calls.append(cmd))
    r = client.post("/api/recipes/folder/open")
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert len(calls) == 1 and str(recipes_tmp) in calls[0]
    (recipes_tmp / "Exemplo.py").unlink()
    r = client.post("/api/recipes/restore")
    assert r.json() == {"copiados": ["Exemplo.py"]}
    assert (recipes_tmp / "Exemplo.py").is_file()
