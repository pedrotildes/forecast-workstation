# Trajetórias 3D (correntes de ar) — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** trajetórias de ar calculadas a partir do vento arquivado, com as três correntes identificadas automaticamente (quente, fria, intrusão seca) e mostradas no Modelo 3D como linhas mais partículas com rasto, numa vista «Correntes de ar», incluindo nas exportações.

**Arquitetura:**
- Novo `backend/app/trajectories.py`, só com dados do arquivo:
  - lê u, v, w, gh e sp das análises com todos os níveis;
  - integra milhares de sementes (Heun, 1 h);
  - classifica as trajetórias e reduz o número para a vista;
  - devolve JSON pelo pedido `/api/cases/{eid}/scene3d/trajectories`, com cache e um cálculo de cada vez.
- Interface:
  - o visualizador ganha uma camada de trajetórias e um tempo horário;
  - a vista, os textos, os controlos e as exportações estendem os do Modelo 3D (versão 1.6.0).

**Tecnologia:** numpy/scipy, FastAPI, Three.js 0.169 (já incluído), pytest e `node --test`.

**Desenho:** `docs/superpowers/specs/2026-11-28-trajetorias-3d-design.md` (e o do Modelo 3D, `2026-11-28-modelo-3d-design.md`).

## Restrições globais

- **Só dados do arquivo.** Usar `archive.load_field` e nunca `model.fetch` para o vento. Sem downloads novos.
- **Critérios fixos:**

  | Corrente | Partida | Distância ao centro | Condição |
  |---|---|---|---|
  | Quente | p₀ ≥ 800 hPa | ≤ 1500 km | sobe ≥ 600 hPa em ≤ 48 h |
  | Intrusão seca | p₀ ≤ 500 hPa | ≤ 1500 km | desce ≥ 400 hPa em ≤ 48 h; **não aligeirar** |
  | Fria | p₀ ≥ 800 hPa | ≤ 1000 km, do lado para onde o centro se desloca | ver abaixo |

  Corrente fria: mantém p ≥ 700 hPa e distância ≤ 1000 km durante ≥ 24 h, roda ≥ 180° à volta do centro no sentido ciclónico, e não é também quente. Os critérios que usam o centro só se avaliam nas horas em que o centro é conhecido.
- **Sementes:**
  - grelha de 0,5° num círculo de 1500 km à volta do centro à hora de partida;
  - 1000–800 hPa de 25 em 25 hPa e 500–250 hPa de 50 em 50 hPa.
- **Duração e partida:**
  - trajetórias de até 48 h;
  - horas de partida possíveis: as de `scene_times` com centro conhecido e com ≥ 36 h de análises depois;
  - partida por omissão: a hora de referência do sistema − 24 h, ajustada a essa lista.
- **Vista:**
  - até 150 trajetórias por corrente no JSON, 60 visíveis por omissão;
  - cores: quente `#d7301f`, fria `#2c7fb8`, intrusão seca `#8c510a`;
  - textos PT e EN em `i18n.js`;
  - quando nenhuma trajetória cumpre um critério, mostrar «0 de N» com nota.
- **Desempenho:** primeiro cálculo ≤ ~10 s; as vezes seguintes vêm da cache.
- **Tempo:**
  - com as trajetórias visíveis, a animação avança de hora a hora;
  - os campos são os da última análise ≤ hora, sem interpolação;
  - o rótulo diz a hora e a análise usada.
- **Git:** ramo `feature/trajetorias-3d`, um commit por tarefa, mensagens em inglês com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Sem push, merge ou versão sem o utilizador pedir.
- **Testes:**
  - `.venv/bin/python -m pytest backend/tests -q -p no:warnings`;
  - `node --test 'tests/frontend/*.test.mjs'`;
  - servidor de desenvolvimento `forecast-dev` (porta 8601).

## Foco da revisão

1. **Parcela que sai da área arquivada ou cai abaixo do solo:**
   - a trajetória termina («left») ou fica no nível mais baixo acima do solo («ground»);
   - não há NaN no JSON nem pontos fora da área.

   Testado na tarefa 1.
2. **Partida sem centro conhecido, ou com menos de 36 h de dados depois** (Kristin):
   - essa hora não é oferecida;
   - pedida à mão dá 404 em PT.

   Testado na tarefa 3.
3. **Uma corrente com zero trajetórias** (intrusão seca na Charles com ECMWF ou AIFS): mostra «0 de N» com nota, nada falha e a legenda mantém-se coerente. Testado nas tarefas 2 e 5.
4. **Mudar de modelo, sistema ou partida a meio do cálculo:** a resposta antiga nunca aparece. Testado na tarefa 5.
5. **Exportar com trajetórias visíveis:**
   - o vídeo avança de hora a hora e repõe o estado;
   - a página HTML abre com as trajetórias sem servidor.

   Testado na tarefa 6.

---

### Task 1: Vento do arquivo e integrador

**Ficheiros:** criar `backend/app/trajectories.py` e `backend/tests/test_trajectories.py`.

**Interfaces:**
- Produz:
  - **`load_winds(model_id: str, times: list[dict], domain: Domain) -> dict`**
    - `times` são entradas de `scene3d.scene_times`.
    - Devolve `{"hours": ndarray (T,), "lats": (ny,) asc, "lons": (nx,), "P": (L,) hPa decrescente, "u","v","w","gh": (T,L,ny,nx) float32, "sp": (T,ny,nx) hPa}`, com `hours` contadas a partir de `times[0]`.
    - Só lê `archive.load_field`. Lança `ValueError` com mensagem PT se faltar u, v ou w em todos os níveis de algum instante.
  - **`integrate(W: dict, seeds: ndarray (N,3) [lon,lat,p], hours: int = 48, dt_h: float = 1.0) -> dict`**
    - Devolve `{"lon","lat","p","z": (H+1,N) float32, "end": (N,) uint8 (0 ok, 1 left, 2 ground)}`.
    - Heun (RK2) vetorizado: deslocamento em graus (u/(R cosφ), v/R) e em p por ω·dt.
    - Interpolação trilinear em lon, lat e p (p entre níveis) e linear no tempo.
    - Uma parcela que sai da área fica NaN a partir daí, com `end = 1`.
    - Abaixo de sp, a parcela é posta em min(sp, P[0]) − 1 hPa; `end = 2` se acabar presa ao solo.
    - z por interpolação de gh na posição e na hora.
    - O integrador para quando a hora passa a última de `W["hours"]` (as horas seguintes ficam NaN, `end` mantém-se 0).

- [ ] **Passo 1:** criar o ramo `feature/trajetorias-3d`.
- [ ] **Passo 2: testes que falham**, com um W sintético (6 instantes de 6 h, 0,5°, 30–50 N, −30…0, níveis 1000…100):
  - `test_uniform_ascent`: ω = −0,5 Pa/s constante e u = v = 0. Ao fim de 24 h, p = p₀ − 432 hPa ± 1, e lon e lat não mudam.
  - `test_solid_rotation_closes`: rotação de corpo sólido à volta de (40 N, −15) com período de 24 h. Ao fim de 24 h a parcela volta a < 30 km do início.
  - `test_time_interpolation`: u = 10 m/s até t = 6 h, depois 0, linear entre análises. O deslocamento em 12 h é igual ao calculado à mão (trapézio) ± 2 %.
  - `test_leaves_domain` (*Foco 1*): u = 30 m/s para leste a partir de −2°. `end == 1`, posições NaN depois da saída, nenhum ponto válido fora da área.
  - `test_ground_clamp` (*Foco 1*): ω = +1 Pa/s e sp = 950 hPa. p nunca passa 949 hPa e `end == 2`.
  - `test_load_winds_reads_archive_only`: arquivo falso em `tmp_path`, com `monkeypatch` em `archive.FIELDS_DIR`. Lê as formas certas; sem w em algum instante dá `ValueError`.
- [ ] **Passo 3:** correr. Esperado: FAIL.
- [ ] **Passo 4:** implementar.
- [ ] **Passo 5:** correr. Esperado: PASS. Medir com o W real da Charles (GFS, 9 instantes) e 40 mil sementes: < 5 s.
- [ ] **Passo 6:** commit «Trajectories: archived winds and a vectorised Heun integrator».

### Task 2: Classificação das correntes e redução para a vista

**Ficheiros:** modificar `backend/app/trajectories.py` e `backend/tests/test_trajectories.py`.

**Interfaces:**
- Consome: `integrate` (tarefa 1).
- Produz:
  - **`centre_at(track: list[dict], t0: datetime, hours: ndarray) -> tuple[ndarray, ndarray]`**: lat e lon do centro em cada hora, interpoladas na trajetória do sistema; NaN fora do intervalo seguido.
  - **`classify(tr: dict, clat: ndarray, clon: ndarray) -> dict[str, ndarray[bool]]`**: chaves `wcb`, `ccb` e `di`, com os critérios das Restrições globais.
    - A distância de partida usa o centro à hora 0.
    - O lado para onde o centro se desloca é o produto escalar positivo entre o vetor centro→semente e o deslocamento do centro nas 6 h seguintes.
    - A rotação acumula o ângulo da parcela à volta do centro (desembrulhado), nas horas com centro e parcela válidos. Sentido ciclónico = anti-horário no hemisfério norte.
  - **`thin(seeds: ndarray (N,3), mask: ndarray[bool], k: int = 150) -> ndarray[int]`**: até k índices espalhados pela área (uma trajetória por célula de 2°×2° e por camada, depois aleatório com semente fixa até k).
  - Constantes: `WCB_DP=600`, `DI_DP=400`, `R_SEED=1500`, `CCB_R=1000`, `CCB_ROT=180`, `CCB_PMIN=700`, `CCB_HOURS=24`, `MAX_SHOWN=150`.

- [ ] **Passo 1: testes que falham.**
  - `test_classify_synthetic`: trajetórias construídas à mão contra um centro parado em (40 N, −15). Esperado:
    - 900→250 hPa em 30 h a 800 km do centro: wcb;
    - 300→750 hPa: di;
    - 900 hPa a rodar 200° anti-horário a 600 km, a jusante do movimento: ccb;
    - a mesma a rodar 120°: não ccb;
    - 900→350 hPa a 1800 km: nada (longe).
  - `test_classify_zero_di` (*Foco 3*): sem descidas, `di.sum() == 0` e não há erro.
  - `test_centre_unknown_hours_ignored`: centro NaN nas últimas 12 h. A rotação conta só as horas conhecidas.
  - `test_thin_spreads_and_caps`: 1000 trajetórias concentradas e 10 noutra zona dão ≤ 150 índices, incluindo a outra zona; o resultado é determinístico.
- [ ] **Passo 2:** correr. Esperado: FAIL.
- [ ] **Passo 3:** implementar.
- [ ] **Passo 4:** correr. Esperado: PASS.
- [ ] **Passo 5:** commit «Trajectories: airstream classification (WCB, CCB, DI) and thinning».

### Task 3: Cálculo completo, horas de partida e pedido

**Ficheiros:** modificar `backend/app/trajectories.py`, `backend/app/main.py` (meta e pedido novo) e `backend/tests/test_trajectories.py`.

**Interfaces:**
- Consome: as tarefas 1 e 2, `scene3d.scene_times`, `cases.track_analysis`, `cases.systems`, `cases._use`, `cases._domain`.
- Produz:
  - **`release_options(times: list[dict], track: list[dict], focus: str | None) -> tuple[list[str], str | None]`**:
    - devolve as horas ISO possíveis e a de omissão;
    - possíveis = centro conhecido à hora e última análise ≥ hora + 36 h;
    - omissão = a possível mais próxima de focus − 24 h (sem focus: a primeira).
  - **`async compute(model, ev: dict, sysd: dict, release: str) -> dict`**, que devolve JSON:
    - `{"release", "hours": [ISO], "step_h", "streams": {"wcb"|"ccb"|"di": [{"pts": [[lon,lat,p,z],…], "end": "ok|left|ground"}]}`;
    - `"counts": {"seeds","wcb","ccb","di"}`, `"criteria": {...}`;
    - pontos NaN fora da trajetória cortados no fim; coordenadas com 3 casas, p e z inteiros.
    - Usa a área arquivada inteira (`cases._domain(model)`) e um lock global (um cálculo de cada vez). Lança `ValueError` PT se a partida não for possível.
  - **`GET /api/cases/{eid}/scene3d/trajectories?model&system&release`**:
    - cache em `IMG_CACHE / f"s3dt_{sha1}.json"`, com chave `[TRAJ_VERSION=1, eid, ev.updated, model, system, release]`;
    - 404 com mensagem PT (*Foco 2*).
  - Meta (`/api/cases/{eid}/scene3d/meta`) ganha `"releases": [...]` e `"release": default|null`.

- [ ] **Passo 1: testes que falham.**
  - `test_release_options` (*Foco 2*): centro de 21Z a 03Z e análises até 12Z+2d. Só são oferecidas horas com centro e ≥ 36 h de dados; omissão perto de focus − 24 h.
  - `test_compute_json_shape`: W sintético e trajetória do sistema substituídos. Chaves completas, sem NaN, ≤ 150 por corrente e contagens coerentes (`counts.wcb ≥ len(streams.wcb)`).
  - `test_endpoint_404_bad_release` (*Foco 2*): TestClient com evento falso e partida não oferecida dá 404 com mensagem PT.
  - `test_endpoint_cached`: o segundo pedido não chama `compute`.
- [ ] **Passo 2:** correr. Esperado: FAIL.
- [ ] **Passo 3:** implementar.
- [ ] **Passo 4:** correr. Esperado: PASS.
- [ ] **Passo 5:** verificação real com `forecast-dev`:
  - Charles GFS com a partida por omissão: tempo do primeiro pedido e do pedido em cache;
  - contagens: espera-se intrusão seca ~0–6, quente ~2000 e fria ~2000;
  - ECMWF/AIFS: intrusão seca = 0 sem erro.
  - Kristin ERA5: lista de partidas não vazia.
  - Registar tudo no ledger.
- [ ] **Passo 6:** commit «Trajectories endpoint, release times in the 3-D metadata».

### Task 4: Textos, camadas e vista «Correntes de ar»

**Ficheiros:** modificar `frontend/scene3d/views.js`, `frontend/scene3d/i18n.js` e `tests/frontend/views.test.mjs`.

**Interfaces:**
- Produz:
  - em `LAYERS`, `{id:"wcb"|"ccb"|"di", kind:"traj", stream, color, labelKey:"layer.traj.<id>"}`, com as cores das Restrições globais;
  - `DEFAULTS.trajCount = 60`;
  - em `VIEWS`, `{id:"correntes", titleKey:"view.correntes.title", captionKey:"view.correntes.caption", camera:"oblique", layers:{terrain, coast, isobars, wcb, ccb, di}}`;
  - novas chaves PT e EN:
    - `layer.traj.wcb`, `layer.traj.ccb`, `layer.traj.di`;
    - `traj.count` («{n} de {N}»), `traj.noDI` (nota «0 de N»), `traj.note` (vento de {h} em {h} h e critérios simplificados), `traj.release` («Partida: {t}»);
    - `ctl.release`, `ctl.trajCount`, `time.fields` («campos: análise das {t}»).
  - A explicação da vista descreve as três correntes ao nível da aula e diz a limitação dos dados.

- [ ] **Passo 1: testes que falham:**
  - a vista `correntes` existe e cita só camadas que existem;
  - as cores e os ids das três camadas `traj`;
  - `DEFAULTS.trajCount === 60`;
  - `t("traj.count","pt",{n:0,N:12000})` contém «0» e «12000»;
  - paridade de chaves PT/EN (o teste existente).
- [ ] **Passo 2:** correr. Esperado: FAIL.
- [ ] **Passo 3:** implementar.
- [ ] **Passo 4:** correr. Esperado: PASS.
- [ ] **Passo 5:** commit «Airstream layers, view and PT/EN strings».

### Task 5: Linhas, partículas, tempo horário e controlos

**Ficheiros:** modificar `frontend/scene3d/viewer.js`, `frontend/scene3d/controls.js` e `frontend/app.js`.

**Interfaces:**
- Consome: as tarefas 3 e 4.
- Produz, no `Viewer`:
  - **`setTrajectories(data | null)`**:
    - constrói, por corrente, uma `LineSegments` fina (opacidade 0,35) com as primeiras `trajCount` trajetórias;
    - constrói um `InstancedMesh` de esferas (raio ~12 km na horizontal) e o rasto das 6 h anteriores (linhas opacas);
    - partes fora da caixa da vista não são desenhadas.
  - **`setHour(i: number)`**: índice em `data.hours`. Põe partículas e rasto nessa hora e mostra o instante de campos com a maior hora de análise ≤ hora.
  - **`hour` (getter)**.
  - **`trajInfo() -> {release, hours, counts, step_h}`**.
  - `setLayer(id, {visible, count})` também para as camadas `traj`.
  - `legend()` inclui as correntes visíveis com «n de N», e a nota de intrusão seca vazia quando é o caso (*Foco 3*).
  - O estado (`state`) guarda `hour` e `trajCount`.
- No `controls.js`:
  - com trajetórias visíveis, a barra de tempo percorre `hours` de hora a hora (play: 0,25 s por hora);
  - o rótulo segue `time.fields`;
  - lista «Partida» (`ctl.release`) com `meta.releases`;
  - deslizante `ctl.trajCount` (10–150);
  - contagens por corrente no painel.
- No `app.js`, **`loadTrajectories(release)`**:
  - chamado quando a vista `correntes` ou uma camada `traj` é ligada, ou quando a partida muda;
  - usa o mesmo padrão de geração e abort de `loadCase3d` (*Foco 4*);
  - guarda o JSON em `S3.traj`;
  - mostra «A calcular trajetórias…».

- [ ] **Passo 1:** implementar.
- [ ] **Passo 2:** verificar no navegador (Charles GFS, vista Correntes de ar):
  - linhas vermelhas a subir à frente da depressão e azuis em baixo a rodar;
  - o play anda de hora a hora e o rótulo diz «campos: análise das 12 UTC»;
  - mudar a partida recalcula;
  - em ECMWF a intrusão seca mostra «0 de N» com nota (*Foco 3*);
  - trocar de modelo a meio do cálculo não deixa trajetórias antigas (*Foco 4*);
  - ≥ 30 imagens/s com as três correntes, medido como na tarefa 10 do Modelo 3D;
  - capturas de ecrã.
- [ ] **Passo 3:** commit «Airstreams in the 3-D view: lines, moving parcels, hourly time, controls».

### Task 6: Exportações com trajetórias

**Ficheiros:** modificar `frontend/scene3d/overlay.js`, `frontend/scene3d/exporter.js`, `frontend/scene3d/standalone.js` e `frontend/app.js`.

**Interfaces:**
- Consome: a tarefa 5.
- Produz:
  - `overlayInfo` acrescenta `traj.release` e `traj.note` às notas, e a hora horária no subtítulo, quando há trajetórias visíveis;
  - `exportVideo` em modo «time» com trajetórias visíveis: o plano é horário (`secondsPerHour = 0,25`) e usa `viewer.setHour`; repõe o estado no fim;
  - `exportHTML(viewer, meta, frames, {lang, scope, trajectories})` embute `data.trajectories`;
  - `standalone.js` chama `viewer.setTrajectories` e `setHour` a partir do estado.

- [ ] **Passo 1:** implementar.
- [ ] **Passo 2:** verificar (*Foco 5*):
  - PNG 4K PT com trajetórias: notas e legenda corretas;
  - MP4 no modo tempo: duração = horas × 0,25 s, enquadramento correto, estado reposto;
  - página HTML «animação toda» servida por um servidor estático simples com a app parada: trajetórias e play horário funcionam, sem erros na consola.
- [ ] **Passo 3:** commit «Exports carry the airstreams (PNG, MP4, HTML)».

### Task 7: Verificação final e documentação

**Ficheiros:** modificar `README.md` (secção Modelo 3D: trajetórias).

- [ ] **Passo 1:** correr as duas suites. Esperado: PASS.
- [ ] **Passo 2:** percorrer de ponta a ponta Charles (GFS, ECMWF, AIFS) e Kristin (ERA5).
- [ ] **Passo 3:** verificar contra os objetivos 1–9 e os anti-objetivos.
- [ ] **Passo 4:** commit «Document the airstreams view». Perguntar ao utilizador antes de fazer merge ou lançar versão.
