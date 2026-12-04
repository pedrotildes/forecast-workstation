import asyncio
import datetime as dt
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest

from app.grib import Field, regrid_like
from app.models import MODELS, FieldUnavailable
from app.products import VAR_BY_ID, VEC_BY_ID, wave_vectors
from test_products_dynamics import fake_model, synth

RUN = dt.datetime(2026, 11, 11)
REGION = "iberia"
LATS = np.arange(30, 50.0001, 0.25)
LONS = np.arange(-16, 8.0001, 0.25)


def wave_model(waves=True, wave_lons=LONS):
    """Fake model: msl on LONS, swh/wdir/wper on wave_lons, NaN on a land block."""
    m = fake_model()
    m.native = m.native | ({"swh", "wdir", "wper"} if waves else set())
    m.has = lambda n, lv=0: n in m.native and (not lv or lv in m.levels)

    async def fetch(run, step, keys, domain):
        out = {}
        for k in keys:
            if not m.has(*k):
                continue
            if k[0] in ("swh", "wdir", "wper"):
                la, lo = LATS, wave_lons
                base = {"swh": 2.5, "wdir": 300.0, "wper": 11.0}[k[0]]
                val = base + 0 * np.add.outer(la, lo)
                val[10:30, 20:40] = np.nan                       # land
            else:
                la, lo = LATS, LONS
                val = synth(k[0], k[1], la, lo)
            out[k] = Field(la, lo, val)
        return out

    async def list_steps(run):
        return [0]

    m.fetch, m.list_steps = fetch, list_steps
    m.covers_box = lambda *a: True
    m.outside_msg = lambda: "fora"
    m.source, m.resolution, m.reanalysis = "teste", "0.25°", False
    return m


def _job(layers, **kw):
    from app.maps.compose import build_job
    return asyncio.run(build_job(wave_model(**kw), RUN, 0, [0], REGION, layers))


def test_wave_vectors_direction():
    u, v = wave_vectors(np.array([90.0, 0.0, 225.0, np.nan]))
    np.testing.assert_allclose(u[:3], [-1, 0, np.sqrt(0.5)], atol=1e-9)
    np.testing.assert_allclose(v[:3], [0, -1, np.sqrt(0.5)], atol=1e-9)
    assert np.isnan(u[3]) and np.isnan(v[3])


def test_wave_vars_registered():
    assert VAR_BY_ID["swh"].group == VAR_BY_ID["wper"].group == "Mar"
    assert VEC_BY_ID["wavedir"].unit is True


def test_wave_var_unavailable_in_aifs():
    assert VAR_BY_ID["swh"].is_available(MODELS["aifs"]) is False
    assert VAR_BY_ID["wper"].is_available(MODELS["aifs"]) is False


def test_missing_wave_field_message():
    from app.maps.compose import build_job
    m = wave_model()                                   # has swh, but fetch returns none

    async def fetch(run, step, keys, domain):          # msl only, no wave field
        return {k: Field(LATS, LONS, synth(k[0], k[1], LATS, LONS)) for k in keys if k[0] == "msl"}

    m.fetch = fetch
    layers = [{"type": "fill", "var": "swh"}, {"type": "contour", "var": "msl"}]
    with pytest.raises(FieldUnavailable, match="Sem ondas do"):
        asyncio.run(build_job(m, RUN, 0, [0], REGION, layers))


def test_wave_arrows_masked_on_land():
    from app.maps.render import render_job
    job = _job([{"type": "fill", "var": "swh"}, {"type": "vectors", "var": "wavedir"}])
    ly = job["layers"][1]
    assert ly["unit"] is True
    assert ly["label"] == "Direção de propagação das ondas [setas]" or "Direção de propagação" in ly["label"]
    assert np.isnan(ly["u"][10:30, 20:40]).all()
    assert np.isfinite(ly["u"][0, 0])
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        png, _ = render_job(job)
    assert not [x for x in w if "mask" in str(x.message).lower()]
    assert png[:4] == b"\x89PNG"


def test_gather_aligns_mixed_grids():
    job = _job([{"type": "fill", "var": "swh"}, {"type": "contour", "var": "msl"},
                {"type": "vectors", "var": "wavedir"}], wave_lons=LONS + 0.125)
    shape = (len(job["lats"]), len(job["lons"]))
    for ly in job["layers"]:
        for k in ("data", "u", "v"):
            if k in ly:
                assert ly[k].shape == shape


def test_regrid_like_identity():
    f = Field(LATS, LONS, synth("msl", 0, LATS, LONS))
    g = regrid_like(f, LATS.copy(), LONS.copy())
    assert np.array_equal(g.values, f.values)


def test_regrid_like_bilinear_and_nan():
    f = Field(LATS, LONS, np.add.outer(LATS, LONS * 2))
    g = regrid_like(f, LATS[:5] + 0.125, np.array([-16.125, 0.125, 9.0]))
    np.testing.assert_allclose(g.values[0, 1], (30.125) + 0.25, atol=1e-9)
    assert np.isnan(g.values[:, 0]).all() and np.isnan(g.values[:, 2]).all()


def _coast_field():
    lats = np.arange(30.0, 31.01, 0.25)
    lons = np.arange(-10.0, -10.0 + 0.25 * 105, 0.25)           # 105 lons (atmosférica)
    v = np.add.outer(lats, lons).astype(np.float32)
    v[:, 60:] = np.nan                                           # terra a leste
    return lats, lons, v


def test_regrid_like_shared_nodes_keep_coast():
    lats, lons, v = _coast_field()
    f = Field(lats, lons[:104], v[:, :104])                      # grelha de ondas (104)
    g = regrid_like(f, lats, lons)
    assert g.values.dtype == f.values.dtype
    np.testing.assert_array_equal(g.values[:, :60], f.values[:, :60])   # costa incluída (col. 59)
    assert np.isnan(g.values[:, 60:]).all()


def test_regrid_angle_like_shared_nodes_keep_coast():
    from app.grib import regrid_angle_like
    lats, lons, v = _coast_field()
    d = ((v * 7) % 360).astype(np.float32)
    f = Field(lats, lons[:104], d[:, :104])
    g = regrid_angle_like(f, lats, lons)
    np.testing.assert_allclose(g.values[:, :60], f.values[:, :60], atol=1e-3)
    assert np.isnan(g.values[:, 60:]).all()


def test_regrid_angle_like_wraps_north():
    from app.grib import regrid_angle_like
    vals = np.where(np.arange(len(LONS)) % 2 == 0, 350.0, 10.0) * np.ones((len(LATS), 1))
    f = Field(LATS, LONS, vals)
    g = regrid_angle_like(f, LATS[:5], LONS[:-1] + 0.125)
    d = np.abs(((g.values + 180) % 360) - 180)               # distance to north
    assert (d < 11).all() and ((g.values >= 0) & (g.values < 360)).all()


def test_gather_wdir_not_averaged_as_angle():
    from app.maps.compose import build_job
    m = wave_model(wave_lons=LONS + 0.125)
    base = m.fetch

    async def fetch(run, step, keys, domain):
        out = await base(run, step, keys, domain)
        for k, f in out.items():
            if k[0] == "wdir":
                f.values[:] = np.where(np.arange(len(f.lons)) % 2 == 0, 350.0, 10.0)
        return out

    m.fetch = fetch
    job = asyncio.run(build_job(m, RUN, 0, [0], REGION, [{"type": "vectors", "var": "wavedir"}]))
    ly = job["layers"][0]
    ok = np.isfinite(ly["u"])
    assert ok.any() and (ly["v"][ok] < -0.9).all()           # waves travelling ~south, not east/west


def test_gather_reference_grid_is_not_the_wave_grid():
    job = _job([{"type": "fill", "var": "swh"}, {"type": "contour", "var": "msl"}],
               wave_lons=LONS + 0.125)
    np.testing.assert_allclose(job["lons"], LONS)
    assert np.isfinite(job["layers"][1]["data"]).all()


def test_unit_arrows_have_unit_length(monkeypatch):
    from app.maps import render
    from app.maps.render import render_job
    job = _job([{"type": "fill", "var": "swh"}, {"type": "vectors", "var": "wavedir"}])
    ly = job["layers"][1]
    # diverging directions: interpolation alone would shrink the vectors
    ang = np.radians(np.linspace(0, 360, ly["u"].shape[1])[None, :] * np.ones((ly["u"].shape[0], 1)))
    ly["u"], ly["v"] = (-np.sin(ang)).astype(np.float32), (-np.cos(ang)).astype(np.float32)
    ly["u"][10:30, 20:40] = np.nan
    ly["v"][10:30, 20:40] = np.nan
    seen = []
    orig = render._unit_grid

    def spy(*a, **k):
        r = orig(*a, **k)
        seen.append(r)
        return r

    monkeypatch.setattr(render, "_unit_grid", spy)
    png, _ = render_job(job)
    assert png[:4] == b"\x89PNG" and seen
    _, _, ug, vg = seen[0]
    ok = ~np.ma.getmaskarray(ug)
    assert ok.any() and (~ok).any()
    np.testing.assert_allclose(np.hypot(ug[ok], vg[ok]), 1.0, atol=1e-6)


def test_wave_presets_double_arrow_density():
    from app.maps.compose import PRESETS
    for p in ("ondas", "ondas_periodo"):
        assert PRESETS[p]["layers"][2]["density"] == 2.0


def test_unit_arrows_thinner_on_wider_regions(monkeypatch):
    from app.maps import render
    from app.maps.compose import build_job
    sizes = {}
    orig = render._unit_arrow_size
    for reg in ("portugal", "nea"):
        def spy(ax, shape, reg=reg):
            sizes[reg] = orig(ax, shape)
            return sizes[reg]
        monkeypatch.setattr(render, "_unit_arrow_size", spy)
        job = asyncio.run(build_job(wave_model(), RUN, 0, [0], reg,
                                    [{"type": "fill", "var": "swh"},
                                     {"type": "vectors", "var": "wavedir", "density": 2.0}]))
        render.render_job(job)
    (w_pt, l_pt), (w_nea, l_nea) = sizes["portugal"], sizes["nea"]
    assert w_nea < w_pt and l_nea < l_pt
    assert w_nea / l_nea < w_pt / l_pt                  # mais fina, não só mais pequena
    # Portugal a densidade 2.0 = tamanho anterior ao F3 (0.22 in, 0.0026 da largura dos eixos)
    assert l_pt == pytest.approx(0.22, rel=0.01)
    assert w_pt == pytest.approx(0.0026 * 12.0, rel=0.01)


def test_unit_arrow_length_follows_true_x_spacing(monkeypatch):
    from app.maps import render
    from app.maps.compose import build_job
    got = {}
    orig_size, orig_grid = render._unit_arrow_size, render._unit_grid

    def size(ax, shape):
        r = orig_size(ax, shape)
        got["size"] = r
        got["w_in"] = ax.get_position().width * ax.figure.get_figwidth()
        return r

    def grid(*a, **k):
        r = orig_grid(*a, **k)
        got["nx"] = r[0].shape[1]                          # arrows really drawn across
        return r

    monkeypatch.setattr(render, "_unit_arrow_size", size)
    monkeypatch.setattr(render, "_unit_grid", grid)
    out = {}
    for reg in ("portugal", "nea", "natl", "med", "madeira", "azores"):
        job = asyncio.run(build_job(wave_model(), RUN, 0, [0], reg,
                                    [{"type": "fill", "var": "swh"},
                                     {"type": "vectors", "var": "wavedir", "density": 2.0}]))
        render.render_job(job)
        w, l = got["size"]
        sx = got["w_in"] / got["nx"]
        assert l / sx == pytest.approx(0.6417, abs=0.02), reg
        out[reg] = (w / l, sx)
    for reg, (ratio, sx) in out.items():
        if sx < out["portugal"][1] * 0.98:
            assert ratio < out["portugal"][0], reg


@pytest.mark.parametrize("preset", ["ondas", "ondas_periodo"])
def test_wave_presets_render(preset):
    from app.maps.compose import PRESETS, build_job, preset_layers
    from app.maps.render import render_job
    assert PRESETS[preset]["group"] == "Mar"
    m = wave_model()
    job = asyncio.run(build_job(m, RUN, 0, [0], "nea", preset_layers(preset, m)))
    assert [l["type"] for l in job["layers"]] == ["fill", "contour", "vectors"]
    assert render_job(job)[0][:4] == b"\x89PNG"


def test_wave_preset_in_model_without_waves():
    from app.maps.compose import build_job, preset_layers
    m = wave_model(waves=False)                        # AIFS-like: no wave fields
    with pytest.raises(FieldUnavailable, match="não disponível no"):
        asyncio.run(build_job(m, RUN, 0, [0], "nea", preset_layers("ondas", m)))


def test_unit_grid_masks_coastal_cells():
    """A target point between a valid sea cell and a NaN land cell (validity ~0.5) gets no arrow."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from app.maps import render
    lats = np.linspace(40.0, 41.0, 11)
    lons = np.linspace(-10.0, -9.0, 11)
    u = np.ones((11, 11))
    v = np.zeros((11, 11))
    u[:, 6:] = np.nan                    # land east of lon -9.5 (sea cell at -9.5, land at -9.4)
    v[:, 6:] = np.nan
    ax = plt.axes(projection=render.PC)
    ax.set_extent([-10.0, -9.0, 40.0, 41.0], crs=render.PC)
    x, y, ug, vg = render._unit_grid(ax, lats, lons, u, v, 40)
    plt.close("all")
    xs = np.asarray(x)
    xx = xs if xs.ndim == 2 else np.broadcast_to(xs, ug.shape)
    near = (xx > -9.49) & (xx < -9.41)   # between the last sea cell and the first land cell
    assert near.any()
    assert np.ma.getmaskarray(ug)[near].all()
    assert (~np.ma.getmaskarray(ug)).any()   # open sea keeps its arrows
