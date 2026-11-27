"""Fevereiro de 1956: observações das estações portuguesas.

* GHCN-Daily (NOAA NCEI): séries diárias longas de Tmáx/Tmín de Lisboa (Geofísico), Porto,
  Coimbra, Bragança e Tavira — para a posição de fevereiro de 1956 entre todos os fevereiros e
  para as anomalias diárias face à normal 1991–2020;
* NOAA ISD (Integrated Surface Database): as observações sinópticas de 1956 (06 e 18 UTC) de
  17 estações do continente e das ilhas — temperatura extrema (mínima às 06, máxima às 18),
  tempo presente e passado (neve), vento.

Corre a partir de backend/:  ../.venv/bin/python ../docs/casos/frio1956/make_obs_1956.py
"""
import csv
import datetime as dt
import json
import statistics as S
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT, DATA = HERE / "figuras", HERE / "dados"
OUT.mkdir(exist_ok=True)
(DATA / "ghcn").mkdir(parents=True, exist_ok=True)
(DATA / "isd").mkdir(parents=True, exist_ok=True)
GHCN = {"PO000008535": "Lisboa (Geofísico)", "PO000008546": "Porto (Serra do Pilar)",
        "PO000008549": "Coimbra", "PO000008575": "Bragança", "PO000008282": "Tavira"}
GHCN_URL = "https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/{}.csv"
ISD_URL = "https://noaa-global-hourly-pds.s3.amazonaws.com/1956/{}.csv"
ISD = {"08575099999": "Bragança", "08568099999": "Penhas Douradas", "08566099999": "Vila Real",
       "08543099999": "Viana do Castelo", "08545099999": "Porto", "08549099999": "Coimbra",
       "08571099999": "Portalegre", "08530099999": "Cabo Carvoeiro", "08536099999": "Lisboa",
       "08557099999": "Évora", "08562099999": "Beja", "08538099999": "Sagres", "08554099999": "Faro",
       "08521099999": "Funchal", "08512099999": "Ponta Delgada", "08506099999": "Horta",
       "08509099999": "Lajes"}
# normal of each series: the latest complete 30 years it has (1991–2020 where it reaches 2020)
NORMAL = {"PO000008535": (1991, 2020), "PO000008546": (1991, 2020), "PO000008575": (1991, 2020),
          "PO000008549": (1981, 2010), "PO000008282": (1961, 1990)}
COLORS = ["#1d3557", "#2a9d8f", "#e76f51", "#6a4c93", "#f4a261"]
D0, D1 = dt.date(1956, 1, 20), dt.date(1956, 3, 10)
SNOW_WW = set(range(70, 80)) | set(range(83, 87)) | {68, 69}   # 87–88: granizo mole, fora


def fetch(url, p):
    if not p.exists() or p.stat().st_size < 1000:
        p.write_bytes(urllib.request.urlopen(url, timeout=300).read())
    return p


def ghcn(sid):
    p = fetch(GHCN_URL.format(sid), DATA / "ghcn" / f"{sid}.csv")
    out = {}
    for r in csv.DictReader(p.open()):
        v = {}
        for k, n in (("TMAX", "tx"), ("TMIN", "tn"), ("PRCP", "pr")):
            x = (r.get(k) or "").strip()
            flag = (r.get(f"{k}_ATTRIBUTES") or ",,").split(",")
            # drop values failing QC — except "I" (internal consistency): on 9–10/02/1956 the cold
            # air arrived so abruptly that Tmín of the 9th exceeded Tmáx of the 10th, which that check rejects
            v[n] = int(x) / 10 if x and flag[1].strip() in ("", "I") else None
        out[dt.date.fromisoformat(r["DATE"])] = v
    return out


def isd(sid):
    p = fetch(ISD_URL.format(sid), DATA / "isd" / f"{sid}.csv")
    recs = []
    for r in csv.DictReader(p.open()):
        t = dt.datetime.fromisoformat(r["DATE"])
        rec = {"t": t}
        tmp = r.get("TMP", "")
        if tmp and not tmp.startswith("+9999"):
            rec["T"] = int(tmp.split(",")[0]) / 10
        ka = r.get("KA1", "")
        if ka:
            p_ = ka.split(",")
            if p_[2] not in ("+9999", "9999"):
                rec["Tmin" if p_[1] == "N" else "Tmax"] = int(p_[2]) / 10
        mw = r.get("MW1", "")
        if mw:
            rec["ww"] = int(mw.split(",")[0])
        ay = r.get("AY1", "")
        if ay:
            rec["W1"] = int(ay.split(",")[0])
        wnd = r.get("WND", "")
        if wnd:
            d_, _, _, s_, _ = wnd.split(",")
            if s_ != "9999":
                rec["ff"] = int(s_) / 10 * 3.6
                rec["dd"] = None if d_ == "999" else int(d_)
        recs.append(rec)
    return recs


def normal_daily(d, key, y0=1991, y1=2020, half=7):
    """Day-of-year normal (±half days, years y0–y1)."""
    by = defaultdict(list)
    for day, v in d.items():
        if y0 <= day.year <= y1 and v[key] is not None:
            by[(day.month, day.day)].append(v[key])
    out = {}
    base = dt.date(2001, 1, 1)
    for k in range(365):
        c = base + dt.timedelta(days=k)
        vals = []
        for o in range(-half, half + 1):
            x = c + dt.timedelta(days=o)
            vals += by.get((x.month, x.day), [])
        out[(c.month, c.day)] = S.mean(vals) if vals else None
    out[(2, 29)] = out[(2, 28)]
    return out


def feb_means(d):
    yr = defaultdict(lambda: {"tx": [], "tn": []})
    for day, v in d.items():
        if day.month == 2:
            for k in ("tx", "tn"):
                if v[k] is not None:
                    yr[day.year][k].append(v[k])
    return {y: ((S.mean(v["tx"]) + S.mean(v["tn"])) / 2, S.mean(v["tx"]), S.mean(v["tn"]))
            for y, v in yr.items() if len(v["tx"]) >= 25 and len(v["tn"]) >= 25}


def save(fig, name):
    fig.savefig(OUT / name, dpi=fig.dpi, facecolor="white")
    print("figura", name)


def main():
    series = {sid: ghcn(sid) for sid in GHCN}
    stats = {"ghcn": {}, "isd": {}}
    # ---- 1. February means: ranking
    fig = Figure(figsize=(12, 7.5), dpi=110, facecolor="white")
    FigureCanvasAgg(fig)
    for i, sid in enumerate(["PO000008535", "PO000008546", "PO000008575"]):
        fm = feb_means(series[sid])
        ys = sorted(fm)
        ax = fig.add_subplot(3, 1, i + 1)
        vals = [fm[y][0] for y in ys]
        n0, n1 = NORMAL[sid]
        norm = S.mean([fm[y][0] for y in ys if n0 <= y <= n1])
        cols = ["#d62828" if y == 1956 else "#9fb3c8" for y in ys]
        ax.bar(ys, vals, color=cols, width=0.85)
        ax.axhline(norm, color="#1d3557", lw=1.2, ls="--")
        ax.text(ys[0], norm + 0.2, f" normal {n0}–{n1}: {norm:.1f} °C".replace(".", ","), fontsize=8.5, color="#1d3557")
        rank = sorted(ys, key=lambda y: fm[y][0])
        ax.annotate(f"1956: {fm[1956][0]:.1f} °C".replace(".", ","), (1956, fm[1956][0]), xytext=(8, -14),
                    textcoords="offset points", fontsize=9.5, color="#d62828", fontweight="bold")
        ax.set_ylim(min(vals) - 1.5, max(vals) + 1)
        ax.set_ylabel("°C")
        ax.set_title(f"{GHCN[sid]} — temperatura média de fevereiro, {ys[0]}–{ys[-1]} ({len(ys)} anos): "
                     f"1956 é o mais frio; seguem-se {rank[1]} e {rank[2]}", loc="left", fontsize=10.5,
                     fontweight="bold")
        ax.grid(alpha=0.3, axis="y")
        stats["ghcn"][GHCN[sid]] = {"anos": f"{ys[0]}–{ys[-1]}", "n": len(ys), "t1956": round(fm[1956][0], 1),
                                    "tx1956": round(fm[1956][1], 1), "tn1956": round(fm[1956][2], 1),
                                    "normal_1991_2020": round(norm, 1), "anom": round(fm[1956][0] - norm, 1),
                                    "segundo": [rank[1], round(fm[rank[1]][0], 1)]}
    fig.suptitle("Fevereiro de 1956 entre todos os fevereiros (média de Tmáx e Tmín; dados GHCN-Daily, NOAA)",
                 x=0.01, ha="left", fontsize=12.5, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    save(fig, "f1_fevereiros.png")
    for sid in ("PO000008549", "PO000008282"):
        fm = feb_means(series[sid])
        n0, n1 = NORMAL[sid]
        norm = S.mean([fm[y][0] for y in fm if n0 <= y <= n1])
        rank = sorted(fm, key=lambda y: fm[y][0])
        stats["ghcn"][GHCN[sid]] = {"anos": f"{min(fm)}–{max(fm)}", "n": len(fm), "t1956": round(fm[1956][0], 1),
                                    "tx1956": round(fm[1956][1], 1), "tn1956": round(fm[1956][2], 1),
                                    "normal": round(norm, 1), "anom": round(fm[1956][0] - norm, 1),
                                    "posicao": rank.index(1956) + 1, "segundo": [rank[1], round(fm[rank[1]][0], 1)]}

    # ---- 2. daily series against the normal
    fig = Figure(figsize=(12, 11), dpi=110, facecolor="white")
    FigureCanvasAgg(fig)
    days = [D0 + dt.timedelta(days=k) for k in range((D1 - D0).days + 1)]
    for i, sid in enumerate(GHCN):
        d = series[sid]
        n0, n1 = NORMAL[sid]
        ntx, ntn = normal_daily(d, "tx", n0, n1), normal_daily(d, "tn", n0, n1)
        ref = f"{n0}–{n1}"
        ax = fig.add_subplot(5, 1, i + 1)
        tx = [d.get(x, {}).get("tx") for x in days]
        tn = [d.get(x, {}).get("tn") for x in days]
        nx_ = [ntx[(x.month, x.day)] for x in days]
        nn_ = [ntn[(x.month, x.day)] for x in days]
        ax.plot(days, nx_, color="#e76f51", lw=1, ls="--")
        ax.plot(days, nn_, color="#457b9d", lw=1, ls="--")
        ax.fill_between(days, [a if a is not None else np.nan for a in tx], nx_, where=[a is not None and a < b for a, b in zip(tx, nx_)],
                        color="#e76f51", alpha=0.18)
        ax.fill_between(days, [a if a is not None else np.nan for a in tn], nn_, where=[a is not None and a < b for a, b in zip(tn, nn_)],
                        color="#457b9d", alpha=0.25)
        ax.plot(days, [a if a is not None else np.nan for a in tx], color="#c1121f", lw=1.8, marker="o", ms=2.5, label="Tmáx")
        ax.plot(days, [a if a is not None else np.nan for a in tn], color="#1d3557", lw=1.8, marker="o", ms=2.5, label="Tmín")
        ax.axhline(0, color="#555", lw=0.8)
        ax.axvspan(dt.date(1956, 2, 1), dt.date(1956, 2, 29), color="#e0ecf8", alpha=0.35, zorder=0)
        ax.set_ylabel("°C")
        ax.set_title(f"{GHCN[sid]} — tracejado: normal {ref} do dia", loc="left", fontsize=10, fontweight="bold")
        ax.grid(alpha=0.3)
        ax.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 5, 10, 15, 20, 25]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
        if i == 0:
            ax.legend(fontsize=8.5, loc="upper right", ncol=2)
    fig.suptitle("Temperaturas máximas e mínimas diárias, 20/01 a 10/03/1956 (GHCN-Daily, NOAA)",
                 x=0.01, ha="left", fontsize=12.5, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    save(fig, "f2_series_diarias.png")

    # ---- 3. ISD: extremes, frost days, snow reports
    snow = defaultdict(list)
    rows = []
    for sid, nm in ISD.items():
        recs = isd(sid)
        feb = [r for r in recs if r["t"].month == 2]
        tmin = {r["t"].date(): r["Tmin"] for r in feb if "Tmin" in r}
        tmax = {r["t"].date(): r["Tmax"] for r in feb if "Tmax" in r}
        for r in recs:
            if not (dt.datetime(1956, 1, 25) <= r["t"] < dt.datetime(1956, 3, 6)):
                continue
            if r.get("ww") in SNOW_WW or r.get("W1") == 7:
                snow[nm].append(r["t"])
        if not tmin:
            continue
        k = min(tmin, key=tmin.get)
        kx = min(tmax, key=tmax.get) if tmax else None
        rows.append({"estacao": nm, "tmin": tmin[k], "dia_tmin": k.isoformat(),
                     "geada": sum(1 for v in tmin.values() if v < 0), "dias": len(tmin),
                     "tmax_min": tmax[kx] if kx else None, "dia_tmax_min": kx.isoformat() if kx else None,
                     "tn_med": round(S.mean(tmin.values()), 1), "tx_med": round(S.mean(tmax.values()), 1) if tmax else None,
                     "neve": sorted({t.date().isoformat() for t in snow.get(nm, [])})})
    stats["isd"] = rows
    # chronology: national mean anomaly (GHCN) and snow reports
    fig = Figure(figsize=(12, 5.6), dpi=110, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(2, 1, 1)
    an = []
    for x in days:
        vals = []
        for sid in GHCN:
            d = series[sid]
            if sid == "PO000008282":
                continue                                  # Tavira ends in 1994: no 1991–2020 normal
            n0, n1 = NORMAL[sid]
            ntx, ntn = normal_daily(d, "tx", n0, n1), normal_daily(d, "tn", n0, n1)
            v = d.get(x, {})
            if v.get("tx") is not None and v.get("tn") is not None:
                vals.append((v["tx"] + v["tn"]) / 2 - (ntx[(x.month, x.day)] + ntn[(x.month, x.day)]) / 2)
        an.append(S.mean(vals) if vals else np.nan)
    ax.bar(days, an, color=["#1d3557" if a < 0 else "#e76f51" for a in an], width=0.8)
    ax.axhline(0, color="#333", lw=0.8)
    ax.set_ylabel("anomalia (°C)")
    ax.set_title("Anomalia da temperatura média diária, média de Lisboa, Porto, Coimbra e Bragança (normal de cada série)",
                 loc="left", fontsize=10.5, fontweight="bold")
    ax.grid(alpha=0.3)
    ax.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 5, 10, 15, 20, 25]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    stats["anomalia_diaria"] = {x.isoformat(): (None if np.isnan(a) else round(a, 1)) for x, a in zip(days, an)}
    ax2 = fig.add_subplot(2, 1, 2, sharex=ax)
    names = [n for n in ISD.values() if snow.get(n)]
    for j, nm in enumerate(names):
        ax2.scatter([t.date() for t in snow[nm]], [j] * len(snow[nm]), marker="*", s=90, color="#5fa8d3",
                    edgecolor="#1d3557", lw=0.6)
    ax2.set_yticks(range(len(names)), names, fontsize=9)
    ax2.set_ylim(-0.7, len(names) - 0.3)
    ax2.grid(alpha=0.3, axis="x")
    ax2.set_title("Neve nas observações sinópticas (06 e 18 UTC; tempo presente ou passado)", loc="left",
                  fontsize=10.5, fontweight="bold")
    fig.tight_layout()
    save(fig, "f3_cronologia.png")
    (DATA / "estatisticas_obs.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(stats["ghcn"], ensure_ascii=False, indent=1))
    for r in sorted(rows, key=lambda r: r["tmin"]):
        print(r)


if __name__ == "__main__":
    main()
