"""Figuras para as redes e a ficha da proposta (``proposta.json`` e imagens) no contrato do
publicador do Isoline (``~/Projetos/Isoline/publicador/README.md``).

``figuras`` reúne os ficheiros que existem (renderizando uma vez por evento o que falte);
``ficha`` monta a proposta com o que lhe derem: sem uma figura, o diapositivo fica de fora.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import re
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from .. import figures
from ..areas import DISTRICTS, by_code
from ..messages import ens_label, fmt_day, fmt_days
from ...regions import REGIONS
from . import escolha, frases
from . import texto as textos

MAX_IMAGENS = 10
MAX_ALT = 300
RECORTE_TOPO = 0.065               # a faixa de título dos mapas de probabilidade
_LISBOA = ZoneInfo("Europe/Lisbon")
_UTC = dt.timezone.utc
_REGIOES = ("portugal", "madeira", "azores")      # desempate: continente, Madeira, Açores
_ESTADOS = ("laranja", "vermelho", "vigilancia")


# ------------------------------------------------------------------------- figuras
def _regiao(ev: dict) -> str:
    """A região com mais áreas do evento (laranja, vermelho ou vigilância); empate: a primeira de
    continente, Madeira, Açores."""
    cont = dict.fromkeys(_REGIOES, 0)
    for code, a in ev["areas"].items():
        if a.get("status") in _ESTADOS:
            cont[figures.REGION_OF[by_code()[code].group]] += 1
    return max(_REGIOES, key=lambda r: (cont[r], -_REGIOES.index(r)))


def _mais_provavel(ev: dict) -> tuple[str, float]:
    """A área com maior probabilidade de chegar ao laranja (das confirmadas, se as houver) e
    essa probabilidade: o que o mapa de probabilidade mostra."""
    ar = ev.get("areas") or {}
    pool = [c for c, a in ar.items() if a.get("status") in ("laranja", "vermelho")] or list(ar)
    if not pool:
        return "", 0.0
    code = max(pool, key=lambda c: ar[c].get("p_o") or 0.0)
    return code, float(ar[code].get("p_o") or 0.0)


def _run(ev: dict) -> str:
    return dt.datetime.fromisoformat(ev["last_run"]).strftime("%Y%m%d%H")


def _um_por_fenomeno(evs: list[dict]) -> list[dict]:
    """Um evento por fenómeno (o mais grave), do mais grave ao menos grave."""
    por_id = {e["id"]: e for e in evs}
    vistos, out = set(), []
    for r in escolha.ordem([escolha.resumo_fenomeno(e, []) for e in evs]):
        if r["fenomeno"] not in vistos:
            vistos.add(r["fenomeno"])
            out.append(por_id[r["evento"]])
    return out


async def figuras(evs: list[dict], principal: dict, log,
                  so_tendencia: bool = False) -> dict[str, Path]:
    """``prob_<fenómeno>``, ``tendencia`` e ``sinoptico``: o que existir em
    ``FIG_DIR/<evento>/<run>/`` e, se faltar, o que ``render_all`` fizer (no máximo uma vez por
    evento). O que falhar fica de fora, com uma linha no registo. A tendência vai para uma pasta
    temporária que fica a cargo de quem entrega.

    ``so_tendencia``: só a tendência (o cancelamento e a verificação não levam mapas nem a
    situação sinóptica), sem ``render_all``."""
    out: dict[str, Path] = {}
    renderizados: set[str] = set()

    async def obter(ev: dict, nome: str) -> Path | None:
        p = figures.FIG_DIR / ev["id"] / _run(ev) / f"{nome}.png"
        if not p.exists() and ev["id"] not in renderizados:
            renderizados.add(ev["id"])
            try:
                await figures.render_all(ev, log)
            except Exception as e:  # noqa: BLE001 — a proposta sai com as figuras que houver
                log(f"social: render_all de {ev['id']} falhou: {e}")
        if p.exists():
            return p
        log(f"social: sem a figura {nome} de {ev['id']}")
        return None

    for ev in ([] if so_tendencia else _um_por_fenomeno(evs)):
        try:
            if (p := await obter(ev, f"prob_{_regiao(ev)}")):
                out[f"prob_{ev['phen']}"] = p
        except Exception as e:  # noqa: BLE001
            log(f"social: mapa de {ev.get('id')}: {e}")
    try:
        if not so_tendencia and (p := await obter(principal, "sinoptico")):
            out["sinoptico"] = p
    except Exception as e:  # noqa: BLE001
        log(f"social: sinótica de {principal.get('id')}: {e}")
    try:
        png = await asyncio.to_thread(figures.trend, principal, True)
        if png:
            p = Path(tempfile.mkdtemp(prefix="isoline-tendencia-")) / "tendencia.png"
            p.write_bytes(png)
            out["tendencia"] = p
        else:
            log(f"social: sem tendência de {principal.get('id')} (menos de 2 runs)")
    except Exception as e:  # noqa: BLE001
        log(f"social: tendência de {principal.get('id')}: {e}")
    return out


# ------------------------------------------------------------------------- validade
def valida_ate(evs: list[dict], forma: str, agora: dt.datetime) -> dt.datetime:
    """Cancelamento e verificação: ``agora`` + 48 h. Os outros: o mais cedo entre ``agora`` + 14 h
    e o fim do último dia da situação em Lisboa (23:59:59)."""
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=_UTC)
    if forma in ("cancelamento", "verificacao"):
        return agora + dt.timedelta(hours=48)
    dias = textos._dias(evs)
    limite = agora + dt.timedelta(hours=14)
    if not dias:
        return limite
    fim = dt.datetime.combine(dt.date.fromisoformat(dias[-1]) + dt.timedelta(days=1),
                              dt.time(), tzinfo=_LISBOA).astimezone(_UTC) - dt.timedelta(seconds=1)
    return min(limite, fim)


def _iso(t: dt.datetime) -> str:
    return t.astimezone(_UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------------- textos da capa
def _alt(s: str) -> str:
    return s if len(s) <= MAX_ALT else s[:MAX_ALT - 1].rstrip() + "…"


def _pc(x) -> int:
    return round(100 * float(x or 0.0))


def _onde_legenda(code: str) -> str:
    """«no distrito da Guarda», «na costa norte da Madeira»."""
    if code in DISTRICTS:
        return "no " + frases.AREA[code][2][len("do "):]
    return frases.AREA[code][1]


_GRAU = {"vigilancia": 0, "laranja": 1, "vermelho": 2}


def _grau(r: dict) -> int | None:
    """O nível de um resumo (vigilância 0, laranja 1, vermelho 2); sem ``nivel``, só a ``cor``
    diz se é vermelho (None: não se sabe)."""
    if r.get("nivel") in _GRAU:
        return _GRAU[r["nivel"]]
    return 2 if r.get("cor") == "vermelho" else None


def _baixou(r0: dict, r1: dict) -> bool:
    """A previsão baixou de ``r0`` (publicado) para ``r1``, comparando o que é comparável: com
    níveis diferentes, desceu de nível (um nível mais alto nunca «baixou», mesmo com um número
    menor, que é de outro critério); com o mesmo nível (ou a mesma cor), o número desceu."""
    g0, g1 = _grau(r0), _grau(r1)
    if g0 is not None and g1 is not None and g0 != g1:
        return g1 < g0
    c0 = r0.get("cor") or "laranja"
    if c0 != r1.get("cor"):
        if r0.get("numero") is None:
            return False              # sem número publicado comparável, a cor sozinha não diz
        return r1.get("cor") != "vermelho"
    if r0.get("numero") is None or r1.get("numero") is None or r0.get("teto"):
        return False                  # teto: o número publicado era o de um dia que passou
    return _pc(r1["numero"]) < _pc(r0["numero"])


# ------------------------------------------------------------------------- medidas da capa
# A capa do publicador (publicador/slides.py, capa(): 1080 × 1350, Avenir Next) parte cada campo
# em linhas e desenha a caixa da nota de baixo para cima, sem ver se tapa o que está por cima.
# Estima-se aqui quantas linhas ocupa cada campo, com larguras aproximadas das letras calibradas
# contra o publicador para nunca contarem a menos, e cada campo tem o seu orçamento; a legenda
# fica com o espaço que sobra entre o número e a caixa da nota (no máximo 4 linhas).
_ESTREITAS = frozenset("iljtfrI.,:;'!·| ")
_LARGAS = frozenset("mwMW%→")
_LARGURA = {"titulo": 17.5, "onde_quando": 38.0, "linha": 27.5, "legenda": 42.5, "nota": 46.5}
MAX_LINHAS = {"titulo": 2, "onde_quando": 2, "legenda": 4, "nota": 2}
_PX = {"titulo": 101, "onde_quando": 52, "linha": 80, "legenda": 50,     # altura de cada linha
       "nota": 44}
_TOPO, _FIM = 260, 1220       # o título começa em y = 260; o rodapé, em y = 1250
_NUMERO = 330                 # a altura do número grande
_NOTA_FUNDO = 1160            # a caixa da nota acaba em y = 1200, com 40 px de margem dentro


def _letra(c: str) -> float:
    if c in _ESTREITAS:
        return 0.6
    if c in _LARGAS:
        return 1.5
    return 1.2 if c.isupper() or c.isdigit() else 1.0


def n_linhas(texto: str | None, campo: str) -> int:
    """Quantas linhas ``texto`` ocupa no ``campo`` da capa do publicador (estimativa por cima)."""
    if not texto:
        return 0
    largura, n = _LARGURA[campo], 0
    for par in texto.split("\n"):
        n, atual = n + 1, None
        for palavra in par.split():
            w = sum(_letra(c) for c in palavra)
            if atual is None:
                atual = w
            elif atual + 0.6 + w <= largura:
                atual += 0.6 + w
            else:
                n, atual = n + 1, w
    return n


def _cabe(campo: str, opcoes: list[str], maximo: int | None = None) -> str:
    """A primeira forma que cabe no orçamento do campo (senão, a última)."""
    maximo = MAX_LINHAS[campo] if maximo is None else maximo
    return next((o for o in opcoes if n_linhas(o, campo) <= maximo), opcoes[-1])


def _acima(cabe: dict) -> int:
    """Onde acabam o título e o «onde e quando» (y, px)."""
    lo = n_linhas(cabe["onde_quando"], "onde_quando")
    return (_TOPO + _PX["titulo"] * n_linhas(cabe["titulo"], "titulo")
            + (10 + _PX["onde_quando"] * lo if lo else 0))


def _livres_para_legenda(cabe: dict) -> int:
    """Quantas linhas de legenda cabem entre o número e a caixa da nota (10 px de folga)."""
    topo_nota = _NOTA_FUNDO - _PX["nota"] * n_linhas(cabe["nota"], "nota") if cabe["nota"] \
        else _FIM
    return min(MAX_LINHAS["legenda"],
               (topo_nota - 10 - _acima(cabe) - _NUMERO) // _PX["legenda"])


def _titulos(ordem_phens: list[str]) -> list[str]:
    """As formas do título, da mais completa à mais curta: os nomes inteiros; o principal
    inteiro e os outros curtos; todos curtos; «{principal} e mais N fenómenos»; o principal."""
    p0, resto = ordem_phens[0], ordem_phens[1:]
    out = [textos._cap(textos._lista([textos._nome(p) for p in ordem_phens]))]
    if resto:
        out.append(textos._lista([frases.NOME[p0]] + [frases.NOME_CURTO[p] for p in resto]))
        out.append(textos._cap(textos._lista([frases.NOME_CURTO[p] for p in ordem_phens])))
    if len(resto) > 1:
        out.append(f"{frases.NOME[p0]} e mais {len(resto)} fenómenos")
    out.append(frases.NOME[p0])
    return list(dict.fromkeys(out))


def _onde_quando(evs: list[dict], dias: list[str]) -> str:
    o = re.sub(r"\b(no|na|nos|nas) ", "", textos.onde(evs))
    ds = sorted(dias)
    curtos = [textos.dias_extenso(ds), fmt_days(ds)]
    if len(ds) > 1:
        curtos.append(f"{fmt_day(dt.date.fromisoformat(ds[0]))} a "
                      f"{fmt_day(dt.date.fromisoformat(ds[-1]))}")
    return _cabe("onde_quando", [f"{o} · {d}" if o else d for d in curtos] + curtos[-1:])


def _legenda(rp: dict, maximo: int) -> str | None:
    """«de probabilidade de {critério} no distrito da Guarda, o nível laranja dos critérios do
    IPMA.», encurtada até caber: «na Guarda», «nível laranja do IPMA» e, por fim, sem o
    critério (que está no texto e no título do mapa)."""
    area, cor = rp["area"], rp["cor"]
    if area not in frases.AREA:
        return None
    crit = frases.criterio_capa(rp["fenomeno"], cor == "vermelho", area)
    em = textos._em(area)
    return _cabe("legenda", [
        f"de probabilidade de {crit} {_onde_legenda(area)}, o nível {cor} dos critérios do IPMA.",
        f"de probabilidade de {crit} {em}, o nível {cor} dos critérios do IPMA.",
        f"de probabilidade de {crit} {em}, nível {cor} do IPMA.",
        f"de probabilidade {em}, o nível {cor} dos critérios do IPMA."], maximo)


def _linhas_que_cabem(cabe: dict) -> list[str]:
    """As linhas da capa «Como correu» que cabem entre o que está por cima e o rodapé (as
    primeiras; pelo menos uma)."""
    y = _acima(cabe) + 40 + _PX["legenda"] * n_linhas(cabe["numero_legenda"], "legenda")
    out: list[str] = []
    for linha in cabe["linhas"]:
        y += _PX["linha"] * n_linhas(linha, "linha")
        if out and y > _FIM:
            break
        out.append(linha)
    return out


def _capa(evs, forma, oficiais, resumo, ordem_phens, ref, dias, linhas=None) -> dict:
    nomes = textos._lista([textos._nome(p) for p in ordem_phens])
    titulos = _titulos(ordem_phens)
    rp = resumo["fenomenos"][resumo["principal"]]
    cabe = {"titulo": _cabe("titulo", titulos), "onde_quando": _onde_quando(evs, dias),
            "numero": None, "cor": "neutro", "linhas": None, "numero_legenda": None,
            "nota": None, "alt": ""}
    onde = textos.onde(evs)
    if forma == "cancelamento":
        o = textos._lista([textos._com_artigo(p) for p in ordem_phens])
        cabe["linhas"] = ["Já não está previsto"]
        cabe["numero_legenda"] = f"a nossa previsão deixou de mostrar {o}."
        cabe["alt"] = _alt(f"Capa: a previsão deixou de mostrar {o}.")
        return cabe
    if forma == "verificacao":
        cabe["titulo"] = _cabe("titulo", [f"Como correu: {t[:1].lower()}{t[1:]}" for t in titulos]
                               + ["Como correu a previsão"])
        linhas = list(linhas or [])[:4] or [
            f"{frases.NOME[p]} {textos._em(r['area'])}: {_pc(r['numero'])} %"
            for p in ordem_phens[:4] if (r := resumo["fenomenos"][p])["area"] in frases.AREA]
        cabe["linhas"] = linhas or [frases.NOME[ordem_phens[0]]]
        if len(ordem_phens) > 1:       # «Vento forte: 82 % → IPMA laranja»
            cabe["numero_legenda"] = "o que publicámos → o nível mais alto do aviso do IPMA."
        cabe["linhas"] = _linhas_que_cabem(cabe)
        cabe["alt"] = _alt(f"Capa: como correu a previsão de {nomes}: "
                           + "; ".join(cabe["linhas"]) + ".")
        return cabe
    area = rp["area"]
    pc = _pc(rp["numero"])
    cabe["numero"] = f"{pc} %"
    cabe["cor"] = rp["cor"]
    if forma == "atualizacao" and ref:        # «a previsão baixou»: neutra, para não soar a alarme
        r0 = (ref.get("fenomenos") or {}).get(rp["fenomeno"])
        if isinstance(r0, dict) and _baixou(r0, rp):
            cabe["cor"] = "neutro"
            cabe["titulo"] = _cabe("titulo", [f"{t}: a previsão baixou" for t in titulos]
                                   + ["A previsão baixou"])
    cabe["nota"] = _cabe("nota", textos.notas_ipma(ordem_phens, dias, oficiais))
    cabe["numero_legenda"] = _legenda(rp, _livres_para_legenda(cabe))
    nome_area = frases.AREA[area][0] if area in frases.AREA else ""
    cabe["alt"] = _alt(f"Capa: {nomes}" + (f" {onde}" if onde else "") + f", {nome_area} {pc} %.")
    return cabe


# ------------------------------------------------------------------------- ficha
def ficha(evs: list[dict], forma: str, oficiais, figs: dict[str, Path], texto: str, resumo: dict,
          agora: dt.datetime, renovacao: bool = False, *, n: int = 1,
          serie: str | None = None, ref: dict | None = None,
          linhas: list[str] | None = None) -> tuple[dict, dict[str, Path]]:
    """``(proposta, ficheiros)`` prontos para ``isoline_caixa.propor``.

    ``figs``: o que ``figuras`` devolveu (as que faltarem ficam de fora; sem nenhuma, a proposta
    é só a capa). ``n``: o número da entrega da série, para o ``id``. ``serie``: o nome da série
    (por omissão ``situacao-<AAAAMMDD do primeiro dia>``; o motor passa a que já existe).
    ``linhas``: as linhas da capa «Como correu» (``texto.linhas_verificacao``), só na
    verificação; sem elas, a capa mostra os números do registo."""
    if forma not in textos.FORMAS:
        raise ValueError(f"forma desconhecida: {forma}")
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=_UTC)
    dias = textos._dias(evs)
    serie = serie or "situacao-" + dias[0].replace("-", "")
    ordem_r = escolha.ordem(list(resumo["fenomenos"].values()))
    ordem_phens = [r["fenomeno"] for r in ordem_r]
    por_id = {e["id"]: e for e in evs}
    ev_de = {r["fenomeno"]: por_id.get(r["evento"])
             or next((e for e in evs if e["phen"] == r["fenomeno"]), None) for r in ordem_r}
    principal_ev = ev_de.get(resumo["principal"])
    rp = resumo["fenomenos"][resumo["principal"]]
    run = max(_run(e) for e in evs)

    capa = _capa(evs, forma, oficiais, resumo, ordem_phens, ref, dias, linhas)
    slides: list[dict] = []
    ficheiros: dict[str, Path] = {}

    def mete(nome: str, chave: str, slide: dict) -> None:
        ficheiros[nome] = Path(figs[chave])
        slides.append({"titulo": slide.pop("titulo"), **slide, "figura": nome})

    tendencia = "tendencia" in figs
    sinoptico = "sinoptico" in figs and forma in ("completa", "atualizacao")
    mapas = forma in ("completa", "atualizacao")
    livres = MAX_IMAGENS - 1 - tendencia - sinoptico          # lugares para os mapas
    if mapas:
        for phen in [p for p in ordem_phens if f"prob_{p}" in figs][:max(livres, 0)]:
            ev = ev_de[phen]
            code, p_o = _mais_provavel(ev)        # o mapa é o da probabilidade do laranja
            alt = (f"Mapa de {REGIONS[_regiao(ev)].name} com a probabilidade de {frases.CRITERIO[phen]}: "
                   + (f"{frases.AREA[code][0]} {_pc(p_o)} %, a área mais provável."
                      if code in frases.AREA else "sem áreas em destaque."))
            mete(f"prob_{phen}.png", f"prob_{phen}", {
                "titulo": frases.TITULO_PROB[phen],
                "subtitulo": f"{ens_label(phen, figures.ev_groups(ev))} · {fmt_days(ev['days'])}",
                "recorte_topo": RECORTE_TOPO, "alt": _alt(alt)})
    if tendencia:
        em = textos._em(rp["area"]) if rp["area"] in frases.AREA else ""
        qual = "do nível vermelho " if rp["cor"] == "vermelho" else ""
        # o número da run mais recente; um evento cancelado ficou abaixo do que se mostra
        ultimo = (f"{_pc(rp['numero'])} %" if rp["numero"] is not None
                  else f"menos de {textos.P_SAIDA} %")
        mete("tendencia.png", "tendencia", {
            "titulo": "Como a previsão evoluiu",
            "subtitulo": f"Probabilidade {em}, previsão a previsão".replace("  ", " "),
            "alt": _alt(f"Gráfico da probabilidade {qual}{em}, previsão a previsão, "
                        f"{ultimo} na mais recente.".replace("  ", " "))})
    if sinoptico:
        preset = figures.used_synoptic_preset(principal_ev or {"phen": resumo["principal"]},
                                              Path(figs["sinoptico"]))
        mete("sinoptico.png", "sinoptico", {
            "titulo": "Porquê: a situação sinóptica",
            "subtitulo": frases.SUBTITULO_SINOPTICO[preset],
            "alt": _alt(f"Mapa da situação sinóptica que explica a previsão. "
                        f"{frases.SUBTITULO_SINOPTICO[preset]}.")})

    proposta = {
        "versao": 1, "acao": "propor",
        "id": f"forecast-avisos.{serie}.{run}.{forma}.{n}",
        "origem": "forecast-avisos", "serie": serie, "categoria": "previsao",
        "criada": _iso(agora), "valida_ate": _iso(valida_ate(evs, forma, agora)),
        "renovacao": bool(renovacao), "capa": capa, "slides": slides, "texto": texto,
        "registo": resumo,
    }
    return proposta, ficheiros
