"""Tabelas fixas dos textos públicos (PT-PT, linguagem simples, para o público geral).

Os textos próprios são gerais: descrevem o fenómeno e o critério, nunca um dia em particular, e
não usam «aviso» nem «alerta» para a nossa previsão (essas palavras são do IPMA).
"""
from __future__ import annotations

import re

from .. import areas as _areas
from .. import criteria

NOME = {
    "vento": "Vento forte", "chuva": "Chuva forte", "chuva1h": "Chuva intensa",
    "calor": "Tempo quente", "frio": "Tempo frio", "mar": "Agitação marítima", "neve": "Neve",
    "trovoada": "Trovoadas fortes", "nevoeiro": "Nevoeiro persistente",
}

# Os nomes curtos, para o título da capa quando os nomes inteiros não cabem («Vento forte,
# chuva e agitação marítima»).
NOME_CURTO = {
    "vento": "vento", "chuva": "chuva", "chuva1h": "chuva intensa", "calor": "calor",
    "frio": "frio", "mar": "agitação marítima", "neve": "neve", "trovoada": "trovoadas",
    "nevoeiro": "nevoeiro",
}

ICONE = {p: v["icon"] for p, v in criteria.PHENOMENA.items()}

MECANISMO = {
    "vento": ("O vento forte aparece quando há uma grande diferença de pressão entre zonas "
              "próximas, normalmente com uma depressão ou uma frente a passar perto do país."),
    "chuva": ("A chuva forte vem normalmente de uma frente ou de uma depressão que traz ar húmido "
              "do Atlântico, e o relevo pode reforçá-la."),
    "chuva1h": ("A chuva intensa numa hora vem de aguaceiros e trovoadas, que descarregam muita "
                "água em pouco tempo numa zona pequena."),
    "calor": ("O tempo quente surge quando uma massa de ar quente se instala sobre a Península "
              "Ibérica, com céu limpo e vento fraco, e as temperaturas máximas se mantêm altas "
              "vários dias."),
    "frio": ("O tempo frio surge quando chega ar frio do norte ou do interior da Europa e, com céu "
             "limpo e vento fraco, as noites arrefecem muito."),
    "mar": ("A agitação marítima cresce quando uma depressão forte, perto ou longe da costa, "
            "levanta ondas no Atlântico que chegam à costa como ondulação grande."),
    "neve": ("A neve cai quando há precipitação e o ar está frio o bastante para que, nas serras, a "
             "temperatura fique perto ou abaixo de 0 °C."),
    "trovoada": ("As trovoadas fortes formam-se quando o ar quente e húmido junto ao solo encontra "
                 "ar frio em altitude e o vento muda de direção ou de velocidade com a altura."),
    "nevoeiro": ("O nevoeiro persistente mantém-se nos vales quando há ar húmido junto ao solo e "
                 "vento fraco, normalmente com um anticiclone por perto."),
}

# Completa «Probabilidade de {…}»; os valores são os de criteria.py arredondados como o IPMA.
CRITERIO = {
    "vento": "haver rajadas de 91 km/h ou mais (valores maiores nas terras altas e nos Açores)",
    "chuva": "chover 41 mm ou mais em 6 horas",
    "chuva1h": "chover 21 mm ou mais numa hora",
    "calor": "a temperatura máxima passar o valor de cada distrito durante dois dias seguidos",
    "frio": "a temperatura mínima ficar abaixo do valor de cada distrito durante dois dias seguidos",
    "mar": "as ondas chegarem aos 5 metros ou mais (7 metros nos Açores)",
    "neve": ("a neve acumulada em 24 horas chegar a 6 cm ou mais abaixo dos 1000 m (mais, a maior "
             "altitude)"),
    "trovoada": "as condições favorecerem trovoadas fortes",
    "nevoeiro": "o nevoeiro durar 72 horas seguidas",
}

# O mesmo para o nível vermelho (a legenda da capa de um evento vermelho, cujo número é a
# probabilidade de chegar ao vermelho); valores de criteria.py: o IPMA escreve «> 130 km/h».
CRITERIO_VERMELHO = {
    "vento": "haver rajadas de mais de 130 km/h",
    "chuva": "chover mais de 60 mm em 6 horas",
    "chuva1h": "chover mais de 40 mm numa hora",
    "calor": ("a temperatura máxima passar o valor do nível vermelho de cada distrito durante dois "
              "dias seguidos"),
    "frio": ("a temperatura mínima ficar abaixo do valor do nível vermelho de cada distrito durante "
             "dois dias seguidos"),
    "mar": "as ondas chegarem aos 7 metros ou mais (9 metros nos Açores)",
    "neve": ("a neve acumulada em 24 horas passar de 15 cm abaixo dos 1000 m (mais, a maior "
             "altitude)"),
    "trovoada": "as condições favorecerem trovoadas muito fortes",
    "nevoeiro": "o nevoeiro durar 96 horas seguidas",
}

# A legenda da capa não leva parênteses: o critério do texto sem eles, exceto onde o parêntese
# falava da própria área (o limiar dela, de criteria.py) e no calor, no frio e na neve (mais
# curtos, para caberem na capa).
_CAPA = {
    ("vento", False, "acores"): "haver rajadas de 101 km/h ou mais",
    ("vento", False, "MRM"): "haver rajadas de 111 km/h ou mais",
    ("mar", False, "acores"): "as ondas chegarem aos 7 metros ou mais",
    ("mar", True, "acores"): "as ondas chegarem aos 9 metros ou mais",
    ("calor", False, None): "a temperatura máxima passar o limite local dois dias seguidos",
    ("calor", True, None): ("a temperatura máxima passar o limite vermelho local dois dias "
                            "seguidos"),
    ("frio", False, None): "a temperatura mínima descer abaixo do limite local dois dias seguidos",
    ("frio", True, None): ("a temperatura mínima descer abaixo do limite vermelho local dois dias "
                           "seguidos"),
    ("neve", False, None): ("a neve em 24 horas chegar a 6 cm abaixo dos 1000 m, ou a mais em "
                            "altitude"),
    ("neve", True, None): ("a neve em 24 horas passar de 15 cm abaixo dos 1000 m, ou de mais em "
                           "altitude"),
}


def criterio_capa(phen: str, vermelho: bool, code: str) -> str:
    """O critério da legenda da capa para a área ``code``, sem parênteses."""
    regiao = "acores" if code in _areas.AZORES else code
    especial = _CAPA.get((phen, vermelho, regiao)) or _CAPA.get((phen, vermelho, None))
    if especial:
        return especial
    return re.sub(r" \([^)]*\)$", "", (CRITERIO_VERMELHO if vermelho else CRITERIO)[phen])


TITULO_PROB = {
    "vento": "Probabilidade de rajadas de 91 km/h ou mais",
    "chuva": "Probabilidade de 41 mm ou mais em 6 h",
    "chuva1h": "Probabilidade de 21 mm ou mais em 1 h",
    "calor": "Probabilidade de calor acima do limite durante 2 dias seguidos",
    "frio": "Probabilidade de frio abaixo do limite durante 2 dias seguidos",
    "mar": "Probabilidade de ondas de 5 m ou mais",
    "neve": "Probabilidade de 6 cm ou mais de neve em 24 h",
    "trovoada": "Probabilidade de trovoadas fortes",
    "nevoeiro": "Probabilidade de nevoeiro durante 72 h seguidas",
}

NOTA = {
    "nevoeiro": ("Nota: os modelos não veem os vales onde o nevoeiro se forma. O que se conta são "
                 "os dias seguidos com as condições que o mantêm: ar saturado de madrugada, tarde "
                 "húmida e vento fraco."),
    "trovoada": ("Nota: os modelos não preveem cada trovoada, nem o granizo ou as rajadas. "
                 "Mostram onde o ar está instável e o vento muda com a altura, o que favorece "
                 "trovoadas fortes."),
    "chuva1h": ("Nota: os modelos veem células de cerca de 10 km. Um aguaceiro forte pode dar "
                "muito mais num ponto do que a média da célula."),
    "neve": ("Nota: a neve estima-se à altitude de cada faixa, a partir da precipitação e da "
             "temperatura. A grelha dos modelos não chega às serras."),
}

HASHTAGS = {
    "vento": ["#vento"], "chuva": ["#chuva"], "chuva1h": ["#chuva"], "calor": ["#calor"],
    "frio": ["#frio"], "mar": ["#agitaçãomarítima", "#mar"], "neve": ["#neve"],
    "trovoada": ["#trovoada"], "nevoeiro": ["#nevoeiro"],
}

SUBTITULO_SINOPTICO = {
    "sfc_precip": "Precipitação em 3 h, pressão ao nível do mar e vento a 10 m (ECMWF IFS)",
    "cape": "Instabilidade (CAPE), cisalhamento do vento e vento a 500 hPa (ECMWF IFS)",
    "t850": "Temperatura, altura do geopotencial e vento a 850 hPa (ECMWF IFS)",
    "clouds": "Nebulosidade e pressão ao nível do mar (ECMWF IFS)",
    "ondas": "Altura, direção e período das ondas (ECMWF IFS)",
}


# ------------------------------------------------------------------------- áreas
def _distrito(code: str, nome: str) -> tuple[str, str, str, str]:
    em, de = {"GDA": ("na", "da"), "PTO": ("no", "do")}.get(code, ("em", "de"))
    return (nome, f"{em} {nome}", f"do distrito {de} {nome}", "#" + nome.replace(" ", ""))


AREA: dict[str, tuple[str, str, str, str]] = {
    c: _distrito(c, v[0]) for c, v in _areas.DISTRICTS.items()}
AREA.update({
    "MCN": ("Costa norte da Madeira", "na costa norte da Madeira", "da costa norte da Madeira",
            "#Madeira"),
    "MCS": ("Costa sul da Madeira", "na costa sul da Madeira", "da costa sul da Madeira",
            "#Madeira"),
    "MRM": ("Zonas montanhosas da Madeira", "nas zonas montanhosas da Madeira",
            "das zonas montanhosas da Madeira", "#Madeira"),
    "MPS": ("Porto Santo", "no Porto Santo", "do Porto Santo", "#PortoSanto"),
    "AOC": ("Grupo ocidental dos Açores", "no grupo ocidental dos Açores",
            "do grupo ocidental dos Açores", "#Açores"),
    "ACE": ("Grupo central dos Açores", "no grupo central dos Açores",
            "do grupo central dos Açores", "#Açores"),
    "AOR": ("Grupo oriental dos Açores", "no grupo oriental dos Açores",
            "do grupo oriental dos Açores", "#Açores"),
})
