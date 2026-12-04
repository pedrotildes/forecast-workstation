# Ondulação na Forecast Workstation — desenho

Data: 2026-12-04. Pedido do utilizador: «Mapas de ondulação com período e direção para as
publicações» (isoline.earth). Opção escolhida: **B** — nos Mapas *e* nas publicações
automáticas de agitação marítima. Abordagem escolhida: **1** — as ondas passam a ser campos
canónicos dos modelos GFS e ECMWF IFS.

## Porquê

A isoline.earth publica as situações de agitação marítima detetadas pelo serviço de avisos,
mas o mapa do carrossel para «mar» é hoje o de precipitação/pressão/vento (`sfc_precip`): não
mostra as ondas. O que explica o perigo de uma situação de mar ao público — ondulação longa de
noroeste com período de 16 s, ondulação de sueste no Algarve — é a altura **com** o período e a
direção. A Workstation, por sua vez, não tem nenhum produto de ondas: as publicações feitas à
mão (como a do fim de semana de 5–6/12) também não os podem usar.

## Objetivos

1. Separador «Mapas»: grupo novo **«Mar»** com mapas de ondulação para o GFS e o ECMWF IFS,
   com animação, regiões, guardar figura e Comparar a funcionar como nos outros produtos.
2. Publicações automáticas: o slide «sinoptico» das situações cujo fenómeno principal é «mar»
   passa a ser o mapa de ondas (altura + direção + período), com subtítulo próprio.
   As figuras do Telegram para «mar» (que usam a mesma função) mudam com ele.
3. As ondas ficam disponíveis como qualquer outro campo: construtor de camadas, Receitas
   (`campos`), arquivo de Casos para eventos novos.

## Não objetivos (ficam para depois, se o utilizador quiser)

- Meteogramas de ondas em pontos da costa.
- Ondas do ERA5 para os estudos de caso históricos (Leslie, Ophelia, Kristin…).
- Separação ondulação de fundo / vaga do vento (só o GFS-Wave a tem; o IFS Open Data não).
- Mapas de probabilidade do ensemble de ondas nos Mapas.
- ICON-EU e AIFS: não têm ondas; os produtos «Mar» dizem que o modelo não tem o campo.
- Qualquer mudança ao detetor de agitação marítima (`app/alerts/waves.py`): está em produção e
  fica igual, com a sua própria cache.

## Anti-objetivos

- Partir o serviço de avisos ou o motor da isoline.earth, que correm a partir do `main`.
- Um mapa para as redes ilegível no telemóvel (setas a mais, linhas a mais).
- Misturar runs: um mapa de ondas é sempre do mesmo run do modelo escolhido.

## Restrições

- Trabalho num worktree/ramo à parte; o `main` só muda com aprovação explícita (merge), e
  depois do merge o agente `local.forecast-workstation.alerts` é reiniciado.
- Português europeu em toda a interface e textos.
- Tudo o que já existe continua igual (mapas, presets, cortes, sondagens, avisos, Receitas).
- Testes pytest + node e CI (macOS e Windows) verdes; versão seguinte 1.10.0, release só com
  aprovação.

## Abordagens consideradas

1. **Ondas como campos canónicos do GFS e do IFS** (escolhida). Cada modelo passa a saber ir
   buscar os campos de ondas ao seu produto de ondas; os presets do grupo «Mar» usam as
   camadas que já existem (`fill`, `contour`, `vectors`). Tudo o resto vem por arrasto e as
   publicações usam o mesmo desenho que a aplicação. Custo: mexe no núcleo dos modelos.
2. **Módulo de ondas à parte** (rejeitada). Mais rápido, mas sem animação/Comparar/arquivo e com
   um aspeto diferente dos outros mapas.

## Dados

Campos canónicos novos (nível 0):

| nome  | significado                                   | unidades | IFS (Open Data, stream `wave`) | GFS-Wave (NOMADS `filter_gfswave.pl`) |
|-------|-----------------------------------------------|----------|-------------------------------|----------------------------------------|
| `swh` | altura significativa das ondas (Hs)           | m        | `swh`                          | `HTSGW`                                |
| `wdir`| direção **de onde vêm** as ondas (náutica)    | °        | `mwd` (direção média)          | `DIRPW` (onda dominante)               |
| `wper`| período da onda dominante                     | s        | `pp1d` (período de pico)       | `PERPW` (onda dominante)               |

- Verificado em 2026-12-04: o stream `wave` do IFS publica `swh mwd mwp pp1d mp2 …` para os
  runs 00/12Z, de 3 em 3 h até +144 h e de 6 em 6 h até +360 h; o GFS-Wave 0,25° publica
  `HTSGW DIRPW PERPW …` nos 4 ciclos diários.
- Runs 06/18Z do IFS: o construtor verifica se há stream de ondas (`scwv`) nesses runs; se não
  houver, os produtos «Mar» desse run dizem «sem ondas neste run (só 00/12 UTC)» — nunca se
  vai buscar outro run.
- Os campos de ondas não têm valores em terra nem junto à costa (NaN): o preenchimento fica
  em branco em terra, sobre o fundo do mapa.
- Derivado novo para as setas: `wavedir` = vetor unitário **para onde vão** as ondas
  (a partir de `wdir`), para a camada `vectors`.

## Mapas (grupo «Mar»)

1. **«Ondas: altura, direção e período»** (`ondas`) — o das publicações.
   - Preenchimento: Hs, escala de 0,5 a 12 m (prolonga a escala `WAVE_FILL` das figuras dos
     avisos, para que os 5 e 7 m caiam nas mesmas cores).
   - Linhas: período da onda dominante, de 2 em 2 s a partir de 8 s, finas, com rótulo «12 s».
   - Setas: direção de propagação, todas do mesmo comprimento, rarefeitas para a região
     (como as barbelas), escuras com contorno claro para se lerem sobre qualquer cor.
2. **«Ondas: período e direção»** (`ondas_periodo`) — preenchimento do período (escala de
   4 a 20 s, destaca a ondulação longa), linhas de Hs (2, 3, 4, 5, 7, 9 m) e as mesmas setas.

Construtor de camadas: `swh` e `wper` como preenchimento/linhas, `wavedir` como setas.

Regiões: todas as do Atlântico funcionam; Mediterrâneo também (o GFS-Wave e o IFS cobrem-no).

## Publicações e figuras dos avisos

- `figures.synoptic_preset({"phen": "mar"})` passa de `sfc_precip` para `ondas`; o instante e
  a região continuam a ser os de hoje (pico na área mais exposta; região «nea»).
- `frases.SUBTITULO_SINOPTICO["ondas"] = "Altura, direção e período das ondas (ECMWF IFS)"`.
- Se o mapa de ondas falhar (campo indisponível), o slide cai para o `sfc_precip` de hoje: a
  proposta nunca perde o slide por causa das ondas.
- O mapa das redes tem de se ler no telemóvel: as setas e linhas do preset `ondas` são
  rarefeitas na região «nea»; o utilizador vê o slide real antes do merge.

## Arquivo (Casos) e Receitas

- Eventos arquivados a partir desta versão guardam `swh`, `wdir` e `wper` (como foi feito com
  os níveis do IVT: só eventos novos). Eventos antigos: os produtos «Mar» dizem que o arquivo
  não tem ondas.
- Receitas: `receita.campos(["swh", "wdir", "wper"], …)` passa a funcionar; o `_LEIA-ME.txt`
  das Receitas ganha uma linha sobre os nomes.

## Verificação

- Testes de unidade: mapeamento dos nomes por modelo, conversão de direção para vetor
  (90° de onde vêm → setas para oeste), NaN em terra, presets registados, «Mar» indisponível
  no ICON-EU/AIFS, fallback do slide para `sfc_precip`.
- Verificação real: mapas `ondas` e `ondas_periodo` do GFS e do IFS, região «nea» e «portugal»,
  vistos na aplicação e mostrados ao utilizador; uma proposta de ensaio para «mar»
  (`python -m app.alerts proposta … --sem-envio`) com o slide novo.

## Pormenores decididos depois da revisão

- **Run do slide «mar»**: o mapa de ondas usa o run mais recente do IFS *que tenha ondas*
  (00/12 UTC, ou 06/18 se o stream `scwv` existir); o mapa inteiro é desse run. O cabeçalho
  do mapa diz o modelo e o run; o subtítulo do slide diz o modelo e segue o mapa que saiu
  de facto (o das ondas ou, no recurso, o `sfc_precip`). Só se esse também falhar é que o
  slide cai para o `sfc_precip`.
- **Runs e passos nos Mapas**: as listas de runs e passos continuam as do modelo; um passo
  ou run sem ondas dá `FieldUnavailable` com mensagem clara (como os outros campos em falta).
  Os presets «Mar» não se escondem.
- **Onde entra o código**: um módulo partilhado novo para ir buscar as ondas (IFS stream de
  ondas por pedido de intervalo do índice; GFS-Wave pelo filtro NOMADS), chamado pelo
  `fetch` normal de cada modelo, para que as travas, a cache e o arquivo funcionem como nos
  outros campos. O código de `alerts/waves.py` é copiado, não mexido.
- **Grelhas**: os presets «Mar» só usam campos de ondas (todos na mesma grelha de ondas do
  modelo); se o desenho de camadas assumir a grelha atmosférica, regrelha-se para ela, com
  NaN em terra mantido. Contornos e setas ignoram os NaN (sem extrapolar para terra).
- **Setas**: interpola-se/rarefaz-se o vetor unitário `wavedir`, nunca o ângulo.
- **Arquivo**: mesmos runs e passos que os outros campos; «sem ondas» é um estado normal
  (não é erro); guardam-se só `swh`, `wdir`, `wper`.
- **Legendas**: como nos outros mapas, o título traz o modelo; a legenda diz «período da onda
  dominante (s)» e «direção de propagação».
- **Comparar**: diferenças de `swh` entre modelos seguem o mesmo caminho dos outros campos.

## O que fica ao construtor

- Onde exatamente entram os campos de ondas em cada classe de modelo (pedido separado ao
  produto de ondas, cache própria em `GRIB_CACHE`).
- A densidade das setas por região e o espaçamento dos rótulos do período.
- Nomes internos dos presets e das variáveis derivadas, desde que os nomes mostrados sejam os
  de cima.

## Decisões minhas (para o utilizador confirmar ao ler)

- Nomes canónicos `wdir`/`wper` (genéricos), e não `mwd`/`pp1d`, porque os dois modelos medem
  coisas ligeiramente diferentes (direção média vs. da onda dominante); a legenda diz
  «período da onda dominante» e «direção de propagação».
- Dois presets, não três; o das publicações é o `ondas`.
- Setas de comprimento fixo (a altura já está na cor).
- Eventos antigos do arquivo ficam sem ondas.
- O slide «mar» pode usar um run de ondas até ~12 h mais antigo do que o dos outros mapas
  atmosféricos, para não cair tantas vezes para o mapa de precipitação.
