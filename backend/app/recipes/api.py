"""O módulo ``receita`` que o script do professor importa (``import receita``)."""
from __future__ import annotations

import sys
import types
from collections.abc import Callable
from types import SimpleNamespace

from ..regions import REGIONS
from . import data
from .data import ReceitaErro


def install(ctx: data.Ctx, status: Callable[[str], None] = lambda s: None) -> types.ModuleType:
    """Cria o módulo ``receita`` para este contexto e regista-o em ``sys.modules``."""
    m = types.ModuleType("receita", "Dados da aplicação Forecast para receitas MetPy.")
    base = data.source_model(ctx)
    reg = REGIONS.get(ctx.regiao) if ctx.regiao else None
    m.p = {k: v for k, v in ctx.p.items() if not str(k).startswith("_")}
    m.contexto = SimpleNamespace(
        fonte=ctx.fonte, modelo={"id": ctx.modelo, "nome": base.name}, run=ctx.run,
        passo=ctx.passo, valido=ctx.valido, evento=ctx.evento, ponto=ctx.ponto, linha=ctx.linha,
        regiao={"id": ctx.regiao, "nome": reg.name, "caixa": tuple(reg.extent)} if reg else None,
        fonte_dados=getattr(base, "source", ""))
    m.linha_inicio, m.linha_fim = data.linha_pontos(ctx) if ctx.linha else (None, None)
    m.ReceitaErro = ReceitaErro
    m._datasets = []

    def _run(fn, *a, **k):
        status("A obter dados…")
        out = fn(ctx, *a, **k)
        status("A correr…")
        if hasattr(out, "data_vars"):
            m._datasets.append(out)
        return out

    def subtitulo() -> str:
        nome = base.name
        if ctx.fonte == "caso":
            ev = (ctx.evento or {}).get("name") or (ctx.evento or {}).get("id") or ""
            return f"{nome} · evento «{ev}» · Análise {ctx.valido:%d/%m %H} UTC"
        res = getattr(base, "resolution", "")
        return (f"{nome} {res} · Run {ctx.run:%d/%m %H} UTC · "
                f"Válido {ctx.valido:%d/%m %H} UTC (+{ctx.passo} h)").replace("  ", " ")

    m.subtitulo = subtitulo
    m.campos = lambda variaveis, niveis=None: _run(data.campos, variaveis, niveis)
    m.corte = lambda variaveis, pontos=100: _run(data.corte, variaveis, pontos)
    m.sondagem = lambda observada=False: _run(data.sondagem, observada)
    m.serie = lambda variaveis=None, horas=120: _run(data.serie, variaveis, horas)
    sys.modules["receita"] = m
    return m
