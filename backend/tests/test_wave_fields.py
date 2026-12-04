"""Wave fields (swh, wdir, wper) as canonical fields of the GFS and ECMWF IFS (no network)."""
import asyncio
import datetime as dt

import httpx
import numpy as np
import pytest

from app.grib import Field
from app.models import MODELS, gfs as gfs_mod, waves_src
from app.models.base import Domain, FieldUnavailable
from app.models.ecmwf import ECMWF_IFS
from app.models.gfs import GFS

RUN = dt.datetime(2026, 12, 4, 0)
DOM = Domain(-20.0, 0.0, 30.0, 50.0)
WAVE_KEYS = [("swh", 0), ("wdir", 0), ("wper", 0)]


def _entry(param, n=10):
    return {"param": param, "levtype": "sfc", "_offset": 0, "_length": n}


def _patch_ifs(monkeypatch, wave_ok=True, wave_params=("swh", "mwd", "pp1d")):
    m = ECMWF_IFS()
    streams = []

    async def index(c, run, step, stream=None):
        streams.append(stream)
        if stream == "wave":
            if not wave_ok:
                raise FieldUnavailable("sem wave")
            return "url-wave", [_entry(p) for p in wave_params]
        return "url-oper", [_entry("msl")]

    async def rng(c, url, e):
        return f"{url}:{e['param']}".encode()

    monkeypatch.setattr(m, "_index", index)
    monkeypatch.setattr(m, "_range", rng)
    return m, streams


def test_wave_fields_only_in_gfs_and_ifs():
    for mid in ("gfs", "ecmwf"):
        assert all(MODELS[mid].has(n) for n in ("swh", "wdir", "wper"))
    for mid in ("aifs", "icon_eu"):
        assert not any(MODELS[mid].has(n) for n in ("swh", "wdir", "wper"))


def test_ifs_wave_keys_use_wave_stream(monkeypatch):
    m, streams = _patch_ifs(monkeypatch)
    out = asyncio.run(m._download(RUN, 24, WAVE_KEYS, DOM))
    assert out == {("swh", 0): b"url-wave:swh", ("wdir", 0): b"url-wave:mwd",
                   ("wper", 0): b"url-wave:pp1d"}
    assert streams == ["wave"]


def test_ifs_mixed_keys_split(monkeypatch):
    m, streams = _patch_ifs(monkeypatch)
    out = asyncio.run(m._download(RUN, 24, [("msl", 0), ("swh", 0)], DOM))
    assert out == {("msl", 0): b"url-oper:msl", ("swh", 0): b"url-wave:swh"}
    assert set(streams) == {None, "wave"}


def test_ifs_mixed_keys_wave_missing_keeps_atmos(monkeypatch):
    m, _ = _patch_ifs(monkeypatch, wave_ok=False)
    out = asyncio.run(m._download(RUN, 24, [("msl", 0), ("swh", 0)], DOM))
    assert out == {("msl", 0): b"url-oper:msl"}


def test_ifs_wave_only_missing_raises_clear_message(monkeypatch):
    m, _ = _patch_ifs(monkeypatch, wave_ok=False)
    with pytest.raises(FieldUnavailable, match="Sem ondas do ECMWF IFS"):
        asyncio.run(m._download(RUN, 24, WAVE_KEYS, DOM))


def test_ifs_wave_index_without_requested_params(monkeypatch):
    m, _ = _patch_ifs(monkeypatch, wave_params=("hmax",))
    with pytest.raises(FieldUnavailable, match="Sem ondas do ECMWF IFS"):
        asyncio.run(m._download(RUN, 24, WAVE_KEYS, DOM))
    out = asyncio.run(m._download(RUN, 24, [("msl", 0), ("swh", 0)], DOM))
    assert out == {("msl", 0): b"url-oper:msl"}


def test_ifs_index_stream_cache_names_and_streams(monkeypatch, tmp_path):
    from app.models import ecmwf
    monkeypatch.setattr(ecmwf, "GRIB_CACHE", tmp_path)
    monkeypatch.setattr(ecmwf, "utcnow", lambda: dt.datetime(2026, 12, 4, 12))
    tried = []

    class C:
        async def get(self, url):
            tried.append(url)
            if "-scwv-" not in url:
                return httpx.Response(404, request=httpx.Request("GET", url))
            return httpx.Response(200, text='{"param": "swh"}\n', request=httpx.Request("GET", url))

    m = ECMWF_IFS()
    run = dt.datetime(2026, 12, 4, 6)
    url, entries = asyncio.run(m._index(C(), run, 24, stream="wave"))
    assert url.endswith("-scwv-fc.grib2") and entries == [{"param": "swh"}]
    assert any("-wave-" in u for u in tried)
    d = tmp_path / "ecmwf" / "2026120406" / "024"
    assert (d / "index-wave.jsonl").exists() and (d / "source-wave.txt").exists()
    assert not (d / "index.jsonl").exists()


def test_gfs_wave_request(monkeypatch):
    from app.grib import split_messages  # noqa: F401
    seen = []

    async def get(self, url, params=None, **kw):
        seen.append((str(url), dict(params)))
        return httpx.Response(200, content=b"GRIB" + b"\0" * 20, request=httpx.Request("GET", str(url)))

    async def nothrottle():
        pass

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    monkeypatch.setattr(gfs_mod, "_throttle", nothrottle)
    monkeypatch.setattr(waves_src, "split_messages",
                        lambda b: iter([({"shortName": "swh"}, b"A"), ({"shortName": "dirpw"}, b"B"),
                                        ({"shortName": "perpw"}, b"C")]))
    out = asyncio.run(GFS()._download(RUN, 24, WAVE_KEYS, DOM))
    assert out == {("swh", 0): b"A", ("wdir", 0): b"B", ("wper", 0): b"C"}
    assert len(seen) == 1
    url, p = seen[0]
    assert url.endswith("filter_gfswave.pl")
    assert p["file"] == "gfswave.t00z.global.0p25.f024.grib2"
    assert p["dir"].endswith("/00/wave/gridded") and p["dir"].startswith("/gfs.20261204")
    assert all(p[f"var_{v}"] == "on" for v in ("HTSGW", "DIRPW", "PERPW"))
    assert (p["leftlon"], p["rightlon"], p["toplat"], p["bottomlat"]) == (-20.0, 0.0, 50.0, 30.0)


def test_gfs_wave_404(monkeypatch):
    async def get(self, url, params=None, **kw):
        return httpx.Response(404, request=httpx.Request("GET", str(url)))

    async def nothrottle():
        pass

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    monkeypatch.setattr(gfs_mod, "_throttle", nothrottle)
    with pytest.raises(FieldUnavailable, match="Sem ondas do GFS-Wave"):
        asyncio.run(GFS()._download(RUN, 24, WAVE_KEYS, DOM))


def test_gfs_wave_not_in_atmospheric_request(monkeypatch):
    seen = []

    async def get(self, url, params=None, **kw):
        seen.append((str(url), dict(params or {})))
        return httpx.Response(404, request=httpx.Request("GET", str(url)))

    async def nothrottle():
        pass

    async def nosleep(s):
        pass

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    monkeypatch.setattr(gfs_mod, "_throttle", nothrottle)
    monkeypatch.setattr(gfs_mod.asyncio, "sleep", nosleep)
    monkeypatch.setattr(waves_src.asyncio, "sleep", nosleep)
    monkeypatch.setattr(gfs_mod, "utcnow", lambda: RUN + dt.timedelta(hours=6))
    out = asyncio.run(GFS()._download(RUN, 24, [("msl", 0), ("swh", 0)], DOM))
    assert out == {}
    for url, p in seen:
        if url.endswith("filter_gfs_0p25.pl"):
            assert not any(k.startswith("var_") and k in ("var_HTSGW", "var_DIRPW", "var_PERPW") for k in p)


def test_wave_units_after_postprocess():
    f = lambda: Field(np.array([0.0]), np.array([0.0]), np.zeros((1, 1)), "")
    assert ECMWF_IFS()._postprocess(("wper", 0), f()).units == "s"
    assert ECMWF_IFS()._postprocess(("wdir", 0), f()).units == "°"
    assert GFS()._postprocess(("swh", 0), f()).units == "m"
