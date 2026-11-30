# Receita: Análise isentrópica
# Descrição: Pressão, vento, humidade e função de corrente de Montgomery numa superfície de θ constante.
# Dados: região
# Parâmetro: theta = 300
#
# Adaptado do exemplo «Isentropic Analysis» da galeria MetPy (BSD-3).
#
# theta: a temperatura potencial da superfície, em K (no inverno, 290–300 K anda pela média
# troposfera nas latitudes médias; no verão, 305–315 K).

import warnings

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
from scipy.ndimage import gaussian_filter

import metpy.calc as mpcalc
from metpy.units import units

import receita

theta = float(receita.p.get("theta", 300))

# ---------------------------------------------------------------- 1. Os dados
# Campos em níveis de pressão (todos os do modelo). A humidade específica interpola-se melhor
# do que a relativa; a relativa calcula-se depois, já na superfície isentrópica.
ds = receita.campos(["t", "u", "v", "q", "gh"])
try:
    sp = receita.campos(["sp"])["sp"].metpy.convert_units("hPa")    # para tapar o relevo
except receita.ReceitaErro:
    sp = None

# Suavização horizontal ligeira (σ ≈ 50 km): numa grelha de 0,25° ou mais fina, a superfície
# isentrópica sai cheia de pequenas ondulações que escondem o padrão sinóptico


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


ds = ds.map(lambda campo: suavizar(campo, 50))

# ---------------------------------------------------------------- 2. Para coordenadas θ
# A função encontra, em cada coluna, a pressão onde θ = theta e interpola as outras variáveis
# (em ln p) para essa pressão. Devolve um Dataset com «pressure» e «temperature».
# (o aviso «Interpolation point out of data bounds» só diz que, nalgumas colunas, a
# superfície θ fica fora dos níveis do modelo: esses pontos ficam sem valor)
with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="Interpolation point out of data bounds")
    isent = mpcalc.isentropic_interpolation_as_dataset(
        [theta] * units.kelvin, ds["t"], ds["u"], ds["v"], ds["q"], ds["gh"])
isent = isent.squeeze("isentropic_level")

isent["u"] = isent["u"].metpy.convert_units("knot")
isent["v"] = isent["v"].metpy.convert_units("knot")
isent["rh"] = mpcalc.relative_humidity_from_specific_humidity(
    isent["pressure"], isent["temperature"], isent["q"]).metpy.convert_units("percent")
isent["rh"] = isent["rh"].clip(0, 100)       # a interpolação pode passar ligeiramente dos 100 %

# Função de corrente de Montgomery ψ = cp·T + g·z: o vento geostrófico na superfície θ
# sopra paralelo às isolinhas de ψ (como o vento geostrófico às isóbaras)
msf = mpcalc.montgomery_streamfunction(isent["gh"], isent["temperature"])
msf = msf.metpy.convert_units("m^2/s^2") / 100.0                  # 10² m² s⁻²

# Onde a superfície θ fica abaixo do solo (pressão maior do que a da superfície) não há dados
pres = isent["pressure"].metpy.convert_units("hPa")
abaixo = np.isnan(pres) | ((pres > sp) if sp is not None else False)
pres, msf, rh = pres.where(~abaixo), msf.where(~abaixo), isent["rh"].where(~abaixo)
u, v = isent["u"].where(~abaixo), isent["v"].where(~abaixo)
if int((~abaixo).sum()) == 0:
    raise receita.ReceitaErro(f"A superfície θ = {theta:g} K fica abaixo do solo ou fora dos "
                              "níveis do modelo em toda a região; experimente outro valor.")
print(f"θ = {theta:g} K: pressão entre {float(pres.min()):.0f} e {float(pres.max()):.0f} hPa")

# ---------------------------------------------------------------- 3. Os mapas
lon, lat = isent["longitude"], isent["latitude"]
caixa = receita.contexto.regiao["caixa"]
proj = ccrs.Mercator(central_longitude=(caixa[0] + caixa[1]) / 2)
pc = ccrs.PlateCarree()


def niveis(campo, intervalo):
    lo, hi = float(np.nanmin(campo)), float(np.nanmax(campo))
    return np.arange(np.floor(lo / intervalo) * intervalo, hi + intervalo, intervalo)


def intervalo_redondo(campo, linhas=8):
    """Intervalo 1, 2 ou 5 × 10ⁿ (no mínimo 1) que dá cerca de «linhas» isolinhas."""
    bruto = np.ptp(campo.values[np.isfinite(campo.values)]) / linhas
    base = 10 ** np.floor(np.log10(bruto))
    return max(1, min((k * base for k in (10, 5, 2, 1)), key=lambda x: abs(x - bruto)))


# Altura da figura à medida da região (largura/altura do retângulo em Mercator)
x, y = proj.transform_points(pc, np.array(caixa[:2]), np.array(caixa[2:]))[:, :2].T
aspeto = (y[1] - y[0]) / (x[1] - x[0])
fig, eixos = plt.subplots(1, 2, figsize=(16, 7.6 * aspeto + 1.6),
                          subplot_kw={"projection": proj},
                          layout="constrained")
fig.get_layout_engine().set(rect=(0, 0.02, 1, 0.98))
passo = max(1, max(len(lon), len(lat)) // 18)
f = (slice(None, None, passo), slice(None, None, passo))
for ax in eixos:
    ax.set_extent(caixa, crs=pc)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), linewidth=0.7, zorder=3)
    ax.add_feature(cfeature.BORDERS.with_scale("50m"), linewidth=0.5, linestyle=":", zorder=3)
    # Humidade relativa na superfície (sombreado)
    # (onde a superfície θ está abaixo do solo não há valores e vê-se o fundo cinzento)
    ax.set_facecolor("0.75")
    cf = ax.contourf(lon, lat, rh, np.arange(0, 101, 10), cmap="gist_earth_r", transform=pc,
                     zorder=1)
    # Vento na superfície (barbelas, kt)
    ax.barbs(lon.values[::passo], lat.values[::passo], u.values[f], v.values[f], length=5.5,
             linewidth=0.6, transform=pc, zorder=5)

# (a) Pressão na superfície θ: onde a pressão aumenta, a superfície desce
ax = eixos[0]
cs = ax.contour(lon, lat, pres, niveis(pres, 25), colors="k", linewidths=1.2, transform=pc,
                zorder=4)
ax.clabel(cs, fontsize=8, fmt="%i", inline_spacing=4)
ax.set_title(f"(a) θ = {theta:g} K: pressão (hPa, a cada 25), vento (kt) e HR (%)", loc="left")

# (b) Função de corrente de Montgomery
ax = eixos[1]
intervalo = intervalo_redondo(msf)
cs = ax.contour(lon, lat, msf, niveis(msf, intervalo), colors="k", linewidths=1.2,
                transform=pc, zorder=4)
ax.clabel(cs, fontsize=8, fmt="%g", inline_spacing=4)
ax.set_title(f"(b) θ = {theta:g} K: Montgomery (10² m² s⁻², a cada {intervalo:g}), "
             "vento (kt) e HR (%)", loc="left")

cb = fig.colorbar(cf, ax=eixos, orientation="horizontal", shrink=0.5, aspect=50, pad=0.02)
cb.set_label(f"Humidade relativa na superfície θ = {theta:g} K (%) · cinzento: abaixo do solo ou fora dos níveis")

fig.suptitle(f"Análise isentrópica — {receita.contexto.regiao['nome']} — {receita.subtitulo()}",
             fontsize=14, fontweight="bold")
fig.text(0.995, 0.002, f"Dados: {receita.contexto.fonte_dados} · cálculos MetPy", ha="right",
         va="bottom", fontsize=8, color="0.4")

plt.show()
