import datetime as dt

import numpy as np
import pytest
from metpy.units import units

import recipe_fakes
from app import archive
from app.grib import Field
from app.products import rh_from_q
from app.recipes import data
from test_products_dynamics import synth

REQ = {"fonte": "previsao", "modelo": "gfs", "run": "2026113000", "passo": 12,
       "regiao": "iberia", "p": {"_dados": "regiao", "nivel": 500}}
LINE = {"a": {"lat": 38.7, "lon": -9.1, "nome": "Lisboa"},
        "b": {"lat": 43.3, "lon": -2.0, "nome": "Bilbau"}}
EVENT = {"id": "kristin", "name": "Kristin", "region": "iberia",
         "start": "2026-01-28T00:00", "end": "2026-01-29T00:00", "models": ["ecmwf"]}
CASE_REQ = {"fonte": "caso", "modelo": "ecmwf", "evento": "kristin", "instante": "2026012812",
            "p": {"_dados": "regiao"}}
CASE_RUN = dt.datetime(2026, 1, 28, 12)


@pytest.fixture
def fake_env(monkeypatch):
    monkeypatch.setenv("FORECAST_RECEITAS_MODELO", "recipe_fakes:make_model")
    recipe_fakes.reset()
    yield
    recipe_fakes.reset()


@pytest.fixture
def tmp_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "FIELDS_DIR", tmp_path)
    monkeypatch.setattr(archive, "get_event", lambda eid: dict(EVENT) if eid == "kristin" else None)
    lats = np.arange(33, 47.0001, 0.25)
    lons = np.arange(-15, 7.0001, 0.25)
    keys = [(n, p) for n in ("t", "u", "v", "gh") for p in (850, 500)] + [("msl", 0)]
    for n, p in keys:
        f = Field(lats, lons, synth(n, p, lats, lons), recipe_fakes.UNITS[n])
        archive.save_field("ecmwf", CASE_RUN, 0, (n, p), f)
    return tmp_path


def ctx(**kw):
    return data.Ctx.from_request({**REQ, **kw})


def case_ctx(**kw):
    return data.Ctx.from_request({**CASE_REQ, **kw})


def line_ctx():
    return ctx(linha=LINE, p={"_dados": "linha"})


def test_campos_shapes_units_crs(fake_env):
    ds = data.campos(ctx(), ["gh", "t", "u", "v", "msl"], [850, 500])
    assert ds["t"].dims == ("isobaric", "latitude", "longitude")
    assert list(ds["isobaric"].values) == [850, 500] and ds["isobaric"].attrs["units"] == "hPa"
    assert ds["msl"].dims == ("latitude", "longitude")
    assert ds["t"].metpy.units == units.K and ds["gh"].metpy.units == units.m
    assert ds["t"].attrs["long_name"] and ds["time"].values == np.datetime64("2026-11-30T12:00")
    import metpy.calc as mpcalc
    vort = mpcalc.vorticity(ds["u"].sel(isobaric=500), ds["v"].sel(isobaric=500))
    assert np.isfinite(vort.values).mean() > 0.9


def test_campos_niveis_none_all_model_levels(fake_env):
    lv = data.campos(ctx(), ["t"])["isobaric"].values
    assert len(lv) == 9 and list(lv) == sorted(lv, reverse=True)


def test_q_from_r_and_r_from_q(fake_env):
    ds = data.campos(ctx(modelo="gfs_r"), ["q", "r", "t"], [850])
    q = ds["q"].sel(isobaric=850).values
    assert ds["q"].metpy.units == units("kg/kg").units and 0 < np.nanmin(q) and np.nanmax(q) < 0.03
    back = rh_from_q(ds["t"].sel(isobaric=850).values, q, 850.0)
    r = ds["r"].sel(isobaric=850).values
    ok = r < 99
    assert np.allclose(back[ok], r[ok], atol=0.5)

    ds = data.campos(ctx(modelo="gfs_q"), ["r"], [850, 500])
    r = ds["r"].values
    assert ds["r"].metpy.units == units.percent and np.nanmin(r) >= 0 and np.nanmax(r) <= 100
    assert np.isfinite(r).all()


def test_campos_unknown_var_is_receitaerro(fake_env):
    with pytest.raises(data.ReceitaErro, match="não existe"):
        data.campos(ctx(), ["xyz"])


def test_campos_level_model_lacks(fake_env):
    with pytest.raises(data.ReceitaErro, match="pediu 150 hPa"):
        data.campos(ctx(), ["t"], [150])


def test_campos_dados_nenhum(fake_env):
    with pytest.raises(data.ReceitaErro, match="Dados: nenhum"):
        data.campos(ctx(p={"_dados": "nenhum"}), ["t"])
    assert data.campos(ctx(p={"_dados": "nenhum"}), ["msl"], kind="regiao")["msl"].ndim == 2


def test_case_reads_archive_only(tmp_archive, fake_env):
    c = case_ctx()
    assert (c.run, c.passo, c.valido, c.regiao) == (CASE_RUN, 0, CASE_RUN, "iberia")
    ds = data.campos(c, ["t", "msl"], [850, 500])
    assert ds["t"].shape[0] == 2
    assert np.isfinite(ds["t"].values).all()
    assert recipe_fakes.make_model("ecmwf").fetch_calls == 0


def test_case_niveis_none_uses_archived_levels(tmp_archive, fake_env):
    ds = data.campos(case_ctx(), ["t"])
    assert list(ds["isobaric"].values) == [850, 500]


def test_case_never_calls_fetch(tmp_archive, fake_env):
    FAKE = recipe_fakes.make_model("ecmwf")
    with pytest.raises(data.ReceitaErro, match="850, 500 hPa; pediu 300 hPa"):
        data.campos(case_ctx(), ["t"], [300])
    with pytest.raises(data.ReceitaErro, match="t2m"):
        data.campos(case_ctx(), ["t2m"])
    assert FAKE.fetch_calls == 0


def test_archive_only_model(tmp_archive, fake_env):
    m = data.source_model(case_ctx())
    assert isinstance(m, data.ArchiveOnly)
    assert m.levels == [850, 500] and m.id == "ecmwf" and m.source == "teste"
    assert m.has("t", 850) and not m.has("t", 300) and m.has("msl") and not m.has("t2m")
    assert m.has("t") and not m.has("r")
    assert m.covers(40, -8) and not m.covers(60, 40)
    assert "fora da região do evento" in m.outside_msg()
    import asyncio
    assert asyncio.run(m.list_steps(CASE_RUN)) == [0]
    assert data.source_model(ctx()) is recipe_fakes.make_model("gfs")


def test_case_point_outside_event_region(tmp_archive, fake_env):
    with pytest.raises(data.ReceitaErro, match="fora da região do evento"):
        data.Ctx.from_request({**CASE_REQ, "ponto": {"lat": 60, "lon": 40, "nome": ""}})


def test_case_point_domain_clipped(tmp_archive, fake_env):
    c = case_ctx(ponto={"lat": 36.0, "lon": -12.0, "nome": "X"})
    d = data.domain_for(c, "ponto")
    assert (d.lon0, d.lat0) == (-13, 35) and (d.lon1, d.lat1) == (-7.0, 41.0)


def test_unknown_model_and_event(monkeypatch, tmp_archive):
    monkeypatch.delenv("FORECAST_RECEITAS_MODELO", raising=False)
    with pytest.raises(data.ReceitaErro, match="não existe"):
        data.Ctx.from_request({**REQ, "modelo": "nao_existe"})
    with pytest.raises(data.ReceitaErro, match="evento"):
        data.Ctx.from_request({**CASE_REQ, "evento": "outro"})


def test_corte_along_line(fake_env):
    cs = data.corte(line_ctx(), ["t", "u", "v"], pontos=50)
    assert cs["t"].dims == ("isobaric", "index") and cs.sizes["index"] == 50
    assert np.isfinite(cs["t"].values).all()
    assert data.linha_pontos(line_ctx()) == ((38.7, -9.1), (43.3, -2.0))


def test_ctx_json_roundtrip():
    c = ctx()
    assert data.Ctx.from_json(c.to_json()) == c
    import json
    json.dumps(c.to_json())
