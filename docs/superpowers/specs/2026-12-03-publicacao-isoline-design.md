# Publicação dos alertas na isoline.earth (Instagram) — desenho

Data: 2026-12-03 · Estado: proposta para aprovação · Piloto da marca isoline.earth com o serviço
de avisos (`backend/app/alerts`)

## Intenção

O Pedro criou a marca **isoline.earth** para partilhar nas redes sociais as análises das suas
aplicações. O piloto é o serviço de avisos da Forecast Workstation, porque tem os avisos
meteorológicos. O objetivo, nas palavras dele: **«Pretendo que vão tendo informação e em tempo
útil.»** Quem segue a isoline.earth deve ficar a saber a tempo quando o ensemble aponta para tempo
extremo em Portugal. A informação vem com números concretos e encaminha sempre para o IPMA.

O Pedro nem sempre está ao computador. Por isso a aprovação é feita no telemóvel, pelo mesmo bot
do Telegram que já lhe traz os alertas.

A referência de aspeto e de texto é a primeira publicação, feita à mão a 3 dez 2026:
https://www.instagram.com/p/DgeuQQkoX19/ (nevoeiro, Guarda 64 %). É um carrossel de 4 imagens:

- capa;
- mapa de probabilidade;
- evolução da previsão;
- situação sinóptica.

O texto aprovado está em `~/Projetos/Isoline/publicacoes/2026-12-03-nevoeiro/texto.txt` e as
imagens foram feitas com `~/Projetos/Isoline/publicacoes/fazer_slides.py`.

## Decisões do Pedro

- **Abordagem A, «no serviço».** É o próprio serviço de avisos que prepara a publicação, imagens e
  texto. Depois manda-lha pelo Telegram com os botões **Publicar** e **Não publicar**. Nada é
  publicado sem esse toque.
- **Texto detalhado**, como o da primeira publicação, que ele aprovou («Está bom assim»):
  - números concretos: distritos, dias, probabilidades e valores esperados;
  - linguagem simples;
  - nunca chamar «aviso» ao que é nosso;
  - terminar sempre a apontar para o IPMA (ipma.pt).
- **Uma resposta dele no Telegram, com texto seu, substitui o texto proposto.**
- **O que se publica:**
  - o alerta;
  - as atualizações que mudam o nível, as áreas ou os dias;
  - o fim do evento, com a verificação.
- **Os avisos do próprio IPMA nunca se reencaminham.**
- **O serviço publica pela API oficial do Instagram, através de uma app Meta do Pedro, e não pelo
  Composio** («Sim, app Meta», 3 dez). O Pedro faz essa configuração uma vez.

## Objetivos

- Uma proposta de publicação chega ao Telegram minutos depois de cada alerta ou atualização. Na
  prática isso é por volta das 08h30 e das 20h30, quando acabam as análises das runs 00 e 12 UTC.
- Publicar com um toque. O carrossel fica no ar em menos de um minuto.
- O texto tem o rigor da primeira publicação e cumpre as regras da marca sem o Pedro ter de o
  corrigir.

## Não-objetivos (nesta versão)

- Outras redes: página do Facebook, X `isoline_earth`, Bluesky e LinkedIn. Ficam para depois. O
  desenho separa «preparar a publicação» de «publicar numa rede» para que entrem mais tarde.
- Stories, reels e vídeo.
- Texto escrito por um modelo de linguagem dentro do serviço. O texto sai de modelos fixos
  preenchidos com os números, e o Pedro reescreve-o quando quiser, respondendo no Telegram.
- Agendar publicações e responder a comentários.

## Anti-objetivos (falharia mesmo que funcionasse)

- Publicar alguma coisa sem o «Publicar» do Pedro. Isto inclui:
  - depois de um reinício;
  - com um toque duplo;
  - com o botão de uma proposta antiga.
- Uma publicação que pareça um aviso oficial, ou que contradiga o IPMA sem o dizer.
- Imagens tornadas públicas antes da aprovação.
- A parte das redes atrasar ou estragar os alertas do Telegram. Uma falha da parte social nunca
  chega ao ciclo dos avisos.
- Ver ou guardar a palavra-passe do Instagram. Os tokens ficam só no porta-chaves do sistema.
- Várias propostas do mesmo evento à espera de resposta ao mesmo tempo.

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
  - quando um evento confirmado acaba ou é cancelado e os seus dias já foram verificados, gera
    `event_report(ev, …)` e guarda-o em `ev["verif"]`;
  - os registos por dia ficam em `verif/days/<dia>.json`.
- **Telegram** (`telegram.py`):
  - `call`, `send_text` e `send_photos` (álbuns);
  - o token está no porta-chaves (`keyring`, serviço `forecast-workstation`);
  - `listen()` lê `getUpdates` só com `allowed_updates=["message"]`;
  - responde a `/estado` e `/ajuda`, e só à conversa configurada.
- **Figuras** (`figures.render_all`):
  - são geradas só quando há notificação e ficam em `figs/<evento>/<AAAAMMDDHH>/`;
  - tamanhos atuais: `prob_*` 1638×1858, `valor_alto` 1638×1858, `membros_dia` 1150×960,
    `tendencia` 1150×420, `modelos` ~2000×2350, `sinoptico` 1638×1365;
  - a `tendencia` é demasiado larga para um telemóvel.
- **Publicação manual de 3 dez**, todos os passos já provados:
  - `fazer_slides.py` faz uma capa escura com a marca e diapositivos claros com cada figura num
    cartão branco (1080×1350 JPEG);
  - as imagens ficam no repositório público `pedrotildes/isoline-media`, com clone em
    `~/Projetos/Isoline/isoline-media`, servidas por `raw.githubusercontent.com` (`image/jpeg`);
  - a publicação passou pelas ferramentas do Composio, que são um invólucro da API do Instagram:
    um contentor por imagem com texto alternativo, um contentor de carrossel com o texto e a
    publicação final.
- **Dois erros nos textos do Telegram**, vistos a 2 dez:
  - a linha do IPMA sai «IPMA: aviso .» quando só há avisos amarelos (`_official_line`);
  - uma atualização que desce para vigilância continua a dizer «ATUALIZAÇÃO LARANJA», com o
    «onde» vazio e as secções «Valores previstos» e «Porquê esta certeza» vazias.

## Abordagens consideradas

**Quem faz a publicação**

- **A — no serviço, com aprovação por botões no Telegram (escolhida pelo Pedro).** A proposta é
  feita logo a seguir à notificação e está pronta quando ele pega no telemóvel. O texto vem de
  modelos fixos, menos livre do que um texto escrito à mão, mas ele pode substituí-lo.
- **B — o serviço só exporta (figuras e dados do evento), e o Pedro pede a publicação ao Claude
  numa sessão, como a 3 dez.** O texto é mais livre, mas é preciso uma sessão aberta e não chega
  «em tempo útil».
- **C — um processo à parte, só da isoline, com um bot próprio que lê as exportações do serviço.**
  Deixa a marca fora do repositório da Forecast, mas são dois processos e dois bots, mais peças
  para manter.

**Com que credencial o serviço publica sem o Claude** (o Pedro escolheu a app Meta):

- **API oficial do Instagram (com início de sessão do Instagram), numa app Meta do próprio
  Pedro: a escolhida.**
  - O serviço chama diretamente `graph.instagram.com`, com as mesmas chamadas que o Composio fez
    a 3 dez.
  - O token de longa duração vale 60 dias e o serviço renova-o sozinho. Fica no porta-chaves.
  - Custa ao Pedro uma configuração de uns 15 minutos em developers.facebook.com, feita uma vez.
  - Não envolve terceiros nem tem custos.
- **API do Composio com uma chave de API.** São as mesmas chamadas através de um intermediário.
  Está por confirmar que uma chave criada pelo Pedro chega à ligação feita pelo conector do
  Claude (`instagram_lill-sext`), e junta mais uma conta e mais uma dependência.

## Desenho

### Fluxo

1. `notify()` manda o alerta ao Telegram como hoje, sem alterações e primeiro.
2. Se a parte social estiver configurada e ativa e o tipo for publicável (ver abaixo), o serviço
   prepara uma **proposta**:
   - os diapositivos;
   - o texto;
   - o texto alternativo de cada imagem.

   Guarda tudo em `ALERTS_DIR/social/<id>/` (`post.json` e os JPEG). O `id` tem a forma
   `<evento>-<AAAAMMDDHH>-<tipo>`.
3. Manda ao Telegram, sem som:
   - um álbum com os diapositivos;
   - uma mensagem «📣 Proposta para a isoline.earth» com o texto proposto e dois botões,
     **✅ Publicar** e **✖️ Não publicar**.
4. O Pedro responde:
   - **Publicar** → a proposta passa a `a_publicar` → imagens para o repositório público →
     publicação no Instagram → a mensagem da proposta é editada para «✅ Publicado: <link>» e
     perde os botões.
   - **Não publicar** → a proposta passa a `recusada` e a mensagem fica «Não publicado», sem
     botões.
   - **Responder à mensagem da proposta com texto** → esse texto passa a ser o texto da
     publicação. O serviço manda uma nova mensagem de proposta com o texto novo e os botões, e
     tira os botões à anterior. Um texto com mais de 2200 caracteres ou mais de 30 hashtags é
     recusado, com o motivo.
5. **Substituição e validade:**
   - uma proposta nova do mesmo evento substitui a que está pendente, cuja mensagem fica
     «Substituída por uma proposta mais recente», sem botões;
   - uma proposta pendente expira 18 h depois de criada, porque a previsão já é outra (decisão
     minha, ajustável em `config.json`).
6. **Comando `/proposta`** (decisão minha): prepara já uma proposta para cada evento confirmado,
   a partir da última run.
   - Conta mesmo que, nessa run, nenhuma área esteja confirmada. Esse é o caso de 3 dez: o evento
     `nevoeiro-20261201` estava `confirmado`, com o nível `None`, e a Guarda tinha 64 % em
     vigilância.
   - Serve para dias como 3 dez, em que a probabilidade subiu (Guarda 50 % → 64 %) sem que o
     serviço mandasse notificação.
   - Usa as figuras da última run. Se ainda não existirem, gera-as com `render_all`.
7. **Uma proposta pendente nunca fica com números velhos** (decisão minha).
   - **A cada run analisada**, mesmo sem notificação, o serviço olha para cada proposta
     pendente:
     - se mudou alguma coisa do que ela mostra, é substituída por uma proposta nova, sem som;
       conta como mudança a área principal, a sua probabilidade em 5 pontos ou mais, o nível, as
       áreas ou os dias;
     - se o evento acabou ou foi descartado, a proposta expira;
     - se nada mudou, fica como está.
   - **No momento de «Publicar»**, o serviço volta a comparar a proposta com a última run. Se os
     números já mudaram, não publica: responde «Os números mudaram com a run de …» e manda a
     proposta nova.
   - Só as propostas **pendentes** se renovam assim. Uma proposta recusada ou expirada não volta
     sozinha. As propostas novas só nascem de uma notificação ou de `/proposta`.

### O que dá proposta

**As publicações seguintes dependem do que foi mesmo publicado** (decisão minha). O público só
conhece o que saiu no Instagram, por isso:

- **O registo:** o serviço guarda, por evento, as publicações feitas (`ALERTS_DIR/social/eventos.json`).
  Cada uma leva:
  - o id e o tipo;
  - o link e a hora;
  - a área principal;
  - o número mostrado e o nível.
- **Publicações feitas à mão** (como a de 3 dez) entram no registo com
  `python -m app.alerts registar-publicacao <evento> <link> <área> <número>`. A de 3 dez fica
  registada na implementação.
- **Nada publicado ainda sobre o evento:**
  - qualquer proposta tem a forma completa, nunca «Atualização»;
  - o cancelamento e a verificação não dão proposta, porque não há a quem corrigir nem que
    verificar.
- **Já há publicação:**
  - as atualizações comparam com a última publicação («subiu de 64 % para 80 %»);
  - o cancelamento dá proposta;
  - a verificação dá proposta, tanto num evento terminado como num cancelado.

| Notificação | Proposta? | Forma |
|---|---|---|
| `alerta` | sim | publicação completa |
| `atualizacao` | sim | «Atualização», com o que mudou desde a última publicação; sem publicação anterior, completa |
| `cancelamento` | só se algo do evento foi publicado | «A previsão já não mostra…»: honestidade com quem viu a publicação |
| `fim` | não, sozinho | dá lugar à verificação |
| verificação de um evento terminado ou cancelado (`ev["verif"]` criado) | só se algo do evento foi publicado | «Como correu a previsão» |
| aviso oficial do IPMA reencaminhado | **nunca** | — |
| falha (aviso do IPMA sem alerta, `miss_report`) | não | fica interno |

Os tipos publicáveis estão em `config.json`, em `social.tipos`.

**A área principal e o número da capa** (decisão minha, a partir da publicação aprovada de 3 dez):

- **A área principal:**
  - é a área confirmada com maior probabilidade;
  - se nenhuma estiver confirmada, é a área em vigilância com maior probabilidade, como a Guarda
    com 64 % a 3 dez.
- **O número:**
  - é a probabilidade do nível do evento: no vermelho é a probabilidade de chegar ao vermelho,
    escrita a vermelho, e nos outros casos é a de chegar ao laranja, escrita a laranja;
  - a cor diz a que critério a probabilidade se refere, não que o nível foi confirmado;
  - a legenda diz o critério por extenso;
  - num evento vermelho, o texto dá as duas probabilidades («Guarda 95 %, das quais 40 % no
    nível vermelho»), como o Telegram já faz.
- **A capa «A previsão baixou»** só aparece numa atualização em que o número desceu face à última
  publicação.

### Diapositivos (carrossel 1080×1350, JPEG)

O desenho de `fazer_slides.py` passa para o serviço (`app/alerts/social/slides.py`):

- capa escura com a marca;
- diapositivos claros com cabeçalho, figura num cartão branco e rodapé «Não é um aviso oficial ·
  ipma.pt»;
- as mesmas cores da marca (escuro `#0B1B2E`, turquesa `#5CC8C0`, níveis laranja `#F0763A`,
  vermelho `#E0403A` e amarelo `#F2C14E`);
- a mesma letra, Avenir Next, uma letra do sistema do macOS (o serviço só corre em macOS);
- o ícone da marca é copiado para dentro do pacote (`app/alerts/social/assets/`) para a Forecast
  não depender de um caminho noutro projeto.

**Alerta e atualização**, até 5 imagens:

1. **Capa:**
   - o fenómeno;
   - onde e quando;
   - o número grande, que é a maior probabilidade de chegar ao laranja nas áreas confirmadas, na
     cor do nível;
   - uma legenda em linguagem simples («de probabilidade de o nevoeiro durar 72 horas seguidas no
     distrito da Guarda, o nível laranja dos critérios do IPMA»);
   - uma caixa com a situação do IPMA para esse fenómeno, incluindo os avisos amarelos.
2. **Probabilidade:** o mapa da região com mais áreas confirmadas.
3. **Como a previsão evoluiu:** a tendência, só quando há pelo menos duas runs.
4. **Porquê:** a situação sinóptica.
5. Facultativo: **valores**, com os membros por dia ou a pluma no vento e na chuva. Fica de fora
   na primeira versão para manter a forma aprovada.

**Atualização que desce para vigilância e cancelamento:** capa «A previsão baixou» ou «A previsão
já não mostra…», com a probabilidade nova, seguida da tendência.

**Verificação:** a capa «Como correu» resume:

- a nossa probabilidade;
- o que o IPMA emitiu (incluindo o amarelo);
- o observado, quando houver estações.

A seguir vem a tendência.

**Figuras para as redes:**

- nenhuma figura repete o título que já está no cabeçalho do diapositivo;
- o texto da figura é legível num telemóvel: pelo menos uns 22 px de altura de letra numa imagem
  de 1080 de largura;
- a tendência (hoje 1150×420) e os membros por dia passam a ter também uma versão quase quadrada;
- o construtor escolhe a maneira: um parâmetro de tamanho nas funções de `figures.py` ou um corte
  configurável.

### Texto da publicação (modelos por fenómeno)

O texto é montado a partir do evento, com a estrutura do texto aprovado a 3 dez:

1. `{ícone} {Fenómeno} no {onde} · {dia(s) por extenso}`. Numa atualização, «Atualização:» à
   frente.
2. **Uma frase sobre o mecanismo**, fixa por fenómeno e geral, sem diagnosticar o dia: «O
   nevoeiro persistente mantém-se nos vales quando há ar húmido junto ao solo e vento fraco,
   normalmente com um anticiclone por perto.» Sai sempre igual para o mesmo fenómeno.
3. «Probabilidade de {critério em linguagem simples} (o nível laranja dos critérios do IPMA):»,
   seguida de uma lista das áreas confirmadas e das três primeiras em vigilância, com a
   percentagem («• Guarda 64 %»).
4. **A evolução:**
   - «Na {área}, a probabilidade subiu de 50 % para 64 % na previsão mais recente.»;
   - entra quando há `prev_p_o` e a mudança chega a 5 pontos; abaixo disso, diz «manteve-se em
     …».
5. **Valores esperados** na área principal: mediana e «1 em cada 10 membros acima de …»,
   usando os dados de `_values_line`.
   - Entram no vento, na chuva, no calor, no frio, no mar e na neve.
   - Ficam de fora no nevoeiro e na trovoada (decisão minha): as horas e o índice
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
8. **Nota do fenómeno**, quando existe (nevoeiro, trovoada, chuva em 1 h, neve). É a mesma ideia
   da nota em itálico do Telegram, em linguagem simples. Nevoeiro: «Nota: os modelos não veem os
   vales onde o nevoeiro se forma. O que se conta são os dias seguidos com as condições que o
   mantêm: ar saturado de madrugada, tarde húmida e vento fraco.»
9. **Fecho fixo:** «Esta é uma previsão da isoline.earth e não substitui os avisos oficiais.
   Acompanhe os avisos do IPMA em ipma.pt.»
10. **Hashtags:**
    - as do fenómeno (#nevoeiro, #ventoforte, …);
    - #tempo #meteorologia;
    - até 4 distritos;
    - #Portugal;
    - nunca mais de 30.

**Regras verificadas por testes:**

- o texto público nunca usa «aviso» nem «alerta» para a previsão da isoline (decisão minha:
  «alerta» também soa a oficial); «aviso» só aparece ligado ao IPMA;
- o fecho e «ipma.pt» estão sempre presentes;
- o texto tem no máximo 2200 caracteres;
- os números saem com vírgula decimal e « %» com espaço, como na primeira publicação.

**Variantes:**

- **Cancelamento:** «A previsão de {fenómeno} para {dias} já não mostra o nível laranja.», mais a
  probabilidade nova, a frase do IPMA e o fecho.
- **Verificação:** «Como correu a previsão de {fenómeno} de {dias}». Por área, diz:
  - a probabilidade que demos e com quanta antecedência;
  - o nível do aviso do IPMA;
  - o observado, quando há.

  O que se diz que previmos são **os números publicados** (decisão minha), com a hora da
  publicação: «A 3 de dezembro às 8h41 publicámos 64 % para a Guarda. O IPMA teve aviso amarelo,
  não chegou ao laranja.»

  Os números internos da verificação ficam no Telegram, porque o público nunca os viu:
  - `fc_p` é o máximo de todas as runs (86 % na Guarda a 2 dez);
  - `lead_h` é contado a partir do alerta privado.

  A antecedência pública conta-se da primeira publicação até ao primeiro aviso laranja ou
  vermelho do IPMA. Do `verify` vêm só o nível do IPMA (`ipma`) e o observado (`obs`). Os casos
  em que falhámos dizem-se com a mesma clareza.

**Texto alternativo** de cada imagem, com no máximo 300 caracteres e gerado com os mesmos números.
Exemplo: «Mapa de Portugal continental com a probabilidade de nevoeiro persistente por distrito:
Guarda 64 %, Viseu 26 %, Vila Real 20 %.»

### Publicação no Instagram (`app/alerts/social/instagram.py`)

- **API:** Instagram API com início de sessão do Instagram (`graph.instagram.com`). A publicação
  faz-se assim:
  1. um contentor por imagem (`image_url`, `is_carousel_item=true`, `alt_text`);
  2. o contentor do carrossel (`children`, `caption`);
  3. esperar que o estado seja `FINISHED`;
  4. `media_publish`;
  5. ler o `permalink`.
- **Credenciais:**
  - o token de utilizador de longa duração fica no porta-chaves (serviço `forecast-workstation`,
    conta `instagram-isoline`);
  - o `user_id` e o nome da conta ficam em `ALERTS_DIR/social.json`, que não leva segredos.
- **`python -m app.alerts configurar-instagram`:**
  - explica os passos;
  - pede o token sem o mostrar (`getpass`);
  - confirma com `GET /me` que a conta é **isoline.earth** e recusa qualquer outra;
  - não publica nada.
- **Antes de cada publicação** confirma outra vez que a conta é isoline.earth.
- **Renovação:** quando o token passa de 30 dias, o serviço renova-o (`refresh_access_token`). Se
  a renovação falhar, manda ao Pedro uma mensagem com o que fazer.
- **O Pedro faz uma vez**, uns 15 minutos, com instruções passo a passo na altura:
  - criar uma app em developers.facebook.com, com a conta dele;
  - juntar o produto Instagram com início de sessão do Instagram;
  - associar a conta isoline.earth;
  - gerar o token e colá-lo no `configurar-instagram`.

### Imagens públicas (`app/alerts/social/media.py`)

- **Só depois de «Publicar»:**
  - copia os JPEG para `<clone>/<id>/`;
  - faz commit e `git push` para `pedrotildes/isoline-media`.
- **O clone** é `~/Projetos/Isoline/isoline-media` por omissão (`social.repositorio` em
  `config.json`).
- **Credenciais do git:** o push usa as credenciais que já existem (o `osxkeychain` com a conta
  `pedrotildes`).
- **Ambiente do agente:** o `PATH` do agente de arranque já inclui `/opt/homebrew/bin`. Falta
  testar o push a partir do agente `launchd`, e fica como primeiro passo da implementação.
- **Endereço de cada imagem:**
  `https://raw.githubusercontent.com/pedrotildes/isoline-media/main/<id>/<ficheiro>`.
- **Antes de criar os contentores**, o serviço espera até 2 minutos que cada endereço responda
  200 com `image/jpeg`.
- **Se falhar** (clone em falta, push recusado, endereço sem resposta), a publicação falha com uma
  mensagem clara e um botão **Tentar de novo**.

### Estado, aprovação e robustez

- **Estado de cada proposta:** `ALERTS_DIR/social/<id>/post.json` guarda:
  - o evento, o tipo e a run;
  - quando foi criada;
  - o estado: `pendente`, `a_publicar`, `publicada`, `recusada`, `substituida`, `expirada` ou
    `falhou`;
  - o texto, os textos alternativos e as imagens;
  - os ids das mensagens do Telegram;
  - o `media_id` e o `permalink`;
  - o último erro.

  O estado escreve-se no disco **antes** de cada ação.
- **Os botões:**
  - trazem `callback_data` `pub:<id>`, `nao:<id>` e `rep:<id>` (tentar de novo), com no máximo 64
    bytes;
  - só contam se vierem da conversa configurada;
  - num estado que já não é `pendente` (ou `falhou`, para o «tentar de novo») respondem só com
    `answerCallbackQuery` («Já publicado», «Já não está disponível») e não fazem mais nada.
- **`listen()`:**
  - passa a pedir `allowed_updates=["message", "callback_query"]`;
  - responde logo ao botão («A publicar…»);
  - faz a publicação numa tarefa à parte, para continuar a ler o Telegram.
- **Reinício a meio:**
  - uma proposta encontrada em `a_publicar` ao arrancar passa a `falhou` e o Pedro recebe o botão
    **Tentar de novo**;
  - o serviço nunca volta a publicar sozinho;
  - antes de tentar de novo, vê as últimas publicações da conta e, se uma tiver o mesmo texto,
    marca a proposta como `publicada` com esse link, para não haver duplicados.
- **Isolamento:**
  - todo o código social corre dentro de `try/except` e só escreve no registo;
  - a proposta prepara-se depois de o alerta seguir para o Telegram, por isso os alertas nunca
    esperam por ela.
- **Som:** as propostas seguem sem som, nunca como urgentes.
- **Configuração** (`config.json`):

  ```json
  "social": {
    "ativo": true,
    "tipos": ["alerta", "atualizacao", "cancelamento", "verificacao"],
    "expira_h": 18,
    "repositorio": "~/Projetos/Isoline/isoline-media"
  }
  ```

  Sem o `configurar-instagram` feito, a parte social não faz nada. Assim a Forecast continua a
  funcionar igual para quem não tem a isoline.
- **Comandos de linha:**
  - `python -m app.alerts proposta <evento> [--sem-envio]` prepara uma proposta e, com
    `--sem-envio`, só a escreve no disco, para rever;
  - `python -m app.alerts estado` passa a mostrar as propostas pendentes.

### Erros a corrigir nos textos do Telegram

1. **`_official_line`:**
   - conta primeiro os avisos laranja e vermelho, como hoje;
   - se só houver amarelos, escreve «IPMA: aviso amarelo em {áreas} (ainda sem laranja ou
     vermelho).»;
   - sem nenhum aviso, fica a frase atual.
2. **Atualização sem áreas confirmadas** (o nível desceu para vigilância):
   - o cabeçalho passa a «ATUALIZAÇÃO · desceu para vigilância»;
   - o «onde» vem das áreas em vigilância;
   - «Valores previstos» e «Porquê esta certeza» baseiam-se na área em vigilância com maior
     probabilidade, ou saem se não houver nenhuma;
   - a linha do IPMA mantém-se.

Os dois casos ficam cobertos por testes. A mensagem do evento `nevoeiro-20261201` de 2 dez às
20h28 serve de exemplo real.

### Testes (`backend/tests/test_alerts_social_*.py`)

- **Texto:** um evento de exemplo por fenómeno, a partir do de nevoeiro de 3 dez, verificado
  contra:
  - a estrutura do texto aprovado;
  - as regras (sem «aviso»/«alerta» para a nossa previsão, fecho presente, no máximo 2200
    caracteres, no máximo 30 hashtags, vírgula decimal).
- **Diapositivos:** 1080×1350, JPEG, menos de 8 MB, proporção 4:5.
- **Aprovação:**
  - dois toques em Publicar;
  - botão de uma proposta substituída;
  - resposta com texto novo;
  - texto demasiado longo;
  - reinício em `a_publicar`;
  - expiração.
- **Instagram e repositório:** com `httpx` e `subprocess` simulados (contentores, espera por
  `FINISHED`, conta errada recusada, renovação do token).
- **Erros dos textos do Telegram:** os dois casos acima.
- **Ensaio real:**
  1. uma proposta com `--sem-envio`;
  2. uma proposta no Telegram com o botão Não publicar;
  3. uma única publicação real, só com o «sim» do Pedro.

## O que fica ao construtor

- A organização exata dos módulos dentro de `app/alerts/social/`.
- Como as figuras ganham a versão para as redes (um parâmetro ou um corte).
- A versão da API do Graph e os intervalos de espera.
- O aspeto exato das mensagens de proposta no Telegram.
- As listas de hashtags e a redação final das frases fixas por fenómeno. O Pedro revê-as nas
  primeiras propostas reais e pode substituir qualquer texto respondendo.

## Decisões minhas (para o Pedro confirmar ao ler)

1. As publicações seguintes dependem do que foi mesmo publicado:
   - sem publicação anterior, a proposta é sempre completa;
   - o cancelamento e a verificação só dão proposta se algo do evento saiu no Instagram.
2. O «fim» não dá proposta sozinho: só a verificação.
3. Comando `/proposta` para pedir uma publicação num dia sem notificação.
4. Uma proposta pendente renova-se a cada run em que os números mudem, e nunca é publicada com
   números velhos. Expira quando o evento acaba ou ao fim de 18 h.
5. A área principal é a confirmada com maior probabilidade ou, se não houver nenhuma confirmada,
   a da vigilância, como a 3 dez.
6. Num evento vermelho a capa mostra a probabilidade de vermelho, e o texto dá as duas.
7. A verificação pública cita os números publicados, não os internos.
8. O texto público não usa «aviso» nem «alerta» para a nossa previsão.
9. A frase do mecanismo é fixa e geral por fenómeno. Não é escrita por IA para cada dia.
10. Não há valores (horas, índice) no texto do nevoeiro e da trovoada.
11. As imagens só vão para o repositório público depois de «Publicar».
