"""Texto público das propostas da isoline.earth (alerts/social/texto.py)."""
import copy
import re

import pytest

from alerts_social_helpers import codigo, dia, evento, fixture
from app.alerts import areas, criteria
from app.alerts.social import escolha, frases, texto

IPMA_3DEZ = ("O IPMA tem aviso amarelo de nevoeiro em Bragança e na Guarda até sexta-feira às "
             "12h.")
FECHO = ("Esta é uma previsão da isoline.earth e não substitui os avisos oficiais. "
         "Acompanhe os avisos do IPMA em ipma.pt.")


# ------------------------------------------------------------------------- apoio
def _3dez():
    f = fixture()
    return f["evento"], f["ipma_active"]


def _aviso(area, tipo="Nevoeiro", nivel="yellow", inicio="2026-12-03T07:26:00",
           fim="2026-12-04T12:00:00"):
    return {"area": area, "type": tipo, "level": nivel, "start": inicio, "end": fim, "text": ""}


def _valores(ev, nome, p10=0.0, p50=0.0, p90=0.0):
    a = ev["areas"][codigo(nome)]
    a.update(p10=p10, p50=p50, p90=p90)
    return ev


def _det(ev, nome, perto=(), longe=()):
    a = ev["areas"][codigo(nome)]
    a["det"] = {m: {"v": 1.0, "lev": 1, "near": True, "near_r": False} for m in perto}
    a["det"].update({m: {"v": 0.0, "lev": 0, "near": False, "near_r": False} for m in longe})
    return ev


def _cancelado(ev):
    ev = copy.deepcopy(ev)
    ev["status"], ev["level"] = "cancelado", None
    ev["history"].append({"run": "2026-12-03T12:00:00", "level": None, "conf": [], "watch": [],
                          "p": {}})
    return ev


def _publicadas(evs, oficiais, quando="2026-12-03T08:41:00Z"):
    return [{"quando": quando, "registo": escolha.resumo_situacao(evs, oficiais)}]


def _verif(evs, ipma="yellow", obs="", fc_p=0.86):
    """Registos de dia de verify com a área principal de cada evento."""
    out = {}
    for ev in evs:
        r = escolha.resumo_fenomeno(ev, [])
        tipo = criteria.IPMA_TYPE[ev["phen"]]
        for d in ev["days"]:
            rows = out.setdefault(d, {"day": d, "types": {}})["types"].setdefault(
                tipo, {"rows": {}})["rows"]
            rows[r["area"]] = {"fc": "vigilancia", "fc_p": fc_p, "ipma": ipma,
                               "ipma_seen": None, "obs": obs, "outcome": None, "lead_h": 5.0}
    return out


def _temporal():
    vento = evento("vento", [dia(7), dia(8)],
                   {"Porto": 0.9, "Braga": 0.8, "Viana do Castelo": 0.75}, "laranja")
    _valores(vento, "Porto", 70, 95, 120)
    _det(vento, "Porto", perto=("ecmwf", "aifs", "icon_eu"), longe=("gfs",))
    chuva = evento("chuva", [dia(7)], {"Porto": 0.7, "Braga": 0.65}, "laranja")
    _valores(chuva, "Porto", 20, 45, 70)
    _det(chuva, "Porto", perto=("ecmwf",), longe=("gfs", "icon_eu"))
    mar = evento("mar", [dia(7), dia(8)], {"Porto": 0.5, "Aveiro": 0.4}, None)
    _valores(mar, "Porto", 3.8, 4.6, 5.4)
    _det(mar, "Porto", perto=("ifs_wave",), longe=("gfs_wave",))
    return [mar, chuva, vento]                     # fora de ordem de propósito


SEC_VIG = ["• Porto 52 %", "• Viana do Castelo 41 %", "• Porto 46 %", "• Leiria 44 %",
           "• Bragança 47 %", "• Vila Real 33 %"]   # as áreas em vigilância dos secundários


def _grande(extremo=False):
    """Uma situação com quatro fenómenos, longa demais para 2200 caracteres: cabe depois de
    tirar os valores, os modelos e parte das áreas em vigilância dos secundários. ``extremo``
    junta mais dois fenómenos e avisos do IPMA de cinco tipos."""
    vento = evento("vento", [dia(7), dia(8)],
                   {"Porto": 0.95, "Braga": 0.9, "Viana do Castelo": 0.88, "Aveiro": 0.85,
                    "Coimbra": 0.8}, "vermelho")
    for a in vento["areas"].values():
        a["p_r"] = 0.0
    vento["areas"][codigo("Porto")]["p_r"] = 0.45
    vento["areas"][codigo("Braga")]["p_r"] = 0.2
    _valores(vento, "Porto", 105, 125, 142)
    _det(vento, "Porto", perto=("ecmwf", "aifs"), longe=("gfs", "icon_eu"))
    vento["areas"][codigo("Porto")]["prev_p_o"] = 0.7
    out = [vento]
    outros = [
        ("chuva", {"Braga": 0.81}, {"Porto": 0.52, "Viana do Castelo": 0.41}, "laranja",
         (30, 45, 62)),
        ("mar", {"Aveiro": 0.77}, {"Porto": 0.46, "Leiria": 0.44}, "laranja", (4.5, 5.6, 6.9)),
        ("neve", {}, {"Guarda": 0.58, "Bragança": 0.47, "Vila Real": 0.33}, None, (3, 8, 14))]
    if extremo:
        outros += [("trovoada", {}, {"Lisboa": 0.52, "Setúbal": 0.43}, None, (0, 0, 0)),
                   ("chuva1h", {}, {"Coimbra": 0.48, "Aveiro": 0.29}, None, (12, 18, 27))]
    for phen, conf, vig, nivel, val in outros:
        ev = evento(phen, [dia(7)], {**conf, **vig}, nivel)
        for nome in vig:
            a = ev["areas"][codigo(nome)]
            a["status"], a["conf_days"] = "vigilancia", []
        top = next(iter(conf or vig))
        _valores(ev, top, *val)
        _det(ev, top, perto=("ecmwf",), longe=("gfs", "icon_eu"))
        ev["areas"][codigo(top)]["prev_p_o"] = 0.2
        out.append(ev)
    tipos = [("Vento", ["AVR", "BRG", "CBR", "LRA", "PTO", "VCT", "VIS", "GDA"])]
    if extremo:
        tipos = [("Vento", ["AVR", "BRG", "CBR", "LRA", "LSB", "PTO", "VCT", "VIS", "GDA"]),
                 ("Precipitação", ["BRG", "PTO", "VCT", "VRL", "AVR"]),
                 ("Agitação Marítima", ["AVR", "LRA", "LSB", "PTO", "VCT", "FAR"]),
                 ("Neve", ["GDA", "BGC", "VRL", "VIS", "CBO"]),
                 ("Trovoada", ["LSB", "STB", "STM"])]
    avisos = []
    for i, (tipo, areas_) in enumerate(tipos):
        for j, a in enumerate(areas_):
            fim = f"2026-12-0{7 + j % 2}T{6 + i * 3:02d}:00:00"
            avisos.append(_aviso(a, tipo, "yellow" if j % 2 else "orange",
                                 "2026-12-07T00:00:00", fim))
    return out, avisos


def _cenarios():
    ev, of = _3dez()
    vermelho = evento("vento", [dia(7)], {"Faro": 0.95, "Beja": 0.5}, "vermelho")
    vermelho["areas"][codigo("Faro")]["p_r"] = 0.40
    vermelho["areas"][codigo("Beja")]["p_r"] = 0.05
    madeira = evento("vento", [dia(7)], {"MCN": 0.7}, "laranja")
    _valores(madeira, "Madeira — Costa Norte", 80, 100, 125)
    chuva1h = evento("chuva1h", [dia(7)], {"Porto": 0.6}, "laranja")
    _valores(chuva1h, "Porto", 10, 22, 35)
    frio = evento("frio", [dia(7), dia(8)], {"Guarda": 0.7}, "laranja")
    _valores(frio, "Guarda", -6, -3, 0)
    grande, avisos = _grande()
    enorme, avisos_e = _grande(extremo=True)
    return {"3dez": ([ev], of), "temporal": (_temporal(), []), "vermelho": ([vermelho], []),
            "madeira": ([madeira], [_aviso("MCN", "Vento", "yellow", "2026-12-07T00:00:00",
                                           "2026-12-07T18:00:00")]),
            "chuva1h": ([chuva1h], []), "frio": ([frio], []), "grande": (grande, avisos),
            "enorme": (enorme, avisos_e)}


_FRASE = re.compile(r"(?<=[.!?])\s+|\n+")
_AVISO = re.compile(r"\b(avisos?|alertas?)\b", re.IGNORECASE)


def _regras(t):
    assert len(t) <= 2200, len(t)
    assert len(re.findall(r"(?<!\w)#\w+", t)) <= 30
    assert FECHO in t
    depois = t.rsplit(FECHO, 1)[1]
    assert not re.sub(r"#\w+", "", depois).strip(), depois
    for frase in _FRASE.split(t.replace(FECHO, "")):
        assert not (_AVISO.search(frase) and "IPMA" not in frase), frase
    assert not re.search(r"\d%", t)
    assert not re.search(r"\d\.\d", t.split(FECHO)[0].replace("isoline.earth", "")), t


# ------------------------------------------------------------------------- partes
def test_fecho():
    assert texto.FECHO == FECHO


def test_dias_extenso():
    assert texto.dias_extenso(["2026-12-03"]) == "quinta-feira, 3 de dezembro"
    assert texto.dias_extenso(["2026-12-05", "2026-12-03", "2026-12-04"]) == \
        "de quinta-feira, 3, a sábado, 5 de dezembro"
    assert texto.dias_extenso(["2026-11-30", "2026-12-01", "2026-12-02"]) == \
        "de segunda-feira, 30 de novembro, a quarta-feira, 2 de dezembro"


def test_onde():
    ev, _ = _3dez()
    assert texto.onde([ev]) == "no Norte e Centro"
    assert texto.onde([evento("vento", [dia(7)], {"MCN": 0.7, "MRM": 0.6}, "laranja")]) == \
        "na Madeira"
    assert texto.onde([evento("vento", [dia(7)], {"Porto": 0.7}, "laranja"),
                       evento("mar", [dia(7)], {"ACE": 0.7}, "laranja")]) == \
        "no Norte e nos Açores"
    assert texto.onde([evento("vento", [dia(7)], {"Porto": 0.7, "Faro": 0.6, "MCN": 0.5},
                              "laranja")]) == "no Norte, no Sul e na Madeira"


# ------------------------------------------------------------------------- completa
def test_texto_3dez():
    ev, of = _3dez()
    t = texto.texto([ev], "completa", of)
    assert t.split("\n")[0] == \
        "🌫️ Nevoeiro persistente no Norte e Centro · quinta-feira, 3 de dezembro"
    assert frases.MECANISMO["nevoeiro"] in t
    assert ("Probabilidade de o nevoeiro durar 72 horas seguidas (o nível laranja dos critérios "
            "do IPMA):\n• Guarda 64 %\n• Viseu 26 %\n• Vila Real 20 %") in t
    assert "Na Guarda, a probabilidade subiu de 50 % para 64 % na previsão mais recente." in t
    assert ("Dos 3 modelos determinísticos que acompanhamos, 1 chega ao limiar (ICON-EU), por isso "
            "a confiança é moderada.") in t
    assert IPMA_3DEZ in t
    assert frases.NOTA["nevoeiro"] in t
    assert "mediana" not in t
    assert t.endswith(FECHO + "\n\n" + "#nevoeiro #tempo #meteorologia #Guarda #Viseu #VilaReal "
                      "#Bragança #Portugal")
    _regras(t)


def test_texto_3dez_ordem_dos_paragrafos():
    ev, of = _3dez()
    t = texto.texto([ev], "completa", of)
    pos = [t.index(s) for s in (frases.MECANISMO["nevoeiro"], "Probabilidade de o nevoeiro",
                                "Na Guarda, a probabilidade", "Dos 3 modelos", IPMA_3DEZ,
                                frases.NOTA["nevoeiro"], FECHO)]
    assert pos == sorted(pos)
    assert "\n\n" + frases.MECANISMO["nevoeiro"] + "\n\n" in t


def test_valores_no_vento():
    ev = _valores(evento("vento", [dia(7)], {"Guarda": 0.7}, "laranja"), "Guarda", 70, 95, 120.4)
    t = texto.texto([ev], "completa", [])
    assert "mediana de 95 km/h e 1 em cada 10 membros acima de 120 km/h." in t      # M4
    assert ", e 1 em cada 10" not in t
    assert "rajada máxima" in t
    _regras(t)


def test_frio_usa_abaixo():
    ev = _valores(evento("frio", [dia(7), dia(8)], {"Guarda": 0.7}, "laranja"), "Guarda",
                  -6, -3, 0)
    t = texto.texto([ev], "completa", [])
    assert "1 em cada 10 membros abaixo de -6 °C" in t
    assert "mediana de -3 °C" in t
    assert "membros acima de" not in t


def test_mar_uma_casa_decimal():
    ev = _valores(evento("mar", [dia(7)], {"Faro": 0.7}, "laranja"), "Faro", 4.1, 5.6, 6.84)
    t = texto.texto([ev], "completa", [])
    assert "mediana de 5,6 m" in t
    assert "1 em cada 10 membros acima de 6,8 m" in t
    _regras(t)


def test_vermelho_duas_probabilidades():
    ev = evento("vento", [dia(7)], {"Faro": 0.95, "Beja": 0.5}, "vermelho")
    ev["areas"][codigo("Faro")]["p_r"] = 0.40
    ev["areas"][codigo("Beja")]["p_r"] = 0.05
    t = texto.texto([ev], "completa", [])
    assert "• Faro 95 %, das quais 40 % no nível vermelho" in t
    assert "• Beja 50 %\n" in t


def test_manteve_se():
    ev, of = _3dez()
    ev["areas"]["GDA"]["prev_p_o"] = 0.62
    t = texto.texto([ev], "completa", of)
    assert "Na Guarda, a probabilidade manteve-se em 64 % na previsão mais recente." in t
    ev["areas"]["GDA"]["prev_p_o"] = 0.80
    assert "Na Guarda, a probabilidade desceu de 80 % para 64 % na previsão mais recente." in \
        texto.texto([ev], "completa", of)
    ev["areas"]["GDA"]["prev_p_o"] = None
    assert "previsão mais recente" not in texto.texto([ev], "completa", of)


def test_confianca_alta_e_baixa():
    alta = _det(evento("vento", [dia(7)], {"Guarda": 0.8}, "laranja"), "Guarda",
                perto=("ecmwf", "gfs"), longe=("icon_eu",))
    assert ("Dos 3 modelos determinísticos que acompanhamos, 2 chegam ao limiar (IFS e GFS), por "
            "isso a confiança é alta.") in texto.texto([alta], "completa", [])
    baixa = _det(evento("vento", [dia(7)], {"Guarda": 0.3}, None), "Guarda",
                 longe=("ecmwf", "gfs", "icon_eu"))
    assert ("Dos 3 modelos determinísticos que acompanhamos, nenhum chega ao limiar, por isso a "
            "confiança é baixa.") in texto.texto([baixa], "completa", [])
    sem = evento("vento", [dia(7)], {"Guarda": 0.8}, "laranja")
    assert ("Não há modelos determinísticos para comparar, por isso a confiança é moderada."
            in texto.texto([sem], "completa", []))


def test_temporal_blocos():
    evs = _temporal()
    t = texto.texto(evs, "completa", [])
    l1 = t.split("\n")[0]
    assert l1.startswith("🌀 Vento forte, chuva forte e agitação marítima no Norte e Centro · ")
    assert l1.endswith("de segunda-feira, 7, a terça-feira, 8 de dezembro")
    assert t.count(frases.MECANISMO["vento"]) == 1
    assert frases.MECANISMO["chuva"] not in t and frases.MECANISMO["mar"] not in t
    blocos = [t.index("\n💨 Vento forte\n"), t.index("\n🌧️ Chuva forte\n"),
              t.index("\n🌊 Agitação marítima\n")]
    assert blocos == sorted(blocos)
    assert t.count("O IPMA") == 1
    assert "O IPMA ainda não tem avisos para estes fenómenos e dias." in t
    assert t.count(FECHO) == 1
    assert t.endswith("#vento #chuva #agitaçãomarítima #mar #tempo #meteorologia #Porto #Braga "
                      "#VianadoCastelo #Aveiro #Portugal")
    _regras(t)


def _partes(t):
    """Quantos valores e modelos dos secundários e quantas áreas em vigilância deles há."""
    return (t.count("Valores previstos") - 1,
            t.count("modelos determinísticos que acompanhamos") - 1,
            sum(b in t for b in SEC_VIG))


def _bloco_principal(t):
    return t[t.index("\n💨 Vento forte\n"):t.index("\n\n🌧️ Chuva forte\n")]


def test_encurta_por_ordem(monkeypatch):
    evs, avisos = _grande()
    monkeypatch.setattr(texto, "LIMITE", 10 ** 6)
    cheio = texto.texto(evs, "completa", avisos)
    assert len(cheio) > 2200
    assert _partes(cheio) == (3, 3, len(SEC_VIG))
    ipma = escolha.frase_ipma([e["phen"] for e in evs], [dia(7), dia(8)], avisos, False)
    principal = _bloco_principal(cheio)
    vistos = set()
    for lim in range(len(cheio), 2199, -20):            # a ordem, passo a passo
        monkeypatch.setattr(texto, "LIMITE", lim)
        t = texto.texto(evs, "completa", avisos)
        vistos.add(t)
        assert len(t) <= lim
        assert principal in t and ipma in t and t.count(FECHO) == 1
        valores, modelos, vig = _partes(t)
        if modelos < 3:
            assert valores == 0, lim
        if vig < len(SEC_VIG):
            assert modelos == 0, lim
    assert len(vistos) > 5
    monkeypatch.setattr(texto, "LIMITE", 2200)
    t = texto.texto(evs, "completa", avisos)
    assert len(t) <= 2200
    valores, modelos, vig = _partes(t)
    assert (valores, modelos) == (0, 0) and 0 < vig < len(SEC_VIG)
    assert t.count("na previsão mais recente") == 4    # o resto dos secundários fica
    assert principal in t and ipma in t
    assert t.endswith(FECHO + "\n\n#vento #chuva #agitaçãomarítima #mar #neve #tempo "
                      "#meteorologia #Porto #Braga #VianadoCastelo #Aveiro #Portugal")
    _regras(t)


def test_encurta_caso_extremo(monkeypatch):
    """Seis fenómenos e avisos do IPMA de cinco tipos: a frase do IPMA passa à forma compacta
    antes de se cortar qualquer bloco; o principal e o fecho ficam inteiros."""
    evs, avisos = _grande(extremo=True)
    monkeypatch.setattr(texto, "LIMITE", 10 ** 6)
    principal = _bloco_principal(texto.texto(evs, "completa", avisos))
    monkeypatch.setattr(texto, "LIMITE", 2200)
    t = texto.texto(evs, "completa", avisos)
    assert len(t) <= 2200
    ipma = escolha.frase_ipma([e["phen"] for e in evs], [dia(7), dia(8)], avisos, False)
    assert ipma not in t and "O IPMA tem aviso laranja de vento em 5 áreas (e amarelo em 4)" in t
    assert principal in t
    assert "\n💨 Vento forte\n" in t and "Dos 4 modelos determinísticos" in t
    assert "\n🌧️ Chuva forte\n" in t and "\n☔ Chuva intensa\n" in t
    assert t.split("\n")[0].startswith("🌀 Vento forte, chuva forte, agitação marítima, neve, ")
    _regras(t)


def _temporal_largo():
    """Um temporal largo: vento laranja nos 18 distritos, chuva em 10, mar em 7, com os avisos
    do IPMA desses três tipos (cenário da revisão)."""
    d = list(areas.DISTRICTS)
    costa = ["VCT", "PTO", "AVR", "LRA", "LSB", "STB", "FAR"]
    vento = evento("vento", [dia(7), dia(8)], {c: 0.95 - 0.02 * i for i, c in enumerate(d)},
                   "laranja")
    _valores(vento, "Aveiro", 80, 100, 125)
    _det(vento, "Aveiro", perto=("ecmwf", "aifs"), longe=("gfs", "icon_eu"))
    chuva = evento("chuva", [dia(7)], {c: 0.9 - 0.02 * i for i, c in enumerate(d[:10])},
                   "laranja")
    mar = evento("mar", [dia(7), dia(8)], {c: 0.85 - 0.02 * i for i, c in enumerate(costa)},
                 "laranja")
    avisos = []
    for tipo, cods in (("Vento", d), ("Precipitação", d[:10]), ("Agitação Marítima", costa)):
        for j, c in enumerate(cods):
            avisos.append(_aviso(c, tipo, "orange" if j % 3 else "yellow", "2026-12-07T00:00:00",
                                 f"2026-12-0{7 + j % 2}T{12 + 3 * (j % 3):02d}:00:00"))
    return [vento, chuva, mar], avisos


def _publicador(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path.home() / "Projetos" / "Isoline" / "publicador"))
    try:
        from publicador import proposta
    except ImportError:
        return None
    return proposta


def test_temporal_largo_cabe(monkeypatch):
    evs, avisos = _temporal_largo()
    t = texto.texto(evs, "completa", avisos)
    assert len(t) <= 2200
    _regras(t)
    proposta = _publicador(monkeypatch)
    if proposta is not None:
        assert proposta.validar_texto(t, "previsao") is None
    # cada bloco tem no máximo 3 linhas, as confirmadas primeiro, pela probabilidade
    for cab in ("💨 Vento forte", "🌧️ Chuva forte", "🌊 Agitação marítima"):
        if f"\n{cab}\n" in t:
            bloco = t.split(f"\n{cab}\n", 1)[1].split("\n\n", 1)[0]
            assert bloco.count("\n• ") <= 3
    assert "\n💨 Vento forte\n" in t
    assert "• Viana do Castelo 95 %\n• Braga 93 %\n• Porto 91 %" in t
    # os nossos blocos ficam; o que encurta é a frase do IPMA
    assert "\n🌧️ Chuva forte\n" in t and "\n🌊 Agitação marítima\n" in t
    assert ("O IPMA tem aviso laranja de vento em 12 áreas (e amarelo em 6), aviso laranja de "
            "precipitação em 6 áreas (e amarelo em 4) e aviso laranja de agitação marítima em 4 "
            "áreas (e amarelo em 3).") in t
    # o título diz onde estão todas as áreas confirmadas, não só as três da lista
    assert t.split("\n")[0].startswith(
        "🌀 Vento forte, chuva forte e agitação marítima no Norte, Centro e Sul · ")


def test_tres_linhas_por_bloco_com_varios_fenomenos():
    vento = evento("vento", [dia(7)], {"Porto": 0.7, "Braga": 0.9, "Aveiro": 0.8, "Faro": 0.75},
                   "laranja")
    chuva = evento("chuva", [dia(7)], {"Porto": 0.6, "Braga": 0.5}, "laranja")
    chuva["areas"][codigo("Braga")].update(status="vigilancia", conf_days=[])
    t = texto.texto([vento, chuva], "completa", [])
    assert "Probabilidade de haver rajadas" in t
    assert ("• Braga 90 %\n• Aveiro 80 %\n• Faro 75 %\n\n") in t
    assert "• Porto 70 %" not in t
    assert "• Porto 60 %\n• Braga 50 %" in t
    so_vento = texto.texto([vento], "completa", [])       # com um só fenómeno, todas
    assert "• Porto 70 %" in so_vento and "• Faro 75 %" in so_vento


def _sem_ipma_completo(t, evs, avisos):
    return escolha.frase_ipma([e["phen"] for e in evs], texto._dias(evs), avisos, False) not in t


def test_ipma_compacto_antes_de_cortar_blocos(monkeypatch):
    # nos textos que cabem sem ela, a frase do IPMA vai sempre inteira
    for nome, (evs, of) in _cenarios().items():
        if nome != "enorme":
            t = texto.texto(evs, "completa", of)
            assert not _sem_ipma_completo(t, evs, of), nome
    evs, avisos = _grande(extremo=True)
    compacta = ("O IPMA tem aviso laranja de vento em 5 áreas (e amarelo em 4), aviso laranja de "
                "precipitação em 3 áreas (e amarelo em 2), aviso laranja de agitação marítima em 3 "
                "áreas (e amarelo em 3), aviso laranja de neve em 3 áreas (e amarelo em 2) e aviso "
                "laranja de trovoada em 2 áreas (e amarelo em 1).")
    blocos = ["\n🌧️ Chuva forte\n", "\n🌊 Agitação marítima\n", "\n❄️ Neve\n",
              "\n⛈️ Trovoadas fortes\n", "\n☔ Chuva intensa\n"]
    monkeypatch.setattr(texto, "LIMITE", 10 ** 6)
    cheio = texto.texto(evs, "completa", avisos)
    principal = _bloco_principal(cheio)
    usada = 0
    for lim in range(len(cheio), 0, -20):
        monkeypatch.setattr(texto, "LIMITE", lim)
        try:
            t = texto.texto(evs, "completa", avisos)
        except ValueError:
            break
        assert len(t) <= lim and principal in t
        compacto = _sem_ipma_completo(t, evs, avisos)
        if compacto:
            usada += 1
            assert compacta in t
            # depois dos valores, dos modelos e das áreas em vigilância dos secundários
            assert t.count("Valores previstos") == 1
            assert t.count("modelos determinísticos que acompanhamos") == 1
            assert not any(b in t for b in SEC_VIG)
        # e antes de tudo o resto: evolução, notas, mecanismo e blocos dos secundários
        if (t.count("na previsão mais recente") < 6 or t.count("Nota:") < 3
                or frases.MECANISMO["vento"] not in t or not all(b in t for b in blocos)):
            assert compacto, lim
    assert usada
    monkeypatch.setattr(texto, "LIMITE", 2200)
    t = texto.texto(evs, "completa", avisos)
    assert compacta in t and all(b in t for b in blocos)
    um = evento("vento", [dia(7)], {"MCN": 0.7}, "laranja")
    aviso = [_aviso("MCN", "Vento", "yellow", "2026-12-07T00:00:00", "2026-12-07T18:00:00")]
    monkeypatch.setattr(texto, "LIMITE", 10 ** 6)
    curto = texto.texto([um], "completa", aviso).replace(
        escolha.frase_ipma(["vento"], [dia(7)], aviso, False),
        "O IPMA tem aviso amarelo de vento em 1 área.")
    monkeypatch.setattr(texto, "LIMITE", len(curto))
    assert texto.texto([um], "completa", aviso) == curto      # o mecanismo fica


def test_impossivel_levanta(monkeypatch):
    ev, of = _3dez()
    monkeypatch.setattr(texto, "LIMITE", 300)
    with pytest.raises(ValueError, match="texto com [0-9]+ caracteres depois de encurtado"):
        texto.texto([ev], "completa", of)
    with pytest.raises(ValueError, match="depois de encurtado"):
        texto.texto([_cancelado(ev)], "cancelamento", of)


def test_madeira():
    ev = _valores(evento("vento", [dia(7)], {"MCN": 0.7}, "laranja"), "Madeira — Costa Norte",
                  80, 100, 125)
    t = texto.texto([ev], "completa", [_aviso("MCN", "Vento", "yellow", "2026-12-07T00:00:00",
                                              "2026-12-07T18:00:00")])
    assert t.split("\n")[0].startswith("💨 Vento forte na Madeira · ")
    assert "na costa norte da Madeira" in t
    assert "• Costa norte da Madeira 70 %" in t
    assert "#Madeira" in t and t.count("#Madeira") == 1
    assert "Madeira —" not in t
    _regras(t)


def test_chuva1h_ensemble():
    ev = _valores(evento("chuva1h", [dia(7)], {"Porto": 0.6}, "laranja"), "Porto", 10, 22, 35)
    t = texto.texto([ev], "completa", [])
    assert "ICON-EU-EPS" in t
    assert "ECMWF" not in t
    assert frases.NOTA["chuva1h"] in t


# ------------------------------------------------------------------------- atualização
def test_atualizacao_diz_o_que_mudou():
    ev, of = _3dez()
    ref = escolha.resumo_situacao([ev], of)
    novo = copy.deepcopy(ev)
    novo["areas"]["GDA"]["p_o"], novo["areas"]["GDA"]["prev_p_o"] = 0.82, 0.64
    t = texto.texto([novo], "atualizacao", of, ref=ref)
    assert t.startswith("Atualização: ")
    assert t.split("\n")[0] == ("Atualização: 🌫️ Nevoeiro persistente no Norte e Centro · "
                                "quinta-feira, 3 de dezembro")
    assert "a probabilidade na Guarda passou de 64 % para 82 %" in t
    assert "• Guarda 82 %" in t
    assert "previsão mais recente" not in t
    _regras(t)


def test_atualizacao_sem_referencia_mantem_o_titulo():
    ev, of = _3dez()
    t = texto.texto([ev], "atualizacao", of)
    assert t.startswith("Atualização: 🌫️ Nevoeiro persistente")
    assert "Na Guarda, a probabilidade subiu de 50 % para 64 % na previsão mais recente." in t


def test_dois_eventos_do_mesmo_fenomeno():
    """Dois eventos de vento na mesma situação: um bloco (o mais grave), todos os dias."""
    a = evento("vento", [dia(3)], {"Porto": 0.7}, "laranja", eid="vento-a")
    b = evento("vento", [dia(5)], {"Faro": 0.9}, "laranja", eid="vento-b")
    t = texto.texto([a, b], "completa", [])
    assert t.split("\n")[0] == ("💨 Vento forte no Sul · de quinta-feira, 3, a sábado, 5 de "
                                "dezembro")
    assert "• Faro 90 %" in t and "• Porto" not in t
    _regras(t)


def test_atualizacao_nivel_e_dias():
    ev = evento("vento", [dia(7)], {"Faro": 0.7}, "laranja")
    ref = escolha.resumo_situacao([ev], [])
    novo = evento("vento", [dia(7), dia(8)], {"Faro": 0.95}, "vermelho")
    novo["areas"][codigo("Faro")]["p_r"] = 0.55
    t = texto.texto([novo], "atualizacao", [], ref=ref)
    assert "a nossa previsão para Faro subiu para o nível vermelho" in t
    assert "o vento forte subiu" not in t
    assert "o período previsto passou a ser de segunda-feira, 7, a terça-feira, 8 de dezembro" in t
    assert "a probabilidade em Faro passou de 70 % para 95 %" in t
    _regras(t)


def test_atualizacao_o_tempo_que_passa_nao_conta():
    """I2: com a referência vista a partir do primeiro dia da run (escolha.recortar), o dia
    que passou não é «o período previsto passou a ser…», o fenómeno que terminou não «saiu»,
    e um número de um dia que passou não «desceu»."""
    v = evento("vento", [dia(7)], {"Faro": 0.8}, "laranja", eid="v")
    c = evento("chuva", [dia(7), dia(8), dia(9)], {"Lisboa": 0.75}, "laranja", eid="c")
    ref = escolha.resumo_situacao([v, c], [])
    c2 = evento("chuva", [dia(8), dia(9)], {"Lisboa": 0.95}, "laranja", eid="c")
    cur = escolha.resumo_situacao([c2], [])
    t = texto.texto([c2], "atualizacao", [], ref=escolha.recortar(ref, dia(8), cur, {"v"}))
    assert "a probabilidade em Lisboa passou de 75 % para 95 %" in t
    assert "período previsto" not in t and "saiu" not in t
    _regras(t)
    # o número publicado era o do dia que passou (pico a 7): a 8, mais baixo, não «desceu»
    c["areas"]["LSB"]["peak_day"] = dia(7)
    ref = escolha.resumo_situacao([c], [])
    c3 = evento("chuva", [dia(8), dia(9)], {"Lisboa": 0.5}, None, eid="c")
    t = texto.texto([c3], "atualizacao", [],
                    ref=escolha.recortar(ref, dia(8), escolha.resumo_situacao([c3], [])))
    assert "desceu" not in t and "75 %" not in t
    assert "a previsão já não confirma o nível laranja para a chuva forte" in t


def test_atualizacao_cinco_pontos():
    ev, of = _3dez()
    ref = escolha.resumo_situacao([ev], of)
    novo = copy.deepcopy(ev)
    novo["areas"]["GDA"]["p_o"] = 0.66
    t = texto.texto([novo], "atualizacao", of, ref=ref)
    assert "Desde a nossa última publicação, a probabilidade na Guarda manteve-se em 66 %." in t
    novo["areas"]["GDA"]["p_o"] = 0.69
    assert "a probabilidade na Guarda passou de 64 % para 69 %" in \
        texto.texto([novo], "atualizacao", of, ref=ref)


def test_atualizacao_area_nova_confirmada():
    ev = evento("vento", [dia(7)], {"Porto": 0.8, "Braga": 0.5}, "laranja")
    ev["areas"][codigo("Braga")].update(status="vigilancia", conf_days=[])
    ref = escolha.resumo_situacao([ev], [])
    novo = evento("vento", [dia(7)], {"Porto": 0.8, "Braga": 0.7}, "laranja")
    t = texto.texto([novo], "atualizacao", [], ref=ref)
    assert "a nossa previsão passou a apontar para o nível laranja em Braga" in t
    assert "confirmado" not in t
    _regras(t)


def test_atualizacao_fenomeno_saiu():
    vento = evento("vento", [dia(7)], {"Porto": 0.8}, "laranja")
    chuva = evento("chuva", [dia(7)], {"Porto": 0.7}, "laranja")
    ref = escolha.resumo_situacao([vento, chuva], [])
    t = texto.texto([vento], "atualizacao", [], ref=ref)
    assert "a chuva forte saiu da previsão" in t
    assert t.split("\n")[0].startswith("Atualização: 💨 Vento forte no Norte · ")
    _regras(t)


def test_atualizacao_fenomeno_entrou():
    vento = evento("vento", [dia(7)], {"Porto": 0.8}, "laranja")
    chuva = evento("chuva", [dia(7)], {"Porto": 0.7}, "laranja")
    ref = escolha.resumo_situacao([vento], [])
    t = texto.texto([vento, chuva], "atualizacao", [], ref=ref)
    assert "A chuva forte entrou na previsão depois da nossa última publicação." in t
    _regras(t)


# ------------------------------------------------------------------------- cancelamento
def test_cancelamento():
    ev, of = _3dez()
    ref = escolha.resumo_situacao([ev], of)
    t = texto.texto([_cancelado(ev)], "cancelamento", of, ref=ref)
    assert t.startswith("A previsão de nevoeiro persistente para quinta-feira, 3 de dezembro, já "
                        "não mostra o nível laranja.")
    assert ("Na Guarda, a probabilidade de o nevoeiro durar 72 horas seguidas desceu de 64 % para "
            "menos de 20 %.") in t
    assert IPMA_3DEZ in t
    assert t.endswith(FECHO + "\n\n#nevoeiro #tempo #meteorologia #Guarda #Bragança #Portugal")
    _regras(t)


def test_cancelamento_varios_dias():
    evs = [_cancelado(e) for e in _temporal()]
    t = texto.texto(evs, "cancelamento", [])
    assert t.startswith("A previsão de vento forte, chuva forte e agitação marítima para os dias "
                        "de segunda-feira, 7, a terça-feira, 8 de dezembro, já não mostra o nível "
                        "laranja.")
    _regras(t)


# ------------------------------------------------------------------------- verificação
def test_verificacao():
    ev, of = _3dez()
    pub = _publicadas([ev], of)
    verif = _verif([ev], ipma="yellow")
    t = texto.texto([ev], "verificacao", [], publicadas=pub, verif=verif, avisos={})
    assert t.split("\n")[0] == ("🌫️ Como correu a previsão de nevoeiro persistente de "
                                "quinta-feira, 3 de dezembro")
    assert "A 3 de dezembro às 8h41 publicámos 64 % para a Guarda." in t
    assert "O IPMA teve aviso amarelo na Guarda, não chegou ao laranja." in t
    assert "O IPMA teve aviso amarelo na Guarda, não chegou ao laranja. A previsão ficou acima do " \
           "que aconteceu." in t
    assert "O nível laranja não chegou" not in t
    assert "fc_p" not in t and "86 %" not in t
    assert "Observado" not in t
    _regras(t)


def test_verificacao_laranja_com_antecedencia_e_observado():
    ev, of = _3dez()
    pub = _publicadas([ev], of)
    verif = _verif([ev], ipma="orange", obs="visibilidade < 1 km durante 14 h (Guarda)")
    avisos = {"GDA|Nevoeiro|orange|2026-12-03T23:00":
              {"area": "GDA", "type": "Nevoeiro", "level": "orange",
               "start": "2026-12-03T23:00:00", "end": "2026-12-04T12:00:00",
               "first_seen": "2026-12-03T22:41", "last_seen": "2026-12-04T11:00"}}
    t = texto.texto([ev], "verificacao", [], publicadas=pub, verif=verif, avisos=avisos)
    assert ("O IPMA chegou ao laranja na Guarda, 14 horas depois da nossa primeira publicação."
            in t)
    assert "A previsão acertou." in t
    assert "Observado: visibilidade < 1 km durante 14 h (Guarda)." in t
    _regras(t)
    sem = texto.texto([ev], "verificacao", [], publicadas=pub, verif=verif, avisos={})
    assert "O IPMA chegou ao laranja na Guarda." in sem


def test_verificacao_vermelho_redacao():
    """C2: o número publicado de um evento vermelho é a probabilidade do nível vermelho, e o
    texto di-lo por extenso."""
    evs, of = _cenarios()["vermelho"]
    pub = _publicadas(evs, of)
    reg = copy.deepcopy(pub[0]["registo"])
    reg["fenomenos"]["vento"]["numero"] = 0.55
    pub.append({"quando": "2026-12-03T20:41:00Z", "registo": reg})
    t = texto.texto(evs, "verificacao", of, publicadas=pub, verif=_verif(evs, ipma="orange"),
                    avisos={})
    assert ("A 3 de dezembro às 8h41 publicámos 40 % de probabilidade do nível vermelho para "
            "Faro; na última publicação, a 3 de dezembro às 20h41, 55 % de probabilidade do nível "
            "vermelho.") in t
    assert "(nível vermelho)" not in t
    _regras(t)


def test_verificacao_sem_dados_levanta():
    ev, of = _3dez()
    pub = _publicadas([ev], of)
    for verif in (None, {}, {"2026-12-04": {"types": {}}}):
        with pytest.raises(ValueError, match="verificação incompleta"):
            texto.texto([ev], "verificacao", [], publicadas=pub, verif=verif, avisos={})
    # um dia com registo mas sem linha para a área quer dizer «sem aviso»
    t = texto.texto([ev], "verificacao", [], publicadas=pub,
                    verif={"2026-12-03": {"types": {}}}, avisos={})
    assert "O IPMA não teve avisos de nevoeiro na Guarda." in t


def test_verificacao_so_cita_completas_e_atualizacoes():
    ev, of = _3dez()
    reg = escolha.resumo_situacao([ev], of)
    baixa = copy.deepcopy(reg)
    baixa["fenomenos"]["nevoeiro"]["numero"] = 0.1
    alta = copy.deepcopy(reg)
    alta["fenomenos"]["nevoeiro"]["numero"] = 0.82
    serie = "forecast-avisos.situacao-20261203"
    pub = [{"id": f"{serie}.2026120300.completa.1", "quando": "2026-12-03T08:41:00Z",
            "registo": reg},
           {"id": f"{serie}.2026120312.atualizacao.2", "quando": "2026-12-03T20:41:00Z",
            "registo": alta},
           {"id": f"{serie}.2026120400.cancelamento.3", "quando": "2026-12-04T08:41:00Z",
            "registo": baixa},
           {"id": f"{serie}.2026120500.verificacao.4", "quando": "2026-12-05T08:41:00Z",
            "registo": baixa}]
    t = texto.texto([ev], "verificacao", [], publicadas=pub, verif=_verif([ev]), avisos={})
    assert ("A 3 de dezembro às 8h41 publicámos 64 % para a Guarda; na última publicação, a 3 de "
            "dezembro às 20h41, 82 %.") in t
    assert "10 %" not in t
    manual = [{"id": "manual-3dez", "quando": "2026-12-03T08:41:00Z", "registo": reg}]
    t = texto.texto([ev], "verificacao", [], publicadas=manual, verif=_verif([ev]), avisos={})
    assert "A 3 de dezembro às 8h41 publicámos 64 % para a Guarda." in t


@pytest.mark.parametrize("numero, ipma, frase", [
    (0.64, "orange", "A previsão acertou."),
    (0.64, None, "O nível laranja não chegou: a previsão ficou acima do que aconteceu."),
    (0.3, "red", "A previsão ficou abaixo do que aconteceu."),
    (0.3, "yellow", "O IPMA teve aviso amarelo na Guarda, não chegou ao laranja. Foi o que a "
                    "probabilidade indicava."),
    (0.3, None, "Não chegou ao laranja, como a probabilidade indicava."),
])
def test_verificacao_quatro_casos(numero, ipma, frase):
    ev, of = _3dez()
    pub = _publicadas([ev], of)
    pub[0]["registo"]["fenomenos"]["nevoeiro"]["numero"] = numero
    t = texto.texto([ev], "verificacao", [], publicadas=pub, verif=_verif([ev], ipma=ipma),
                    avisos={})
    assert frase in t
    assert t.lower().count("não chegou ao laranja") <= 1           # M4: nunca duas seguidas
    if ipma is None:
        assert "O IPMA não teve avisos de nevoeiro na Guarda." in t
    if ipma == "red":
        assert "O IPMA chegou ao vermelho na Guarda." in t
    _regras(t)


def test_verificacao_le_o_arquivo_por_omissao(monkeypatch, tmp_path):
    ev, of = _3dez()
    f = tmp_path / "ipma_warnings.json"
    f.write_text('{"k": {"area": "GDA", "type": "Nevoeiro", "level": "orange", '
                 '"start": "2026-12-03T12:00:00", "end": "2026-12-04T12:00:00", '
                 '"first_seen": "2026-12-03T11:41"}}', encoding="utf-8")
    monkeypatch.setattr(texto.verify, "WARN_FILE", f)
    t = texto.texto([ev], "verificacao", [], publicadas=_publicadas([ev], of),
                    verif=_verif([ev], ipma="orange"))
    assert "O IPMA chegou ao laranja na Guarda, 3 horas depois da nossa primeira publicação." in t


# ------------------------------------------------------------------------- linhas da capa «Como correu»
def test_linhas_verificacao_um_fenomeno():
    ev, of = _3dez()
    pub = _publicadas([ev], of)
    assert texto.linhas_verificacao([ev], pub, _verif([ev], ipma="yellow")) == [
        "Publicámos: Guarda 64 % · 3 dez, 8h41", "IPMA: aviso amarelo"]
    obs = "visibilidade < 1 km durante 14 h (Guarda)"
    # I1: o observado numa linha curta (sem o local, quando fica comprido)
    assert texto.linhas_verificacao([ev], pub, _verif([ev], ipma=None, obs=obs)) == [
        "Publicámos: Guarda 64 % · 3 dez, 8h41", "IPMA: sem aviso",
        "Observado: visibilidade < 1 km durante 14 h"]
    obs = "rajada 131 km/h (Sagres), vento médio 80 km/h (Sagres)"
    assert texto.linhas_verificacao([ev], pub, _verif([ev], obs=obs))[-1] == \
        "Observado: rajada 131 km/h (Sagres)"
    assert texto.linhas_verificacao([ev], pub, _verif([ev], ipma="red"))[1] == \
        "IPMA: aviso vermelho"


def test_linhas_verificacao_ultima_publicacao():
    """M2: as linhas da capa citam a última publicação, a mesma do veredicto do texto."""
    ev, of = _3dez()
    reg = escolha.resumo_situacao([ev], of)
    alta = copy.deepcopy(reg)
    alta["fenomenos"]["nevoeiro"]["numero"] = 0.82
    pub = [{"id": "forecast-avisos.situacao-20261203.2026120312.atualizacao.2",
            "quando": "2026-12-03T20:41:00Z", "registo": alta},
           {"id": "forecast-avisos.situacao-20261203.2026120300.completa.1",
            "quando": "2026-12-03T09:00:00Z", "registo": reg},
           {"id": "forecast-avisos.situacao-20261203.2026120300.cancelamento.3",
            "quando": "2026-12-02T09:00:00Z", "registo": alta}]       # não conta
    assert texto.linhas_verificacao([ev], pub, _verif([ev]))[0] == \
        "Publicámos: Guarda 82 % · 3 dez, 20h41"


def test_linhas_verificacao_varios_fenomenos():
    evs = _temporal()
    pub = _publicadas(evs, [])
    verif = _verif(evs, ipma="orange")
    for d in verif.values():
        d["types"]["Agitação Marítima"]["rows"][codigo("Porto")]["ipma"] = None
    assert texto.linhas_verificacao(evs, pub, verif) == [
        "Vento forte: 90 % → IPMA laranja", "Chuva forte: 70 % → IPMA laranja",
        "Agitação marítima: 50 % → IPMA sem aviso"]
    evs, of = _cenarios()["enorme"]
    linhas = texto.linhas_verificacao(evs, _publicadas(evs, of), _verif(evs, ipma="yellow"))
    assert len(linhas) == 4 and all(x.endswith(" → IPMA amarelo") for x in linhas)
    assert linhas[0] == "Vento forte: 45 % (nível vermelho) → IPMA amarelo"


def test_linhas_verificacao_sem_dados_levanta():
    ev, of = _3dez()
    with pytest.raises(ValueError, match="verificação incompleta"):
        texto.linhas_verificacao([ev], _publicadas([ev], of), {})


# ------------------------------------------------------------------------- regras
@pytest.mark.parametrize("nome", ["3dez", "temporal", "vermelho", "madeira", "chuva1h", "frio",
                                  "grande", "enorme"])
@pytest.mark.parametrize("forma", ["completa", "atualizacao", "cancelamento", "verificacao"])
def test_regras(nome, forma):
    evs, of = _cenarios()[nome]
    ref = escolha.resumo_situacao(evs, of)
    if forma == "atualizacao":
        evs = copy.deepcopy(evs)
        for e in evs:
            for a in e["areas"].values():
                a["p_o"] = min(1.0, a["p_o"] + 0.17)
    if forma == "cancelamento":
        evs = [_cancelado(e) for e in evs]
    kw = {}
    if forma == "verificacao":
        kw = {"publicadas": _publicadas(evs, of), "verif": _verif(evs, ipma="orange",
                                                                  obs="rajada 101 km/h (Porto)"),
              "avisos": {}}
    t = texto.texto(evs, forma, of, ref=ref, **kw)
    _regras(t)
    assert t.count(FECHO) == 1


def test_forma_desconhecida():
    ev, of = _3dez()
    with pytest.raises(ValueError):
        texto.texto([ev], "outra", of)


def test_validador_do_publicador(monkeypatch):
    """Os textos passam também nas regras do próprio publicador, quando ele está instalado."""
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path.home() / "Projetos" / "Isoline" / "publicador"))
    proposta = pytest.importorskip("publicador.proposta")
    assert proposta.FECHO_PREVISAO == texto.FECHO
    for nome, (evs, of) in _cenarios().items():
        ref = escolha.resumo_situacao(evs, of)
        for forma in texto.FORMAS:
            kw = {}
            if forma == "verificacao":
                kw = {"publicadas": _publicadas(evs, of), "verif": _verif(evs, ipma="red"),
                      "avisos": {}}
            e2 = [_cancelado(e) for e in evs] if forma == "cancelamento" else evs
            t = texto.texto(e2, forma, of, ref=ref, **kw)
            assert proposta.validar_texto(t, "previsao") is None, (nome, forma)


def test_observado_com_virgula_na_estacao():
    """A estação com «, » no nome não parte o valor observado da capa (só depois de «)»)."""
    obs = "rajada 131 km/h (Madeira, Funchal), rajada 120 km/h (Lisboa, Relógio)"
    assert texto._observado_curto([{"obs": obs}]) == "rajada 131 km/h (Madeira, Funchal)"
    assert texto._observado_curto([{"obs": "rajada 90 km/h (Cabo Carvoeiro); x"}]) == \
        "rajada 90 km/h (Cabo Carvoeiro)"


def test_verificacao_sem_repeticao():
    """3 dez: o aviso amarelo já disse «não chegou ao laranja»: o veredicto não o repete."""
    ev, of = _3dez()
    t = texto.texto([ev], "verificacao", [], publicadas=_publicadas([ev], of),
                    verif=_verif([ev], ipma="yellow"), avisos={})
    assert t.lower().count("não chegou ao laranja") == 1
    assert "não chegou ao laranja. A previsão ficou acima do que aconteceu." in t
    assert "O nível laranja não chegou" not in t
    t = texto.texto([ev], "verificacao", [], publicadas=_publicadas([ev], of),
                    verif=_verif([ev], ipma=None), avisos={})
    assert "O nível laranja não chegou: a previsão ficou acima do que aconteceu." in t


@pytest.mark.parametrize("registo", [["x"], "x", 3, None])
def test_verificacao_ignora_registo_invalido(registo):
    ev, of = _3dez()
    pub = [{"id": "manual-x", "quando": "2026-12-03T07:00:00Z", "registo": registo}]
    pub += _publicadas([ev], of)
    assert len(texto._entradas(pub)) == 1
    t = texto.texto([ev], "verificacao", [], publicadas=pub, verif=_verif([ev]), avisos={})
    assert "publicámos 64 % para a Guarda" in t
    assert texto._entradas(pub[:1]) == []


def test_obs_text_nao_mexe_no_nome():
    """A vírgula decimal só nos números, nunca no nome da estação («S. Miguel»)."""
    from app.alerts import verify
    assert verify.obs_text("Tempo Quente", {"tmax": [38.5, "S. Miguel"]}) == \
        "máxima horária 38,5 °C (S. Miguel)"
    assert verify.obs_text("Tempo Frio", {"tmin": [-1.2, "Sra. Monte"]}) == \
        "mínima horária -1,2 °C (Sra. Monte)"
    assert verify.obs_text("Tempo Quente", {"tmax": [38.5, "Guarda"]}) == \
        "máxima horária 38,5 °C (Guarda)"
