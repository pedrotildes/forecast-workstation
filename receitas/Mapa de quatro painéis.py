# Receita: Mapa de quatro painéis
# Descrição: Jato a 300 hPa, vorticidade absoluta a 500 hPa, temperatura e vento a 850 hPa, pressão e espessura.
# Dados: região
#
# Adaptado do exemplo «Four Panel Map» da galeria MetPy (BSD-3).

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
from scipy.ndimage import gaussian_filter

import metpy.calc as mpcalc

import receita

# ---------------------------------------------------------------- 1. Os dados
# Um xarray.Dataset com as variáveis pedidas, unidades e CRS (metpy.calc funciona logo).
ds = receita.campos(["gh", "u", "v", "t", "msl"], niveis=[1000, 850, 500, 300])
lon, lat = ds["longitude"], ds["latitude"]


def suavizar(campo, sigma_km):
    """Filtro gaussiano horizontal com desvio-padrão de sigma_km nas duas direções.
    Em pontos de grelha, σ é maior em longitude, porque os meridianos se aproximam com a
    latitude (cos φ); sem isso, longe do equador ficam riscas norte-sul nos campos derivados."""
    dlat = abs(float(campo.latitude[1] - campo.latitude[0]))
    dlon = abs(float(campo.longitude[1] - campo.longitude[0]))
    cos_lat = np.cos(np.radians(float(np.abs(campo.latitude).mean())))
    sigma = (0,) * (campo.ndim - 2) + (sigma_km / (111.0 * dlat),
                                       sigma_km / (111.0 * dlon * cos_lat))
    return campo.copy(data=gaussian_filter(campo.values, sigma, mode="nearest"))


def niveis(campo, intervalo):
    """Valores dos contornos, múltiplos de «intervalo», que cobrem o campo."""
    lo, hi = float(np.nanmin(campo)), float(np.nanmax(campo))
    return np.arange(np.floor(lo / intervalo) * intervalo, hi + intervalo, intervalo)


# 300 hPa: velocidade do vento (kt) e altura (dam)
vel300 = mpcalc.wind_speed(ds["u"].sel(isobaric=300), ds["v"].sel(isobaric=300))
vel300 = vel300.metpy.convert_units("knot")
z300 = suavizar(ds["gh"].sel(isobaric=300), 50).metpy.convert_units("dam")

# 500 hPa: vorticidade absoluta (10⁻⁵ s⁻¹) com o vento suavizado (as derivadas amplificam o
# ruído da grelha fina) e altura (dam)
u500 = suavizar(ds["u"].sel(isobaric=500), 50)
v500 = suavizar(ds["v"].sel(isobaric=500), 50)
vort500 = mpcalc.absolute_vorticity(u500, v500) * 1e5
z500 = suavizar(ds["gh"].sel(isobaric=500), 50).metpy.convert_units("dam")

# 850 hPa: temperatura (°C) e vento (kt)
t850 = suavizar(ds["t"].sel(isobaric=850), 25).metpy.convert_units("degC")
u850 = ds["u"].sel(isobaric=850).metpy.convert_units("knot")
v850 = ds["v"].sel(isobaric=850).metpy.convert_units("knot")

# Superfície: pressão ao nível médio do mar (hPa) e espessura 1000–500 hPa (dam)
pnm = suavizar(ds["msl"], 25).metpy.convert_units("hPa")
espessura = (ds["gh"].sel(isobaric=500) - ds["gh"].sel(isobaric=1000))
espessura = suavizar(espessura, 50).metpy.convert_units("dam")

# ---------------------------------------------------------------- 2. Os mapas
# Dados em lat/lon (PlateCarree); mapa em Mercator, onde a caixa da região é um retângulo
# (numa Lambert cónica ficariam cantos sem dados).
caixa = receita.contexto.regiao["caixa"]          # (lon0, lon1, lat0, lat1)
proj = ccrs.Mercator(central_longitude=(caixa[0] + caixa[1]) / 2)
pc = ccrs.PlateCarree()

# Intervalos das isolinhas: os habituais (12 e 6 dam, 4 hPa) numa região grande; metade numa
# região pequena como a Península, senão ficam só duas ou três linhas no mapa
pequena = (caixa[1] - caixa[0]) < 30
dz300, dz500, dp = (6, 3, 2) if pequena else (12, 6, 4)

# Altura da figura à medida da região (largura/altura do retângulo em Mercator)
x, y = proj.transform_points(pc, np.array(caixa[:2]), np.array(caixa[2:]))[:, :2].T
aspeto = (y[1] - y[0]) / (x[1] - x[0])
fig, eixos = plt.subplots(2, 2, figsize=(16, 15.2 * aspeto + 2.4),
                          subplot_kw={"projection": proj},
                          layout="constrained")
fig.get_layout_engine().set(rect=(0, 0.02, 1, 0.98))     # espaço para a linha da fonte
eixos = eixos.ravel()
for ax in eixos:
    ax.set_extent(caixa, crs=pc)
    ax.add_feature(cfeature.LAND.with_scale("50m"), facecolor="0.96", zorder=0)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), linewidth=0.7, zorder=3)
    ax.add_feature(cfeature.BORDERS.with_scale("50m"), linewidth=0.5, linestyle=":", zorder=3)


def contornos(ax, campo, intervalo, **kw):
    """Isolinhas pretas com rótulos inteiros."""
    kw = {"colors": "k", "linewidths": 1.3, **kw}
    c = ax.contour(lon, lat, campo, niveis(campo, intervalo), transform=pc, zorder=4, **kw)
    ax.clabel(c, fontsize=8, inline=True, inline_spacing=2, fmt="%i", rightside_up=True)
    return c


def barbelas(ax, u, v, n=16, **kw):
    """Barbelas (kt) numa grelha de ~n × n, para não as amontoar."""
    passo = max(1, max(len(lon), len(lat)) // n)
    f = (slice(None, None, passo), slice(None, None, passo))
    ax.barbs(lon.values[::passo], lat.values[::passo], u.values[f], v.values[f],
             length=5.5, linewidth=0.6, transform=pc, zorder=5, **kw)


def barra(cf, ax, texto):
    cb = fig.colorbar(cf, ax=ax, orientation="horizontal", shrink=0.8, pad=0.02, aspect=40)
    cb.set_label(texto)


# (a) Jato a 300 hPa
ax = eixos[0]
cf = ax.contourf(lon, lat, vel300, np.arange(40, 201, 10), cmap="BuPu", extend="max",
                 transform=pc, zorder=1)
contornos(ax, z300, dz300)
barbelas(ax, ds["u"].sel(isobaric=300).metpy.convert_units("knot"),
         ds["v"].sel(isobaric=300).metpy.convert_units("knot"), n=12, color="0.35")
ax.set_title("(a) 300 hPa: vento (kt) e altura geopotencial (dam)", loc="left")
barra(cf, ax, "Velocidade do vento a 300 hPa (kt)")

# (b) Vorticidade absoluta a 500 hPa
ax = eixos[1]
# Branco = parâmetro de Coriolis médio da região (vorticidade relativa ≈ 0): vermelho é
# ciclónico (ζ > 0), azul é anticiclónico (ζ < 0)
f_medio = float(mpcalc.coriolis_parameter(np.radians(float(lat.mean()))).m_as("1/s")) * 1e5
norma = mcolors.TwoSlopeNorm(vcenter=f_medio, vmin=-4, vmax=36)
cf = ax.contourf(lon, lat, vort500, np.arange(-4, 37, 2), cmap="RdBu_r", norm=norma,
                 extend="both", transform=pc, zorder=1)
contornos(ax, z500, dz500)
ax.set_title("(b) 500 hPa: vorticidade absoluta e altura geopotencial (dam)", loc="left")
barra(cf, ax, f"Vorticidade absoluta a 500 hPa (10⁻⁵ s⁻¹) · branco: f ≈ {f_medio:.1f}")

# (c) Temperatura e vento a 850 hPa
ax = eixos[2]
cf = ax.contourf(lon, lat, t850, np.arange(-24, 31, 2), cmap="RdYlBu_r", extend="both",
                 transform=pc, zorder=1)
c0 = ax.contour(lon, lat, t850, [0], colors="b", linewidths=1.6, transform=pc, zorder=4)
ax.clabel(c0, fmt="0 °C", fontsize=8)
barbelas(ax, u850, v850)
ax.set_title("(c) 850 hPa: temperatura (°C) e vento (kt)", loc="left")
barra(cf, ax, "Temperatura a 850 hPa (°C)")

# (d) Pressão ao nível médio do mar e espessura 1000–500 hPa
ax = eixos[3]
cf = ax.contourf(lon, lat, espessura, np.arange(498, 595, 6), cmap="RdYlBu_r", extend="both",
                 transform=pc, zorder=1, alpha=0.85)
contornos(ax, pnm, dp)
c546 = ax.contour(lon, lat, espessura, [546], colors="w", linewidths=1.5, linestyles="--",
                  transform=pc, zorder=4)
ax.set_title("(d) Pressão ao nível médio do mar (hPa) e espessura 1000–500 hPa", loc="left")
barra(cf, ax, "Espessura 1000–500 hPa (dam) · tracejado branco: 546 dam")

# ---------------------------------------------------------------- 3. Títulos e fonte
fig.suptitle(f"{receita.contexto.regiao['nome']} — {receita.subtitulo()}", fontsize=15,
             fontweight="bold")
fig.text(0.995, 0.002, f"Dados: {receita.contexto.fonte_dados} · cálculos MetPy", ha="right",
         va="bottom", fontsize=8, color="0.4")

plt.show()
