"""As seis receitas iniciais (``receitas/`` na raiz do repositório) correm com o modelo falso.

Nunca vão à rede nem ao arquivo real: ``FORECAST_RECEITAS_MODELO="recipe_fakes:make_model"``.
A sondagem observada («Skew-T avançado» com ``observada = sim``) fica de fora: precisa de rede.
"""
from pathlib import Path

import pytest

from app import config
from app.recipes import runner
from app.recipes.header import parse_header
from test_recipes_data import LINE, REQ, data, fake_env  # noqa: F401
from test_recipes_runner import wait

EX = config.ROOT / "receitas"
EXAMPLES = ["Skew-T avançado.py", "Mapa de quatro painéis.py",
            "Corte vertical θ, vento e humidade.py", "Análise isentrópica.py",
            "Q-vectors e forçamento.py", "Meteograma MetPy.py"]
LISBOA = {"lat": 38.72, "lon": -9.14, "nome": "Lisboa"}
MADRID = {"lat": 40.42, "lon": -3.70, "nome": "Madrid"}


@pytest.fixture
def recipes_tmp(tmp_path, monkeypatch):
    rec = tmp_path / "receitas"
    rec.mkdir()
    monkeypatch.setenv("FORECAST_RECEITAS", str(rec))
    monkeypatch.setattr(runner, "JOBS_DIR", tmp_path / "jobs")
    yield rec
    for j in list(runner._jobs):
        runner.stop_job(j)
    runner._jobs.clear()


def ctx_for(info) -> dict:
    """Contexto de previsão (modelo falso) com o local que o cabeçalho pede e os valores por
    omissão dos parâmetros, como o formulário os envia."""
    p = {q.nome: q.valor for q in info.params}
    req = {**REQ, "p": {**p, "_dados": info.dados}}
    if info.dados == "ponto":
        req["ponto"] = dict(LISBOA)
    elif info.dados == "linha":
        req["linha"] = {"a": dict(LISBOA), "b": dict(MADRID)}
    else:
        req["regiao"] = "iberia"
    return data.Ctx.from_request(req).to_json()


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_runs(name, recipes_tmp, fake_env):  # noqa: F811
    info = parse_header((EX / name).read_text(encoding="utf-8"), Path(name).stem)
    assert info.avisos == [] and info.nome == Path(name).stem
    st = wait(runner.start_job(EX / name, ctx_for(info), timeout=120), 150)
    assert st["estado"] == "terminado", (st["erro"], st["saida"])
    assert st["figuras"] >= 1


def test_examples_never_use_network_helpers():
    assert sorted(f.name for f in EX.glob("*.py")) == sorted(EXAMPLES)
    assert (EX / "_LEIA-ME.txt").is_file() and not (EX / ".keep").exists()
    for f in EX.glob("*.py"):
        s = f.read_text(encoding="utf-8")
        assert "get_test_data" not in s and "siphon" not in s, f.name
        assert "galeria MetPy (BSD-3)" in s, f.name
