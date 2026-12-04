"""O slide sinótico da agitação marítima usa o mapa de ondas (alerts/figures.py)."""
import asyncio
import datetime as dt
from pathlib import Path

import pytest
from PIL import Image

from alerts_social_helpers import dia, evento
from app.alerts import figures
from app.alerts.social import escolha, frases, texto
from app.alerts.social import ficha as F
from app.models import MODELS, FieldUnavailable

AGORA = dt.datetime(2026, 12, 3, 8, 30, tzinfo=dt.timezone.utc)
R06 = dt.datetime(2026, 12, 3, 6)
R00 = dt.datetime(2026, 12, 3, 0)
R18 = dt.datetime(2026, 12, 2, 18)


def _ev():
    ev = evento("mar", [dia(3)], ["Faro"], "laranja")
    ev["last_run"] = "2026-12-03T06:00:00"
    return ev


def _fake(monkeypatch, com_ondas, runs=None, steps=None):
    """com_ondas: runs onde o preset «ondas» renderiza. Devolve a lista de (run, preset)."""
    m = MODELS["ecmwf"]
    chamadas = []

    async def best_run():
        return R06

    async def list_runs():
        return runs or [R06, R18, R00]

    async def list_steps(run):
        return steps or list(range(0, 121, 3))

    async def build_job(model, run, step, steps, region, layers):
        chamadas.append((run, layers))
        if layers == "ondas" and run not in com_ondas:
            raise FieldUnavailable("sem ondas")
        return (run, layers)

    monkeypatch.setattr(m, "best_run", best_run, raising=False)
    monkeypatch.setattr(m, "list_runs", list_runs, raising=False)
    monkeypatch.setattr(m, "list_steps", list_steps, raising=False)
    monkeypatch.setattr("app.maps.compose.build_job", build_job)
    monkeypatch.setattr("app.maps.compose.preset_layers", lambda preset, model: preset)
    monkeypatch.setattr(figures, "render_job", lambda job: (b"PNG-" + job[1].encode(), None))
    return chamadas


def test_synoptic_preset_for_mar():
    assert figures.synoptic_preset({"phen": "mar"}) == "ondas"
    assert figures.synoptic_preset({"phen": "vento"}) == "sfc_precip"


def test_synoptic_mar_uses_newest_run_with_waves(monkeypatch):
    chamadas = _fake(monkeypatch, {R00})
    png, preset = asyncio.run(figures.synoptic_with_preset(_ev(), {}))
    assert preset == "ondas" and png == b"PNG-ondas"
    assert [c[0] for c in chamadas] == [R06, R00]          # 18Z não é run 00/12
    assert chamadas[-1] == (R00, "ondas")


def test_synoptic_mar_never_tries_newer_partial_run(monkeypatch):
    r12 = dt.datetime(2026, 12, 3, 12)
    chamadas = _fake(monkeypatch, {r12, R00}, runs=[r12, R06, R00])
    png, preset = asyncio.run(figures.synoptic_with_preset(_ev(), {}))
    assert preset == "ondas" and png == b"PNG-ondas"
    assert [c[0] for c in chamadas] == [R06, R00]          # 12Z (mais recente que a melhor) nunca


def test_synoptic_mar_skips_wave_step_far_from_peak(monkeypatch):
    chamadas = _fake(monkeypatch, {R06, R00}, steps=[72, 75, 78])   # passo mais próximo: > 3 h do pico
    png, preset = asyncio.run(figures.synoptic_with_preset(_ev(), {}))
    assert (png, preset) == (b"PNG-sfc_precip", "sfc_precip")
    assert all(c[1] != "ondas" for c in chamadas)


def test_synoptic_other_phenomenon_unchanged(monkeypatch):
    chamadas = _fake(monkeypatch, set())
    ev = evento("vento", [dia(3)], ["Faro"], "laranja")
    ev["last_run"] = "2026-12-03T06:00:00"
    png, preset = asyncio.run(figures.synoptic_with_preset(ev, {}))
    assert preset == "sfc_precip" and chamadas == [(R06, "sfc_precip")]
    assert asyncio.run(figures.synoptic(ev, {})) == png


def _png(p: Path):
    Image.new("RGB", (80, 60), "white").save(p, "PNG")
    return p


def test_synoptic_mar_falls_back_and_caption_follows(monkeypatch, tmp_path):
    chamadas = _fake(monkeypatch, set())
    monkeypatch.setattr(figures, "FIG_DIR", tmp_path / "figs")
    monkeypatch.setattr(figures, "load_npz", lambda run, phen: {})
    monkeypatch.setattr(figures, "load_det", lambda run, phen: {})
    ev = _ev()
    png, preset = asyncio.run(figures.synoptic_with_preset(ev, {}))
    assert (png, preset) == (b"PNG-sfc_precip", "sfc_precip")
    assert chamadas[-1] == (R06, "sfc_precip")
    out = asyncio.run(figures.render_all(ev, log=lambda m: None))
    assert [c for n, p, c in out if n == "sinoptico"] == ["Situação sinóptica (ECMWF IFS)"]
    d = tmp_path / "figs" / ev["id"] / "2026120306"
    assert (d / "sinoptico_preset.txt").read_text() == "sfc_precip"
    assert figures.used_synoptic_preset(ev, d / "sinoptico.png") == "sfc_precip"
    _png(d / "sinoptico.png")
    assert _slide_subtitulo(ev, d / "sinoptico.png") == frases.SUBTITULO_SINOPTICO["sfc_precip"]


def _slide_subtitulo(ev, png):
    resumo = escolha.resumo_situacao([ev], [])
    figs = {"prob_mar": png, "sinoptico": png}
    txt = texto.texto([ev], "completa", [])
    proposta, _ = F.ficha([ev], "completa", [], figs, txt, resumo, AGORA)
    return [s for s in proposta["slides"] if s["figura"] == "sinoptico.png"][0]["subtitulo"]


def test_render_all_caption_ondas(monkeypatch, tmp_path):
    _fake(monkeypatch, {R06})
    monkeypatch.setattr(figures, "FIG_DIR", tmp_path / "figs")
    monkeypatch.setattr(figures, "load_npz", lambda run, phen: {})
    monkeypatch.setattr(figures, "load_det", lambda run, phen: {})
    ev = _ev()
    out = asyncio.run(figures.render_all(ev, log=lambda m: None))
    assert [c for n, p, c in out if n == "sinoptico"] == ["Ondas: altura, direção e período (ECMWF IFS)"]


def test_used_synoptic_preset_invalid_or_absent(tmp_path):
    ev = _ev()
    assert figures.used_synoptic_preset(ev, tmp_path / "sinoptico.png") == "sfc_precip"
    (tmp_path / "sinoptico_preset.txt").write_text("lixo")
    assert figures.used_synoptic_preset(ev, tmp_path / "sinoptico.png") == "sfc_precip"
    (tmp_path / "sinoptico_preset.txt").write_text("ondas")
    assert figures.used_synoptic_preset(ev, tmp_path / "sinoptico.png") == "ondas"
    out = tmp_path / "outro"
    assert figures.used_synoptic_preset({"phen": "neve"}, out / "sinoptico.png") == "t850"
    assert figures.used_synoptic_preset({"phen": "vento"}, out / "sinoptico.png") == "sfc_precip"


def test_synoptic_mar_waves_error_falls_back(monkeypatch):
    _fake(monkeypatch, {R06})
    orig = figures.render_job

    def render(job):
        if job[1] == "ondas":
            raise RuntimeError("boom")
        return orig(job)

    monkeypatch.setattr(figures, "render_job", render)
    logs = []
    assert asyncio.run(figures.synoptic_with_preset(_ev(), {}, logs.append)) == (b"PNG-sfc_precip", "sfc_precip")
    assert logs


def test_synoptic_mar_build_error_falls_back(monkeypatch):
    _fake(monkeypatch, {R06})

    async def build_job(model, run, step, steps, region, layers):
        if layers == "ondas":
            raise RuntimeError("boom")
        return (run, layers)

    monkeypatch.setattr("app.maps.compose.build_job", build_job)
    assert asyncio.run(figures.synoptic_with_preset(_ev(), {})) == (b"PNG-sfc_precip", "sfc_precip")


def test_synoptic_mar_list_runs_error(monkeypatch):
    _fake(monkeypatch, {R06})

    async def list_runs():
        raise RuntimeError("http")

    monkeypatch.setattr(MODELS["ecmwf"], "list_runs", list_runs, raising=False)
    assert asyncio.run(figures.synoptic_with_preset(_ev(), {})) == (b"PNG-ondas", "ondas")


def test_ficha_mar_slide_subtitle_ondas(tmp_path):
    ev = _ev()
    png = _png(tmp_path / "sinoptico.png")
    (tmp_path / "sinoptico_preset.txt").write_text("ondas")
    assert _slide_subtitulo(ev, png) == "Altura, direção e período das ondas (ECMWF IFS)"
