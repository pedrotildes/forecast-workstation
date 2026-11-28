import datetime as dt
import math

import numpy as np
import pytest

from app import archive, trajectories as tj
from app.grib import Field
from app.models.base import Domain

R = 6.371e6
LATS = np.arange(30.0, 50.01, 0.5)
LONS = np.arange(-30.0, 0.01, 0.5)
P = np.array([1000, 925, 850, 700, 500, 300, 200, 100], dtype=float)


def make_w(u=0.0, v=0.0, w=0.0, sp=1050.0, nt=6, step_h=6):
    """Synthetic winds; u, v, w may be callables f(t_h, lat2d, lon2d) or constants."""
    T, L, ny, nx = nt, len(P), len(LATS), len(LONS)
    LA, LO = np.meshgrid(LATS, LONS, indexing="ij")
    out = {"hours": np.arange(nt) * float(step_h), "lats": LATS, "lons": LONS, "P": P}
    for name, val in (("u", u), ("v", v), ("w", w)):
        a = np.zeros((T, L, ny, nx), np.float32)
        for k in range(T):
            a[k] = (val(out["hours"][k], LA, LO) if callable(val) else val)
        out[name] = a
    gh = (8000 * np.log(1000 / P))[None, :, None, None] * np.ones((T, 1, ny, nx))
    out["gh"] = gh.astype(np.float32)
    out["sp"] = np.full((T, ny, nx), sp, np.float32)
    return out


def test_uniform_ascent():
    W = make_w(w=-0.5)
    tr = tj.integrate(W, np.array([[-15.0, 40.0, 900.0]]), hours=24)
    assert abs(tr["p"][24, 0] - (900 - 0.5 * 24 * 3600 / 100)) < 1
    assert abs(tr["lon"][24, 0] + 15) < 1e-6 and abs(tr["lat"][24, 0] - 40) < 1e-6
    assert tr["end"][0] == 0


def test_solid_rotation_closes():
    lat0, lon0, period = 40.0, -15.0, 24 * 3600.0
    om = 2 * math.pi / period

    def u(t, LA, LO):
        return -om * (LA - lat0) * math.pi / 180 * R

    def v(t, LA, LO):
        return om * (LO - lon0) * math.pi / 180 * R * np.cos(np.radians(lat0))

    W = make_w(u=u, v=v)
    seed = np.array([[lon0 + 3.0, lat0, 850.0]])
    tr = tj.integrate(W, seed, hours=24)
    d = math.hypot((tr["lon"][24, 0] - seed[0, 0]) * 111.2 * math.cos(math.radians(lat0)),
                   (tr["lat"][24, 0] - seed[0, 1]) * 111.2)
    assert d < 30, d


def test_time_interpolation():
    W = make_w(u=lambda t, LA, LO: np.full_like(LA, 10.0 if t < 6 else 0.0))
    tr = tj.integrate(W, np.array([[-20.0, 40.0, 850.0]]), hours=12)
    # u = 10 m/s at 0 h, 0 at 6 h, linear: distance = 10 * 6 h / 2 = 108 km
    km = (tr["lon"][12, 0] + 20) * 111.2 * math.cos(math.radians(40))
    assert abs(km - 108) / 108 < 0.02, km


def test_leaves_domain():
    W = make_w(u=30.0)
    tr = tj.integrate(W, np.array([[-2.0, 40.0, 850.0]]), hours=24)
    assert tr["end"][0] == 1
    valid = ~np.isnan(tr["lon"][:, 0])
    assert valid[0] and not valid[-1]
    assert np.nanmax(tr["lon"][:, 0]) <= LONS[-1] + 1e-9


def test_ground_clamp():
    W = make_w(w=1.0, sp=950.0)
    tr = tj.integrate(W, np.array([[-15.0, 40.0, 900.0]]), hours=24)
    assert np.nanmax(tr["p"][:, 0]) <= 949.0 + 1e-6
    assert tr["end"][0] == 2


def test_z_follows_gh():
    W = make_w()
    tr = tj.integrate(W, np.array([[-15.0, 40.0, 500.0]]), hours=6)
    assert abs(tr["z"][0, 0] - 8000 * math.log(2)) < 60


def test_load_winds_reads_archive_only(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "FIELDS_DIR", tmp_path)
    runs = [dt.datetime(2026, 11, 11, 0), dt.datetime(2026, 11, 11, 6)]
    shape = (len(LATS), len(LONS))
    for r in runs:
        for name in ("u", "v", "w", "gh"):
            for p in P:
                archive.save_field("gfs", r, 0, (name, int(p)), Field(LATS, LONS, np.ones(shape, np.float32), ""))
        archive.save_field("gfs", r, 0, ("sp", 0), Field(LATS, LONS, np.full(shape, 101000.0, np.float32), "Pa"))
    times = [{"time": r.isoformat(), "run": f"{r:%Y%m%d%H}", "step": 0} for r in runs]
    W = tj.load_winds("gfs", times, Domain(-29.0, -1.0, 31.0, 49.0))
    assert W["u"].shape[:2] == (2, len(P)) and list(W["hours"]) == [0.0, 6.0]
    assert W["P"][0] > W["P"][-1] and W["lats"][0] < W["lats"][-1]
    assert abs(float(np.nanmean(W["sp"])) - 1010.0) < 0.5
    # w missing at one instant → ValueError
    (tmp_path / "gfs" / "2026111106" / "000" / "w_500.npz").unlink()
    for p in P:
        f = tmp_path / "gfs" / "2026111106" / "000" / f"w_{int(p)}.npz"
        if f.exists():
            f.unlink()
    with pytest.raises(ValueError):
        tj.load_winds("gfs", times, Domain(-29.0, -1.0, 31.0, 49.0))
