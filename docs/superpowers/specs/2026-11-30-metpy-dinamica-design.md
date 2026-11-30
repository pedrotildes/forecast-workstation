# MetPy — frente 1: dinâmica nos Mapas e nos Cortes — desenho

Data: 2026-11-30 · Estado: proposta para aprovação · Primeira de três frentes de integração
do MetPy (1 dinâmica · 3 receitas · 2 observações à superfície, por esta ordem)

## Intenção

O utilizador usa há algum tempo o **MetPy** (Unidata) em ficheiros soltos, muitos inspirados
nos vídeos «MetPy Mondays», e quer vê-lo **integrado na aplicação**. Esta primeira frente leva
para os Mapas e para os Cortes verticais as grandezas dinâmicas que esses exemplos ensinam a
calcular — Q-vectors, frontogénese, vento ageostrófico, advecção de vorticidade, vorticidade
potencial, θw, transporte de vapor — calculadas com o próprio MetPy sobre os dados que a
aplicação já tem (GFS, ECMWF IFS, AIFS, ICON-EU; ERA5 para eventos históricos).

Destinatários: os mesmos da aplicação — aulas, previsão do dia e estudos de caso. Um produto
novo deve ser tão fácil de abrir como os 19 que já existem, e combinável no construtor de
camadas como qualquer variável.

## Decisões do utilizador

- Integrar o MetPy em **três frentes**, começando por esta (dinâmica nos Mapas).
- Aceitou a proposta apresentada na conversa: as variáveis, os oito produtos prontos e os dois
  tipos de corte listados abaixo.
- **Previsões arquivadas (opção b):** os eventos arquivados daqui em diante guardam também
  1000, 925, 400 e 300 hPa nos passos de previsão, para que o vento ageostrófico e a PV a
  300 hPa e o IVT funcionem nas previsões dos Casos. Os eventos já arquivados não são
  completados; nas suas previsões, esses produtos aparecem como indisponíveis.

## Estado atual (o que já existe)

- `metpy>=1.6` já é dependência (instalada 1.7.1). Usado só nas **Sondagens**
  (`app/sounding/analysis.py`, `skewt.py`, `compare.py`): parcelas, CAPE/CIN, LCL/LFC/EL, índices,
  DCAPE, água precipitável, bolbo húmido, cisalhamento, Bunkers, helicidade. **SCP e STP já são
  calculados** nas sondagens (fórmulas próprias) — ficam fora desta frente.
- Mapas: `app/products.py` define o catálogo `VARS` (`Var`: `needs(ctx)` → campos brutos,
  `compute(Data)` → array 2-D, `smooth`, `levels`, `available`); `app/maps/compose.py` tem os
  `PRESETS` (produtos prontos: camadas `fill`, `contour`, `wind`, `values`) e `build_job`;
  `app/maps/render.py` desenha (`_draw_wind` já sabe `barbs`, `arrows`, `streamlines`).
  Vorticidade, divergência e advecção de temperatura são calculadas com diferenças finitas
  próprias (`vorticity`, `divergence`, `advection`).
- Cortes: `app/xsection.py` (`KINDS`, `TOP`, `DIFF`, `compute`, `_draw_section`), com PV de
  Ertel própria (`ertel_pv`).
- Arquivo de eventos (`app/archive.py`): as análises (passo 0 das corridas dentro do evento)
  guardam todos os níveis (`FULL_VARS`); os restantes passos guardam só `KEY_LEVELS` =
  850, 700, 500, 250 hPa com `KEY_VARS` = gh, t, u, v, r (q quando o modelo não tem r).
- Frontend: o catálogo (`/api/catalog` → `presets`, `variables` agrupadas por `group`) alimenta
  a lista de produtos e o construtor de camadas (`frontend/app.js`, `#presets`, linhas
  «preenchimento», «isolinhas», «vento»). Comparar (diferenças entre modelos) funciona para
  qualquer variável escalar.
- Níveis por modelo: GFS 23 níveis de 1000 a 50 hPa (de 25 em 25 ou 50 em 50); IFS/AIFS 1000,
  925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100, 50; ICON-EU 1000, 950, 925, 900, 875,
  850, 825, 800, 775, 700, 600, 500, 400, 300, 250, 200, 150, 100; ERA5 27 níveis de 1000 a
  100 hPa. Humidade: IFS tem `r` e `q`; AIFS só `q`; ERA5 só `r`; GFS e ICON ambos.
  `sp` (pressão à superfície) existe em todos.

## Objetivos

1. **Um módulo de dinâmica sobre o MetPy** (`app/dynamics.py`): funções finas que recebem os
   arrays 2-D/3-D da aplicação (lat/lon regulares, unidades SI), chamam `metpy.calc` com as
   distâncias de grelha de `lat_lon_grid_deltas` e a latitude para o parâmetro de Coriolis, e
   devolvem arrays numpy nas unidades de apresentação. Toda a física nova passa por aqui.

2. **Novas variáveis escalares** (grupo «Dinâmica» no catálogo, combináveis no construtor):

   | id | nome | unidade | nível | cálculo (MetPy) |
   |---|---|---|---|---|
   | `avort` | Vorticidade absoluta | 10⁻⁵ s⁻¹ | sim | `absolute_vorticity` |
   | `avadv` | Advecção de vorticidade absoluta | 10⁻⁹ s⁻² | sim | `advection(η, u, v)`; positiva = PVA |
   | `qdiv` | Forçamento vertical: −2∇·Q | 10⁻¹⁸ m kg⁻¹ s⁻¹ | sim | `q_vector` + `divergence`; positivo = subida forçada |
   | `fronto` | Frontogénese de Petterssen | K (100 km)⁻¹ (3 h)⁻¹ | sim | `frontogenesis(θ, u, v)` |
   | `ageo` | Vento ageostrófico (intensidade) | kt | sim | `ageostrophic_wind(gh, u, v)` |
   | `pv` | Vorticidade potencial isobárica | PVU | sim | `potential_vorticity_baroclinic` com os níveis vizinhos |
   | `thetaw` | Temperatura potencial do bolbo húmido θw | °C | sim | `wet_bulb_potential_temperature` |
   | `mfc` | Convergência do fluxo de humidade | g kg⁻¹ (12 h)⁻¹ | sim | −`divergence(q·u, q·v)`; positiva = convergência |
   | `ivt` | Transporte de vapor integrado (IVT) | kg m⁻¹ s⁻¹ | não | ∫ q·V dp/g de 1000 a 300 hPa |
   | `tapp` | Temperatura aparente | °C | não | `apparent_temperature(t2m, HR, vento 10 m)` |

3. **Camadas de setas («vetores»)**: um novo tipo de camada `vectors` com um `var` de um pequeno
   catálogo vetorial — `qvec` (Q-vectors, nível), `ageo` (vento ageostrófico, nível), `geo`
   (vento geostrófico, nível), `ivt` (transporte de vapor, sem nível). Desenhado com `quiver`
   (como o estilo `arrows` do vento), com seta de referência e unidade na legenda; a escala da
   seta é por variável. No construtor de camadas aparece uma linha «setas» ao lado de «vento».

4. **Oito produtos prontos**, num grupo «Dinâmica» na lista de produtos:
   1. *500 hPa: advecção de vorticidade + geopotencial* — `avadv` preenchido, `gh` isolinhas, vento.
   2. *700 hPa: Q-vectors e forçamento vertical* — `qdiv` preenchido, `qvec` setas, `gh` isolinhas.
   3. *850 hPa: frontogénese + θ + vento* — `fronto` preenchido, θ isolinhas, vento.
   4. *850 hPa: θw + vento* — `thetaw` preenchido e isolinhas, vento.
   5. *300 hPa: vento ageostrófico + jato* — `wspd` preenchido, `ageo` setas, `gh` isolinhas.
   6. *300 hPa: vorticidade potencial + geopotencial* — `pv` preenchido, `gh` isolinhas.
   7. *IVT: transporte de vapor + pressão MSL* — `ivt` preenchido, `ivt` setas, `msl` isolinhas.
   8. *Temperatura aparente + pressão MSL* — `tapp` preenchido, `msl` isolinhas.

   O nível de cada produto é o indicado, mas pode mudar-se no construtor como nos outros.
   Para (3) e (4) é preciso θ como variável de isolinhas: acrescenta-se `theta` (Temperatura
   potencial θ, K, com nível) às variáveis de «Altitude».

5. **Dois tipos novos de corte vertical** (`KINDS`):
   - `fronto` — *Frontogénese, θ e circulação no plano do corte*: frontogénese preenchida
     (calculada em cada nível na grelha e interpolada para o corte), θ em isolinhas e **setas
     da circulação no plano**: componente do vento ao longo do corte e movimento vertical (−ω),
     com o exagero vertical do desenho e uma seta de referência. Sem `w` no modelo, as setas
     ficam só horizontais e a legenda diz porquê. *(Decisão minha: é a imagem clássica da
     circulação frontal usada nas aulas.)*
   - `mslant` — *Momento absoluto M e θe (instabilidade inclinada)*: M = V_n + f·x (V_n vento
     normal ao corte, x distância ao longo do corte) em isolinhas, θe preenchido; onde as
     superfícies de θe são mais inclinadas do que as de M há instabilidade simétrica condicional.
     Sem setas (o M já representa o vento normal). O sinal de V_n segue a convenção atual
     (`un` positivo para a esquerda de A→B).
   Ambos entram também no painel de diferenças entre modelos (`DIFF`) com o campo preenchido.

6. **Vorticidade, divergência e advecção existentes passam a usar o MetPy** (`vort`, `div`,
   `tadv`, mantendo ids, nomes e unidades, para não partir composições guardadas). Antes da
   troca, compara-se num caso real (Charles, GFS, 500 e 850 hPa): se a diferença máxima depois
   da suavização for pequena (≤ 5 % do percentil 99 do campo), troca-se; se não, investiga-se a
   origem (correção esférica, bordas) e documenta-se a escolha no plano.

7. **Funciona em todos os modelos.** Onde falta um campo, deriva-se:
   - `q` a partir de `r` e `t` (ERA5; `rh_from_q` tem o inverso em `products.py`);
   - `r` a partir de `q` (AIFS) já existe (`_rh_level`).
   Onde falta um nível (p. ex. níveis vizinhos para a PV, ou 300 hPa no IVT), a variável fica
   indisponível com a mensagem habitual («… indisponível no ICON-EU a 400 hPa») — nunca um mapa
   errado em silêncio.

8. **Mais níveis no arquivo de eventos.** `KEY_LEVELS` passa a 1000, 925, 850, 700, 500,
   400, 300, 250 hPa (os que o modelo tiver). Só afeta arquivos feitos a partir desta versão;
   eventos existentes não são reprocessados nem apagados. O LEIA-ME explica que, nos eventos
   arquivados antes da 1.8.0, o vento ageostrófico e a PV a 300 hPa e o IVT só existem nas
   análises e no ERA5. O IVT com estes oito níveis é uma integral grosseira mas aceitável;
   com todos os níveis (análises, previsões atuais) é a integral completa.

9. **Documentação**: README (secção dos Mapas) e `docs/LEIA-ME.txt` (secção da versão 1.8.0).
   Cada produto novo tem uma frase de explicação no LEIA-ME pensada para a aula.

## Não-objetivos

- SCP e STP em mapas (exigiriam a helicidade coluna a coluna; já existem nas sondagens).
- Receitas com scripts do utilizador (frente 3) e observações à superfície com station plots
  e análise objetiva (frente 2).
- Converter a aplicação para xarray, ou reescrever as sondagens.
- Setas no painel de diferenças entre modelos (só campos escalares).
- Novas análises nos Casos: os produtos chegam aos eventos históricos pelos Mapas com ERA5,
  como os restantes.
- Q-vectors em camada (850–500 hPa): ficam num nível de pressão, como no exemplo da Unidata.

## Anti-objetivos (seria um fracasso mesmo que funcionasse)

- Campos de segundas derivadas (Q-vectors, advecção de vorticidade, frontogénese) cheios de
  ruído de grelha, ilegíveis em aula. A suavização é parte do produto, não um detalhe.
- Sinais trocados: PVA, −2∇·Q e frontogénese positivos têm de corresponder ao que a literatura
  e a aula dizem (subida forçada, frontogénese); a legenda diz o sentido.
- Um mapa novo bastante mais lento do que os atuais (ver «Restrições»).
- Mudar sem aviso o aspeto dos mapas de vorticidade e advecção que o utilizador já usa.

## Restrições

- Só dados que a aplicação já descarrega (os mesmos ficheiros GRIB por modelo, nível e passo);
  o IVT e a PV pedem mais níveis do que um mapa normal, o que é aceitável (cache existente).
- Tempo: um produto novo deve desenhar-se em menos de ~2 s a mais do que um produto atual com o
  mesmo número de campos, depois de os dados estarem em cache. O MetPy com `pint` tem custo; as
  funções trabalham com arrays inteiros, nunca ponto a ponto.
- MetPy ≥ 1.6 (instalado 1.7.1). Não se acrescentam dependências.
- A aplicação empacotada (PyInstaller, `backend/forecast.spec`) tem de continuar a incluir o que
  o MetPy precisa (já inclui, porque as sondagens o usam); verificar no CI como sempre.
- Texto da interface em português de Portugal; nomes técnicos consagrados (Q-vectors, IVT, PVA)
  ficam como na literatura, com explicação na legenda ou no LEIA-ME.
- `git user.email` do repositório continua o endereço noreply.

## Abordagens consideradas

1. **Funções `metpy.calc` sobre arrays numpy com unidades, dentro do catálogo atual** —
   *escolhida*. Entra no `Var`/`PRESETS` existentes; o renderizador e o frontend só ganham o
   tipo de camada `vectors`. Menos código novo e o mesmo caminho de cache, comparação e
   exportação que os produtos atuais.
2. **Converter os campos para xarray e usar o acessor `.metpy`** (como nos MetPy Mondays) —
   mesmo resultado numérico, mais conversões e mais lentidão por mapa, e o resto da aplicação
   não usa xarray. Rejeitada.
3. **Calcular tudo com diferenças finitas próprias**, como hoje para a vorticidade — contraria
   o pedido (integrar o MetPy) e duplica física que o MetPy já testa. Rejeitada.

## Pormenores do desenho

- **Grelha**: `lat_lon_grid_deltas(lons, lats)` uma vez por grelha (guardar em cache por forma
  e extremos); `f` de `coriolis_parameter(lat)`. As grelhas são regulares lat/lon e cobrem o
  domínio de download da região (maior do que o mapa), o que afasta as bordas do que se vê.
- **Suavização** (essencial para as segundas derivadas): suavizar as entradas antes de derivar
  (`gh`, `t`/θ, `u`, `v`) com uma sigma escalada pela resolução, como faz `evaluate()` (as
  sigmas estão afinadas para 0,25°). Valores de partida: `avadv`, `qdiv`, `fronto` com entradas
  suavizadas a ~1,5–2 pontos de 0,25° e o resultado a ~1; afinar no plano com imagens reais
  (Charles e um dia calmo) até ficarem legíveis; registar os valores escolhidos.
- **Geostrófico**: `geostrophic_wind(gh·g)` não tem sentido perto do equador; mascarar |lat| < 10°.
- **PV isobárica**: θ, u, v nos níveis vizinhos de cima e de baixo (do `model.levels`);
  `potential_vorticity_baroclinic(θ_3D, p_3D, u, v, dx, dy, lat)` e escolher o nível do meio.
  Sem vizinho → indisponível.
- **IVT**: níveis do modelo entre 1000 e 300 hPa; níveis com p > `sp` contam zero (abaixo do
  solo); integral trapezoidal em p; módulo para o preenchimento, componentes para as setas.
- **θw**: `wet_bulb_potential_temperature(p, T, Td)` com Td de `dewpoint_from_rh`.
- **Temperatura aparente**: `apparent_temperature(t2m, HR 2 m, vento 10 m, mask_undefined=False)`
  (junta heat index e wind chill; fora dos dois domínios é a própria temperatura).
- **Estilos** (`app/maps/styles.py`): paletas divergentes centradas em zero para `avadv`, `qdiv`,
  `fronto`, `mfc` (vermelho = PVA / subida / frontogénese / convergência); sequenciais para `ivt`
  (com 250 kg m⁻¹ s⁻¹ marcado, limiar habitual dos rios atmosféricos), `pv` (com 2 PVU marcada),
  `ageo`, `thetaw`, `tapp`.
- **Etiquetas e legendas**: o rótulo de cada camada diz o sentido do sinal quando importa
  (p. ex. «Advecção de vorticidade absoluta 500 hPa (10⁻⁹ s⁻²; + = PVA)»).
- **Catálogo**: `/api/catalog` passa a incluir os vetores (`vectors: [{id, name, units, upper}]`)
  para o construtor; os presets novos aparecem num grupo «Dinâmica» na lista de produtos.
- **Comparar**: as variáveis escalares novas funcionam no Comparar sem trabalho extra.

## Testes

- Unitários em `backend/tests/test_dynamics.py` com campos analíticos numa grelha lat/lon:
  rotação sólida (vorticidade conhecida), campo de θ com gradiente uniforme e deformação pura
  (frontogénese com sinal e ordem de grandeza conhecidos), vento geostrófico de um campo de gh
  sinusoidal, IVT de um perfil uniforme (valor analítico), níveis abaixo do solo excluídos.
- Catálogo: cada variável nova é avaliada num conjunto pequeno de campos sintéticos por modelo
  (com e sem `q`/`r`) e dá valores finitos; indisponibilidades dão `FieldUnavailable` com
  mensagem em português.
- Comparação MetPy vs. funções antigas para `vort`/`div`/`tadv` (teste com campo sintético;
  verificação manual com a Charles registada no plano).
- Cortes: os dois tipos novos produzem secções com as chaves esperadas.
- Frontend: os testes `node` existentes continuam verdes; o construtor envia e recebe camadas
  `vectors`.
- Verificação real na aplicação (servidor de desenvolvimento «forecast-dev», porta 8601): os
  oito produtos com GFS, IFS e ICON-EU num dia atual e com ERA5 na Charles; imagens vistas.

## Decisões minhas (para verificar)

- Q-vectors com o σ estático por defeito do MetPy (`q_vector` sem `static_stability`, isto é
  σ = 1), como no exemplo da Unidata; as unidades da tabela refletem isso.
- A lista de produtos é hoje plana: os presets ganham um campo `group` («Dinâmica» para os novos,
  vazio para os atuais) e o frontend mostra um subtítulo antes do grupo.
- Ao trocar `vort`/`div`/`tadv` para o MetPy, sobe-se `RENDER_VERSION` (`main.py`) para não
  servir imagens antigas da cache.
- No corte `fronto`, setas da circulação no plano (ver objetivo 5).

## Deixado ao construtor

- A arrumação interna de `dynamics.py`, a forma de guardar `dx`, `dy` em cache e os nomes
  de funções auxiliares.
- As sigmas finais de suavização e os intervalos de cores, dentro dos critérios acima.
- A escala das setas por variável e a seta de referência.
- O texto exato das legendas e do LEIA-ME, em PT-PT.
- Como a linha «setas» se encaixa visualmente no construtor de camadas, seguindo o estilo atual.
