# Modelo 3D de uma depressão — desenho

Data: 2026-11-28 · Estado: proposta para aprovação

## Intenção

Ver uma depressão (o primeiro caso é a tempestade Charles, 10–12/11/2026) como um objeto
tridimensional, construído com os campos nos vários níveis de pressão, em vez de mapas e
cortes verticais separados.

Para quem e porquê (palavras do utilizador): **para mostrar nas aulas aos alunos, dentro da
app, e para a comunidade científica**, com **exportação para apresentações e artigos**.

Consequências que guiam o resto:

- **Aula:** projetado, o professor roda e explica. Tem de ser imediato (vistas prontas com um
  clique, nada de afinar isovalores em frente à turma), fluido e legível ao longe.
- **Dentro da app:** uma vista nova da Forecast Workstation, com os dados que a app já tem
  (eventos arquivados), não um programa à parte.
- **Comunidade científica:** rigor visível (unidades, exagero vertical declarado, fonte e hora
  dos dados em cada imagem) e ficheiros que se usam fora da app: imagem para artigos, vídeo
  para apresentações, página interativa como material suplementar.

## Objetivos

1. Vista 3D interativa (rodar, aproximar, deslocar) de um evento arquivado, para uma análise de
   um modelo (GFS, ECMWF, AIFS ou ERA5, conforme o que o evento tiver) e um instante.
2. Animação no tempo pelas análises do evento que têm todos os níveis (6 em 6 h no
   GFS/ECMWF/AIFS; 3 em 3 h no ERA5), com play/pausa e cursor.
3. Vistas prontas para a aula, cada uma com uma legenda curta «o que se está a ver»
   (que se pode esconder):
   - **Estrutura geral:** chão com isóbaras da pressão ao nível do mar e linha de costa;
     superfícies isobáricas 850, 500 e 300 hPa à altura do geopotencial, coloridas pela
     anomalia de temperatura. A deformação destas superfícies (desvio da altura em relação à
     média de cada latitude no mesmo nível, como na anomalia de temperatura; a inclinação
     norte–sul de grande escala fica à escala real) é **ampliada por um fator próprio, declarado** (por omissão ×20,
     ajustável, ×1 = geometria real), porque mesmo com 50× o afundamento de uma depressão
     como a Charles (55–75 m aos 850 hPa, 10–30 m aos 500 hPa, crista aos 300 hPa por ser de
     núcleo quente) não se veria. O fator aparece no ecrã e em todas as exportações.
   - **Núcleo quente ou frio:** isossuperfícies da anomalia de temperatura (vermelho positivo,
     azul negativo).
   - **Tropopausa dinâmica:** isossuperfície de 2 PVU (vorticidade potencial), colorida pela
     altura — mostra a tropopausa a descer sobre a depressão e a intrusão seca.
   - **Jato:** isossuperfície da velocidade do vento (por omissão 50 m/s) e setas de vento num
     nível escolhido.
   - **Humidade e nuvem:** isossuperfície de humidade relativa ≥ 90 % (aproximação à nuvem),
     branca e semitransparente.
   - **Movimento vertical:** isossuperfícies de ω para subida e descida.
4. Controlo livre para quem quer explorar: ligar e desligar camadas, mudar o valor de cada
   isossuperfície, transparência, nível das setas e das superfícies isobáricas.
5. Exagero vertical ajustável (por omissão ≈ 50×), sempre indicado no ecrã e nas exportações;
   eixo vertical em km, com os níveis de pressão da atmosfera padrão como referência
   aproximada (declarado como tal).
6. Chão com relevo (orografia, com o mesmo exagero), terra e mar distinguíveis, linha de
   costa, e isóbaras ao nível do mar.
7. Câmaras prontas (vista de sul, de oeste, de cima, oblíqua) e modo de ecrã inteiro para
   projetar.
8. Exportações:
   - **PNG** em alta resolução (1920×1080, 3840×2160 ou largura à escolha, p. ex. 2000 px
     para uma coluna de artigo a 300 dpi), fundo branco, escuro ou transparente, com título
     (evento, modelo, hora UTC), legenda, exagero vertical e fonte dos dados desenhados na
     própria imagem.
   - **Vídeo MP4** (H.264) da animação no tempo ou da câmara a rodar num instante, 1920×1080
     ou 3840×2160, que toque no PowerPoint e no Keynote. Cada fotograma é desenhado sem
     pressa (nada de fotogramas perdidos).
   - **Página HTML interativa** num único ficheiro, que abre sem a app e sem internet em
     qualquer navegador, com o instante atual ou a animação toda, para material suplementar
     ou para levar numa pen.
   - **Língua:** escolhida ao exportar, **PT-PT ou inglês** — títulos, legendas, eixos, notas
     de exagero e fonte nas imagens e no vídeo, e os controlos e legendas da página HTML. Na
     app a interface é PT-PT. Todos os textos do visualizador passam por uma tabela de
     tradução desde o início.

## Não-objetivos

- Previsões em direto (corridas atuais fora de eventos) nesta versão. O desenho do servidor
  não o deve impedir (ver «Dados»), mas a interface fica nos Casos.
- Casos que não são eventos da app (p. ex. fevereiro de 1956).
- Figuras vetoriais (PDF/SVG) de superfícies 3D: as figuras para artigos são imagens em alta
  resolução.
- Exportação para Blender/impressão 3D (glTF) — possível mais tarde.
- Trajetórias de ar em 3D (correntes transportadoras, intrusão seca): terão um desenho
  próprio depois. Precisam de dados mais frequentes do que os arquivados (todos os níveis só
  de 6 em 6 h; ERA5 de 3 em 3 h; a Charles não tem ERA5), portanto de novos downloads.
- Novos downloads de dados: esta versão usa só o que o arquivo dos eventos já tem.
- Interpolar campos entre análises para suavizar a animação: mostraria estados que nenhuma
  análise tem.

## Anti-objetivos (falha, mesmo que funcione)

- Uma imagem bonita que engana: exagero vertical não declarado, campos sem unidades, sem hora
  ou sem fonte, artefactos de interpolação apresentados como estrutura real, superfícies
  desenhadas abaixo do solo.
- Lento ou aos solavancos na aula: esperar mais de ~0,5 s ao mudar de instante depois de o
  evento carregar, ou menos de ~30 imagens/s num Mac M1 a 1080p com 2–3 isossuperfícies.
- Exportações que só funcionam dentro da app ou que não abrem no PowerPoint/Keynote.
- Partir a app empacotada ou o teste de fumo do CI, ou acrescentar dependências Python
  pesadas (VTK e afins).

## Restrições e contexto do projeto

- Servidor FastAPI (`backend/app/main.py`), interface em JavaScript simples
  (`frontend/index.html`, `app.js`, `xsect.js`), janela nativa com pywebview (WKWebView no Mac,
  WebView2 no Windows; ambos com WebGL). As bibliotecas JS vêm hoje de unpkg (Leaflet).
- Dados: `xsection.fetch_grids(model, run, step, dom)` já devolve cubos (nível, lat, lon) de
  gh, t, u, v, rh, w e os campos sp e msl, a partir do arquivo dos eventos ou de downloads,
  reamostrando extensões diferentes. `xsection.compute` já calcula θ, θe e a vorticidade
  potencial isobárica de Ertel na grelha (a extrair para uma função reutilizável).
- Arquivo da Charles: análises GFS, ECMWF e AIFS de 10/11 00Z a 12/11 18Z (6 h), domínio
  24–52° N, 42° W–14° E a 0,25°; GFS com 23 níveis (1000–50 hPa), ECMWF com 13. O passo +3
  só tem 850/700/500/250 hPa e não tem ω, por isso não entra. ICON-EU incompleto. Outros
  eventos (Leslie, Ophelia, Kristin) têm ERA5 (3 em 3 h).
- Orografia: no arquivo só o GFS a tem; ECMWF, AIFS e ERA5 não.
- Separador Casos (`app/cases.py`): eventos, sistemas, trajetórias dos centros
  (`all_tracks`), instantes de análise (`analysis_times`). Ainda não há seletor de sistema.
- A app não tem hoje nenhum mecanismo para guardar ficheiros: as exportações têm de funcionar
  na app empacotada (Mac e Windows) e também no navegador (modo de desenvolvimento).
- Repositório público; teste de fumo no CI por `curl` contra a app empacotada.
- Interface em PT-PT.

## Abordagens consideradas

| Abordagem | A favor | Contra |
|---|---|---|
| **Three.js (WebGL na interface)** — escolhida | Melhor aspeto (luz, transparência), animação fluida, controlo total; o mesmo visualizador serve a página HTML exportada; PNG e vídeo gerados no navegador | Mais código para escrever (isossuperfícies, eixos, legendas, exportações) |
| Plotly 3D | Isossuperfícies, eixos, PNG e HTML quase de graça | Lento com a grelha completa, transparências baças, animação pouco fluida, sem vídeo; aspeto de gráfico, fraco para a aula |
| VTK/PyVista no servidor | Ótimas imagens e vídeos | Na app só imagens já feitas (sem rodar com o rato); +~150 MB e frágil no empacotamento |

O utilizador escolheu **Three.js**.

## Decisões tomadas

Do utilizador:

- Finalidade: aulas, dentro da app, comunidade científica; exportação para apresentações e
  artigos.
- Three.js.
- Deformação das superfícies isobáricas ampliada por um fator próprio, sempre declarado.
- Anomalia de temperatura **em relação à média de cada latitude** (linha da grelha), no mesmo
  nível e instante, dentro da caixa — tira o gradiente norte–sul e mostra núcleos e massas de
  ar em qualquer evento (Charles aos 500 hPa, 11/11 00Z: +4,3 K).
- Exportações com escolha de língua PT-PT ou inglês.

Propostas minhas, apresentadas e não contestadas: funciona para qualquer evento arquivado (a
Charles é o primeiro), animação no tempo, vistas prontas para a aula, exagero vertical
ajustável.

Decisões minhas (a confirmar na leitura):

- **Onde:** um modo novo «Modelo 3D» no separador Casos, com um seletor de sistema novo (o
  evento pode ter vários, como a Bruna e a Charles); botão de ecrã inteiro para projetar.
- **Caixa:** fixa para o evento inteiro (a câmara não salta enquanto a depressão se desloca):
  a extensão da trajetória analisada do sistema com ~10° de margem, recortada ao domínio
  arquivado; ajustável à mão.
- **Coordenada vertical: altura geométrica real.** Os campos são reamostrados, coluna a
  coluna, com o geopotencial de cada nível, para uma grelha regular em altura (~0,5 km de 0 a
  16 km). Assim as isossuperfícies, as superfícies isobáricas (à altura do geopotencial) e o
  relevo (em metros) ficam todos na mesma geometria. O eixo é em km; os níveis de pressão
  aparecem como referência aproximada da atmosfera padrão.
- **Relevo e solo:** orografia do GFS para todos os modelos, a partir do arquivo do evento.
  Em eventos sem GFS no arquivo (só ERA5), o relevo é estimado pela pressão à superfície
  (fórmula hipsométrica), sem novos downloads. O que fica abaixo do relevo fica vazio.
- **Resolução enviada à interface:** ~0,5° na horizontal (alisado antes de decimar), para
  caber em memória e manter a fluidez.

## Fases

1. **Vista e aula:** dados no servidor, visualizador com chão, superfícies isobáricas,
   isossuperfícies, vistas prontas com legendas, animação no tempo, exagero vertical,
   câmaras, ecrã inteiro, exportação PNG (PT/EN).
2. **Exportações para fora:** vídeo MP4 e página HTML interativa (PT/EN).

As trajetórias 3D ficam para um desenho próprio depois desta versão.

Lançamento (nova versão) só no fim e só depois de o utilizador pedir.

## Deixado ao construtor

- Formato e cache dos dados entre servidor e interface (binário quantizado, npz em cache,
  pedido por instante ou por evento), desde que o carregamento inicial de um evento fique na
  ordem de 15 s e a mudança de instante seja imediata.
- Se o pedido do servidor é genérico (modelo, corrida, passo, caixa) — recomendado, porque
  permite um teste de fumo no CI com uma corrida em direto do ECMWF e previsões no futuro.
- Onde se calculam as isossuperfícies (recomendado: marching cubes em JavaScript, num worker,
  para funcionar igual na página exportada e não acrescentar dependências Python).
- Como guardar ficheiros na app empacotada (diálogo «Guardar» do pywebview, ou o servidor a
  escrever numa pasta escolhida) e no navegador (download normal).
- Como gerar o MP4 (WebCodecs com um muxer MP4 pequeno, com alternativa se não houver
  suporte), desde que toque no PowerPoint e no Keynote.
- Se Three.js vem de unpkg ou fica incluído na app (a página exportada tem de o incluir).
- Valores por omissão das isossuperfícies e paletas, desde que coerentes com as paletas dos
  mapas e cortes atuais (`maps/styles.py`).
- Teste de fumo no CI para o pedido de dados 3D.
