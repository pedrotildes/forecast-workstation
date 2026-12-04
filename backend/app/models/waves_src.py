"""Wave fields (significant height, mean direction, peak period) as ordinary model fields.

IFS: the ECMWF Open Data "wave" stream (params swh, mwd, pp1d), fetched by byte range with the
model's own index/range helpers. GFS: GFS-Wave from NOMADS ``filter_gfswave.pl`` (HTSGW, DIRPW,
PERPW), one request clipped to the domain. Land is NaN (GRIB bitmap, handled by the decoder).
"""
from __future__ import annotations

import asyncio

import httpx

from ..config import HTTP_TIMEOUT, USER_AGENT
from ..grib import split_messages
from .base import Domain, FieldUnavailable, Key

WAVE = ("swh", "wdir", "wper")
IFS_PARAM = {"swh": "swh", "wdir": "mwd", "wper": "pp1d"}
GFS_VAR = {"swh": "HTSGW", "wdir": "DIRPW", "wper": "PERPW"}
GFS_SHORT = {"swh": "swh", "wdir": "dirpw", "wper": "perpw"}
UNITS = {"swh": "m", "wdir": "°", "wper": "s"}

GFS_WAVE_FILTER = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfswave.pl"


def is_wave(key: Key) -> bool:
    return key[0] in WAVE


async def ifs_download(model, c: httpx.AsyncClient, run, step, keys) -> dict[Key, bytes]:
    url, entries = await model._index(c, run, step, stream="wave")
    todo = []
    for k in keys:
        e = next((e for e in entries if e.get("param") == IFS_PARAM[k[0]]
                  and e.get("levtype", "sfc") == "sfc"), None)
        if e is not None:
            todo.append((k, e))
    if keys and not todo:
        raise FieldUnavailable("Sem ondas do ECMWF IFS neste passo")
    blobs = await asyncio.gather(*(model._range(c, url, e) for _, e in todo))
    return {k: b for (k, _), b in zip(todo, blobs)}


async def gfs_download(run, step, keys, domain: Domain) -> dict[Key, bytes]:
    from .gfs import _throttle
    params = [("dir", f"/gfs.{run:%Y%m%d}/{run:%H}/wave/gridded"),
              ("file", f"gfswave.t{run:%H}z.global.0p25.f{step:03d}.grib2")]
    params += [(f"var_{GFS_VAR[k[0]]}", "on") for k in keys]
    params += [("subregion", ""), ("leftlon", domain.lon0), ("rightlon", domain.lon1),
               ("toplat", domain.lat1), ("bottomlat", domain.lat0)]
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, headers={"User-Agent": USER_AGENT}) as c:
        for attempt in range(3):
            await _throttle()
            try:
                r = await c.get(GFS_WAVE_FILTER, params=params)
            except httpx.HTTPError:
                await asyncio.sleep(3 * (attempt + 1))
                continue
            if r.status_code == 200 and r.content[:4] == b"GRIB":
                break
            if r.status_code == 404:
                raise FieldUnavailable("GFS-Wave: passo indisponível")
            await asyncio.sleep(3 * (attempt + 1))
        else:
            raise FieldUnavailable("GFS-Wave: falhou")
    out: dict[Key, bytes] = {}
    for hdr, msg in split_messages(r.content):
        for k in keys:
            if hdr["shortName"] == GFS_SHORT[k[0]]:
                out.setdefault(k, msg)
    return out
