"""Figures of an alert event (sent to Telegram and shown in the app's «Avisos» tab).
(Rain in 1 h: the ensemble is the DWD ICON-EU-EPS — the global ICON-EPS in the Azores — 40
members, instead of the ECMWF ENS.
Thunderstorms: the value is the severe-storm index of storms.py, in m²/s². Fog: hours of
consecutive fog-regime days, fog.py; no plume.)

1. probability map — ENS probability of reaching the orange criterion (peak of the
   event days), confirmed areas outlined, the probability of each area written on it;
2. «valor alto provável» — 90th percentile of the 50 members (10th for cold);
3. members per day — box plots of the area value per day, thresholds and the
   deterministic models;
4. plume (wind and rain) — the 50 members every 3 h in the area with the highest chance;
5. trend — the probability in the successive ENS runs (how certainty built up);
6. deterministic models side by side — IFS, AIFS, GFS, ICON-EU on the peak day;
7. synoptic context — IFS pressure, precipitation and wind (or 850 hPa temperature).
"""
from __future__ import annotations

import datetime as dt
import io
import json
import warnings
from pathlib import Path
from functools import lru_cache

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ..config import ALERTS_DIR
from ..maps.render import render_job
from ..maps.styles import Fill, _interp
from ..models import MODELS, FieldUnavailable
from ..regions import CITIES, REGIONS
from . import criteria as C
from .areas import areas, by_code, district_geometry
from .detect import DOMAIN, RUNS_DIR, pointset
from .messages import MODEL_SHORT, alt_text, fmt_day, fmt_days, fmt_run, icon_name, pct, src_run, unit

# 1-h rain: the hours not fetched (no member near the threshold) are NaN in the series
warnings.filterwarnings("ignore", "All-NaN slice encountered", RuntimeWarning)

FIG_DIR = ALERTS_DIR / "figs"
H = dt.timedelta(hours=1)
REGION_OF = {"continente": "portugal", "madeira": "madeira", "acores": "azores"}
LEVEL_COLOR = {"vermelho": "#d00000", "laranja": "#f77f00", "vigilancia": "#555555", None: "#555555"}
MODEL_COLOR = {"ecmwf": "#1d3557", "aifs": "#6a4c93", "gfs": "#2a9d8f", "icon_eu": "#e76f51",
               "ifs_wave": "#1d3557", "gfs_wave": "#2a9d8f"}
WAVE_FILL = Fill([1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 6, 7, 8, 9, 10, 12],
                 _interp(["#e0f3f8", "#abd9e9", "#74add1", "#4575b4", "#91cf60", "#fee08b", "#fdae61",
                          "#f46d43", "#d73027", "#a50026", "#7a0177", "#49006a"], 14),
                 extend="max", over="#000000", transparent_under=True)
SNOW_FILL = Fill([1, 2, 4, 6, 10, 15, 20, 30, 40, 50, 75, 100],
                 _interp(["#dff1ff", "#a6d8f7", "#5fb4ef", "#2b7bd6", "#1f4fa8", "#5b3fb5",
                          "#9b3fb5", "#cf3f9c", "#ef6f9f", "#ffb3d9"], 11),
                 extend="max", over="#4a0033", transparent_under=True)
PROB_FILL = Fill([10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
                 _interp(["#fff3b0", "#ffd166", "#f8961e", "#f3722c", "#e63946", "#9d0208",
                          "#6a040f", "#3c096c"], 9), extend="neither", transparent_under=True)
STORM_FILL = Fill([200, 300, 400, 500, 600, 700, 800, 900, 1000, 1200, 1500, 2000, 2500],
                  _interp(["#e8f4d9", "#bfe3a0", "#7fc97f", "#ffe680", "#ffbf47", "#ff8c1a",
                           "#f05a28", "#d7191c", "#a50f50", "#7a0177", "#4a1486"], 12),
                  extend="max", over="#1a0033", transparent_under=True)
FOG_FILL = Fill([24, 48, 72, 96, 120, 144],
                _interp(["#e3e7ee", "#b9c3d3", "#f4b183", "#e76f51", "#9d0208", "#5a0a1f"], 6),
                extend="max", over="#2b0510", transparent_under=True)
VAR_OF = {"vento": "gust", "chuva": "precip", "calor": "tmax_day", "frio": "tmin_day", "mar": "swh",
          "neve": "precip", "chuva1h": "precip", "trovoada": "mucape", "nevoeiro": "t2m"}
HOW = {"vento": "max", "chuva": "max", "calor": "max", "frio": "min", "mar": "max", "neve": "max",
       "chuva1h": "max", "trovoada": "max", "nevoeiro": "max"}
FILL_OF = {"mar": WAVE_FILL, "neve": SNOW_FILL, "trovoada": STORM_FILL, "nevoeiro": FOG_FILL}
FOG_WHAT = "horas seguidas de nevoeiro persistente (dias seguidos do regime de nevoeiro × 24 h)"
STORM_WHAT = "índice de tempestade severa √(2·CAPE) × cisalhamento 925–500 hPa (m²/s²), onde há precipitação"
SNOW_ALT = "em 24 h, à altitude representativa de cada distrito (1000 m fora de Portugal)"
FOOT = "Dados: © ECMWF Open Data (CC BY 4.0), NOAA GFS, DWD ICON-EU · Critérios de aviso: IPMA"
FOOT_SEA = "Dados: © ECMWF Open Data (CC BY 4.0, ondas: ensemble e IFS), NOAA GFS-Wave · Critérios de aviso: IPMA"
FOOT_RAIN1 = "Dados: © DWD (ICON-EU-EPS, ICON-EPS e ICON-EU, dados abertos), NOAA GFS · Critérios de aviso: IPMA"


def foot(phen: str) -> str:
    return FOOT_SEA if phen == "mar" else FOOT_RAIN1 if phen == "chuva1h" else FOOT


def ev_groups(ev: dict) -> set[str]:
    return {by_code()[c].group for c in ev["areas"]}


def ens_head(ev: dict, z: dict | None = None) -> str:
    """First header line of the ensemble maps: which ensemble, which run."""
    if ev["phen"] == "chuva1h":
        src = str(z["src_run"]) if z is not None and "src_run" in z else ev.get("src_run") or ev["last_run"]
        return f"DWD {icon_name(ev_groups(ev))} (40 membros)   ·   Run {fmt_run(src)}"
    return f"ECMWF ENS (50 membros)   ·   Run {fmt_run(ev['last_run'])}"


def n_members(z: dict, phen: str) -> int:
    k = next((k for k in z if k.startswith("pts_")), None)
    return int(z[k].shape[0]) if k else (40 if phen == "chuva1h" else 50)


# ---------------------------------------------------------------- data
def load_npz(run_iso: str, phen: str) -> dict | None:
    p = RUNS_DIR / dt.datetime.fromisoformat(run_iso).strftime("%Y%m%d%H") / f"{phen}.npz"
    if not p.exists():
        return None
    z = np.load(p)
    return {k: z[k] for k in z.files}


def load_det(run_iso: str, phen: str) -> dict:
    p = RUNS_DIR / dt.datetime.fromisoformat(run_iso).strftime("%Y%m%d%H") / f"{phen}_det.json"
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def area_slices(phen: str = "vento") -> dict[str, slice]:
    return pointset(phen).slices


@lru_cache(maxsize=8)
def _area_grid(sig) -> np.ndarray:
    """Area code of every grid node (districts by polygon; islands: nearest town ≤ 0.35°)."""
    import shapely
    lat0, nlat, dlat, lon0, nlon, dlon = sig
    lats, lons = lat0 + np.arange(nlat) * dlat, lon0 + np.arange(nlon) * dlon
    LO, LA = np.meshgrid(lons, lats)
    out = np.full(LA.shape, "", dtype=object)
    for a in areas():
        g = district_geometry(a.code)
        if g is not None:
            out[shapely.contains_xy(g, LO, LA)] = a.code
    towns = [(a.code, la, lo) for a in areas() if a.group != "continente" for _, la, lo in a.towns]
    tl = np.array([[la, lo] for _, la, lo in towns])
    d = np.hypot(LA[..., None] - tl[:, 0], (LO[..., None] - tl[:, 1]) * np.cos(np.radians(LA[..., None])))
    near = d.argmin(-1)
    ok = d.min(-1) <= 0.35
    codes = np.array([c for c, _, _ in towns], dtype=object)
    out[ok & (out == "")] = codes[near[ok & (out == "")]]
    return out


def area_grid(lats, lons) -> np.ndarray:
    sig = (round(float(lats[0]), 4), len(lats), round(float(lats[1] - lats[0]), 5),
           round(float(lons[0]), 4), len(lons), round(float(lons[1] - lons[0]), 5))
    return _area_grid(sig)


FINE = 0.05                                 # ° — grid of the maps painted per area


def fine_grid() -> tuple[np.ndarray, np.ndarray]:
    from .areas import BOX
    lon0, lon1, lat0, lat1 = BOX
    return np.arange(lat0, lat1 + 1e-6, FINE), np.arange(lon0, lon1 + 1e-6, FINE)


def area_fill(values: dict[str, float], lats, lons) -> np.ndarray:
    """(ny, nx) the value of each area on its nodes (NaN outside the areas) — for the
    phenomena decided per area, not per point (fog)."""
    ag = area_grid(lats, lons)
    out = np.full(ag.shape, np.nan, np.float32)
    for code, v in values.items():
        out[ag == code] = v
    return out


def threshold_grid(phen: str, lats, lons, region_id: str) -> np.ndarray:
    """(2, ny, nx) orange/red thresholds for the probability map (NaN where not defined)."""
    ny, nx = len(lats), len(lons)
    if phen in ("vento", "chuva", "mar", "neve", "chuva1h", "trovoada", "nevoeiro"):
        az = region_id == "azores"
        t = {"vento": C.GUST_AZORES if az else C.GUST, "chuva": C.RAIN6, "chuva1h": C.RAIN1,
             "mar": C.WAVES_AZORES if az else C.WAVES, "neve": C.snow(0.0), "trovoada": C.STORM,
             "nevoeiro": C.FOG}[phen]
        return np.stack([np.full((ny, nx), t["laranja"]), np.full((ny, nx), t["vermelho"])]).astype(np.float32)
    ag = area_grid(lats, lons)
    out = np.full((2, ny, nx), np.nan, np.float32)
    ac = by_code()
    for code in set(ag.ravel()) - {""}:
        t = C.thresholds(phen, code, ac[code].group)
        m = ag == code
        out[0][m], out[1][m] = t["laranja"], t["vermelho"]
    return out


def _png_size(png: bytes) -> tuple[int, int]:
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


def _fig_png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=fig.dpi, facecolor="white")
    return buf.getvalue()


# ---------------------------------------------------------------- figures
def _labels(ev: dict, region_id: str) -> tuple[list, list]:
    ac = by_code()
    pts, geoms = [], []
    for code, a in ev["areas"].items():
        ar = ac[code]
        if REGION_OF[ar.group] != region_id:
            continue
        col = LEVEL_COLOR[a["status"]]
        name = ar.name.split(" — ")[-1]
        la, lo = pointset("mar").label(code) if ev["phen"] == "mar" else ar.label
        pts.append((lo, la, f"{name}\n{pct(a['p_o'])}", col))
        if a["status"] in ("laranja", "vermelho") and (g := district_geometry(code)) is not None:
            geoms.append((g, col))
    return pts, geoms


def prob_map(ev: dict, z: dict, region_id: str) -> bytes:
    phen = ev["phen"]
    lats, lons = z["lats"], z["lons"]
    thr = threshold_grid(phen, lats, lons, region_id)
    days = [d for d in ev["days"] if f"grid_{d}" in z]
    probs = []
    if phen == "nevoeiro":                  # decided per area: each district painted with its own
        from .fog import fog_points
        codes = fog_points().codes
        best = {c: max(float(np.mean(z[f"lev_{d}"][:, k] >= 1)) for d in days) * 100
                for k, c in enumerate(codes)}
        lats, lons = fine_grid()
        probs.append(area_fill(best, lats, lons))
        days = []
    for d in days:
        g = z[f"grid_{d}"].astype(np.float32)                       # (50, ny, nx)
        if f"levgrid_{d}" in z:                                    # snow: any altitude band
            lev = z[f"levgrid_{d}"] >= 1
        else:
            lev = (g >= thr[0]) if phen != "frio" else (g <= thr[0])
        p = lev.mean(0) * 100
        p[np.isnan(thr[0])] = np.nan
        probs.append(p)
    p = np.minimum(np.nanmax(np.stack(probs), 0), 99.9).astype(np.float32)   # 100 % in the top class
    pts, geoms = _labels(ev, region_id)
    r = REGIONS[region_id]
    what = {"vento": f"rajada ≥ {C.fmt_threshold('vento', (C.GUST_AZORES if region_id == 'azores' else C.GUST)['laranja'])}"
                     + (" (nas áreas: rajada ou vento médio ≥ 75 km/h)" if region_id == "azores" else ""),
            "chuva": "≥ 41 mm em 6 h", "chuva1h": "≥ 21 mm em 1 h", "calor": "Tmáx ≥ limiar laranja do distrito (≥ 48 h no texto)",
            "frio": "Tmín ≤ limiar laranja do distrito",
            "mar": f"ondas (Hs) ≥ {(C.WAVES_AZORES if region_id == 'azores' else C.WAVES)['laranja']:.0f} m",
            "neve": "neve ≥ limiar laranja (6, 11 ou 26 cm em 24 h, conforme a altitude) "
                    "numa das cotas do distrito",
            "trovoada": f"índice de tempestade severa ≥ {C.STORM['laranja']:.0f} m²/s² com precipitação",
            "nevoeiro": "nevoeiro persistente ≥ 72 h (em cada área)"}[phen]
    job = {"region": region_id, "lats": lats, "lons": lons, "layers": [
        {"type": "fill", "var": "t2m", "data": p, "fill_style": PROB_FILL,
         "label": f"Probabilidade (%) de {what} — máximo nos dias do evento"}]
        + ([] if phen == "nevoeiro" else
           [{"type": "contour", "var": "t2m", "data": np.nan_to_num(p), "levels": [50, 80],
             "color": "#222222", "width": 0.9, "labels": False, "extrema": False}])
        + [{"type": "areas", "geoms": geoms},
           {"type": "labels", "points": pts, "size": 8.0}],
        "header": {"left1": ens_head(ev, z),
                   "left2": f"Probabilidade de chegar ao aviso laranja · {fmt_days(ev['days'], True)}",
                   "layers": ("Sombreado e número: em cada área (um dia de nevoeiro quando um ponto o tem) · "
                              "contorno: distrito confirmado" if phen == "nevoeiro" else
                              "Sombreado: em cada ponto · linhas finas: 50 % e 80 % · número: na área "
                              "(algum ponto chega ao laranja) · contorno: distrito confirmado"),
                   "right1": C.PHENOMENA[phen]["name"], "right2": r.name},
        "footer": foot(phen)}
    png, _ = render_job(job)
    return png


def high_map(ev: dict, z: dict, region_id: str) -> bytes:
    phen = ev["phen"]
    peak = _peak_day(ev)
    if f"grid_{peak}" not in z:
        peak = [d for d in ev["days"] if f"grid_{d}" in z][0]
    g = z[f"grid_{peak}"].astype(np.float32)
    q = 10 if phen == "frio" else 90
    if phen == "nevoeiro":                  # per area, as the warning
        from .fog import fog_points
        pts = z[f"pts_{peak}"].astype(np.float32)
        glat, glon = fine_grid()
        arr = area_fill({c: float(np.percentile(pts[:, k], q)) for k, c in enumerate(fog_points().codes)},
                        glat, glon)
    else:
        arr = np.nanpercentile(g, q, axis=0).astype(np.float32)
    var = VAR_OF[phen]
    pts, geoms = _labels(ev, region_id)
    what = {"vento": "rajada máxima do dia (km/h)", "chuva": "maior precipitação em 6 h no dia (mm)",
            "chuva1h": "maior precipitação em 1 h no dia (mm)",
            "calor": "temperatura máxima (°C)", "frio": "temperatura mínima (°C)",
            "mar": "altura significativa das ondas (m)",
            "neve": "neve acumulada (cm) " + SNOW_ALT, "trovoada": STORM_WHAT, "nevoeiro": FOG_WHAT}[phen]
    layers = [{"type": "fill", "var": var,
               "data": arr + 0.5 if phen == "nevoeiro" else arr,      # 72 h in the 72–96 class
               "label": f"Percentil {q} dos {n_members(z, phen)} membros: {what}",
               **({"fill_style": FILL_OF[phen]} if phen in FILL_OF else {})}]
    if phen not in ("mar", "neve"):         # city values: the wave grids have nothing on land
        layers.append({"type": "values", "var": var, "fmt": "%.0f",
                       "data": np.where(arr > 0, arr, np.nan) if phen in ("trovoada", "nevoeiro") else arr})
    layers.append({"type": "areas", "geoms": geoms})
    if phen == "mar":
        layers.append({"type": "labels", "points": pts, "size": 8.0})
    elif phen == "neve":                    # per district: the value at its decisive altitude
        lab = []
        for code, a in ev["areas"].items():
            ar = by_code()[code]
            if REGION_OF[ar.group] != region_id or not a.get("z"):
                continue
            lab.append((ar.label[1], ar.label[0], f"{ar.name.split(' — ')[-1]}\n{a['z']} m: {a['p90']:.0f} cm",
                        LEVEL_COLOR[a["status"]]))
        layers.append({"type": "labels", "points": lab, "size": 8.0})
    jl = fine_grid() if phen == "nevoeiro" else (z["lats"], z["lons"])
    job = {"region": region_id, "lats": jl[0], "lons": jl[1], "layers": layers,
        "header": {"left1": ens_head(ev, z),
                   "left2": f"Valor alto provável: {'só 1 em cada 10 membros abaixo' if phen == 'frio' else 'só 1 em cada 10 membros acima'} · "
                            f"{fmt_day(dt.date.fromisoformat(peak), True)}",
                   "layers": f"Percentil {q} {'do' if phen == 'trovoada' else 'das' if phen == 'nevoeiro' else 'da'} {what} "
                             f"em cada {'área' if phen == 'nevoeiro' else 'ponto'}"
                             + (" · probabilidade de laranja em cada área" if phen == "mar" else
                                " · nos distritos: percentil 90 na cota decisiva" if phen == "neve" else
                                " · valores nas cidades (abaixo de 21 mm, só as horas analisadas)"
                                if phen == "chuva1h" else
                                " · valores nas cidades"),
                   "right1": C.PHENOMENA[phen]["name"], "right2": REGIONS[region_id].name},
        "footer": foot(phen)}
    png, _ = render_job(job)
    return png


def _peak_day(ev: dict) -> str:
    conf = [a for a in ev["areas"].values() if a["status"] in ("laranja", "vermelho")] or list(ev["areas"].values())
    best = max(conf, key=lambda a: (a["p_o"], a["p_r"]))
    return best.get("peak_day") or ev["days"][0]


def _top_areas(ev: dict, n: int = 4) -> list[str]:
    return list(ev["areas"])[:n]


def boxes(ev: dict, z: dict, det: dict) -> bytes:
    phen = ev["phen"]
    sl = area_slices(phen)
    days = [str(d) for d in z["days"]]
    codes = _top_areas(ev, 4)
    n = len(codes)
    fig = Figure(figsize=(11.5, 2.9 * n + 0.9), dpi=100, facecolor="white")
    FigureCanvasAgg(fig)
    u = unit(phen)
    ac = by_code()
    for i, code in enumerate(codes):
        ax = fig.add_subplot(n, 1, i + 1)
        data = []
        if phen == "neve" and ev["areas"][code].get("z"):
            from .snow import snow_points
            k = snow_points().index(code, ev["areas"][code]["z"])
            sl = {**sl, code: slice(k, k + 1)}
        for d in days:
            v = z[f"pts_{d}"].astype(np.float32)[:, sl[code]]
            with np.errstate(all="ignore"):
                data.append(np.nanmax(v, 1) if HOW[phen] == "max" else np.nanmin(v, 1))
        x = np.arange(len(days))
        bp = ax.boxplot(data, positions=x, widths=0.5, whis=(10, 90), showfliers=True, patch_artist=True,
                        medianprops={"color": "#111", "lw": 1.6},
                        flierprops={"marker": ".", "ms": 3, "mfc": "#888", "mec": "none"})
        for b in bp["boxes"]:
            b.set(facecolor="#cfe1f2", edgecolor="#2b4c7e")
        a = ev["areas"][code]
        ax.axhline(a["thr_o"], color="#f77f00", lw=1.6, ls="--")
        ax.axhline(a["thr_r"], color="#d00000", lw=1.6, ls="--")
        for j, (mid, md) in enumerate(sorted(det.items())):
            for k, d in enumerate(days):
                vals = (md.get("days") or {}).get(d)
                if vals is None:
                    continue
                vv = np.array([np.nan if x_ is None else x_ for x_ in vals[sl[code]]], float)
                if not np.isfinite(vv).any():
                    continue
                y = np.nanmax(vv) if HOW[phen] == "max" else np.nanmin(vv)
                ax.plot(k + 0.32 + 0.07 * j, y, marker="D", ms=6, color=MODEL_COLOR.get(mid, "#333"),
                        mec="white", mew=0.6, ls="none", label=MODEL_SHORT.get(mid, mid) if k == 0 or i == 0 else None)
        ev_days = set(ev["days"])
        for k, d in enumerate(days):
            if d in ev_days:
                ax.axvspan(k - 0.45, k + 0.45, color="#fde2c8", alpha=0.45, zorder=0)
        ax.set_xticks(x, [fmt_day(dt.date.fromisoformat(d)) for d in days], fontsize=9)
        ax.set_ylabel(u)
        ax.grid(alpha=0.3, axis="y")
        alt = f" · neve {alt_text(a['z'])}" if phen == "neve" and a.get("z") else ""
        ax.set_title(f"{ac[code].name} — {pct(a['p_o'])} laranja"
                     + (f", {pct(a['p_r'])} vermelho" if a["p_r"] >= 0.05 else "") + alt, loc="left",
                     fontsize=10.5, fontweight="bold")
        h, lab = ax.get_legend_handles_labels()
        uniq = dict(zip(lab, h))
        if uniq and i == 0:
            ax.legend(uniq.values(), uniq.keys(), fontsize=8, loc="upper right", ncol=4, framealpha=0.9)
    fig.suptitle(f"{C.PHENOMENA[phen]['name']}: os {n_members(z, phen)} membros por dia ({unit(phen)}) · run "
                 f"{fmt_run(src_run(ev) if phen == 'chuva1h' else ev['last_run'])}",
                 x=0.01, ha="left", fontsize=12.5, fontweight="bold", color="#0d1b2a")
    fig.text(0.01, 0.005, "Caixas: 25–75 % dos membros, bigodes 10–90 %, pontos: membros extremos · "
             f"tracejado laranja/vermelho: {'limiares do índice' if phen == 'trovoada' else 'limiares IPMA (aqui o vermelho exige nevoeiro que não levanta)' if phen == 'nevoeiro' else 'limiares IPMA'} · "
             "losangos: modelos determinísticos · fundo: dias do evento", fontsize=7.8, color="#555")
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    return _fig_png(fig)


def plume(ev: dict, z: dict) -> bytes | None:
    phen = ev["phen"]
    if phen not in ("vento", "chuva", "mar", "neve", "chuva1h", "trovoada"):
        return None
    sl = area_slices(phen)
    code = _top_areas(ev, 1)[0]
    if phen == "neve" and ev["areas"][code].get("z"):
        from .snow import snow_points
        k = snow_points().index(code, ev["areas"][code]["z"])
        sl = {**sl, code: slice(k, k + 1)}
    run = dt.datetime.fromisoformat(ev["last_run"])
    times, rows = [], []
    for d in [str(x) for x in z["days"]]:
        if f"series_{d}" not in z:
            continue
        s = z[f"series_{d}"].astype(np.float32)[:, :, sl[code]]      # (steps, 50, n)
        tt = [run + int(st) * H for st in z[f"steps_{d}"]]
        if times and tt and tt[0] - times[-1] > 6 * H:                  # day not analysed: break the lines
            rows.append(np.full((1, s.shape[1]), np.nan, np.float32))
            times.append(times[-1] + 3 * H)
        with np.errstate(all="ignore"):
            rows.append(np.nanmax(s, -1))
        times += tt
    if not rows:
        return None
    v = np.concatenate(rows, 0)                                        # (T, 50)
    fig = Figure(figsize=(11.5, 4.6), dpi=100, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    for m in range(v.shape[1]):
        ax.plot(times, v[:, m], color="#7a8ca5", lw=0.6, alpha=0.55)
    q10, q50, q90 = np.nanpercentile(v, [10, 50, 90], axis=1)
    ax.fill_between(times, q10, q90, color="#457b9d", alpha=0.18, label="10–90 % dos membros")
    ax.plot(times, q50, color="#1d3557", lw=2.4, label="mediana")
    a = ev["areas"][code]
    ax.axhline(a["thr_o"], color="#f77f00", lw=1.6, ls="--", label="limiar laranja")
    ax.axhline(a["thr_r"], color="#d00000", lw=1.6, ls="--", label="limiar vermelho")
    import matplotlib.dates as mdates
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %Hh"))
    ax.grid(alpha=0.3)
    ax.set_ylabel(f"{unit(phen)}" + (" em 6 h" if phen == "chuva" else " em 1 h" if phen == "chuva1h" else
                                     " nas 24 h anteriores" if phen == "neve" else
                                     " (0 onde o membro não chove)" if phen == "trovoada" else ""))
    if phen in ("mar", "neve", "chuva1h", "trovoada"):
        ax.set_ylim(bottom=0)
    ax.legend(fontsize=8.5, loc="upper left")
    what = {"vento": "rajada máxima (3 h)", "chuva": "precipitação nas 6 h anteriores",
            "chuva1h": "precipitação em cada hora",
            "mar": "altura significativa das ondas",
            "neve": f"neve nas 24 h anteriores {alt_text(ev['areas'][code].get('z', 1000))}",
            "trovoada": "índice de tempestade severa, de 3 em 3 h"}[phen]
    ax.set_title(f"{by_code()[code].name}: {what}, os {v.shape[1]} membros · run "
                 f"{fmt_run(src_run(ev) if phen == 'chuva1h' else ev['last_run'])}",
                 loc="left", fontsize=11.5, fontweight="bold")
    fig.tight_layout()
    return _fig_png(fig)


def trend(ev: dict, social: bool = False) -> bytes | None:
    """Probability in the successive ENS runs (from the saved signals).

    ``social``: the near-square version for a phone (about 1080×972, no title, larger letters);
    the slide of the publisher carries the title."""
    runs = sorted(p.name for p in RUNS_DIR.iterdir() if (p / "signals.json").exists()) if RUNS_DIR.exists() else []
    last = dt.datetime.fromisoformat(ev["last_run"]).strftime("%Y%m%d%H")
    runs = [r for r in runs if r <= last][-8:]
    if len(runs) < 2:
        return None
    codes = [c for c, a in ev["areas"].items() if a["status"] in ("laranja", "vermelho")][:5] or _top_areas(ev, 3)
    principal = None
    if social:      # the principal area (the one the cover names) always stays in the legend
        pool = [c for c, a in ev["areas"].items() if a["status"] in ("laranja", "vermelho")] \
            or list(ev["areas"])
        chave = "p_r" if ev.get("level") == "vermelho" else "p_o"
        principal = max(pool, key=lambda c: ev["areas"][c].get(chave) or 0.0, default=None)
        if principal is not None and principal not in codes:
            codes = codes + [principal]
    series = {c: ([], []) for c in codes}
    xs = []
    for r in runs:
        s = json.loads((RUNS_DIR / r / "signals.json").read_text())
        by_day = s.get("signals", {}).get(ev["phen"], {})
        xs.append(dt.datetime.strptime(r, "%Y%m%d%H"))
        for c in codes:
            po = max((by_day.get(d, {}).get(c, {}).get("p_o", 0.0) for d in ev["days"]), default=0.0)
            pr = max((by_day.get(d, {}).get(c, {}).get("p_r", 0.0) for d in ev["days"]), default=0.0)
            series[c][0].append(100 * po)
            series[c][1].append(100 * pr)
    fs = 12 if social else None                       # None: the sizes the figure always had
    fig = (Figure(figsize=(8, 7.2), dpi=135, facecolor="white") if social
           else Figure(figsize=(11.5, 4.2), dpi=100, facecolor="white"))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    cols = ["#d62828", "#f77f00", "#1d3557", "#2a9d8f", "#6a4c93"]
    if social:      # for the public: at most 6 legend entries (the top areas), no jargon
        vermelho = {c: max(series[c][1]) >= 5 for c in codes}
        keep = {principal} if principal in series else set()
        n = sum(1 + vermelho[c] for c in keep)
        for c in codes:
            if c in keep:
                continue
            n += 1 + vermelho[c]
            if keep and n > 6:
                break
            keep.add(c)
        codes = [c for c in codes if c in keep]
    for i, c in enumerate(codes):
        name = by_code()[c].name
        ax.plot(xs, series[c][0], "-o", color=cols[i % 5], lw=2, ms=5,
                label=name if social else f"{name} (laranja)")
        if max(series[c][1]) >= 5:
            ax.plot(xs, series[c][1], "--", color=cols[i % 5], lw=1.3, label=f"{name} (vermelho)")
    if not social:
        ax.axhline(60, color="#888", lw=1, ls=":")
        ax.text(xs[0], 61, " limiar de confirmação (60 %)", fontsize=8, color="#666", va="bottom")
    ax.set_ylim(0, 102)
    ax.set_ylabel("probabilidade (%)", fontsize=fs)
    ax.set_xticks(xs, [f"{x.day} {x:%H}h" for x in xs], fontsize=fs or 9)
    ax.tick_params(axis="y", labelsize=fs)
    ax.grid(alpha=0.3)
    if social:                                        # legend below the axes, so it hides no line
        n = len(ax.get_legend_handles_labels()[1])
        ax.legend(fontsize=fs, loc="upper center", bbox_to_anchor=(0.5, -0.1),
                  ncol=1 if n <= 2 else 2, frameon=False)
        fig.tight_layout()
        return _fig_png(fig)
    ax.legend(fontsize=8, loc="lower right", ncol=2)
    src = (f"análises sucessivas do {icon_name(ev_groups(ev))} (uma por run do ECMWF)" if ev["phen"] == "chuva1h"
           else "runs do ensemble do ECMWF")
    ax.set_title(f"Como a certeza evoluiu: {src} para {fmt_days(ev['days'])}",
                 loc="left", fontsize=11.5, fontweight="bold")
    fig.tight_layout()
    return _fig_png(fig)


async def _det_grid(mid: str, phen: str, day: str):
    """Daily grid of a deterministic model on the event day (cached GRIBs from the detector)."""
    from .detect import det_run
    m = MODELS[mid]
    run = await det_run(m)
    dday = dt.date.fromisoformat(day)
    if phen in ("calor", "frio"):
        from ..daily import daily_fields
        kind = "tmax" if phen == "calor" else "tmin"
        d = await daily_fields(m, run, DOMAIN, kinds=(kind,))
        if dday not in d[kind]:
            return None
        return d["grid"].lats, d["grid"].lons, d[kind][dday], run
    key = ("gust", 0) if phen == "vento" else ("tp", 0)
    if not m.has(key[0]):
        return None
    steps = await m.list_steps(run)
    t0 = dt.datetime(dday.year, dday.month, dday.day)
    lo, hi = int((t0 - run) / H), int((t0 + 24 * H - run) / H)
    if lo < 0 or hi > steps[-1]:
        return None
    use = [s for s in steps if (lo - 6 if phen == "chuva" else lo) <= s <= hi and s % 3 == 0]
    got = {}
    for s in use:
        try:
            got[s] = (await m.fetch(run, s, [key], DOMAIN))[key]
        except FieldUnavailable:
            pass
    if not got:
        return None
    f0 = next(iter(got.values()))
    if phen == "vento":
        arr = np.nanmax(np.stack([got[s].values for s in got if s > lo]), 0) * 3.6
    else:
        acc = [np.maximum(got[s].values - got[s - 6].values, 0) for s in got if s > lo and s - 6 in got]
        if not acc:
            return None
        arr = np.nanmax(np.stack(acc), 0)
    return f0.lats, f0.lons, arr.astype(np.float32), run


async def models_panel(ev: dict, region_id: str) -> bytes | None:
    import asyncio

    from matplotlib.image import imread
    phen = ev["phen"]
    day = _peak_day(ev)
    var = VAR_OF[phen]
    pts, geoms = _labels(ev, region_id)
    pngs = []
    r = REGIONS[region_id]
    from . import waves
    from . import rain1h
    from . import storms
    from . import fog
    mids = (("ifs_wave", "gfs_wave") if phen == "mar" else rain1h.DET if phen == "chuva1h"
            else storms.DET if phen == "trovoada" else fog.DET if phen == "nevoeiro"
            else ("ecmwf", "aifs", "gfs", "icon_eu"))
    for mid in mids:
        if phen == "nevoeiro":
            from .detect import first_day
            m = MODELS[mid]
            mname = m.name
            if not m.covers_box(*r.extent):
                continue
            try:
                g = await fog.det_grid(mid, dt.date.fromisoformat(day),
                                       first_day(dt.datetime.fromisoformat(ev["last_run"])))
            except Exception:  # noqa: BLE001
                g = None
        elif phen in ("chuva1h", "trovoada"):
            m = MODELS[mid]
            mname = m.name
            if not m.covers_box(*r.extent):
                continue
            try:
                g = await (rain1h if phen == "chuva1h" else storms).det_grid(mid, dt.date.fromisoformat(day))
            except Exception:  # noqa: BLE001
                g = None
        elif phen == "neve":
            from . import snow
            m = MODELS[mid]
            mname = m.name
            if not m.covers_box(*r.extent):
                continue
            try:
                g = await snow.det_grid(mid, dt.date.fromisoformat(day))
            except Exception:  # noqa: BLE001
                g = None
        elif phen == "mar":
            mname = {"ifs_wave": "ECMWF IFS (ondas)", "gfs_wave": "NOAA GFS-Wave"}[mid]
            try:
                g = await waves.det_grid(mid, dt.date.fromisoformat(day))
            except Exception:  # noqa: BLE001
                g = None
        else:
            m = MODELS[mid]
            mname = m.name
            if not m.covers_box(*r.extent) or (phen == "vento" and not m.has("gust")):
                continue
            try:
                g = await _det_grid(mid, phen, day)
            except Exception:  # noqa: BLE001
                g = None
        if g is None:
            continue
        lats, lons, arr, run = g
        layers = [{"type": "fill", "var": var, "data": arr, "label": f"{unit(phen)}",
                   **({"fill_style": FILL_OF[phen]} if phen in FILL_OF else {})}]
        if phen not in ("mar", "neve"):      # thunderstorms: no "0" where there is no storm
            layers.append({"type": "values", "var": var, "fmt": "%.0f",
                           "data": np.where(arr > 0, arr, np.nan) if phen in ("trovoada", "nevoeiro") else arr})
        layers.append({"type": "areas", "geoms": geoms})
        job = {"region": region_id, "lats": lats, "lons": lons, "layers": layers,
            "header": {"left1": f"{mname} · run {fmt_run(run.isoformat())}",
                       "left2": fmt_day(dt.date.fromisoformat(day), True),
                       "layers": "", "right1": "", "right2": ""}, "footer": ""}
        png, _ = await asyncio.to_thread(render_job, job)
        pngs.append(png)
    if not pngs:
        return None
    if len(pngs) == 1:                      # e.g. the sea state today: only the IFS covers the whole day
        return pngs[0]
    ncol = 2
    nrow = (len(pngs) + 1) // 2
    w, h = _png_size(pngs[0])
    fig = Figure(figsize=(ncol * w / 100 * 0.62, nrow * h / 100 * 0.62 + 0.5), dpi=100, facecolor="white")
    FigureCanvasAgg(fig)
    for i, png in enumerate(pngs):
        ax = fig.add_subplot(nrow, ncol, i + 1)
        ax.imshow(imread(io.BytesIO(png), format="png"))
        ax.axis("off")
    what = {"vento": "rajada máxima do dia", "chuva": "maior precipitação em 6 h",
            "chuva1h": "maior precipitação em 1 h", "calor": "temperatura máxima", "frio": "temperatura mínima",
            "mar": "altura significativa máxima das ondas",
            "neve": "neve acumulada " + SNOW_ALT,
            "trovoada": "índice de tempestade severa (ICON-EU: CAPE da camada de mistura)",
            "nevoeiro": "horas seguidas de nevoeiro persistente nesta run"}[phen]
    fig.suptitle(f"Modelos determinísticos: {what} ({unit(phen)})", x=0.01, ha="left", fontsize=13,
                 fontweight="bold", color="#0d1b2a")
    fig.subplots_adjust(left=0.005, right=0.995, top=0.95, bottom=0.005, wspace=0.01, hspace=0.01)
    return _fig_png(fig)


def synoptic_preset(ev: dict) -> str:
    """The map preset of the synoptic figure of an event (the publisher's caption follows it)."""
    return {"vento": "sfc_precip", "chuva": "sfc_precip", "mar": "ondas", "chuva1h": "sfc_precip",
            "trovoada": "cape", "neve": "t850", "nevoeiro": "clouds"}.get(ev["phen"], "t850")


async def synoptic(ev: dict, z: dict) -> bytes | None:
    r = await synoptic_with_preset(ev, z)
    return r[0] if r else None


def _nearest_step(t_peak: dt.datetime, run: dt.datetime, steps: list[int]) -> int | None:
    step = int(round((t_peak - run) / H / 3) * 3)
    if step not in steps:
        cands = [s for s in steps if s > 0]
        if not cands:
            return None
        step = min(cands, key=lambda s: abs(s - step))
    return step


async def synoptic_with_preset(ev: dict, z: dict, log=None) -> tuple[bytes, str] | None:
    """The synoptic figure and the preset that drew it. For «mar» the wave map is tried on the best run
    and then on the newest 00/12 UTC runs; if no run has waves the usual pressure/rain map is drawn."""
    from ..maps.compose import build_job, preset_layers
    phen = ev["phen"]
    m = MODELS["ecmwf"]
    run = await m.best_run()
    day = dt.date.fromisoformat(_peak_day(ev))
    if phen in ("vento", "chuva", "mar", "chuva1h", "trovoada"):
        # time of the highest median in the most likely area
        sl = area_slices(phen)
        code = _top_areas(ev, 1)[0]
        t_peak = dt.datetime(day.year, day.month, day.day, 12)
        k = f"series_{day.isoformat()}"
        if k in z:
            s = z[k].astype(np.float32)[:, :, sl[code]]
            with np.errstate(all="ignore"):
                med = np.nanmedian(np.nanmax(s, -1), 1)
            enr = dt.datetime.fromisoformat(ev["last_run"])
            t_peak = enr + int(z[f"steps_{day.isoformat()}"][int(np.nanargmax(med))]) * H
        region = "nea"
        if phen == "trovoada":              # CAPE, shear and 10 m wind at the time of the peak
            grp = by_code()[code].group
            region = "iberia" if grp == "continente" else "nea"
    elif phen == "neve":
        # middle of the 24 h with the most snow (median) in the most likely area; 850 hPa temperature
        from .snow import snow_points
        code = _top_areas(ev, 1)[0]
        t_peak = dt.datetime(day.year, day.month, day.day, 12)
        k = f"series_{day.isoformat()}"
        if k in z and ev["areas"][code].get("z"):
            i = snow_points().index(code, ev["areas"][code]["z"])
            s = z[k].astype(np.float32)[:, :, i]                            # (4, 50) snow in 24 h
            w = int(np.nanargmax(np.nanmedian(s, 1)))
            enr = dt.datetime.fromisoformat(ev["last_run"])
            t_peak = enr + int(z[f"steps_{day.isoformat()}"][w]) * H - 9 * H
        region = "iberia"
    elif phen == "nevoeiro":                # the anticyclone and the low cloud at midday
        code = _top_areas(ev, 1)[0]
        t_peak = dt.datetime(day.year, day.month, day.day, 12)
        region = "iberia" if by_code()[code].group == "continente" else "nea"
    else:
        t_peak = dt.datetime(day.year, day.month, day.day, 12)
        region = "iberia"
    preset = synoptic_preset(ev)

    async def draw(r, pst, max_off=None):
        steps = await m.list_steps(r)
        step = _nearest_step(t_peak, r, steps)
        if step is None:
            return None
        if max_off is not None and abs(r + step * H - t_peak) > max_off:
            return None                      # a wrong-time map is worse than the fallback one
        try:
            job = await build_job(m, r, step, steps, region, preset_layers(pst, m))
        except FieldUnavailable:
            return None
        return render_job(job)[0]

    if phen == "mar":
        cand = [run]
        try:
            cand += [r for r in (await m.list_runs())[:4] if r.hour in (0, 12) and r < run]
        except Exception as e:  # noqa: BLE001 — the wave map is optional; the fallback map still goes out
            if log:
                log(f"  sinótico: runs para as ondas: {e}")
        for r in cand:
            try:
                png = await draw(r, preset, 3 * H)
            except Exception as e:  # noqa: BLE001
                if log:
                    log(f"  sinótico: ondas na run {r:%Y%m%d%H}: {e}")
                continue
            if png:
                return png, preset
        png = await draw(run, "sfc_precip")
        return (png, "sfc_precip") if png else None
    png = await draw(run, preset)
    return (png, preset) if png else None


def used_synoptic_preset(ev: dict, png_path: Path) -> str:
    """The preset that drew the saved synoptic figure (sibling sinoptico_preset.txt), else what was drawn before it existed."""
    from .social import frases
    try:
        name = (Path(png_path).parent / "sinoptico_preset.txt").read_text().strip()
    except OSError:
        name = ""
    if name in frases.SUBTITULO_SINOPTICO:
        return name
    # figures cached before the wave map existed: «mar» was drawn with the pressure/rain map
    return "sfc_precip" if ev["phen"] == "mar" else synoptic_preset(ev)


async def render_all(ev: dict, log=print) -> list[tuple[str, bytes, str]]:
    """All figures of an event for its last run: [(name, png, caption)], also saved on disk."""
    import asyncio
    z = load_npz(ev["last_run"], ev["phen"])
    if z is None:
        return []
    det = load_det(ev["last_run"], ev["phen"])
    groups = []
    for code, a in ev["areas"].items():
        g = by_code()[code].group
        if REGION_OF[g] not in groups:
            groups.append(REGION_OF[g])
    out: list[tuple[str, bytes, str]] = []

    async def add(name, coro_or_fn, caption):
        try:
            png = await coro_or_fn() if asyncio.iscoroutinefunction(coro_or_fn) else \
                await asyncio.to_thread(coro_or_fn)
        except Exception as e:  # noqa: BLE001 — a figure that fails must not stop the alert
            log(f"  figura {name}: {e}")
            return
        if png:
            out.append((name, png, caption))

    for reg in groups[:2]:
        await add(f"prob_{reg}", lambda reg=reg: prob_map(ev, z, reg),
                  f"Probabilidade de chegar ao aviso laranja ({REGIONS[reg].name})")
    await add("valor_alto", lambda: high_map(ev, z, groups[0]), "Valor alto provável (percentil 90 dos membros)")
    await add("membros_dia", lambda: boxes(ev, z, det), "Os membros do ensemble, dia a dia, e os modelos determinísticos")
    await add("pluma", lambda: plume(ev, z), "Evolução hora a hora na área mais exposta")
    await add("tendencia", lambda: trend(ev), "Como a certeza evoluiu de run para run")

    async def _models():
        return await models_panel(ev, groups[0])

    syn_preset: list[str] = []

    async def _syn():
        r = await synoptic_with_preset(ev, z, log)
        if not r:
            return None
        syn_preset.append(r[1])
        return r[0]

    await add("modelos", _models, "Modelos determinísticos no dia de maior risco")
    await add("sinoptico", _syn, "Situação sinóptica (ECMWF IFS)")
    if syn_preset and syn_preset[0] == "ondas":
        out = [(n, p, "Ondas: altura, direção e período (ECMWF IFS)" if n == "sinoptico" else c)
               for n, p, c in out]
    d = FIG_DIR / ev["id"] / dt.datetime.fromisoformat(ev["last_run"]).strftime("%Y%m%d%H")
    d.mkdir(parents=True, exist_ok=True)
    for name, png, cap in out:
        (d / f"{name}.png").write_bytes(png)
    if syn_preset and any(n == "sinoptico" for n, _, _ in out):
        (d / "sinoptico_preset.txt").write_text(syn_preset[0])
    (d / "captions.json").write_text(json.dumps({n: c for n, _, c in out}, ensure_ascii=False))
    return out
