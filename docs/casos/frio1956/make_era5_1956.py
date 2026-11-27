"""Fevereiro de 1956: figuras sinópticas a partir do ERA5 (dados de fetch_era5_1956.py).

Corre a partir de backend/:  ../.venv/bin/python ../docs/casos/frio1956/make_era5_1956.py
"""
import datetime as dt
import io
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.image import imread  # noqa: E402

from app.maps.render import render_job  # noqa: E402
from app.maps.styles import Fill, _interp  # noqa: E402
from app.regions import REGIONS, Region  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT, DATA = HERE / "figuras", HERE / "dados"
OUT.mkdir(exist_ok=True)
REGIONS["euratl56"] = Region("euratl56", "Atlântico Norte e Europa", (-35, 45, 30, 70), "lcc", 5, 50, "110m",
                             barbs=24, grid=10)
FOOT = "ERA5 (ECMWF/Copernicus C3S), via NCAR RDA ds633.0/ds633.1 · normal: fevereiro 1991–2020"
DIV = ["#053061", "#2166ac", "#4393c3", "#92c5de", "#d1e5f0", "#fddbc7", "#f4a582", "#d6604d", "#b2182b", "#67001f"]


def div_fill(lim, step):
    lv = list(np.arange(-lim, lim + step / 2, step))
    return Fill(lv, _interp(DIV, len(lv) - 1), extend="both", over="#3d0010", under="#011a33")


def asc(z, key):
    """Latitudes ascending (render convention)."""
    return z[key][..., ::-1, :]


def load():
    s = np.load(DATA / "era5_sinop.npz")
    c = np.load(DATA / "era5_clim_fev.npz")
    times = [dt.datetime.fromisoformat(t) for t in s["times"]]
    lats = s["lats"][::-1]
    lons = s["lons"]
    d = {k: asc(s, k) for k in ("msl", "z500", "z850", "t500", "t850", "t2m")}
    cl = {k: c[k][::-1, :] for k in ("msl", "z500", "t850", "t2m")}
    for k in ("z500", "z850"):                 # the app's geopotential styles are in dam
        d[k] = d[k] / 10.0
    cl["z500"] = cl["z500"] / 10.0
    return times, lats, lons, d, cl


def png_job(job):
    png, _ = render_job(job)
    return png


def grid(pngs, ncol, title, name, scale=0.62):
    nrow = (len(pngs) + ncol - 1) // ncol
    ims = [imread(io.BytesIO(p), format="png") for p in pngs]
    h, w = ims[0].shape[:2]
    H_ = nrow * h / 100 * scale + 0.75
    fig = Figure(figsize=(ncol * w / 100 * scale, H_), dpi=100, facecolor="white")
    FigureCanvasAgg(fig)
    for i, im in enumerate(ims):
        ax = fig.add_subplot(nrow, ncol, i + 1)
        ax.imshow(im)
        ax.axis("off")
    fig.suptitle(title, x=0.01, y=1 - 0.18 / H_, ha="left", va="top", fontsize=14, fontweight="bold", color="#0d1b2a")
    fig.subplots_adjust(left=0.005, right=0.995, top=1 - 0.75 / H_, bottom=0.005,
                        wspace=0.01, hspace=0.01)
    fig.savefig(OUT / name, dpi=100, facecolor="white")
    print("figura", name)


def fmt(t):
    return f"{t.day:02d}/{t.month:02d}/{t.year} {t:%H} UTC"


def anomalies(times, lats, lons, d, cl):
    feb = [i for i, t in enumerate(times) if t.month == 2]
    m = {k: d[k][feb].mean(0) for k in d}
    stats = {}
    jobs = []
    jobs.append({"layers": [
        {"type": "fill", "var": "gh", "data": m["z500"] - cl["z500"], "fill_style": div_fill(24, 3),
         "label": "Anomalia do geopotencial aos 500 hPa (dam) face a fevereiro 1991–2020"},
        {"type": "contour", "var": "gh", "level": 500, "data": m["z500"], "color": "#222222"}],
        "t": "Geopotencial aos 500 hPa (dam): média de fev. 1956 (linhas) e anomalia"})
    jobs.append({"layers": [
        {"type": "fill", "var": "msl", "data": m["msl"] - cl["msl"], "fill_style": div_fill(20, 2.5),
         "label": "Anomalia da pressão ao nível do mar (hPa) face a fevereiro 1991–2020"},
        {"type": "contour", "var": "msl", "data": m["msl"], "color": "#222222"}],
        "t": "Pressão ao nível do mar: média de fev. 1956 (linhas) e anomalia"})
    jobs.append({"layers": [
        {"type": "fill", "var": "t", "level": 850, "data": m["t850"] - cl["t850"], "fill_style": div_fill(12, 1.5),
         "label": "Anomalia da temperatura aos 850 hPa (°C) face a fevereiro 1991–2020"},
        {"type": "contour", "var": "t", "level": 850, "data": m["t850"], "color": "#333333", "interval": 4}],
        "t": "Temperatura aos 850 hPa: média de fev. 1956 (linhas, de 4 em 4 °C) e anomalia"})
    jobs.append({"layers": [
        {"type": "fill", "var": "t2m", "data": m["t2m"] - cl["t2m"], "fill_style": div_fill(12, 1.5),
         "label": "Anomalia da temperatura a 2 m (°C) face a fevereiro 1991–2020"}],
        "t": "Temperatura a 2 m: anomalia da média de fevereiro de 1956"})
    pngs = []
    for j in jobs:
        pngs.append(png_job({"region": "euratl56", "lats": lats, "lons": lons, "layers": j["layers"],
                             "header": {"left1": j["t"], "left2": "Média das análises de 00, 06, 12 e 18 UTC, 1–29/02/1956",
                                        "layers": "", "right1": "ERA5", "right2": "fevereiro de 1956"},
                             "footer": FOOT}))
    grid(pngs, 2, "Fevereiro de 1956: o mês médio face à normal 1991–2020 (ERA5)", "f4_anomalias_mes.png")
    # numbers for the text: Portugal box and the extremes
    la, lo = np.asarray(lats), np.asarray(lons)
    box = np.ix_((la >= 37) & (la <= 42), (lo >= -9.5) & (lo <= -6.5))
    for k in ("t850", "t2m", "msl", "z500"):
        a = m[k] - cl[k]
        stats[f"{k}_anom_portugal"] = round(float(a[box].mean()), 1)
    a = m["z500"] - cl["z500"]
    j, i = np.unravel_index(np.argmax(a), a.shape)
    stats["z500_anom_max_dam"] = [round(float(a[j, i]), 1), float(la[j]), float(lo[i])]
    j, i = np.unravel_index(np.argmin(a), a.shape)
    stats["z500_anom_min_dam"] = [round(float(a[j, i]), 1), float(la[j]), float(lo[i])]
    a = m["msl"] - cl["msl"]
    j, i = np.unravel_index(np.argmax(a), a.shape)
    stats["msl_anom_max"] = [round(float(a[j, i]), 1), float(la[j]), float(lo[i])]
    a = m["t850"] - cl["t850"]
    j, i = np.unravel_index(np.argmin(a), a.shape)
    stats["t850_anom_min"] = [round(float(a[j, i]), 1), float(la[j]), float(lo[i])]
    return stats


def sequence(times, lats, lons, d, moments, name, title, kind="z500"):
    pngs = []
    for t in moments:
        i = times.index(t)
        if kind == "z500":
            layers = [{"type": "fill", "var": "gh", "level": 500, "data": d["z500"][i],
                       "label": "Geopotencial aos 500 hPa (dam)"},
                      {"type": "contour", "var": "msl", "data": d["msl"][i], "color": "#ffffff", "width": 0.9}]
            sub = "Sombreado: geopotencial aos 500 hPa · linhas: pressão ao nível do mar (hPa)"
        else:
            layers = [{"type": "fill", "var": "t", "level": 850, "data": d["t850"][i],
                       "label": "Temperatura aos 850 hPa (°C)"},
                      {"type": "contour", "var": "msl", "data": d["msl"][i], "color": "#222222"}]
            sub = "Sombreado: temperatura aos 850 hPa · linhas: pressão ao nível do mar (hPa)"
        pngs.append(png_job({"region": "euratl56", "lats": lats, "lons": lons, "layers": layers,
                             "header": {"left1": fmt(t), "left2": sub, "layers": "", "right1": "ERA5",
                                        "right2": "análise"}, "footer": FOOT.split(" · ")[0]}))
    grid(pngs, 2, title, name)


def hovmoller(times, lats, lons, d, cl):
    la, lo = np.asarray(lats), np.asarray(lons)
    sel = (la >= 38) & (la <= 44)
    lonsel = (lo >= -30) & (lo <= 50)
    t850 = d["t850"][:, sel][:, :, lonsel].mean(1)
    clim = cl["t850"][sel][:, lonsel].mean(0)
    fig = Figure(figsize=(11.5, 8.5), dpi=110, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    tt = mdates.date2num(times)
    lv = np.arange(-16, 17, 2)
    cf = ax.contourf(lo[lonsel], tt, t850 - clim, levels=lv, cmap=matplotlib.colors.ListedColormap(_interp(DIV, len(lv) - 1)),
                     extend="both")
    cs = ax.contour(lo[lonsel], tt, t850, levels=[-12, -8, -4, 0], colors="#111111", linewidths=0.8)
    ax.clabel(cs, fmt="%d °C", fontsize=8)
    ax.axvspan(-9.5, -6.2, color="#000000", alpha=0.06)
    ax.text(-7.85, tt[10], "Portugal", ha="center", va="center", fontsize=9, fontweight="bold",
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.8, "pad": 1.5})
    ax.yaxis_date()
    ax.yaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 5, 10, 15, 20, 25]))
    ax.yaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.invert_yaxis()
    ax.set_xlabel("longitude (°, negativo = oeste)")
    ax.grid(alpha=0.3)
    cb = fig.colorbar(cf, ax=ax, orientation="horizontal", pad=0.07, fraction=0.04, ticks=lv[::2])
    cb.set_label("anomalia da temperatura aos 850 hPa (°C) face a fevereiro 1991–2020")
    ax.set_title("Temperatura aos 850 hPa entre 38° e 44° N, de 6 em 6 h: o frio avança de leste para oeste\n"
                 "(sombreado: anomalia; linhas: isotérmicas de −12, −8, −4 e 0 °C)", loc="left", fontsize=11,
                 fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "f7_hovmoller_t850.png", dpi=110, facecolor="white")
    print("figura f7_hovmoller_t850.png")


def portugal_series(times, lats, lons, d, cl):
    la, lo = np.asarray(lats), np.asarray(lons)
    box = np.ix_((la >= 37) & (la <= 42), (lo >= -9.5) & (lo <= -6.5))
    t850 = np.array([x[box].mean() for x in d["t850"]])
    t2 = np.array([x[box].mean() for x in d["t2m"]])
    msl = np.array([x[box].mean() for x in d["msl"]])
    fig = Figure(figsize=(11.5, 6.5), dpi=110, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(2, 1, 1)
    ax.plot(times, t850, color="#1d3557", lw=2, label="850 hPa")
    ax.plot(times, t2, color="#e76f51", lw=1.4, label="2 m")
    ax.axhline(float(cl["t850"][box].mean()), color="#1d3557", ls="--", lw=1)
    ax.axhline(float(cl["t2m"][box].mean()), color="#e76f51", ls="--", lw=1)
    ax.axhline(0, color="#555", lw=0.7)
    ax.set_ylabel("°C")
    ax.legend(fontsize=9, loc="upper right")
    ax.grid(alpha=0.3)
    ax.set_title("ERA5 sobre Portugal continental (37–42° N, 9,5–6,5° W): temperatura (tracejado: média de "
                 "fevereiro 1991–2020)", loc="left", fontsize=10.5, fontweight="bold")
    ax2 = fig.add_subplot(2, 1, 2, sharex=ax)
    ax2.plot(times, msl, color="#2a9d8f", lw=2)
    ax2.axhline(float(cl["msl"][box].mean()), color="#2a9d8f", ls="--", lw=1)
    ax2.set_ylabel("hPa")
    ax2.grid(alpha=0.3)
    ax2.set_title("Pressão ao nível do mar", loc="left", fontsize=10.5, fontweight="bold")
    ax2.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 5, 10, 15, 20, 25]))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    fig.tight_layout()
    fig.savefig(OUT / "f8_serie_portugal.png", dpi=110, facecolor="white")
    print("figura f8_serie_portugal.png")
    i = int(np.argmin(t850))
    return {"t850_min_portugal": [round(float(t850[i]), 1), times[i].isoformat()],
            "t850_clim_portugal": round(float(cl["t850"][box].mean()), 1),
            "msl_max_portugal": [round(float(msl.max()), 1), times[int(np.argmax(msl))].isoformat()]}


def iberia_maps():
    z = np.load(DATA / "era5_iberia.npz")
    times = [dt.datetime.fromisoformat(t) for t in z["times"]]
    lats, lons = z["lats"][::-1], z["lons"]
    t2 = z["t2m"][:, ::-1, :]
    st = json.loads((DATA / "estatisticas_obs.json").read_text())
    obs = {r["estacao"]: r for r in st["isd"]}
    coords = {"Penhas Douradas": (40.41, -7.55), "Bragança": (41.80, -6.73), "Vila Real": (41.27, -7.72),
              "Portalegre": (39.29, -7.42), "Évora": (38.57, -7.90), "Porto": (41.14, -8.60), "Coimbra": (40.20, -8.42),
              "Viana do Castelo": (41.70, -8.80), "Lisboa": (38.77, -9.13), "Faro": (37.02, -7.97), "Sagres": (37.00, -8.95)}
    cold = Fill(list(range(-16, 9, 2)), _interp(["#3f007d", "#54278f", "#2171b5", "#4292c6", "#9ecae1", "#deebf7",
                                                  "#fff5eb", "#fdd0a2", "#fd8d3c", "#d94801", "#8c2d04"], 12),
                extend="both", over="#5b1a02", under="#1a0033")
    pngs = []
    for day in (dt.date(1956, 2, 11), dt.date(1956, 2, 12)):
        idx = [k for k, t in enumerate(times) if t.date() == day and t.hour <= 9]
        tmin = t2[idx].min(0)
        short = {"Penhas Douradas": "Penhas D.", "Viana do Castelo": "Viana"}
        pts = [(lo, la, f"{short.get(nm, nm)} {obs[nm]['tmin']:.1f}".replace(".", ","), "#111111")
               for nm, (la, lo) in coords.items() if nm in obs and obs[nm]["dia_tmin"] == day.isoformat()]
        pngs.append(png_job({"region": "iberia", "lats": lats, "lons": lons, "layers": [
            {"type": "fill", "var": "t2m", "data": tmin, "fill_style": cold,
             "label": "Temperatura mínima da noite (°C), ERA5, 00–09 UTC"},
            {"type": "labels", "points": pts, "size": 8.4}],
            "header": {"left1": f"Noite de {day.day - 1} para {day.day} de fevereiro de 1956",
                       "left2": "Sombreado: mínima horária do ERA5 entre 00 e 09 UTC · números: mínima observada "
                                "(sinóptica das 06 UTC) nas estações onde foi a mais baixa do mês",
                       "layers": "", "right1": "ERA5 e estações", "right2": "Península Ibérica"},
            "footer": "ERA5 via NCAR RDA · estações: NOAA ISD"}))
    grid(pngs, 2, "As noites mais frias: 10–11 e 11–12 de fevereiro de 1956", "f9_tmin_noites.png")
    sd_t = [dt.datetime.fromisoformat(t) for t in z["sd_times"]]
    sd = z["sd"][:, ::-1, :]
    snowfill = Fill([1, 2, 5, 10, 20, 30, 50, 80], _interp(["#deebf7", "#9ecae1", "#6baed6", "#3182bd", "#08519c",
                                                             "#54278f", "#3f007d"], 7), extend="max",
                    over="#1a0033", transparent_under=True)
    pngs = []
    for day in (dt.date(1956, 2, 3), dt.date(1956, 2, 12), dt.date(1956, 2, 18), dt.date(1956, 2, 24)):
        k = next(i for i, t in enumerate(sd_t) if t.date() == day)
        pngs.append(png_job({"region": "iberia", "lats": lats, "lons": lons, "layers": [
            {"type": "fill", "var": "t2m", "data": sd[k], "fill_style": snowfill, "label": "Neve no solo (cm), ERA5"}],
            "header": {"left1": f"{day.day:02d}/02/1956 06 UTC", "left2": "Espessura da neve no solo no ERA5 (cm)",
                       "layers": "", "right1": "ERA5", "right2": "Península Ibérica"},
            "footer": "ERA5 via NCAR RDA (neve do modelo; a grelha de 0,25° alisa as serras)"}))
    grid(pngs, 2, "Neve no solo no ERA5: depois de cada impulso de frio", "f10_neve_era5.png")


def trajectories():
    """Backward trajectories at 850 hPa (isobaric, ERA5 6-hourly wind, linear in time and space,
    1-h steps), 6 days back from Bragança and Lisboa at the three cold pulses."""
    p = DATA / "era5_uv850.npz"
    if not p.exists():
        print("sem era5_uv850.npz: trajetórias por fazer")
        return {}
    z = np.load(p)
    times = [dt.datetime.fromisoformat(t) for t in z["times"]]
    lats, lons = z["lats"], z["lons"]                    # lats descending, lons from −50 to 60
    u, v = z["u"], z["v"]
    t0 = times[0]

    def wind(t, la, lo):
        x = (t - t0).total_seconds() / 21600
        k = int(np.floor(x))
        f = x - k
        if k < 0 or k + 1 >= len(times):
            return None
        ja = (lats[0] - la) / (lats[0] - lats[1])
        ia = (lo - lons[0]) / (lons[1] - lons[0])
        j, i = int(np.floor(ja)), int(np.floor(ia))
        if not (0 <= j < len(lats) - 1 and 0 <= i < len(lons) - 1):
            return None
        fy, fx = ja - j, ia - i

        def bil(a):
            return ((1 - fy) * ((1 - fx) * a[j, i] + fx * a[j, i + 1]) + fy * ((1 - fx) * a[j + 1, i] + fx * a[j + 1, i + 1]))
        uu = (1 - f) * bil(u[k]) + f * bil(u[k + 1])
        vv = (1 - f) * bil(v[k]) + f * bil(v[k + 1])
        return uu, vv

    targets = {"Bragança": (41.80, -6.73), "Lisboa": (38.72, -9.15)}
    ends = [dt.datetime(1956, 2, 2, 0), dt.datetime(1956, 2, 11, 0), dt.datetime(1956, 2, 21, 0)]
    out = {}
    lines = []
    for te in ends:
        for nm, (la, lo) in targets.items():
            path = [(lo, la)]
            t = te
            for _ in range(6 * 24):
                w = wind(t, la, lo)
                if w is None:
                    break
                uu, vv = w
                # one hour back, with a midpoint step
                la2 = la - vv * 1800 / 111195
                lo2 = lo - uu * 1800 / (111195 * np.cos(np.radians(la)))
                w2 = wind(t - dt.timedelta(minutes=30), la2, lo2)
                if w2 is None:
                    break
                uu, vv = w2
                la = la - vv * 3600 / 111195
                lo = lo - uu * 3600 / (111195 * np.cos(np.radians(la2)))
                t -= dt.timedelta(hours=1)
                path.append((lo, la))
            out[f"{nm} {te:%d/%m}"] = [(round(a, 2), round(b, 2)) for a, b in path[::24]]
            lines.append((te, nm, path))
    return out, lines


def trajectory_maps(times, lats, lons, d, out_lines):
    out, lines = out_lines
    cols = {"Bragança": "#d62828", "Lisboa": "#1d3557"}
    pngs = []
    for te in sorted({te for te, _, _ in lines}):
        i = times.index(te)
        layers = [{"type": "fill", "var": "t", "level": 850, "data": d["t850"][i], "label": "Temperatura aos 850 hPa (°C)"},
                  {"type": "contour", "var": "msl", "data": d["msl"][i], "color": "#222222"}]
        for t2, nm, path in lines:
            if t2 != te:
                continue
            pts = [(a, b, (f"−{k // 24} d" if k and k % 48 == 0 else None)) for k, (a, b) in enumerate(path) if k % 12 == 0]
            layers.append({"type": "track", "points": pts, "color": cols[nm], "label": f"→ {nm}", "ms": 3.5})
        pngs.append(png_job({"region": "euratl56", "lats": lats, "lons": lons, "layers": layers,
                             "header": {"left1": f"Trajetórias para trás aos 850 hPa, 6 dias, até {fmt(te)}",
                                        "left2": "Pontos de 12 em 12 h · sombreado e linhas: temperatura aos 850 hPa "
                                                 "e pressão ao nível do mar à chegada",
                                        "layers": "", "right1": "ERA5", "right2": "origem do ar"},
                             "footer": FOOT.split(" · ")[0] + " · trajetórias isobáricas calculadas com o vento de 6 em 6 h"}))
    grid(pngs, 2, "De onde veio o ar: trajetórias para trás aos 850 hPa nos três impulsos", "f11_trajetorias.png")
    return out


def main():
    times, lats, lons, d, cl = load()
    stats = anomalies(times, lats, lons, d, cl)
    T = lambda m, day, h: dt.datetime(1956, m, day, h)  # noqa: E731
    sequence(times, lats, lons, d, [T(1, 29, 12), T(2, 1, 12), T(2, 4, 12), T(2, 8, 12), T(2, 10, 12),
                                    T(2, 12, 0), T(2, 17, 12), T(2, 21, 12)],
             "f5_sequencia_z500.png", "Sequência sinóptica: geopotencial aos 500 hPa e pressão ao nível do mar")
    sequence(times, lats, lons, d, [T(2, 2, 0), T(2, 10, 18), T(2, 12, 0), T(2, 21, 0)],
             "f6_t850.png", "O ar frio aos 850 hPa nos três impulsos", kind="t850")
    hovmoller(times, lats, lons, d, cl)
    stats.update(portugal_series(times, lats, lons, d, cl))
    iberia_maps()
    tr = trajectories()
    if tr:
        stats["trajetorias"] = trajectory_maps(times, lats, lons, d, tr)
    (DATA / "estatisticas_era5.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1))
    print(json.dumps(stats, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
