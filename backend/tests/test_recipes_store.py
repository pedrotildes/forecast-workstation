from pathlib import Path

import pytest

from app.recipes import store
from app.recipes.header import parse_header
from app.recipes.store import (duplicate, editor_command, ensure_folder,
                               list_recipes, recipe_path, restore_examples)

HDR = """# Receita: Skew-T avançado
# Descrição: Perfil vertical com parcela.
# Dados: ponto
# Parâmetro: parcela = ML (SB, ML, MU)
# Parâmetro: topo = 100
# Parâmetro: theta = 300.5
# Parâmetro: titulo = Lisboa
import receita
# Receita: ignorado (já não é cabeçalho)
"""


def test_parse_full():
    i = parse_header(HDR, "skewt")
    assert (i.id, i.nome, i.dados) == ("skewt", "Skew-T avançado", "ponto")
    assert i.descricao == "Perfil vertical com parcela."
    assert [(p.nome, p.valor, p.opcoes) for p in i.params] == [
        ("parcela", "ML", ["SB", "ML", "MU"]), ("topo", 100, None),
        ("theta", 300.5, None), ("titulo", "Lisboa", None)]
    assert i.avisos == []


def test_parse_defaults_and_regiao_accent():
    i = parse_header("# Dados: região\nimport x\n", "meu_mapa")
    assert (i.nome, i.dados, i.params) == ("meu_mapa", "regiao", [])


def test_parse_no_header():
    assert parse_header("import numpy\n", "x").dados == "regiao"


def test_parse_malformed_lines_warn():
    i = parse_header("# Dados: lugar\n# Parâmetro: = 3\n# Parâmetro: n = 1 (1, 2\n", "x")
    assert i.dados == "regiao" and len(i.avisos) == 3


def test_parse_numeric_options():
    i = parse_header("# Parâmetro: n = 2 (1, 2, 3.5)\n", "x")
    assert i.params[0].valor == 2 and i.params[0].opcoes == [1, 2, 3.5]


def test_parse_default_not_in_options_warns_and_is_offered():
    # o formulário mostrava 850 e a receita recebia 300: o valor inicial passa a ser a 1.ª opção
    i = parse_header("# Parâmetro: nivel = 300 (850, 700, 500)\n", "x")
    assert i.params[0].valor == 300 and i.params[0].opcoes == [300, 850, 700, 500]
    assert len(i.avisos) == 1 and "nivel" in i.avisos[0] and "300" in i.avisos[0]
    assert not parse_header("# Parâmetro: n = 2 (1, 2, 3.5)\n", "x").avisos


@pytest.fixture
def pastas(tmp_path, monkeypatch):
    d = tmp_path / "user"
    ex = tmp_path / "ex"
    ex.mkdir()
    (ex / "a.py").write_text("# Receita: A\n")
    (ex / "b.py").write_text("# Receita: B\n")
    (ex / "_LEIA-ME.txt").write_text("leia")
    (ex / ".keep").write_text("")
    monkeypatch.setenv("FORECAST_RECEITAS", str(d))
    monkeypatch.setattr(store, "examples_dir", lambda: ex)
    return d


def test_ensure_folder_copies_once(pastas):
    d = ensure_folder()
    assert d == pastas
    assert {p.name for p in d.iterdir()} == {"a.py", "b.py", "_LEIA-ME.txt"}
    (d / "a.py").write_text("editado")
    (d / "b.py").unlink()
    ensure_folder()
    assert (d / "a.py").read_text() == "editado"
    assert not (d / "b.py").exists()


def test_restore_only_missing(pastas):
    d = ensure_folder()
    (d / "a.py").write_text("editado")
    (d / "b.py").unlink()
    assert restore_examples() == ["b.py"] and (d / "a.py").read_text() == "editado"
    assert not (d / ".keep").exists()


def test_list_recipes_sorted_hides_underscore(pastas):
    d = ensure_folder()
    (d / "_oculta.py").write_text("# Receita: Zzz\n")
    (d / "c.py").write_text("# Receita: Alpha\n")
    assert [i.nome for i in list_recipes()] == ["A", "Alpha", "B"]
    assert "_oculta" not in [i.id for i in list_recipes()]
    assert recipe_path("_oculta").name == "_oculta.py"


def test_list_recipes_hides_appledouble(pastas):
    # cópias por pen USB/rede (exFAT/SMB) trazem «._Nome.py» do macOS: não são receitas
    d = ensure_folder()
    (d / "._a.py").write_bytes(b"\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X")
    (d / ".oculta.py").write_text("# Receita: Zzz\n")
    assert [i.id for i in list_recipes()] == ["a", "b"]


def test_duplicate_accents_and_collisions(pastas):
    d = ensure_folder()
    (d / "Análise θ.py").write_text("# Receita: Isentrópica\nx = 1\n")
    assert duplicate("Análise θ") == "Análise θ (cópia)"
    assert duplicate("Análise θ") == "Análise θ (cópia 2)"
    assert "# Receita: Isentrópica (cópia)" in (d / "Análise θ (cópia).py").read_text()
    assert duplicate("Análise θ (cópia)") == "Análise θ (cópia) (cópia)"


def test_recipe_path_rejects_escape(pastas):
    ensure_folder()
    for bad in ("../x", "/etc/passwd", "nao_existe", "a/../a", ""):
        with pytest.raises(KeyError):
            recipe_path(bad)


def test_editor_command_order(monkeypatch, tmp_path):
    p = tmp_path / "r.py"
    monkeypatch.setenv("FORECAST_EDITOR", "/x/meu-editor")
    assert editor_command(p) == ["/x/meu-editor", str(p)]
    monkeypatch.delenv("FORECAST_EDITOR")
    monkeypatch.setattr(store, "_platform", lambda: "darwin")
    monkeypatch.setattr(Path, "exists", lambda self: str(self) == store.VSCODE_MAC)
    assert editor_command(p) == ["open", "-a", "Visual Studio Code", str(p)]
    monkeypatch.setattr(Path, "exists", lambda self: False)
    assert editor_command(p) == ["open", "-t", str(p)]
    assert editor_command(p)[:2] != ["open", str(p)]
    monkeypatch.setattr(store, "_platform", lambda: "win32")
    monkeypatch.setattr(store.shutil, "which", lambda n: "C:/code.cmd" if n == "code" else None)
    assert editor_command(p) == ["C:/code.cmd", str(p)]
    monkeypatch.setattr(store.shutil, "which", lambda n: None)
    assert editor_command(p) == ["notepad", str(p)]
