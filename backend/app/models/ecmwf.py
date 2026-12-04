"""ECMWF Open Data — IFS (HRES 0.25°) and AIFS Single.

Files are global GRIB2 with a JSON-lines ``.index`` giving the byte offset and
length of every message, so we fetch only the messages we need via HTTP range
requests (Herbie-style) and cache each one individually.  The AWS mirror is
used as a fallback when data.ecmwf.int is slow or unavailable.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json

import httpx

from ..config import GRIB_CACHE, HTTP_TIMEOUT, USER_AGENT
from ..grib import Field
from . import waves_src
from .base import Domain, FieldUnavailable, Key, Model, TTLCache, cycle_floor, utcnow

MIRRORS = ["https://data.ecmwf.int/forecasts",
           "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com"]
DIRECT_DAYS = 4                     # how long data.ecmwf.int keeps a run

PL = [1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100, 50]

# canonical -> (ECMWF param, is_upper)
_MAP = {
    "gh": ("gh", True), "t": ("t", True), "r": ("r", True), "q": ("q", True),
    "u": ("u", True), "v": ("v", True), "w": ("w", True),
    "msl": ("msl", False), "sp": ("sp", False), "t2m": ("2t", False),
    "d2m": ("2d", False), "u10": ("10u", False), "v10": ("10v", False),
    "tp": ("tp", False), "mucape": ("mucape", False), "pwat": ("tcwv", False),
    "tcc": ("tcc", False), "lcc": ("lcc", False), "mcc": ("mcc", False),
    "hcc": ("hcc", False), "gust": (("10fg", "10fg3", "10fg6"), False),
    "tmax": (("mx2t3", "mx2t6"), False), "tmin": (("mn2t3", "mn2t6"), False),
    # surface geopotential, only in the step-0 files of the IFS (not in ``native``: the maps and
    # soundings do not ask for it; the alert service reads the orography with it)
    "orog": ("z", False),
}


class _ECMWFBase(Model):
    global_download = True
    source = "© ECMWF Open Data (CC BY 4.0)"
    path_model = "ifs"
    resolution = "0.25°"
    levels = PL
    run_every = 6

    def __init__(self):
        self._idx_cache: dict = {}
        self._steps_cache = TTLCache(300)
        self._runs_cache = TTLCache(300)
        self._sem = asyncio.Semaphore(8)

    # --- layout ------------------------------------------------------
    def stream(self, run: dt.datetime) -> str:
        return "oper"

    def nominal_steps(self, run: dt.datetime) -> list[int]:
        raise NotImplementedError

    def last_nominal_step(self, run):
        return self.nominal_steps(run)[-1]

    def streams(self, run: dt.datetime) -> list[str]:
        return [self.stream(run)]

    def _url(self, mirror: str, run: dt.datetime, step: int, ext: str, s: str | None = None) -> str:
        s = s or self.stream(run)
        return (f"{mirror}/{run:%Y%m%d}/{run:%H}z/{self.path_model}/0p25/{s}/"
                f"{run:%Y%m%d%H}0000-{step}h-{s}-fc.{ext}")

    # --- discovery ---------------------------------------------------
    async def _exists(self, c: httpx.AsyncClient, run, step) -> bool:
        for m in MIRRORS:
            for st in self.streams(run):
                try:
                    r = await c.head(self._url(m, run, step, "index", st))
                    if r.status_code == 200:
                        return True
                except httpx.HTTPError:
                    continue
        return False

    async def list_runs(self) -> list[dt.datetime]:
        cached = self._runs_cache.get("runs")
        if cached is not None:
            return cached
        base = cycle_floor(utcnow(), self.run_every)
        cands = [base - dt.timedelta(hours=self.run_every * i)
                 for i in range(int(48 / self.run_every))]
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": USER_AGENT}) as c:
            ok = await asyncio.gather(*(self._exists(c, r, 0) for r in cands))
        runs = [r for r, good in zip(cands, ok) if good][:5]
        self._runs_cache.put("runs", runs)
        return runs

    async def list_steps(self, run: dt.datetime) -> list[int]:
        s = self._steps_cache.get(run)
        if s is not None:
            return s
        nominal = self.nominal_steps(run)
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": USER_AGENT}) as c:
            if await self._exists(c, run, nominal[-1]):
                n = len(nominal)
            else:  # binary search for the last produced step
                lo, hi = 0, len(nominal) - 1
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if await self._exists(c, run, nominal[mid]):
                        lo = mid
                    else:
                        hi = mid - 1
                n = lo + 1
        s = nominal[:n]
        self._steps_cache.put(run, s)
        return s

    # --- download ----------------------------------------------------
    async def _index(self, c: httpx.AsyncClient, run, step,
                     stream: str | None = None) -> tuple[str, list[dict]]:
        ck = (run, step) if stream is None else (run, step, stream)
        if ck in self._idx_cache:
            return self._idx_cache[ck]
        suffix = "" if stream is None else f"-{stream}"
        p = (GRIB_CACHE / self.id / run.strftime("%Y%m%d%H") / f"{step:03d}"
             / f"index{suffix}.jsonl")
        src = p.with_name(f"source{suffix}.txt")            # GRIB URL the cached index belongs to
        if p.exists() and src.exists():
            try:
                entries = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
                res = (src.read_text().strip(), entries)
                self._idx_cache[ck] = res
                return res
            except (OSError, json.JSONDecodeError):
                pass
        last_err = None
        # data.ecmwf.int keeps only the last few days: older runs come from the AWS mirror
        mirrors = MIRRORS if utcnow() - run < dt.timedelta(days=DIRECT_DAYS) else MIRRORS[1:]
        if stream is None:
            streams = self.streams(run)
        elif stream == "wave" and run.hour in (6, 18):
            streams = ["wave", "scwv"]
        else:
            streams = [stream]
        for m in mirrors:
            for st in streams:
                # S3 answers 503 "slow down" under load: retry with back-off before giving up
                for attempt in range(5):
                    try:
                        r = await c.get(self._url(m, run, step, "index", st))
                        r.raise_for_status()
                        text = r.text
                        entries = [json.loads(line) for line in text.splitlines() if line.strip()]
                        url = self._url(m, run, step, "grib2", st)
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_text(text)
                        src.write_text(url)
                        res = (url, entries)
                        self._idx_cache[ck] = res
                        return res
                    except httpx.HTTPStatusError as e:
                        last_err = e
                        if e.response.status_code < 500:
                            break                  # 404: not in this stream / on this mirror
                    except (httpx.HTTPError, json.JSONDecodeError) as e:
                        last_err = e
                    await asyncio.sleep(2.0 * 2 ** attempt)
        raise FieldUnavailable(f"{self.name}: index unavailable for {run:%Y%m%d%H} +{step}h ({last_err})")

    def _find(self, entries: list[dict], key: Key) -> dict | None:
        name, level = key
        if name not in _MAP:
            return None
        param, upper = _MAP[name]
        params = param if isinstance(param, tuple) else (param,)
        for e in entries:
            if e.get("param") not in params:
                continue
            if upper:
                if e.get("levtype") == "pl" and int(e.get("levelist", -1)) == level:
                    return e
            elif e.get("levtype") == "sfc":
                return e
        return None

    async def _range(self, c: httpx.AsyncClient, url: str, e: dict) -> bytes:
        a, n = int(e["_offset"]), int(e["_length"])
        async with self._sem:
            for attempt in range(5):
                slow = False
                try:
                    r = await c.get(url, headers={"Range": f"bytes={a}-{a + n - 1}"})
                    if r.status_code in (200, 206) and len(r.content) == n:
                        return r.content
                    slow = r.status_code in (429, 503)       # S3 "slow down"
                except httpx.HTTPError:
                    pass
                await asyncio.sleep((2.0 * 2 ** attempt) if slow else 1.0 * (attempt + 1))
        raise FieldUnavailable(f"download failed: {url} [{a}+{n}]")

    async def _download(self, run, step, keys, domain: Domain) -> dict[Key, bytes]:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, http2=False,
                                     headers={"User-Agent": USER_AGENT}) as c:
            url, entries = await self._index(c, run, step)
            todo = [(k, e) for k in keys if (e := self._find(entries, k))]
            blobs = await asyncio.gather(*(self._range(c, url, e) for _, e in todo))
        return {k: b for (k, _), b in zip(todo, blobs)}

    def _postprocess(self, key: Key, f: Field) -> Field:
        name = key[0]
        if name in waves_src.WAVE:
            f.units = waves_src.UNITS[name]
        elif name == "tp":
            if f.units.strip() == "m":       # IFS: metres; AIFS: kg m-2 (= mm)
                f.values = f.values * 1000.0
            f.units = "mm"
        elif name == "orog" and "m**2" in f.units.replace(" ", ""):
            f.values = f.values / 9.80665          # geopotential (m² s⁻²) -> m
            f.units = "m"
        elif name in ("tcc", "lcc", "mcc", "hcc"):
            if float(f.values.max()) <= 1.01:
                f.values = f.values * 100.0
            f.units = "%"
        return f


class ECMWF_IFS(_ECMWFBase):
    id = "ecmwf"
    name = "ECMWF IFS"
    path_model = "ifs"
    description = "ECMWF IFS HRES (Open Data) — 0.25°, 00/12Z até +360 h, 06/18Z até +144 h"
    native = {"gh", "t", "r", "q", "u", "v", "w", "msl", "sp", "t2m", "d2m",
              "u10", "v10", "tp", "mucape", "pwat", "tcc", "gust", "tmax", "tmin",
              *waves_src.WAVE}

    async def _download(self, run, step, keys, domain: Domain) -> dict[Key, bytes]:
        wave = [k for k in keys if waves_src.is_wave(k)]
        atmos = [k for k in keys if not waves_src.is_wave(k)]
        if not wave:
            return await super()._download(run, step, keys, domain)
        out: dict[Key, bytes] = {}
        if atmos:
            out = await super()._download(run, step, atmos, domain)
        try:
            async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, http2=False,
                                         headers={"User-Agent": USER_AGENT}) as c:
                out.update(await waves_src.ifs_download(self, c, run, step, wave))
        except FieldUnavailable:
            if not atmos:
                raise FieldUnavailable(f"Sem ondas do {self.name} neste run/passo "
                                       "(as ondas saem nos runs das 00 e 12 UTC)") from None
        return out

    def stream(self, run):
        # 06/18Z runs are published in the "oper" stream too (formerly "scda", to +90 h)
        return "oper"

    def streams(self, run):
        # older 06/18Z runs (e.g. January 2026 on the AWS mirror) are still under "scda"
        return ["oper", "scda"] if run.hour in (6, 18) else ["oper"]

    def nominal_steps(self, run):
        if run.hour in (0, 12):
            return list(range(0, 144, 3)) + list(range(144, 361, 6))
        return list(range(0, 145, 3))


class ECMWF_AIFS(_ECMWFBase):
    id = "aifs"
    name = "ECMWF AIFS"
    path_model = "aifs-single"
    description = "ECMWF AIFS Single (modelo de IA) — 0.25°, 4 runs/dia, até +360 h"
    native = {"gh", "t", "q", "u", "v", "w", "msl", "sp", "t2m", "d2m",
              "u10", "v10", "tp", "pwat", "tcc", "lcc", "mcc", "hcc"}

    def nominal_steps(self, run):
        return list(range(0, 361, 6))


# ---------------------------------------------------------------------------
# ECMWF ENS (51 members) probability products ("ep"): probability that the 850 hPa
# temperature standardized anomaly (w.r.t. the model climate) exceeds ±1/1.5/2 σ.
ENS_PROB = {
    "p_gt1": "ptsa_gt_1stdev", "p_gt1p5": "ptsa_gt_1p5stdev", "p_gt2": "ptsa_gt_2stdev",
    "p_lt1": "ptsa_lt_1stdev", "p_lt1p5": "ptsa_lt_1p5stdev", "p_lt2": "ptsa_lt_2stdev",
}


class ECMWF_ENS_EP(_ECMWFBase):
    id = "ens"
    name = "ECMWF ENS"
    path_model = "ifs"
    description = "ECMWF ENS 51 membros — probabilidades de anomalia de T850 (12 em 12 h, até +360 h)"
    native = set(ENS_PROB)
    levels = []
    run_every = 12

    def stream(self, run):
        return "enfo"

    @staticmethod
    def _file_step(step: int) -> int:
        return 240 if step <= 240 else 360

    def _url(self, mirror, run, step, ext, s=None):
        fs = self._file_step(step)
        return (f"{mirror}/{run:%Y%m%d}/{run:%H}z/ifs/0p25/enfo/"
                f"{run:%Y%m%d%H}0000-{fs}h-enfo-ep.{ext}")

    def nominal_steps(self, run):
        return list(range(12, 361, 12))

    async def list_steps(self, run):
        s = self._steps_cache.get(run)
        if s is not None:
            return s
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": USER_AGENT}) as c:
            full = await self._exists(c, run, 360)
        s = list(range(12, 361 if full else 241, 12))
        self._steps_cache.put(run, s)
        return s

    async def _download(self, run, step, keys, domain):
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, headers={"User-Agent": USER_AGENT}) as c:
            url, entries = await self._index(c, run, self._file_step(step))
            todo = []
            for k in keys:
                param = ENS_PROB.get(k[0])
                e = next((e for e in entries if e.get("param") == param
                          and str(e.get("step")) == str(step)), None)
                if e:
                    todo.append((k, e))
            blobs = await asyncio.gather(*(self._range(c, url, e) for _, e in todo))
        return {k: b for (k, _), b in zip(todo, blobs)}

    def _postprocess(self, key, f):
        f.units = "%"          # ECMWF "ep" probabilities are already in percent
        return f


ENS = ECMWF_ENS_EP()
