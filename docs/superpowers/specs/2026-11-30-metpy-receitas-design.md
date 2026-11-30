# MetPy — frente 2: Receitas — desenho

Data: 2026-11-30 · Estado: proposta para aprovação · Segunda das três frentes de integração do
MetPy (1 dinâmica, feita na v1.8.0 · 2 receitas · 3 observações à superfície)

## Intenção

O utilizador é professor e trabalha há anos com o **MetPy** em ficheiros soltos: exemplos da
galeria e dos vídeos «MetPy Mondays», adaptados por ele (`~/Metpy`, com 67 `.py` — os da galeria em `~/Metpy/examples_python/` —, e
outras pastas). Quase todos leem dados de teste do MetPy (`get_test_data`) ou de servidores remotos
(siphon, Wyoming, THREDDS). Quer **correr esses scripts dentro da Forecast Workstation, com os
dados que a aplicação já tem**, para duas coisas: **preparar aulas** e **analisar casos**.

A regra que daqui sai: **a receita recebe os dados da aplicação, já carregados**, e trata só do
cálculo e da figura. Uma receita nunca depende de um servidor externo a meio de uma aula.

## Decisões do utilizador

- **As duas maneiras de trabalhar, no mesmo ficheiro.** O professor pode usar uma receita
  **sem tocar em código**: escolhe os valores num formulário e carrega em «Correr». Também
  pode **editar o Python**: abre a receita no editor, duplica-a ou traz um exemplo novo de um
  vídeo e troca a leitura dos dados por uma linha.
- **Um primeiro conjunto já convertido** dos exemplos dele (cerca de seis), para começar.
- Aprovou a descrição apresentada na conversa:
  - receita = ficheiro `.py` numa pasta sua, com um cabeçalho que declara nome, descrição e
    parâmetros;
  - a aplicação mostra o formulário a partir do cabeçalho;
  - há botões «Correr», «Abrir no editor» e «Duplicar»;
  - quatro tipos de dados: campos numa região, sondagem num ponto, corte entre dois pontos e
    série temporal num ponto;
  - os dados vêm da **previsão atual** ou de um **evento/caso arquivado**;
  - os erros aparecem de forma legível.

## Estado atual (o que já existe e se reaproveita)

- **Acesso aos dados.** `Model.fetch(run, step, keys, domain)` (`app/models/base.py`) já lê
  primeiro o arquivo de eventos e só depois os servidores. `list_runs`/`list_steps` incluem as
  corridas arquivadas. Por isso, uma previsão arquivada chega-se pelo mesmo caminho que uma
  previsão atual.
- **Sondagem do modelo:** `sounding.profile.get_profile(model, run, step, lat, lon)`.
- **Sondagem observada** (arquivo do evento → Wyoming → IGRA): `obs.get_obs(sid, t)`,
  `obs.nearest_station(lat, lon)` e `obs.obs_as_sounding`.
- **Corte:** `xsection.fetch_grids(model, run, step, dom)` e `xsection.line_domain`.
- **Série num ponto:** `series.point_series(...)`. Para os casos há a cadeia de análises
  `cases.point_chain(model, ev, lat, lon)`.
- **Análise de um caso num instante t:** `main._xs_run_step(model, t)` devolve
  `(run, step)`, isto é, o passo 0 da corrida em t ou uma análise intermédia. Vive em
  `main.py`, que ao ser importado cria a aplicação FastAPI e o pool. O processo da receita
  não pode importar `main`, por isso a função (com `_xs_upper_ok`) passa para um módulo
  auxiliar, e `main` passa a importá-la de lá.
- **O que o arquivo de um evento guarda:**
  - só a região do evento;
  - nos passos diferentes de 0, só os níveis principais (1000–250 hPa);
  - nos passos horários 1–6, só msl, tp, gust, u10, v10 e t2m.

  Quando falta um campo, `archive.load_field` devolve `None` e `Model.fetch` vai
  descarregá-lo aos servidores sem avisar.
- **Regiões:** `REGIONS` (`app/regions.py`). **Eventos:** `archive.load_events()` e
  `get_event()`.
- **Processos separados.** O pool de renderização usa `spawn`. `desktop.py` já chama
  `multiprocessing.freeze_support()`, por isso um processo filho funciona dentro da
  aplicação empacotada.
- **No pacote PyInstaller** já estão metpy 1.7.1, xarray, pandas, pint, cartopy, scipy e
  matplotlib. **O siphon não está incluído.**
- **Gravação:** `savefile` / `/api/export/save` abre a janela «Guardar» nativa na aplicação
  desktop.
- **Separadores da interface:** Mapas, Sondagens, Meteogramas, Comparar, Calor/Frio,
  Satélite/Radar, Eventos, Casos, Avisos.

## Objetivos

1. Um separador **Receitas** que lista as receitas da pasta, mostra o formulário de cada uma,
   corre-a e apresenta as figuras e o texto que ela imprime.
2. Uma biblioteca pequena, `receita`, que entrega os dados da aplicação em formatos
   MetPy-friendly:
   - `xarray.Dataset` com unidades, para campos e cortes;
   - `pandas.DataFrame` com unidades, para sondagens e séries.

   O objetivo é que um exemplo da galeria se adapte trocando apenas a leitura dos dados.
3. **Seis receitas iniciais** convertidas dos exemplos do utilizador e da galeria MetPy.
4. Erros legíveis: linha da receita, mensagem e, para os erros mais comuns, uma dica em
   português.
5. A receita corre noutro processo. Se rebentar ou ficar presa, a aplicação continua de pé, e
   o botão «Parar» mata-a.

## Não-objetivos

- **Não há editor de código dentro da aplicação.** A receita abre-se no editor que o sistema
  associa aos `.py`.
- **Não se corre noutro Python** (por exemplo, o Anaconda do utilizador). Ver «Abordagens».
- **Não se instalam pacotes novos:** as receitas usam o que vem no pacote.
- **Não há receitas interativas** (widgets ou animações). O resultado são figuras estáticas,
  uma ou mais.
- **Os notebooks `.ipynb` não se importam automaticamente.** O professor copia as células
  para um `.py`.
- **As observações à superfície** (METAR/SYNOP e station plots) ficam para a frente 3.

## Anti-objetivos (falhar mesmo que funcione)

- Uma receita que vai à internet buscar dados durante a aula. A biblioteca `receita` não
  oferece acesso a servidores próprios. A exceção é a radiossonda observada, que a aplicação
  já sabe obter e guardar.
- Uma receita errada que deita abaixo a aplicação ou a deixa presa.
- Atualizações da aplicação que apagam ou reescrevem receitas que o professor editou.
- Mensagens de erro em forma de traceback cru de 40 linhas sobre o interior da aplicação.

## Abordagens consideradas

1. **Python da própria aplicação, num processo filho (escolhida).** A receita corre com o
   MetPy, xarray e cartopy que já vêm no pacote. Os dados obtêm-se com o código da aplicação
   (mesma cache e mesmo arquivo).
   - A favor: funciona em qualquer Mac ou Windows onde a aplicação esteja instalada, incluindo
     os dos colegas; as versões são conhecidas e testadas; não há cópias de dados.
   - Contra: só há os pacotes incluídos; o siphon fica de fora, o que de qualquer modo vai
     contra a regra.
2. **Anaconda do utilizador (ambiente `metpy`).** A aplicação exportaria os dados para
   netCDF/CSV e lançaria um Python externo.
   - A favor: qualquer biblioteca que ele tenha instalado.
   - Contra: depende de um ambiente que só existe neste Mac; o `base` tem metpy 1.3.1, com API
     diferente; os ficheiros intermédios são lentos; não funciona nos computadores da escola.
3. **Correr no próprio processo do servidor.** É o mais rápido, mas uma receita com um ciclo
   infinito ou um erro de memória derruba a aplicação. Contraria o objetivo 5.

O utilizador deixou a escolha técnica a cargo do construtor. Escolhe-se a abordagem 1.

## Desenho

### Pasta das receitas

- **Local:** `~/Documents/Receitas Forecast/`. No Windows, usa-se a pasta Documentos
  conhecida do sistema (known folder `FOLDERID_Documents`, via `SHGetKnownFolderPath`). No
  disco chama-se `Documents` mesmo num Windows em português e está muitas vezes no
  OneDrive. Nunca se cria uma pasta literal `Documentos`. É uma pasta
  visível, que o professor encontra no Finder e pode pôr na Dropbox por ligação simbólica se
  quiser. A variável `FORECAST_RECEITAS` muda o local; serve para testes e desenvolvimento.
- **Exemplos.** As receitas iniciais vêm no pacote (`receitas/` na raiz do repo, incluída nos
  `datas` do `forecast.spec`). Na primeira abertura do separador são copiadas para a pasta.
- **Nunca se sobrescreve um ficheiro que já existe.** O botão «Restaurar exemplos» copia
  apenas os que faltam. Para recuperar o original de um exemplo editado, o professor apaga ou
  renomeia o seu e carrega no botão.

### Formato de uma receita

Um `.py` normal, que começa por um cabeçalho em comentários. A aplicação lê o cabeçalho
**sem executar o ficheiro**:

```python
# Receita: Skew-T avançado
# Descrição: Perfil vertical com parcela, CAPE/CIN e hodógrafa.
# Dados: ponto
# Parâmetro: parcela = ML (SB, ML, MU)
# Parâmetro: topo = 100

import matplotlib.pyplot as plt
from metpy.plots import SkewT
import receita

df = receita.sondagem()                 # sondagem do modelo no ponto escolhido
p = receita.p["parcela"]
...
```

- `Receita:` é o nome na lista. Se faltar, usa-se o nome do ficheiro.
- `Descrição:` é opcional e tem uma linha.
- `Dados:` é `ponto`, `linha`, `região` (também se aceita `regiao`) ou `nenhum`. Decide que
  seletor de localização aparece no formulário. Por omissão é `região`.
- `Parâmetro: nome = valor (op1, op2, …)`:
  - com lista de opções, o formulário mostra uma caixa de escolha;
  - sem lista, mostra um campo de texto;
  - o valor é inteiro, decimal ou texto, conforme o que estiver escrito;
  - pode haver zero ou mais parâmetros.
- Linhas de cabeçalho malformadas não impedem a receita de aparecer na lista. Aparece um aviso
  junto ao formulário.

### Formulário (comum a todas as receitas)

- **Fonte: Previsão**
  - modelo: GFS, ECMWF IFS, AIFS, ICON-EU, …;
  - corrida: atuais e arquivadas, como nos outros separadores;
  - passada.
- **Fonte: Caso**
  - evento arquivado;
  - modelo, entre os do evento;
  - instante de análise dentro do evento, mapeado para `(run, step)` com a mesma lógica de
    `_xs_run_step`.
- **Localização, conforme `Dados:`**
  - **ponto:** escolha de local pelo nome, como nas Sondagens, ou latitude/longitude;
  - **linha:** pontos A e B, como no seletor de linha dos cortes em Mapas e Casos
    (`xsect.js`);
  - **região:** a lista de `REGIONS`.
- **Parâmetros da receita**, a seguir aos campos comuns.
- **Botões:** «Correr», «Parar», «Abrir no editor», «Duplicar», «Guardar figura» (PNG ou
  PDF), «Abrir pasta» e «Restaurar exemplos».
- **Ao lado ou por baixo:**
  - as figuras, uma por baixo da outra;
  - um painel «Saída» com o que a receita imprimiu;
  - em caso de erro, o painel de erro.

### De onde vêm os dados

*Decisão do construtor, a confirmar.*

- **Fonte Previsão:** os dados vêm como em qualquer outro separador. Primeiro o arquivo e a
  cache em disco; se faltarem, descarregam-se dos servidores dos modelos. É o que a aplicação
  já faz nos Mapas e nas Sondagens.
  - A regra «a receita não vai à internet» refere-se ao **código da receita** (siphon,
    Wyoming, THREDDS), não à aplicação.
  - Para uma aula sem rede, usa-se a fonte Caso. Em alternativa, corre-se a receita uma vez
    antes da aula, para encher a cache.
- **Fonte Caso: só o arquivo.**
  - A biblioteca `receita` lê com um leitor próprio, que só usa `archive.load_field` e nunca
    `Model.fetch`.
  - O que não estiver arquivado dá `ReceitaErro`, com a lista do que existe. Por exemplo:
    «O evento guarda 1000–250 hPa neste instante; pediu 150 hPa».
  - O ponto e a linha ficam limitados à região do evento, como em `case_xsection_png`.
    Fora dela, o formulário avisa antes de correr.
  - Com `niveis=None`, usam-se os níveis arquivados nesse instante.
  - `sondagem()` usa os níveis arquivados.
  - Assim, um caso corre sempre igual, com ou sem rede, e nunca descarrega em silêncio dados
    de outra região.

### A biblioteca `receita`

Importa-se com `import receita` e só existe dentro do processo que corre a receita. O módulo
vive em `backend/app/recipes/api.py` e fica registado como `sys.modules["receita"]`.

- **`receita.p`** — dicionário com os valores dos parâmetros escolhidos no formulário.
- **`receita.contexto`** — objeto simples com:
  - `fonte` (`"previsao"` ou `"caso"`);
  - `modelo` (id e nome), `run`, `passo` e `valido` (datetime UTC);
  - `evento` (nome, ou `None`);
  - `ponto` (lat, lon, nome), `linha` (A e B, cada um com lat, lon e nome) e `regiao`
    (id, nome e caixa lon0/lon1/lat0/lat1);
  - `fonte_dados` (atribuição para pôr na figura).
- **`receita.subtitulo()`** — a linha-padrão da aplicação, por exemplo
  «GFS 0.25° · Run 30/11 00 UTC · Válido 01/12 00 UTC (+24 h)» ou, num caso,
  «ECMWF IFS · evento «Kristin» · Análise 28/01 12 UTC».
- **`receita.campos(variaveis, niveis=None)`** → `xarray.Dataset`:
  - **Domínio:** a região escolhida (`Dados: região`), a caixa em torno da linha com
    `line_domain` (`Dados: linha`) ou uma caixa de cerca de 10° em torno do ponto
    (`Dados: ponto`).
  - **`variaveis`:** nomes curtos da aplicação, por exemplo `["gh", "t", "u", "v", "r"]` ou
    `["msl", "t2m"]`.
  - **`niveis`:** em hPa. Se for `None`, usam-se todos os do modelo para variáveis em
    altitude.
  - **Coordenadas:**
    - `isobaric` em hPa, com `units="hPa"`, só se houver variáveis em altitude;
    - `latitude` e `longitude`, crescentes;
    - `time`, escalar, com o instante de validade.
  - **Variáveis em altitude** têm dimensões `(isobaric, latitude, longitude)`; as de
    superfície, `(latitude, longitude)`.
  - **Atributos de cada variável:** `units` (compatível com pint), `long_name` e
    `standard_name` CF quando exista.
  - **CRS:** já aplicado com `ds.metpy.assign_crs(...)` (lat/lon), para que
    `metpy.calc` funcione sem passos extra.
  - **Humidade:** se pedir `q` e o modelo só tiver `r` (ICON-EU, ERA5), ou o contrário,
    calcula-se a que falta, como na frente 1.
  - **Variável que não existe** no modelo ou no nível: `ReceitaErro` com a mensagem da
    aplicação (`FieldUnavailable`).
- **`receita.corte(variaveis, pontos=100)`** → o `Dataset` de `campos` interpolado ao longo
  da linha com `metpy.interpolate.cross_section`. Tem a dimensão `index` e as coordenadas
  latitude/longitude do percurso.

  Para quem quer o passo explícito, como em `cross_section.py`, ficam disponíveis
  `receita.linha_inicio` e `receita.linha_fim`, tuplos (lat, lon).
- **`receita.sondagem(observada=False)`** → `pandas.DataFrame`, uma linha por nível, de baixo
  para cima:
  - **Colunas:** `pressure` (hPa), `height` (m), `temperature` (°C), `dewpoint` (°C),
    `direction` (°), `speed` (kt), `u_wind` e `v_wind` (kt).
  - **Unidades:** `df.units` com estas unidades, para que
    `metpy.units.pandas_dataframe_to_unit_arrays(df)` funcione como nos exemplos do
    Wyoming.
  - **Origem:** com `observada=False`, `get_profile` no ponto. Com `observada=True`, a
    radiossonda da estação mais próxima, até 150 km, no instante de validade, via
    `obs.get_obs`.
  - **Sem radiossonda a menos de 150 km:** `ReceitaErro`.
- **`receita.serie(variaveis=None, horas=120)`** → `pandas.DataFrame` indexado pelo instante
  de validade (UTC), com as colunas de `point_series` e `df.units`.
  - **Na fonte Previsão:** a corrida escolhida, desde o passo 0.
  - **Na fonte Caso:** um leitor novo da cadeia de análises arquivadas (os instantes de
    `cases.analysis_times`). Devolve **as mesmas colunas e unidades que na fonte Previsão**,
    na resolução temporal que o arquivo tiver; o que faltar num instante fica NaN, por
    exemplo d2m nos passos horários. `horas` é ignorado.
  - `cases.point_chain` não serve. Devolve outras colunas, já convertidas, e não tem ponto de
    orvalho nem direção do vento. Fica como está, porque é o separador Casos que a usa.
- **`receita.ReceitaErro`** — exceção com mensagem em português. O painel de erro mostra só a
  mensagem, sem traceback.

### Execução

- **Processo próprio.** Cada «Correr» cria um processo próprio
  (`multiprocessing.get_context("spawn")`), fora do pool de renderização, para poder ser
  morto sem estragar o pool. No filho:
  1. regista o módulo `receita` com o contexto;
  2. força o backend `Agg` do matplotlib, para que `plt.show()` não faça nada;
  3. muda a pasta de trabalho para a pasta das receitas;
  4. executa o ficheiro com `runpy.run_path(..., run_name="__main__")`;
  5. captura `stdout` e `stderr`.
- **Obtenção dos dados no filho.** Os dados são obtidos no próprio filho, com
  `asyncio.run(model.fetch(...))` e funções equivalentes. A cache GRIB e o arquivo estão em
  disco e são partilhados com o servidor.
- **Resultado.** No fim, cada figura aberta (`plt.get_fignums()`) é gravada em PNG a 150 dpi.
  Devolvem-se as PNG, o texto impresso e, se houver, o erro.
- **«Guardar figura».** Volta a pedir a figura em PDF ou PNG a 300 dpi. Para isso, o filho
  guarda também as figuras em PDF numa pasta temporária do trabalho, e assim não é preciso
  correr de novo.
- **Limite de tempo:** 5 minutos por omissão, porque um primeiro acesso pode descarregar
  GRIB.
  - «Parar» mata o processo.
  - O estado («a obter dados…», «a correr…») aparece no formulário, alimentado por
    `/api/progress` ou por um endpoint próprio de estado do trabalho.
- **Uma receita de cada vez.** Carregar outra vez em «Correr» enquanto uma corre pergunta
  se deve parar a anterior.

### Erros legíveis

- **Erro de sintaxe:** «Erro de sintaxe na linha N», a linha e um sinal na coluna.
- **Exceção durante a execução:** mostra-se a **última linha da receita** que aparece no
  traceback (número e texto), o tipo e a mensagem. As linhas da aplicação e das bibliotecas
  ficam escondidas atrás de «Ver detalhes».
- **Dicas para os casos previsíveis:**
  - `ModuleNotFoundError: siphon` (ou outro pacote): «A aplicação não inclui o pacote X. Use
    `receita.campos()` ou `receita.sondagem()` em vez de ir buscar dados à internet.»
  - `get_test_data`: «Os dados de teste do MetPy não vêm na aplicação; troque esta linha por
    `receita.…`.»
  - `KeyError` numa variável de `Dataset`: lista as variáveis disponíveis.
  - Erros de unidades do pint: lembra `units` / `.metpy.quantify()`.
- **A receita terminou sem nenhuma figura:** é um aviso, não um erro. A saída de texto é
  mostrada.

### Interface — API

- `GET /api/recipes` → lista: id (nome do ficheiro), nome, descrição, dados, parâmetros e
  avisos do cabeçalho. Na primeira chamada, se a pasta não existir, cria-a e copia os
  exemplos.
- `POST /api/recipes/run` → inicia um trabalho (`{id, fonte, modelo, run, passo | evento,
  instante, ponto | linha | regiao, p}`) e devolve o `job`.
- `GET /api/recipes/job/{job}` → estado, figuras (URLs PNG), saída e erro.
- `POST /api/recipes/job/{job}/stop`.
- `GET /api/recipes/job/{job}/fig/{n}.png|.pdf`.
- `POST /api/recipes/{id}/open` → abre num **editor de código**, nunca por associação de
  ficheiro. No macOS, `open x.py` pode abrir o Python Launcher, que *corre* o ficheiro
  noutro Python. A ordem é:
  1. o editor definido na variável `FORECAST_EDITOR`;
  2. o Visual Studio Code, se estiver instalado (`open -a "Visual Studio Code"`; `code` no
     Windows); neste Mac está instalado;
  3. senão, o editor de texto do sistema (`open -t` no macOS, `notepad` no Windows).
- `POST /api/recipes/{id}/duplicate` → copia para «<nome> (cópia).py» e acrescenta
  « (cópia)» à linha `Receita:`.
- `POST /api/recipes/folder/open` e `POST /api/recipes/restore`.

### Receitas iniciais (seis)

Convertidas dos ficheiros do utilizador em `~/Metpy` e da galeria MetPy. Cada uma tem
comentários em português nos passos principais, porque são também material de aula.

1. **Skew-T avançado**
   - Origem: `Advanced_Sounding_local.py` e `Hodograph_Inset.py`.
   - Dados: ponto.
   - Parâmetros: `observada = não (sim, não)` e `parcela`.
   - Conteúdo: perfil, parcela, LCL/LFC/EL, CAPE/CIN sombreados e hodógrafa embutida.
2. **Mapa de quatro painéis**
   - Origem: `Four_Panel_Map.py`.
   - Dados: região.
   - Painéis: jato a 300 hPa, vorticidade e altura a 500 hPa, temperatura e vento a 850 hPa,
     pressão ao nível do mar e espessura.
3. **Corte vertical θ, vento e humidade**
   - Origem: `cross_section.py`.
   - Dados: linha.
   - Conteúdo: θ, HR, vento paralelo/perpendicular e barbelas.
4. **Análise isentrópica**
   - Origem: `isentropic_example.py`.
   - Dados: região.
   - Parâmetro: `theta = 300` (K).
   - Conteúdo: pressão, vento e humidade na superfície θ.
5. **Q-vectors e forçamento**
   - Origem: `calculations/QVector.py`.
   - Dados: região.
   - Parâmetro: `nivel = 700 (850, 700, 500)`.
6. **Meteograma MetPy**
   - Origem: `meteogram_metpy.py`.
   - Dados: ponto.
   - Conteúdo: série de temperatura, ponto de orvalho, pressão e vento.

### Empacotamento

*Decisão do construtor, a confirmar.*

O professor vai trazer exemplos novos sozinho, por isso a promessa é: **qualquer exemplo da
galeria MetPy que só use pacotes incluídos funciona**, e não apenas as seis receitas
iniciais.

- **`forecast.spec`:**
  - `datas` passa a incluir a pasta `receitas/`;
  - recolha completa (`collect_all` ou `collect_submodules`) de `matplotlib`, `xarray`,
    `pandas` e `scipy`, além dos pacotes que já são recolhidos;
  - nos módulos da biblioteca-padrão que os exemplos usam (`runpy`, `csv`, `glob`,
    `datetime`, `io`, `urllib`, `textwrap`, …), o construtor confirma quais faltam e
    acrescenta-os.
- **Custo:** o pacote cresce. O construtor mede o tamanho antes e depois, e o valor fica no
  relatório.
- **Teste de fumo na aplicação empacotada:**
  - correr as seis receitas iniciais;
  - importar, dentro da aplicação, cada módulo que os 67 `.py` de `~/Metpy` importam, exceto
    o siphon e outros que não estão incluídos de propósito. A lista sai de uma análise dos
    `import`, e o teste não corre esses ficheiros.

### Testes

- **Cabeçalho:** casos completos, sem cabeçalho, linha malformada, parâmetros com e sem
  opções, e tipos inferidos.
- **`receita.campos`, `sondagem`, `serie` e `corte`** sobre um modelo sintético novo. O
  `fake_model` de `backend/tests/test_products_dynamics.py` é só um `SimpleNamespace`: não
  tem `fetch`, `list_runs`/`list_steps` nem `covers`, e o `synth` não varia no tempo. O novo
  modelo implementa esses métodos, aproveitando `synth`, a que se acrescenta uma dependência
  do passo, e o padrão de `async_model` de `test_vectors_presets.py`. Para a fonte Caso,
  usa-se um arquivo temporário (`FORECAST_ARCHIVE`). Verifica-se:
  - formas, coordenadas e unidades;
  - que `pandas_dataframe_to_unit_arrays` funciona;
  - que `metpy.calc` corre sobre o `Dataset` sem erros de CRS ou unidades;
  - a derivação de `q` a partir de `r`.
- **Execução num processo filho com uma receita mínima:** produz 1 PNG e a saída de texto.
- **Erros:**
  - sintaxe → número de linha;
  - exceção → linha da receita;
  - `import siphon` → dica;
  - ciclo infinito com limite curto → morto e estado «parado».
- **Cada uma das seis receitas iniciais** corre em modo de teste e produz pelo menos uma
  figura.
  - Por omissão, os dados vêm do modelo sintético.
  - Uma variável de ambiente, por exemplo `FORECAST_RECEITAS_TESTE`, liga a biblioteca
    `receita` aos dados sintéticos; o nome fica ao critério do construtor.
- **A cópia de exemplos não sobrescreve ficheiros existentes.**
- **Fonte Caso:**
  - um pedido fora do arquivo dá `ReceitaErro` e não descarrega nada; o teste falha se
    `Model.fetch` for chamado;
  - `serie()` devolve as mesmas colunas nas duas fontes.

## Deixado ao construtor

- Disposição exata do separador (lista à esquerda ou em cima) e estilos, seguindo os
  separadores existentes.
- Como o estado do trabalho chega ao formulário (polling do `job` ou `/api/progress`).
- Tamanho exato da caixa em torno do ponto, número de pontos do corte e dpi, dentro do que
  está acima.
- Mapeamento exato dos nomes curtos para `standard_name` CF.
- Texto das dicas de erro, além das quatro listadas.
- Nome da variável de ambiente de teste.
