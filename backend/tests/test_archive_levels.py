import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import archive


def test_key_levels_cover_dynamics():
    levels = [1000, 925, 850, 700, 650, 600, 500, 400, 300, 250, 200]
    native = {"gh", "t", "u", "v", "r", "msl", "sp"}
    m = SimpleNamespace(levels=levels, native=native,
                        has=lambda n, lv=0: n in native and (not lv or lv in levels))
    keys = set(archive._keys(m, False))
    assert {("u", 300), ("r", 1000), ("gh", 400), ("t", 925), ("v", 250)} <= keys
    assert ("t", 600) in keys
    assert ("t", 650) not in keys and ("u", 200) not in keys


def test_products_use_the_archived_levels():
    from app.products import ARCHIVE_LEVELS
    assert list(ARCHIVE_LEVELS) == archive.KEY_LEVELS


def test_archive_keys_include_waves_only_where_available():
    from app.models import MODELS
    assert ("swh", 0) in archive._keys(MODELS["ecmwf"], "key")
    assert ("wdir", 0) in archive._keys(MODELS["gfs"], "key")
    assert ("swh", 0) not in archive._keys(MODELS["aifs"], "key")


def test_archive_without_waves_is_unavailable():
    """Old archived event: the model has() the wave names, but fetch returns only atmosphere."""
    import asyncio
    import datetime as dt
    import numpy as np
    import pytest
    from app.grib import Field
    from app.maps.compose import build_job, preset_layers
    from app.models import FieldUnavailable
    from test_products_dynamics import fake_model, synth
    from test_wave_products import LATS, LONS

    m = fake_model()
    m.native = m.native | {"swh", "wdir", "wper"}
    m.has = lambda n, lv=0: n in m.native and (not lv or lv in m.levels)

    async def fetch(run, step, keys, domain):
        return {k: Field(LATS, LONS, synth(k[0], k[1], LATS, LONS)) for k in keys
                if k[0] not in ("swh", "wdir", "wper") and m.has(*k)}

    async def list_steps(run):
        return [0]

    m.fetch, m.list_steps = fetch, list_steps
    m.covers_box = lambda *a: True
    m.outside_msg = lambda: "fora"
    m.source, m.resolution, m.reanalysis = "teste", "0.25°", False
    run = dt.datetime(2026, 11, 11)
    with pytest.raises(FieldUnavailable):
        asyncio.run(build_job(m, run, 0, [0], "iberia", preset_layers("ondas", m)))
    layers = [{"type": "fill", "var": "swh"}, {"type": "contour", "var": "msl"}]
    with pytest.raises(FieldUnavailable, match="Sem ondas do"):
        asyncio.run(build_job(m, run, 0, [0], "iberia", layers))
