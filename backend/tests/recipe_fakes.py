"""Modelo falso para os testes das receitas: nunca vai à rede.

Usa-se com ``FORECAST_RECEITAS_MODELO="recipe_fakes:make_model"``. Os modelos são guardados
por id, para que o teste veja o mesmo objeto (e o mesmo ``fetch_calls``) que a biblioteca.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from app.grib import Field
from test_products_dynamics import synth

LEVELS = [1000, 925, 850, 700, 600, 500, 400, 300, 250]
SFC = {"msl", "sp", "t2m", "d2m", "u10", "v10", "swh", "wdir", "wper"}
UNITS = {"t": "K", "gh": "gpm", "u": "m s**-1", "v": "m s**-1", "w": "Pa s**-1", "r": "%",
         "q": "kg kg**-1", "msl": "Pa", "sp": "Pa", "t2m": "K", "d2m": "K",
         "u10": "m s**-1", "v10": "m s**-1", "swh": "m", "wdir": "degree", "wper": "s"}
WAVES = {"swh": 2.5, "wdir": 300.0, "wper": 11.0}
RUN = dt.datetime(2026, 11, 30, 0)

_MADE: dict[str, "FakeModel"] = {}


class FakeModel:
    resolution = "0.25°"
    source = "teste"
    coverage = None

    def __init__(self, model_id: str):
        self.id = model_id
        self.name = f"Teste {model_id}"
        if model_id.endswith("_r"):
            hum = ("r",)
        elif model_id.endswith("_q"):
            hum = ("q",)
        else:
            hum = ("r", "q")
        self.levels = list(LEVELS)
        self.native = {"gh", "t", "u", "v", "w", *hum} | SFC
        self.fetch_calls = 0

    def has(self, name: str, level: int = 0) -> bool:
        return name in self.native and (not level or level in self.levels)

    def covers(self, lat, lon) -> bool:
        return True

    def covers_box(self, lon0, lon1, lat0, lat1) -> bool:
        return True

    def outside_msg(self) -> str:
        return f"{self.name} não cobre este local"

    def last_nominal_step(self, run) -> int:
        return 48

    async def list_runs(self) -> list[dt.datetime]:
        return [RUN]

    async def list_steps(self, run) -> list[int]:
        return list(range(0, 49, 3))

    async def fetch(self, run, step, keys, domain) -> dict:
        self.fetch_calls += 1
        lats = np.arange(np.floor(domain.lat0), np.ceil(domain.lat1) + 0.001, 0.25)
        lons = np.arange(np.floor(domain.lon0), np.ceil(domain.lon1) + 0.001, 0.25)
        out = {}
        for name, lv in keys:
            if not self.has(name, lv):
                continue
            if name in WAVES:
                v = np.full((len(lats), len(lons)), WAVES[name])
            else:
                v = synth(name, lv, lats, lons)
            if name in ("t", "t2m"):
                v = v + 0.1 * step
            out[(name, lv)] = Field(lats, lons, v, UNITS[name])
        return out


def make_model(model_id: str) -> FakeModel:
    if model_id not in _MADE:
        _MADE[model_id] = FakeModel(model_id)
    return _MADE[model_id]


def reset() -> None:
    _MADE.clear()


class SemFakeModel(FakeModel):
    """Como o ICON-EU: um ``asyncio.Semaphore`` do próprio objeto, disputado por vários
    descarregamentos em paralelo. Um semáforo disputado fica preso ao primeiro event loop."""

    def __init__(self, model_id: str):
        super().__init__(model_id)
        import asyncio
        self._sem = asyncio.Semaphore(1)

    async def fetch(self, run, step, keys, domain) -> dict:
        import asyncio

        async def one():
            async with self._sem:
                await asyncio.sleep(0)

        await asyncio.gather(*(one() for _ in range(4)))
        return await super().fetch(run, step, keys, domain)


def make_sem_model(model_id: str) -> SemFakeModel:
    key = "sem:" + model_id
    if key not in _MADE:
        _MADE[key] = SemFakeModel(model_id)
    return _MADE[key]
