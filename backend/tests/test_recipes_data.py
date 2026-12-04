import datetime as dt

import numpy as np
import pandas as pd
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


# ===================================================================== sondagem e série
def point_ctx(**kw):
    return ctx(ponto={"lat": 38.7, "lon": -9.1, "nome": "Lisboa"}, p={"_dados": "ponto"}, **kw)


def atl_ctx():
    return ctx(ponto={"lat": 40.0, "lon": -40.0, "nome": "Atlântico"}, p={"_dados": "ponto"})


def case_point_ctx(lat=38.7, lon=-9.1):
    return case_ctx(ponto={"lat": lat, "lon": lon, "nome": "P"}, p={"_dados": "ponto"})


SOND_COLS = ["pressure", "height", "temperature", "dewpoint", "direction", "speed",
             "u_wind", "v_wind"]


def test_sondagem_columns_units(fake_env):
    df = data.sondagem(point_ctx())
    assert list(df.columns) == SOND_COLS
    assert (np.diff(df["pressure"]) < 0).all()
    from metpy.units import pandas_dataframe_to_unit_arrays
    arr = pandas_dataframe_to_unit_arrays(df)
    assert arr["temperature"].units == units.degC
    assert arr["speed"].units == units.knot and arr["pressure"].units == units.hPa
    assert df.attrs["origem"] == "Teste gfs" and df["pressure"].notna().all()
    # direção/velocidade coerentes com u/v (no topo, vento de noroeste no fake: u > 0, v < 0)
    i = len(df) - 1
    assert np.isclose(df["speed"].iloc[i], np.hypot(df["u_wind"].iloc[i], df["v_wind"].iloc[i]))
    assert 270 < df["direction"].iloc[i] < 360


def test_sondagem_observada_no_station(fake_env, monkeypatch):     # ponto no meio do Atlântico
    from app import obs

    async def no_net(*a, **k):
        raise AssertionError("não deve ir à rede")
    monkeypatch.setattr(obs, "get_obs", no_net)
    with pytest.raises(data.ReceitaErro, match="km"):
        data.sondagem(atl_ctx(), observada=True)


def _obs_prof():
    return {"station": "08536", "name": "Lisboa (Gago Coutinho)", "lat": 38.77, "lon": -9.13,
            "time": "2026-11-30T12:00:00", "source": "teste",
            "p": [1013.0, 1000.0, 925.0, 850.0, 700.0, 500.0],
            "z": [100.0, 210.0, 870.0, 1550.0, 3100.0, 5800.0],
            "t": [16.0, 15.0, 11.0, 7.0, -2.0, -18.0],
            "td": [12.0, 11.0, 6.0, 0.0, -12.0, -30.0],
            "u": [0.0, 5.0, 10.0, 15.0, 20.0, 30.0], "v": [-5.0, 0.0, 5.0, 5.0, 0.0, -10.0]}


def test_sondagem_observada_station(fake_env, monkeypatch):
    from app import obs
    calls = []

    async def fake_get_obs(sid, when, *a, **k):
        calls.append((sid, when))
        return _obs_prof()
    monkeypatch.setattr(obs, "get_obs", fake_get_obs)
    df = data.sondagem(point_ctx(), observada=True)
    assert calls == [("08536", dt.datetime(2026, 11, 30, 12))]
    assert list(df.columns) == SOND_COLS and len(df) == 6
    assert df.attrs["origem"] == "Radiossonda Lisboa (Gago Coutinho)"
    assert df["direction"].iloc[0] == pytest.approx(360.0) and df["speed"].iloc[0] == pytest.approx(5.0)
    assert df["direction"].iloc[1] == pytest.approx(270.0)


def test_sondagem_observada_missing(fake_env, monkeypatch):
    from app import obs

    async def none(*a, **k):
        return None
    monkeypatch.setattr(obs, "get_obs", none)
    with pytest.raises(data.ReceitaErro, match=r"Lisboa.*km"):
        data.sondagem(point_ctx(), observada=True)


def test_sondagem_case_archive_only(tmp_archive, fake_env):
    df = data.sondagem(case_point_ctx())
    assert list(df["pressure"].iloc[1:]) == [850.0, 500.0]
    assert np.isfinite(df["temperature"]).all()
    assert recipe_fakes.make_model("ecmwf").fetch_calls == 0


def test_sondagem_case_point_near_region_edge(tmp_archive, fake_env):
    # iberia (-13…5°E, 35…45°N): o quadrado Domain.tile (43…49°N, 3…9°E) sai do arquivo
    df = data.sondagem(case_point_ctx(lat=44.5, lon=4.5))
    assert len(df) == 3 and np.isfinite(df["temperature"]).all()
    assert recipe_fakes.make_model("ecmwf").fetch_calls == 0


def test_sondagem_needs_point(fake_env):
    with pytest.raises(data.ReceitaErro, match="ponto"):
        data.sondagem(ctx())


def test_serie_same_columns_both_sources(tmp_archive, fake_env):
    a, b = data.serie(point_ctx(), horas=24), data.serie(case_point_ctx())
    assert list(a.columns) == list(b.columns)
    assert "d2m" in a.columns and a.units["t2m"] == "K"
    assert isinstance(a.index, pd.DatetimeIndex)
    assert a["t2m"].iloc[-1] > a["t2m"].iloc[0]          # o fake varia com o passo
    assert a.index.tz is None and a.index.name == "valido"
    assert a.index[0] == pd.Timestamp("2026-11-30T00:00") and len(a) == 9   # passos 0…24 de 3 h
    assert list(a.columns) == ["t2m", "d2m", "u10", "v10", "msl", "sp", "t850", "gh500"]
    assert a.units["t850"] == "K" and a.units["gh500"] == "gpm" and a.units["msl"] == "Pa"
    assert b.units == a.units


def test_serie_case_missing_is_nan_not_download(tmp_archive, fake_env):
    FAKE = recipe_fakes.make_model("ecmwf")
    b = data.serie(case_point_ctx())          # arquivo sem d2m nos passos horários
    assert b["d2m"].isna().any() and FAKE.fetch_calls == 0
    assert b.index[0] == pd.Timestamp("2026-01-28T00:00") and len(b) == 9
    assert b.loc["2026-01-28 12:00", "msl"] > 90000 and np.isfinite(b.loc["2026-01-28 12:00", "t850"])
    assert b["msl"].isna().sum() == 8


def test_serie_variaveis(fake_env):
    df = data.serie(point_ctx(), ["t2m", "t850"], horas=6)
    assert list(df.columns) == ["t2m", "t850"] and set(df.units) == {"t2m", "t850"}
    with pytest.raises(data.ReceitaErro, match="xyz"):
        data.serie(point_ctx(), ["xyz"])


# ===================================================================== um só event loop
@pytest.fixture
def sem_env(monkeypatch):
    monkeypatch.setenv("FORECAST_RECEITAS_MODELO", "recipe_fakes:make_sem_model")
    recipe_fakes.reset()
    yield
    recipe_fakes.reset()


def test_two_data_calls_share_one_loop(sem_env):
    # o ICON-EU guarda um asyncio.Semaphore no objeto do modelo: com asyncio.run por chamada,
    # a segunda chamada disputada falhava com «… is bound to a different event loop»
    a = data.campos(ctx(), ["t"], [850])
    b = data.campos(ctx(), ["gh"], [500])
    assert "t" in a and "gh" in b


def test_campos_then_serie_share_one_loop(sem_env):
    data.campos(point_ctx(), ["t"], [850])
    df = data.serie(point_ctx(), ["t2m"], horas=6)
    assert df["t2m"].notna().all()


def test_data_call_inside_running_loop_is_receitaerro(fake_env):
    import asyncio

    async def inside():
        data.campos(ctx(), ["t"], [850])

    with pytest.raises(data.ReceitaErro, match="asyncio"):
        asyncio.run(inside())


def test_recipe_campos_swh_units(fake_env):
    ds = data.campos(ctx(p={"_dados": "regiao"}), ["swh", "wdir", "wper", "msl"])
    assert ds["swh"].attrs["units"] == "m" and ds["swh"].dims == ("latitude", "longitude")
    assert ds["wdir"].attrs["units"] == "degree" and ds["wper"].attrs["units"] == "s"
    assert ds["swh"].attrs["long_name"] == "Altura significativa das ondas"
    assert ds["wdir"].attrs["long_name"] == "Direção de onde vêm as ondas"
    assert ds["wper"].attrs["long_name"] == "Período da onda dominante"
