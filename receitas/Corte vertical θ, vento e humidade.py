# Receita: Corte vertical θ, vento e humidade
# Descrição: Corte A→B com temperatura potencial, humidade relativa, vento normal ao corte e barbelas.
# Dados: linha
#
# Adaptado do exemplo «Cross Section Analysis» da galeria MetPy (BSD-3).

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, NullFormatter, NullLocator

import metpy.calc as mpcalc
from metpy.interpolate import cross_section

import receita

# ---------------------------------------------------------------- 1. Os dados
# Campos 3-D numa caixa que contém a linha A→B (todos os níveis do modelo)
ds = receita.campos(["t", "u", "v", "r", "gh"])

# A pressão à superfície serve para pintar o relevo; um caso arquivado pode não a ter
try:
    sp = receita.campos(["sp"])["sp"]
except receita.ReceitaErro:
    sp = None

# ---------------------------------------------------------------- 2. O corte
# Como no exemplo da galeria: cross_section(dados, início, fim), com (lat, lon)
corte = cross_section(ds, receita.linha_inicio, receita.linha_fim, steps=120)
corte = corte.set_coords(("latitude", "longitude"))
inicio, fim = receita.linha_inicio, receita.linha_fim

# Temperatura potencial, vento em nós e componentes tangencial / normal ao corte
corte["theta"] = mpcalc.potential_temperature(corte["isobaric"], corte["t"])
# Alguns modelos (ECMWF) dão a HR em relação ao gelo abaixo de 0 °C, que passa dos 100 %
corte["r"] = corte["r"].clip(0, 100)
corte["u"] = corte["u"].metpy.convert_units("knot")
corte["v"] = corte["v"].metpy.convert_units("knot")
corte["vt"], corte["vn"] = mpcalc.cross_section_components(corte["u"], corte["v"])

# Eixo horizontal: distância a A (km) ao longo do arco de círculo máximo
la = np.radians(corte["latitude"].values)
lo = np.radians(corte["longitude"].values)
passo = 2 * np.arcsin(np.sqrt(np.sin(np.diff(la) / 2) ** 2
                              + np.cos(la[:-1]) * np.cos(la[1:]) * np.sin(np.diff(lo) / 2) ** 2))
dist = np.concatenate([[0], np.cumsum(passo)]) * 6371.0
pres = corte["isobaric"].values
topo = max(150.0, float(pres.min()))

# ---------------------------------------------------------------- 3. A figura
fig = plt.figure(figsize=(15, 7.5))
ax = fig.add_axes([0.06, 0.24, 0.62, 0.64])

# Humidade relativa (sombreado)
# (castanho = seco, verde = húmido)
cf = ax.contourf(dist, pres, corte["r"], levels=np.arange(0, 101, 10), cmap="BrBG")
cb = fig.colorbar(cf, cax=fig.add_axes([0.12, 0.115, 0.5, 0.025]), orientation="horizontal")
cb.set_label("Humidade relativa (%)")

# Vento normal ao corte (kt), a cada 10 kt: + sopra para a esquerda de A→B (vem da direita)
# e entra na figura; − sopra para a direita e sai da figura (Lisboa→Madrid: + é vento de sul)
vn = corte["vn"].values
lim = max(10, 10 * np.ceil(np.nanmax(np.abs(vn)) / 10))
for sinal, cor, estilo in ((1, "red", "solid"), (-1, "blue", "dashed")):
    niv_vn = sinal * np.arange(10, lim + 1, 10)
    cn = ax.contour(dist, pres, vn, levels=np.sort(niv_vn), colors=cor, linestyles=estilo,
                    linewidths=1.5)
    ax.clabel(cn, fontsize=8, fmt="%i", inline_spacing=4)

# Temperatura potencial (K), a cada 3 K, com rótulos alternados
th = ax.contour(dist, pres, corte["theta"], levels=np.arange(240, 450, 3), colors="k",
                linewidths=1.0)
th.clabel(th.levels[::2], fontsize=8, colors="k", inline=True, inline_spacing=6, fmt="%i")

# Barbelas do vento real (norte para cima, como num mapa), sem as amontoar
cada = max(1, len(dist) // 25)
alvo = (1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150)
niv = [i for i, p in enumerate(pres) if p >= topo and p in alvo]
ax.barbs(dist[::cada], pres[niv], corte["u"].values[niv][:, ::cada],
         corte["v"].values[niv][:, ::cada], length=6, linewidth=0.7, color="0.15")

# Relevo: pinta-se abaixo da pressão à superfície do modelo
if sp is not None:
    psup = cross_section(sp.to_dataset(), inicio, fim, steps=120)["sp"]
    psup = psup.metpy.convert_units("hPa").values
    ax.fill_between(dist, psup, 1050, color="0.45", zorder=5)

# Eixo vertical em logaritmo da pressão, 1000 hPa em baixo
ax.set_yscale("log")
ax.set_ylim(1020, topo)
ticks = [p for p in (1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100) if p >= topo]
ax.yaxis.set_major_locator(FixedLocator(ticks))
ax.yaxis.set_minor_locator(NullLocator())
ax.yaxis.set_minor_formatter(NullFormatter())
ax.set_yticklabels([str(p) for p in ticks])
ax.set_ylabel("Pressão (hPa)")
ax.set_xlim(0, dist[-1])
ax.set_xlabel("Distância a A (km)")

# Nomes de A e B nas pontas
linha = receita.contexto.linha
nome_a = linha["a"].get("nome") or "A"
nome_b = linha["b"].get("nome") or "B"
ax.text(0, -0.075, f"A: {nome_a}", transform=ax.transAxes, fontweight="bold", va="top")
ax.text(1, -0.075, f"B: {nome_b}", transform=ax.transAxes, fontweight="bold", va="top",
        ha="right")

ax.set_title(f"Corte vertical {nome_a} → {nome_b}\n{receita.subtitulo()}", loc="left",
             fontsize=12)

# ---------------------------------------------------------------- 4. O mapa do percurso
caixa = [float(ds.longitude.min()), float(ds.longitude.max()),
         float(ds.latitude.min()), float(ds.latitude.max())]
proj = ccrs.Mercator(central_longitude=(caixa[0] + caixa[1]) / 2)
mapa = fig.add_axes([0.71, 0.44, 0.28, 0.44], projection=proj)
mapa.set_extent(caixa, crs=ccrs.PlateCarree())
mapa.add_feature(cfeature.LAND.with_scale("50m"), facecolor="0.93")
mapa.add_feature(cfeature.COASTLINE.with_scale("50m"), linewidth=0.6)
mapa.add_feature(cfeature.BORDERS.with_scale("50m"), linewidth=0.4, linestyle=":")
z500 = ds["gh"].sel(isobaric=500, method="nearest").metpy.convert_units("dam")
cz = mapa.contour(ds.longitude, ds.latitude, z500, levels=np.arange(480, 600, 3),
                  colors="tab:purple", linewidths=1, transform=ccrs.PlateCarree())
mapa.clabel(cz, fontsize=7, fmt="%i")
mapa.plot(corte["longitude"], corte["latitude"], "k-", linewidth=2,
          transform=ccrs.Geodetic())
for (la_, lo_), letra in ((inicio, "A"), (fim, "B")):
    mapa.plot(lo_, la_, "ko", transform=ccrs.PlateCarree())
    mapa.text(lo_ + 0.3, la_ + 0.3, letra, fontweight="bold", transform=ccrs.PlateCarree())
mapa.set_title("Percurso e altura dos 500 hPa (dam)", fontsize=9)

# Legenda em texto
fig.text(0.71, 0.38,
         "Sombreado: humidade relativa (%)\n"
         "Linhas pretas: temperatura potencial θ (K)\n"
         "Vento normal ao corte (kt), a cada 10 kt:\n"
         "   vermelho (+): entra na figura\n"
         "   azul tracejado (−): sai da figura\n"
         "Barbelas: vento (kt), norte para cima\n"
         "Cinzento: relevo do modelo",
         va="top", fontsize=9, linespacing=1.5)
fig.text(0.99, 0.01, f"Dados: {receita.contexto.fonte_dados} · cálculos MetPy", ha="right",
         fontsize=8, color="0.4")

plt.show()
