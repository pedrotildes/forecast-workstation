# Avisos como fonte da isoline.earth — desenho

Data: 2026-12-03 · Estado: aprovado pelo Pedro a 2026-12-03 · Primeira fonte do publicador da
isoline.earth. O publicador tem desenho próprio:
`~/Projetos/Isoline/docs/superpowers/specs/2026-12-03-publicador-design.md`

## Intenção

O Pedro criou a marca **isoline.earth** para partilhar nas redes sociais o que faz nas suas
aplicações. O publicador comum trata de tudo o que é igual para todas as apps:

- as imagens com a marca;
- a aprovação pelo Telegram;
- a publicação no Instagram;
- o registo do que saiu.

Este desenho trata do que é **próprio dos avisos**: quando o serviço de avisos propõe uma
publicação, e com que conteúdo.

O objetivo, nas palavras dele: **«Pretendo que vão tendo informação e em tempo útil.»** Quem
segue a isoline.earth deve ficar a saber a tempo quando o ensemble aponta para tempo extremo em
Portugal. A informação vem com números concretos e encaminha sempre para o IPMA.

A referência é a primeira publicação, feita à mão a 3 dez 2026:
https://www.instagram.com/p/DgeuQQkoX19/ (nevoeiro, Guarda 64 %).

- O texto aprovado está em `~/Projetos/Isoline/publicacoes/2026-12-03-nevoeiro/texto.txt`.
- A ficha das imagens está em `ficha.json`, na mesma pasta.

## Decisões do Pedro

- **O serviço de avisos prepara a proposta sozinho.** O Pedro aprova-a no telemóvel, através do
  publicador comum, com Publicar / Não publicar. Uma resposta dele com texto seu substitui o
  texto.
- **Texto detalhado**, como o da primeira publicação, que ele aprovou («Está bom assim»):
  - números concretos: distritos, dias, probabilidades e valores esperados;
  - linguagem simples;
  - nunca chamar «aviso» ao que é nosso;
  - terminar sempre a apontar para o IPMA (ipma.pt).
- **O que se publica:**
  - o alerta;
  - as atualizações que mudam o nível, as áreas ou os dias;
  - o fim do evento, com a verificação.
- **Os avisos do próprio IPMA nunca se reencaminham.**
- **O publicador é comum a todas as apps** («Sim, reorganiza», 3 dez). Os avisos são a primeira
  fonte.
- **Uma publicação por situação** («Uma com tudo», 3 dez). Num temporal com vento, chuva e
  agitação marítima nos mesmos dias, sai uma só publicação com todos os fenómenos, e não uma por
  fenómeno.

## Objetivos

- Uma proposta chega minutos depois de cada alerta ou atualização. Na prática isso é por volta das
  08h30 e das 20h30, quando acabam as análises das runs 00 e 12 UTC.
- O texto tem o rigor da primeira publicação e cumpre as regras da marca sem o Pedro ter de o
  corrigir.
- Nenhuma proposta fica à espera com números que uma run mais recente já mudou.

## Não-objetivos

- **Tudo o que é do publicador:** Telegram, Instagram, imagens públicas e registo. Está no outro
  desenho.
- **As outras fontes da Forecast** (previsão da semana, seguimento de depressões). Terão desenhos
  próprios.
- Texto escrito por um modelo de linguagem.

## Anti-objetivos

- **Os alertas do Telegram atrasarem ou falharem por causa da parte social.** Uma falha nas
  propostas nunca chega ao ciclo dos avisos.
- **Uma publicação que pareça um aviso oficial**, ou que contradiga o IPMA sem o dizer.
- **Uma atualização ou verificação que se refira a uma publicação que o público nunca viu.**

## Estado atual (o que existe e se reaproveita)

- **Ciclo do serviço** (`__main__.py`):
  - `cycle()` corre de 5 em 5 minutos;
  - `ens_step` chama `events.update`, que devolve as notificações;
  - `notify()` manda o texto (`messages.event_text`) e as figuras (`figures.render_all`) e
    depois chama `events.mark_notified`;
  - os tipos de notificação são `alerta`, `atualizacao`, `cancelamento` e `fim`;
  - as atualizações só existem quando muda o nível, as áreas ou os dias, ou quando a certeza cai
    (`events._decide`).
- **Verificação** (`verify.step`):
  - quando um evento confirmado acaba ou é cancelado e os seus dias estão verificados, gera
    `event_report` e guarda-o em `ev["verif"]`;
  - por área e dia: `fc` e `fc_p` (o máximo de todas as runs), `ipma` (o nível do aviso), `lead_h`
    (contado a partir do alerta privado) e `obs`.
- **Dados de cada área no evento:** `p_o` e `p_r`, `p10`/`p50`/`p90`, `det` (os modelos
  determinísticos, com `near`) e `prev_p_o`. Também `ev["history"]`, com uma entrada por run.
- **Figuras** (`figures.render_all`):
  - ficam em `figs/<evento>/<AAAAMMDDHH>/`;
  - tamanhos: `prob_*` 1638×1858, `valor_alto` 1638×1858, `membros_dia` 1150×960, `tendencia`
    1150×420, `sinoptico` 1638×1365;
  - a `tendencia` é larga demais para um telemóvel.
- **O caso de 3 dez:**
  - o evento `nevoeiro-20261201` está `confirmado`, com o nível `None` (nenhuma área confirmada);
  - a Guarda está a 64 % em vigilância: só o ICON-EU, 1 de 3 modelos, chega ao limiar;
  - a run das 00 UTC não gerou notificação;
  - a publicação aprovada foi feita à mão com base nesse estado.
- **Dois erros nos textos do Telegram**, vistos a 2 dez:
  - a linha do IPMA sai «IPMA: aviso .» quando só há avisos amarelos (`_official_line`);
  - uma atualização que desce para vigilância continua a dizer «ATUALIZAÇÃO LARANJA», com o
    «onde» vazio e as secções vazias.

## Abordagens consideradas

- **O serviço de avisos prepara a proposta e entrega-a ao publicador comum: a escolhida** (3 dez).
- **O serviço publicava ele próprio, com o seu bot (a primeira versão deste desenho).** Foi posta
  de lado quando o Pedro quis publicar também conteúdos de outras apps.
- **O Pedro pedia cada publicação ao Claude numa sessão, como a 3 dez.** Não chegava «em tempo
  útil».

## Desenho

### Onde fica

- **Código:** `backend/app/alerts/social.py`. Monta a proposta e entrega-a com o ajudante
  `caixa.py` do publicador, que é copiado para `backend/app/alerts/isoline_caixa.py`.
- **Ligar e desligar:** só funciona se existir a caixa de entrada do publicador
  (`~/Library/Application Support/Isoline/caixa/`) e se `config.json` tiver
  `"social": {"ativo": true}`. Sem isso, a Forecast funciona exatamente como hoje.
- **Isolamento:** tudo corre dentro de `try/except` e só escreve no registo do serviço.
  - A proposta prepara-se depois de o alerta seguir para o Telegram.
  - O trabalho pesado (figuras, imagens) corre em `asyncio.to_thread` ou numa tarefa à parte,
    para não atrasar o ciclo.

### Quando há proposta

**A situação** (decisão do Pedro: uma publicação com tudo):

- **O que junta:** os eventos ativos de fenómenos diferentes cujos dias se sobrepõem ou se tocam,
  com no máximo um dia de intervalo. Ficam numa **situação**, que dá uma só publicação.
- **A série** da publicação é a situação: `situacao-<AAAAMMDD do primeiro dia>`, com um sufixo se
  houver duas.
- **Mantém o nome:** um evento novo que se junta a uma situação já proposta ou publicada fica na
  série dela.
- **Quando divide:** se os dias de uma situação se separarem, a parte que tem a publicação fica
  com a série e a outra começa uma nova.
- **O registo:** o serviço guarda em `ALERTS_DIR/social_entregues.json` as situações, os eventos
  de cada uma e o que entregou, para poder comparar.
- **Antes de propor**, lê o registo do publicador (`publicadas.json`) para saber o que já saiu
  na série.
- **Um só fenómeno** é só uma situação com um evento: tudo o que se segue vale igual.

**O que o público viu manda, não o Telegram dos alertas** (decisão minha). As propostas são
avaliadas **depois de cada run**, haja ou não notificação no Telegram. A comparação é com a
**referência**: a última publicação da série ou, sem publicação, a última proposta entregue.

| Situação, depois de uma run | Proposta? | Forma |
|---|---|---|
| um evento fica `confirmado` e a situação ainda não tem nada | sim | completa |
| face à referência, num dos fenómenos, mudou o nível, as áreas confirmadas, os dias ou a probabilidade da área principal em **15 pontos ou mais**, ou entrou ou saiu um fenómeno | sim | com publicação anterior: «Atualização», com o que mudou em cada fenómeno; sem ela: completa |
| todos os eventos da situação foram cancelados ou deixaram de aparecer | só se algo da série foi publicado | «A previsão já não mostra…» |
| a situação terminou (`fim` de todos os eventos) | não, sozinho | dá lugar à verificação |
| todos os eventos da situação têm `ev["verif"]` (avaliado pelo estado, não pelo momento) | só se algo da série foi publicado | «Como correu a previsão», com todos os fenómenos |
| aviso oficial do IPMA reencaminhado | **nunca** | — |
| falha (`miss_report`) | não | fica interno |

Uma atualização no Telegram em que nada mudou face ao que o público viu não dá proposta. Uma
subida da Guarda de 64 % para 90 % sem notificação no Telegram dá.

**Comando `/proposta` no bot dos avisos:**

- prepara já uma proposta para cada situação com um evento `confirmado`, mesmo sem áreas
  confirmadas nessa run (o caso de 3 dez), a partir da última run;
- usa as figuras da última run e, se ainda não existirem, gera-as com `render_all`;
- na linha de comandos: `python -m app.alerts proposta <evento> [--sem-envio]`, que com
  `--sem-envio` só escreve a pasta num diretório local, para rever.

**Uma proposta pendente nunca fica com números velhos** (decisão minha):

- **Renovação:** depois de cada run e sempre que mudam os avisos do IPMA para esse fenómeno e
  esses dias (no `ipma_step`), o serviço volta a montar a proposta mais recente que entregou na
  série.
  - Se mudou alguma coisa do que ela mostra, entrega-a com `renovacao: true`. Conta como mudança
    a área principal, a sua probabilidade em 5 pontos ou mais, o nível, as áreas, os dias ou a
    frase do IPMA.
  - O publicador só a aceita se a anterior ainda estiver pendente.
- **Retirada:** se todos os eventos da situação forem cancelados, descartados ou terminarem
  enquanto há uma proposta pendente, o serviço manda ao publicador um pedido `retirar` para a
  série, com o motivo («a previsão deixou de mostrar o evento», «o dia já passou»).
- **Validade:** `valida_ate` é o mais cedo destes dois momentos:
  - 14 h depois da entrega, ou seja, a run seguinte mais uma margem;
  - o fim do último dia da situação, em hora de Lisboa.

### Área principal e número da capa (decisão minha, a partir da publicação de 3 dez)

- **O fenómeno principal** de uma situação com vários é o mais grave. A ordem é:
  1. o nível: vermelho, depois laranja, depois vigilância;
  2. a probabilidade da sua área principal.

  A capa, a tendência e a situação sinóptica são as dele.
- **A área principal:**
  - é a área confirmada com maior probabilidade;
  - se nenhuma estiver confirmada, é a área em vigilância com maior probabilidade (Guarda 64 % a 3
    dez).
- **O número:**
  - é a probabilidade do nível do evento: no vermelho é a de chegar ao vermelho, com
    `cor: vermelho`, e nos outros casos é a de chegar ao laranja, com `cor: laranja`;
  - a cor diz a que critério o número se refere, não que o nível foi confirmado;
  - a legenda diz o critério por extenso.
- **A capa «A previsão baixou»** só aparece numa atualização em que o número desceu face à última
  publicação da série. Mostra o número novo em `cor: neutro` (turquesa), para não soar a alarme.
- **A capa «Como correu»** não tem número grande, para não parecer uma previsão nova. Tem até 4
  linhas curtas em letra grande (`linhas` do publicador):
  - «Publicámos: Guarda 64 % · 3 dez, 8h41»;
  - «IPMA: aviso amarelo»;
  - «Observado: …», quando houver;
  - `cor: neutro`.
- **O `registo` entregue com a proposta** leva, por fenómeno, `{evento, area, numero, nivel,
  dias}`, e diz qual é o principal. Serve para a próxima comparação e para a verificação.

### Imagens (a ficha entregue ao publicador)

**Alerta e atualização:**

1. **Capa:**
   - os fenómenos: um só («Nevoeiro persistente»), ou vários pela ordem de gravidade («Vento
     forte, chuva e agitação marítima»);
   - onde e quando;
   - o número e a cor do fenómeno principal;
   - a legenda, que diz a que fenómeno e área se refere o número;
   - a nota com os avisos do IPMA para esses fenómenos e esses dias, incluindo os amarelos.
2. **Probabilidade:** um mapa por fenómeno, do mais grave para o menos grave. Cada mapa é o da
   região com mais áreas acima do limiar de vigilância.
3. **Como a previsão evoluiu:** a tendência do fenómeno principal, só quando há pelo menos duas
   runs.
4. **Porquê:** uma só situação sinóptica, a do fenómeno principal.

**Limite:** no máximo 10 imagens. Se houver mais fenómenos do que cabem, ficam os mapas dos mais
graves, e os outros aparecem só no texto.

Com um só fenómeno, a ficha é a mesma da publicação aprovada. Os membros por dia e a pluma ficam
para mais tarde.

**Cancelamento e atualização em que o número desceu:** a capa, com a probabilidade nova, e a
tendência.

**Verificação:** uma capa «Como correu» e a tendência.

**Figuras para as redes:**

- nenhuma repete o título que já está no cabeçalho do diapositivo;
- o texto da figura é legível num telemóvel: uns 22 px de altura de letra numa imagem de 1080 de
  largura;
- a tendência e os membros por dia ganham uma versão quase quadrada;
- o construtor escolhe a maneira: um parâmetro de tamanho em `figures.py` ou um corte na ficha.

**Texto alternativo** de cada imagem, com no máximo 300 caracteres e com os mesmos números. Por
exemplo: «Mapa de Portugal continental com a probabilidade de nevoeiro persistente por distrito:
Guarda 64 %, Viseu 26 %, Vila Real 20 %.»

### Texto (modelos por fenómeno, categoria `previsao`)

O texto é montado a partir do evento, com a estrutura do texto aprovado a 3 dez:

1. `{ícone} {Fenómeno} no {onde} · {dia(s) por extenso}`. Numa atualização, «Atualização:» à
   frente.
2. **Uma frase sobre o mecanismo**, fixa e geral por fenómeno, sem diagnosticar o dia: «O
   nevoeiro persistente mantém-se nos vales quando há ar húmido junto ao solo e vento fraco,
   normalmente com um anticiclone por perto.»
3. «Probabilidade de {critério em linguagem simples} (o nível laranja dos critérios do IPMA):»,
   seguida de uma lista das áreas confirmadas e das três primeiras em vigilância, com a
   percentagem.
   - Num evento vermelho, as duas probabilidades: «Guarda 95 %, das quais 40 % no nível
     vermelho».
4. **A evolução:**
   - «Na {área}, a probabilidade subiu de 50 % para 64 % na previsão mais recente.»;
   - entra quando há `prev_p_o` e a mudança chega a 5 pontos; abaixo disso, «manteve-se em …»;
   - numa atualização, a comparação é com a última publicação da série.
5. **Valores esperados** na área principal: mediana e «1 em cada 10 membros acima de …».
   - Entram no vento, na chuva, no calor, no frio, no mar e na neve.
   - Ficam de fora no nevoeiro e na trovoada (decisão minha), porque as horas e o índice
     CAPE × cisalhamento não dizem nada a quem lê.
6. **Os modelos:** «Dos {n} modelos determinísticos que acompanhamos, {k} chegam ao limiar
   ({nomes}), por isso a confiança é {alta | moderada | baixa}.» A confiança é:
   - **alta** com probabilidade ≥ 60 % e pelo menos metade dos modelos;
   - **moderada** com probabilidade ≥ 40 %, que é o caso de 3 dez (64 %, 1 de 3 modelos);
   - **baixa** abaixo disso.
7. **O IPMA:**
   - avisos em vigor para esse fenómeno e esses dias, de todos os níveis, com as áreas e a hora
     de fim («O IPMA tem aviso amarelo de nevoeiro em Bragança e na Guarda até sexta-feira às
     12h.»);
   - sem avisos: «O IPMA ainda não tem avisos de {tipo} para estes dias.»
8. **Nota do fenómeno**, quando existe (nevoeiro, trovoada, chuva em 1 h, neve), em linguagem
   simples. Nevoeiro: «Nota: os modelos não veem os vales onde o nevoeiro se forma. O que se conta
   são os dias seguidos com as condições que o mantêm: ar saturado de madrugada, tarde húmida e
   vento fraco.»
9. **O fecho da categoria `previsao`**, exigido pelo publicador: «Esta é uma previsão da
   isoline.earth e não substitui os avisos oficiais. Acompanhe os avisos do IPMA em ipma.pt.»
10. **Hashtags:**
    - as do fenómeno;
    - #tempo #meteorologia;
    - até 4 distritos;
    - #Portugal.

**Com vários fenómenos** (decisão minha):

1. **A primeira linha** nomeia todos: «🌀 Vento forte, chuva e agitação marítima no Norte e
   Centro · …».
2. **A frase do mecanismo** é só a do fenómeno principal.
3. **Um bloco por fenómeno**, pela ordem de gravidade, com o seu ícone e nome e com os pontos 3 a
   6 acima: probabilidades (até 3 áreas), evolução, valores e modelos.
4. **Uma só frase do IPMA**, com os avisos de todos esses fenómenos.
5. **As notas** dos fenómenos que as têm.
6. **O fecho e as hashtags** juntam tudo, sem repetir e sem passar de 30.

**Se o texto passar de 2200 caracteres,** encurta-se por esta ordem até caber:

1. as frases dos valores dos fenómenos secundários;
2. as frases dos modelos dos fenómenos secundários;
3. as áreas em vigilância.

O bloco do fenómeno principal, a frase do IPMA e o fecho ficam sempre inteiros.

**Numa atualização**, cada bloco diz o que mudou nesse fenómeno («a chuva saiu da previsão», «o
vento subiu para vermelho na Madeira»).

**Variantes:**

- **Cancelamento:** «A previsão de {fenómeno} para {dias} já não mostra o nível laranja.», mais a
  probabilidade nova, a frase do IPMA e o fecho.
- **Verificação:** «Como correu a previsão de {fenómeno} de {dias}».
  - **O que dissemos são os números publicados**, com a hora da publicação, tirados de
    `publicadas.json` (decisão minha): «A 3 de dezembro às 8h41 publicámos 64 % para a Guarda. O
    IPMA teve aviso amarelo, não chegou ao laranja.»
  - Do `verify` vêm só o nível do IPMA e o observado.
  - Os números internos (`fc_p`, `lead_h`) ficam no Telegram, porque o público nunca os viu.
  - A antecedência pública conta-se da primeira publicação até ao primeiro aviso laranja ou
    vermelho do IPMA.
  - Os casos em que falhámos dizem-se com a mesma clareza.

**Regras verificadas pelos testes da Forecast,** antes de chegar ao publicador, que volta a
verificar as da categoria:

- nunca «aviso» nem «alerta» para a nossa previsão;
- no máximo 2200 caracteres e 30 hashtags;
- números com vírgula decimal e « %» com espaço, como na primeira publicação.

### Erros a corrigir nos textos do Telegram

1. **`_official_line`:**
   - conta primeiro os avisos laranja e vermelho, como hoje;
   - se só houver amarelos, escreve «IPMA: aviso amarelo em {áreas} (ainda sem laranja ou
     vermelho).»;
   - sem nenhum aviso, fica a frase atual.
2. **Atualização sem áreas confirmadas:**
   - o cabeçalho passa a «ATUALIZAÇÃO · desceu para vigilância»;
   - o «onde» vem das áreas em vigilância;
   - «Valores previstos» e «Porquê esta certeza» baseiam-se na área em vigilância com maior
     probabilidade, ou saem se não houver nenhuma.

A mensagem real de `nevoeiro-20261201` de 2 dez às 20h28 serve de exemplo nos testes.

### Testes (`backend/tests/test_alerts_social_*.py`)

- **Texto:** um evento de exemplo por fenómeno, a partir do de nevoeiro de 3 dez (vigilância a
  64 %, 1 de 3 modelos), verificado contra a estrutura do texto aprovado e as regras.
- **Forma escolhida:**
  - sem publicação anterior → completa;
  - com publicação → atualização;
  - cancelamento e verificação só com publicação anterior.
- **Renovação:**
  - só com mudança relevante;
  - nunca sem uma proposta entregue na série.
- **Evento vermelho:** número e cor da capa, e as duas probabilidades no texto.
- **Situações:**
  - um temporal com vento, chuva e mar na mesma run dá uma só proposta, com o vento como
    fenómeno principal se for o mais grave;
  - um fenómeno que sai da situação dá uma atualização;
  - um evento novo que se junta mantém a série;
  - uma situação que se divide;
  - texto encurtado por ordem quando passa de 2200 caracteres;
  - no máximo 10 imagens.
- **A proposta entregue** é válida segundo o formato do publicador. Usa o validador do
  publicador, se estiver disponível, ou uma cópia do esquema.
- **Os dois erros do Telegram.**
- **Isolamento:** uma exceção na parte social não impede o `notify` nem o `mark_notified`.

## O que fica ao construtor

- Como as figuras ganham a versão para as redes.
- As listas de hashtags e a redação das frases fixas por fenómeno. O Pedro revê-as nas primeiras
  propostas reais e pode substituir qualquer texto respondendo.
- A organização interna de `social.py`.

## Decisões minhas (para o Pedro confirmar ao ler)

1. As propostas seguintes dependem do que foi mesmo publicado:
   - sem publicação anterior, a proposta é sempre completa;
   - o cancelamento e a verificação só dão proposta se algo da série saiu no Instagram.
2. O «fim» não dá proposta sozinho: só a verificação.
3. Comando `/proposta` no bot dos avisos, para pedir uma publicação num dia sem notificação.
4. As propostas são decididas pelo que o público viu, avaliadas a cada run, e não pelas
   notificações do Telegram. Uma atualização precisa de uma mudança de nível, áreas ou dias, ou
   de 15 pontos na área principal.
   - Uma proposta pendente é renovada quando os números ou os avisos do IPMA mudam.
   - É retirada se o evento desaparecer ou o dia passar.
   - Vale no máximo 14 h.
   - A capa «Como correu» não tem número grande.
5. A área principal é a confirmada com maior probabilidade ou, se não houver nenhuma confirmada,
   a da vigilância, como a 3 dez.
6. Num evento vermelho a capa mostra a probabilidade de vermelho, e o texto dá as duas.
7. A verificação pública cita os números publicados, não os internos.
8. O texto público não usa «aviso» nem «alerta» para a nossa previsão.
9. A frase do mecanismo é fixa e geral por fenómeno.
10. Não há valores (horas, índice) no texto do nevoeiro e da trovoada.
11. Uma situação junta os eventos cujos dias se sobrepõem ou se tocam (até um dia de intervalo),
    quaisquer que sejam as áreas.
    - O fenómeno principal é o mais grave, e a capa, a tendência e a situação sinóptica são as
      dele.
    - Há um mapa de probabilidade por fenómeno.
    - Se o texto for longo demais, encurtam-se primeiro os fenómenos secundários.
