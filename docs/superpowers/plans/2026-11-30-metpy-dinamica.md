# MetPy frente 1 — dinâmica nos Mapas e nos Cortes — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Novas variáveis dinâmicas (calculadas com `metpy.calc`), camadas de setas, oito produtos
prontos «Dinâmica», dois cortes verticais novos e mais níveis no arquivo de eventos.

**Architecture:** Um módulo `backend/app/dynamics.py` embrulha o `metpy.calc` sobre arrays numpy
lat/lon (unidades SI à entrada, unidades de apresentação à saída). `products.py` usa-o para as
novas `Var` e para um pequeno catálogo `VECTORS`; `compose.py`/`render.py` ganham a camada
`vectors`; `xsection.py` ganha os tipos `fronto` e `mslant`; `archive.py` alarga `KEY_LEVELS`.

**Tech Stack:** Python 3 · FastAPI · numpy/scipy · MetPy 1.7.1 (pint) · matplotlib/cartopy ·
JavaScript (frontend sem framework) · pytest · node --test.

**Spec:** `docs/superpowers/specs/2026-11-30-metpy-dinamica-design.md`

## Global Constraints

- MetPy ≥ 1.6 (instalado 1.7.1); **nenhuma dependência nova**.
- Só dados que a aplicação já descarrega; os produtos novos pedem os níveis de que precisam através de `needs`.
- Interface em português de Portugal; nomes consagrados (Q-vectors, IVT, PVA) mantêm-se.
- Um produto novo desenha-se em menos de ~2 s a mais do que um produto atual equivalente (dados em cache); funções sobre arrays inteiros, nunca ponto a ponto.
- Ids, nomes e unidades de `vort`, `div`, `tadv` mantêm-se (composições guardadas não partem).
- Sinais: PVA, −2∇·Q, frontogénese e convergência do fluxo de humidade positivos = subida forçada / frontogénese / convergência, e a legenda di-lo.
- Variável sem campo ou nível necessário → `FieldUnavailable` com mensagem em PT («… indisponível no <modelo> a <nível> hPa»), nunca um mapa errado.
- `git user.email` do repositório fica o endereço noreply; commits terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Testes Python: `cd backend && ../.venv/bin/python -m pytest -q`; JS: `node --test tests/frontend/*.test.mjs` (na raiz).

## Review Focus

1. **Grelhas grosseiras ou finas** (ICON-EU ~0,0625°, ERA5 0,25°, GFS 0,25°, regiões pequenas): as segundas derivadas (`avadv`, `qdiv`, `fronto`) ficam legíveis porque a suavização é escalada pela resolução — teste em Task 3 com grelha de 0,0625°.
2. **Níveis em falta** (ERA5 sem `q`, AIFS sem `r`, níveis vizinhos ausentes para a PV, previsões arquivadas só com 850/700/500/250): mensagem clara, não exceção crua — teste em Task 3.
3. **Níveis abaixo do solo** (850/925/1000 hPa sobre a Península Ibérica/Alpes) no IVT e na convergência de humidade: não inflacionam o IVT — teste em Task 2.
4. **Zona equatorial** no vento geostrófico/ageostrófico (regiões que chegam a <10°N, p. ex. Atlântico/Cabo Verde se existir): mascarado, sem valores enormes — teste em Task 1.
5. **Variáveis «Dinâmica» no Comparar** (diferenças entre modelos de uma variável escalar como `qdiv`): funcionam como as outras — teste em Task 4.

---

### Task 1: `dynamics.py` — cinemática com o MetPy

**Files:**
- Create: `backend/app/dynamics.py`
- Test: `backend/tests/test_dynamics.py`

**Interfaces:**
- Consumes: nada de outras tarefas. Entradas: `lats`, `lons` 1-D ascendentes (graus), campos 2-D `(lat, lon)` float em SI (m/s, K, m geopotenciais em `gh`).
- Produces (todas devolvem `np.ndarray` float64 sem unidades, mesma forma `(ny, nx)`):
  - `grid_deltas(lats, lons) -> tuple[dx_q, dy_q]` (pint Quantities em m, cache por `(len, extremos)`).
  - `abs_vorticity(u, v, lats, lons) -> s⁻¹`
  - `rel_vorticity(u, v, lats, lons) -> s⁻¹`
  - `divergence(u, v, lats, lons) -> s⁻¹`
  - `advection(s, u, v, lats, lons) -> [s]·s⁻¹` (escalar advetado por (u, v); positivo = advecção de valores altos)
  - `geostrophic(gh, lats, lons) -> (ug, vg)` m/s, NaN onde |lat| < 10°
  - `ageostrophic(gh, u, v, lats, lons) -> (ua, va)` m/s, NaN onde |lat| < 10°
  - `q_vector(u, v, t, p_hpa, lats, lons) -> (q1, q2)` m² kg⁻¹ s⁻¹ (σ por defeito do MetPy)
  - `qvec_forcing(q1, q2, lats, lons) -> −2∇·Q` m kg⁻¹ s⁻¹
  - `frontogenesis(theta, u, v, lats, lons) -> K m⁻¹ s⁻¹`
  - `smooth(a, sigma_025, lats) -> ndarray` — gaussiana com sigma dado para 0,25° e escalada pela resolução (mesma regra de `products.evaluate`), NaN preservados.

- [ ] **Step 1: Escrever os testes que falham** em `backend/tests/test_dynamics.py` (cabeçalho `sys.path` como `test_xsection_pv.py`; grelha `lats = np.arange(30, 60.01, 0.25)`, `lons = np.arange(-30, 10.01, 0.25)`):
  - `test_rel_vorticity_solid_rotation`: vento de rotação sólida em torno de (45°N, −10°) com velocidade angular ω₀ = 1e-5 s⁻¹ (u = −ω₀·y, v = ω₀·x em metros locais) → vorticidade a ±2 % de 2ω₀ num raio de 300 km do centro.
  - `test_abs_vorticity_at_rest_is_f`: u = v = 0 → igual a `2·7.292e-5·sin(lat)` (rtol 1e-6).
  - `test_advection_sign`: s = latitude em graus, v = +10 m/s, u = 0 → advecção < 0 em todo o interior (ar de valores baixos a chegar de sul).
  - `test_geostrophic_masks_tropics`: grelha com lats de 0 a 30 → `ug` NaN para |lat| < 10 e finito para lat ≥ 10.
  - `test_geostrophic_of_zonal_gh_gradient`: gh = 5500 − 0,01·y (y em m para norte) a 45°N → ug ≈ g·0,01/f (rtol 3 %), vg ≈ 0.
  - `test_frontogenesis_pure_deformation`: θ = 300 − 2e-5·y K, u = D·x, v = −D·y com D = 1e-5 s⁻¹ → frontogénese > 0 e ≈ ½·|∇θ|·D (rtol 10 %) no interior.
  - `test_qvec_forcing_finite_and_shape`: campos da onda baroclínica sintética de `test_xsection_pv._synthetic_grid` a 700 hPa → forma igual, finito no interior.
  - `test_smooth_scales_with_resolution`: num ruído branco, `smooth(a, 1.0, lats_0p0625)` reduz a variância pelo menos tanto como `smooth(a, 1.0, lats_0p25)` numa grelha 4× mais grossa (comparar o desvio-padrão normalizado).

- [ ] **Step 2: Correr e ver falhar**
  Run: `cd backend && ../.venv/bin/python -m pytest tests/test_dynamics.py -q`
  Expected: FAIL (`ModuleNotFoundError: app.dynamics`).

- [ ] **Step 3: Implementar as funções acima em `backend/app/dynamics.py`**
  Usar `metpy.calc` com `dx, dy` de `lat_lon_grid_deltas(lons, lats)` e `latitude=LAT*units.degree` onde a função a aceita (`absolute_vorticity`, `geostrophic_wind`, `ageostrophic_wind`). `q_vector` com `pressure=p_hpa*units.hPa`. Converter as saídas com `.m_as(...)` para as unidades da interface. Máscara tropical: `np.abs(LAT) < 10`.

- [ ] **Step 4: Correr e ver passar**
  Run: `cd backend && ../.venv/bin/python -m pytest tests/test_dynamics.py -q`
  Expected: todos PASS.

- [ ] **Step 5: Commit**
  `git add backend/app/dynamics.py backend/tests/test_dynamics.py && git commit -m "Dynamics module on MetPy: vorticity, advection, geostrophic/ageostrophic wind, Q-vectors, frontogenesis"`

---

### Task 2: `dynamics.py` — termodinâmica, PV e humidade integrada

**Files:**
- Modify: `backend/app/dynamics.py`
- Test: `backend/tests/test_dynamics.py`

**Interfaces:**
- Consumes: `grid_deltas`, `divergence`, `smooth` (Task 1).
- Produces:
  - `theta(t, p_hpa) -> K`
  - `theta_w(t, td_c, p_hpa) -> °C` (via `wet_bulb_potential_temperature`)
  - `pv_isobaric(th3, u3, v3, p3_hpa, lats, lons) -> PVU` — entradas `(3, ny, nx)` nos níveis [abaixo, nível, acima]; devolve o do meio.
  - `moisture_flux_convergence(q, u, v, lats, lons) -> g kg⁻¹ (12 h)⁻¹` (positivo = convergência; q em kg/kg).
  - `ivt(q3, u3, v3, p_hpa_levels, sp_hpa) -> (ivt_u, ivt_v)` kg m⁻¹ s⁻¹; `q3,u3,v3` `(L, ny, nx)` com níveis por ordem de pressão decrescente; camadas com p > sp contam zero; integral trapezoidal em p dividida por g.
  - `apparent_temp(t2m_k, rh2m_pct, wind10_ms) -> °C` (`apparent_temperature(..., mask_undefined=False)`).
  - `q_from_rh(t_k, rh_pct, p_hpa) -> kg/kg` (inverso de `products.rh_from_q`).

- [ ] **Step 1: Testes que falham**
  - `test_theta_w_equals_t_at_1000_saturated`: T = Td = 285 K a 1000 hPa → θw ≈ 11,85 °C (atol 0,05).
  - `test_pv_at_rest`: u = v = 0, θ estável com 3 níveis (850/700/500) → igual a `−g·f·∂θ/∂p·1e6` (como `test_pv_at_rest_is_f_times_static_stability`, rtol 2 %), positiva.
  - `test_ivt_uniform_profile`: q = 0,005, u = 10, v = 0 em 1000…300 hPa (níveis [1000, 925, 850, 700, 500, 300]), sp = 1013 → `ivt_u ≈ 0.005·10·70000/9.80665` (rtol 1e-6), `ivt_v = 0`.
  - `test_ivt_ignores_levels_below_ground`: mesmo perfil, sp = 800 → `ivt_u ≈ 0.005·10·(80000−30000)/9.80665` (rtol 2 %: a camada que atravessa sp conta só a parte acima).
  - `test_mfc_sign`: q uniforme 0,008 e campo convergente u = −D·x, v = −D·y (D = 1e-5) → `moisture_flux_convergence > 0`.
  - `test_q_from_rh_roundtrip`: `rh_from_q(t, q_from_rh(t, 70, 850), 850) ≈ 70` (atol 0,5).
  - `test_apparent_temp_mild_is_t`: 15 °C, 50 %, 2 m/s → 15 °C (atol 0,1).

- [ ] **Step 2: Correr e ver falhar** — `pytest tests/test_dynamics.py -q` → FAIL (funções em falta).

- [ ] **Step 3: Implementar.** Para o IVT com p > sp: usar a fração da camada acima de sp (interpolação linear em p) — o teste fixa o comportamento.

- [ ] **Step 4: Correr e ver passar** — todos PASS.

- [ ] **Step 5: Commit** — `"Dynamics: θ, θw, isobaric PV, moisture flux convergence, IVT, apparent temperature"`

---

### Task 3: Variáveis novas no catálogo e `vort`/`div`/`tadv` pelo MetPy

**Files:**
- Modify: `backend/app/products.py` (lista `VARS`, helpers), `backend/app/maps/styles.py` (`STYLES`), `backend/app/main.py` (`RENDER_VERSION` 21 → 22)
- Test: `backend/tests/test_products_dynamics.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces: `Var` com ids `avort`, `avadv`, `qdiv`, `fronto`, `ageo`, `pv`, `thetaw`, `mfc`, `ivt`, `tapp`, `theta` (Temperatura potencial θ, K, `upper=True`, grupo «Altitude»); todas as novas exceto `theta` no grupo `"Dinâmica"`; unidades exatamente as da tabela do spec (`avadv` «10⁻⁹ s⁻²», `qdiv` «10⁻¹⁸ m kg⁻¹ s⁻¹», `fronto` «K/100 km/3 h», `mfc` «g/kg/12 h», `ivt` «kg m⁻¹ s⁻¹», `pv` «PVU», `ageo` «kt», `thetaw`/`tapp` «°C», `avort` «10⁻⁵ s⁻¹»).
  - Helpers novos em `products.py`: `_neighbours(model, level) -> tuple[int, int] | None` (nível imediatamente abaixo e acima em `model.levels`); `_q_level(d, lv)` (q nativo ou `q_from_rh`); `_needs_q(ctx, lv)`; `_ivt_levels(model) -> list[int]` (níveis do modelo entre 1000 e 300 inclusive; `FieldUnavailable` se faltar 300 ou houver < 4).
  - Os `compute` das novas variáveis suavizam as entradas com `dynamics.smooth` antes de derivar (valores de partida: `avadv`, `qdiv`, `fronto` sigma 1,5 nas entradas; `Var.smooth` 1,0 no resultado; `ageo` 1,0/0,8; `pv` 1,0/0,8; `mfc` 1,5/1,0) — afinados na Task 7.
  - `vort`, `div`, `tadv` passam a chamar `dynamics.rel_vorticity`, `dynamics.divergence`, `dynamics.advection` (mesmas unidades e escalas).

- [ ] **Step 1: Testes que falham** (`test_products_dynamics.py`), com um `Data` sintético construído à mão: um `Ctx` com um modelo falso (`SimpleNamespace(name="Teste", levels=[1000, 925, 850, 700, 500, 400, 300, 250], has=lambda n, lv=0: ...)`) e `fields` de `grib.Field` da onda sintética.
  - `test_new_vars_registered`: os 11 ids existem em `VAR_BY_ID` com as unidades acima.
  - `test_every_new_var_finite`: para cada id, `evaluate(var, data)` dá array da forma da grelha com ≥ 90 % de valores finitos (nível 500 para as `upper`, exceto `pv` a 400 e `fronto`/`thetaw` a 850).
  - `test_pv_without_neighbour_is_unavailable`: modelo com níveis [850, 700, 500, 250] e `ctx.level = 250` → `FieldUnavailable` cuja mensagem contém «250 hPa».
  - `test_ivt_without_300_is_unavailable`: níveis [850, 700, 500, 250] → `FieldUnavailable`.
  - `test_q_derived_from_r_for_era5_like`: modelo sem `q` (só `r`) → `mfc` finito.
  - `test_metpy_vort_matches_old`: na onda sintética a 0,25°, a nova `vort` (antes de `Var.smooth`) difere da função antiga `vorticity()` (guardar uma cópia local no teste) em ≤ 5 % do percentil 99 de |vort|; idem `div` e `tadv`.
  - `test_fine_grid_second_derivatives_readable`: a mesma onda numa grelha de 0,0625° com ruído gaussiano de 0,3 K em `t` e 0,5 m/s em u/v → `fronto` e `qdiv` avaliados têm desvio-padrão ≤ 3× o da versão sem ruído (o ruído não domina).

- [ ] **Step 2: Correr e ver falhar** — `pytest tests/test_products_dynamics.py -q` → FAIL.

- [ ] **Step 3: Implementar** as `Var` (padrão das existentes: `needs` com `_k`/`_s`/`_needs_rh`; `available` só onde o modelo não pode de todo) e os estilos em `STYLES`: divergentes com `diverging(lim, step)` para `avadv` (lim 40, step 5), `qdiv` (lim 30, step 3), `fronto` (lim 8, step 1), `mfc` (lim 12, step 1.5) — vermelho positivo; sequenciais para `ivt` (níveis 100, 150, 200, 250, 300, 400, 500, 600, 750, 1000; 250 com contorno grosso), `pv` (0,5…10 com 2 PVU marcado), `ageo` (como `WIND_LEVELS` a partir de 10 kt), `thetaw` (`temp_fill(-8, 28, 2)`), `tapp` (como `t2m`), `theta` (`Contour(4)`), `avort` (como `vort` mas sem negativos dominantes: `diverging(40, 4)`). Rótulos de camada: os nomes das `Var` com o sentido do sinal entre parênteses onde aplicável, p. ex. «Advecção de vorticidade absoluta (+ = PVA)». Subir `RENDER_VERSION` para `"22"`.

- [ ] **Step 4: Correr e ver passar** — o ficheiro novo e o conjunto completo: `cd backend && ../.venv/bin/python -m pytest -q` → todos PASS.

- [ ] **Step 5: Commit** — `"Dynamics variables in the map catalogue; vorticity, divergence and advection through MetPy"`

---

### Task 4: Camada de setas, produtos «Dinâmica» e frontend

**Files:**
- Modify: `backend/app/products.py` (catálogo `VECTORS`), `backend/app/maps/compose.py` (`PRESETS`, `build_job`), `backend/app/maps/render.py` (`render_job`, novo `_draw_vectors`), `backend/app/maps/diff.py` (ignorar `vectors`), `backend/app/main.py` (`/api/catalog`), `frontend/index.html` (linha «Setas» no construtor), `frontend/app.js` (`renderPresets`, `fillBuilder`, `loadIntoBuilder`, `readBuilder`), `frontend/style.css` se necessário
- Test: `backend/tests/test_vectors_presets.py`, `tests/frontend/views.test.mjs` não muda (verificação no browser na Task 7)

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces:
  - `products.VecVar` (dataclass: `id, name, units, upper, needs(ctx), compute(Data) -> (u, v)`, `scale: float` (valor da seta de referência), `smooth: float`) e `VECTORS: list[VecVar]`, `VEC_BY_ID` com ids `qvec` (Q-vectors, «10⁻¹² m² kg⁻¹ s⁻¹», ref 5), `ageo` (vento ageostrófico, «kt», ref 20), `geo` (vento geostrófico, «kt», ref 40), `ivt` (transporte de vapor, «kg m⁻¹ s⁻¹», ref 500, `upper=False`).
  - Camada `{"type": "vectors", "var": <id>, "level": <hPa|0>, "color"?: str, "density"?: float}`; `build_job` devolve-a com `u`, `v` (float32) e `label`.
  - `PRESETS[...]` ganham a chave opcional `"group"`; os oito novos com `"group": "Dinâmica"` e ids `avadv500`, `qvec700`, `fronto850`, `thetaw850`, `ageo300`, `pv300`, `ivt`, `tapp` com as camadas do spec (objetivo 4). Os existentes ficam sem `group`.
  - `/api/catalog` → acrescenta `"vectors": [{"id", "name", "units", "upper", "levels"}]` (só os disponíveis no modelo) e `"group"` em cada preset.
  - Frontend: a lista de produtos mostra os presets sem grupo primeiro e depois um subtítulo `<h4 class="preset-group">Dinâmica</h4>` com os do grupo; o construtor tem uma linha `data-kind="vectors"` com `<select class="vvar">` (— nenhuma — + vetores do catálogo) e `<select class="vlevel">` (níveis do vetor escolhido; desativado quando `upper` é falso); `readBuilder` envia a camada `vectors` quando há variável escolhida; `loadIntoBuilder` preenche-a a partir do preset.

- [ ] **Step 1: Testes que falham** (`test_vectors_presets.py`):
  - `test_vectors_catalogue`: `VEC_BY_ID` tem os quatro ids com as unidades acima.
  - `test_build_job_vectors_layer`: com um modelo falso cujo `fetch` devolve a onda sintética, `await build_job(model, run, 0, [0], "<uma região existente>", [{"type": "vectors", "var": "qvec", "level": 700}])` devolve uma camada com `u`, `v` da forma da grelha e `label` contendo «Q-vectors 700 hPa».
  - `test_render_job_draws_vectors`: `render_job` com essa camada devolve PNG (bytes começam por `b"\x89PNG"`).
  - `test_dynamics_presets`: os oito ids existem em `PRESETS` com `group == "Dinâmica"` e todas as `var` das camadas existem em `VAR_BY_ID` ou `VEC_BY_ID`.
  - `test_diff_with_dynamics_var`: `build_diff_job` (diferenças no Comparar: uma variável escalar) com `var_id="qdiv"`, nível 700, e dois modelos falsos com a onda sintética (o segundo deslocado 1°) devolve um campo finito. (O Comparar lado a lado usa `build_job` por modelo e já cobre `vectors` pelo teste anterior.)
  - `test_catalog_lists_vectors_and_groups`: `await main.catalog("gfs")` tem `vectors` e cada preset tem a chave `group`.

- [ ] **Step 2: Correr e ver falhar** — FAIL.

- [ ] **Step 3: Implementar.** `_draw_vectors(ax, lats, lons, u, v, layer, region, ref, units)`: `ax.quiver` como o estilo `arrows` de `_draw_wind` (`regrid_shape=max(8, int(region.barbs*density))`, `scale_units="inches"`) com a escala calculada para que `ref` tenha ~0,35 polegadas, e `quiverkey` com «<ref> <units>». Cor por defeito `#1b1b1b` (IVT: `#0b3c8c`).

- [ ] **Step 4: Correr e ver passar** — `pytest -q` (todos) e `node --test tests/frontend/*.test.mjs` → PASS.

- [ ] **Step 5: Commit** — `"Vector layers (Q-vectors, ageostrophic, geostrophic, IVT), eight Dinâmica products and the builder row"`

---

### Task 5: Cortes verticais `fronto` e `mslant`

**Files:**
- Modify: `backend/app/xsection.py` (`KINDS`, `TOP`, `DIFF`, `compute`, `_draw_section`)
- Test: `backend/tests/test_xsection_dynamics.py`

**Interfaces:**
- Consumes: `dynamics.frontogenesis`, `dynamics.smooth`, `dynamics.theta` (Tasks 1–2).
- Produces:
  - `KINDS["fronto"] = "Frontogénese, θ e circulação no plano"`, `KINDS["mslant"] = "Momento absoluto M e θe (instabilidade inclinada)"`; `TOP` 200 para ambos.
  - `compute()` devolve também `"fronto"` (K/100 km/3 h, interpolado ao corte; calculado nível a nível na grelha com entradas suavizadas a ~0,25°) e `"M"` (m/s: `un/KT + f·x`, com `f` à latitude de cada ponto e `x` = `dist` em metros).
  - `DIFF["fronto"] = ("fronto", [-6, -4, -2, -1, -0.5, 0.5, 1, 2, 4, 6], "frontogénese (K/100 km/3 h)")`; `DIFF["mslant"] = ("the", [-8, -6, -4, -2, -1, 1, 2, 4, 6, 8], "θe (K)")`.
  - Desenho `fronto`: frontogénese preenchida (paleta divergente, vermelho positivo), θ em isolinhas, setas `quiver(X, P, ut, −ω·k)` com `k` tal que o ângulo respeita o exagero vertical do eixo (distância em km vs. pressão em hPa) e seta de referência «10 m/s · 0,5 Pa/s»; sem `w`: setas só com `ut` e legenda «(ω indisponível neste modelo: só a componente horizontal)».
  - Desenho `mslant`: θe preenchida (como `moist` mas paleta contínua), M em isolinhas pretas (de 10 em 10 m/s), sem barbelas.

- [ ] **Step 1: Testes que falham**
  - `test_kinds_registered`: `"fronto"` e `"mslant"` em `KINDS`, `TOP`, `DIFF`.
  - `test_compute_has_fronto_and_M`: `compute(_synthetic_grid()_com_w, 38, -8, 46, 4)` devolve `fronto` e `M` com forma `(len(p), len(dist))`, finitos ≥ 90 %.
  - `test_M_increases_with_f_x_at_rest`: vento zero → `M[k]` cresce monotonicamente com `dist` em todos os níveis.
  - `test_render_new_kinds`: a função de desenho do corte (a mesma que os testes/rotas usam para `dyn`) produz PNG para `fronto` com e sem `w`, e para `mslant`.

- [ ] **Step 2: Correr e ver falhar** — FAIL.
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Correr e ver passar** — `pytest -q` (todos) → PASS.
- [ ] **Step 5: Commit** — `"Cross-sections: frontogenesis with in-plane circulation, absolute momentum M and θe"`

---

### Task 6: Mais níveis no arquivo de eventos

**Files:**
- Modify: `backend/app/archive.py:154` (`KEY_LEVELS`)
- Test: `backend/tests/test_archive_levels.py`

**Interfaces:**
- Produces: `KEY_LEVELS = [1000, 925, 850, 700, 500, 400, 300, 250]`.

- [ ] **Step 1: Teste que falha** — `test_key_levels_cover_dynamics`: com um modelo falso de níveis `[1000, 925, 850, 700, 600, 500, 400, 300, 250, 200]` e `native` contendo gh, t, u, v, r, `_keys(model, False)` inclui `("u", 300)`, `("r", 1000)`, `("gh", 400)` e não inclui `("t", 600)`.
- [ ] **Step 2: Correr e ver falhar** — FAIL.
- [ ] **Step 3: Implementar** (só a constante; nada reprocessa eventos antigos).
- [ ] **Step 4: Correr e ver passar** — `pytest -q` → PASS.
- [ ] **Step 5: Commit** — `"Event archive keeps 1000, 925, 400 and 300 hPa in the forecast steps"`

---

### Task 7: Verificação real, afinação e documentação

**Files:**
- Modify: `backend/app/products.py`/`backend/app/xsection.py` (só sigmas/escalas, se a verificação o pedir), `README.md`, `docs/LEIA-ME.txt`

- [ ] **Step 1: Comparação MetPy vs. antigo num caso real.** Com o servidor «forecast-dev» (porta 8601), Charles, GFS, análise de 11/11 00Z, 500 e 850 hPa: comparar `vort`, `div`, `tadv` novos com os da `main` (`git stash`/worktree ou cálculo direto em Python com as funções antigas) — diferença máxima ≤ 5 % do percentil 99 após suavização. Registar o número no ledger; se > 5 %, investigar (termo esférico `u·tanφ/R`, bordas) e ledger a decisão.
- [ ] **Step 2: Os oito produtos no browser** com GFS e ECMWF IFS (corrida atual), ICON-EU (região Península) e ERA5 na Charles; afinar sigmas e escalas de setas até os campos ficarem legíveis; ver as legendas e o sinal. Medir o tempo de desenho de `qvec700` e `ivt` vs. `vort500` (dados em cache): diferença < 2 s.
- [ ] **Step 3: Os dois cortes novos** (Charles, ERA5 e GFS) no browser; confirmar as setas da circulação e o M.
- [ ] **Step 4: Construtor e Comparar** — uma composição com «Setas: Q-vectors 700 hPa» e o Comparar com o preset `qvec700` (sem erro).
- [ ] **Step 5: Documentação** — README (lista de produtos e cortes) e LEIA-ME: secção «VERSÃO 1.8.0 (data)» com uma frase de aula por produto novo, a nota de que nos eventos arquivados antes da 1.8.0 o vento ageostrófico e a PV a 300 hPa e o IVT só existem nas análises e no ERA5.
- [ ] **Step 6: Suites** — `cd backend && ../.venv/bin/python -m pytest -q` e `node --test tests/frontend/*.test.mjs` → PASS.
- [ ] **Step 7: Commit** — `"MetPy dynamics: tuning from real cases and documentation"`
