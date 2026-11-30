import asyncio
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from app.grib import Field
from app.products import VAR_BY_ID, VEC_BY_ID
from test_products_dynamics import fake_model, synth

RUN = dt.datetime(2026, 11, 11)
REGION = "iberia"


def async_model(shift=0.0, **kw):
    m = fake_model(**kw)
    lats = np.arange(30, 50.0001, 0.25)
    lons = np.arange(-16, 8.0001, 0.25)

    async def fetch(run, step, keys, domain):
        return {k: Field(lats, lons, synth(k[0], k[1], lats + shift, lons)) for k in keys
                if m.has(*k)}

    async def list_steps(run):
        return [0]

    m.fetch, m.list_steps = fetch, list_steps
    m.covers_box = lambda *a: True
    m.outside_msg = lambda: "fora"
    m.source, m.resolution, m.reanalysis = "teste", "0.25°", False
    return m


def test_vectors_catalogue():
    want = {"qvec": "10⁻¹² m² kg⁻¹ s⁻¹", "ageo": "kt", "geo": "kt", "ivt": "kg m⁻¹ s⁻¹"}
    for vid, un in want.items():
        assert VEC_BY_ID[vid].units == un
    assert VEC_BY_ID["ivt"].upper is False and VEC_BY_ID["qvec"].upper is True


def _job(layers, **kw):
    from app.maps.compose import build_job
    return asyncio.run(build_job(async_model(**kw), RUN, 0, [0], REGION, layers))


def test_build_job_vectors_layer():
    job = _job([{"type": "vectors", "var": "qvec", "level": 700}])
    ly = job["layers"][0]
    assert ly["u"].shape == ly["v"].shape == (len(job["lats"]), len(job["lons"]))
    assert "Q-vectors 700 hPa" in ly["label"]
    assert np.isfinite(ly["u"]).mean() > 0.9


def test_render_job_draws_vectors():
    from app.maps.render import render_job
    job = _job([{"type": "fill", "var": "qdiv", "level": 700},
                {"type": "vectors", "var": "qvec", "level": 700},
                {"type": "vectors", "var": "ivt", "level": 0}])
    png, _ = render_job(job)
    assert png[:4] == b"\x89PNG"


def test_dynamics_presets():
    from app.maps.compose import PRESETS
    ids = ["avadv500", "qvec700", "fronto850", "thetaw850", "ageo300", "pv300", "ivt", "tapp"]
    for pid in ids:
        p = PRESETS[pid]
        assert p["group"] == "Dinâmica"
        for ly in p["layers"]:
            if "var" in ly:
                assert ly["var"] in VAR_BY_ID or ly["var"] in VEC_BY_ID, (pid, ly)


def test_every_dynamics_preset_builds():
    from app.maps.compose import PRESETS
    from app.maps.render import render_job
    for pid, p in PRESETS.items():
        if p.get("group") != "Dinâmica":
            continue
        job = _job([dict(x) for x in p["layers"]])
        png, _ = render_job(job)
        assert png[:4] == b"\x89PNG", pid


def test_diff_with_dynamics_var():
    from app.maps.diff import build_diff_job
    job = asyncio.run(build_diff_job((async_model(), RUN, 0), (async_model(shift=1.0), RUN, 0),
                                     "qdiv", 700, REGION))
    fill = next(ly for ly in job["layers"] if ly["type"] == "fill")
    assert "Forçamento vertical" in fill["label"]
    assert np.isfinite(fill["data"]).any()          # near-zero differences are blanked by design


def test_catalog_lists_vectors_and_groups():
    from app import main
    cat = asyncio.run(main.catalog("gfs"))
    assert {v["id"] for v in cat["vectors"]} >= {"qvec", "ageo", "geo", "ivt"}
    assert all("group" in p for p in cat["presets"])
    assert any(p["group"] == "Dinâmica" for p in cat["presets"])
