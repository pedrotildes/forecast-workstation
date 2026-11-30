# Receita: Meteograma MetPy
# Descrição: Série temporal num ponto: vento e rajada, temperatura e ponto de orvalho, humidade, pressão e precipitação.
# Dados: ponto
# Parâmetro: horas = 120
#
# Adaptado do exemplo «Meteogram» da galeria MetPy (BSD-3).
#
# horas: quantas horas da run, a partir do passo 0 (num caso arquivado é ignorado: usa-se a
# cadeia de análises do evento).

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np

import metpy.calc as mpcalc
from metpy.units import pandas_dataframe_to_unit_arrays

import receita

horas = int(receita.p.get("horas", 120))

# ---------------------------------------------------------------- 1. Os dados
# DataFrame indexado pelo instante de validade (UTC), com as unidades em df.units
df = receita.serie(horas=horas)
for col in ("t2m", "d2m", "u10", "v10", "msl"):
    if col not in df.columns:
        raise receita.ReceitaErro(f"A série deste modelo não tem «{col}».")
d = pandas_dataframe_to_unit_arrays(df)
tempos = df.index.to_pydatetime()

# ---------------------------------------------------------------- 2. Os cálculos
vel = mpcalc.wind_speed(d["u10"], d["v10"]).to("knot")
direcao = mpcalc.wind_direction(d["u10"], d["v10"]).m_as("degree")
t = d["t2m"].to("degC")
td = d["d2m"].to("degC")
hr = mpcalc.relative_humidity_from_dewpoint(d["t2m"], d["d2m"]).m_as("percent")
pnm = d["msl"].to("hPa")
rajada = d["gust"].to("knot") if "gust" in d else None
if rajada is not None:
    # no passo 0 (as análises de um caso) a rajada vem a 0: é «sem valor», não calma
    rajada[rajada.m <= 0] = np.nan * rajada.units

# Precipitação por intervalo: tp é acumulada desde o início da run, por isso a diferença
# entre passos dá a chuva de cada intervalo (só faz sentido numa previsão: num caso, cada
# instante vem de uma run diferente)
chuva = None
if "tp" in d and receita.contexto.fonte == "previsao":
    tp = d["tp"].m_as("mm")
    chuva = np.clip(np.diff(tp, prepend=np.nan), 0, None)

# ---------------------------------------------------------------- 3. A figura
paineis = ["vento", "temperatura", "humidade", "pressao"] + (["chuva"] if chuva is not None else [])
fig, eixos = plt.subplots(len(paineis), 1, figsize=(14, 2.6 * len(paineis) + 1.2), sharex=True,
                          layout="constrained")
fig.get_layout_engine().set(rect=(0, 0.015, 1, 0.985))
ax = dict(zip(paineis, eixos))


def grelha(a):
    a.grid(which="major", axis="both", color="0.6", linestyle="--", linewidth=0.5)


# Vento a 10 m (kt), rajada e direção
a = ax["vento"]
a.plot(tempos, vel.m, color="tab:blue", label="Vento médio a 10 m")
a.fill_between(tempos, vel.m, 0, color="tab:blue", alpha=0.25)
topo = np.nanmax(vel.m)
if rajada is not None and np.isfinite(rajada.m).any():
    a.plot(tempos, rajada.m, ".", color="tab:red", markersize=5, label="Rajada")
    topo = max(topo, np.nanmax(rajada.m))
a.set_ylim(0, 10 * np.ceil(topo / 10 + 0.3))
a.set_ylabel("Vento (kt)")
a2 = a.twinx()
a2.plot(tempos, direcao, ".", color="k", markersize=4, label="Direção (de onde sopra)")
a2.set_ylim(0, 360)
a2.set_yticks([0, 90, 180, 270, 360])
a2.set_yticklabels(["N", "E", "S", "W", "N"])
a2.set_ylabel("Direção")
linhas = a.get_legend_handles_labels()[0] + a2.get_legend_handles_labels()[0]
a.legend(linhas, [x.get_label() for x in linhas], loc="upper left", ncol=3, fontsize=9,
         framealpha=0.9)
grelha(a)

# Temperatura e ponto de orvalho a 2 m (°C); a faixa entre as duas é o défice do ponto de orvalho
a = ax["temperatura"]
a.plot(tempos, t.m, color="tab:red", linewidth=2, label="Temperatura a 2 m")
a.plot(tempos, td.m, color="tab:green", linewidth=2, label="Ponto de orvalho a 2 m")
a.fill_between(tempos, t.m, td.m, color="tab:red", alpha=0.12)
lo, hi = np.nanmin(td.m), np.nanmax(t.m)
a.set_ylim(np.floor(lo / 2) * 2 - 2, np.ceil(hi / 2) * 2 + 2)
a.set_ylabel("°C")
a.legend(loc="upper left", ncol=2, fontsize=9, framealpha=0.9)
grelha(a)

# Humidade relativa (%), calculada a partir de T e Td
a = ax["humidade"]
a.plot(tempos, hr, color="tab:green", label="Humidade relativa a 2 m")
a.fill_between(tempos, hr, 0, color="tab:green", alpha=0.25)
a.set_ylim(0, 105)
a.set_ylabel("HR (%)")
a.legend(loc="lower left", fontsize=9, framealpha=0.9)
grelha(a)

# Pressão ao nível médio do mar (hPa)
a = ax["pressao"]
a.plot(tempos, pnm.m, color="tab:purple", linewidth=2, label="Pressão ao nível médio do mar")
lo, hi = np.nanmin(pnm.m), np.nanmax(pnm.m)
a.set_ylim(np.floor(lo / 4) * 4 - 2, np.ceil(hi / 4) * 4 + 2)
a.set_ylabel("hPa")
a.legend(loc="upper left", fontsize=9, framealpha=0.9)
grelha(a)

# Precipitação por intervalo (barras) e acumulada (linha)
if chuva is not None:
    a = ax["chuva"]
    larg = np.diff(mdates.date2num(tempos), prepend=np.nan)
    a.bar(tempos, chuva, width=-larg, align="edge", color="tab:blue", alpha=0.7,
          label="Precipitação no intervalo")
    a.set_ylabel("mm / intervalo")
    a.set_ylim(0, max(1, np.nanmax(chuva) * 1.2))
    a2 = a.twinx()
    a2.plot(tempos, np.nancumsum(chuva), color="navy", label="Acumulada")
    a2.set_ylim(0, max(1, np.nanmax(np.nancumsum(chuva)) * 1.1))
    a2.set_ylabel("mm acumulados")
    if np.nansum(chuva) < 0.1:
        a.text(0.5, 0.5, "Sem precipitação prevista neste período", transform=a.transAxes,
               ha="center", va="center", fontsize=11, color="0.4")
    linhas = a.get_legend_handles_labels()[0] + a2.get_legend_handles_labels()[0]
    a.legend(linhas, [x.get_label() for x in linhas], loc="upper left", fontsize=9,
             framealpha=0.9)
    grelha(a)

# Eixo do tempo: um rótulo por dia às 00 UTC, marcas a cada 6 h; linha no instante escolhido
for a in eixos:
    a.axvline(receita.contexto.valido, color="0.3", linestyle=":", linewidth=1.2)
a = eixos[-1]
a.xaxis.set_major_locator(mdates.HourLocator(byhour=0))
a.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 6)))
a.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m\n00 UTC"))
a.set_xlim(tempos[0], tempos[-1])

# ---------------------------------------------------------------- 4. Títulos e fonte
pt = receita.contexto.ponto or {}
local = pt.get("nome") or f"{pt.get('lat', 0):.2f}°N {pt.get('lon', 0):.2f}°E"
fig.suptitle(f"Meteograma — {local} ({pt.get('lat', 0):.2f}°N, {pt.get('lon', 0):.2f}°E)\n"
             f"{receita.subtitulo()} · linha pontilhada: instante escolhido", fontsize=13)
fig.text(0.995, 0.002, f"Dados: {receita.contexto.fonte_dados} · cálculos MetPy", ha="right",
         va="bottom", fontsize=8, color="0.4")

print(f"{local}: {len(df)} instantes, de {tempos[0]:%d/%m %H} a {tempos[-1]:%d/%m %H} UTC")
plt.show()
