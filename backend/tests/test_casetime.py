import datetime as dt
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from app import archive, casetime

BACKEND = Path(__file__).resolve().parents[1]


def T(*a):
    return dt.datetime(*a)


def _mk(root, model, run, step, name):
    p = root / model / run.strftime("%Y%m%d%H") / f"{step:03d}" / f"{name}.npz"
    p.parent.mkdir(parents=True, exist_ok=True)
    np.savez(p, x=np.zeros(1))


@pytest.fixture
def tmp_arch(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "FIELDS_DIR", tmp_path)
    _mk(tmp_path, "ecmwf", T(2026, 1, 28, 12), 0, "t_500")
    _mk(tmp_path, "era5", T(2026, 1, 28, 12), 0, "t_500")
    _mk(tmp_path, "era5", T(2026, 1, 28, 12), 3, "t_500")
    _mk(tmp_path, "gfs", T(2026, 1, 28, 12), 0, "t_500")
    _mk(tmp_path, "gfs", T(2026, 1, 28, 12), 3, "msl")
    return tmp_path


def test_run_step_at_step0(tmp_arch):
    assert casetime.run_step_at("ecmwf", T(2026, 1, 28, 12)) == (T(2026, 1, 28, 12), 0)


def test_run_step_at_intermediate(tmp_arch):
    assert casetime.run_step_at("era5", T(2026, 1, 28, 15)) == (T(2026, 1, 28, 12), 3)


def test_intermediate_without_upper_falls_back(tmp_arch):
    assert casetime.run_step_at("gfs", T(2026, 1, 28, 15)) == (T(2026, 1, 28, 15), 0)


def test_casetime_does_not_import_main():
    code = "import sys; import app.casetime; assert 'app.main' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True, cwd=BACKEND)
