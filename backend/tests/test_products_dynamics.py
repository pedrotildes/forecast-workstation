import datetime as dt
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest

from app import dynamics
from app.grib import Field
from app.models import FieldUnavailable
from app.products import VAR_BY_ID, Ctx, Data, evaluate

ALL = [1000, 925, 850, 700, 500, 400, 300, 250]
SFC = {"msl", "sp", "t2m", "d2m", "u10", "v10"}


def fake_model(levels=ALL, hum=("r", "q"), name="Teste"):
    native = {"gh", "t", "u", "v", "w", *hum} | SFC
    return SimpleNamespace(name=name, id="teste", levels=list(levels), native=native,
                           has=lambda n, lv=0: n in native and (not lv or lv in levels))


def synth(name, lv, lats, lons, rng=None):
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    ln = np.log(1000.0 / lv) if lv else 0.0
    trough = np.exp(-((LA - 40) ** 2 + (LO + 2) ** 2) / 20)
    f = {
        "t": lambda: 288.0 - 48 * ln - 0.6 * (LA - 40) + 3 * trough,
        "u": lambda: 10 + 25 * ln * np.exp(-((LA - 42) ** 2) / 30) + 0 * LO,
        "v": lambda: 8 * np.sin(np.radians(LO * 9)) * ln + 0 * LA,
        "gh": lambda: 8000 * ln - 25 * (LA - 40) * (1 + ln) - 60 * trough,
        "r": lambda: 60 + 30 * np.cos(np.radians(LO * 9)) + 0 * LA,
        "q": lambda: 0.008 * (lv / 1000.0) ** 3 * (1 + 0.2 * np.cos(np.radians(LO * 9))) + 0 * LA,
        "w": lambda: 0.2 * np.sin(np.radians(LO * 9)) * np.cos(np.radians(LA * 6)),
        "sp": lambda: np.full_like(LA, 101300.0),
        "msl": lambda: 101300.0 - 800 * trough,
        "t2m": lambda: 288.0 - 0.6 * (LA - 40),
        "d2m": lambda: 283.0 - 0.6 * (LA - 40),
        "u10": lambda: 5.0 + 0 * LA,
        "v10": lambda: 2.0 + 0 * LA,
    }[name]()
    if rng is not None and name in ("t", "u", "v"):
        f = f + rng.normal(0, 0.3 if name == "t" else 0.5, f.shape)
    return np.asarray(f, np.float64)


def run(var_id, level=0, model=None, res=0.25, noise=False, drop=()):
    model = model or fake_model()
    lats = np.arange(30, 50.0001, res)
    lons = np.arange(-10, 10.0001, res)
    run_t = dt.datetime(2026, 11, 11)
    ctx = Ctx(model, run_t, 0, [0], level=level)
    var = VAR_BY_ID[var_id]
    needs = var.needs(ctx)
    rng = np.random.default_rng(1) if noise else None
    fields = {}
    for (name, lv), st in needs:
        if not model.has(name, lv) or name in drop:
            continue
        fields[((name, lv), st)] = Field(lats, lons, synth(name, lv, lats, lons, rng))
    return evaluate(var, Data(ctx, fields)), lats, lons


NEW = {"avort": "10⁻⁵ s⁻¹", "avadv": "10⁻⁹ s⁻²", "qdiv": "10⁻¹⁸ m kg⁻¹ s⁻¹",
       "fronto": "K/100 km/3 h", "ageo": "kt", "pv": "PVU", "thetaw": "°C",
       "mfc": "g/kg/12 h", "ivt": "kg m⁻¹ s⁻¹", "tapp": "°C", "theta": "K"}
LEVEL = {"pv": 400, "fronto": 850, "thetaw": 850, "mfc": 850}


def test_new_vars_registered():
    for vid, un in NEW.items():
        assert vid in VAR_BY_ID, vid
        assert VAR_BY_ID[vid].units == un, vid
        assert VAR_BY_ID[vid].group == ("Altitude" if vid == "theta" else "Dinâmica")


@pytest.mark.parametrize("vid", sorted(NEW))
def test_every_new_var_finite(vid):
    var = VAR_BY_ID[vid]
    lv = LEVEL.get(vid, 500) if var.upper else 0
    a, lats, lons = run(vid, lv)
    assert a.shape == (len(lats), len(lons))
    assert np.isfinite(a).mean() >= 0.9


def test_pv_without_neighbour_is_unavailable():
    with pytest.raises(FieldUnavailable, match="250 hPa"):
        run("pv", 250, fake_model(levels=[850, 700, 500, 250]))


def test_ivt_without_300_is_unavailable():
    with pytest.raises(FieldUnavailable):
        run("ivt", 0, fake_model(levels=[850, 700, 500, 250]))


def test_q_derived_from_r_for_era5_like():
    a, *_ = run("mfc", 850, fake_model(hum=("r",)))
    assert np.isfinite(a).mean() >= 0.9


def test_rh_derived_from_q_for_aifs_like():
    a, *_ = run("thetaw", 850, fake_model(hum=("q",)))
    assert np.isfinite(a).mean() >= 0.9


# --- the old finite-difference functions (before MetPy), kept here to compare against
R_E = 6371000.0


def _old_metrics(lats, lons):
    lat = np.deg2rad(lats)[:, None]
    dx = R_E * np.cos(lat) * np.deg2rad(np.gradient(lons))[None, :]
    dy = R_E * np.deg2rad(np.gradient(lats))[:, None] * np.ones_like(dx)
    return dx, dy, lat


def _old_vort(u, v, lats, lons):
    dx, dy, lat = _old_metrics(lats, lons)
    return np.gradient(v, axis=1) / dx - np.gradient(u, axis=0) / dy + u * np.tan(lat) / R_E


def _old_div(u, v, lats, lons):
    dx, dy, lat = _old_metrics(lats, lons)
    return np.gradient(u, axis=1) / dx + np.gradient(v, axis=0) / dy - v * np.tan(lat) / R_E


def _old_adv(s, u, v, lats, lons):
    dx, dy, _ = _old_metrics(lats, lons)
    return -(u * np.gradient(s, axis=1) / dx + v * np.gradient(s, axis=0) / dy)


def test_metpy_vort_matches_old():
    lats = np.arange(30, 50.0001, 0.25)
    lons = np.arange(-10, 10.0001, 0.25)
    u, v, t = (synth(n, 500, lats, lons) for n in ("u", "v", "t"))
    for new, old in ((dynamics.rel_vorticity(u, v, lats, lons), _old_vort(u, v, lats, lons)),
                     (dynamics.divergence(u, v, lats, lons), _old_div(u, v, lats, lons)),
                     (dynamics.advection(t, u, v, lats, lons), _old_adv(t, u, v, lats, lons))):
        p99 = np.nanpercentile(np.abs(old), 99)
        assert np.nanmax(np.abs(new - old)[2:-2, 2:-2]) <= 0.05 * p99


def test_fine_grid_second_derivatives_readable():
    for vid, lv in (("fronto", 850), ("qdiv", 700)):
        clean, *_ = run(vid, lv, res=0.0625)
        noisy, *_ = run(vid, lv, res=0.0625, noise=True)
        assert np.nanstd(noisy) <= 3 * np.nanstd(clean), vid


def test_q_missing_in_delivery_falls_back_to_r():
    """ICON-EU lists q but its pressure-level files only carry r: IVT and the moisture
    convergence must use r (with t) instead of failing."""
    for vid, lv in (("ivt", 0), ("mfc", 850)):
        a, *_ = run(vid, lv, drop=("q",))
        assert np.isfinite(a).mean() >= 0.9, vid


# --- review fix: IVT and PV must run on what the event archive keeps for forecast steps
GFS_PL = [1000, 975, 950, 925, 900, 850, 800, 750, 700, 650, 600, 550, 500,
          450, 400, 350, 300, 250, 200, 150, 100, 70, 50]
IFS_PL = [1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100, 50]
ICON_PL = [1000, 950, 925, 900, 875, 850, 825, 800, 775, 700, 600, 500, 400, 300, 250, 200, 150, 100]


def _archived(model):
    from app import archive
    return set(archive._keys(model, False))


def _needed(vid, model, level=0):
    ctx = Ctx(model, dt.datetime(2026, 11, 11), 0, [0], level=level)
    return {key for key, _ in VAR_BY_ID[vid].needs(ctx)}


def test_ivt_needs_only_archived_fields():
    for levels, hum in ((GFS_PL, ("r", "q")), (IFS_PL, ("r", "q")), (ICON_PL, ("r", "q")),
                        (IFS_PL, ("q",))):
        m = fake_model(levels=levels, hum=hum)
        assert _needed("ivt", m) <= _archived(m), (levels[:3], hum)


def test_pv300_needs_only_archived_fields_on_gfs():
    m = fake_model(levels=GFS_PL)
    assert _needed("pv", m, 300) <= _archived(m)


def test_ivt_on_archived_levels_only():
    m = fake_model(levels=GFS_PL)
    from app import archive
    kept = {lv for (_, lv) in archive._keys(m, False) if lv}
    a, *_ = run("ivt", 0, fake_model(levels=[p for p in GFS_PL if p in kept]))
    assert np.isfinite(a).mean() >= 0.9
