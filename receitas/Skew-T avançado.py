# Receita: Skew-T avançado
# Descrição: Sondagem num ponto com parcela (LCL, LFC, EL), CAPE/CIN sombreados e hodógrafa embutida.
# Dados: ponto
# Parâmetro: observada = não (não, sim)
# Parâmetro: parcela = ML (SB, ML, MU)
#
# Adaptado dos exemplos «Advanced Sounding» e «Hodograph Inset» da galeria MetPy (BSD-3).
#
# observada = não → sondagem do modelo no ponto escolhido (previsão ou caso arquivado);
# observada = sim → radiossonda mais próxima (até 150 km) no instante de validade.
# parcela: SB = à superfície; ML = camada de mistura dos 100 hPa mais baixos;
#          MU = a mais instável dos 300 hPa mais baixos.

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MultipleLocator
from mpl_toolkits.axes_grid1.inset_locator import inset_axes

import metpy.calc as mpcalc
from metpy.plots import Hodograph, SkewT
from metpy.units import pandas_dataframe_to_unit_arrays, units

import receita

observada = str(receita.p.get("observada", "não")).strip().lower() == "sim"
tipo = str(receita.p.get("parcela", "ML")).strip().upper()
if tipo not in ("SB", "ML", "MU"):
    raise receita.ReceitaErro(f"Parcela desconhecida: «{tipo}» (use SB, ML ou MU)")

# ---------------------------------------------------------------- 1. Os dados
# Um DataFrame com uma linha por nível, de baixo para cima, e as unidades em df.units
# (como os dados do Wyoming nos exemplos da galeria).
df = receita.sondagem(observada=observada)
unidades = df.units
origem = df.attrs.get("origem", "")
df = df.dropna(subset=["pressure", "temperature", "dewpoint"]).reset_index(drop=True)
if len(df) < 5:
    raise receita.ReceitaErro("A sondagem tem menos de 5 níveis com temperatura e ponto de orvalho.")

# Colunas → arrays com unidades (pint)
d = pandas_dataframe_to_unit_arrays(df, column_units=unidades)
p, z = d["pressure"], d["height"]
T, Td = d["temperature"], d["dewpoint"]
u, v = d["u_wind"], d["v_wind"]

# ---------------------------------------------------------------- 2. A parcela
# Cada tipo de parcela tem o seu ponto de partida; o perfil da parcela sobe a partir daí
# (adiabática seca até ao LCL, pseudo-adiabática acima).
if tipo == "SB":
    nome_parcela = "parcela à superfície (SB)"
    p0, T0, Td0 = p[0], T[0], Td[0]
    i0 = 0
    cape, cin = mpcalc.surface_based_cape_cin(p, T, Td)
elif tipo == "ML":
    nome_parcela = "parcela da camada de mistura de 100 hPa (ML)"
    p0, T0, Td0 = mpcalc.mixed_parcel(p, T, Td, depth=100 * units.hPa)
    i0 = 0
    # Nota: mixed_layer_cape_cin calcula CAPE/CIN com o ambiente da camada de mistura também
    # misturado; o sombreado e o LFC/EL abaixo usam o ambiente original. Os números da caixa e
    # as áreas sombreadas podem por isso diferir um pouco na parcela ML.
    cape, cin = mpcalc.mixed_layer_cape_cin(p, T, Td, depth=100 * units.hPa)
else:
    nome_parcela = "parcela mais instável dos 300 hPa inferiores (MU)"
    p0, T0, Td0, i0 = mpcalc.most_unstable_parcel(p, T, Td, depth=300 * units.hPa)
    cape, cin = mpcalc.most_unstable_cape_cin(p, T, Td, depth=300 * units.hPa)

# Níveis da parcela: do ponto de partida para cima
pp, Tp_env, Tdp_env = p[i0:], T[i0:], Td[i0:]
perfil = mpcalc.parcel_profile(pp, T0, Td0).to("degC")

# Níveis característicos: condensação (LCL), convecção livre (LFC) e equilíbrio (EL)
p_lcl, T_lcl = mpcalc.lcl(p0, T0, Td0)
p_lfc, T_lfc = mpcalc.lfc(pp, Tp_env, Tdp_env, perfil, dewpoint_start=Td0)
p_el, T_el = mpcalc.el(pp, Tp_env, Tdp_env, perfil)

# Outros índices para a caixa de texto
li = np.atleast_1d(mpcalc.lifted_index(pp, Tp_env, perfil).m_as("delta_degC"))[0]
pw = mpcalc.precipitable_water(p, Td).m_as("mm")
vento = np.isfinite(u.m) & np.isfinite(v.m)
try:
    us, vs = mpcalc.bulk_shear(p[vento], u[vento], v[vento], height=z[vento],
                               depth=6 * units.km)
    cis06 = float(mpcalc.wind_speed(us, vs).m_as("knot"))
except ValueError:            # sondagem que não chega aos 6 km
    cis06 = np.nan

# ---------------------------------------------------------------- 3. O diagrama
fig = plt.figure(figsize=(10, 10))
skew = SkewT(fig, rotation=45)

# Linhas de referência: adiabáticas secas, pseudo-adiabáticas e razão de mistura
skew.plot_dry_adiabats(linewidth=0.8, alpha=0.35)
skew.plot_moist_adiabats(linewidth=0.8, alpha=0.35)
skew.plot_mixing_lines(linewidth=0.8, alpha=0.45)
# Isotérmica de 0 °C (no Skew-T as isotérmicas são inclinadas)
skew.ax.axvline(0, color="c", linestyle="--", linewidth=1.5)

# Temperatura, ponto de orvalho e parcela
skew.plot(p, T, "r", linewidth=2.2, label="Temperatura")
skew.plot(p, Td, "g", linewidth=2.2, label="Ponto de orvalho")
skew.plot(pp, perfil, "k", linewidth=1.8, label=f"Parcela {tipo}")

# CAPE (vermelho) e CIN (azul) entre o ambiente e a parcela
skew.shade_cape(pp, Tp_env, perfil)
skew.shade_cin(pp, Tp_env, perfil, Tdp_env)

# Barbelas a cada ~50 hPa (uma sondagem observada tem centenas de níveis)
alvo = np.arange(1050, 99, -50) * units.hPa
idx = np.unique(mpcalc.resample_nn_1d(p, alvo))
idx = [i for i in idx if vento[i] and p[i] > 100 * units.hPa]
skew.plot_barbs(p[idx], u[idx], v[idx], length=6.5)

# LCL, LFC e EL na curva da parcela
for nome, pn, Tn in (("LCL", p_lcl, T_lcl), ("LFC", p_lfc, T_lfc), ("EL", p_el, T_el)):
    if np.isfinite(pn.m):
        skew.plot(pn, Tn, "ko", markersize=6, markerfacecolor="w" if nome != "LCL" else "k")
        skew.ax.annotate(f"{nome} {pn.m_as('hPa'):.0f} hPa", (Tn.m_as("degC"), pn.m_as("hPa")),
                         xytext=(9, 0), textcoords="offset points", va="center",
                         fontsize=9, fontweight="bold",
                         bbox=dict(boxstyle="round,pad=0.15", fc="w", ec="none", alpha=0.8))

skew.ax.set_ylim(1050, 100)
skew.ax.set_xlim(-40, 50)
skew.ax.set_xlabel("Temperatura (°C)")
skew.ax.set_ylabel("Pressão (hPa)")
# Legenda por cima do diagrama, para não tapar a parte baixa da sondagem
skew.ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, fontsize=9, frameon=False,
               borderaxespad=0.2)

# Caixa com os índices
def fmt(q, fmt_, un=""):
    return "—" if not np.isfinite(q) else f"{q:{fmt_}}{un}"


linhas = [
    f"CAPE  {fmt(cape.m_as('J/kg'), '.0f', ' J/kg')}",
    f"CIN   {fmt(cin.m_as('J/kg'), '.0f', ' J/kg')}",
    f"LCL   {fmt(p_lcl.m_as('hPa'), '.0f', ' hPa')}",
    f"LFC   {fmt(p_lfc.m_as('hPa'), '.0f', ' hPa')}",
    f"EL    {fmt(p_el.m_as('hPa'), '.0f', ' hPa')}",
    f"LI    {fmt(li, '+.1f', ' °C')}",
    f"PW    {fmt(pw, '.0f', ' mm')}",
    f"Cis. 0–6 km {fmt(cis06, '.0f', ' kt')}",
]
skew.ax.text(0.02, 0.02, "\n".join(linhas), transform=skew.ax.transAxes, va="bottom",
             ha="left", family="monospace", fontsize=9.5, zorder=10,
             bbox=dict(boxstyle="round", fc="w", ec="0.6", alpha=0.95))

# ---------------------------------------------------------------- 4. A hodógrafa
# Vento nos 10 km mais baixos, colorido pela altura acima do solo
agl = (z - z[0]).to("km")
m = vento & (agl <= 10 * units.km)
ax_hod = inset_axes(skew.ax, "33%", "33%", loc="upper right", borderpad=3)
vmax = float(np.nanmax(mpcalc.wind_speed(u[m], v[m]).m_as("knot"))) if m.any() else 20
alcance = max(20, 10 * np.ceil(vmax / 10 + 0.5))
h = Hodograph(ax_hod, component_range=alcance)
anel = 10 if alcance <= 40 else (20 if alcance <= 80 else 25)     # kt entre anéis
h.add_grid(increment=anel, linewidth=0.6)
for eixo in (ax_hod.xaxis, ax_hod.yaxis):
    eixo.set_major_locator(MultipleLocator(2 * anel))
if m.sum() >= 2:
    h.plot_colormapped(u[m], v[m], agl[m], intervals=np.array([0, 1, 3, 6, 10]) * units.km,
                       colors=["tab:red", "tab:orange", "tab:olive", "tab:cyan"], linewidth=2.5)
ax_hod.set_title("Hodógrafa (kt)", fontsize=9)
# legenda das cores (altura acima do solo)
for k, (txt, cor) in enumerate(zip(["0–1 km", "1–3 km", "3–6 km", "6–10 km"],
                                   ["tab:red", "tab:orange", "tab:olive", "tab:cyan"])):
    ax_hod.text(0.03, 0.97 - 0.075 * k, txt, color=cor, transform=ax_hod.transAxes,
                fontsize=7.5, fontweight="bold", va="top")
ax_hod.tick_params(labelsize=7)
ax_hod.set_facecolor("white")

# ---------------------------------------------------------------- 5. Títulos e fonte
pt = receita.contexto.ponto or {}
local = pt.get("nome") or f"{pt.get('lat', 0):.2f}°N {pt.get('lon', 0):.2f}°E"
if observada:
    subtitulo = f"{origem} · {receita.contexto.valido:%d/%m/%Y %H} UTC"
    fonte = "Radiossonda observada (arquivo da aplicação, Univ. of Wyoming ou NOAA IGRA)"
else:
    subtitulo = receita.subtitulo()
    fonte = receita.contexto.fonte_dados
ax = skew.ax
ax.text(0, 1.095, f"Sondagem — {local}", transform=ax.transAxes, fontsize=15, fontweight="bold")
ax.text(0, 1.06, f"{subtitulo}  ·  {nome_parcela}", transform=ax.transAxes, fontsize=10,
        color="0.25")
ax.text(1, -0.1, f"Dados: {fonte} · cálculos MetPy", transform=ax.transAxes, ha="right",
        fontsize=8, color="0.4")

print(f"{local}: CAPE {cape.m_as('J/kg'):.0f} J/kg, CIN {cin.m_as('J/kg'):.0f} J/kg "
      f"({nome_parcela})")
plt.show()
