"""Situações: eventos confirmados de fenómenos diferentes cujos dias se sobrepõem ou se tocam
dão uma só série de publicações; e o registo (``social_entregues.json``) do que foi entregue.

Formato do registo::

    {"situacoes": {serie: {"eventos": [ids], "dias": [iso],
                           "entregas": [{"id", "quando", "forma", "valida_ate", "resumo",
                                         "retirada"?}],
                           "cancelamento": bool, "verificacao": bool, "retirada": bool}}}
"""
from __future__ import annotations

import datetime as dt
import json
import os
from typing import Callable

from ...config import ALERTS_DIR

ENTREGUES = ALERTS_DIR / "social_entregues.json"
INTERVALO_MAX = 2      # dias entre o fim de um evento e o início do seguinte


# ------------------------------------------------------------------------- registo
def carregar() -> dict:
    try:
        d = json.loads(ENTREGUES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    if not isinstance(d.get("situacoes"), dict):
        d["situacoes"] = {}
    return d


def guardar(d: dict) -> None:
    tmp = ENTREGUES.with_name(f"{ENTREGUES.stem}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1, default=str),
                       encoding="utf-8")
        tmp.replace(ENTREGUES)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


# ------------------------------------------------------------------------ agrupar
def _intervalo(ev: dict) -> tuple[dt.date, dt.date]:
    dias = [dt.date.fromisoformat(d) for d in ev["days"]]
    return min(dias), max(dias)


def _grupos(eventos: list[dict]) -> list[list[dict]]:
    """União de eventos cujos intervalos se sobrepõem ou distam até INTERVALO_MAX dias."""
    ordem = sorted(eventos, key=lambda e: (_intervalo(e), e["id"]))
    grupos: list[list[dict]] = []
    fim = None
    for ev in ordem:
        ini, f = _intervalo(ev)
        if grupos and (ini - fim).days <= INTERVALO_MAX:
            grupos[-1].append(ev)
            fim = max(fim, f)
        else:
            grupos.append([ev])
            fim = f
    return grupos


def _citados(registo) -> set[str]:
    """Ids de eventos citados no ``registo`` de uma publicação (dict por fenómeno ou lista)."""
    out: set[str] = set()
    if isinstance(registo, dict):
        if isinstance(registo.get("evento"), str):
            out.add(registo["evento"])
        for v in registo.values():
            if isinstance(v, (dict, list)):
                out |= _citados(v)
    elif isinstance(registo, list):
        for v in registo:
            out |= _citados(v)
    return out


def agrupar(eventos: list[dict], sits: dict,
            publicadas: Callable[[str], list[dict]]) -> dict[str, list[str]]:
    """Série -> ids dos eventos ``confirmado`` dessa série. Função pura: ``sits`` é o registo
    (só lido) e ``publicadas(serie)`` devolve o que o publicador já publicou na série."""
    grupos = _grupos([e for e in eventos if e.get("status") == "confirmado" and e.get("days")])
    if not grupos:
        return {}

    pub_cache: dict[str, list[dict]] = {}

    def pub(serie: str) -> list[dict]:
        if serie not in pub_cache:
            pub_cache[serie] = publicadas(serie) or []
        return pub_cache[serie]

    def cita(serie: str, ids: set[str]) -> bool:
        p = pub(serie)
        return bool(p) and bool(_citados(p[-1].get("registo")) & ids)

    ids_g = [{e["id"] for e in g} for g in grupos]
    inicio_g = [_intervalo(g[0])[0] for g in grupos]
    # séries que cada grupo reclama (eventos já registados nelas)
    cand: list[list[str]] = [
        [s for s, v in sits.items() if ids & set(v.get("eventos", []))] for ids in ids_g]

    def antiguidade(s: str):
        dias = sits[s].get("dias") or []
        return (min(dias) if dias else "9999", s)

    def preferencia(i: int) -> list[str]:
        return sorted(cand[i], key=lambda s: (not cita(s, ids_g[i]), not pub(s),
                                              antiguidade(s)))

    # cada série fica com um só grupo: o que tem a publicação, ou o dos dias mais cedo
    vencedor: dict[str, int] = {}
    for s in {s for c in cand for s in c}:
        reclamam = [i for i in range(len(grupos)) if s in cand[i]]
        vencedor[s] = min(reclamam, key=lambda i: (not cita(s, ids_g[i]), inicio_g[i]))

    out: dict[str, list[str]] = {}
    atribuida: dict[int, str] = {}
    for i in range(len(grupos)):
        for s in preferencia(i):
            if vencedor[s] == i and s not in out:
                atribuida[i] = s
                out[s] = [e["id"] for e in grupos[i]]
                break
    usados = set(sits) | set(out)
    for i, g in enumerate(grupos):
        if i in atribuida:
            continue
        base = f"situacao-{inicio_g[i].strftime('%Y%m%d')}"
        nome, n = base, 1
        while nome in usados:
            n += 1
            nome = f"{base}-{n}"
        usados.add(nome)
        out[nome] = [e["id"] for e in g]
    return dict(sorted(out.items()))
