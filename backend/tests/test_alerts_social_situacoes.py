"""Situações: agrupar eventos de fenómenos diferentes numa só série, e o registo das entregas."""
import json

import pytest

from alerts_social_helpers import codigo, dia, evento, fixture
from app.alerts import events
from app.alerts.social import situacoes


def _ev(phen, dias, eid=None, status="confirmado"):
    return evento(phen, [dia(d) for d in dias], ["Guarda"], "laranja", status=status, eid=eid)


def _nada(_serie):
    return []


def test_um_evento_cria_serie():
    e = evento("nevoeiro", ["2026-12-03"], ["Guarda"], None)
    assert situacoes.agrupar([e], {}, _nada) == {"situacao-20261203": [e["id"]]}


def test_temporal_junta():
    ev = [_ev("vento", [7, 8], "v"), _ev("chuva", [8], "c"), _ev("mar", [8, 9], "m")]
    assert situacoes.agrupar(ev, {}, _nada) == {"situacao-20261207": ["v", "c", "m"]}


def test_um_dia_de_intervalo_junta_dois_nao():
    assert len(situacoes.agrupar([_ev("vento", [7], "v"), _ev("chuva", [9], "c")], {}, _nada)) == 1
    assert len(situacoes.agrupar([_ev("vento", [7], "v"), _ev("chuva", [10], "c")], {}, _nada)) == 2


def test_novo_evento_entra_na_serie_existente():
    sits = {"situacao-20261206": {"eventos": ["v"], "dias": [dia(6), dia(7)], "entregas": []}}
    ev = [_ev("vento", [6, 7], "v"), _ev("chuva", [7], "c")]
    assert situacoes.agrupar(ev, sits, _nada) == {"situacao-20261206": ["v", "c"]}


def test_colisao_de_nome():
    sits = {"situacao-20261207": {"eventos": ["antigo"], "dias": [dia(7)], "entregas": []}}
    assert situacoes.agrupar([_ev("vento", [7], "v")], sits, _nada) == {
        "situacao-20261207-2": ["v"]}


def test_colisao_de_nome_entre_novas_series():
    ev = [_ev("vento", [7], "v"), _ev("chuva", [12], "c")]
    sits = {"situacao-20261212": {"eventos": ["antigo"], "dias": [dia(12)], "entregas": []}}
    assert situacoes.agrupar(ev, sits, _nada) == {
        "situacao-20261207": ["v"], "situacao-20261212-2": ["c"]}


def _dividida():
    ev = [_ev("vento", [7], "v"), _ev("chuva", [12], "c")]
    sits = {"situacao-20261207": {"eventos": ["v", "c"], "dias": [dia(7), dia(12)],
                                  "entregas": []}}
    return ev, sits


def test_divisao_fica_quem_tem_publicacao():
    ev, sits = _dividida()
    pub = lambda s: [{"registo": {"vento": {"evento": "c", "area": "GDA"}}}]
    r = situacoes.agrupar(ev, sits, pub)
    # fica com a série quem tem a publicação; o outro grupo começa uma nova (nome já usado: -2)
    assert r == {"situacao-20261207": ["c"], "situacao-20261207-2": ["v"]}


def test_divisao_registo_em_lista():
    ev, sits = _dividida()
    pub = lambda s: [{"registo": [{"evento": "x"}, {"evento": "c"}]}]
    assert situacoes.agrupar(ev, sits, pub)["situacao-20261207"] == ["c"]


def test_divisao_sem_publicacao_fica_o_dia_mais_cedo():
    ev, sits = _dividida()
    r = situacoes.agrupar(ev[::-1], sits, _nada)
    assert r == {"situacao-20261207": ["v"], "situacao-20261212": ["c"]}


def test_ignora_nao_confirmados():
    ev = [_ev("vento", [7], "a", "vigilancia"), _ev("chuva", [7], "b", "descartado"),
          _ev("mar", [7], "c", "cancelado")]
    assert situacoes.agrupar(ev, {}, _nada) == {}


def test_agrupar_nao_toca_em_ficheiros(monkeypatch, tmp_path):
    monkeypatch.setattr(situacoes, "ENTREGUES", tmp_path / "x" / "e.json")
    situacoes.agrupar([_ev("vento", [7], "v")], {}, _nada)
    assert not (tmp_path / "x").exists()


def test_carregar_sem_ficheiro(monkeypatch, tmp_path):
    monkeypatch.setattr(situacoes, "ENTREGUES", tmp_path / "e.json")
    assert situacoes.carregar() == {"situacoes": {}}


def test_guardar_atomico(monkeypatch, tmp_path):
    f = tmp_path / "e.json"
    monkeypatch.setattr(situacoes, "ENTREGUES", f)
    d = {"situacoes": {"s": {"eventos": ["a"], "dias": [dia(7)], "entregas": [],
                             "cancelamento": False, "verificacao": False, "retirada": False}}}
    situacoes.guardar(d)
    assert situacoes.carregar() == d
    assert [p.name for p in tmp_path.iterdir()] == ["e.json"]
    # uma falha a meio não estraga o ficheiro anterior
    monkeypatch.setattr(situacoes.json, "dumps", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        situacoes.guardar({"situacoes": {}})
    assert json.loads(f.read_text()) == d
    assert [p.name for p in tmp_path.iterdir()] == ["e.json"]


def test_default_social_desligado():
    assert events.DEFAULTS["social"] == {
        "ativo": False, "caixa": "~/Library/Application Support/Isoline/caixa"}


def test_fixture_e_helpers():
    f = fixture()
    assert f["evento"]["id"] == "nevoeiro-20261201"
    assert list(f["evento"]["areas"]) == ["GDA", "VIS", "VRL"]
    assert codigo("Guarda") == "GDA"
    assert situacoes.agrupar([f["evento"]], {}, _nada) == {"situacao-20261203": ["nevoeiro-20261201"]}


def test_caixa_copiada_igual():
    from pathlib import Path
    from app.alerts import isoline_caixa
    orig = Path.home() / "Projetos/Isoline/publicador/publicador/caixa.py"
    if orig.exists():
        assert isoline_caixa.__file__ and \
            Path(isoline_caixa.__file__).read_text().split("\n", 1)[1] == orig.read_text()
