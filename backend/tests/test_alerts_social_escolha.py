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
    of = [_aviso("BGC"), _aviso("GDA"), _aviso("VRL")]
    s = escolha.frase_ipma(["nevoeiro"], ["2026-12-03"], of, True)
    assert s == "IPMA: aviso amarelo de nevoeiro em Vila Real, em Bragança e na Guarda até sexta-feira às 12h."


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
    for t in (frases.NOME, frases.ICONE, frases.MECANISMO, frases.CRITERIO, frases.TITULO_PROB,
              frases.HASHTAGS):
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
    assert set(frases.SUBTITULO_SINOPTICO) == {"sfc_precip", "cape", "t850", "clouds"}


def test_textos_proprios_sem_aviso_nem_alerta():
    import re
    textos = []
    for t in (frases.MECANISMO, frases.CRITERIO, frases.TITULO_PROB, frases.NOTA):
        textos += list(t.values())
    textos += list(frases.SUBTITULO_SINOPTICO.values())
    for s in textos:
        assert not re.search(r"\b(aviso|alerta)", s, re.I), s
    for h in frases.HASHTAGS.values():
        assert 1 <= len(h) <= 3 and all(x == x.lower() and x.startswith("#") for x in h)
