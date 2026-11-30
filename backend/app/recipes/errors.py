"""Erros legíveis para o professor: traduz a exceção de uma receita em título, linha e dica."""
from __future__ import annotations

import traceback
from pathlib import Path

from .data import ReceitaErro

HINT_MODULE = ("A aplicação não inclui o pacote {pkg}. Use `receita.campos()` ou "
               "`receita.sondagem()` em vez de ir buscar dados à internet.")
HINT_UNITS = ("Verifique as unidades: use `* units(...)` nos números e `.metpy.quantify()` "
              "nos dados do xarray.")
MSG_TEST_DATA = ("Os dados de teste do MetPy não vêm na aplicação; troque esta linha por "
                 "`receita.…`.")


def blocked_get_test_data(*a, **k):
    raise ReceitaErro(MSG_TEST_DATA)


def _same(a: str, b: Path) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except (OSError, ValueError):
        return False


def _var_names(datasets) -> list[str]:
    names: list[str] = []
    for ds in datasets or ():
        for n in list(getattr(ds, "data_vars", [])) + list(getattr(ds, "coords", [])):
            if n not in names:
                names.append(str(n))
    return names


def _hint(exc: BaseException, datasets) -> str:
    if isinstance(exc, ModuleNotFoundError):
        pkg = (exc.name or "").split(".")[0] or "pedido"
        return HINT_MODULE.format(pkg=pkg)
    if isinstance(exc, KeyError) and exc.args and datasets:
        key = exc.args[0]
        data_vars = [str(n) for ds in datasets for n in getattr(ds, "data_vars", [])]
        if isinstance(key, str) and key not in _var_names(datasets) and data_vars:
            return "Variáveis disponíveis: " + ", ".join(dict.fromkeys(data_vars))
    try:
        from pint.errors import DimensionalityError, UndefinedUnitError
        if isinstance(exc, (DimensionalityError, UndefinedUnitError)):
            return HINT_UNITS
    except ImportError:  # pragma: no cover
        pass
    return ""


def format_error(exc: BaseException, recipe_path: Path, datasets: list = ()) -> dict:
    """``{titulo, mensagem, linha, coluna, codigo, dica, detalhes}`` para o ecrã da receita."""
    d = {"titulo": "", "mensagem": "", "linha": None, "coluna": None, "codigo": "",
         "dica": "", "detalhes": ""}
    if isinstance(exc, SyntaxError):
        n = exc.lineno
        text = (exc.text or "").rstrip("\n")
        codigo = text.strip()
        # o código mostrado vem sem a indentação (um tab conta como um carácter, como no
        # offset do Python): a coluna passa a contar a partir do primeiro carácter visível
        col = exc.offset
        if col is not None:
            col = max(1, col - (len(text) - len(text.lstrip())))
        d.update(titulo=f"Erro de sintaxe na linha {n}" if n else "Erro de sintaxe",
                 mensagem=exc.msg or str(exc), linha=n, coluna=col, codigo=codigo)
        return d
    frames = [f for f in traceback.extract_tb(exc.__traceback__) if _same(f.filename, recipe_path)]
    if isinstance(exc, ReceitaErro):
        # só a mensagem, sem traceback; mas com a linha da receita que pediu os dados (a do
        # get_test_data diz «troque esta linha», por isso a linha tem de aparecer)
        d.update(titulo="A receita não pôde obter os dados", mensagem=str(exc))
        if frames:
            d.update(linha=frames[-1].lineno, codigo=(frames[-1].line or "").strip())
        return d
    msg = str(exc.args[0]) if isinstance(exc, KeyError) and exc.args else str(exc)
    d["mensagem"] = msg
    d["dica"] = _hint(exc, datasets)
    d["detalhes"] = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    name = type(exc).__name__
    if frames:
        f = frames[-1]
        d.update(linha=f.lineno, codigo=(f.line or "").strip(),
                 titulo=f"Erro na linha {f.lineno}: {name}")
    else:
        d["titulo"] = f"Erro: {name}"
    return d
