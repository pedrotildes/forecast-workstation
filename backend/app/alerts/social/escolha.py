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


def _onde_avisos(cods, ordem_areas: dict[str, int]) -> str:
    """«em Bragança e na Guarda»; com três ou mais distritos, «nos distritos de Viana do Castelo,
    Braga, Porto e Aveiro», sem repetir a preposição (as ilhas seguem à parte)."""
    cods = sorted(cods, key=ordem_areas.__getitem__)
    dist = [c for c in cods if c in areas.DISTRICTS]
    if len(dist) < 3:
        return _lista([frases.AREA[c][1] for c in cods])
    return _lista(["nos distritos de " + _lista([frases.AREA[c][0] for c in dist])]
                  + [frases.AREA[c][1] for c in cods if c not in areas.DISTRICTS])


def _ate(fim: dt.datetime) -> str:
    """« até sexta-feira às 12h»; um aviso que acaba às 0h acaba no fim do dia anterior."""
    if (fim.hour, fim.minute) == (0, 0):
        return f" até ao fim de {_SEMANA[(fim - dt.timedelta(days=1)).weekday()]}"
    return f" até {_SEMANA[fim.weekday()]} às {_hora(fim)}"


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
        p = f"aviso {_NIVEL_IPMA[nivel]} de {tipo.lower()} {_onde_avisos(cods, ordem_areas)}"
        if fim != dt.datetime.max:
            p += _ate(fim)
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
            "ipma": frase_ipma([ev["phen"]], ev["days"], oficiais, True),
            # para comparar só os dias que ainda vêm (recortar): o dia do número e os dias de
            # cada área confirmada
            "pico": ev["areas"][area].get("peak_day") if area else None,
            "confirmadas": {c: {"nivel": ev["areas"][c].get("status"),
                                "dias": sorted(ev["areas"][c].get("conf_days") or [])}
                            for c in conf}}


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


def registo_valido(registo) -> bool:
    """Um ``registo`` de ``publicadas.json`` com que se pode comparar: um objeto com
    ``fenomenos`` não vazio, de fenómenos conhecidos, cada um um objeto com ``numero`` (um
    número, ou None) e, se os tiver, ``dias`` e ``conf`` em lista."""
    fen = registo.get("fenomenos") if isinstance(registo, dict) else None
    if not isinstance(fen, dict) or not fen:
        return False
    for phen, r in fen.items():
        if phen not in frases.NOME or not isinstance(r, dict) or "numero" not in r:
            return False
        n = r["numero"]
        if n is not None and (isinstance(n, bool) or not isinstance(n, (int, float))):
            return False
        if any(k in r and not isinstance(r[k], list) for k in ("dias", "conf")):
            return False
    return True


# ------------------------------------------------------------------------- o tempo que passa
def _recortar_fenomeno(r: dict, desde: str) -> dict:
    """Um resumo de fenómeno visto a partir de ``desde`` (ver ``recortar``)."""
    r2 = dict(r)
    if isinstance(r.get("dias"), list):
        r2["dias"] = [d for d in r["dias"] if isinstance(d, str) and d >= desde]
    conf_d = r.get("confirmadas")
    if isinstance(conf_d, dict) and isinstance(r.get("conf"), list):
        vivas = {c: v for c, v in conf_d.items()
                 if not isinstance(v, dict) or not v.get("dias") or max(v["dias"]) >= desde}
        if len(vivas) < len(conf_d):
            r2["confirmadas"] = vivas
            r2["conf"] = [c for c in r["conf"] if c in vivas]
            niveis = [v.get("nivel") for v in vivas.values() if isinstance(v, dict)
                      and v.get("nivel") in _GRAVIDADE]
            r2["nivel"] = max(niveis, key=_GRAVIDADE.get, default="vigilancia")
            if r.get("cor"):          # a cor acompanha o nível que fica
                r2["cor"] = "vermelho" if r2["nivel"] == "vermelho" else "laranja"
    if r2.get("numero") is not None:
        cor = r.get("cor") or ("vermelho" if r.get("nivel") == "vermelho" else "laranja")
        if (r2.get("nivel") == "vermelho") != (cor == "vermelho"):
            r2["numero"] = None       # o nível que fica é de outro critério: não se compara
        elif isinstance(r.get("pico"), str) and r["pico"] < desde:
            r2["teto"] = True         # o número era o de um dia que passou: só um teto
    return r2


def recortar(resumo: dict | None, desde: str, cur: dict | None = None,
             terminados=()) -> dict | None:
    """O resumo visto a partir de ``desde`` (ISO, o primeiro dia da run mais recente), para que
    o tempo a passar não pareça uma mudança da previsão:

    - os dias que já passaram saem de ``dias``;
    - uma área confirmada só em dias que passaram sai de ``conf``, e o nível passa a ser o das
      que ficam (com ``confirmadas``, que os registos antigos não têm);
    - se o dia do número (``pico``) passou, o número fica como ``teto: True``: uma descida já
      não conta, uma subida acima dele sim; se o nível que fica é de outro critério, None;
    - com ``cur``: um fenómeno que já não está em ``cur`` e cujo evento terminou
      (``terminados``) ou cujos dias passaram todos sai do resumo (acabou; não «saiu» da
      previsão)."""
    if not isinstance(resumo, dict):
        return resumo
    atuais = (cur or {}).get("fenomenos") or {}
    fen = {}
    for phen, r in (resumo.get("fenomenos") or {}).items():
        if not isinstance(r, dict):
            fen[phen] = r
            continue
        r2 = _recortar_fenomeno(r, desde)
        if cur is not None and phen not in atuais and (
                r.get("evento") in terminados or (r.get("dias") and not r2.get("dias"))):
            continue
        fen[phen] = r2
    return dict(resumo, fenomenos=fen, desde=desde)


# ------------------------------------------------------------------------- mudanças
def mudancas(ref: dict, cur: dict, limiar: float) -> list[tuple[str, str, object]]:
    """O que mudou de ``ref`` para ``cur``: ``(fenómeno, tipo, valor novo)``.

    Com ``limiar`` ≥ 0,15 (nova proposta) contam entrou, saiu, nivel, areas, dias e numero; abaixo
    (renovação) contam também a área principal e a frase do IPMA. Um número None não se compara;
    o ``teto`` da referência (``recortar``) só conta se o número atual ficar acima dele."""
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
        n0, n1 = r0.get("numero"), r1.get("numero")
        if n0 is not None and n1 is not None:
            d = n1 - n0
            if r0.get("teto") and d < 0:
                d = 0.0                       # abaixo do teto de um dia que passou: não se sabe
            if abs(d) >= limiar - _EPS:
                out.append((phen, "numero", n1))
        if limiar < LIMIAR_NOVA - _EPS:
            for tipo in ("area", "ipma"):
                if r0.get(tipo) != r1.get(tipo):
                    out.append((phen, tipo, r1.get(tipo)))
    return out
