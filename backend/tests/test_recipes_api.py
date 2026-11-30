import runpy
import sys

import pytest
import xarray as xr

from app.recipes import api, errors
from app.recipes.data import ReceitaErro
from app.recipes.errors import format_error
from test_recipes_data import ctx, fake_env, line_ctx, point_ctx, tmp_archive, case_ctx  # noqa: F401


@pytest.fixture(autouse=True)
def _clean_receita():
    sys.modules.pop("receita", None)
    yield
    sys.modules.pop("receita", None)


def err(tmp_path, code, datasets=()):
    f = tmp_path / "r.py"
    f.write_text(code)
    try:
        runpy.run_path(str(f))
    except BaseException as e:  # noqa: BLE001
        return format_error(e, f, datasets)
    raise AssertionError("não falhou")


def test_install_exposes_api(fake_env):
    r = api.install(ctx(p={"nivel": 700, "_dados": "regiao"}))
    import receita
    assert receita is r and receita.p == {"nivel": 700}
    assert "Teste" in receita.subtitulo() and "Run 30/11 00 UTC" in receita.subtitulo()
    assert receita.subtitulo().endswith("Válido 30/11 12 UTC (+12 h)")
    assert receita.campos(["t"], [700])["t"].shape[0] == 1
    assert isinstance(receita._datasets[0], xr.Dataset)
    assert receita.contexto.regiao["id"] == "iberia" and len(receita.contexto.regiao["caixa"]) == 4
    assert receita.contexto.modelo["id"] == "gfs" and receita.contexto.fonte_dados == "teste"
    assert receita.ReceitaErro is ReceitaErro


def test_status_callbacks_and_line(fake_env):
    msgs = []
    r = api.install(line_ctx(), msgs.append)
    assert r.linha_inicio == (38.7, -9.1) and r.linha_fim == (43.3, -2.0)
    r.corte(["t"], pontos=20)
    assert msgs == ["A obter dados…", "A correr…"]


def test_point_and_series(fake_env):
    r = api.install(point_ctx())
    assert r.linha_inicio is None and r.sondagem().shape[1] == 8
    assert len(r.serie(["t2m"], horas=6)) > 0


def test_subtitulo_caso(tmp_archive, fake_env):
    r = api.install(case_ctx())
    assert r.subtitulo() == "Teste ecmwf · evento «Kristin» · Análise 28/01 12 UTC"


def test_syntax_error_line(tmp_path):
    f = tmp_path / "r.py"
    f.write_text("x = 1\ny = (\n")
    with pytest.raises(SyntaxError) as ei:
        runpy.run_path(str(f))
    d = format_error(ei.value, f)
    assert d["titulo"].startswith("Erro de sintaxe na linha 2")


@pytest.mark.parametrize("indent", ["    ", "\t", "  \t "])
def test_syntax_error_caret_on_indented_line(tmp_path, indent):
    # o código mostrado vem sem a indentação: a coluna tem de contar a partir dele
    f = tmp_path / "r.py"
    f.write_text(f"if True:\n{indent}x = (1 +\n")
    with pytest.raises(SyntaxError) as ei:
        runpy.run_path(str(f))
    d = format_error(ei.value, f)
    assert d["linha"] == 2 and d["codigo"] == "x = (1 +"
    assert d["codigo"][d["coluna"] - 1] == "("      # CPython 3.12: «'(' was never closed»
    f.write_text("if True:\n    x = = 3\n")
    with pytest.raises(SyntaxError) as ei:
        runpy.run_path(str(f))
    d = format_error(ei.value, f)
    assert d["codigo"] == "x = = 3" and d["codigo"][d["coluna"] - 1] == "="


def test_runtime_error_points_to_recipe_line(tmp_path):
    d = err(tmp_path, "import numpy as np\n\nnp.zeros(3)[7]\n")
    assert d["linha"] == 3 and d["codigo"] == "np.zeros(3)[7]" and "IndexError" in d["titulo"]
    assert "Traceback" in d["detalhes"]


def test_module_not_found_hint(tmp_path):
    d = err(tmp_path, "import siphon\n")
    assert "não inclui o pacote siphon" in d["dica"] and d["linha"] == 1


def test_receitaerro_has_no_traceback(tmp_path):
    d = err(tmp_path, "from app.recipes.data import ReceitaErro\nraise ReceitaErro('falta X')\n")
    assert d["detalhes"] in ("", None) and d["titulo"] == "A receita não pôde obter os dados"
    assert d["mensagem"] == "falta X"


def test_keyerror_lists_variables(tmp_path):
    ds = xr.Dataset({"t": ("x", [1]), "u": ("x", [2])})
    d = err(tmp_path, "{'a': 1}['zz']\n", [ds])
    assert "t, u" in d["dica"]
    d = err(tmp_path, "{'a': 1}['t']\n", [ds])
    assert not d["dica"]


def test_units_hint(tmp_path):
    d = err(tmp_path, "from metpy.units import units\nunits('K') + units('m')\n")
    assert "Verifique as unidades" in d["dica"]


def test_get_test_data_blocked():
    with pytest.raises(ReceitaErro, match="dados de teste do MetPy"):
        errors.blocked_get_test_data("narr_example.nc")


def test_receitaerro_points_to_recipe_line(tmp_path, fake_env):
    # erro de dados dentro de receita.campos: a linha da receita aparece, sem traceback
    api.install(ctx())
    d = err(tmp_path, "import receita\n\nds = receita.campos(['t'], [850])\nreceita.campos(['xyz'])\n")
    assert d["linha"] == 4 and d["codigo"] == "receita.campos(['xyz'])"
    assert d["titulo"] == "A receita não pôde obter os dados" and not d["detalhes"]


def test_get_test_data_points_to_recipe_line(tmp_path):
    d = err(tmp_path, "from app.recipes.errors import blocked_get_test_data as get_test_data\n"
                      "x = 1\n    \nget_test_data('narr_example.nc', False)\n")
    assert d["linha"] == 4 and d["codigo"] == "get_test_data('narr_example.nc', False)"
    assert "troque esta linha" in d["mensagem"] and not d["detalhes"]
