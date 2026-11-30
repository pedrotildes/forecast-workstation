import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest

from app import xsection
from test_xsection_pv import _synthetic_grid

LINE = (38.0, -8.0, 46.0, 4.0)


def _grid(with_w=True, rest=False):
    g = _synthetic_grid()
    if with_w:
        LA, LO = np.meshgrid(g["lats"], g["lons"], indexing="ij")
        g["w"] = (0.5 * np.sin(np.radians(LO * 9)) * np.ones((len(g["levels"]), 1, 1))).astype(np.float32)
    if rest:
        g["u"] = np.zeros_like(g["u"])
        g["v"] = np.zeros_like(g["v"])
    return g


def test_kinds_registered():
    for k in ("fronto", "mslant"):
        assert k in xsection.KINDS and k in xsection.TOP and k in xsection.DIFF


def test_compute_has_fronto_and_M():
    sec = xsection.compute(_grid(), *LINE)
    shape = (len(sec["p"]), len(sec["dist"]))
    for k in ("fronto", "M"):
        assert sec[k].shape == shape
        assert np.isfinite(sec[k]).mean() >= 0.9


def test_M_increases_with_f_x_at_rest():
    sec = xsection.compute(_grid(rest=True), *LINE)
    assert (np.diff(sec["M"], axis=1) > 0).all()


@pytest.mark.parametrize("kind,with_w", [("fronto", True), ("fronto", False), ("mslant", True)])
def test_render_new_kinds(kind, with_w):
    sec = xsection.compute(_grid(with_w=with_w), *LINE)
    meta = {"kind": kind, "title": "t", "subtitle": "s", "source": "teste", "a_name": "A", "b_name": "B"}
    png = xsection.render(sec, meta)
    assert png[:4] == b"\x89PNG"


@pytest.mark.parametrize("kind", ["fronto", "mslant"])
def test_render_multi_with_diff(kind):
    a = xsection.compute(_grid(), *LINE)
    b = xsection.compute(_grid(with_w=False), *LINE)
    items = [{"model": "gfs", "name": "GFS", "label": "GFS", "sec": a},
             {"model": "ecmwf", "name": "IFS", "label": "IFS", "sec": b}]
    meta = {"kind": kind, "title": "t", "subtitle": "s", "source": "teste", "a_name": "A",
            "b_name": "B", "diff": True}
    assert xsection.render_multi(items, meta)[:4] == b"\x89PNG"
