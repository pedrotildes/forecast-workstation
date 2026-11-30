"""Analysis time of a case: which archived (run, step) holds the analysis valid at t.

Kept apart from ``main`` so child processes (user recipes) can import it without
building the FastAPI app.
"""
from __future__ import annotations

import datetime as dt

from . import archive


def upper_ok(model_id: str, run: dt.datetime, step: int) -> bool:
    """True when the step holds pressure-level fields (not only surface ones)."""
    d = archive._path(model_id, run, step, ("t", 500)).parent
    return d.exists() and any(d.glob("t_*.npz"))


def run_step_at(model_id: str, t: dt.datetime) -> tuple[dt.datetime, int]:
    """(run, step) holding the analysis valid at t: the run at t, else a short step of the
    previous 6-hourly run (ERA5 3-hourly analyses)."""
    if 0 in archive.archived_steps(model_id, t):
        return t, 0
    r = t.replace(hour=(t.hour // 6) * 6)
    h = int((t - r).total_seconds() // 3600)
    if h and h in archive.archived_steps(model_id, r) and upper_ok(model_id, r, h):
        return r, h
    return t, 0
