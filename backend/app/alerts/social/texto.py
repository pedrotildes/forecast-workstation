"""Texto público das propostas da isoline.earth: PT-PT, linguagem simples, números concretos.

Segue a estrutura do texto aprovado a 3 dez 2026 (``publicacoes/2026-12-03-nevoeiro``): título,
mecanismo, probabilidades por área, evolução, valores, modelos, a frase do IPMA, a nota do
fenómeno, o fecho e as hashtags. Uma situação com vários fenómenos tem um bloco por fenómeno, do
mais grave para o menos grave, com um só mecanismo (o do principal) e uma só frase do IPMA.

Formas: ``completa``, ``atualizacao`` (o que mudou desde a última publicação), ``cancelamento`` e
``verificacao`` (os números publicados, o nível do IPMA e o observado; nunca os números internos).

Funções puras; só a verificação lê, quando não lho dão, o arquivo dos avisos do IPMA
(``verify.WARN_FILE``), para a antecedência sobre o primeiro aviso laranja ou vermelho.
"""
from __future__ import annotations

import datetime as dt
import re

from .. import areas, verify
from ..criteria import IPMA_TYPE
from ..events import DEFAULTS
from ..messages import MODEL_SHORT, alt_text, ens_label, num, unit, value_what, where
from . import escolha, frases

FECHO = ("Esta é uma previsão da isoline.earth e não substitui os avisos oficiais. "
         "Acompanhe os avisos do IPMA em ipma.pt.")
LIMITE = 2200                 # caracteres do texto (Instagram)
MAX_HASHTAGS = 30
MAX_LOCAIS = 4                # hashtags de áreas
FORMAS = ("completa", "atualizacao", "cancelamento", "verificacao")
P_SAIDA = round(100 * DEFAULTS["p_watch"])     # % abaixo da qual um evento deixa de aparecer

_MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
          "setembro", "outubro", "novembro", "dezembro"]
_MESES_ABREV = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov",
                "dez"]
MAX_LINHAS = 4                # linhas da capa «Como correu» (publicador)
_ARTIGO = {"vento": "o", "chuva": "a", "chuva1h": "a", "calor": "o", "frio": "o", "mar": "a",
           "neve": "a", "trovoada": "as", "nevoeiro": "o"}
_VARIOS = "🌀"                 # ícone do título de uma situação com vários fenómenos
_SEM_VALORES = ("nevoeiro", "trovoada")      # horas e índice CAPE × cisalhamento não dizem nada
_ZONAS = ("Norte", "Centro", "Sul")
_ILHAS = (("Madeira", "na Madeira"), ("Açores", "nos Açores"))
_ESTADOS = ("laranja", "vermelho", "vigilancia")
_NIVEL = {"vigilancia": 0, "laranja": 1, "vermelho": 2}
_GRAU_IPMA = {None: 0, "yellow": 1, "orange": 2, "red": 3}
_NOME_IPMA = {"yellow": "amarelo", "orange": "laranja", "red": "vermelho"}
_PARA = {"na": "a ", "no": "o ", "nas": "as ", "nos": "os "}
_UTC = dt.timezone.utc


# ------------------------------------------------------------------------- palavras
def _pc(p) -> int:
    """Percentagem inteira, como aparece no texto."""
    return round(100 * float(p or 0.0))


def _lista(xs: list[str]) -> str:
    return escolha._lista(xs) if xs else ""


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _nome(phen: str) -> str:
    return frases.NOME[phen].lower()


def _com_artigo(phen: str) -> str:
    return f"{_ARTIGO[phen]} {_nome(phen)}"


def _verbo(phens: list[str], singular: str, plural: str) -> str:
    return plural if len(phens) > 1 or _ARTIGO[phens[0]].endswith("s") else singular


def _em(code: str) -> str:
    return frases.AREA[code][1]


def _para(code: str) -> str:
    """«para a Guarda», «para Viseu», «para o Porto», «para a costa norte da Madeira»."""
    art, resto = _em(code).split(" ", 1)
    return "para " + _PARA.get(art, "") + resto


def _dia(d: dt.date, mes: bool = True) -> str:
    s = f"{escolha._SEMANA[d.weekday()]}, {d.day}"
    return f"{s} de {_MESES[d.month - 1]}" if mes else s


def dias_extenso(dias: list[str]) -> str:
    """«quinta-feira, 3 de dezembro», «de quinta-feira, 3, a sábado, 5 de dezembro», «de
    segunda-feira, 30 de novembro, a quarta-feira, 2 de dezembro»."""
    ds = sorted({dt.date.fromisoformat(d) for d in dias})
    if not ds:
        return ""
    a, b = ds[0], ds[-1]
    if a == b:
        return _dia(a)
    return f"de {_dia(a, (a.year, a.month) != (b.year, b.month))}, a {_dia(b)}"


def _dias_apos(prep: str, dias: list[str]) -> str:
    """Os dias depois de «para» ou «de»: «para quinta-feira, 3 de dezembro», «para os dias de
    quinta-feira, 3, a sábado, 5 de dezembro»."""
    s = dias_extenso(dias)
    if s.startswith("de "):
        return {"para": "para os dias ", "de": "dos dias "}[prep] + s
    return f"{prep} {s}"


def _data(t: dt.datetime) -> str:
    return f"{t.day} de {_MESES[t.month - 1]}"


# ------------------------------------------------------------------------- eventos e áreas
def _ordem(evs: list[dict], oficiais=()) -> list[tuple[dict, dict]]:
    """(evento, resumo) do mais grave ao menos grave, um por fenómeno (o mais grave de cada)."""
    por_id = {e["id"]: e for e in evs}
    out, vistos = [], set()
    for r in escolha.ordem([escolha.resumo_fenomeno(e, list(oficiais or [])) for e in evs]):
        if r["fenomeno"] not in vistos:
            vistos.add(r["fenomeno"])
            out.append((por_id[r["evento"]], r))
    return out


def _dias(evs) -> list[str]:
    return sorted({d for e in evs for d in e.get("days", [])})


def _confirmadas(ev: dict) -> list[str]:
    return [c for c, a in (ev.get("areas") or {}).items()
            if a.get("status") in ("laranja", "vermelho") and c in frases.AREA]


def _mostradas(ev: dict, varios: bool) -> tuple[list[str], list[str]]:
    """As áreas da lista. Com um só fenómeno, todas as confirmadas e as três primeiras em
    vigilância. Com vários, no máximo três linhas por bloco: as confirmadas primeiro, pela
    probabilidade (a do vermelho num evento vermelho), e depois as em vigilância."""
    ar = ev.get("areas") or {}
    conf = _confirmadas(ev)
    vig = sorted((c for c, a in ar.items() if a.get("status") == "vigilancia"
                  and c in frases.AREA), key=lambda c: -(ar[c].get("p_o") or 0.0))
    if not varios:
        return conf, vig[:3]
    chave = "p_r" if ev.get("level") == "vermelho" else "p_o"
    conf = sorted(conf, key=lambda c: -(ar[c].get(chave) or 0.0))[:3]
    return conf, vig[:3 - len(conf)]


def onde(evs: list[dict]) -> str:
    """«no Norte e Centro», «na Madeira», «no Norte e nos Açores»: as zonas de todas as áreas
    confirmadas e das áreas em vigilância que o texto lista."""
    pares = _ordem(evs)
    nomes: list[str] = []
    for ev, _ in pares:
        _, vig = _mostradas(ev, len(pares) > 1)
        for c in _confirmadas(ev) + vig:
            n = where({"areas": {c: ev["areas"][c]}}, statuses=_ESTADOS)
            if n and n not in nomes:
                nomes.append(n)
    zonas = [z for z in _ZONAS if z in nomes]
    ilhas = [f for n, f in _ILHAS if n in nomes]
    partes = ([f"no {_lista(zonas)}"] if zonas and not ilhas else
              [f"no {z}" for z in zonas] + ilhas)
    return _lista(partes)


def _titulo(pares: list[tuple[dict, dict]], dias: list[str]) -> str:
    phens = [ev["phen"] for ev, _ in pares]
    icone = frases.ICONE[phens[0]] if len(phens) == 1 else _VARIOS
    o = onde([ev for ev, _ in pares])
    return (f"{icone} {_cap(_lista([_nome(p) for p in phens]))}" + (f" {o}" if o else "")
            + f" · {dias_extenso(dias)}")


# ------------------------------------------------------------------------- frases do bloco
def _cabecalho(phen: str) -> str:
    """«Probabilidade de {critério} (o nível laranja dos critérios do IPMA):»."""
    crit, nota = frases.CRITERIO[phen], "o nível laranja dos critérios do IPMA"
    if crit.endswith(")"):                     # sem dois parênteses seguidos
        return f"Probabilidade de {crit[:-1]}; {nota}):"
    return f"Probabilidade de {crit} ({nota}):"


def _linha_area(ev: dict, code: str) -> str:
    a = ev["areas"][code]
    s = f"• {frases.AREA[code][0]} {_pc(a.get('p_o'))} %"
    if ev.get("level") == "vermelho" and (a.get("p_r") or 0.0) >= 0.1 - 1e-9:
        s += f", das quais {_pc(a['p_r'])} % no nível vermelho"
    return s


def _evolucao(ev: dict, code: str) -> str:
    """A probabilidade de laranja da área face à previsão anterior."""
    a = ev["areas"][code]
    if a.get("prev_p_o") is None:
        return ""
    x, y = _pc(a["prev_p_o"]), _pc(a.get("p_o"))
    em = _cap(_em(code))
    if y - x >= 5:
        return f"{em}, a probabilidade subiu de {x} % para {y} % na previsão mais recente."
    if x - y >= 5:
        return f"{em}, a probabilidade desceu de {x} % para {y} % na previsão mais recente."
    return f"{em}, a probabilidade manteve-se em {y} % na previsão mais recente."


def _valores(ev: dict, code: str) -> str:
    phen, a = ev["phen"], ev["areas"][code]
    if phen in _SEM_VALORES or a.get("p50") is None:
        return ""
    u = unit(phen)
    cauda = (f"1 em cada 10 membros abaixo de {num(a.get('p10') or 0.0, phen)} {u}"
             if phen == "frio" else
             f"1 em cada 10 membros acima de {num(a.get('p90') or 0.0, phen)} {u}")
    alt = f", {alt_text(a['z'])}" if phen == "neve" and a.get("z") else ""
    grupo = {areas.by_code()[code].group}
    return (f"Valores previstos {_em(code)}{alt} ({value_what(phen)}; "
            f"{ens_label(phen, grupo)}): mediana de {num(a['p50'], phen)} {u} e {cauda}.")


def _modelos(ev: dict, code: str, vermelho: bool) -> str:
    """Quantos modelos determinísticos chegam ao limiar e a confiança que isso dá: alta com
    ≥ 60 % e pelo menos metade dos modelos, moderada com ≥ 40 %, baixa abaixo disso. Sem
    modelos para comparar, a confiança não passa de moderada."""
    a = ev["areas"][code]
    det = a.get("det") or {}
    chave = "near_r" if vermelho else "near"
    sim = [MODEL_SHORT.get(m, m) for m, x in det.items() if x.get(chave)]
    n, k = len(det), len(sim)
    p = _pc(a.get("p_r" if vermelho else "p_o"))
    conf = ("alta" if n and p >= 60 and 2 * k >= n else "moderada" if p >= 40 else "baixa")
    fim = f"por isso a confiança é {conf}."
    limiar = "ao limiar do nível vermelho" if vermelho else "ao limiar"
    if not n:
        return f"Não há modelos determinísticos para comparar, {fim}"
    if n == 1:
        m = MODEL_SHORT.get(next(iter(det)), next(iter(det)))
        return (f"O único modelo determinístico que acompanhamos ({m}) "
                f"{'chega' if k else 'não chega'} {limiar}, {fim}")
    nomes = _lista(list(dict.fromkeys(sim)))
    quem = (f"nenhum chega {limiar}" if k == 0 else
            f"1 chega {limiar} ({nomes})" if k == 1 else f"{k} chegam {limiar} ({nomes})")
    return f"Dos {n} modelos determinísticos que acompanhamos, {quem}, {fim}"


def _mudou(ev: dict, r: dict, r0: dict, desde: str | None = None) -> str:
    """O que mudou neste fenómeno desde a última publicação (``r0``, o resumo publicado). Com
    ``desde`` (a referência vem de ``escolha.recortar``), o resumo atual também se vê a partir
    desse dia: o tempo a passar não é uma mudança."""
    if desde is not None:
        r = escolha._recortar_fenomeno(r, desde)
    phen, partes = ev["phen"], []
    n0, n1 = r0.get("nivel") or "vigilancia", r["nivel"]
    if n1 != n0:
        if n1 == "vigilancia":
            partes.append(f"a previsão já não confirma o nível laranja para {_com_artigo(phen)}")
        else:
            nesse = [c for c in r.get("conf", []) if ev["areas"][c].get("status") == n1]
            nesse = nesse or ([r["area"]] if r["area"] in frases.AREA else [])
            verbo = "subiu" if _NIVEL[n1] > _NIVEL[n0] else "desceu"
            partes.append(f"a nossa previsão{_para_lista(nesse)} {verbo} para o nível {n1}")
    a0 = r0.get("area")
    if a0 in frases.AREA and r0.get("numero") is not None:
        chave = "p_r" if (r0.get("cor") or n0) == "vermelho" else "p_o"
        qual = "a probabilidade do nível vermelho" if chave == "p_r" else "a probabilidade"
        x = _pc(r0.get("numero"))
        teto = r0.get("teto")         # o número publicado era o de um dia que já passou
        if a0 in (ev.get("areas") or {}):
            y = _pc(ev["areas"][a0].get(chave))
            if abs(y - x) >= 5 and not (teto and y < x):
                partes.append(f"{qual} {_em(a0)} passou de {x} % para {y} %")
            elif not teto:
                partes.append(f"{qual} {_em(a0)} manteve-se em {y} %")
        elif not teto:
            partes.append(f"{qual} {_em(a0)} desceu de {x} % para menos de {P_SAIDA} %")
    c0, c1 = r0.get("conf"), r.get("conf")
    if n1 == n0 and c0 is not None and c1 is not None:
        novas = [_em(c) for c in c1 if c not in c0 and c in frases.AREA]
        saidas = [_em(c) for c in c0 if c not in c1 and c in frases.AREA]
        if novas:
            partes.append(f"a nossa previsão passou a apontar para o nível {n1} {_lista(novas)}")
        if saidas:
            partes.append(f"a nossa previsão deixou de apontar para o nível {n1} "
                          f"{_lista(saidas)}")
    if isinstance(r0.get("dias"), list) and (r0["dias"] or desde is not None) \
            and list(r0["dias"]) != list(r["dias"]) and r["dias"]:
        partes.append(f"o período previsto passou a ser {dias_extenso(r['dias'])}")
    return f"Desde a nossa última publicação, {_lista(partes)}." if partes else ""


def _para_lista(codes: list[str]) -> str:
    """« para a Guarda e Viseu» (vazio sem áreas)."""
    return f" para {_lista([_para(c)[len('para '):] for c in codes])}" if codes else ""


def _entrou(phen: str) -> str:
    return (f"{_cap(_com_artigo(phen))} {_verbo([phen], 'entrou', 'entraram')} na previsão "
            "depois da nossa última publicação.")


def _bloco(ev: dict, r: dict, varios: bool, ref: dict | None) -> dict:
    phen = ev["phen"]
    conf, vig = _mostradas(ev, varios)
    b = {"phen": phen, "areas": conf + vig,
         "cab": f"{frases.ICONE[phen]} {frases.NOME[phen]}" if varios else "",
         "prob": _cabecalho(phen),
         "conf": [_linha_area(ev, c) for c in conf],
         "vig": [_linha_area(ev, c) for c in vig], "vig_min": 0 if conf else 1,
         "evol": "", "valores": "", "modelos": "", "nota": frases.NOTA.get(phen, "")}
    if ref is not None:
        r0 = (ref.get("fenomenos") or {}).get(phen)
        b["evol"] = _mudou(ev, r, r0, ref.get("desde")) if r0 else _entrou(phen)
    code = r["area"]
    if code in frases.AREA:
        if ref is None:
            b["evol"] = _evolucao(ev, code)
        b["valores"] = _valores(ev, code)
        b["modelos"] = _modelos(ev, code, r["nivel"] == "vermelho")
    return b


# ------------------------------------------------------------------------- IPMA e hashtags
def _avisos_ipma(phens: list[str], dias: list[str], oficiais) -> list[tuple]:
    """Os avisos do IPMA da frase (os mesmos filtros e a mesma ordem que ``frase_ipma``), como
    ``(tipo, nível, área)``."""
    tipos = list(dict.fromkeys(IPMA_TYPE[p] for p in phens))
    d0, d1 = ((dt.date.fromisoformat(min(dias)), dt.date.fromisoformat(max(dias))) if dias
              else (None, None))
    pos = {c: i for i, c in enumerate(areas.names())}
    itens = []
    for w in oficiais or []:
        if w.get("type") not in tipos or w.get("level") not in escolha._NIVEL_IPMA \
                or w.get("area") not in frases.AREA:
            continue
        ini, fim = escolha._local(w.get("start", "")), escolha._local(w.get("end", ""))
        if d0 is not None and ((ini and ini.date() > d1) or (fim and fim.date() < d0)):
            continue
        itens.append((tipos.index(w["type"]), -escolha._GRAU_IPMA[w["level"]],
                      fim or dt.datetime.max, pos.get(w["area"], len(pos)), w["area"],
                      w["type"], w["level"]))
    return [(x[5], x[6], x[4]) for x in sorted(itens)]


def _areas_ipma(phens: list[str], dias: list[str], oficiais) -> list[str]:
    return list(dict.fromkeys(a for _, _, a in _avisos_ipma(phens, dias, oficiais)))


def _por_tipo(phens: list[str], dias: list[str], oficiais) -> dict[str, dict[str, str]]:
    """``{tipo: {área: nível mais alto}}`` dos avisos do IPMA da frase."""
    por_tipo: dict[str, dict[str, str]] = {}
    for tipo, nivel, area in _avisos_ipma(phens, dias, oficiais):
        maior = por_tipo.setdefault(tipo, {})
        if _GRAU_IPMA[nivel] > _GRAU_IPMA.get(maior.get(area), 0):
            maior[area] = nivel
    return por_tipo


def _ipma_compacta(phens: list[str], dias: list[str], oficiais, curta: bool = False) -> str:
    """A frase do IPMA em poucas palavras, para um texto longo: por tipo, o nível mais alto e
    em quantas áreas, e os níveis abaixo dele («aviso laranja de vento em 5 áreas (e amarelo
    em 7)»). Cada área conta uma vez, no nível mais alto que tem. ``curta``: «IPMA: …», para a
    capa."""
    por_tipo = _por_tipo(phens, dias, oficiais)
    if not por_tipo:
        return escolha.frase_ipma(phens, dias, oficiais, curta)
    partes = []
    for tipo, maior in por_tipo.items():
        conta = {nv: sum(1 for x in maior.values() if x == nv)
                 for nv in ("red", "orange", "yellow")}
        niveis = [nv for nv in conta if conta[nv]]
        n = conta[niveis[0]]
        s = (f"aviso {_NOME_IPMA[niveis[0]]} de {tipo.lower()} em {n} "
             f"{'área' if n == 1 else 'áreas'}")
        if niveis[1:]:
            s += " (e " + ", ".join(f"{_NOME_IPMA[nv]} em {conta[nv]}" for nv in niveis[1:]) + ")"
        partes.append(s)
    return ("IPMA: " if curta else "O IPMA tem ") + f"{_lista(partes)}."


def notas_ipma(phens: list[str], dias: list[str], oficiais) -> list[str]:
    """As formas da nota do IPMA na capa, da mais completa à mais curta: a frase inteira, a
    compacta (quantas áreas por tipo e nível), só o nível mais alto de cada tipo («IPMA: aviso
    laranja de vento e agitação marítima; aviso amarelo de precipitação.») e, no fim, só
    quantos tipos e o nível mais alto."""
    out = [escolha.frase_ipma(phens, dias, oficiais, True)]
    por_tipo = _por_tipo(phens, dias, oficiais)
    if not por_tipo:
        return out
    out.append(_ipma_compacta(phens, dias, oficiais, True))
    topo = {t: max(m.values(), key=_GRAU_IPMA.__getitem__) for t, m in por_tipo.items()}
    grupos = [(nv, [t.lower() for t in topo if topo[t] == nv]) for nv in ("red", "orange", "yellow")]
    out.append("IPMA: " + "; ".join(f"aviso {_NOME_IPMA[nv]} de {_lista(ts)}"
                                    for nv, ts in grupos if ts) + ".")
    alto = max(topo.values(), key=_GRAU_IPMA.__getitem__)
    out.append(f"IPMA: avisos de {len(topo)} tipos nestes dias, o mais alto {_NOME_IPMA[alto]}."
               if len(topo) > 1 else f"IPMA: aviso {_NOME_IPMA[alto]} nestes dias.")
    return out


def _hashtags(phens: list[str], codes: list[str], dias: list[str], oficiais) -> str:
    """Do fenómeno (o principal primeiro), #tempo #meteorologia, até 4 áreas (as do texto e
    depois as dos avisos do IPMA) e #Portugal."""
    tags = [h for p in phens for h in frases.HASHTAGS[p]] + ["#tempo", "#meteorologia"]
    locais = [frases.AREA[c][3] for c in list(codes) + _areas_ipma(phens, dias, oficiais)
              if c in frases.AREA]
    tags += list(dict.fromkeys(locais))[:MAX_LOCAIS] + ["#Portugal"]
    return " ".join(list(dict.fromkeys(tags))[:MAX_HASHTAGS])


# ------------------------------------------------------------------------- completa e atualização
def _completa(pares, dias: list[str], oficiais, ref: dict | None, atualizacao: bool) -> str:
    principal = pares[0][0]["phen"]
    varios = len(pares) > 1
    phens = [ev["phen"] for ev, _ in pares]
    blocos = [_bloco(ev, r, varios, ref) for ev, r in pares]
    titulo = ("Atualização: " if atualizacao else "") + _titulo(pares, dias)
    saiu = ""
    if ref is not None:
        saidos = [p for p in (ref.get("fenomenos") or {}) if p not in phens and p in frases.NOME]
        if saidos:
            saiu = ("Desde a nossa última publicação, "
                    f"{_lista([_com_artigo(p) for p in saidos])} "
                    f"{_verbo(saidos, 'saiu', 'saíram')} da previsão.")
    ipma = escolha.frase_ipma(phens, dias, oficiais, False)
    compacta = _ipma_compacta(phens, dias, oficiais)
    tags = _hashtags(phens, [c for b in blocos for c in b["areas"]], dias, oficiais)

    def montar(cortes: set) -> str:
        pars = [titulo] + ([] if (principal, "mecanismo") in cortes else
                           [frases.MECANISMO[principal]]) + ([saiu] if saiu else [])
        for b in blocos:
            p = b["phen"]
            if (p, "bloco") in cortes:
                continue
            vig = b["vig"][:b["vig_min"]] if (p, "vig") in cortes else b["vig"]
            linhas = ([b["cab"]] if b["cab"] else []) + [b["prob"]] + b["conf"] + vig
            pars.append("\n".join(linhas))
            frase = " ".join(b[k] for k in ("evol", "valores", "modelos")
                             if b[k] and (p, k) not in cortes)
            if frase:
                pars.append(frase)
        pars.append(compacta if (principal, "ipma") in cortes else ipma)
        pars += [b["nota"] for b in blocos if b["nota"] and (b["phen"], "nota") not in cortes
                 and (b["phen"], "bloco") not in cortes]
        return "\n\n".join(pars + [FECHO, tags])

    # Se passar do limite, encurtam-se os fenómenos secundários, do menos grave para o mais
    # grave: primeiro os valores, depois os modelos, depois as áreas em vigilância. A seguir a
    # frase do IPMA passa à forma compacta (os nossos blocos valem mais do que o pormenor dos
    # avisos por área). Se ainda não couber, saem a evolução e a nota dos secundários, a frase
    # do mecanismo, os blocos secundários inteiros e a nota do principal. O bloco do principal e
    # o fecho ficam sempre inteiros. Se nem assim couber, ``texto`` levanta ValueError.
    sec = [b["phen"] for b in blocos[1:]][::-1]
    passos = ([(p, k) for k in ("valores", "modelos", "vig") for p in sec]
              + [(principal, "ipma")]
              + [(p, k) for k in ("evol", "nota") for p in sec]
              + [(principal, "mecanismo")] + [(p, "bloco") for p in sec]
              + [(principal, "nota")])
    cortes: set = set()
    t = montar(cortes)
    for passo in passos:
        if len(t) <= LIMITE:
            break
        cortes.add(passo)
        t = montar(cortes)
    return t


# ------------------------------------------------------------------------- cancelamento
def _cancelamento(pares, dias: list[str], oficiais, ref: dict | None) -> str:
    phens = [ev["phen"] for ev, _ in pares]
    frases_, codes = [], []
    for ev, r in pares:
        r0 = ((ref or {}).get("fenomenos") or {}).get(ev["phen"]) or {}
        code = r0.get("area") or r["area"]
        if code not in frases.AREA:
            continue
        codes.append(code)
        antes = (_pc(r0["numero"]) if r0.get("area") == code and r0.get("nivel") != "vermelho"
                 and r0.get("numero") is not None else None)
        a = (ev.get("areas") or {}).get(code)
        if ev.get("status") == "cancelado" or a is None:
            de = f" de {antes} %" if antes is not None else ""
            agora = f"desceu{de} para menos de {P_SAIDA} %"
        else:
            y = _pc(a.get("p_o"))
            agora = (f"desceu de {antes} % para {y} %" if antes is not None and y < antes else
                     f"está agora em {y} %")
        frases_.append(f"{_cap(_em(code))}, a probabilidade de {frases.CRITERIO[ev['phen']]} "
                       f"{agora}.")
    pars = [f"A previsão de {_lista([_nome(p) for p in phens])} {_dias_apos('para', dias)}, já "
            "não mostra o nível laranja."]
    if frases_:
        pars.append(" ".join(frases_))
    fim = [FECHO, _hashtags(phens, codes, dias, oficiais)]
    t = "\n\n".join(pars + [escolha.frase_ipma(phens, dias, oficiais, False)] + fim)
    if len(t) > LIMITE:
        t = "\n\n".join(pars + [_ipma_compacta(phens, dias, oficiais)] + fim)
    return t


# ------------------------------------------------------------------------- verificação
def _instante(iso: str) -> dt.datetime | None:
    """Instante em UTC (sem fuso); um ISO sem fuso é UTC, como em verify."""
    try:
        t = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone(_UTC).replace(tzinfo=None) if t.tzinfo else t


def _lisboa(t: dt.datetime) -> dt.datetime:
    return t.replace(tzinfo=_UTC).astimezone(escolha._LISBOA)


def _primeiro_aviso(tipo: str, code: str, dias: list[str], linhas: list[dict],
                    avisos: dict | None) -> dt.datetime | None:
    """A primeira vez que o IPMA mostrou um aviso laranja ou vermelho desta área e destes dias
    (``first_seen`` do arquivo dos avisos; sem ele, o ``ipma_seen`` dos registos do dia)."""
    if avisos is None:
        avisos = verify._load(verify.WARN_FILE, {})
    vistos = []
    for w in (avisos or {}).values():
        if not isinstance(w, dict) or w.get("type") != tipo or w.get("area") != code \
                or w.get("level") not in ("orange", "red") or not w.get("first_seen"):
            continue
        try:
            if any(verify._overlaps(w, dt.date.fromisoformat(d)) for d in dias):
                vistos.append(w["first_seen"])
        except (KeyError, TypeError, ValueError):
            continue
    vistos = vistos or [x["ipma_seen"] for x in linhas if x.get("ipma_seen")]
    ts = [t for t in (_instante(v) for v in vistos) if t]
    return min(ts) if ts else None


def _como_correu(phen: str, ev: dict | None, pubs: list[tuple[dt.datetime, dict]], verif,
                 avisos: dict | None) -> tuple[str, str | None]:
    """O parágrafo de um fenómeno e a área de que fala."""
    tipo = IPMA_TYPE[phen]
    partes = []
    if pubs:
        (t0, r0), (t1, r1) = pubs[0], pubs[-1]
        code, n = r1.get("area"), r1.get("numero")
        crit = "vermelho" if r1.get("nivel") == "vermelho" else "laranja"

        def nv(r):      # o número de um evento vermelho é a probabilidade do nível vermelho
            return " de probabilidade do nível vermelho" if r.get("nivel") == "vermelho" else ""

        l0 = _lisboa(t0)
        s = (f"A {_data(l0)} às {escolha._hora(l0)} publicámos {_pc(r0.get('numero'))} %"
             f"{nv(r0)} {_para(r0['area'])}" if r0.get("area") in frases.AREA else "")
        if s and len(pubs) > 1 and (_pc(n), code) != (_pc(r0.get("numero")), r0.get("area")):
            l1 = _lisboa(t1)
            s += (f"; na última publicação, a {_data(l1)} às {escolha._hora(l1)}, {_pc(n)} %"
                  f"{nv(r1)}" + (f" {_para(code)}" if code != r0.get("area") else ""))
        if s:
            partes.append(s + ".")
        dias = list((ev or {}).get("days") or r1.get("dias") or [])
    else:
        r = escolha.resumo_fenomeno(ev, [])
        code, n, crit, dias, t0 = r["area"], None, "laranja", list(ev["days"]), None
    _exigir_dias(dias, verif)
    if code not in frases.AREA:
        return " ".join(partes), None
    em = _em(code)
    linhas = _linhas_area(tipo, code, dias, verif)
    nivel = _nivel_ipma(linhas)
    if _GRAU_IPMA[nivel] >= _GRAU_IPMA["orange"]:
        s = f"O IPMA chegou ao {_NOME_IPMA[nivel]} {em}"
        primeiro = _primeiro_aviso(tipo, code, dias, linhas, avisos) if t0 is not None else None
        h = round((primeiro - t0).total_seconds() / 3600) if primeiro else 0
        if h >= 1:
            s += f", {h} {'hora' if h == 1 else 'horas'} depois da nossa primeira publicação"
        partes.append(s + ".")
    elif nivel == "yellow":
        partes.append(f"O IPMA teve aviso amarelo {em}, não chegou ao laranja.")
    else:
        partes.append(f"O IPMA não teve avisos de {tipo.lower()} {em}.")
    if n is not None:
        alto = _pc(n) >= 50
        chegou = _GRAU_IPMA[nivel] >= _GRAU_IPMA["red" if crit == "vermelho" else "orange"]
        ja_dito = nivel == "yellow" and crit == "laranja"       # «…, não chegou ao laranja.»
        partes.append("A previsão acertou." if alto and chegou else
                      ("A previsão ficou acima do que aconteceu." if ja_dito else
                       f"O nível {crit} não chegou: a previsão ficou acima do que aconteceu.")
                      if alto else
                      "A previsão ficou abaixo do que aconteceu." if chegou else
                      "Foi o que a probabilidade indicava." if ja_dito else
                      f"Não chegou ao {crit}, como a probabilidade indicava.")
    if (o := _observado(dias, linhas)):
        partes.append(f"Observado: {o}.")
    return " ".join(partes), code


def _exigir_dias(dias: list[str], verif) -> None:
    if not dias or any(not isinstance((verif or {}).get(d), dict) for d in dias):
        raise ValueError("verificação incompleta")   # sem o registo do dia não há veredicto


def _linhas_area(tipo: str, code: str, dias: list[str], verif) -> list[dict]:
    """A linha de ``code`` em cada dia, nos registos de dia de verify (``{}`` sem linha)."""
    return [(((verif or {}).get(d) or {}).get("types", {}).get(tipo, {}).get("rows", {})
             .get(code) or {}) for d in dias]


def _nivel_ipma(linhas: list[dict]) -> str | None:
    """O nível mais alto do aviso do IPMA nesses dias (``yellow``, ``orange``, ``red`` ou None)."""
    nivel = max((x.get("ipma") for x in linhas), key=lambda v: _GRAU_IPMA.get(v, 0),
                default=None)
    return nivel if nivel in _GRAU_IPMA else None


def _observado(dias: list[str], linhas: list[dict]) -> str:
    obs = [(d, x["obs"]) for d, x in zip(dias, linhas) if x.get("obs")]
    if not obs:
        return ""
    return obs[0][1] if len(obs) == 1 else "; ".join(
        f"dia {dt.date.fromisoformat(d).day}, {o}" for d, o in obs)


MAX_OBSERVADO = 36            # caracteres do valor observado numa linha da capa


def _observado_curto(linhas: list[dict]) -> str:
    """O primeiro valor observado («rajada 131 km/h (Cabo Carvoeiro)»), para uma linha curta da
    capa; sem o local quando fica comprido."""
    o = next((x["obs"] for x in linhas if x.get("obs")), "")
    o = re.split(r"(?<=\)), |; ", o)[0]      # só um «, » depois de «)»: há estações com «, »
    return re.sub(r" \([^)]*\)$", "", o) if len(o) > MAX_OBSERVADO else o


def _forma_publicada(entrada: dict) -> str:
    """A forma de uma entrada de ``publicadas.json``, tirada do id
    ``forecast-avisos.{serie}.{run}.{forma}.{n}``; um id de outro formato (uma publicação
    registada à mão) conta como completa."""
    partes = str(entrada.get("id") or "").split(".")
    if len(partes) >= 5 and partes[0] == "forecast-avisos" and partes[-2] in FORMAS:
        return partes[-2]
    return "completa"


def _entradas(publicadas) -> list[tuple[dt.datetime, dict]]:
    """``(quando, fenómenos do registo)`` das publicações completas e atualizações, por ordem."""
    entradas = []
    for p in publicadas or []:
        if not isinstance(p, dict):
            continue
        if _forma_publicada(p) not in ("completa", "atualizacao"):
            continue
        t = _instante(p.get("quando", ""))
        if t is not None and escolha.registo_valido(p.get("registo")):
            entradas.append((t, p["registo"]["fenomenos"]))
    entradas.sort(key=lambda x: x[0])
    return entradas


def _phens_verificados(pares, entradas) -> list[str]:
    """Os fenómenos de que fala a verificação: os publicados, do mais grave ao menos grave (sem
    publicações, os dos eventos)."""
    por_phen = {ev["phen"]: ev for ev, _ in pares}
    phens = [p for p in por_phen if any(p in f for _, f in entradas)] if entradas else \
        list(por_phen)
    phens += [p for _, f in entradas for p in f if p not in phens and p in frases.NOME]
    return list(dict.fromkeys(phens))


def _verificacao(pares, dias: list[str], oficiais, publicadas, verif, avisos) -> str:
    entradas = _entradas(publicadas)
    por_phen = {ev["phen"]: ev for ev, _ in pares}
    phens = _phens_verificados(pares, entradas)
    if not phens:
        raise ValueError("uma verificação sem eventos nem publicações")
    dias = dias or sorted({d for _, f in entradas for p in phens
                           for d in (f.get(p) or {}).get("dias", [])})
    icone = frases.ICONE[phens[0]] if len(phens) == 1 else _VARIOS
    pars = [f"{icone} Como correu a previsão de {_lista([_nome(p) for p in phens])} "
            f"{_dias_apos('de', dias)}"]
    codes = []
    for p in phens:
        pubs = [(t, f[p]) for t, f in entradas if isinstance(f.get(p), dict)]
        txt, code = _como_correu(p, por_phen.get(p), pubs, verif, avisos)
        if code:
            codes.append(code)
        if txt:
            pars.append(f"{frases.ICONE[p]} {frases.NOME[p]}\n{txt}" if len(phens) > 1 else txt)
    return "\n\n".join(pars + [FECHO, _hashtags(phens, codes, dias, oficiais)])


def linhas_verificacao(evs: list[dict], publicadas: list[dict] | None, verif: dict | None,
                       ) -> list[str]:
    """As linhas da capa «Como correu» (no máximo 4), com os números da verificação.

    Um fenómeno: «Publicámos: Guarda 64 % · 3 dez, 8h41» (a última publicação, a mesma do
    veredicto do texto, hora de Lisboa), «IPMA: aviso amarelo» ou «IPMA: sem aviso», e
    «Observado: …» numa linha curta (o primeiro valor observado) quando houver. Vários:
    uma linha por fenómeno, «Vento forte: 82 % → IPMA laranja», pela ordem do texto. O nível do
    IPMA é o da área publicada, nos dias do evento. Sem o registo de um desses dias levanta
    ValueError («verificação incompleta»), como ``texto``."""
    pares = _ordem(evs)
    entradas = _entradas(publicadas)
    por_phen = {ev["phen"]: ev for ev, _ in pares}
    phens = _phens_verificados(pares, entradas)
    itens = []
    for p in phens:
        ev = por_phen.get(p)
        pubs = [(t, f[p]) for t, f in entradas if isinstance(f.get(p), dict)]
        if pubs:          # a última publicação, a mesma do veredicto do texto
            t0, r0 = pubs[-1]
            code, n, vermelho = r0.get("area"), r0.get("numero"), r0.get("nivel") == "vermelho"
            dias = list((ev or {}).get("days") or r0.get("dias") or [])
        elif ev is not None:
            r = escolha.resumo_fenomeno(ev, [])
            t0, code, n, vermelho, dias = None, r["area"], None, False, list(ev["days"])
        else:
            continue
        if code not in frases.AREA:
            continue
        _exigir_dias(dias, verif)
        linhas = _linhas_area(IPMA_TYPE[p], code, dias, verif)
        itens.append((p, t0, code, n, vermelho, _nivel_ipma(linhas), _observado_curto(linhas)))
    if not itens:
        return []

    def ipma(nivel: str | None) -> str:
        return f"aviso {_NOME_IPMA[nivel]}" if nivel else "sem aviso"

    if len(phens) == 1:
        _, t0, code, n, vermelho, nivel, obs = itens[0]
        out = []
        if t0 is not None and n is not None:
            l0 = _lisboa(t0)
            out.append(f"Publicámos: {frases.AREA[code][0]} {_pc(n)} %"
                       + (" (nível vermelho)" if vermelho else "")
                       + f" · {l0.day} {_MESES_ABREV[l0.month - 1]}, {escolha._hora(l0)}")
        out.append(f"IPMA: {ipma(nivel)}")
        if obs:
            out.append(f"Observado: {obs}")
        return out[:MAX_LINHAS]
    return [f"{frases.NOME[p]}: "
            + (f"{_pc(n)} %{' (nível vermelho)' if vermelho else ''} → " if n is not None else "")
            + f"IPMA {ipma(nivel).removeprefix('aviso ')}"
            for p, _, _, n, vermelho, nivel, _ in itens][:MAX_LINHAS]


# ------------------------------------------------------------------------- entrada
def texto(evs: list[dict], forma: str, oficiais: list[dict], ref: dict | None = None,
          publicadas: list[dict] | None = None, verif: dict | None = None,
          avisos: dict | None = None) -> str:
    """O texto público de uma situação (um ou vários fenómenos nos mesmos dias).

    - ``ref``: o ``registo`` da última publicação da série (como ``resumo_situacao``), para a
      atualização e o cancelamento;
    - ``publicadas``: as entradas da série em ``publicadas.json`` (``quando``, ``registo``),
      para a verificação;
    - ``verif``: ``{dia ISO: registo do dia de verify}``;
    - ``avisos``: o arquivo dos avisos do IPMA; sem ele, a verificação lê ``verify.WARN_FILE``.
    """
    if forma not in FORMAS:
        raise ValueError(f"forma desconhecida: {forma}")
    pares = _ordem(evs, oficiais)
    dias = _dias(evs)              # todos os dias da situação, mesmo os de um evento repetido
    if forma == "verificacao":
        t = _verificacao(pares, dias, oficiais, publicadas, verif, avisos)
    elif not pares:
        raise ValueError("uma situação sem eventos")
    elif forma == "cancelamento":
        t = _cancelamento(pares, dias, oficiais, ref)
    else:
        atualizacao = forma == "atualizacao"
        t = _completa(pares, dias, oficiais, ref if atualizacao else None, atualizacao)
    if len(t) > LIMITE:                       # nunca um texto que o publicador recusaria
        raise ValueError(f"texto com {len(t)} caracteres depois de encurtado")
    return t
