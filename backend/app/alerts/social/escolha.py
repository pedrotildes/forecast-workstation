"""Resumo de cada fenómeno, fenómeno principal da situação, o que mudou e a frase do IPMA.
Funções puras, sem I/O."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from .. import areas, criteria
from . import frases

LIMIAR_NOVA = 0.15          # a partir daqui a mudança pede nova proposta; abaixo, só renovação
_GRAVIDADE = {"vermelho": 2, "laranja": 1, "vigilancia": 0}
_NIVEL_IPMA = {"yellow": "amarelo", "orange": "laranja", "red": "vermelho"}
_GRAU_IPMA = {"yellow": 0, "orange": 1, "red": 2}
_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
           "sábado", "domingo"]
_LISBOA = ZoneInfo("Europe/Lisbon")
_EPS = 1e-9


# ------------------------------------------------------------------------- frase do IPMA
def _local(iso: str) -> dt.datetime | None:
    """Data e hora local (Lisboa, sem fuso) de um instante ISO; um instante com fuso converte-se."""
    try:
        t = dt.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    return t.astimezone(_LISBOA).replace(tzinfo=None) if t.tzinfo else t


def _hora(t: dt.datetime) -> str:
    return f"{t.hour}h" if t.minute == 0 else f"{t.hour}h{t.minute:02d}"


def _lista(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " e " + xs[-1]


def frase_ipma(fenomenos: list[str], dias: list[str], oficiais, curta: bool) -> str:
    """Os avisos do IPMA do tipo dos fenómenos que tocam os dias, numa frase."""
    tipos = list(dict.fromkeys(criteria.IPMA_TYPE[p] for p in fenomenos))
    d0, d1 = (dt.date.fromisoformat(min(dias)), dt.date.fromisoformat(max(dias))) if dias else (None, None)
    ordem_areas = {c: i for i, c in enumerate(areas.names())}
    grupos: dict[tuple, set[str]] = {}
    for w in oficiais or []:
        if w.get("type") not in tipos or w.get("level") not in _NIVEL_IPMA \
                or w.get("area") not in frases.AREA:
            continue
        ini, fim = _local(w.get("start", "")), _local(w.get("end", ""))
        if d0 is not None and ((ini and ini.date() > d1) or (fim and fim.date() < d0)):
            continue
        grupos.setdefault((tipos.index(w["type"]), -_GRAU_IPMA[w["level"]], fim or dt.datetime.max,
                           w["level"], w["type"]), set()).add(w["area"])
    if not grupos:
        if len(tipos) == 1:
            tipo = tipos[0].lower()
            return (f"IPMA: ainda sem avisos de {tipo} para estes dias." if curta else
                    f"O IPMA ainda não tem avisos de {tipo} para estes dias.")
        return ("IPMA: ainda sem avisos para estes fenómenos e dias." if curta else
                "O IPMA ainda não tem avisos para estes fenómenos e dias.")
    partes = []
    for (_, _, fim, nivel, tipo), cods in sorted(grupos.items(), key=lambda kv: kv[0][:3]):
        onde = _lista([frases.AREA[c][1] for c in sorted(cods, key=ordem_areas.__getitem__)])
        p = f"aviso {_NIVEL_IPMA[nivel]} de {tipo.lower()} {onde}"
        if fim != dt.datetime.max:
            p += f" até {_SEMANA[fim.weekday()]} às {_hora(fim)}"
        partes.append(p)
    return ("IPMA: " if curta else "O IPMA tem ") + "; ".join(partes) + "."


# ------------------------------------------------------------------------- resumo
def _posicoes() -> dict[str, int]:
    return {c: i for i, c in enumerate(areas.names())}


def resumo_fenomeno(ev: dict, oficiais: list[dict]) -> dict:
    """O que de um evento vai para a capa e para o registo: a área principal e o número."""
    nivel = ev.get("level") or "vigilancia"
    vermelho = nivel == "vermelho"
    chave = "p_r" if vermelho else "p_o"
    pos = _posicoes()
    conf = sorted((c for c, a in ev["areas"].items() if a.get("status") in ("laranja", "vermelho")),
                  key=lambda c: (pos.get(c, len(pos)), c))     # ordem fixa: a das áreas
    pool = conf or list(ev["areas"])
    area = max(pool, key=lambda c: ev["areas"][c].get(chave) or 0.0) if pool else ""
    numero = round(float(ev["areas"][area].get(chave) or 0.0), 2) if area else 0.0
    return {"evento": ev["id"], "fenomeno": ev["phen"], "area": area, "numero": numero,
            "cor": "vermelho" if vermelho else "laranja", "nivel": nivel, "conf": conf,
            "dias": list(ev["days"]),
            "ipma": frase_ipma([ev["phen"]], ev["days"], oficiais, True)}


def ordem(resumos: list[dict]) -> list[dict]:
    """Do mais grave ao menos grave: primeiro o nível, depois o número."""
    return sorted(resumos, key=lambda r: (-_GRAVIDADE[r["nivel"]], -(r["numero"] or 0.0)))


def resumo_situacao(evs: list[dict], oficiais) -> dict:
    """``{"principal": fenómeno mais grave, "fenomenos": {fenómeno: resumo}}``. Com dois eventos
    do mesmo fenómeno fica o mais grave (a mesma ordem que o texto)."""
    fen: dict[str, dict] = {}
    for r in ordem([resumo_fenomeno(e, oficiais) for e in evs]):
        fen.setdefault(r["fenomeno"], r)
    return {"principal": next(iter(fen), None), "fenomenos": fen}


def na_ultima_run(resumo: dict, evs: list[dict]) -> dict:
    """O resumo com os números da run mais recente: o de um evento cancelado já não se conhece
    (ficou abaixo do que a previsão mostra), por isso passa a None em vez de repetir o último
    número confirmado. A ordem dos fenómenos fica a mesma."""
    cancelados = {e.get("id") for e in evs if e.get("status") == "cancelado"}
    fen = {p: (dict(r, numero=None) if r.get("evento") in cancelados else r)
           for p, r in (resumo.get("fenomenos") or {}).items()}
    return dict(resumo, fenomenos=fen)


# ------------------------------------------------------------------------- mudanças
def mudancas(ref: dict, cur: dict, limiar: float) -> list[tuple[str, str, object]]:
    """O que mudou de ``ref`` para ``cur``: ``(fenómeno, tipo, valor novo)``.

    Com ``limiar`` ≥ 0,15 (nova proposta) contam entrou, saiu, nivel, areas, dias e numero; abaixo
    (renovação) contam também a área principal e a frase do IPMA."""
    a, b = ref.get("fenomenos") or {}, cur.get("fenomenos") or {}
    out: list[tuple[str, str, object]] = []
    for phen in b:
        if phen not in a:
            out.append((phen, "entrou", b[phen]))
    for phen in a:
        if phen not in b:
            out.append((phen, "saiu", a[phen]))
    for phen in b:
        if phen not in a:
            continue
        r0, r1 = a[phen], b[phen]
        if r0.get("nivel") != r1.get("nivel"):
            out.append((phen, "nivel", r1.get("nivel")))
        if set(r0.get("conf") or []) != set(r1.get("conf") or []):    # a ordem não conta
            out.append((phen, "areas", r1.get("conf")))
        if r0.get("dias") != r1.get("dias"):
            out.append((phen, "dias", r1.get("dias")))
        if abs(r1["numero"] - r0["numero"]) >= limiar - _EPS:
            out.append((phen, "numero", r1["numero"]))
        if limiar < LIMIAR_NOVA - _EPS:
            for tipo in ("area", "ipma"):
                if r0.get(tipo) != r1.get(tipo):
                    out.append((phen, tipo, r1.get(tipo)))
    return out
