# Ondulação (Mapas + publicações) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wave height, period and direction as ordinary fields of the GFS and ECMWF IFS models, two «Mar» map presets, and the «mar» synoptic slide of the isoline.earth posts drawn from them.

**Architecture:** A new module `app/models/waves_src.py` fetches wave GRIB messages (IFS Open Data `wave` stream by index + byte range; GFS-Wave by the NOMADS `filter_gfswave.pl`). `ECMWF_IFS._download` and `GFS._download` split the requested keys and hand the wave ones to it, so `Model.fetch` (locks, cache, archive) is unchanged. `products.py` gains the `swh`/`wper` variables and the `wavedir` unit-arrow vector; `maps/compose.py` the two presets; `alerts/figures.py` picks the wave map for «mar» with a fallback to `sfc_precip`.

**Tech Stack:** Python 3 (FastAPI backend), httpx, eccodes via `app/grib.py`, numpy/scipy, matplotlib + cartopy; pytest; vanilla JS front-end (no change expected).

**Spec:** `docs/superpowers/specs/2026-12-04-ondulacao-design.md`

## Global Constraints

- Work in a sibling worktree: `git worktree add ../Forecast-ondulacao -b feature/ondulacao` from `~/Projetos/Forecast` (main). Never commit on `main`: the live alerts service and the isoline.earth engine run from it. Copy the spec and this plan into the worktree and commit them first.
- Tests: from the worktree root, `~/Projetos/Forecast/.venv/bin/python -m pytest backend/tests -q` and `node --test tests/frontend/`. Both must stay green.
- `app/alerts/waves.py` is not modified (copy code from it, never import its private functions).
- Canonical names (level 0): `swh` (m), `wdir` (° the waves come **from**, nautical), `wper` (s).
  IFS params: `swh`, `mwd`, `pp1d`. GFS-Wave vars: `HTSGW`, `DIRPW`, `PERPW`.
- ICON-EU and AIFS get no wave fields.
- Never mix runs in one map; a missing wave field is a `FieldUnavailable` with a Portuguese message, never a crash.
- User-facing text in European Portuguese, exactly as given below.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. IFS 06/18 UTC runs (wave stream may not exist): the «Mar» maps say «Sem ondas do ECMWF IFS neste run/passo (as ondas saem nos runs das 00 e 12 UTC)» and the atmospheric maps of that run keep working → Task 1 test `test_ifs_wave_only_missing_raises_clear_message` and `test_ifs_mixed_keys_wave_missing_keeps_atmos`.
2. Land and coast (NaN in wave grids): no arrows, no dots and no contour artefacts over land → Task 2 test `test_wave_arrows_masked_on_land`.
3. A builder map mixing a wave field with an atmospheric one (Hs fill + MSL isobars) on grids that differ → Task 2 test `test_gather_aligns_mixed_grids`.
4. An archived event from before this version (no wave fields): «Mar» maps say the field is missing instead of failing → Task 4 test `test_archive_without_waves_is_unavailable`.
5. The «mar» slide when the wave map fails: the slide still exists (sfc_precip) and its subtitle matches the map that was drawn → Task 5 test `test_synoptic_mar_falls_back_and_caption_follows`.

---

### Task 1: Wave fields in the GFS and IFS models

**Files:**
- Create: `backend/app/models/waves_src.py`
- Modify: `backend/app/models/ecmwf.py` (`_ECMWFBase._index`, `ECMWF_IFS.native`, `ECMWF_IFS._download`, `_postprocess`)
- Modify: `backend/app/models/gfs.py` (`native`, `_download`, `_postprocess`)
- Test: `backend/tests/test_wave_fields.py`

**Interfaces:**
- Produces:
  - `waves_src.WAVE = ("swh", "wdir", "wper")`
  - `waves_src.IFS_PARAM = {"swh": "swh", "wdir": "mwd", "wper": "pp1d"}`
  - `waves_src.GFS_VAR = {"swh": "HTSGW", "wdir": "DIRPW", "wper": "PERPW"}`
  - `waves_src.UNITS = {"swh": "m", "wdir": "°", "wper": "s"}`
  - `async def waves_src.ifs_download(model, c: httpx.AsyncClient, run, step, keys) -> dict[Key, bytes]` — uses `model._index(c, run, step, stream="wave")` (06/18: streams `["wave", "scwv"]`) and `model._range`; raises `FieldUnavailable` if the wave index is missing.
  - `async def waves_src.gfs_download(run, step, keys, domain) -> dict[Key, bytes]` — one NOMADS request `filter_gfswave.pl`, `dir=/gfs.YYYYMMDD/HH/wave/gridded`, `file=gfswave.tHHz.global.0p25.fSSS.grib2`, `var_<GFS_VAR>=on` for the keys, `subregion` with the domain; uses `gfs._throttle`; raises `FieldUnavailable` on 404/failure.
  - `_ECMWFBase._index(self, c, run, step, stream: str | None = None)` — with `stream`, caches as `index-<stream>.jsonl` / `source-<stream>.txt` and tries only that stream (06/18Z: also `scwv` when `stream == "wave"`).
  - `ECMWF_IFS` and `GFS` `native` include `swh`, `wdir`, `wper`; `ECMWF_AIFS`, ICON-EU do not.
  - Rule for both models' `_download`: wave keys go to `waves_src`; if that raises `FieldUnavailable` and there are atmospheric keys, return those without the wave keys; if only wave keys were requested, re-raise as `FieldUnavailable("Sem ondas do <model.name> neste run/passo (as ondas saem nos runs das 00 e 12 UTC)")` for the IFS and `FieldUnavailable("Sem ondas do GFS-Wave neste run/passo")` for the GFS.
  - `_postprocess` sets `units` from `waves_src.UNITS` for wave keys (values unchanged; land stays NaN from the GRIB bitmap).

- [ ] **Step 1: Write the failing tests** in `backend/tests/test_wave_fields.py` (no network: monkeypatch `_index`, `_range`, `waves_src.gfs_download`, the GFS NOMADS call):

```python
def test_wave_fields_only_in_gfs_and_ifs():
    from app.models import MODELS
    for mid in ("gfs", "ecmwf"):
        assert all(MODELS[mid].has(n) for n in ("swh", "wdir", "wper"))
    for mid in ("aifs", "icon_eu"):
        assert not any(MODELS[mid].has(n) for n in ("swh", "wdir", "wper"))

def test_ifs_wave_keys_use_wave_stream(monkeypatch): ...
    # fake _index records `stream`; entries carry param swh/mwd/pp1d (+ msl for stream None)
    # _download(run 00Z, step 24, [("swh",0),("wdir",0),("wper",0)]) -> 3 keys, stream == "wave"

def test_ifs_mixed_keys_split(monkeypatch): ...
    # [("msl",0),("swh",0)] -> msl from the default index, swh from stream "wave"

def test_ifs_mixed_keys_wave_missing_keeps_atmos(monkeypatch): ...
    # wave index raises FieldUnavailable -> result == {("msl",0): ...}

def test_ifs_wave_only_missing_raises_clear_message(monkeypatch): ...
    # with pytest.raises(FieldUnavailable, match="Sem ondas do ECMWF IFS"):

def test_gfs_wave_request(monkeypatch): ...
    # capture params of the NOMADS GET: file == "gfswave.t00z.global.0p25.f024.grib2",
    # var_HTSGW/var_DIRPW/var_PERPW == "on", dir ends with "/00/wave/gridded"

def test_wave_units_after_postprocess():
    # ECMWF_IFS()._postprocess(("wper",0), Field(...)).units == "s"; GFS likewise for ("swh",0) -> "m"
```

- [ ] **Step 2: Run** `~/Projetos/Forecast/.venv/bin/python -m pytest backend/tests/test_wave_fields.py -q` — Expected: FAIL (no `waves_src`, `has("swh")` False).
- [ ] **Step 3: Implement** `waves_src.py`, the `_index(stream=…)` parameter and the `_download`/`_postprocess`/`native` changes per the Interfaces block (IFS: open one `httpx.AsyncClient` and call `ifs_download` inside it; copy the NOMADS retry loop from `alerts/waves.py:_gfs_field`).
- [ ] **Step 4: Run** the test file — Expected: PASS; then the whole suite — Expected: all green.
- [ ] **Step 5: Live check (network)** — a throwaway script in the scratchpad: `await MODELS[m].fetch(run, 24, [("msl",0),("swh",0),("wdir",0),("wper",0)], REGIONS["iberia"].download_domain)` for `gfs` and `ecmwf` (newest 00/12Z run). Expected: four fields each; `swh` NaN over land and 0–10 m at sea; print whether `swh.lats/lons` equal `msl.lats/lons` (record the answer in the report: Task 2's alignment handles either case).
- [ ] **Step 6: Commit** — `feat(models): ondas (swh, wdir, wper) no GFS e no ECMWF IFS`

---

### Task 2: Wave variables, unit arrows and grid alignment

**Files:**
- Modify: `backend/app/products.py` (VARS, VecVar, VECTORS, `gather`)
- Modify: `backend/app/grib.py` (add `regrid_like`)
- Modify: `backend/app/maps/styles.py` (STYLES for `swh`, `wper`)
- Modify: `backend/app/maps/compose.py` (pass `unit` into vector layers)
- Modify: `backend/app/maps/render.py` (`_draw_vectors`)
- Test: `backend/tests/test_wave_products.py`

**Interfaces:**
- Consumes: Task 1 canonical names and `Model.has`.
- Produces:
  - `Var("swh", "Altura significativa das ondas", "m", False, …, group="Mar", available=lambda m: m.has("swh"))`
  - `Var("wper", "Período da onda dominante", "s", False, …, group="Mar", available=lambda m: m.has("wper"))`
  - Both computes raise `FieldUnavailable(f"Sem ondas do {model.name} neste run/passo")` when the field is missing from `Data`.
  - `def products.wave_vectors(wdir_deg: np.ndarray) -> tuple[np.ndarray, np.ndarray]` — unit vector toward where the waves go: `u = -sin(θ)`, `v = -cos(θ)`; NaN in → NaN out.
  - `VecVar` gains `unit: bool = False`; `VecVar("wavedir", "Direção de propagação das ondas", "", False, needs wdir, compute via wave_vectors, ref=1, unit=True, color="#111111")`.
  - `build_job` copies `"unit": var.unit` into the vector layer; for unit arrows the label is just `"Direção de propagação das ondas"`.
  - `render._draw_vectors`: when `layer["unit"]`: arrows of fixed length (~0.22 in), masked where u/v are NaN (`np.ma.masked_invalid`, `minlength=0`, no dots), white path-effect halo so they read on any colour, no `quiverkey`. Non-unit behaviour unchanged.
  - `def grib.regrid_like(f: Field, lats: np.ndarray, lons: np.ndarray) -> Field` — identity when coordinates are equal; otherwise bilinear (scipy `RegularGridInterpolator`, `bounds_error=False`, NaN outside/propagated).
  - `products.gather` aligns every fetched field to the coordinates of the first field it got (via `regrid_like`).
  - Styles: `swh` Fill levels `[0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 6, 7, 8, 9, 10, 12]`, colours = the colours of `alerts.figures.WAVE_FILL` for 1…12 plus one lighter blue (e.g. `#f3fafc`) for 0.5–1, `extend="max"`, `over="#000000"`, `transparent_under=True`; Contour levels `[2, 3, 4, 5, 7, 9]`, fmt `"%g m"`, colour `#1b1b1b`, width 0.8. `wper` Fill `rng(4, 20, 1)` (a sequential palette that lightens nothing to white), `extend="max"`; Contour levels `[8, 10, 12, 14, 16, 18, 20]`, fmt `"%d s"`, colour `#1b1b1b`, width 0.8, labels on. (Do not change `alerts/figures.py`.)

- [ ] **Step 1: Write the failing tests** in `backend/tests/test_wave_products.py` (fake model built like `async_model` in `test_vectors_presets.py`, with wave fields NaN on a land block):

```python
def test_wave_vectors_direction():
    u, v = wave_vectors(np.array([90.0, 0.0, 225.0, np.nan]))
    np.testing.assert_allclose(u[:3], [-1, 0, np.sqrt(0.5)], atol=1e-9)
    np.testing.assert_allclose(v[:3], [0, -1, np.sqrt(0.5)], atol=1e-9)
    assert np.isnan(u[3]) and np.isnan(v[3])

def test_wave_vars_registered():
    assert VAR_BY_ID["swh"].group == VAR_BY_ID["wper"].group == "Mar"
    assert VEC_BY_ID["wavedir"].unit is True

def test_wave_var_unavailable_in_aifs():  # VAR_BY_ID["swh"].is_available(MODELS["aifs"]) is False

def test_missing_wave_field_message():
    # build_job with a model that has swh but returns no wave field -> FieldUnavailable match "Sem ondas do"

def test_wave_arrows_masked_on_land():
    # build_job([fill swh, vectors wavedir]); ly["unit"] is True; ly["u"] NaN where wdir is NaN;
    # render_job(job)[0][:4] == b"\x89PNG", without warnings about masked arrays

def test_gather_aligns_mixed_grids():
    # fake fetch returns msl on 0.25° grid from 30.0 and swh on a grid offset by 0.125°;
    # Data fields all have identical lats/lons; job["layers"] arrays all of shape (nlat, nlon)

def test_regrid_like_identity():
    # same coordinates -> values array is unchanged (np.shares_memory or array_equal)
```

- [ ] **Step 2: Run** `… -m pytest backend/tests/test_wave_products.py -q` — Expected: FAIL (names missing).
- [ ] **Step 3: Implement** per the Interfaces block.
- [ ] **Step 4: Run** the test file, then the whole suite — Expected: all green (existing vector tests unchanged: Q-vectors still get the reference arrow).
- [ ] **Step 5: Commit** — `feat(maps): variáveis de ondas, setas de direção e alinhamento de grelhas`

---

### Task 3: «Mar» presets

**Files:**
- Modify: `backend/app/maps/compose.py` (PRESETS)
- Test: `backend/tests/test_wave_products.py` (append)

**Interfaces:**
- Consumes: Task 2 `swh`, `wper`, `wavedir`.
- Produces:
  - `PRESETS["ondas"] = {"name": "Ondas: altura, direção e período", "group": "Mar", "layers": [{"type": "fill", "var": "swh"}, {"type": "contour", "var": "wper"}, {"type": "vectors", "var": "wavedir"}]}`
  - `PRESETS["ondas_periodo"] = {"name": "Ondas: período e direção", "group": "Mar", "layers": [{"type": "fill", "var": "wper"}, {"type": "contour", "var": "swh"}, {"type": "vectors", "var": "wavedir"}]}`
  - Vector density for `wavedir`: the presets set `"density": 0.7` on the vectors layer (fewer arrows than barbs; tune in Task 6 if the post map looks crowded).

- [ ] **Step 1: Write the failing tests**:

```python
@pytest.mark.parametrize("preset", ["ondas", "ondas_periodo"])
def test_wave_presets_render(preset):
    from app.maps.compose import PRESETS, build_job, preset_layers
    assert PRESETS[preset]["group"] == "Mar"
    m = wave_model()                    # helper from this file
    job = asyncio.run(build_job(m, RUN, 0, [0], "nea", preset_layers(preset, m)))
    assert [l["type"] for l in job["layers"]] == ["fill", "contour", "vectors"]
    assert render_job(job)[0][:4] == b"\x89PNG"

def test_wave_preset_in_model_without_waves():
    # AIFS-like fake (has() False for wave names) -> FieldUnavailable match "não disponível no"
```

- [ ] **Step 2: Run** — Expected: FAIL (`KeyError: 'ondas'`).
- [ ] **Step 3: Implement** the two presets.
- [ ] **Step 4: Run** the test file and the whole suite — Expected: green.
- [ ] **Step 5: Commit** — `feat(maps): grupo «Mar» com os mapas de ondas`

---

### Task 4: Archive and Receitas

**Files:**
- Modify: `backend/app/archive.py` (`SFC`)
- Modify: `backend/app/recipes/data.py` (`LONG`, units for the three names)
- Modify: `receitas/_LEIA-ME.txt` (one line under `receita.campos`)
- Test: `backend/tests/test_archive_levels.py` (append), `backend/tests/test_recipes_data.py` (append)

**Interfaces:**
- Consumes: Task 1 names; `archive._keys(model, full)`; `recipes.data.campos`.
- Produces:
  - `archive.SFC` gains `"swh", "wdir", "wper"` (selected by `model.has`, so only GFS/IFS).
  - `recipes.data.LONG` gains `"swh": "altura significativa das ondas"`, `"wdir": "direção de onde vêm as ondas"`, `"wper": "período da onda dominante"`, with units `m`, `degree`, `s` in the xarray attributes.
  - `_LEIA-ME.txt` line: `  Ondas (GFS e ECMWF IFS): "swh" (altura, m), "wdir" (direção de onde vêm, °), "wper" (período, s).`

- [ ] **Step 1: Write the failing tests**:

```python
def test_archive_keys_include_waves_only_where_available():
    assert ("swh", 0) in archive._keys(MODELS["ecmwf"], "key")
    assert ("swh", 0) not in archive._keys(MODELS["aifs"], "key")

def test_archive_without_waves_is_unavailable(...):
    # a model whose fetch returns only atmospheric fields (old archived event) ->
    # build_job(..., preset_layers("ondas", m)) raises FieldUnavailable match "Sem ondas do"

def test_recipe_campos_swh_units(...):
    # with the recipe fakes, campos(["swh"]) -> ds["swh"].attrs["units"] == "m"
```

- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the files and the whole suite — Expected: green.
- [ ] **Step 5: Commit** — `feat: ondas no arquivo dos eventos e nas Receitas`

---

### Task 5: The «mar» synoptic slide

**Files:**
- Modify: `backend/app/alerts/figures.py` (`synoptic_preset`, `synoptic`, `render_all`)
- Modify: `backend/app/alerts/social/frases.py` (`SUBTITULO_SINOPTICO`)
- Modify: `backend/app/alerts/social/ficha.py` (subtitle of the `sinoptico` slide)
- Test: `backend/tests/test_alerts_wave_slide.py`

**Interfaces:**
- Consumes: Task 3 preset `ondas`.
- Produces:
  - `synoptic_preset({"phen": "mar"}) == "ondas"` (others unchanged).
  - `async def synoptic_with_preset(ev, z) -> tuple[bytes, str] | None` — the old `synoptic` body generalised: for «mar», try preset `ondas` on, in order, `best_run()` and then the newest 00/12 UTC runs of `list_runs()[:4]` not yet tried (step = nearest available step to `t_peak`, per run); the first that renders wins. If none renders, draw `sfc_precip` on `best_run()` as today and return `"sfc_precip"`. Other phenomena: unchanged behaviour, returning their preset.
  - `async def synoptic(ev, z) -> bytes | None` keeps its signature (returns the PNG of `synoptic_with_preset`).
  - `render_all` uses `synoptic_with_preset`, writes `sinoptico.png` and `sinoptico_preset.txt` (the preset name) in the same folder; the caption of `sinoptico` is `"Ondas: altura, direção e período (ECMWF IFS)"` when the preset is `ondas`, `"Situação sinóptica (ECMWF IFS)"` otherwise.
  - `def used_synoptic_preset(ev: dict, png_path: Path) -> str` — reads the sibling `sinoptico_preset.txt`; if absent or not in `frases.SUBTITULO_SINOPTICO`, returns `synoptic_preset(ev)`.
  - `frases.SUBTITULO_SINOPTICO["ondas"] = "Altura, direção e período das ondas (ECMWF IFS)"`.
  - `ficha`: the `sinoptico` slide's subtitle and alt text use `figures.used_synoptic_preset(principal_ev or {"phen": resumo["principal"]}, Path(figs["sinoptico"]))`.

- [ ] **Step 1: Write the failing tests** (monkeypatch `MODELS["ecmwf"]` list/best runs and `build_job`/`render_job`; no network):

```python
def test_synoptic_preset_for_mar():
    assert figures.synoptic_preset({"phen": "mar"}) == "ondas"
    assert figures.synoptic_preset({"phen": "vento"}) == "sfc_precip"

def test_synoptic_mar_uses_newest_run_with_waves(monkeypatch):
    # best_run 06Z raises FieldUnavailable for "ondas"; the 00Z of the same day renders
    # -> preset "ondas" and build_job called with run 00Z

def test_synoptic_mar_falls_back_and_caption_follows(monkeypatch, tmp_path):
    # every "ondas" attempt raises -> (png, "sfc_precip"); render_all writes
    # sinoptico_preset.txt == "sfc_precip"; used_synoptic_preset -> "sfc_precip";
    # ficha slide subtitle == frases.SUBTITULO_SINOPTICO["sfc_precip"]

def test_ficha_mar_slide_subtitle_ondas(monkeypatch, tmp_path):
    # sinoptico_preset.txt == "ondas" -> subtitle "Altura, direção e período das ondas (ECMWF IFS)"
```

  Reuse `tests/alerts_social_helpers.py` for events/ficha fixtures.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the new file, every `test_alerts_social_*` file and the whole suite — Expected: green.
- [ ] **Step 5: Commit** — `feat(alerts): mapa de ondas no slide sinótico da agitação marítima`

---

### Task 6: Real check and figures for the user

**Files:** none in the repo unless a tuning change is needed (density, label spacing, colours), committed as `fix(maps): …`.

- [ ] **Step 1:** Add a temporary launch configuration (not committed) to `~/Projetos/Forecast/.claude/launch.json` named `forecast-ondulacao` that runs the worktree's server on port 8602 with `~/Projetos/Forecast/.venv/bin/python`; start it with the preview tools.
- [ ] **Step 2:** In the browser: Mapas → group «Mar» shows both presets; render `ondas` and `ondas_periodo` for GFS and ECMWF IFS, regions «Atlântico NE e Ibéria (eventos)» and «Portugal Continental», +24 h; animate a few steps; pick AIFS → clear «não disponível» message; Comparar with `ondas` between GFS and ECMWF IFS (side by side, and the Hs difference if Comparar offers it) works; layer builder offers `swh`/`wper` and arrows `wavedir`; console without errors.
- [ ] **Step 3:** Save the PNGs (GFS and IFS, `nea`, `ondas`) and a synoptic slide made with `synoptic_with_preset` for a synthetic «mar» event (or a past «mar» event from the alerts data directory, if one exists) — no Telegram, no proposal sent. Expected: arrows readable on a phone-sized view, no arrows or dots over land, period labels legible.
- [ ] **Step 4:** Remove the temporary launch configuration and stop the server. Report the figure paths (the controller shows them to the user before any merge).
