"""Figuras para as redes e ficha da proposta (figures.trend(social=True), alerts/social/ficha.py)."""
import asyncio
import copy
import datetime as dt
import json
import re
import sys
from pathlib import Path

import pytest
from PIL import Image

from alerts_social_helpers import codigo, dia, evento, fixture
from app.alerts import criteria, figures
from app.alerts.social import escolha, frases, texto
from app.alerts.social import ficha as F

UTC = dt.timezone.utc
AGORA = dt.datetime(2026, 12, 3, 8, 30, tzinfo=UTC)
LEGENDA_3DEZ = ("de probabilidade de o nevoeiro durar 72 horas seguidas no distrito da Guarda, "
                "o nível laranja dos critérios do IPMA.")


# ------------------------------------------------------------------------- apoio
def _png(path: Path, tamanho=(60, 40)) -> Path:
    Image.new("RGB", tamanho, "white").save(path, "PNG")
    return path


def _figs(tmp_path, evs, com_tendencia=True, com_sinoptico=True) -> dict:
    figs = {}
    for e in evs:
        figs[f"prob_{e['phen']}"] = _png(tmp_path / f"prob_{e['phen']}_x.png")
    if com_tendencia:
        figs["tendencia"] = _png(tmp_path / "tendencia_x.png", (80, 72))
    if com_sinoptico:
        figs["sinoptico"] = _png(tmp_path / "sinoptico_x.png", (80, 60))
    return figs


def _3dez(tmp_path, forma="completa", **kw):
    f = fixture()
    ev, oficiais = f["evento"], f["ipma_active"]
    resumo = escolha.resumo_situacao([ev], oficiais)
    figs = kw.pop("figs", None)
    if figs is None:
        figs = _figs(tmp_path, [ev])
    txt = texto.texto([ev], "completa", oficiais)
    proposta, ficheiros = F.ficha([ev], forma, oficiais, figs, txt, resumo, AGORA, **kw)
    return proposta, ficheiros, ev, oficiais, resumo


def _escrever(pasta: Path, proposta: dict, ficheiros: dict) -> Path:
    import shutil
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, origem in ficheiros.items():
        shutil.copyfile(origem, pasta / nome)
    (pasta / "proposta.json").write_text(json.dumps(proposta, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    return pasta


def _validar(pasta):
    sys.path.insert(0, "/Users/pedrotildes/Projetos/Isoline/publicador")
    proposta = pytest.importorskip("publicador.proposta")
    return proposta.validar(pasta)


# ------------------------------------------------------------------------- trend social
def _runs(tmp_path, monkeypatch, ev):
    for run, p in (("2026120200", 0.5), ("2026120300", 0.64)):
        d = tmp_path / "runs" / run
        d.mkdir(parents=True)
        sig = {"signals": {ev["phen"]: {ev["days"][0]: {
            c: {"p_o": p, "p_r": 0.0} for c in ev["areas"]}}}}
        (d / "signals.json").write_text(json.dumps(sig))
    monkeypatch.setattr(figures, "RUNS_DIR", tmp_path / "runs")


def _tamanho(png: bytes) -> tuple[int, int]:
    return figures._png_size(png)


def test_trend_social_tamanho(tmp_path, monkeypatch):
    ev = fixture()["evento"]
    _runs(tmp_path, monkeypatch, ev)
    l, a = _tamanho(figures.trend(ev, social=True))
    assert 1070 <= l <= 1090 and 900 <= a <= 1100
    assert _tamanho(figures.trend(ev)) == (1150, 420)
    assert _tamanho(figures.trend(ev, social=False)) == (1150, 420)


def _tendencia(tmp_path, monkeypatch, social):
    """A figura (matplotlib) da tendência de um vento vermelho em seis distritos."""
    nomes = ["Porto", "Braga", "Viana do Castelo", "Aveiro", "Coimbra", "Leiria"]
    ev = evento("vento", [dia(7)], {n: 0.9 - 0.05 * i for i, n in enumerate(nomes)}, "vermelho")
    ev["last_run"] = "2026-12-06T12:00:00"
    for run, k in (("2026120600", 0.8), ("2026120612", 1.0)):
        d = tmp_path / "runs" / run
        d.mkdir(parents=True)
        sig = {"signals": {"vento": {dia(7): {c: {"p_o": k * a["p_o"], "p_r": k * 0.3}
                                                for c, a in ev["areas"].items()}}}}
        (d / "signals.json").write_text(json.dumps(sig))
    monkeypatch.setattr(figures, "RUNS_DIR", tmp_path / "runs")
    figs, real = [], figures._fig_png
    monkeypatch.setattr(figures, "_fig_png", lambda fig: figs.append(fig) or real(fig))
    png = figures.trend(ev, social=social)
    return figs[-1], png


def test_trend_social_sem_jargao(tmp_path, monkeypatch):
    """M8: a tendência para as redes não mostra o limiar de confirmação (60 %), não chama
    «(laranja)» às áreas (só «(vermelho)» à série tracejada do vermelho) e a legenda tem no
    máximo 2 colunas e 6 entradas, sem esmagar o gráfico."""
    fig, png = _tendencia(tmp_path, monkeypatch, social=True)
    ax = fig.axes[0]
    assert not any("limiar" in t.get_text() for t in ax.texts)
    assert not [ln for ln in ax.lines if set(ln.get_ydata()) == {60}]
    leg = ax.get_legend()
    rotulos = [t.get_text() for t in leg.get_texts()]
    assert 1 <= len(rotulos) <= 6 and getattr(leg, "_ncols", getattr(leg, "_ncol", 9)) <= 2
    assert not any("laranja" in r for r in rotulos)
    tracejadas = {ln.get_label() for ln in ax.lines if ln.get_linestyle() == "--"}
    assert tracejadas and all(r.endswith(" (vermelho)") for r in tracejadas)
    assert all(r.endswith(" (vermelho)") == (r in tracejadas) for r in rotulos)
    assert ax.get_position().height >= 0.55
    l, a = _tamanho(png)
    assert 1070 <= l <= 1090 and 900 <= a <= 1100


def test_trend_telegram_igual(tmp_path, monkeypatch):
    """A figura do Telegram fica como estava (limiar, «(laranja)», até 5 áreas)."""
    fig, png = _tendencia(tmp_path, monkeypatch, social=False)
    ax = fig.axes[0]
    assert any(t.get_text() == " limiar de confirmação (60 %)" for t in ax.texts)
    rotulos = [t.get_text() for t in ax.get_legend().get_texts()]
    assert len(rotulos) == 10 and rotulos[0] == "Porto (laranja)"
    assert _tamanho(png) == (1150, 420)


def test_synoptic_preset():
    assert figures.synoptic_preset({"phen": "nevoeiro"}) == "clouds"
    assert figures.synoptic_preset({"phen": "vento"}) == "sfc_precip"
    assert figures.synoptic_preset({"phen": "trovoada"}) == "cape"
    assert figures.synoptic_preset({"phen": "neve"}) == "t850"
    assert figures.synoptic_preset({"phen": "calor"}) == "t850"
    for p in ("vento", "chuva", "chuva1h", "mar", "trovoada", "neve", "nevoeiro", "calor", "frio"):
        assert figures.synoptic_preset({"phen": p}) in frases.SUBTITULO_SINOPTICO


# ------------------------------------------------------------------------- ficha
def test_ficha_3dez(tmp_path):
    proposta, ficheiros, ev, oficiais, resumo = _3dez(tmp_path)
    assert proposta["versao"] == 1 and proposta["acao"] == "propor"
    assert proposta["serie"] == "situacao-20261203"
    assert proposta["origem"] == "forecast-avisos" and proposta["categoria"] == "previsao"
    assert proposta["id"] == "forecast-avisos.situacao-20261203.2026120300.completa.1"
    assert proposta["registo"] == resumo and proposta["renovacao"] is False
    assert proposta["criada"] == "2026-12-03T08:30:00Z"
    assert proposta["valida_ate"] == "2026-12-03T22:30:00Z"
    capa = proposta["capa"]
    assert capa["titulo"] == "Nevoeiro persistente"
    assert capa["numero"] == "64 %" and capa["cor"] == "laranja" and capa["linhas"] is None
    assert capa["numero_legenda"] == LEGENDA_3DEZ
    assert capa["onde_quando"] == "Norte e Centro · quinta-feira, 3 de dezembro"
    assert capa["nota"].startswith("IPMA: aviso amarelo de nevoeiro")
    slides = proposta["slides"]
    assert len(slides) + 1 == 4
    assert [s["figura"] for s in slides] == ["prob_nevoeiro.png", "tendencia.png", "sinoptico.png"]
    assert set(ficheiros) == {"prob_nevoeiro.png", "tendencia.png", "sinoptico.png"}
    assert slides[0]["recorte_topo"] == 0.065
    assert slides[0]["titulo"] == frases.TITULO_PROB["nevoeiro"]
    assert slides[0]["subtitulo"] == "ensemble ECMWF, 50 membros · qui 3 dez"
    assert "Guarda 64 %" in slides[0]["alt"]
    assert slides[1]["titulo"] == "Como a previsão evoluiu"
    assert slides[1]["subtitulo"] == "Probabilidade na Guarda, previsão a previsão"
    assert slides[2]["titulo"] == "Porquê: a situação sinóptica"
    assert slides[2]["subtitulo"] == frases.SUBTITULO_SINOPTICO["clouds"]
    for im in [capa] + slides:
        assert 0 < len(im["alt"]) <= 300
    pasta = _escrever(tmp_path / "caixa" / proposta["id"], proposta, ficheiros)
    p, motivo = _validar(pasta)
    assert motivo is None and isinstance(p, dict)


def _temporal():
    ev = [evento("vento", [dia(7), dia(8)], {"Guarda": 0.7}, "laranja", eid="v"),
          evento("chuva", [dia(8)], {"Guarda": 0.9}, "vermelho", eid="c"),
          evento("mar", [dia(8)], {"Guarda": 0.65}, "laranja", eid="m")]
    return ev


def test_ficha_temporal_ordem_e_limite(tmp_path):
    evs = _temporal()
    resumo = escolha.resumo_situacao(evs, [])
    figs = _figs(tmp_path, evs)
    txt = texto.texto(evs, "completa", [])
    proposta, ficheiros = F.ficha(evs, "completa", [], figs, txt, resumo, AGORA)
    nomes = [s["figura"] for s in proposta["slides"]]
    assert nomes == ["prob_chuva.png", "prob_vento.png", "prob_mar.png", "tendencia.png",
                     "sinoptico.png"]
    assert proposta["capa"]["cor"] == "vermelho" and proposta["capa"]["titulo"].startswith("Chuva forte")
    assert 1 + len(proposta["slides"]) <= 10


def test_ficha_nove_fenomenos_dez_imagens(tmp_path):
    phens = ["vento", "chuva", "chuva1h", "calor", "frio", "mar", "neve", "trovoada", "nevoeiro"]
    evs = [evento(p, [dia(7)], {"Guarda": 0.5 + i / 100}, "laranja", eid=p)
           for i, p in enumerate(phens)]
    resumo = escolha.resumo_situacao(evs, [])
    proposta, ficheiros = F.ficha(evs, "completa", [], _figs(tmp_path, evs), "x", resumo, AGORA)
    assert 1 + len(proposta["slides"]) == 10
    assert proposta["slides"][-2]["figura"] == "tendencia.png"
    assert proposta["slides"][-1]["figura"] == "sinoptico.png"


def test_ficha_sem_figuras(tmp_path):
    proposta, ficheiros = _3dez(tmp_path, figs={})[:2]
    assert proposta["slides"] == [] and ficheiros == {}
    pasta = _escrever(tmp_path / "c" / "p", proposta, ficheiros)
    p, motivo = _validar(pasta)
    assert motivo is None


def test_ficha_figura_em_falta_fica_de_fora(tmp_path):
    f = fixture()["evento"]
    figs = _figs(tmp_path, [f], com_tendencia=False)
    proposta, ficheiros = _3dez(tmp_path, figs=figs)[:2]
    assert [s["figura"] for s in proposta["slides"]] == ["prob_nevoeiro.png", "sinoptico.png"]


def test_capa_dois_eventos_do_mesmo_fenomeno(tmp_path):
    """I4: a capa e o registo falam do evento mais grave do fenómeno, como o texto."""
    a = evento("vento", [dia(3)], {"Porto": 0.3}, "laranja", eid="vento-a")
    b = evento("vento", [dia(5)], {"Faro": 0.85}, "laranja", eid="vento-b")
    evs = [b, a]
    resumo = escolha.resumo_situacao(evs, [])
    txt = texto.texto(evs, "completa", [])
    p, _ = F.ficha(evs, "completa", [], _figs(tmp_path, [b]), txt, resumo, AGORA)
    assert p["capa"]["numero"] == "85 %" and "Faro" in p["capa"]["numero_legenda"]
    assert "• Faro 85 %" in txt
    assert p["registo"]["fenomenos"]["vento"]["evento"] == "vento-b"


def _ref(numero, phen="nevoeiro", principal=None, nivel=None):
    r = {"numero": numero}
    if nivel:
        r.update(nivel=nivel, cor="vermelho" if nivel == "vermelho" else "laranja")
    return {"principal": principal or phen, "fenomenos": {phen: r}}


def test_baixou_compara_com_publicacao(tmp_path):
    f = fixture()
    ev = f["evento"]
    ev["areas"]["GDA"]["prev_p_o"] = 0.90          # a anterior interna não conta
    resumo = escolha.resumo_situacao([ev], f["ipma_active"])
    figs = _figs(tmp_path, [ev])

    def cap(ref, forma="atualizacao"):
        return F.ficha([ev], forma, f["ipma_active"], figs, "x", resumo, AGORA, renovacao=True,
                       n=3, ref=ref)[0]

    p = cap(_ref(0.50))                             # subiu face à publicação: capa normal
    assert p["capa"]["cor"] == "laranja" and p["capa"]["numero"] == "64 %"
    assert p["renovacao"] is True and p["id"].endswith(".atualizacao.3")
    p = cap(_ref(0.80))                             # desceu: neutra
    assert p["capa"]["cor"] == "neutro" and p["capa"]["numero"] == "64 %"
    assert "baixou" in p["capa"]["titulo"]
    assert cap(_ref(0.64))["capa"]["cor"] == "laranja"            # igual
    assert cap(None)["capa"]["cor"] == "laranja"                  # sem ref
    assert cap(_ref(0.80, "vento"))["capa"]["cor"] == "laranja"   # fenómeno sem entrada em ref
    assert cap(_ref(0.80), "completa")["capa"]["cor"] == "laranja"


def test_baixou_vermelho_mesma_regra(tmp_path):
    ev = evento("vento", [dia(7)], {"Guarda": 0.9}, "vermelho", eid="v")
    ev["areas"][codigo("Guarda")]["p_r"] = 0.4
    resumo = escolha.resumo_situacao([ev], [])
    p, _ = F.ficha([ev], "atualizacao", [], _figs(tmp_path, [ev]), "x", resumo, AGORA,
                   ref=_ref(0.6, "vento", nivel="vermelho"))
    assert p["capa"]["cor"] == "neutro" and p["capa"]["numero"] == "40 %"


def _vento_faro(nivel, p_o, p_r):
    ev = evento("vento", [dia(7)], {"Faro": p_o}, nivel, eid="vento-1")
    ev["areas"]["FAR"]["p_r"] = p_r
    return ev


def test_subida_ao_vermelho_nao_e_baixou(tmp_path):
    """C1: publicado laranja 80 %, agora vermelho com 45 % de chegar ao vermelho (92 % ao laranja):
    o nível subiu, a capa é vermelha e não diz «baixou»."""
    pub = escolha.resumo_situacao([_vento_faro("laranja", 0.80, 0.0)], [])
    ev = _vento_faro("vermelho", 0.92, 0.45)
    resumo = escolha.resumo_situacao([ev], [])
    p, _ = F.ficha([ev], "atualizacao", [], _figs(tmp_path, [ev]), "x", resumo, AGORA, ref=pub)
    assert p["capa"]["cor"] == "vermelho" and p["capa"]["numero"] == "45 %"
    assert "baixou" not in p["capa"]["titulo"]


def test_descida_do_vermelho_e_baixou(tmp_path):
    """C1: publicado vermelho 45 %, agora laranja 90 %: o nível desceu, por isso «a previsão
    baixou» (neutra), embora o número seja maior."""
    pub = escolha.resumo_situacao([_vento_faro("vermelho", 0.95, 0.45)], [])
    ev = _vento_faro("laranja", 0.90, 0.05)
    resumo = escolha.resumo_situacao([ev], [])
    p, _ = F.ficha([ev], "atualizacao", [], _figs(tmp_path, [ev]), "x", resumo, AGORA, ref=pub)
    assert p["capa"]["cor"] == "neutro" and p["capa"]["numero"] == "90 %"
    assert p["capa"]["titulo"].endswith("a previsão baixou")
    # o mesmo nível compara os números: laranja 95 % -> laranja 90 % não chega a baixar 15
    # pontos, mas baixou
    pub = escolha.resumo_situacao([_vento_faro("laranja", 0.95, 0.0)], [])
    p, _ = F.ficha([ev], "atualizacao", [], _figs(tmp_path, [ev]), "x", resumo, AGORA, ref=pub)
    assert p["capa"]["cor"] == "neutro"
    # vigilância -> laranja com número mais baixo: o nível subiu, não baixou
    vig = evento("vento", [dia(7)], {"Faro": 0.55}, None, eid="vento-1")
    pub = escolha.resumo_situacao([vig], [])
    lar = _vento_faro("laranja", 0.50, 0.0)
    r = escolha.resumo_situacao([lar], [])
    p, _ = F.ficha([lar], "atualizacao", [], _figs(tmp_path, [lar]), "x", r, AGORA, ref=pub)
    assert p["capa"]["cor"] == "laranja" and "baixou" not in p["capa"]["titulo"]


def test_baixou_nao_conta_o_dia_que_passou(tmp_path):
    """I2: o número publicado era o de um dia que já passou (escolha.recortar: teto); um
    número mais baixo nos dias que ficam não é «a previsão baixou»."""
    ev = evento("chuva", [dia(7), dia(8)], {"Lisboa": 0.8}, "laranja", eid="c")
    ev["areas"]["LSB"]["peak_day"] = dia(7)
    pub = escolha.resumo_situacao([ev], [])
    agora = evento("chuva", [dia(8)], {"Lisboa": 0.55}, "laranja", eid="c")
    resumo = escolha.resumo_situacao([agora], [])
    ref = escolha.recortar(pub, dia(8), resumo)
    p, _ = F.ficha([agora], "atualizacao", [], _figs(tmp_path, [agora]), "x", resumo, AGORA,
                   ref=ref)
    assert p["capa"]["cor"] == "laranja" and "baixou" not in p["capa"]["titulo"]
    ref = escolha.recortar(pub, dia(7), resumo)                  # o dia 7 ainda vem: baixou
    p, _ = F.ficha([agora], "atualizacao", [], _figs(tmp_path, [agora]), "x", resumo, AGORA,
                   ref=ref)
    assert p["capa"]["cor"] == "neutro"


def test_vermelho_legenda_e_alts(tmp_path):
    """C2: num evento vermelho o número da capa é o do vermelho e a legenda diz o critério do
    vermelho; o mapa (probabilidade do laranja) cita a probabilidade do laranja; a tendência diz
    «do nível vermelho»."""
    ev = _vento_faro("vermelho", 0.92, 0.45)
    resumo = escolha.resumo_situacao([ev], [])
    p, _ = F.ficha([ev], "completa", [], _figs(tmp_path, [ev]), "x", resumo, AGORA)
    capa = p["capa"]
    assert capa["numero"] == "45 %" and capa["cor"] == "vermelho"
    assert capa["numero_legenda"] == ("de probabilidade de haver rajadas de mais de 130 km/h no "
                                      "distrito de Faro, o nível vermelho dos critérios do IPMA.")
    mapa, tend = p["slides"][0], p["slides"][1]
    assert mapa["figura"] == "prob_vento.png"
    assert "Faro 92 %" in mapa["alt"] and "45 %" not in mapa["alt"]
    assert "rajadas de 91 km/h ou mais" in mapa["alt"]
    assert tend["figura"] == "tendencia.png"
    assert tend["alt"] == ("Gráfico da probabilidade do nível vermelho em Faro, previsão a "
                           "previsão, 45 % na mais recente.")
    # no laranja, como antes
    lar = _vento_faro("laranja", 0.8, 0.0)
    p, _ = F.ficha([lar], "completa", [], _figs(tmp_path, [lar]), "x",
                   escolha.resumo_situacao([lar], []), AGORA)
    assert p["slides"][1]["alt"] == ("Gráfico da probabilidade em Faro, previsão a previsão, "
                                     "80 % na mais recente.")


def test_ficha_cancelamento_so_capa_e_tendencia(tmp_path):
    p, ficheiros = _3dez(tmp_path, "cancelamento", n=2)[:2]
    assert [s["figura"] for s in p["slides"]] == ["tendencia.png"]
    assert set(ficheiros) == {"tendencia.png"}
    assert p["valida_ate"] == "2026-12-05T08:30:00Z"
    assert p["capa"]["numero"] is None and p["capa"]["linhas"]
    pasta = _escrever(tmp_path / "k" / "p", p, ficheiros)
    assert _validar(pasta)[1] is None


def test_ficha_verificacao_linhas(tmp_path):
    p, ficheiros = _3dez(tmp_path, "verificacao")[:2]
    capa = p["capa"]
    assert capa["numero"] is None and capa["cor"] == "neutro"
    assert isinstance(capa["linhas"], list) and 1 <= len(capa["linhas"]) <= 4
    assert [s["figura"] for s in p["slides"]] == ["tendencia.png"]
    assert p["valida_ate"] == "2026-12-05T08:30:00Z"


def test_ficha_verificacao_linhas_dadas(tmp_path):
    linhas = ["Publicámos: Guarda 64 % · 3 dez, 8h41", "IPMA: aviso amarelo"]
    p, ficheiros = _3dez(tmp_path, "verificacao", linhas=linhas)[:2]
    capa = p["capa"]
    assert capa["linhas"] == linhas and capa["numero"] is None and capa["cor"] == "neutro"
    assert all(x in capa["alt"] for x in linhas) and len(capa["alt"]) <= 300
    pasta = _escrever(tmp_path / "v" / "p", p, ficheiros)
    assert _validar(pasta)[1] is None
    # só a verificação usa as linhas dadas
    assert _3dez(tmp_path, "completa", linhas=linhas)[0]["capa"]["linhas"] is None
    assert _3dez(tmp_path, "cancelamento", linhas=linhas)[0]["capa"]["linhas"] == \
        ["Já não está previsto"]


def test_ficha_ilhas_regiao_e_serie_dada(tmp_path):
    ev = evento("vento", [dia(7)], {"MCN": 0.7}, "laranja", eid="v")
    resumo = escolha.resumo_situacao([ev], [])
    p, _ = F.ficha([ev], "completa", [], _figs(tmp_path, [ev]), "x", resumo, AGORA,
                   serie="situacao-20261207-2")
    assert p["serie"] == "situacao-20261207-2"
    assert p["id"].startswith("forecast-avisos.situacao-20261207-2.")
    assert "Costa norte da Madeira 70 %" in p["slides"][0]["alt"]
    assert "Madeira" in p["slides"][0]["alt"]


# ------------------------------------------------------------------------- capas que cabem (I1, M2)
PUBLICADOR = Path("/Users/pedrotildes/Projetos/Isoline/publicador")


def _desenhar(capa: dict, tmp_path, monkeypatch) -> tuple[list, list]:
    """Desenha a capa com o ``slides.capa`` do publicador e devolve ``(escritos, caixas)``:
    ``(texto, y de cima, y de baixo)`` de cada bloco de texto e os retângulos das caixas."""
    monkeypatch.syspath_prepend(str(PUBLICADOR))
    slides = pytest.importorskip("publicador.slides")
    if not Path(slides.FONTE).exists() or not (slides.MARCA / "icone_escuro.png").exists():
        pytest.skip("sem a letra ou a marca do publicador")
    from PIL import ImageDraw
    escritos, caixas = [], []
    escrever, retangulo = slides.escrever, ImageDraw.ImageDraw.rounded_rectangle

    def escreve(d, xy, texto, f, cor, largura, entrelinha=1.25):
        y = escrever(d, xy, texto, f, cor, largura, entrelinha)
        escritos.append((texto, xy[1], y))
        return y

    def caixa(self, xy, *a, **kw):
        caixas.append(tuple(xy))
        return retangulo(self, xy, *a, **kw)

    monkeypatch.setattr(slides, "escrever", escreve)
    monkeypatch.setattr(ImageDraw.ImageDraw, "rounded_rectangle", caixa)
    slides.capa(capa, "previsao", tmp_path / "capa.jpg")
    return escritos, caixas


def _sem_sobreposicao(capa: dict, tmp_path, monkeypatch) -> None:
    escritos, caixas = _desenhar(capa, tmp_path, monkeypatch)
    rodape = next(t for t in escritos if t[0].startswith("Previsão da isoline.earth"))
    corpo = [t for t in escritos if t[0] not in (capa.get("nota"), rodape[0])]
    fundo = max(y for _, _, y in corpo)
    if capa.get("numero") and not capa.get("numero_legenda"):
        fundo = max(fundo, max(t[2] for t in corpo if t[0] in (capa["titulo"],
                                                               capa.get("onde_quando"))) + 330)
    limite = caixas[0][1] if capa.get("nota") else rodape[1]
    assert fundo <= limite - 10, (fundo, limite, capa)
    titulo = next(t for t in escritos if t[0] == capa["titulo"])
    assert titulo[2] - titulo[1] <= 2 * int(92 * 1.1), capa["titulo"]    # no máximo 2 linhas


def _capas_de_teste():
    """As capas dos cenários dos testes do texto, do temporal da revisão e de cada fenómeno com
    as áreas de nome mais comprido, em todas as formas."""
    from test_alerts_social_texto import _cenarios, _publicadas, _verif, _cancelado
    out = []
    cenarios = dict(_cenarios())
    cenarios["revisao"] = _temporal_revisao()
    for phen in frases.NOME:
        for code in ("VCT", "MRM", "AOC"):
            for nivel in ("laranja", "vermelho"):
                ev = evento(phen, ["2026-11-30", "2026-12-01", "2026-12-02"], {code: 0.83},
                            nivel, eid=f"{phen}-{code}")
                ev["areas"][code]["p_r"] = 0.47
                cenarios[f"{phen}-{code}-{nivel}"] = ([ev], [])
    for nome, (evs, of) in cenarios.items():
        resumo = escolha.resumo_situacao(evs, of)
        ref = copy.deepcopy(resumo)
        for r in ref["fenomenos"].values():
            r["numero"] = 1.0
        for forma, kw in (("completa", {}), ("atualizacao", {"ref": ref})):
            out.append((nome, forma, F._capa(evs, forma, of, resumo,
                                             [r["fenomeno"] for r in escolha.ordem(
                                                 list(resumo["fenomenos"].values()))],
                                             kw.get("ref"), texto._dias(evs))))
        canc = [_cancelado(e) for e in evs]
        r_c = escolha.resumo_situacao(canc, of)
        out.append((nome, "cancelamento", F.ficha(canc, "cancelamento", of, {}, "x", r_c,
                                                  AGORA)[0]["capa"]))
        obs = "visibilidade < 1 km durante 14 h (Guarda); rajada 131 km/h (Cabo Carvoeiro)"
        verif = _verif(evs, ipma="orange", obs=obs)
        pub = _publicadas(evs, of)
        linhas = texto.linhas_verificacao(evs, pub, verif)
        out.append((nome, "verificacao", F.ficha(evs, "verificacao", of, {}, "x", resumo, AGORA,
                                                 linhas=linhas)[0]["capa"]))
    return out


def _temporal_revisao():
    """O temporal com que a revisão viu a capa tapada (vento, chuva e mar na costa, com avisos
    do IPMA de três tipos em muitas áreas)."""
    costa = ["Viana do Castelo", "Braga", "Porto", "Aveiro", "Coimbra", "Leiria", "Lisboa",
             "Setúbal", "Faro"]
    interior = ["Vila Real", "Bragança", "Viseu", "Guarda"]

    def w(tipo, nivel, nome, fim):
        return {"type": tipo, "level": nivel, "area": codigo(nome),
                "start": "2026-12-06T06:00:00", "end": fim}

    of = ([w("Vento", "orange", n, "2026-12-07T18:00:00") for n in costa[:5]]
          + [w("Vento", "yellow", n, "2026-12-07T21:00:00") for n in costa[5:] + interior]
          + [w("Precipitação", "orange", n, "2026-12-07T12:00:00") for n in costa[:3]]
          + [w("Precipitação", "yellow", n, "2026-12-08T06:00:00") for n in costa[3:]]
          + [w("Agitação Marítima", "orange", n, "2026-12-08T00:00:00") for n in costa])
    v = evento("vento", [dia(6), dia(7)], {n: 0.8 - 0.03 * i for i, n in enumerate(costa)},
               "laranja", eid="v")
    c = evento("chuva", [dia(7), dia(8)], {n: 0.75 - 0.04 * i for i, n in enumerate(costa[:6])},
               "laranja", eid="c")
    m = evento("mar", [dia(7), dia(8)], {n: 0.9 - 0.02 * i for i, n in enumerate(costa)},
               "laranja", eid="m")
    return [v, c, m], of


def test_capa_do_temporal_cabe(tmp_path, monkeypatch):
    """I1: no temporal da revisão a nota da capa passa à forma curta do IPMA, a legenda não
    leva parênteses e o título não passa de duas linhas; desenhada pelo publicador, a caixa da
    nota fica abaixo da legenda."""
    evs, of = _temporal_revisao()
    resumo = escolha.resumo_situacao(evs, of)
    completa = F.ficha(evs, "completa", of, {}, "x", resumo, AGORA)[0]["capa"]
    assert len(completa["nota"]) <= 120 and completa["nota"].startswith("IPMA: aviso laranja")
    assert "(" not in completa["numero_legenda"]
    assert completa["numero_legenda"] == ("de probabilidade de as ondas chegarem aos 5 metros ou "
                                          "mais no distrito de Viana do Castelo, o nível laranja "
                                          "dos critérios do IPMA.")
    ref = {"principal": "mar", "fenomenos": {"mar": {"numero": 0.99, "nivel": "laranja",
                                                      "cor": "laranja"}}}
    baixou = F.ficha(evs, "atualizacao", of, {}, "x", resumo, AGORA, ref=ref)[0]["capa"]
    assert baixou["titulo"] == "Agitação marítima: a previsão baixou"
    for capa in (completa, baixou):
        _sem_sobreposicao(capa, tmp_path, monkeypatch)


def test_capas_cabem_todas(tmp_path, monkeypatch):
    """I1: nenhuma capa dos cenários (todas as formas, todos os fenómenos com as áreas de nome
    mais comprido) tem texto tapado pela nota ou pelo rodapé, desenhada pelo publicador."""
    vistos = 0
    for nome, forma, capa in _capas_de_teste():
        assert "(" not in (capa.get("numero_legenda") or "") or forma == "cancelamento", capa
        _sem_sobreposicao(capa, tmp_path, monkeypatch)
        vistos += 1
    assert vistos > 100


def test_criterio_da_capa():
    """I1: o critério da legenda da capa não tem parênteses; onde o parêntese do texto falava
    da própria área, a capa diz o limiar dela."""
    c = frases.criterio_capa
    assert c("vento", False, "VCT") == "haver rajadas de 91 km/h ou mais"
    assert c("vento", False, "AOC") == "haver rajadas de 101 km/h ou mais"
    assert c("vento", False, "MRM") == "haver rajadas de 111 km/h ou mais"
    assert c("vento", True, "AOC") == "haver rajadas de mais de 130 km/h"
    assert c("mar", False, "PTO") == "as ondas chegarem aos 5 metros ou mais"
    assert c("mar", False, "ACE") == "as ondas chegarem aos 7 metros ou mais"
    assert c("mar", True, "ACE") == "as ondas chegarem aos 9 metros ou mais"
    assert c("nevoeiro", False, "GDA") == frases.CRITERIO["nevoeiro"]
    assert (criteria.GUST_AZORES["laranja"], criteria.GUST_HIGH["laranja"]) == (100.5, 110.5)
    assert criteria.WAVES_AZORES == {"laranja": 7.0, "vermelho": 9.0}
    for p in frases.NOME:
        for v in (False, True):
            for code in frases.AREA:
                t = c(p, v, code)
                assert "(" not in t and t, (p, v, code)
                assert not re.search(r"\b(aviso|alerta)", t, re.I)


def test_capa_como_correu(tmp_path, monkeypatch):
    """M2: o título da capa da verificação diz «Como correu»; sem legenda por baixo das linhas
    do IPMA e do observado; as linhas citam a mesma publicação que o veredicto do texto (a
    última)."""
    from test_alerts_social_texto import _publicadas, _verif
    f = fixture()
    ev, of = f["evento"], f["ipma_active"]
    pub = _publicadas([ev], of)
    alta = copy.deepcopy(pub[0]["registo"])
    alta["fenomenos"]["nevoeiro"]["numero"] = 0.82
    pub.append({"quando": "2026-12-03T20:41:00Z", "registo": alta})
    verif = _verif([ev], ipma="yellow", obs="visibilidade < 1 km durante 14 h (Guarda)")
    linhas = texto.linhas_verificacao([ev], pub, verif)
    assert linhas[0] == "Publicámos: Guarda 82 % · 3 dez, 20h41"
    t = texto.texto([ev], "verificacao", of, publicadas=pub, verif=verif, avisos={})
    assert "82 %" in t and "não chegou ao laranja. A previsão ficou acima" in t
    resumo = escolha.resumo_situacao([ev], of)
    capa = F.ficha([ev], "verificacao", of, {}, t, resumo, AGORA, linhas=linhas)[0]["capa"]
    assert capa["titulo"] == "Como correu: nevoeiro persistente"
    assert capa["numero_legenda"] is None and capa["linhas"] == linhas
    _sem_sobreposicao(capa, tmp_path, monkeypatch)
    # vários fenómenos: a legenda explica as setas
    from test_alerts_social_texto import _temporal
    evs = _temporal()
    linhas = texto.linhas_verificacao(evs, _publicadas(evs, []), _verif(evs, ipma="orange"))
    capa = F.ficha(evs, "verificacao", [], {}, "x", escolha.resumo_situacao(evs, []), AGORA,
                   linhas=linhas)[0]["capa"]
    assert capa["titulo"].startswith("Como correu: ")
    assert "o que publicámos" in capa["numero_legenda"] and "IPMA" in capa["numero_legenda"]


# ------------------------------------------------------------------------- valida_ate
def test_valida_ate():
    ev = [evento("vento", [dia(3)], ["Guarda"], "laranja", eid="v")]
    # no próprio dia, a meio da tarde: o fim do dia em Lisboa chega antes de +14 h
    a = dt.datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
    assert F.valida_ate(ev, "completa", a) == dt.datetime(2026, 12, 3, 23, 59, 59, tzinfo=UTC)
    # de manhã, +14 h chega antes do fim do dia
    assert F.valida_ate(ev, "completa", dt.datetime(2026, 12, 3, 8, 30, tzinfo=UTC)) \
        == dt.datetime(2026, 12, 3, 22, 30, tzinfo=UTC)
    # dia seguinte, entregue à noite: +14 h
    ev2 = [evento("vento", [dia(4)], ["Guarda"], "laranja", eid="v")]
    assert F.valida_ate(ev2, "completa", dt.datetime(2026, 12, 3, 20, 30, tzinfo=UTC)) \
        == dt.datetime(2026, 12, 4, 10, 30, tzinfo=UTC)
    # verão: o fim do dia em Lisboa é 22:59:59 UTC
    ev3 = [evento("vento", [dt.date(2026, 7, 10)], ["Guarda"], "laranja", eid="v")]
    assert F.valida_ate(ev3, "completa", dt.datetime(2026, 7, 10, 12, 0, tzinfo=UTC)) \
        == dt.datetime(2026, 7, 10, 22, 59, 59, tzinfo=UTC)
    # cancelamento e verificação: +48 h
    assert F.valida_ate(ev, "cancelamento", a) == a + dt.timedelta(hours=48)
    assert F.valida_ate(ev, "verificacao", a) == a + dt.timedelta(hours=48)


# ------------------------------------------------------------------------- figuras
def _ev_fig(tmp_path, monkeypatch):
    ev = fixture()["evento"]
    monkeypatch.setattr(figures, "FIG_DIR", tmp_path / "figs")
    _runs(tmp_path, monkeypatch, ev)
    return ev


def _pasta_fig(tmp_path, ev):
    d = tmp_path / "figs" / ev["id"] / "2026120300"
    d.mkdir(parents=True, exist_ok=True)
    return d


def test_figuras_usa_o_que_existe_sem_render(tmp_path, monkeypatch):
    ev = _ev_fig(tmp_path, monkeypatch)
    d = _pasta_fig(tmp_path, ev)
    _png(d / "prob_portugal.png")
    _png(d / "sinoptico.png")
    chamadas = []

    async def render(e, log=print):
        chamadas.append(e["id"])
        return []

    monkeypatch.setattr(figures, "render_all", render)
    out = asyncio.run(F.figuras([ev], ev, lambda m: None))
    assert chamadas == []
    assert set(out) == {"prob_nevoeiro", "tendencia", "sinoptico"}
    assert out["prob_nevoeiro"] == d / "prob_portugal.png"
    l, a = _tamanho(out["tendencia"].read_bytes())
    assert 1070 <= l <= 1090


def test_figuras_render_uma_vez_por_evento(tmp_path, monkeypatch):
    ev = _ev_fig(tmp_path, monkeypatch)
    d = _pasta_fig(tmp_path, ev)
    chamadas = []

    async def render(e, log=print):
        chamadas.append(e["id"])
        _png(d / "prob_portugal.png")
        _png(d / "sinoptico.png")
        return []

    monkeypatch.setattr(figures, "render_all", render)
    out = asyncio.run(F.figuras([ev, ev], ev, lambda m: None))
    assert chamadas == [ev["id"]]
    assert "prob_nevoeiro" in out and "sinoptico" in out


def test_figuras_so_tendencia_sem_render(tmp_path, monkeypatch):
    """Cancelamento e verificação só levam a tendência: nada de render_all para um evento que
    já acabou."""
    ev = _ev_fig(tmp_path, monkeypatch)
    chamadas = []

    async def render(e, log=print):
        chamadas.append(e["id"])
        return []

    monkeypatch.setattr(figures, "render_all", render)
    out = asyncio.run(F.figuras([ev], ev, lambda m: None, so_tendencia=True))
    assert chamadas == []
    assert set(out) == {"tendencia"}


def test_figuras_falhas_ficam_de_fora(tmp_path, monkeypatch):
    ev = _ev_fig(tmp_path, monkeypatch)
    _pasta_fig(tmp_path, ev)
    registo = []

    async def render(e, log=print):
        raise RuntimeError("sem dados")

    monkeypatch.setattr(figures, "render_all", render)
    monkeypatch.setattr(figures, "RUNS_DIR", tmp_path / "vazio")      # sem tendência
    out = asyncio.run(F.figuras([ev], ev, registo.append))
    assert out == {}
    assert registo and all(isinstance(m, str) for m in registo)


def test_regiao_com_mais_areas():
    ev = evento("vento", [dia(7)], {"Guarda": 0.7, "Viseu": 0.6, "MCN": 0.9}, "laranja")
    assert F._regiao(ev) == "portugal"
    ev = evento("vento", [dia(7)], {"MCN": 0.7, "MCS": 0.6, "Guarda": 0.9}, "laranja")
    assert F._regiao(ev) == "madeira"
    ev = evento("vento", [dia(7)], {"MCN": 0.7, "Guarda": 0.9}, "laranja")
    assert F._regiao(ev) == "portugal"                       # empate: continente primeiro
    ev = evento("vento", [dia(7)], {"MCN": 0.7, "AOC": 0.9}, "laranja")
    assert F._regiao(ev) == "madeira"


def test_dia_vermelho_passado_nao_da_baixou():
    """Passado o dia vermelho, o que fica é laranja: a atualização não é «a previsão baixou»."""
    ev = evento("vento", [dia(7), dia(8)], {"Porto": 0.9, "Braga": 0.8}, "vermelho")
    ev["areas"][codigo("Porto")].update(status="vermelho", conf_days=[dia(7)], peak_day=dia(7))
    ev["areas"][codigo("Braga")].update(status="laranja", conf_days=[dia(8)], p_r=0.0,
                                        peak_day=dia(8))
    ref = escolha.resumo_situacao([ev], [])
    ev2 = copy.deepcopy(ev)
    ev2["level"] = "laranja"
    ev2["areas"][codigo("Porto")].update(status="vigilancia", conf_days=[])
    cur = escolha.resumo_situacao([ev2], [])
    r0 = escolha.recortar(ref, dia(8), cur)["fenomenos"]["vento"]
    assert r0["nivel"] == "laranja" and r0["cor"] == "laranja"
    assert not F._baixou(r0, cur["fenomenos"]["vento"])
    assert not F._baixou({**r0, "numero": None, "cor": "vermelho"}, cur["fenomenos"]["vento"])


def test_tendencia_social_mantem_area_principal(tmp_path, monkeypatch):
    """O corte a 6 entradas da legenda nunca deixa de fora a área principal (num evento
    vermelho, a de maior p_r) mesmo quando não está entre as de maior p_o."""
    nomes = ["Porto", "Braga", "Viana do Castelo", "Aveiro", "Coimbra", "Leiria"]
    ev = evento("vento", [dia(7)], {n: 0.9 - 0.05 * i for i, n in enumerate(nomes)}, "vermelho")
    ev["last_run"] = "2026-12-06T12:00:00"
    ev["areas"][codigo("Leiria")]["p_r"] = 0.95        # a principal: a última das seis em p_o
    for run in ("2026120600", "2026120612"):
        d = tmp_path / "runs" / run
        d.mkdir(parents=True)
        sig = {"signals": {"vento": {dia(7): {c: {"p_o": a["p_o"], "p_r": a["p_r"]}
                                                for c, a in ev["areas"].items()}}}}
        (d / "signals.json").write_text(json.dumps(sig))
    monkeypatch.setattr(figures, "RUNS_DIR", tmp_path / "runs")
    figs, real = [], figures._fig_png
    monkeypatch.setattr(figures, "_fig_png", lambda fig: figs.append(fig) or real(fig))
    figures.trend(ev, social=True)
    rotulos = [t.get_text() for t in figs[-1].axes[0].get_legend().get_texts()]
    assert len(rotulos) <= 6
    assert "Leiria" in rotulos and "Leiria (vermelho)" in rotulos
