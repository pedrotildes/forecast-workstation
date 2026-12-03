# Avisos como fonte da isoline.earth — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O serviço de avisos passa a preparar propostas de publicação para a isoline.earth, uma por situação meteorológica. Entrega-as à caixa do publicador, renova-as e retira-as quando a previsão muda. Os dois erros de texto do Telegram ficam corrigidos.

**Architecture:** Novo subpacote `backend/app/alerts/social/`, todo com funções puras exceto `motor.py`. É chamado no fim de cada `cycle()` numa tarefa à parte, sobre uma cópia do estado. A ligação ao publicador faz-se só pelo `isoline_caixa.py`, cópia de `publicador/caixa.py`: escreve na caixa e lê `publicadas.json`.

**Tech Stack:** Python 3.12 (`~/Projetos/Forecast/.venv`), pytest, matplotlib (figuras existentes), o formato de proposta v1 do publicador.

**Spec:** `~/Projetos/Forecast/docs/superpowers/specs/2026-12-03-publicacao-isoline-design.md`. Ler também o desenho do publicador, `~/Projetos/Isoline/docs/superpowers/specs/2026-12-03-publicador-design.md`, com o contrato da proposta.

**Pré-requisito:** o plano do publicador (`~/Projetos/Isoline/docs/superpowers/plans/2026-12-03-publicador.md`) tem de estar feito até à Task 3, para o `caixa.py` e o formato de `publicadas.json` existirem.

## Global Constraints

- **Os alertas do Telegram nunca esperam nem falham por causa da parte social.** Todo o código
  social corre em `try/except`, numa tarefa à parte, e só escreve no registo do serviço.
- **Ligar a parte social:** só funciona com `config.json` → `"social": {"ativo": true}` e com a
  caixa existente. A caixa é, por omissão, `~/Library/Application Support/Isoline/caixa`. Fora
  disso, a Forecast comporta-se exatamente como hoje.
- **Formato da proposta:**
  - `versao: 1`, `origem: "forecast-avisos"` e `categoria: "previsao"`;
  - a série é `situacao-<AAAAMMDD do primeiro dia>`, com o sufixo `-2`, `-3`… quando o nome já
    existe.
- **Texto público:**
  - no máximo 2200 caracteres e 30 hashtags;
  - nunca «aviso» nem «alerta» sem «IPMA» na mesma frase, tirando o fecho;
  - percentagens como `64 %`, com espaço;
  - vírgula decimal;
  - termina com o fecho exato «Esta é uma previsão da isoline.earth e não substitui os avisos
    oficiais. Acompanhe os avisos do IPMA em ipma.pt.» e, a seguir, as hashtags.
- **Alt de cada imagem:** no máximo 300 caracteres, com os mesmos números do texto.
- **Limiares:**
  - uma mudança que pede **nova proposta** é de 15 pontos na área principal, ou uma mudança de
    nível, de áreas confirmadas, de dias ou de fenómenos;
  - uma mudança que pede **renovação** é de 5 pontos, ou uma mudança de área principal ou da
    frase do IPMA.
- **Validade:**
  - `valida_ate` é o mais cedo entre `agora + 14 h` e o fim do último dia da situação em
    `Europe/Lisbon`;
  - no cancelamento e na verificação é `agora + 48 h`.
- **Os avisos do IPMA nunca se reencaminham como publicação.**

## Review Focus

1. **Serviço reiniciado a meio de uma situação.** `social_entregues.json` persiste. Correr
   `passo` duas vezes com o mesmo estado dá **uma** entrega. Teste na Task 6.
2. **Caixa inexistente**, porque o publicador não está instalado. Não há entregas, e o registo
   diz-o uma vez por processo, não a cada ciclo. Teste na Task 6.
3. **Situação só na Madeira ou nos Açores.** As áreas no texto e as hashtags usam a forma pública
   («na costa norte da Madeira»). O mapa é o da região certa. Teste na Task 4.
4. **Chuva em 1 h.** O subtítulo e o texto citam o ICON-EU-EPS (40 membros), não o ensemble do
   ECMWF. Teste na Task 4.
5. **`render_all` falha ou devolve menos figuras.** A proposta sai com as imagens que existem:
   capa mais o que houver. Teste na Task 5.

---

### Task 1: Os dois erros dos textos do Telegram

**Files:**
- Modify: `backend/app/alerts/messages.py`, nas funções `_official_line` e `event_text`
- Test: `backend/tests/test_alerts_messages.py`

**Interfaces:**
- **Produces:** as mesmas funções, com as mesmas assinaturas.

- [ ] **Step 1: Testes que falham**

- **`test_official_line_so_amarelo`:**
  - com `official` = os dois avisos amarelos de nevoeiro de 3 dez (BGC e GDA, `start
    2026-12-03T07:26`, `end 2026-12-04T12:00`) e `ev` de nevoeiro no dia 2026-12-03;
  - o resultado é «IPMA: aviso amarelo em Bragança, Guarda (ainda sem laranja ou vermelho).»
- **`test_official_line_sem_avisos`:** mantém «IPMA: ainda sem aviso laranja ou vermelho para
  este fenómeno.»
- **`test_atualizacao_desce_para_vigilancia`:**
  - com o evento `nevoeiro-20261201` de 2 dez às 12 UTC (Guarda 50 % em vigilância, `level
    None`, `kind="atualizacao"`);
  - o texto começa por «🌫️ <b>ATUALIZAÇÃO · desceu para vigilância · Nevoeiro persistente</b>»;
  - a segunda linha contém «Centro», e não acaba em «· »;
  - «Porquê esta certeza» tem uma frase não vazia, sobre a Guarda;
  - o texto não contém «aviso .».

- [ ] **Step 2: Confirmar que falham**

Correr: `cd ~/Projetos/Forecast/backend && ../.venv/bin/python -m pytest tests/test_alerts_messages.py -q`.
Esperado: FAIL.

- [ ] **Step 3: Implementar**

- **Em `_official_line`:** se `by_lvl` não tiver `red` nem `orange` mas tiver `yellow`, devolver
  a frase dos amarelos.
- **Em `event_text`, quando `conf` está vazio:**
  - cabeçalho «ATUALIZAÇÃO · desceu para vigilância»;
  - `where(ev, statuses=("vigilancia",))`;
  - «Valores previstos» e «Porquê esta certeza» usam a área em vigilância de maior `p_o`, ou saem
    se não houver nenhuma.

- [ ] **Step 4: Confirmar que passam**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_messages.py -q`.
Esperado: PASS.

- [ ] **Step 5: Commit**

`git commit -m "fix(alerts): linha do IPMA só com amarelos e atualização que desce para vigilância"`

---

### Task 2: Situações e registo das entregas (`social/situacoes.py`)

**Files:**
- Create: `backend/app/alerts/isoline_caixa.py`, cópia exata de
  `~/Projetos/Isoline/publicador/publicador/caixa.py` com um comentário no topo a indicar a
  origem.
- Create: `backend/app/alerts/social/__init__.py`
- Create: `backend/app/alerts/social/situacoes.py`
- Create: `backend/tests/fixtures/alerts_social/nevoeiro_3dez.json`, um excerto real de
  `state.json`: o evento `nevoeiro-20261201` e `ipma.active`.
- Create: `backend/tests/alerts_social_helpers.py`, com `evento(phen, dias, areas, level,
  status="confirmado", eid=None) -> dict` e `codigo(nome) -> str`, que vai buscar o código a
  `areas.by_code()`.
- Modify: `backend/app/alerts/events.py`, para acrescentar a `DEFAULTS`
  `"social": {"ativo": False, "caixa": "~/Library/Application Support/Isoline/caixa"}`.
- Test: `backend/tests/test_alerts_social_situacoes.py`

**Interfaces:**
- **Produces:**
  - `ENTREGUES = ALERTS_DIR / "social_entregues.json"`;
  - `carregar() -> dict` e `guardar(d: dict) -> None` (atómico), com o formato
    `{"situacoes": {serie: {"eventos": [ids], "dias": [iso], "entregas": [{"id", "quando", "forma", "valida_ate", "resumo"}], "cancelamento": bool, "verificacao": bool, "retirada": bool}}}`;
  - `agrupar(eventos: list[dict], sits: dict, publicadas: Callable[[str], list[dict]]) -> dict[str, list[str]]`,
    que devolve, para cada série, os ids dos eventos `confirmado` dessa série.

- [ ] **Step 1: Testes que falham**

- **`test_um_evento_cria_serie`:** `nevoeiro` no dia 2026-12-03 dá `{"situacao-20261203": [id]}`.
- **`test_temporal_junta`:** vento, chuva e mar com dias 7–8, 8 e 8–9 dão uma série.
- **`test_um_dia_de_intervalo_junta_dois_nao`:** dias 7 e 9 juntam; dias 7 e 10 não.
- **`test_novo_evento_entra_na_serie_existente`:** `sits` já tem a série com o vento, e a chuva
  nova sobreposta entra nela.
- **`test_colisao_de_nome`:** se a série `situacao-20261207` já existe (antiga, sem eventos
  ativos), a nova chama-se `situacao-20261207-2`.
- **`test_divisao_fica_quem_tem_publicacao`:**
  - uma série com eventos de dias 7 e 12 passa a ter dois grupos;
  - fica com a série o grupo do evento citado em `publicadas(serie)[-1]["registo"]`;
  - sem publicação, fica o grupo do dia mais cedo.
- **`test_ignora_nao_confirmados`:** `vigilancia`, `descartado` e `cancelado` ficam de fora.
- **`test_guardar_atomico`.**

- [ ] **Step 2: Confirmar que falham**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_situacoes.py -q`.
Esperado: FAIL.

- [ ] **Step 3: Implementar**

- **Grupos:** união de eventos cujos intervalos `[min(dias), max(dias)]` se sobrepõem ou distam
  no máximo 2 dias entre o fim de um e o início do outro.
- **Que série recebe cada grupo:** a de qualquer evento do grupo que já esteja em
  `sits[s]["eventos"]`. Se houver várias, fica a que tiver publicação, ou a mais antiga.

- [ ] **Step 4: Confirmar que passam**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_situacoes.py -q`.
Esperado: PASS.

- [ ] **Step 5: Commit**

`git commit -m "feat(alerts/social): situações e registo das entregas"`

---

### Task 3: Resumo, fenómeno principal e mudanças (`social/escolha.py`, `social/frases.py`)

**Files:**
- Create: `backend/app/alerts/social/frases.py`, com as tabelas fixas.
- Create: `backend/app/alerts/social/escolha.py`
- Test: `backend/tests/test_alerts_social_escolha.py`

**Interfaces:**
- **Produces, `frases.py`** (dicionários indexados por fenómeno ou por código de área):
  - `NOME[phen]`: «Vento forte», «Chuva forte», «Chuva intensa» (`chuva1h`), «Tempo quente»,
    «Tempo frio», «Agitação marítima», «Neve», «Trovoadas fortes», «Nevoeiro persistente»;
  - `ICONE[phen]`: os de `criteria.PHENOMENA`;
  - `MECANISMO[phen]`: uma frase. O nevoeiro tem o texto exato «O nevoeiro persistente mantém-se
    nos vales quando há ar húmido junto ao solo e vento fraco, normalmente com um anticiclone por
    perto.» As outras escreve-as o construtor, gerais e sem diagnóstico;
  - `CRITERIO[phen]`: o critério em linguagem simples, usado em «Probabilidade de {…}». O
    nevoeiro tem o texto exato «o nevoeiro durar 72 horas seguidas»;
  - `TITULO_PROB[phen]`: o nevoeiro tem o texto exato «Probabilidade de nevoeiro durante 72 h
    seguidas»;
  - `NOTA[phen]`, para nevoeiro, trovoada, `chuva1h` e neve. O nevoeiro tem o texto exato «Nota:
    os modelos não veem os vales onde o nevoeiro se forma. O que se conta são os dias seguidos
    com as condições que o mantêm: ar saturado de madrugada, tarde húmida e vento fraco.»;
  - `HASHTAGS[phen]`: por exemplo `["#nevoeiro"]`;
  - `AREA[codigo] = (lista, em, de, hashtag)`.
    - **Continente:** `("Guarda", "na Guarda", "do distrito da Guarda", "#Guarda")`. A regra
      geral é «em X» e «do distrito de X», com duas exceções: Guarda («na»/«da») e Porto
      («no»/«do»).
    - **Madeira e Açores:**
      - MCN: «na costa norte da Madeira»;
      - MCS: «na costa sul da Madeira»;
      - MRM: «nas zonas montanhosas da Madeira»;
      - MPS: «no Porto Santo»;
      - AOC: «no grupo ocidental dos Açores»;
      - ACE: «no grupo central dos Açores»;
      - AOR: «no grupo oriental dos Açores».
    - As formas «de» correspondentes («da costa norte da Madeira», …) e as hashtags `#Madeira` e
      `#Açores`.
  - `SUBTITULO_SINOPTICO[preset]`: `clouds` tem o texto exato «Nebulosidade e pressão ao nível do
    mar (ECMWF IFS)»; os outros (`sfc_precip`, `cape`, `t850`) dizem as camadas do preset em
    `maps/compose.py`.
- **Produces, `escolha.py`:**
  - `resumo_fenomeno(ev: dict, oficiais: list[dict]) -> dict`:
    `{"evento", "fenomeno", "area", "numero": float, "cor": "laranja"|"vermelho", "nivel": "vermelho"|"laranja"|"vigilancia", "conf": [codigos], "dias": [iso], "ipma": str}`;
  - `resumo_situacao(evs: list[dict], oficiais) -> dict`:
    `{"principal": phen, "fenomenos": {phen: resumo}}`;
  - `ordem(evs) -> list[dict]`: por gravidade, primeiro o nível (vermelho > laranja >
    vigilância) e depois `numero`;
  - `mudancas(ref: dict, cur: dict, limiar: float) -> list[tuple[str, str, object]]`:
    `(phen, tipo, valor)`, em que `tipo ∈ {"entrou", "saiu", "nivel", "areas", "dias", "numero", "area", "ipma"}`.
    - `limiar=0.15` é a mudança que pede nova proposta e conta `entrou`, `saiu`, `nivel`, `areas`,
      `dias` e `numero` (|Δ| ≥ 0,15).
    - `limiar=0.05` é a renovação e conta também `area` e `ipma`.
  - `frase_ipma(fenomenos: list[str], dias: list[str], oficiais, curta: bool) -> str`. O texto
    exato para 3 dez:
    - `curta=False`: «O IPMA tem aviso amarelo de nevoeiro em Bragança e na Guarda até
      sexta-feira às 12h.»;
    - `curta=True`: «IPMA: aviso amarelo de nevoeiro em Bragança e na Guarda até sexta-feira às
      12h.»;
    - sem avisos: «O IPMA ainda não tem avisos de {tipo} para estes dias.» Com vários
      fenómenos: «… avisos para estes fenómenos e dias.»

- [ ] **Step 1: Testes que falham**

- **`test_resumo_3dez`** (fixture real): área `GDA`, `numero == 0.64`, `cor == "laranja"`,
  `nivel == "vigilancia"`, `conf == []`, e `ipma` igual à frase curta acima.
- **`test_area_confirmada_ganha_a_vigilancia`.**
- **`test_vermelho_usa_p_r`:** `numero == p_r` e `cor == "vermelho"`.
- **`test_principal_e_o_mais_grave`:** vento laranja 70 %, chuva laranja 85 % e mar vigilância
  90 % dão `principal == "chuva"`.
- **`test_mudancas_15`:** uma subida de 0,64 para 0,78 não conta; de 0,64 para 0,80 conta
  `("nevoeiro", "numero", …)`.
- **`test_mudancas_renovacao`:** com Δ 0,05 conta, e uma mudança só na frase do IPMA conta
  `ipma`.
- **`test_mudancas_entrou_saiu`.**
- **`test_frase_ipma_sem_avisos`.**
- **`test_areas_todas_na_tabela`:** cada `areas.areas()` tem entrada em `frases.AREA`.

- [ ] **Step 2: Confirmar que falham**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_escolha.py -q`.
Esperado: FAIL.

- [ ] **Step 3: Implementar**

A hora de fim dos avisos é hora local: `2026-12-04T12:00` dá «sexta-feira às 12h».

- [ ] **Step 4: Confirmar que passam**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_escolha.py -q`.
Esperado: PASS.

- [ ] **Step 5: Commit**

`git commit -m "feat(alerts/social): resumo da situação, fenómeno principal e mudanças"`

---

### Task 4: Texto da publicação (`social/texto.py`)

**Files:**
- Create: `backend/app/alerts/social/texto.py`
- Test: `backend/tests/test_alerts_social_texto.py`

**Interfaces:**
- **Consumes:** `escolha.*`, `frases.*`, `messages.num`, `messages.unit`,
  `messages.value_what`, `messages.ens_label` e `messages.where`.
- **Produces:**
  - `dias_extenso(dias: list[str]) -> str`:
    - um dia: «quinta-feira, 3 de dezembro»;
    - vários dias no mesmo mês: «de quinta-feira, 3, a sábado, 5 de dezembro»;
    - meses diferentes: «de segunda-feira, 30 de novembro, a quarta-feira, 2 de dezembro»;
  - `onde(evs) -> str`: «no Norte e Centro», «na Madeira», «no Norte e nos Açores». Vem das zonas
    das áreas confirmadas e em vigilância (`where`), com «no» para Norte, Centro e Sul, «na» para
    a Madeira e «nos» para os Açores;
  - `texto(evs: list[dict], forma: str, oficiais: list[dict], ref: dict | None = None, publicadas: list[dict] | None = None, verif: dict | None = None) -> str`,
    com `forma ∈ {"completa", "atualizacao", "cancelamento", "verificacao"}`;
  - `FECHO`: o texto exato das Global Constraints.

- [ ] **Step 1: Testes que falham**

- **`test_texto_3dez`** (fixture real, `forma="completa"`):
  - a 1.ª linha é «🌫️ Nevoeiro persistente no Norte e Centro · quinta-feira, 3 de dezembro»;
  - contém `frases.MECANISMO["nevoeiro"]`;
  - contém «Probabilidade de o nevoeiro durar 72 horas seguidas (o nível laranja dos critérios
    do IPMA):\n• Guarda 64 %\n• Viseu 26 %\n• Vila Real 20 %»;
  - contém «Na Guarda, a probabilidade subiu de 50 % para 64 % na previsão mais recente.»;
  - contém «Dos 3 modelos determinísticos que acompanhamos, 1 chega ao limiar (ICON-EU), por isso
    a confiança é moderada.»;
  - contém a frase longa do IPMA de 3 dez e `frases.NOTA["nevoeiro"]`;
  - não contém «mediana»;
  - acaba em `FECHO + "\n\n" + "#nevoeiro #tempo #meteorologia #Guarda #Viseu #VilaReal #Bragança #Portugal"`.
    Os distritos são os da lista, mais os das frases do IPMA, até 4.
- **`test_valores_no_vento`:** com o vento, contém «mediana de» e «1 em cada 10 membros acima
  de».
- **`test_frio_usa_abaixo`.**
- **`test_mar_uma_casa_decimal`:** «5,6 m».
- **`test_vermelho_duas_probabilidades`:** «• Faro 95 %, das quais 40 % no nível vermelho».
- **`test_manteve_se`:** com Δ < 5 pontos, «manteve-se em 64 %».
- **`test_confianca_alta_e_baixa`.**
- **`test_temporal_blocos`:**
  - vento, chuva e mar;
  - a 1.ª linha nomeia os três por ordem de gravidade;
  - há um só `MECANISMO` (o do principal), três blocos com os respetivos ícones, uma só frase
    do IPMA e um só fecho.
- **`test_encurta_por_ordem`:**
  - com um texto que passaria de 2200 caracteres, saem primeiro os valores dos secundários,
    depois os modelos dos secundários e depois as áreas em vigilância;
  - o resultado tem ≤ 2200 caracteres e mantém o bloco do principal, o IPMA e o fecho.
- **`test_atualizacao_diz_o_que_mudou`:** com `ref` da Guarda a 64 %, a nova a 82 % dá a 1.ª
  linha começada por «Atualização: » e «a probabilidade na Guarda passou de 64 % para 82 %».
- **`test_atualizacao_fenomeno_saiu`:** «a chuva forte saiu da previsão».
- **`test_cancelamento`:** começa por «A previsão de nevoeiro persistente para quinta-feira, 3
  de dezembro já não mostra o nível laranja.», com a probabilidade nova, a frase do IPMA e o
  fecho.
- **`test_verificacao`:**
  - com `publicadas` = `[{"quando":"2026-12-03T08:41:00Z","registo":{… GDA 0.64 …}}]` e `verif`
    com a Guarda `ipma="yellow"`;
  - contém «A 3 de dezembro às 8h41 publicámos 64 % para a Guarda.»;
  - contém «O IPMA teve aviso amarelo na Guarda, não chegou ao laranja.»;
  - contém «O nível laranja não chegou: a previsão ficou acima do que aconteceu.»;
  - não contém `fc_p` nem 86 %.
- **`test_regras`:** para cada fixture e cada forma:
  - ≤ 2200 caracteres e ≤ 30 hashtags;
  - nenhuma frase com «aviso»/«alerta» sem «IPMA» (fora do fecho);
  - nenhuma percentagem sem espaço (regex `\d%`).
- **`test_madeira`** (Review Focus 3): contém «na costa norte da Madeira» e `#Madeira`.
- **`test_chuva1h_ensemble`** (Review Focus 4): o bloco cita «ICON-EU-EPS».

- [ ] **Step 2: Confirmar que falham**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_texto.py -q`.
Esperado: FAIL.

- [ ] **Step 3: Implementar**

**Frases da verificação**, pelo número publicado (`n`) e o nível máximo do IPMA nos dias e na
área (`L`):

| Caso | Frase |
|---|---|
| `n ≥ 0,5` e `L ≥ laranja` | «A previsão acertou.» |
| `n ≥ 0,5` e `L < laranja` | «O nível laranja não chegou: a previsão ficou acima do que aconteceu.» |
| `n < 0,5` e `L ≥ laranja` | «A previsão ficou abaixo do que aconteceu.» |
| `n < 0,5` e `L < laranja` | «Não chegou ao laranja, como a probabilidade indicava.» |

**Mais frases da verificação:**

- com `L ≥ laranja`: «O IPMA chegou ao {laranja|vermelho} {em}», seguido de «, {h} horas
  depois da nossa primeira publicação» quando o `first_seen` em `verify.WARN_FILE` é posterior à
  primeira publicação;
- com `obs` na linha do dia: «Observado: {obs}.»

- [ ] **Step 4: Confirmar que passam**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_texto.py -q`.
Esperado: PASS.

- [ ] **Step 5: Commit**

`git commit -m "feat(alerts/social): texto das publicações por situação"`

---

### Task 5: Figuras e ficha da proposta (`figures.trend(social=True)`, `social/ficha.py`)

**Files:**
- Modify: `backend/app/alerts/figures.py:462`, a função `trend`.
- Create: `backend/app/alerts/social/ficha.py`
- Test: `backend/tests/test_alerts_social_ficha.py`

**Interfaces:**
- **Produces:**
  - `figures.trend(ev: dict, social: bool = False) -> bytes | None`. Com `social=True`:
    - `Figure(figsize=(8, 7.2), dpi=135)`, cerca de 1080×972;
    - sem `set_title`;
    - letras ≥ 12 nos eixos e ≥ 12 na legenda;
    - com `social=False`, a figura sai igual à de hoje.
    - **Membros por dia:** o desenho também lhes pede uma versão quase quadrada, mas nenhuma
      imagem desta versão os usa, por isso essa versão fica para quando entrarem num
      diapositivo.
  - `async figuras(evs: list[dict], principal: dict, log) -> dict[str, Path]`:
    - os ficheiros são `prob_<phen>`, `tendencia` e `sinoptico`;
    - os mapas de probabilidade e a sinóptica vêm de `FIG_DIR/<ev>/<run>/`. Se lá faltarem,
      chama `figures.render_all(ev, log)` uma vez por evento;
    - o mapa de cada fenómeno é o da região com mais áreas, contadas por
      `figures.REGION_OF[group]`;
    - a tendência sai de `trend(principal, social=True)` e é escrita num diretório temporário;
    - o que falhar fica de fora, com uma linha no registo.
  - `ficha(evs: list[dict], forma: str, oficiais, figs: dict[str, Path], texto: str, resumo: dict, agora: datetime, renovacao: bool = False) -> tuple[dict, dict[str, Path]]`:
    devolve `(proposta, ficheiros)`, prontos para `isoline_caixa.propor`.

**Imagens, por esta ordem**, com no máximo 10 ao todo:

1. **Capa**, com `titulo`, `onde_quando`, número (`"64 %"`), `cor`, `numero_legenda`, `nota` e
   `alt`.
   - Na verificação, `linhas` em vez de número, com `cor: "neutro"`.
   - Na atualização em que o número desceu, `cor: "neutro"`.
2. **`prob_<phen>`**, um por fenómeno por ordem de gravidade, com `recorte_topo: 0.065`,
   `titulo` = `TITULO_PROB[phen]` e subtítulo «{ens_label} · {dias curtos}».
3. **`tendencia`:** «Como a previsão evoluiu», com «Probabilidade {em}, previsão a previsão».
4. **`sinoptico`:** «Porquê: a situação sinóptica», com `SUBTITULO_SINOPTICO[preset]`.

No cancelamento só entram a capa e a tendência, e na verificação também.

**A legenda da capa** tem o texto exato para 3 dez: «de probabilidade de o nevoeiro durar 72
horas seguidas no distrito da Guarda, o nível laranja dos critérios do IPMA.» A regra é «de
probabilidade de {CRITERIO} {de da área}, o nível {laranja|vermelho} dos critérios do IPMA.»

- [ ] **Step 1: Testes que falham**

- **`test_trend_social_tamanho`:** com `RUNS_DIR` temporário e 2 runs de `signals.json`, a
  largura fica entre 1070 e 1090 e a altura entre 900 e 1100; `social=False` continua a dar
  1150×420.
- **`test_ficha_3dez`:**
  - a proposta passa no `validar` do publicador. O teste salta (`pytest.importorskip`) se o
    publicador não estiver em `~/Projetos/Isoline/publicador`;
  - `serie`, `origem` e `categoria` estão certos;
  - a capa tem `numero == "64 %"` e a legenda exata acima;
  - há 4 imagens;
  - cada `alt` tem ≤ 300 caracteres, e o do mapa contém «Guarda 64 %».
- **`test_ficha_temporal_ordem_e_limite`:** a ordem dos mapas segue a gravidade e são ≤ 10
  imagens.
- **`test_ficha_sem_figuras`** (Review Focus 5): com `figs={}`, a proposta só tem a capa e
  continua válida.
- **`test_valida_ate`:**
  - entregue às 08:30 UTC para um evento no próprio dia, vale até às 23:59:59 de Lisboa;
  - entregue às 20:30 UTC para o dia seguinte, vale até às 10:30 UTC do dia seguinte (+14 h).

- [ ] **Step 2: Confirmar que falham**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_ficha.py -q`.
Esperado: FAIL.

- [ ] **Step 3: Implementar**

- [ ] **Step 4: Confirmar que passam e que os testes antigos continuam a passar**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_ficha.py tests -q`.
Esperado: PASS.

- [ ] **Step 5: Commit**

`git commit -m "feat(alerts/social): figuras para as redes e ficha da proposta"`

---

### Task 6: O motor, a ligação ao serviço e `/proposta` (`social/motor.py`, `__main__.py`)

**Files:**
- Create: `backend/app/alerts/social/motor.py`
- Modify: `backend/app/alerts/__main__.py`, nas funções `cycle`, `listen`, `main` e `HELP`
- Test: `backend/tests/test_alerts_social_motor.py`

**Interfaces:**
- **Consumes:** as Tasks 2 a 5, `isoline_caixa.propor`, `isoline_caixa.retirar` e
  `isoline_caixa.publicadas`.
- **Produces:**
  - `async passo(st: dict, cfg: dict, log, agora: datetime | None = None, forcar: str | bool = False, destino: Path | None = None) -> list[str]`:
    devolve os ids entregues;
    - `forcar=True` dá uma proposta completa para cada situação ativa;
    - `forcar="<evento>"` dá uma só para a situação desse evento;
    - `destino` é o diretório de rascunho do `--sem-envio`, e com ele não se grava nada em
      `social_entregues.json`;
  - `ativo(cfg) -> Path | None`: a caixa, ou `None`.
- **`__main__.py`:**
  - **`cycle()`**, no fim:
    - se `motor.ativo(cfg)`, lança `asyncio.create_task(motor.passo(copy.deepcopy(st), cfg, log))`;
    - um `asyncio.Lock` no módulo impede que corram dois ao mesmo tempo, e se um ainda estiver a
      correr este ciclo salta;
    - a tarefa fica em `_social_task`, e o comando `agora` espera por ela antes de sair.
  - **`listen()`:** `/proposta` responde «A preparar as propostas da isoline.earth…» e lança
    `passo(..., forcar=True)`.
  - **`main`:** o comando novo `proposta <evento> [--sem-envio]`. O `--sem-envio` escreve em
    `ALERTS_DIR/social_rascunhos/` e mostra o caminho.
  - **`HELP`:** acrescentar a linha do `/proposta`.

**Decisão por série em cada `passo`**:

- **Definições:**
  - `pub` = `publicadas(serie)`;
  - `ult` = a última entrega;
  - `cur` = `resumo_situacao` dos eventos confirmados da série.
- **Com `cur`:**
  - sem `pub` nem `ult`, entrega a forma `completa`;
  - senão, com `ref = pub[-1]["registo"]` ou, sem publicação, `ult["resumo"]`, se
    `mudancas(ref, cur, 0.15)` não estiver vazio **e** `mudancas(ult["resumo"], cur, 0.15)` não
    estiver vazio, entrega `atualizacao` (com `pub`) ou `completa` (sem `pub`);
  - senão, se `ult` não estiver publicada, `ult["valida_ate"] > agora` e
    `mudancas(ult["resumo"], cur, 0.05)` não estiver vazio, entrega a mesma forma de `ult` com
    `renovacao=True`.
- **Sem `cur`**, quando todos os eventos da série estão `cancelado` ou `terminado`:
  - se `ult` ainda for válida, não estiver publicada e a série ainda não tiver `retirada`, chama
    `retirar` com «a previsão deixou de mostrar o evento» (algum cancelado) ou «o dia já passou»;
  - com `pub`, todos os eventos `cancelado` e sem `cancelamento`, entrega `cancelamento`;
  - com `pub`, todos os eventos com `notified` já com `verif` e sem `verificacao`, entrega
    `verificacao`.
- **Ids:** `forecast-avisos.{serie}.{run AAAAMMDDHH}.{forma}.{n}`, em que `n = len(entregas) + 1`.

- [ ] **Step 1: Testes que falham**

Com uma caixa temporária e `publicadas` falsas (um `publicadas.json` escrito no diretório-pai da
caixa):

- **`test_primeira_entrega`:** 1 pasta na caixa, com `forma` completa.
- **`test_idempotente`** (Review Focus 1): dois `passo` com o mesmo estado dão 1 entrega.
- **`test_atualizacao_so_com_15_pontos`.**
- **`test_recusada_nao_volta_sem_mudanca`:** sem `pub`, uma entrega e depois o mesmo estado:
  nada de novo.
- **`test_renovacao_5_pontos`:** a entrega tem `renovacao: true`.
- **`test_renovacao_por_ipma`:** um aviso amarelo novo em `ipma.active` faz uma renovação.
- **`test_retirar_quando_cancela_sem_publicacao`.**
- **`test_cancelamento_com_publicacao`.**
- **`test_verificacao_por_estado`:**
  - eventos `terminado` com `verif` e `pub` dão a forma `verificacao` uma só vez;
  - funciona mesmo que o `verif` tenha sido criado antes desta versão do código.
- **`test_forcar_evento`.**
- **`test_sem_envio_nao_grava`.**
- **`test_inativo_sem_caixa_regista_uma_vez`** (Review Focus 2).
- **`test_excecao_nao_sai_do_passo`:** com `texto` a levantar uma exceção, `passo` devolve `[]`
  e regista o erro.
- **Em `cycle`:** `test_cycle_nao_espera_pelo_social`. Com um `passo` falso que dorme 5 s,
  `cycle(send=False)` acaba em menos de 1 s. Usa `monkeypatch` para os passos IPMA, ENS e
  verificação.

- [ ] **Step 2: Confirmar que falham**

Correr: `../.venv/bin/python -m pytest tests/test_alerts_social_motor.py -q`.
Esperado: FAIL.

- [ ] **Step 3: Implementar**

- [ ] **Step 4: Confirmar que passam e que a suíte inteira continua a passar**

Correr: `../.venv/bin/python -m pytest tests -q`.
Esperado: PASS.

- [ ] **Step 5: Atualizar o README**

Acrescentar à secção «Serviço de avisos» um parágrafo sobre a isoline.earth: o que faz, como se
liga (`social.ativo`), `/proposta` e o comando `proposta`.

- [ ] **Step 6: Commit**

`git commit -m "feat(alerts/social): propostas automáticas para a isoline.earth"`

---

### Task 7: Ligar a sério (com o Pedro)

Pressupõe a Task 8 do plano do publicador feita: bot, app Meta e serviço instalado.

- [ ] **Step 1: Registar a publicação de 3 dez**

```bash
cd ~/Projetos/Isoline/publicador && .venv/bin/python -m publicador registar situacao-20261203 https://www.instagram.com/p/DgeuQQkoX19/ --origem forecast-avisos --quando 2026-12-03T08:41:00Z --registo '{"principal":"nevoeiro","fenomenos":{"nevoeiro":{"evento":"nevoeiro-20261201","fenomeno":"nevoeiro","area":"GDA","numero":0.64,"cor":"laranja","nivel":"vigilancia","conf":[],"dias":["2026-12-03"],"ipma":"IPMA: aviso amarelo de nevoeiro em Bragança e na Guarda até sexta-feira às 12h."}}}'
```

Criar também `social_entregues.json`, com a série `situacao-20261203` e os eventos
`["nevoeiro-20261201"]`.

- [ ] **Step 2: Ensaio sem envio**

Correr: `cd ~/Projetos/Forecast/backend && ../.venv/bin/python -m app.alerts proposta nevoeiro-20261201 --sem-envio`.
Esperado:
- uma pasta de rascunho com a proposta;
- se o evento já tiver terminado e tiver `verif`, a forma `verificacao`, a citar «publicámos
  64 % para a Guarda».

Mostrar as imagens e o texto ao Pedro.

- [ ] **Step 3: [Pedro] Ligar a parte social**

Com o «sim» do Pedro, pôr `"social": {"ativo": true}` em
`~/Library/Application Support/ForecastWorkstation/alerts/config.json` e reiniciar o serviço de
avisos (`launchctl kickstart -k gui/$(id -u)/local.forecast-workstation.alerts`).
Esperado: no ciclo seguinte, o registo do serviço mostra a entrega, se houver alguma, e a
proposta chega ao bot da isoline.

- [ ] **Step 4: Commit dos ajustes do ensaio, com testes**
