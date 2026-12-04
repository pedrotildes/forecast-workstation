"""Resumo, fenómeno principal e mudanças (alerts/social/escolha.py) e as tabelas frases.py."""
import pytest

from alerts_social_helpers import codigo, dia, evento, fixture
from app.alerts import areas, criteria
from app.alerts.social import escolha, frases

CURTA_3DEZ = ("IPMA: aviso amarelo de nevoeiro em Bragança e na Guarda até sexta-feira às "
              "12h.")


def _aviso(area, tipo="Nevoeiro", nivel="yellow", inicio="2026-12-03T07:26:00",
           fim="2026-12-04T12:00:00"):
    return {"area": area, "type": tipo, "level": nivel, "start": inicio, "end": fim, "text": ""}


def _resumo(phen="nevoeiro", numero=0.64, nivel="vigilancia", conf=(), dias=("2026-12-03",),
            area="GDA", ipma="", eid=None):
    return {"evento": eid or phen, "fenomeno": phen, "area": area, "numero": numero,
            "cor": "vermelho" if nivel == "vermelho" else "laranja", "nivel": nivel,
            "conf": list(conf), "dias": list(dias), "ipma": ipma}


def _sit(*rs):
    return {"principal": rs[0]["fenomeno"], "fenomenos": {r["fenomeno"]: r for r in rs}}


# ------------------------------------------------------------------------- resumo
def test_resumo_3dez():
    f = fixture()
    r = escolha.resumo_fenomeno(f["evento"], f["ipma_active"])
    assert r["area"] == "GDA"
    assert r["numero"] == 0.64
    assert r["cor"] == "laranja"
    assert r["nivel"] == "vigilancia"
    assert r["conf"] == []
    assert r["ipma"] == CURTA_3DEZ
    assert r["evento"] == "nevoeiro-20261201" and r["fenomeno"] == "nevoeiro"
    assert r["dias"] == ["2026-12-03"]


def test_area_confirmada_ganha_a_vigilancia():
    ev = evento("vento", [dia(7)], {"Guarda": 0.9, "Viseu": 0.6}, "laranja")
    ev["areas"][codigo("Guarda")]["status"] = "vigilancia"
    ev["areas"][codigo("Guarda")]["conf_days"] = []
    r = escolha.resumo_fenomeno(ev, [])
    assert r["area"] == codigo("Viseu")
    assert r["numero"] == 0.6
    assert r["conf"] == [codigo("Viseu")]
    assert r["nivel"] == "laranja" and r["cor"] == "laranja"


def test_vermelho_usa_p_r():
    ev = evento("vento", [dia(7)], {"Guarda": 0.9, "Viseu": 0.8}, "vermelho")
    ev["areas"][codigo("Guarda")]["p_r"] = 0.31
    ev["areas"][codigo("Viseu")]["p_r"] = 0.5
    r = escolha.resumo_fenomeno(ev, [])
    assert r["numero"] == 0.5
    assert r["area"] == codigo("Viseu")
    assert r["cor"] == "vermelho" and r["nivel"] == "vermelho"
    assert isinstance(r["numero"], float)


def test_numero_arredondado():
    ev = evento("vento", [dia(7)], {"Guarda": 0.123456}, "laranja")
    assert escolha.resumo_fenomeno(ev, [])["numero"] == 0.12


def test_cancelado_sem_numero():
    """M1: um evento cancelado já não tem número na run mais recente (ficou abaixo do que a
    previsão mostra): o resumo da run mais recente não repete o último número confirmado."""
    ev = evento("vento", [dia(7)], {"Guarda": 0.9}, "laranja", status="cancelado")
    outro = evento("chuva", [dia(7)], {"Guarda": 0.5}, "laranja", status="terminado")
    s = escolha.resumo_situacao([outro, ev], [])
    u = escolha.na_ultima_run(s, [outro, ev])
    assert u["fenomenos"]["vento"]["numero"] is None
    assert u["fenomenos"]["vento"]["area"] == codigo("Guarda")
    assert u["fenomenos"]["chuva"]["numero"] == 0.5          # terminado: o último número vale
    assert list(u["fenomenos"]) == ["vento", "chuva"] and u["principal"] == "vento"
    assert s["fenomenos"]["vento"]["numero"] == 0.9          # sem mexer no original


# ------------------------------------------------------------------------- principal
def test_principal_e_o_mais_grave():
    evs = [evento("vento", [dia(7)], {"Guarda": 0.70}, "laranja"),
           evento("chuva", [dia(7)], {"Guarda": 0.85}, "laranja"),
           evento("mar", [dia(7)], {"Faro": 0.90}, None,
                  status="vigilancia")]
    s = escolha.resumo_situacao(evs, [])
    assert s["principal"] == "chuva"
    assert set(s["fenomenos"]) == {"vento", "chuva", "mar"}
    assert s["fenomenos"]["mar"]["nivel"] == "vigilancia"


def test_nivel_antes_do_numero():
    evs = [evento("vento", [dia(7)], {"Guarda": 0.5}, "vermelho"),
           evento("chuva", [dia(7)], {"Guarda": 0.99}, "laranja")]
    evs[0]["areas"][codigo("Guarda")]["p_r"] = 0.4
    assert escolha.resumo_situacao(evs, [])["principal"] == "vento"


def test_ordem():
    a = _resumo("vento", 0.7, "laranja")
    b = _resumo("chuva", 0.85, "laranja")
    c = _resumo("mar", 0.95, "vigilancia")
    d = _resumo("neve", 0.3, "vermelho")
    assert [r["fenomeno"] for r in escolha.ordem([a, b, c, d])] == ["neve", "chuva", "vento", "mar"]


# ------------------------------------------------------------------------- mudanças
def test_mudancas_15():
    ref = _sit(_resumo(numero=0.64))
    assert escolha.mudancas(ref, _sit(_resumo(numero=0.78)), 0.15) == []
    m = escolha.mudancas(ref, _sit(_resumo(numero=0.80)), 0.15)
    assert [(p, t) for p, t, _ in m] == [("nevoeiro", "numero")]
    assert m[0][2] == 0.80
    # também a descer
    assert escolha.mudancas(_sit(_resumo(numero=0.8)), _sit(_resumo(numero=0.64)), 0.15)


def test_mudancas_renovacao():
    ref = _sit(_resumo(numero=0.64, ipma="a"))
    m = escolha.mudancas(ref, _sit(_resumo(numero=0.69, ipma="a")), 0.05)
    assert [t for _, t, _ in m] == ["numero"]
    assert escolha.mudancas(ref, _sit(_resumo(numero=0.67, ipma="a")), 0.05) == []
    m = escolha.mudancas(ref, _sit(_resumo(numero=0.64, ipma="b")), 0.05)
    assert [(p, t, v) for p, t, v in m] == [("nevoeiro", "ipma", "b")]
    assert escolha.mudancas(ref, _sit(_resumo(numero=0.64, ipma="b")), 0.15) == []
    m = escolha.mudancas(ref, _sit(_resumo(numero=0.64, area="VIS", ipma="a")), 0.05)
    assert [(p, t, v) for p, t, v in m] == [("nevoeiro", "area", "VIS")]
    assert escolha.mudancas(ref, _sit(_resumo(numero=0.64, area="VIS", ipma="a")), 0.15) == []


def test_mudancas_nivel_areas_dias():
    ref = _sit(_resumo("vento", 0.7, "laranja", conf=["GDA"], dias=["2026-12-07"]))
    cur = _sit(_resumo("vento", 0.7, "vermelho", conf=["GDA", "VIS"], dias=["2026-12-07", "2026-12-08"]))
    m = escolha.mudancas(ref, cur, 0.15)
    assert m == [("vento", "nivel", "vermelho"), ("vento", "areas", ["GDA", "VIS"]),
                 ("vento", "dias", ["2026-12-07", "2026-12-08"])]


def test_mudancas_entrou_saiu():
    ref = _sit(_resumo("vento", 0.7, "laranja"))
    cur = _sit(_resumo("vento", 0.7, "laranja"), _resumo("chuva", 0.8, "laranja"))
    m = escolha.mudancas(ref, cur, 0.15)
    assert [(p, t) for p, t, _ in m] == [("chuva", "entrou")]
    m = escolha.mudancas(cur, ref, 0.15)
    assert [(p, t) for p, t, _ in m] == [("chuva", "saiu")]
    assert escolha.mudancas(ref, ref, 0.05) == []


def test_mudancas_areas_como_conjunto():
    """I3: as mesmas áreas confirmadas por outra ordem não são uma mudança."""
    ref = _sit(_resumo("vento", 0.7, "laranja", conf=["GDA", "VIS"]))
    cur = _sit(_resumo("vento", 0.7, "laranja", conf=["VIS", "GDA"]))
    assert escolha.mudancas(ref, cur, 0.15) == []
    assert escolha.mudancas(ref, cur, 0.05) == []
    m = escolha.mudancas(ref, _sit(_resumo("vento", 0.7, "laranja", conf=["VIS"])), 0.15)
    assert [(p, t) for p, t, _ in m] == [("vento", "areas")]


def test_resumo_conf_ordenadas():
    """I3: o registo guarda as áreas confirmadas por uma ordem fixa (a das áreas)."""
    a = evento("vento", [dia(7)], {"Viseu": 0.71, "Guarda": 0.69, "Porto": 0.8}, "laranja")
    b = evento("vento", [dia(7)], {"Guarda": 0.69, "Porto": 0.8, "Viseu": 0.71}, "laranja")
    ra, rb = escolha.resumo_fenomeno(a, []), escolha.resumo_fenomeno(b, [])
    assert ra["conf"] == rb["conf"] == ["PTO", "VIS", "GDA"]


def test_dois_eventos_do_mesmo_fenomeno_fica_o_mais_grave():
    """I4: com dois eventos do mesmo fenómeno, o resumo (capa, registo) é o do mais grave, como
    no texto, seja qual for a ordem dos eventos."""
    a = evento("vento", [dia(3)], {"Porto": 0.3}, "laranja", eid="vento-a")
    b = evento("vento", [dia(5)], {"Faro": 0.85}, "laranja", eid="vento-b")
    for evs in ([a, b], [b, a]):
        r = escolha.resumo_situacao(evs, [])["fenomenos"]["vento"]
        assert (r["evento"], r["area"], r["numero"]) == ("vento-b", "FAR", 0.85)
    v = evento("vento", [dia(5)], {"Porto": 0.9}, "vermelho", eid="vento-v")
    v["areas"]["PTO"]["p_r"] = 0.2
    for evs in ([v, b], [b, v]):
        assert escolha.resumo_situacao(evs, [])["fenomenos"]["vento"]["evento"] == "vento-v"


def _dois_dias():
    """Vento a 7 e 8 dez: Faro confirmado só a 7 (pico a 7), Lisboa confirmada a 8."""
    ev = evento("vento", [dia(7), dia(8)], {"Faro": 0.8, "Lisboa": 0.7}, "laranja", eid="v")
    ev["areas"]["FAR"].update(days=[dia(7)], conf_days=[dia(7)], peak_day=dia(7))
    ev["areas"]["LSB"].update(days=[dia(8)], conf_days=[dia(8)], peak_day=dia(8))
    return ev


def test_resumo_guarda_pico_e_dias_das_confirmadas():
    """I2: o registo diz em que dia está o número (``pico``) e os dias de cada área confirmada,
    para se poder comparar só o que ainda vem."""
    r = escolha.resumo_fenomeno(_dois_dias(), [])
    assert r["area"] == "FAR" and r["pico"] == dia(7)
    assert r["confirmadas"] == {"LSB": {"nivel": "laranja", "dias": [dia(8)]},
                                "FAR": {"nivel": "laranja", "dias": [dia(7)]}}


def test_recortar_o_tempo_que_passa():
    """I2: visto a partir de 8 dez, o dia 7 já passou: sai dos dias, Faro (só a 7) sai das
    confirmadas e o número publicado (o de Faro, a 7) passa a ser só um teto."""
    ref = escolha.resumo_situacao([_dois_dias()], [])
    r = escolha.recortar(ref, dia(8))["fenomenos"]["vento"]
    assert r["dias"] == [dia(8)] and r["conf"] == ["LSB"] and r["nivel"] == "laranja"
    assert r["teto"] is True and r["numero"] == 0.8
    hoje = escolha.recortar(ref, dia(7))["fenomenos"]["vento"]
    assert hoje["dias"] == [dia(7), dia(8)] and not hoje.get("teto")
    # o que fica igual não é mudança; uma descida abaixo do teto também não
    cur = escolha.resumo_situacao([evento("vento", [dia(8)], {"Lisboa": 0.6}, "laranja")], [])
    assert escolha.mudancas(escolha.recortar(ref, dia(8), cur),
                            escolha.recortar(cur, dia(8)), 0.15) == []
    # uma subida acima do teto é
    cur = escolha.resumo_situacao([evento("vento", [dia(8)], {"Lisboa": 0.97}, "laranja")], [])
    m = escolha.mudancas(escolha.recortar(ref, dia(8), cur), escolha.recortar(cur, dia(8)), 0.15)
    assert [(p, t) for p, t, _ in m] == [("vento", "numero")]


def test_recortar_fenomeno_que_acabou():
    """I2: um fenómeno cujo evento terminou, ou cujos dias passaram todos, não «saiu»."""
    v = evento("vento", [dia(7)], {"Faro": 0.8}, "laranja", eid="v")
    c = evento("chuva", [dia(7), dia(8)], {"Lisboa": 0.75}, "laranja", eid="c")
    ref = escolha.resumo_situacao([v, c], [])
    cur = escolha.resumo_situacao([evento("chuva", [dia(8)], {"Lisboa": 0.75}, "laranja",
                                          eid="c")], [])
    assert set(escolha.recortar(ref, dia(8), cur)["fenomenos"]) == {"chuva"}
    assert set(escolha.recortar(ref, dia(7), cur, {"v"})["fenomenos"]) == {"chuva"}
    # cancelado (ainda com dias por vir): saiu mesmo
    assert set(escolha.recortar(ref, dia(7), cur)["fenomenos"]) == {"vento", "chuva"}
    m = escolha.mudancas(escolha.recortar(ref, dia(7), cur), escolha.recortar(cur, dia(7)), 0.15)
    assert ("vento", "saiu") in [(p, t) for p, t, _ in m]
    # um registo antigo, sem pico nem confirmadas: só os dias se recortam
    velho = {"principal": "chuva", "fenomenos": {"chuva": {
        "evento": "c", "area": "LSB", "numero": 0.75, "nivel": "laranja", "cor": "laranja",
        "conf": ["LSB"], "dias": [dia(7), dia(8)]}}}
    r = escolha.recortar(velho, dia(8))["fenomenos"]["chuva"]
    assert r["dias"] == [dia(8)] and r["conf"] == ["LSB"] and not r.get("teto")


# ------------------------------------------------------------------------- frase do IPMA
def test_frase_ipma_3dez():
    f = fixture()
    longa = escolha.frase_ipma(["nevoeiro"], ["2026-12-03"], f["ipma_active"], False)
    assert longa == ("O IPMA tem aviso amarelo de nevoeiro em Bragança e na Guarda até "
                     "sexta-feira às 12h.")
    assert escolha.frase_ipma(["nevoeiro"], ["2026-12-03"], f["ipma_active"], True) == CURTA_3DEZ


def test_frase_ipma_sem_avisos():
    assert escolha.frase_ipma(["nevoeiro"], ["2026-12-03"], [], False) == \
        "O IPMA ainda não tem avisos de nevoeiro para estes dias."
    assert escolha.frase_ipma(["nevoeiro"], ["2026-12-03"], [], True) == \
        "IPMA: ainda sem avisos de nevoeiro para estes dias."
    assert escolha.frase_ipma(["vento", "chuva"], ["2026-12-03"], [], False) == \
        "O IPMA ainda não tem avisos para estes fenómenos e dias."
    assert escolha.frase_ipma(["vento", "chuva"], ["2026-12-03"], [], True) == \
        "IPMA: ainda sem avisos para estes fenómenos e dias."
    assert escolha.frase_ipma(["mar"], ["2026-12-03"], [], True) == \
        "IPMA: ainda sem avisos de agitação marítima para estes dias."


def test_frase_ipma_filtra_tipo_e_dias():
    of = [_aviso("GDA", tipo="Vento"),                                   # outro tipo
          _aviso("BGC", inicio="2026-12-01T00:00:00", fim="2026-12-02T12:00:00"),  # antes
          _aviso("VRL", inicio="2026-12-05T00:00:00", fim="2026-12-06T12:00:00")]  # depois
    assert escolha.frase_ipma(["nevoeiro"], ["2026-12-03"], of, True) == \
        "IPMA: ainda sem avisos de nevoeiro para estes dias."


def test_frase_ipma_grupos_niveis_e_horas():
    of = [_aviso("BGC"), _aviso("GDA"),
          _aviso("VRL", nivel="orange", fim="2026-12-05T18:30:00"),
          _aviso("PTO", nivel="orange", fim="2026-12-05T18:30:00"),
          _aviso("VIS", nivel="orange", fim="2026-12-06T09:00:00")]
    s = escolha.frase_ipma(["nevoeiro"], ["2026-12-03", "2026-12-04"], of, False)
    assert s == ("O IPMA tem aviso laranja de nevoeiro no Porto e em Vila Real até sábado às "
                 "18h30; aviso laranja de nevoeiro em Viseu até domingo às 9h; aviso amarelo de "
                 "nevoeiro em Bragança e na Guarda até sexta-feira às 12h.")
    assert "no Porto e em Vila Real até sábado às 18h30" in s
    assert "em Bragança e na Guarda até sexta-feira às 12h" in s
    assert s.endswith(".")


def test_frase_ipma_tres_areas():
    """M4: com três ou mais distritos, «nos distritos de A, B e C» em vez de repetir a
    preposição; com dois, como antes."""
    of = [_aviso("BGC"), _aviso("GDA"), _aviso("VRL")]
    s = escolha.frase_ipma(["nevoeiro"], ["2026-12-03"], of, True)
    assert s == ("IPMA: aviso amarelo de nevoeiro nos distritos de Vila Real, Bragança e Guarda "
                 "até sexta-feira às 12h.")
    assert "em Bragança e na Guarda" in escolha.frase_ipma(["nevoeiro"], ["2026-12-03"], of[:2],
                                                            True)
    of = [_aviso(c, tipo="Vento") for c in ("VCT", "BRG", "PTO", "AVR", "MCN")]
    s = escolha.frase_ipma(["vento"], ["2026-12-03"], of, False)
    assert s == ("O IPMA tem aviso amarelo de vento nos distritos de Viana do Castelo, Braga, "
                 "Porto e Aveiro e na costa norte da Madeira até sexta-feira às 12h.")


def test_frase_ipma_fim_a_meia_noite():
    """M4: um aviso que acaba às 0h acaba no fim do dia anterior."""
    of = [_aviso("GDA", fim="2026-12-08T00:00:00")]
    s = escolha.frase_ipma(["nevoeiro"], ["2026-12-07"], of, False)
    assert s == "O IPMA tem aviso amarelo de nevoeiro na Guarda até ao fim de segunda-feira."
    assert "às 0h" not in s


# ------------------------------------------------------------------------- tabelas
def test_areas_todas_na_tabela():
    for a in areas.areas():
        assert a.code in frases.AREA, a.code
        lista, em, de, hashtag = frases.AREA[a.code]
        assert lista and em and de and hashtag.startswith("#")


def test_area_formas():
    A = frases.AREA
    assert A["GDA"] == ("Guarda", "na Guarda", "do distrito da Guarda", "#Guarda")
    assert A["PTO"][1:3] == ("no Porto", "do distrito do Porto")
    assert A["BGC"] == ("Bragança", "em Bragança", "do distrito de Bragança", "#Bragança")
    assert A["VRL"][3] == "#VilaReal" and A["VCT"][3] == "#VianadoCastelo"
    assert A["CBO"][3] == "#CasteloBranco"
    assert A["MCN"] == ("Costa norte da Madeira", "na costa norte da Madeira",
                        "da costa norte da Madeira", "#Madeira")
    assert A["MCS"][1:3] == ("na costa sul da Madeira", "da costa sul da Madeira")
    assert A["MRM"][1:3] == ("nas zonas montanhosas da Madeira", "das zonas montanhosas da Madeira")
    assert A["MPS"] == ("Porto Santo", "no Porto Santo", "do Porto Santo", "#PortoSanto")
    assert A["AOC"] == ("Grupo ocidental dos Açores", "no grupo ocidental dos Açores",
                        "do grupo ocidental dos Açores", "#Açores")
    assert A["ACE"][1] == "no grupo central dos Açores"
    assert A["AOR"][2] == "do grupo oriental dos Açores"


def test_tabelas_por_fenomeno():
    for t in (frases.NOME, frases.NOME_CURTO, frases.ICONE, frases.MECANISMO, frases.CRITERIO,
              frases.TITULO_PROB, frases.HASHTAGS):
        assert set(t) == set(criteria.PHENOMENA)
    assert set(frases.NOTA) == {"nevoeiro", "trovoada", "chuva1h", "neve"}
    for p, v in criteria.PHENOMENA.items():
        assert frases.ICONE[p] == v["icon"]
    assert frases.NOME["chuva1h"] == "Chuva intensa" and frases.NOME["trovoada"] == "Trovoadas fortes"
    assert frases.MECANISMO["nevoeiro"] == (
        "O nevoeiro persistente mantém-se nos vales quando há ar húmido junto ao solo e vento "
        "fraco, normalmente com um anticiclone por perto.")
    assert frases.CRITERIO["nevoeiro"] == "o nevoeiro durar 72 horas seguidas"
    assert frases.TITULO_PROB["nevoeiro"] == "Probabilidade de nevoeiro durante 72 h seguidas"
    assert frases.NOTA["nevoeiro"] == (
        "Nota: os modelos não veem os vales onde o nevoeiro se forma. O que se conta são os dias "
        "seguidos com as condições que o mantêm: ar saturado de madrugada, tarde húmida e vento "
        "fraco.")
    assert frases.HASHTAGS["nevoeiro"] == ["#nevoeiro"]
    assert frases.SUBTITULO_SINOPTICO["clouds"] == "Nebulosidade e pressão ao nível do mar (ECMWF IFS)"
    assert set(frases.SUBTITULO_SINOPTICO) == {"sfc_precip", "cape", "t850", "clouds", "ondas"}


def test_criterio_vermelho():
    """C2: o critério do nível vermelho por extenso, com os limiares de criteria.py."""
    V = frases.CRITERIO_VERMELHO
    assert set(V) == set(criteria.PHENOMENA)
    assert V["vento"] == "haver rajadas de mais de 130 km/h"
    assert criteria.GUST["vermelho"] == criteria.GUST_AZORES["vermelho"] == 130.5
    assert V["chuva"] == "chover mais de 60 mm em 6 horas" and criteria.RAIN6["vermelho"] == 60.5
    assert V["chuva1h"] == "chover mais de 40 mm numa hora" and criteria.RAIN1["vermelho"] == 40.5
    assert V["mar"] == "as ondas chegarem aos 7 metros ou mais (9 metros nos Açores)"
    assert (criteria.WAVES["vermelho"], criteria.WAVES_AZORES["vermelho"]) == (7.0, 9.0)
    assert V["neve"].startswith("a neve acumulada em 24 horas passar de 15 cm abaixo dos 1000 m")
    assert criteria.SNOW_BANDS[0][2]["vermelho"] == 15.5
    assert V["nevoeiro"] == "o nevoeiro durar 96 horas seguidas" and criteria.FOG["vermelho"] == 96
    for p in V:
        assert V[p] != frases.CRITERIO[p]


def test_textos_proprios_sem_aviso_nem_alerta():
    import re
    textos = []
    for t in (frases.MECANISMO, frases.CRITERIO, frases.CRITERIO_VERMELHO, frases.TITULO_PROB,
              frases.NOTA):
        textos += list(t.values())
    textos += list(frases.SUBTITULO_SINOPTICO.values())
    for s in textos:
        assert not re.search(r"\b(aviso|alerta)", s, re.I), s
    for h in frases.HASHTAGS.values():
        assert 1 <= len(h) <= 3 and all(x == x.lower() and x.startswith("#") for x in h)
