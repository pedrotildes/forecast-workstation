# Receita: Q-vectors e forçamento
# Descrição: Vetores Q e forçamento vertical −2∇·Q (subida/descida quase-geostrófica) num nível.
# Dados: região
# Parâmetro: nivel = 700 (850, 700, 500)
#
# Adaptado do exemplo «Q-Vector» da galeria MetPy (BSD-3).
#
# Na equação ómega quase-geostrófica, (σ∇² + f₀² ∂²/∂p²) ω = −2∇·Q:
#   −2∇·Q > 0 (os Q convergem) → ω < 0 → movimento ascendente;
#   −2∇·Q < 0 (os Q divergem)  → ω > 0 → movimento descendente.
# Os vetores Q apontam para onde o ar sobe.

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
from scipy.ndimage import gaussian_filter

import metpy.calc as mpcalc
from metpy.units import units

import receita

nivel = int(receita.p.get("nivel", 700))

# ---------------------------------------------------------------- 1. Os dados
ds = receita.campos(["gh", "t"], niveis=[nivel])
gh = ds["gh"].sel(isobaric=nivel)
t = ds["t"].sel(isobaric=nivel)

# ---------------------------------------------------------------- 2. Suavizar
# Q é um produto de derivadas primeiras (∂Vg/∂x·∇T, ∂Vg/∂y·∇T), mas o vento geostrófico já é
# uma derivada da altura e o forçamento −2∇·Q deriva outra vez: no fim há derivadas segundas
# e terceiras de z e segundas de T. Numa grelha de 0,25° ou mais fina isso amplifica o ruído
# das pequenas escalas; filtra-se a altura e a temperatura com um gaussiano de σ ≈ 100 km,
# para ficar só a escala sinóptica.
# Perto das margens da região o filtro e as derivadas são menos fiáveis.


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


gh_s = suavizar(gh, 100)
t_s = suavizar(t, 100)

# ---------------------------------------------------------------- 3. Os cálculos
# Na teoria quase-geostrófica os Q calculam-se com o vento geostrófico, obtido da altura.
# (Para usar o vento do modelo, peça "u" e "v" a receita.campos e suavize-os também.)
ug, vg = mpcalc.geostrophic_wind(gh_s)
qx, qy = mpcalc.q_vector(ug, vg, t_s, nivel * units.hPa)

# Forçamento: −2 ∇·Q, em 10⁻¹⁸ m kg⁻¹ s⁻¹ (as mesmas unidades do produto da aplicação)
forc = -2 * mpcalc.divergence(qx, qy)
forc = forc.metpy.convert_units("m / kg / s") * 1e18

# ---------------------------------------------------------------- 4. O mapa
lon, lat = ds["longitude"], ds["latitude"]
caixa = receita.contexto.regiao["caixa"]
proj = ccrs.Mercator(central_longitude=(caixa[0] + caixa[1]) / 2)
pc = ccrs.PlateCarree()

# Altura da figura à medida da região (largura/altura do retângulo em Mercator)
x, y = proj.transform_points(pc, np.array(caixa[:2]), np.array(caixa[2:]))[:, :2].T
aspeto = (y[1] - y[0]) / (x[1] - x[0])
fig = plt.figure(figsize=(12, 12 * aspeto + 2.8), layout="constrained")
fig.get_layout_engine().set(rect=(0, 0.025, 1, 0.975))     # espaço para a linha da fonte
ax = fig.add_subplot(1, 1, 1, projection=proj)
ax.set_extent(caixa, crs=pc)
ax.add_feature(cfeature.COASTLINE.with_scale("50m"), linewidth=0.8, zorder=3)
ax.add_feature(cfeature.BORDERS.with_scale("50m"), linewidth=0.5, linestyle=":", zorder=3)

# Forçamento sombreado, com escala simétrica em torno de zero
# (intervalo redondo, 1, 2 ou 5 × 10ⁿ, para ~10 cores de cada lado)
lim = float(np.nanpercentile(np.abs(forc), 99))
if not np.isfinite(lim) or lim <= 0:      # campo plano (ou vazio): escala mínima arbitrária
    lim = 1.0
ordem = 10 ** np.floor(np.log10(lim / 10))
dq = ordem * min((1, 2, 5, 10), key=lambda k: abs(k * ordem - lim / 10))
niv = np.arange(-10, 11) * dq
cf = ax.contourf(lon, lat, forc, niv, cmap="RdBu_r", extend="both", transform=pc, zorder=1)
cb = fig.colorbar(cf, ax=ax, orientation="horizontal", pad=0.01, aspect=50, shrink=0.85)
cb.set_label("−2∇·Q (10⁻¹⁸ m kg⁻¹ s⁻¹) · vermelho: forçamento para subida · "
             "azul: para descida")

# Altura geopotencial (dam) e isotérmicas (°C)
z = gh_s.metpy.convert_units("dam")
dz = {850: 3, 700: 3, 500: 6}.get(nivel, 6)
cz = ax.contour(lon, lat, z, np.arange(np.floor(float(z.min()) / dz) * dz, float(z.max()) + dz, dz),
                colors="k", linewidths=1.4, transform=pc, zorder=4)
ax.clabel(cz, fontsize=8, fmt="%i", inline_spacing=3)
tc = t_s.metpy.convert_units("degC")
ct = ax.contour(lon, lat, tc, np.arange(-60, 41, 2), colors="tab:red", linewidths=0.9,
                linestyles="dashed", transform=pc, zorder=4)
ax.clabel(ct, fontsize=7, fmt="%i", inline_spacing=2)

# Vetores Q (um em cada «passo» pontos); a seta de referência mede um valor típico do campo
passo = max(1, max(len(lon), len(lat)) // 22)
f = (slice(None, None, passo), slice(None, None, passo))
qxm = qx.metpy.convert_units("m^2 / kg / s").values[f]
qym = qy.metpy.convert_units("m^2 / kg / s").values[f]
mag = np.hypot(qxm, qym)
ref = float(np.nanpercentile(mag, 90))
ordem = 10 ** np.floor(np.log10(ref))
ref = ordem * min((1, 2, 5, 10), key=lambda k: abs(k * ordem - ref))   # valor redondo
setas = ax.quiver(lon.values[::passo], lat.values[::passo], qxm, qym, transform=pc, zorder=5,
                  scale=ref * 18, width=0.0022, headwidth=4, color="k", alpha=0.85)
expo = int(np.floor(np.log10(ref)))
ax.quiverkey(setas, 0.94, -0.03, ref, f"{ref / 10 ** expo:g}×10$^{{{expo}}}$ m² kg⁻¹ s⁻¹",
             labelpos="W", coordinates="axes", fontproperties={"size": 9})

ax.set_title(f"Vetores Q e −2∇·Q a {nivel} hPa (vento geostrófico, σ = 100 km)\n"
             f"{receita.contexto.regiao['nome']} — {receita.subtitulo()}", loc="left",
             fontsize=12)
ax.text(0, -0.015, f"Linhas pretas: altura geopotencial (dam, a cada {dz}) · "
        "tracejado vermelho: temperatura (°C, a cada 2)", transform=ax.transAxes, va="top",
        fontsize=9)
fig.text(0.995, 0.002, f"Dados: {receita.contexto.fonte_dados} · cálculos MetPy", ha="right",
         va="bottom", fontsize=8, color="0.4")

print(f"−2∇·Q a {nivel} hPa: mínimo {float(forc.min()):.1f}, máximo {float(forc.max()):.1f} "
      "(10⁻¹⁸ m kg⁻¹ s⁻¹)")
plt.show()
