"""ERA5 para o estudo da vaga de frio de fevereiro de 1956 (NCAR RDA, OPeNDAP, sem conta).

Grava em dados/:
* era5_sinop.npz — 25/01 a 05/03/1956, de 6 em 6 h, domínio 50° W–60° E, 25–80° N a 0,5°:
  pressão ao nível do mar (hPa), geopotencial e temperatura aos 500 e aos 850 hPa (gpm, °C),
  temperatura a 2 m (°C);
* era5_iberia.npz — o mesmo período, de hora a hora, Península Ibérica (10,5° W–4° E,
  35,5–44° N) a 0,25°: temperatura a 2 m (°C) e, às 06 UTC, a espessura da neve (cm de neve,
  densidade do ERA5);
* era5_clim_fev.npz — médias mensais de fevereiro 1991–2020 (ds633.1) no domínio sinóptico:
  msl, z500, t850, t2m — a normal para as anomalias.

    cd backend && ../.venv/bin/python ../docs/casos/frio1956/fetch_era5_1956.py
"""
from __future__ import annotations

import asyncio
import datetime as dt
import sys
from pathlib import Path

import httpx
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "backend"))
from app.config import USER_AGENT  # noqa: E402
from app.era5 import ALL_LEVELS, G, _parse_dods  # noqa: E402

DAP = "https://thredds.rda.ucar.edu/thredds/dodsC/files/g"
OUT = HERE / "dados"
T0, T1 = dt.datetime(1956, 1, 25), dt.datetime(1956, 3, 5, 18)
H = dt.timedelta(hours=1)


def lon_pieces(lon0, lon1, stride):
    """Index ranges on the 0…359.75 grid, aligned to the stride, and their longitudes."""
    i0 = int(round((lon0 % 360) / 0.25))
    i1 = int(round((lon1 % 360) / 0.25))
    if lon0 < 0 <= lon1:
        last = i0 + ((1439 - i0) // stride) * stride             # same phase as i0
        first2 = (last + stride) - 1440
        return [(i0, last), (first2, i1)]
    return [(i0, i1)]


def axes(j0, j1, pieces, stride):
    lats = 90 - 0.25 * np.arange(j0, j1 + 1, stride)
    lons = np.concatenate([np.arange(a, b + 1, stride) * 0.25 for a, b in pieces])
    return lats, np.where(lons >= 180, lons - 360, lons)


async def get(c, sem, path, var, idx):
    url = f"{DAP}/{path}.dods?{var}.{var}{idx}".replace("[", "%5B").replace("]", "%5D")
    async with sem:
        for attempt in range(8):
            try:
                r = await c.get(url)
                if r.status_code == 200:
                    return _parse_dods(r.content)
                err = f"HTTP {r.status_code}"
            except httpx.HTTPError as e:
                err = str(e)
            await asyncio.sleep((30 if ("429" in err or "50" in err) else 5) * (attempt + 1))   # 429: the server asks us to slow down
    raise RuntimeError(f"{path} {var}: {err}")


async def box(c, sem, path, var, lead, j0, j1, pieces, stride):
    """One request over the whole longitude band (the server's time is in reading the file, not in the
    size of the answer), then the pieces are cut here."""
    if len(pieces) == 1:
        a, b = pieces[0]
        return await get(c, sem, path, var, f"{lead}[{j0}:{stride}:{j1}][{a}:{stride}:{b}]")
    full = await get(c, sem, path, var, f"{lead}[{j0}:{stride}:{j1}][0:{stride}:1439]")
    parts = [full[..., a // stride:b // stride + 1] for a, b in pieces]
    return np.concatenate(parts, axis=-1)


def months():
    m = T0.replace(day=1)
    while m <= T1:
        nxt = (m.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield m, nxt - H
        m = nxt


async def sinop(c, sem):
    s = 2
    j0, j1 = int((90 - 80) / 0.25), int((90 - 25) / 0.25)
    pcs = lon_pieces(-50, 60, s)
    lats, lons = axes(j0, j1, pcs, s)
    lz, lt = ALL_LEVELS.index(500), ALL_LEVELS.index(850)

    async def one_day(day):
        cp = OUT / "cache" / f"pl_{day:%Y%m%d}.npz"
        if cp.exists():
            zz = np.load(cp)
            return day, zz["z"], zz["t"]
        p = f"d633000/e5.oper.an.pl/{day:%Y%m}/e5.oper.an.pl.{{}}.{day:%Y%m%d}00_{day:%Y%m%d}23.nc"
        z, t = await asyncio.gather(
            box(c, sem, p.format("128_129_z.ll025sc"), "Z", f"[0:6:18][{lz}:{lt - lz}:{lt}]", j0, j1, pcs, s),
            box(c, sem, p.format("128_130_t.ll025sc"), "T", f"[0:6:18][{lz}:{lt - lz}:{lt}]", j0, j1, pcs, s))
        cp.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cp, z=z, t=t)
        print(f"níveis {day:%Y-%m-%d}", flush=True)
        return day, z, t

    days = []
    day = T0
    while day <= T1:
        days.append(day)
        day += 24 * H
    res = sorted(await asyncio.gather(*(one_day(d) for d in days)), key=lambda x: x[0])
    times, z5, z8, t5, t8 = [], [], [], [], []
    for day, z, t in res:
        for k in range(4):
            times.append(day + 6 * k * H)
            z5.append(z[k, 0] / G)
            z8.append(z[k, 1] / G)
            t5.append(t[k, 0] - 273.15)
            t8.append(t[k, 1] - 273.15)
    msl, t2 = [], []
    for m, last in months():
        a, b = max(T0, m), min(T1, last)
        ia, ib = int((a - m) / H), int((b - m) / H)
        p = f"d633000/e5.oper.an.sfc/{m:%Y%m}/e5.oper.an.sfc.{{}}.ll025sc.{m:%Y%m%d}00_{last:%Y%m%d}23.nc"
        x, y = await asyncio.gather(box(c, sem, p.format("128_151_msl"), "MSL", f"[{ia}:6:{ib}]", j0, j1, pcs, s),
                                    box(c, sem, p.format("128_167_2t"), "VAR_2T", f"[{ia}:6:{ib}]", j0, j1, pcs, s))
        msl += list(x / 100)
        t2 += list(y - 273.15)
        print(f"superfície {m:%Y-%m}", flush=True)
    np.savez_compressed(OUT / "era5_sinop.npz", times=np.array([t.isoformat() for t in times]),
                        lats=lats, lons=lons, msl=np.array(msl, np.float32), z500=np.array(z5, np.float32),
                        z850=np.array(z8, np.float32), t500=np.array(t5, np.float32),
                        t850=np.array(t8, np.float32), t2m=np.array(t2, np.float32))


async def iberia(c, sem):
    s = 1
    j0, j1 = int((90 - 44) / 0.25), int((90 - 35.5) / 0.25)
    pcs = lon_pieces(-10.5, 4, s)
    lats, lons = axes(j0, j1, pcs, s)
    t2, times, sd, sd_t = [], [], [], []
    for m, last in months():
        a, b = max(T0, m), min(T1 + 5 * H, last)
        ia, ib = int((a - m) / H), int((b - m) / H)
        p = f"d633000/e5.oper.an.sfc/{m:%Y%m}/e5.oper.an.sfc.{{}}.ll025sc.{m:%Y%m%d}00_{last:%Y%m%d}23.nc"
        x = await box(c, sem, p.format("128_167_2t"), "VAR_2T", f"[{ia}:{ib}]", j0, j1, pcs, s)
        t2 += list(x - 273.15)
        times += [m + (ia + k) * H for k in range(ib - ia + 1)]
        i6 = ia + ((6 - (m + ia * H).hour) % 24)
        y = await box(c, sem, p.format("128_141_sd"), "SD", f"[{i6}:24:{ib}]", j0, j1, pcs, s)
        rho = await box(c, sem, p.format("128_033_rsn"), "RSN", f"[{i6}:24:{ib}]", j0, j1, pcs, s)
        sd += list(np.where(rho > 0, y * 1000 / np.where(rho > 0, rho, 1) * 100, 0.0))   # m w.e. -> cm of snow
        sd_t += [m + (i6 + 24 * k) * H for k in range(len(y))]
        print(f"Ibéria {m:%Y-%m}", flush=True)
    np.savez_compressed(OUT / "era5_iberia.npz", times=np.array([t.isoformat() for t in times]),
                        lats=lats, lons=lons, t2m=np.array(t2, np.float32),
                        sd_times=np.array([t.isoformat() for t in sd_t]), sd=np.array(sd, np.float32))


async def clim(c, sem):
    s = 2
    j0, j1 = int((90 - 80) / 0.25), int((90 - 25) / 0.25)
    pcs = lon_pieces(-50, 60, s)
    lats, lons = axes(j0, j1, pcs, s)
    lz, lt = ALL_LEVELS.index(500), ALL_LEVELS.index(850)
    acc = {k: [] for k in ("msl", "z500", "t850", "t2m")}
    for y in range(1991, 2021):
        pl = f"d633001/e5.moda.an.pl/{y}/e5.moda.an.pl.{{}}.ll025sc.{y}010100_{y}120100.nc"
        sf = f"d633001/e5.moda.an.sfc/{y}/e5.moda.an.sfc.{{}}.ll025sc.{y}010100_{y}120100.nc"
        z, t, m, t2 = await asyncio.gather(
            box(c, sem, pl.format("128_129_z"), "Z", f"[1:1][{lz}:{lz}]", j0, j1, pcs, s),
            box(c, sem, pl.format("128_130_t"), "T", f"[1:1][{lt}:{lt}]", j0, j1, pcs, s),
            box(c, sem, sf.format("128_151_msl"), "MSL", "[1:1]", j0, j1, pcs, s),
            box(c, sem, sf.format("128_167_2t"), "VAR_2T", "[1:1]", j0, j1, pcs, s))
        acc["z500"].append(z[0, 0] / G)
        acc["t850"].append(t[0, 0] - 273.15)
        acc["msl"].append(m[0] / 100)
        acc["t2m"].append(t2[0] - 273.15)
        print(f"normal {y}", flush=True)
    np.savez_compressed(OUT / "era5_clim_fev.npz", lats=lats, lons=lons,
                        **{k: np.mean(v, 0).astype(np.float32) for k, v in acc.items()},
                        **{f"{k}_sd": np.std(v, 0).astype(np.float32) for k, v in acc.items()})


async def vento(c, sem):
    """u, v aos 850 hPa de 6 em 6 h (para as trajetórias), 25/01–25/02, domínio sinóptico."""
    s = 2
    j0, j1 = int((90 - 80) / 0.25), int((90 - 25) / 0.25)
    pcs = lon_pieces(-50, 60, s)
    lats, lons = axes(j0, j1, pcs, s)
    lt = ALL_LEVELS.index(850)

    async def one_day(day):
        cp = OUT / "cache" / f"uv_{day:%Y%m%d}.npz"
        if cp.exists():
            zz = np.load(cp)
            return day, zz["u"], zz["v"]
        p = f"d633000/e5.oper.an.pl/{day:%Y%m}/e5.oper.an.pl.{{}}.{day:%Y%m%d}00_{day:%Y%m%d}23.nc"
        u, v = await asyncio.gather(
            box(c, sem, p.format("128_131_u.ll025uv"), "U", f"[0:6:18][{lt}:{lt}]", j0, j1, pcs, s),
            box(c, sem, p.format("128_132_v.ll025uv"), "V", f"[0:6:18][{lt}:{lt}]", j0, j1, pcs, s))
        cp.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cp, u=u[:, 0], v=v[:, 0])
        print(f"vento {day:%Y-%m-%d}", flush=True)
        return day, u[:, 0], v[:, 0]

    days = [dt.datetime(1956, 1, 25) + dt.timedelta(days=k) for k in range(32)]
    res = sorted(await asyncio.gather(*(one_day(d) for d in days)), key=lambda x: x[0])
    times = [d + 6 * k * H for d, _, _ in res for k in range(4)]
    np.savez_compressed(OUT / "era5_uv850.npz", times=np.array([t.isoformat() for t in times]), lats=lats, lons=lons,
                        u=np.concatenate([u for _, u, _ in res]).astype(np.float32),
                        v=np.concatenate([v for _, _, v in res]).astype(np.float32))


async def main(which):
    OUT.mkdir(exist_ok=True)
    sem = asyncio.Semaphore(2)
    async with httpx.AsyncClient(timeout=600, headers={"User-Agent": USER_AGENT}) as c:
        for name, fn in (("sinop", sinop), ("iberia", iberia), ("clim", clim), ("vento", vento)):
            if (which and name not in which) or (not which and name == "vento"):
                continue
            await fn(c, sem)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
