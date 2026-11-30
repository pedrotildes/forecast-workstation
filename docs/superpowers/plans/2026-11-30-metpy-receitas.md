# MetPy frente 2 — Receitas — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um separador «Receitas» que lista scripts MetPy do professor (pasta
`Documentos/Receitas Forecast`), gera um formulário a partir do cabeçalho de cada um, corre-os
num processo filho com os dados da aplicação (previsão ou caso arquivado) e mostra as figuras,
a saída e erros legíveis; seis receitas iniciais convertidas dos exemplos do utilizador.

**Architecture:**
- **Pacote novo `backend/app/recipes/`:**
  - `header.py` — cabeçalho;
  - `store.py` — pasta, exemplos, duplicar, editor;
  - `data.py` — dados em xarray/pandas, incluindo o leitor só-arquivo dos casos;
  - `api.py` — o módulo `receita` visto pelas receitas;
  - `errors.py` — erros legíveis;
  - `runner.py` — processo filho, trabalhos, figuras;
  - `routes.py` — `APIRouter` incluído em `main`.
- **O leitor da fonte Caso** é um embrulho `ArchiveOnly` à volta do modelo. Tem a mesma
  interface (`fetch`, `levels`, `has`, `covers`, …), mas só lê o arquivo. Assim,
  `get_profile` e `xsection.fetch_grids` servem as duas fontes sem alterações.
- **Front-end:** módulo `frontend/recipes.js`, separador e painel em `index.html`.

**Tech Stack:** Python 3.12 · FastAPI · multiprocessing (spawn) · runpy · MetPy 1.7.1 /
xarray / pandas / pint · matplotlib (Agg) / cartopy · JavaScript sem framework · pytest ·
node --test · PyInstaller.

**Spec:** `docs/superpowers/specs/2026-11-30-metpy-receitas-design.md`

## Global Constraints

- **Nenhuma dependência nova em `requirements.txt`.** As receitas usam só o que vem no pacote
  (sem siphon).
- **Pasta:** `~/Documents/Receitas Forecast/`.
  - No Windows, Documentos vem de `SHGetKnownFolderPath(FOLDERID_Documents)`; nunca uma
    pasta literal `Documentos`.
  - `FORECAST_RECEITAS` muda o local.
- **Exemplos:** nunca se sobrescreve um ficheiro existente na pasta das receitas.
- **Fonte Caso:**
  - **só o arquivo**, nunca `Model.fetch`;
  - o que não estiver arquivado → `ReceitaErro` com o que existe;
  - ponto e linha dentro da região do evento.
- **Fonte Previsão:** os dados vêm como nos Mapas (arquivo, cache e servidores).
- **Processo filho:**
  - cada «Correr» corre um processo `spawn` próprio, fora do `POOL`;
  - limite de tempo de **300 s** por omissão;
  - uma receita de cada vez.
- **No filho:**
  - backend matplotlib `Agg`;
  - cwd = pasta das receitas;
  - `runpy.run_path(..., run_name="__main__")`;
  - figuras gravadas em PNG a 150 dpi, PNG a 300 dpi e PDF.
- **`metpy.cbook.get_test_data`** é substituído no filho por uma função que lança
  `ReceitaErro`, para que a receita nunca descarregue dados de teste.
- **Interface e mensagens em português de Portugal.** Dicas de erro (texto fixo, do spec):
  - pacote em falta: «A aplicação não inclui o pacote X. Use `receita.campos()` ou
    `receita.sondagem()` em vez de ir buscar dados à internet.»
  - `get_test_data`: «Os dados de teste do MetPy não vêm na aplicação; troque esta linha por
    `receita.…`.»
- **«Abrir no editor»:** `FORECAST_EDITOR` → Visual Studio Code (`open -a "Visual Studio
  Code"`; `code` no Windows) → `open -t` / `notepad`. Nunca por associação de ficheiro.
- **Commits:**
  - o `git user.email` do repositório fica o noreply;
  - as mensagens terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Testes:**
  - Python: `cd backend && ../.venv/bin/python -m pytest -q`;
  - JS: `node --test tests/frontend/*.test.mjs` (na raiz).
- **Arquivo de eventos:** os testes nunca o tocam. Usam pastas temporárias, através de
  `monkeypatch` de `archive.FIELDS_DIR` ou de `FORECAST_ARCHIVE` no filho.

## Review Focus

1. **Receita colada de um exemplo com `plt.show()` e `if __name__ == "__main__":`**
   - Esperado: corre (o `run_name` é `__main__` e o `show` não faz nada) e as figuras
     aparecem.
   - Teste: Task 6, `test_main_guard_and_show`.
2. **Caso com ponto fora da região do evento, ou com um nível que o arquivo não guarda**
   - Esperado: mensagem clara, sem descarga.
   - Teste: Task 3, `test_case_never_calls_fetch`; Task 7, `test_run_case_point_outside_region`.
3. **Receita que imprime muito (ciclos com `print`) ou que abre 20 figuras**
   - Esperado: a saída é truncada nos últimos 200 kB e todas as figuras são gravadas.
   - Teste: Task 6, `test_many_figures_and_long_output`.
4. **Nome de receita com espaços, acentos ou «(cópia)»**
   - Esperado: os ids e URLs funcionam e o duplicar não colide.
   - Teste: Task 2, `test_duplicate_accents_and_collisions`; Task 7, `test_routes_accented_id`.
5. **Carregar em «Correr» duas vezes seguidas**
   - Esperado: a segunda dá 409 e o front-end pergunta se deve parar a primeira; nunca há dois
     filhos.
   - Teste: Task 6, `test_one_job_at_a_time`.

---

### Task 1: `casetime.py` — instante de análise de um caso fora de `main`

**Files:**
- Create: `backend/app/casetime.py`
- Modify: `backend/app/main.py:1096-1113` (remove `_xs_upper_ok` / `_xs_run_step`; importa de `casetime`)
- Test: `backend/tests/test_casetime.py`

**Interfaces:**
- Produces:
  - `casetime.upper_ok(model_id: str, run: dt.datetime, step: int) -> bool`;
  - `casetime.run_step_at(model_id: str, t: dt.datetime) -> tuple[dt.datetime, int]`.

  A lógica é exatamente a das funções atuais. `main` usa
  `from .casetime import run_step_at as _xs_run_step`, e assim os pontos de chamada ficam
  iguais.

- [ ] **Step 1: Write the failing test** — `tmp_path` como `archive.FIELDS_DIR`
  (monkeypatch). Cria ficheiros `.npz` vazios com `np.savez`:

```python
def test_run_step_at_step0(tmp_arch):          # run 2026-01-28 12 tem 000/t_500.npz
    assert casetime.run_step_at("ecmwf", T(2026, 1, 28, 12)) == (T(2026, 1, 28, 12), 0)

def test_run_step_at_intermediate(tmp_arch):    # run 12 tem 003/t_500.npz, não há run 15
    assert casetime.run_step_at("era5", T(2026, 1, 28, 15)) == (T(2026, 1, 28, 12), 3)

def test_intermediate_without_upper_falls_back(tmp_arch):  # 003 só tem msl.npz
    assert casetime.run_step_at("gfs", T(2026, 1, 28, 15)) == (T(2026, 1, 28, 15), 0)

def test_casetime_does_not_import_main():
    import subprocess, sys
    code = "import sys; import app.casetime; assert 'app.main' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True, cwd=BACKEND)
```

- [ ] **Step 2: Run** `cd backend && ../.venv/bin/python -m pytest tests/test_casetime.py -q`.
  Expected: FAIL (`ModuleNotFoundError: app.casetime`).
- [ ] **Step 3: Implement** — move as duas funções para `app/casetime.py`, que só importa
  `archive`. Remove-as de `main.py` e importa-as de lá.
- [ ] **Step 4: Run** `tests/test_casetime.py`, e depois a suite toda.
  Expected: PASS, sem regressões nos testes dos Casos.
- [ ] **Step 5: Commit** — `git add backend/app/casetime.py backend/app/main.py backend/tests/test_casetime.py`, com a mensagem «Case analysis time helper moves out of main».

---

### Task 2: cabeçalho e pasta das receitas (`header.py`, `store.py`)

**Files:**
- Create: `backend/app/recipes/__init__.py` (vazio), `backend/app/recipes/header.py`, `backend/app/recipes/store.py`, `receitas/.keep` (os exemplos chegam na Task 9)
- Test: `backend/tests/test_recipes_store.py`

**Interfaces:**
- Produces (`header.py`):
  - `@dataclass Param(nome: str, valor: int | float | str, opcoes: list[int | float | str] | None)`;
  - `@dataclass Info(id: str, nome: str, descricao: str, dados: str, params: list[Param], avisos: list[str])`.
    `dados` ∈ {"ponto", "linha", "regiao", "nenhum"}, normalizado sem acento.
  - `parse_header(text: str, file_stem: str) -> Info`. Lê só as linhas iniciais começadas por
    `#` (pára na primeira linha que não seja comentário nem vazia) e nunca executa nada.
- Produces (`store.py`):
  - `recipes_dir() -> Path`. Tem em conta `FORECAST_RECEITAS`; no macOS e Linux
    `~/Documents/Receitas Forecast`; no Windows a known folder.
  - `examples_dir() -> Path`: `config.ROOT / "receitas"`.
  - `ensure_folder() -> Path`. Cria a pasta e, **só se foi agora criada**, copia os exemplos.
  - `restore_examples() -> list[str]`. Copia só os ficheiros em falta e devolve os nomes
    copiados.
  - `list_recipes() -> list[Info]`, ordenada por `nome`, com `.py` que não comecem por `_`.
  - `recipe_path(rid: str) -> Path`. `rid` é o nome do ficheiro sem `.py`; se sair da pasta
    ou não existir → `KeyError`.
  - `duplicate(rid: str) -> str`. Cria `"<rid> (cópia).py"`, depois `"<rid> (cópia 2).py"`,
    e assim por diante. Acrescenta « (cópia)» à linha `# Receita:` e devolve o novo id.
  - `editor_command(path: Path) -> list[str]`, pura e testável, segue a ordem dos Global
    Constraints. `open_in_editor(rid)` e `open_folder()` usam `subprocess.Popen`.

- [ ] **Step 1: Write the failing tests:**

```python
HDR = """# Receita: Skew-T avançado
# Descrição: Perfil vertical com parcela.
# Dados: ponto
# Parâmetro: parcela = ML (SB, ML, MU)
# Parâmetro: topo = 100
# Parâmetro: theta = 300.5
# Parâmetro: titulo = Lisboa
import receita
# Receita: ignorado (já não é cabeçalho)
"""

def test_parse_full():
    i = parse_header(HDR, "skewt")
    assert (i.id, i.nome, i.dados) == ("skewt", "Skew-T avançado", "ponto")
    assert [(p.nome, p.valor, p.opcoes) for p in i.params] == [
        ("parcela", "ML", ["SB", "ML", "MU"]), ("topo", 100, None),
        ("theta", 300.5, None), ("titulo", "Lisboa", None)]
    assert i.avisos == []

def test_parse_defaults_and_regiao_accent():
    i = parse_header("# Dados: região\nimport x\n", "meu_mapa")
    assert (i.nome, i.dados, i.params) == ("meu_mapa", "regiao", [])

def test_parse_no_header():
    assert parse_header("import numpy\n", "x").dados == "regiao"

def test_parse_malformed_lines_warn():
    i = parse_header("# Dados: lugar\n# Parâmetro: = 3\n# Parâmetro: n = 1 (1, 2\n", "x")
    assert i.dados == "regiao" and len(i.avisos) == 3

def test_ensure_folder_copies_once(tmp_path, monkeypatch):  # FORECAST_RECEITAS + examples_dir falsa
    ...  # 1.ª chamada copia a.py e b.py; edita a.py; apaga b.py; 2.ª chamada não copia nada
    assert (d / "a.py").read_text() == "editado"
    assert not (d / "b.py").exists()

def test_restore_only_missing(...):
    assert restore_examples() == ["b.py"] and (d / "a.py").read_text() == "editado"

def test_duplicate_accents_and_collisions(...):  # "Análise θ" → "Análise θ (cópia)" → "Análise θ (cópia 2)"
    assert duplicate("Análise θ") == "Análise θ (cópia)"
    assert duplicate("Análise θ") == "Análise θ (cópia 2)"
    assert "# Receita: Isentrópica (cópia)" in (d / "Análise θ (cópia).py").read_text()

def test_recipe_path_rejects_escape(...):
    for bad in ("../x", "/etc/passwd", "nao_existe"):
        with pytest.raises(KeyError): recipe_path(bad)

def test_editor_command_order(monkeypatch):
    # FORECAST_EDITOR definido → [editor, path]; senão VS Code se existir; senão open -t
    ...
    assert editor_command(p)[:2] != ["open", str(p)]       # nunca associação de ficheiro
```

- [ ] **Step 2: Run** `../.venv/bin/python -m pytest tests/test_recipes_store.py -q`.
  Expected: FAIL (o módulo não existe).
- [ ] **Step 3: Implement** `header.py` and `store.py` with the interfaces above.
  - Regex do parâmetro: `^#\s*Parâmetro:\s*(\w+)\s*=\s*([^(]+?)\s*(?:\((.*)\))?\s*$`.
  - Inferência de tipo: `int`, depois `float`, depois `str`, aplicada ao valor e a cada
    opção.
  - Valores de `Dados:` aceites: `ponto`, `linha`, `região`, `regiao` e `nenhum`; os outros
    dão aviso e ficam `regiao`.
  - Known folder do Windows: `ctypes.windll.shell32.SHGetKnownFolderPath` com o GUID
    `{FDD39AD0-238F-46AF-ADB4-6C85480369C7}`.
  - VS Code no macOS: existe se `/Applications/Visual Studio Code.app` existir.
- [ ] **Step 4: Run** the test file. Expected: PASS.
- [ ] **Step 5: Commit** — «Recipes: header parsing and recipe folder».

---

### Task 3: dados em grelha — `data.py` (contexto, só-arquivo, `campos`, `corte`)

**Files:**
- Create: `backend/app/recipes/data.py`, `backend/tests/recipe_fakes.py`
- Test: `backend/tests/test_recipes_data.py`

**Interfaces:**
- Consumes:
  - `casetime.run_step_at` (Task 1);
  - `archive.load_field`, `archive.archived_steps`, `archive._path`, `archive.get_event`;
  - `REGIONS`, `xsection.line_domain`, `models.get_model`, `Domain`.
- Produces:
  - `class ReceitaErro(Exception)`. É esta a classe que `receita.ReceitaErro` reexporta.
  - `@dataclass Ctx`, com os campos:
    - `fonte: str` («previsao» ou «caso»);
    - `modelo: str` (id);
    - `run: dt.datetime`;
    - `passo: int`;
    - `valido: dt.datetime`;
    - `evento: dict | None` (id, name, region, start, end);
    - `ponto: dict | None` ({lat, lon, nome});
    - `linha: dict | None` ({a: {lat, lon, nome}, b: {…}});
    - `regiao: str | None` (id em `REGIONS`);
    - `p: dict`.
  - `Ctx.from_request(d: dict) -> Ctx`. Para «caso», resolve `instante` →
    `(run, passo)` com `run_step_at`; para «previsao», `valido = run + passo`. Valida o
    seguinte, sempre com `ReceitaErro` e mensagem em PT:
    - o modelo existe;
    - o modelo cobre o ponto ou a linha;
    - na fonte Caso, o ponto ou a linha estão dentro do `extent` da região do evento.
  - `Ctx.to_json() -> dict` e `Ctx.from_json(d) -> Ctx`, para passar ao filho.
  - `class ArchiveOnly`: `__init__(self, model, region_extent: tuple)`. Tem os atributos
    `id`, `name`, `resolution`, `source`, `coverage` e `native` do modelo.
    - `levels` = os níveis com `t_<p>.npz` arquivados no `(run, passo)` do contexto. São
      definidos pela fábrica `source_model(ctx)`.
    - `has(n, lv=0)` só é verdadeiro se o ficheiro existir.
    - `covers` / `covers_box` / `outside_msg` usam a região do evento.
    - `async fetch(run, step, keys, domain) -> dict[Key, Field]`, só com `archive.load_field`.
    - `async list_steps(run)` = `archive.archived_steps`.
  - `source_model(ctx: Ctx)` → o modelo real (previsão) ou `ArchiveOnly` (caso). Se
    `FORECAST_RECEITAS_MODELO="mod:func"` estiver definido, usa `func(model_id)` para obter o
    modelo de base. É o gancho dos testes.
  - `domain_for(ctx, kind: str) -> Domain`, com `kind` ∈ {"regiao", "linha", "ponto"}:
    - `regiao`: `Domain` do `extent` da região;
    - `linha`: `line_domain(...)`, recortado à região do evento num caso;
    - `ponto`: ±5° em torno do ponto, recortado à região num caso.
  - `campos(ctx, variaveis: list[str], niveis: list[int] | None = None) -> xr.Dataset`, com
    `asyncio.run` lá dentro. Regras:
    - variáveis de superfície: `(latitude, longitude)`;
    - variáveis em altitude (`t, gh, u, v, w, r, q`): `(isobaric, latitude, longitude)`;
    - coordenada `isobaric` decrescente, com `units="hPa"`;
    - `time` escalar = `ctx.valido`;
    - em cada variável, `attrs["units"]` é o texto GRIB, que o pint lê (`gpm`, `%`,
      `m s**-1`, …), e `long_name`;
    - CRS com `ds.metpy.assign_crs(grid_mapping_name="latitude_longitude")`;
    - `q` em falta e `r` presente → deriva-se `q`; `r` em falta e `q` presente → deriva-se
      `r` (`products.rh_from_q`);
    - o que falta depois disso → `ReceitaErro`, que diz o que existe. Exemplo: «O arquivo do
      evento guarda neste instante: 1000, 925, 850, 700, 500, 300, 250 hPa; pediu 150 hPa
      (t).»
  - `linha_pontos(ctx) -> tuple[tuple[float, float], tuple[float, float]]`.
  - `corte(ctx, variaveis, pontos: int = 100) -> xr.Dataset` =
    `metpy.interpolate.cross_section(campos(ctx, variaveis, None, kind="linha"), a, b, steps=pontos)`.

  (`campos` aceita `kind: str | None = None`. Por omissão, usa o `Dados:` da receita, que
  vem em `ctx.p["_dados"]`. Com `Dados: nenhum` e sem `kind` → `ReceitaErro`: «Esta receita
  declara `Dados: nenhum`; mude o cabeçalho para `região`, `ponto` ou `linha`».)
- `tests/recipe_fakes.py`:
  - `make_model(model_id: str)` → objeto com `id`, `name`, `resolution="0.25°"`,
    `source="teste"`, `levels=[1000, 925, 850, 700, 600, 500, 400, 300, 250]`, `native`,
    `has`, `covers`, `covers_box`, `coverage=None`, `outside_msg`;
  - `async fetch` sobre `test_products_dynamics.synth`. Para dar variação temporal,
    acrescenta `0.1 * step` a `t` e `t2m`;
  - `async list_steps(run)` → `[0, 3, 6, …, 48]`;
  - `async list_runs()`;
  - `last_nominal_step`;
  - um contador `fetch_calls`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_campos_shapes_units_crs(fake_env):          # fonte previsao, regiao "iberia"
    ds = data.campos(ctx(), ["gh", "t", "u", "v", "msl"], [850, 500])
    assert ds["t"].dims == ("isobaric", "latitude", "longitude")
    assert list(ds["isobaric"].values) == [850, 500] and ds["isobaric"].attrs["units"] == "hPa"
    assert ds["msl"].dims == ("latitude", "longitude")
    assert ds["t"].metpy.units == units.K and ds["gh"].metpy.units == units.m
    import metpy.calc as mpcalc
    vort = mpcalc.vorticity(ds["u"].sel(isobaric=500), ds["v"].sel(isobaric=500))
    assert np.isfinite(vort.values).mean() > 0.9

def test_campos_niveis_none_all_model_levels(fake_env):
    assert len(data.campos(ctx(), ["t"])["isobaric"]) == 9

def test_q_from_r_and_r_from_q(fake_env):          # fake com hum=("r",) e depois ("q",)
    ...

def test_campos_unknown_var_is_receitaerro(fake_env):
    with pytest.raises(data.ReceitaErro, match="não existe"): data.campos(ctx(), ["xyz"])

def test_case_reads_archive_only(tmp_archive, fake_env):   # arquivo temporário com t/u/v/gh 850/500 e msl
    ds = data.campos(case_ctx(), ["t", "msl"], [850, 500])
    assert ds["t"].shape[0] == 2

def test_case_never_calls_fetch(tmp_archive, fake_env):
    with pytest.raises(data.ReceitaErro, match="850, 500 hPa; pediu 300 hPa"):
        data.campos(case_ctx(), ["t"], [300])
    assert FAKE.fetch_calls == 0

def test_case_point_outside_event_region(tmp_archive, fake_env):
    with pytest.raises(data.ReceitaErro, match="fora da região do evento"):
        data.Ctx.from_request({**CASE_REQ, "ponto": {"lat": 60, "lon": 40, "nome": ""}})

def test_corte_along_line(fake_env):
    cs = data.corte(line_ctx(), ["t", "u", "v"], pontos=50)
    assert cs["t"].dims == ("isobaric", "index") and cs.sizes["index"] == 50

def test_ctx_json_roundtrip():
    c = ctx(); assert data.Ctx.from_json(c.to_json()) == c
```

  As fixtures vivem no próprio ficheiro:
  - `fake_env` faz `monkeypatch.setenv("FORECAST_RECEITAS_MODELO", "recipe_fakes:make_model")`;
  - `tmp_archive` faz monkeypatch de `archive.FIELDS_DIR` e grava `.npz` com
    `archive.save_field` e um `Field` sintético;
  - `ctx()` e `case_ctx()` constroem o contexto a partir de dicionários de pedido.
- [ ] **Step 2: Run** `tests/test_recipes_data.py`. Expected: FAIL (o módulo não existe).
- [ ] **Step 3: Implement** `data.py` + `recipe_fakes.py` with the interfaces above.
  - Converte `Field` → `xarray` empilhando os níveis.
  - Os nomes `long_name` vêm de um dicionário `LONG = {"t": "Temperatura", "gh": "Altura geopotencial", …}`.
- [ ] **Step 4: Run** the test file. Expected: PASS.
- [ ] **Step 5: Commit** — «Recipes: gridded data (forecast and archive-only case) as xarray».

---

### Task 4: sondagem e série — `data.sondagem`, `data.serie`

**Files:**
- Modify: `backend/app/recipes/data.py`
- Test: `backend/tests/test_recipes_data.py` (acrescentar)

**Interfaces:**
- Consumes:
  - `sounding.profile.get_profile` (recebe `source_model(ctx)`; num caso é o `ArchiveOnly`);
  - `obs.nearest_station`, `obs.get_obs`, `obs.obs_as_sounding`;
  - `series.SURFACE`, `series.UPPER_COMMON`, `series.series_steps`;
  - `cases.analysis_times`.
- Produces:
  - `sondagem(ctx, observada: bool = False) -> pd.DataFrame`:
    - colunas, por esta ordem: `pressure, height, temperature, dewpoint, direction, speed,
      u_wind, v_wind`;
    - de baixo para cima, sem NaN em `pressure`;
    - `df.units = {"pressure": "hPa", "height": "m", "temperature": "degC", "dewpoint": "degC", "direction": "degrees", "speed": "knot", "u_wind": "knot", "v_wind": "knot"}`;
    - `df.attrs["origem"]` = nome do modelo ou «Radiossonda <nome>»;
    - com `observada=True`, sem estação a ≤150 km ou sem sondagem → `ReceitaErro` com a
      distância da estação mais próxima.
  - `serie(ctx, variaveis: list[str] | None = None, horas: int = 120) -> pd.DataFrame`:
    - índice `valido`: `DatetimeIndex` UTC sem fuso;
    - colunas = chaves de `SURFACE` que o modelo tem, mais `t850` e `gh500`, com o mesmo
      nome que em `point_series`;
    - `df.units` vem de `Field.units`;
    - na fonte Previsão: passos `series_steps(model, steps, horas)` da corrida;
    - na fonte Caso: os instantes `analysis_times(model, ev)`, cada um resolvido com
      `run_step_at`, e lidos com `ArchiveOnly`; o que falta fica NaN e `horas` é ignorado;
    - `variaveis` filtra as colunas; uma variável desconhecida → `ReceitaErro`;
    - ponto: `ctx.ponto`, com o domínio `Domain.tile(lat, lon)`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_sondagem_columns_units(fake_env):
    df = data.sondagem(point_ctx())
    assert list(df.columns) == ["pressure", "height", "temperature", "dewpoint",
                                "direction", "speed", "u_wind", "v_wind"]
    assert (np.diff(df["pressure"]) < 0).all()
    from metpy.units import pandas_dataframe_to_unit_arrays
    arr = pandas_dataframe_to_unit_arrays(df)
    assert arr["temperature"].units == units.degC

def test_sondagem_observada_no_station(fake_env):     # ponto no meio do Atlântico
    with pytest.raises(data.ReceitaErro, match="km"): data.sondagem(atl_ctx(), observada=True)

def test_serie_same_columns_both_sources(tmp_archive, fake_env):
    a, b = data.serie(point_ctx(), horas=24), data.serie(case_point_ctx())
    assert list(a.columns) == list(b.columns)
    assert "d2m" in a.columns and a.units["t2m"] == "K"
    assert isinstance(a.index, pd.DatetimeIndex)
    assert a["t2m"].iloc[-1] > a["t2m"].iloc[0]          # o fake varia com o passo

def test_serie_case_missing_is_nan_not_download(tmp_archive, fake_env):
    b = data.serie(case_point_ctx())          # arquivo sem d2m nos passos horários
    assert b["d2m"].isna().any() and FAKE.fetch_calls == 0
```

- [ ] **Step 2: Run** the new tests. Expected: FAIL (`AttributeError: sondagem`).
- [ ] **Step 3: Implement** `sondagem` and `serie`:
  - direção e velocidade com `metpy.calc.wind_direction` / `wind_speed` a partir de u e v
    (kt);
  - concorrência da série com `asyncio.Semaphore(4)`.
- [ ] **Step 4: Run** the test file. Expected: PASS.
- [ ] **Step 5: Commit** — «Recipes: sounding and time-series data as pandas».

---

### Task 5: o módulo `receita` e os erros legíveis (`api.py`, `errors.py`)

**Files:**
- Create: `backend/app/recipes/api.py`, `backend/app/recipes/errors.py`
- Test: `backend/tests/test_recipes_api.py`

**Interfaces:**
- Consumes: `data.*` (Tasks 3–4).
- Produces (`api.py`):
  - `install(ctx: Ctx, status: Callable[[str], None] = lambda s: None) -> types.ModuleType`.
    Cria o módulo `receita`, regista-o em `sys.modules["receita"]` e devolve-o.
  - **Atributos de `receita`:**
    - `p`;
    - `contexto` (`SimpleNamespace` com `fonte, modelo{id,nome}, run, passo, valido, evento,
      ponto, linha, regiao{id,nome,caixa}, fonte_dados`);
    - `linha_inicio` e `linha_fim`;
    - `ReceitaErro`.
  - **Funções de `receita`:** `subtitulo()`, `campos(variaveis, niveis=None)`,
    `corte(variaveis, pontos=100)`, `sondagem(observada=False)` e
    `serie(variaveis=None, horas=120)`.
  - Cada função de dados chama `status("A obter dados…")` antes e `status("A correr…")`
    depois. Guarda também os `Dataset` devolvidos em `receita._datasets`, para a dica do
    `KeyError`.
  - **Formato do `subtitulo()`:**
    - Previsão: `f"{nome} {resolução} · Run {run:%d/%m %H} UTC · Válido {valido:%d/%m %H} UTC (+{passo} h)"`;
    - Caso: `f"{nome} · evento «{evento}» · Análise {valido:%d/%m %H} UTC"`.
- Produces (`errors.py`):
  - `format_error(exc: BaseException, recipe_path: Path, datasets: list = ()) -> dict`.
  - Chaves: `titulo, mensagem, linha, coluna, codigo, dica, detalhes`.
  - **Regras:**
    - `SyntaxError` → `titulo = f"Erro de sintaxe na linha {n}"`, com `codigo` e `coluna`;
    - `ReceitaErro` → `titulo = "A receita não pôde obter os dados"`, só `mensagem`, sem
      `detalhes`;
    - outras → `linha` = última moldura do traceback cujo `filename` é a receita;
      `titulo = f"Erro na linha {n}: {type(exc).__name__}"`; `detalhes` = o traceback
      completo;
    - `dica`:
      - `ModuleNotFoundError` → texto fixo dos Global Constraints, com o nome do pacote;
      - `KeyError` cuja chave não está em nenhum `Dataset` → «Variáveis disponíveis: …»;
      - `pint.errors.DimensionalityError` / `UndefinedUnitError` → «Verifique as unidades:
        use `* units(...)` nos números e `.metpy.quantify()` nos dados do xarray.»
  - `blocked_get_test_data(*a, **k)` lança `ReceitaErro` com o texto fixo do
    `get_test_data`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_install_exposes_api(fake_env):
    r = api.install(ctx(p={"nivel": 700}))
    import receita
    assert receita is r and receita.p["nivel"] == 700
    assert "GFS" in receita.subtitulo() or "Teste" in receita.subtitulo()
    assert receita.campos(["t"], [700])["t"].shape[0] == 1

def test_syntax_error_line(tmp_path):
    f = tmp_path / "r.py"; f.write_text("x = 1\ny = (\n")
    try: compile(f.read_text(), str(f), "exec")
    except SyntaxError as e: d = format_error(e, f)
    assert d["titulo"].startswith("Erro de sintaxe na linha 2")

def test_runtime_error_points_to_recipe_line(tmp_path):
    f = tmp_path / "r.py"; f.write_text("import numpy as np\n\nnp.zeros(3)[7]\n")
    try: runpy.run_path(str(f))
    except Exception as e: d = format_error(e, f)
    assert d["linha"] == 3 and d["codigo"] == "np.zeros(3)[7]" and "IndexError" in d["titulo"]

def test_module_not_found_hint(tmp_path):     # "import siphon"
    assert "não inclui o pacote siphon" in d["dica"]

def test_receitaerro_has_no_traceback(...):
    assert d["detalhes"] in ("", None) and d["titulo"] == "A receita não pôde obter os dados"

def test_keyerror_lists_variables(...):       # datasets=[Dataset com t, u]
    assert "t, u" in d["dica"]

def test_get_test_data_blocked():
    with pytest.raises(ReceitaErro, match="dados de teste do MetPy"):
        errors.blocked_get_test_data("narr_example.nc")
```

- [ ] **Step 2: Run** `tests/test_recipes_api.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `api.py` and `errors.py`.
- [ ] **Step 4: Run** the file. Expected: PASS.
- [ ] **Step 5: Commit** — «Recipes: the receita module and readable errors».

---

### Task 6: execução num processo filho — `runner.py`

**Files:**
- Create: `backend/app/recipes/runner.py`
- Test: `backend/tests/test_recipes_runner.py`

**Interfaces:**
- Consumes: `api.install`, `errors.format_error`, `errors.blocked_get_test_data`,
  `data.Ctx`, `store.recipe_path`.
- Produces:
  - `class Busy(Exception)`;
  - `start_job(path: Path, ctx_json: dict, timeout: float = 300) -> str`:
    - devolve o id do trabalho (hex de 12 caracteres);
    - se houver um trabalho a correr, lança `Busy`;
  - `job_status(job: str) -> dict`:
    - `{estado, fase, figuras: int, saida: str, erro: dict | None, aviso: str | None, segundos: float}`;
    - `estado` ∈ {"a correr", "terminado", "erro", "parado", "tempo esgotado"};
    - id desconhecido → `KeyError`;
  - `stop_job(job: str) -> bool`;
  - `figure_path(job: str, n: int, fmt: str) -> Path`. `fmt` ∈ {"png", "png300", "pdf"};
    lança `KeyError` se o ficheiro não existir;
  - `JOBS_DIR = CACHE_DIR / "recipes"`. Os trabalhos com mais de 24 h são apagados quando
    começa um trabalho novo.
- **Filho** (`_child(path: str, ctx_json: dict, outdir: str, q: mp.Queue)`), por esta ordem:
  1. `matplotlib.use("Agg")`;
  2. `metpy.cbook.get_test_data = blocked_get_test_data`;
  3. `install(Ctx.from_json(ctx_json), status=lambda s: q.put(("fase", s)))`;
  4. `os.chdir(recipes_dir)`;
  5. redireciona `stdout`/`stderr` para um buffer que envia blocos pela fila
     (`("saida", texto)`);
  6. `runpy.run_path(path, run_name="__main__")`;
  7. para cada `plt.get_fignums()`, grava `fig{n}.png` (150 dpi), `fig{n}_300.png` e
     `fig{n}.pdf` em `outdir`, com `bbox_inches="tight"`;
  8. no fim, `q.put(("fim", {"figuras": k, "erro": format_error(...) | None}))`.
- **Pai:**
  - uma thread por trabalho lê a fila até ao `fim`, até o processo morrer ou até ao limite
    de tempo;
  - no limite de tempo: `terminate()`, depois `kill()` ao fim de 3 s, e o estado passa a
    «tempo esgotado»;
  - a saída guarda só os últimos 200 kB;
  - um processo que morre sem `fim` → estado «erro», com
    `titulo = "A receita terminou de forma inesperada"`;
  - 0 figuras e sem erro → `aviso = "A receita terminou sem figuras."`.

- [ ] **Step 1: Write the failing tests.** Cada teste grava a receita num `tmp_path` com
  `FORECAST_RECEITAS` e `FORECAST_RECEITAS_MODELO` definidos. Usa o auxiliar
  `wait(job, s=60)`, que faz polling.

```python
def test_minimal_recipe_one_png_and_output(...):
    src = "import matplotlib.pyplot as plt\nimport receita\nprint('olá', receita.p['n'])\nplt.plot([1,2])\n"
    st = wait(runner.start_job(f, ctx_json(p={"n": 3})))
    assert st["estado"] == "terminado" and st["figuras"] == 1 and "olá 3" in st["saida"]
    assert runner.figure_path(job, 1, "png").read_bytes()[:4] == b"\x89PNG"
    assert runner.figure_path(job, 1, "pdf").read_bytes()[:4] == b"%PDF"

def test_main_guard_and_show(...):    # if __name__ == "__main__": ... plt.show()
    assert wait(...)["figuras"] == 1

def test_receita_data_in_child(...):  # receita.campos(["t"],[500]) + pcolormesh
    assert wait(...)["estado"] == "terminado"

def test_error_reported(...):          # 1/0 na linha 2
    st = wait(...); assert st["estado"] == "erro" and st["erro"]["linha"] == 2

def test_timeout_kills(...):           # while True: pass ; timeout=2
    st = wait(runner.start_job(f, c, timeout=2)); assert st["estado"] == "tempo esgotado"

def test_stop(...):                    # time.sleep(60); stop_job → "parado" em < 5 s

def test_one_job_at_a_time(...):
    j = runner.start_job(slow, c)
    with pytest.raises(runner.Busy): runner.start_job(slow, c)
    runner.stop_job(j)

def test_many_figures_and_long_output(...):  # 20 figuras + print de 1 MB
    st = wait(...); assert st["figuras"] == 20 and len(st["saida"]) <= 200_000

def test_no_figures_warning(...):
    assert wait(...)["aviso"] == "A receita terminou sem figuras."
```

- [ ] **Step 2: Run** `tests/test_recipes_runner.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `runner.py`. O contexto é `mp.get_context("spawn")`. O filho
  lê `FORECAST_RECEITAS_MODELO` do ambiente herdado e `sys.path` vem do pai, como no spawn.
- [ ] **Step 4: Run** the file and then the whole suite. Expected: PASS.
- [ ] **Step 5: Commit** — «Recipes: run each recipe in its own child process».

---

### Task 7: API HTTP — `routes.py`

**Files:**
- Create: `backend/app/recipes/routes.py`
- Modify: `backend/app/main.py` (`app.include_router(recipes_router)` junto às outras rotas)
- Test: `backend/tests/test_recipes_routes.py` (`fastapi.testclient.TestClient(main.app)`)

**Interfaces:**
- Consumes: `store.*`, `data.Ctx.from_request`, `runner.*`.
- Produces (prefixo `/api/recipes`):
  - **`GET ""`** → `[{id, nome, descricao, dados, params: [{nome, valor, opcoes}], avisos}]`.
    Chama `ensure_folder()` antes, e acrescenta `pasta` no cabeçalho `X-Receitas-Pasta`.
  - **`POST /run`**
    - Corpo JSON: `{id, fonte, modelo, run?, passo?, evento?, instante?, ponto?, linha?, regiao?, p}`.
      O servidor junta `p["_dados"]` a partir do cabeçalho.
    - Respostas:
      - `{job}`;
      - 400 com a mensagem do `ReceitaErro` de `from_request`;
      - 404 se a receita não existir;
      - 409 `{"detail": "Já está a correr uma receita."}` se der `Busy`.
  - **`GET /job/{job}`** → `job_status`; 404 se o id for desconhecido.
  - **`POST /job/{job}/stop`** → `{ok}`.
  - **`GET /job/{job}/fig/{n}.png?dpi=150|300`** e **`GET /job/{job}/fig/{n}.pdf`** →
    `FileResponse`.
  - **`POST /{id}/open`**, **`POST /{id}/duplicate`** (→ `{id}`), **`POST /folder/open`**,
    **`POST /restore`** (→ `{copiados}`).
  - **Ids:** o `id` vem na rota URL-encoded e o FastAPI descodifica-o. Os acentos e os
    espaços têm de funcionar.

- [ ] **Step 1: Write the failing tests:**

```python
def test_list_creates_folder_and_examples(client, recipes_tmp): ...
def test_run_and_poll_and_fig(client, recipes_tmp, fake_env):
    j = client.post("/api/recipes/run", json=REQ).json()["job"]
    st = poll(client, j); assert st["estado"] == "terminado"
    assert client.get(f"/api/recipes/job/{j}/fig/1.png").content[:4] == b"\x89PNG"
    assert client.get(f"/api/recipes/job/{j}/fig/1.png?dpi=300").status_code == 200
def test_run_case_point_outside_region(client, ...):
    r = client.post("/api/recipes/run", json=CASE_OUTSIDE); assert r.status_code == 400
    assert "fora da região do evento" in r.json()["detail"]
def test_run_busy_409(client, ...): ...
def test_routes_accented_id(client, ...):   # "Análise θ (cópia)"
    assert client.post(f"/api/recipes/{quote('Análise θ')}/duplicate").json()["id"] == "Análise θ (cópia)"
def test_unknown_recipe_404(client, ...): ...
```

  `open` e `folder/open` testam-se com `subprocess.Popen` em monkeypatch, verificando que é
  chamado com `editor_command(...)`.
- [ ] **Step 2: Run** `tests/test_recipes_routes.py`. Expected: FAIL (404 nas rotas).
- [ ] **Step 3: Implement** `routes.py` e o `include_router` em `main.py`.
- [ ] **Step 4: Run** the file and the whole suite. Expected: PASS.
- [ ] **Step 5: Commit** — «Recipes: HTTP API».

---

### Task 8: separador «Receitas» no front-end

**Files:**
- Create: `frontend/recipes.js`, `tests/frontend/recipes.test.mjs`
- Modify:
  - `frontend/index.html`: botão `data-tab="recipes"` entre «Casos» e «Avisos»; `<aside id="side-recipes">`; painel `#rc-panel` irmão de `#al-panel`;
  - `frontend/app.js` (`setTab`): `recipes` na lista de `side-*`, esconde `#canvas`, `#model-bar` e `#timeline`, mostra `#rc-panel`, e `await showRecipes()`;
  - `frontend/style.css`.

**Interfaces:**
- Consumes:
  - rotas da Task 7;
  - `saveBlob` de `frontend/scene3d/save.js`;
  - `LINES` de `xsect.js`;
  - a lista `PLACES` de `app.js`, que passa a ser exportada;
  - `/api/models`, `/api/models/{m}/runs`, `/api/models/{m}/runs/{r}/steps`, `/api/regions`,
    `/api/events`.
- Produces: `recipes.js` exporta funções puras testáveis e `showRecipes()`:
  - `buildRequest(info, form) -> object`: o corpo do `POST /run` a partir do estado do
    formulário; `p` leva os tipos do cabeçalho, com números como `Number`;
  - `paramWidget(param) -> {tag: "select" | "input", options?: string[], value: string}`;
  - `locationKind(info) -> "ponto" | "linha" | "regiao" | "nenhum"`;
  - `errorView(err) -> {title, lines: string[], hint?, details?}`.
- **Painel lateral (`#side-recipes`):**
  - lista das receitas (nome e descrição; aviso ⚠ se houver `avisos`);
  - os botões «Abrir pasta», «Restaurar exemplos» e «Atualizar lista».
- **Painel `#rc-panel`:**
  - título, descrição e avisos do cabeçalho;
  - Fonte: Previsão (modelo, corrida, passada) ou Caso (evento, modelo do evento, instante
    3-horário entre o início e o fim do evento);
  - seletor de localização conforme `Dados:`:
    - ponto: `PLACES` mais latitude e longitude;
    - linha: `LINES` mais A e B em latitude e longitude;
    - região: `/api/regions`; num caso, fixa na região do evento e desativada;
  - parâmetros;
  - os botões «Correr», «Parar», «Abrir no editor», «Duplicar» e «Guardar figura».
    «Guardar figura» pede PNG ou PDF e usa `saveBlob(blob, "<receita>_<n>.<ext>")`;
  - área de figuras;
  - `<pre>` «Saída»;
  - caixa de erro: título, linha de código com `^` na coluna, dica e `<details>` «Ver
    detalhes».
- **Estado do trabalho:** polling de `/job/{job}` a cada 1 s enquanto `estado == "a correr"`,
  com a `fase` mostrada no botão.
- **409:** `confirm("Já está a correr uma receita. Parar e correr esta?")` → `POST stop`
  → novo `POST run`.

- [ ] **Step 1: Write the failing JS tests** (`tests/frontend/recipes.test.mjs`):

```js
test("buildRequest previsão + ponto + params tipados", () => {
  const info = { id: "skewt", dados: "ponto", params: [{ nome: "topo", valor: 100, opcoes: null },
    { nome: "parcela", valor: "ML", opcoes: ["SB", "ML", "MU"] }] };
  const req = buildRequest(info, { fonte: "previsao", modelo: "gfs", run: "2026113000", passo: "24",
    ponto: { lat: "38.72", lon: "-9.14", nome: "Lisboa" }, p: { topo: "150", parcela: "MU" } });
  assert.deepEqual(req, { id: "skewt", fonte: "previsao", modelo: "gfs", run: "2026113000", passo: 24,
    ponto: { lat: 38.72, lon: -9.14, nome: "Lisboa" }, p: { topo: 150, parcela: "MU" } });
});
test("buildRequest caso usa evento e instante, sem run/passo", () => { ... });
test("paramWidget: opções → select; sem opções → input", () => { ... });
test("errorView com linha, coluna e dica", () => { ... });
```

- [ ] **Step 2: Run** `node --test tests/frontend/recipes.test.mjs`. Expected: FAIL
  (o módulo não existe).
- [ ] **Step 3: Implement** `recipes.js` + `index.html` + `app.js` + `style.css`. As funções
  puras não tocam no DOM. O `recipes.js` não importa `app.js`; a lista `PLACES` passa para
  `frontend/places.js`, que `app.js` também importa.
- [ ] **Step 4: Run** `node --test tests/frontend/*.test.mjs`. Expected: PASS.
- [ ] **Step 5: Verificar no navegador:**
  - `preview_start` com `forecast-dev` (porta 8601), em
    `FORECAST_RECEITAS=<pasta temporária>` com uma receita mínima;
  - abrir «Receitas», correr com GFS e Lisboa, e confirmar que a figura e a saída aparecem;
  - provocar um erro e ver a caixa de erro;
  - `read_console_messages` sem erros;
  - tirar uma captura para o relatório.
- [ ] **Step 6: Commit** — «Recipes: the Receitas tab».

---

### Task 9: seis receitas iniciais e o guia

**Files:**
- Create em `receitas/`:
  - `Skew-T avançado.py`;
  - `Mapa de quatro painéis.py`;
  - `Corte vertical θ, vento e humidade.py`;
  - `Análise isentrópica.py`;
  - `Q-vectors e forçamento.py`;
  - `Meteograma MetPy.py`;
  - `_LEIA-ME.txt` (o prefixo `_` tira-o da lista e é copiado com os exemplos).
- Remove: `receitas/.keep`
- Test: `backend/tests/test_recipes_examples.py`

**Interfaces:**
- Consumes: o módulo `receita` (Task 5) e o runner (Task 6).
- **Cabeçalhos (exatos):**
  - **Skew-T avançado**
    - `Dados: ponto`;
    - `Parâmetro: observada = não (não, sim)`;
    - `Parâmetro: parcela = ML (SB, ML, MU)`.
    - Origem: `~/Metpy/Advanced_Sounding_local.py` e `Hodograph_Inset.py`.
    - Conteúdo: LCL/LFC/EL, CAPE/CIN sombreados e hodógrafa embutida.
  - **Mapa de quatro painéis**
    - `Dados: região`.
    - Origem: `examples_python/Four_Panel_Map.py`.
    - Painéis: jato a 300 hPa; vorticidade absoluta e altura a 500 hPa; temperatura e vento a
      850 hPa; pressão ao nível do mar e espessura 1000–500.
  - **Corte vertical θ, vento e humidade**
    - `Dados: linha`.
    - Origem: `examples_python/cross_section.py`.
    - Usa `cross_section(ds, receita.linha_inicio, receita.linha_fim)` explicitamente, como
      no original.
  - **Análise isentrópica**
    - `Dados: região`;
    - `Parâmetro: theta = 300`.
    - Origem: `examples_python/isentropic_example.py`.
  - **Q-vectors e forçamento**
    - `Dados: região`;
    - `Parâmetro: nivel = 700 (850, 700, 500)`.
    - Origem: `examples_python/calculations/QVector.py`.
  - **Meteograma MetPy**
    - `Dados: ponto`;
    - `Parâmetro: horas = 120`.
    - Origem: `examples_python/meteogram_metpy.py`.
- **Em todas:**
  - comentários em português nos passos principais;
  - `receita.subtitulo()` e `receita.contexto.fonte_dados` na figura;
  - nenhuma chamada a `get_test_data` ou a siphon.
- **`_LEIA-ME.txt`:**
  - o formato do cabeçalho;
  - a tabela das funções `receita.*`: o que devolvem, as colunas e as unidades;
  - os nomes curtos das variáveis;
  - «como adaptar um exemplo da galeria em três passos»;
  - a regra da fonte Caso (só o arquivo).

- [ ] **Step 1: Write the failing test** — parametrizado sobre os seis ficheiros:

```python
@pytest.mark.parametrize("name", EXAMPLES)
def test_example_runs(name, recipes_tmp, fake_env):
    info = parse_header((EX / name).read_text(), Path(name).stem)
    st = wait(runner.start_job(EX / name, ctx_for(info), timeout=120))
    assert st["estado"] == "terminado", st["erro"]
    assert st["figuras"] >= 1

def test_examples_never_use_network_helpers():
    for f in EX.glob("*.py"):
        s = f.read_text(); assert "get_test_data" not in s and "siphon" not in s
```

  Aqui, `ctx_for` escolhe ponto Lisboa, linha «Lisboa → Madrid» ou região `iberia`, conforme
  `dados`. A sondagem observada fica de fora do teste, porque precisa de rede.
- [ ] **Step 2: Run** `tests/test_recipes_examples.py`. Expected: FAIL (os ficheiros não
  existem).
- [ ] **Step 3: Implement** as seis receitas e o guia. Correr cada uma também com dados reais
  (GFS no servidor de desenvolvimento, Lisboa / iberia / «Lisboa → Madrid»), ver cada figura
  e corrigir o que estiver feio ou errado.
- [ ] **Step 4: Run** the test file. Expected: 7 passed.
- [ ] **Step 5: Commit** — «Recipes: six starter recipes and the guide».

---

### Task 10: empacotamento e teste de fumo

**Files:**
- Modify:
  - `backend/forecast.spec`;
  - `.github/workflows/build-desktop.yml` (passo de teste de fumo);
  - `docs/LEIA-ME.txt` (secção nova, sem número de versão; o número entra no release).
- Create:
  - `backend/tools/recipe_imports.py`;
  - `backend/tests/data/recipe_imports.txt`;
  - `backend/tests/test_recipe_imports_list.py`.

**Interfaces:**
- **`recipe_imports.py <pasta>`:**
  - percorre os `.py` com `ast`;
  - escreve os módulos de topo importados, ordenados, um por linha;
  - exclui `siphon`, `IPython`, `ipywidgets`, `cdsapi`, `pooch`, `boto3` e os módulos locais
    da própria pasta.

  A lista gerada a partir de `~/Metpy` fica em `tests/data/recipe_imports.txt`. Só contém
  nomes de módulos.
- **`forecast.spec`:**
  - `datas += [("../receitas", "receitas")]`;
  - `add_all` sobre `matplotlib`, `xarray`, `pandas` e `scipy`;
  - `hiddenimports` com os módulos da biblioteca-padrão de `recipe_imports.txt` que o
    PyInstaller não apanhe;
  - `hiddenimports` com `mpl_toolkits.axes_grid1.inset_locator`.
- **Teste de fumo no workflow:**
  1. cria uma pasta temporária com a receita `_importa_tudo.py`, que importa cada módulo de
     `recipe_imports.txt` e desenha `plt.plot([0])`;
  2. copia os seis exemplos para a mesma pasta;
  3. arranca a aplicação com `FORECAST_RECEITAS=<pasta>`;
  4. pede `POST /api/recipes/run` para `_importa_tudo` e para cada exemplo, com ECMWF na
     corrida mais recente, passo 24, ponto Lisboa, linha Lisboa→Madrid e região `iberia`;
  5. exige estado «terminado» e pelo menos 1 figura.

  O `_` esconde a receita da lista, mas `run` aceita-a pelo id.

- [ ] **Step 1: Write the failing test** `test_recipe_imports_list.py`. Corre
  `recipe_imports.py` sobre uma pasta temporária com `import numpy as np`,
  `from metpy.plots import SkewT`, `import siphon` e `import helpers` (existe `helpers.py`
  na pasta). Espera `["metpy", "numpy"]`.
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Implement** `recipe_imports.py`, gera `recipe_imports.txt` a partir de
  `~/Metpy` e altera `forecast.spec` e o workflow.
- [ ] **Step 4: Construir localmente:**
  `cd backend && ../.venv/bin/python -m PyInstaller forecast.spec --noconfirm --clean`.
  - Registar `du -sh "dist/Forecast Workstation.app"` antes e depois. Antes: a 1.8.0 tem
    255 MB instalada.
  - Correr localmente os comandos do teste de fumo contra a aplicação construída.
  - Expected: o import de todos os módulos e as seis receitas dão «terminado».
- [ ] **Step 5: Commit** — «Recipes: bundle the starter recipes and the packages recipes use; smoke test».

  O tamanho antes e depois entra na mensagem.
