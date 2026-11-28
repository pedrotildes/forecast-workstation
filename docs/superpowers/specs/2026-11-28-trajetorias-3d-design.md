# Trajetórias 3D (correntes de ar) no Modelo 3D — desenho

Data: 2026-11-28 · Estado: proposta para aprovação · Continua
`docs/superpowers/specs/2026-11-28-modelo-3d-design.md` (versão 1.6.0)

## Intenção

Nas palavras do utilizador: **mostrar as correntes nas aulas, com os dados do arquivo**.

Os alunos devem ver, dentro do Modelo 3D, por onde o ar entra, sobe e desce numa depressão:
- a **corrente transportadora quente**: ar quente e húmido que sobe à frente da depressão e forma a banda de nuvens e chuva;
- a **corrente transportadora fria**: ar baixo que corre à frente e roda à volta do centro;
- a **intrusão seca**: ar seco da alta troposfera que mergulha por trás.

Os destinatários são os mesmos do Modelo 3D: aulas, a app e a comunidade científica. As exportações (PNG, MP4, HTML) mostram as trajetórias como mostram o resto.

## Decisões do utilizador

- As correntes são **identificadas automaticamente**, sem o utilizador lançar partículas.
- **Só dados do arquivo**: sem downloads novos (análises de 6 em 6 h; ERA5 de 3 em 3 h).
- **Visualização C**: linhas finas sempre visíveis e, em cada uma, uma partícula com rasto que avança ao ritmo da animação no tempo.
- **Cálculo no servidor, em Python**: a opção 1 entre três consideradas (ver «Abordagens»).
- **Intrusão seca com o critério da literatura (400 hPa)**, mesmo que na Charles quase não apareça; nesse caso, «0 de N» com explicação.

## Objetivos

1. **Trajetórias a partir do vento arquivado.**
   - Usam o vento (u, v, ω) em todos os níveis de pressão das análises do evento: GFS, ECMWF e AIFS de 6 em 6 h, ERA5 de 3 em 3 h.
   - São integradas em coordenadas (longitude, latitude, pressão) com passo de 1 h e vento interpolado linearmente no tempo e no espaço.
   - Duram até 48 h.
2. **Identificação automática das três correntes**, com critérios da literatura simplificados para a aula e indicados na explicação:
   - **Quente (WCB):** parte abaixo de 800 hPa, a menos de 1500 km do centro, e sobe pelo menos 600 hPa em 48 h ou menos (Madonna et al., 2014).
   - **Intrusão seca (DI):** parte acima de 500 hPa, a menos de 1500 km do centro, e desce pelo menos 400 hPa em 48 h ou menos (Raveh-Rubin, 2017).
   - **Fria (CCB):** parte abaixo de 800 hPa, a menos de 1000 km do centro, do lado para onde o centro se desloca. Fica abaixo de 700 hPa durante pelo menos 24 h, sempre a menos de 1000 km do centro, e roda pelo menos 180° à volta do centro, no sentido ciclónico. Não é também quente. (Com 90° e 1500 km, o centro a andar mais depressa do que o ar baixo fazia «rodar» 36% das sementes da Charles; com 180° ficam ~2000.)
   - **Sem intrusão seca:** se nenhuma trajetória cumprir o critério da intrusão seca, mostra-se «0 de N» e uma nota a explicar que esta depressão quase não teve intrusão seca. É o caso da Charles, que era subtropical: 6 no GFS, 0 no ECMWF e no AIFS. O limiar de 400 hPa não é aligeirado (decisão do utilizador).
3. **Uma vista nova «Correntes de ar»**, a sétima, com explicação em PT e EN para a aula. Inclui o chão, a costa, as isóbaras e as três correntes com cores próprias: vermelho para a quente, azul para a fria, castanho para a intrusão seca.
4. **Linhas e partículas (opção C):**
   - as linhas finas mostram a trajetória inteira;
   - uma partícula por trajetória (pequena esfera) marca a posição no instante mostrado, com um rasto mais visível das 6 h anteriores;
   - linhas e partículas são desenhadas na mesma geometria do Modelo 3D (altura geométrica, mesmo exagero vertical).
5. **Hora de partida escolhida na vista.**
   - Uma lista das análises permite escolher a partida.
   - Por omissão, 24 h antes da hora de referência do sistema, ajustada para haver pelo menos 36 h de dados depois. Assim as 48 h ficam centradas no momento mais interessante.
   - Só são oferecidas horas em que o centro do sistema é conhecido (trajetória analisada) e com pelo menos 36 h de análises depois, dentro da janela do evento (`scene_times`, como na versão 1.6.0). Os critérios que usam o centro (distância, rotação) só são avaliados nas horas em que o centro é conhecido.
6. **Controlo nas camadas:** ligar e desligar cada corrente e escolher quantas trajetórias se veem.
7. **Animação mais fina com as trajetórias visíveis.**
   - A animação avança de hora a hora e as partículas andam continuamente.
   - Os campos mostrados são sempre os da última análise disponível, sem interpolação.
   - O rótulo do tempo diz as duas coisas, por exemplo «11/11/2026 14 UTC · campos: análise das 12 UTC».
8. **Exportações:**
   - PNG e MP4 mostram linhas e partículas; no vídeo «animação no tempo» as partículas avançam de hora a hora;
   - a página HTML leva as trajetórias embutidas;
   - a legenda e as notas indicam as correntes, a hora de partida e a limitação dos dados («vento de 6 em 6 h»).
9. **Contagem por corrente:** a vista mostra quantas trajetórias cumpriram cada critério, das N calculadas.

## Não-objetivos

- Partículas lançadas à mão pelo utilizador.
- Dados horários novos (GFS horário da AWS, ERA5 horário).
- *Sting jets* e outros pormenores de poucas horas ou de poucas dezenas de km.
- Rigor de investigação ao nível do LAGRANTO. É uma ferramenta de ensino, com os limites declarados.
- Exportar as trajetórias em ficheiro de dados (CSV). Possível mais tarde.

## Anti-objetivos

- **Trajetórias aproximadas apresentadas como exatas.** A explicação e as exportações dizem sempre que o vento é de 6 em 6 h (ou de 3 em 3 h no ERA5) e que os critérios são simplificados.
- **Uma vista ilegível na aula:** demasiadas linhas, cores que não se distinguem, partículas que não se veem projetadas.
- **Espera longa.** O primeiro cálculo de uma hora de partida não deve passar de ~10 s; as vezes seguintes vêm da cache.
- **Downloads novos, ou partir o Modelo 3D, as outras vistas, a app empacotada ou o CI.**

## Restrições e contexto

- **Arquivo da Charles:**
  - GFS com 23 níveis, ECMWF e AIFS com 13; todos têm u, v, ω (w), gh e sp no passo 0 de cada corrida de 6 em 6 h;
  - a janela do evento (`scene_times`) vai de 10/11 06Z a 12/11 12Z (54 h, 10 análises), na área 24–52° N, 42° W–14° E;
  - um protótipo do revisor (Heun, passo de 1 h) calculou 30–43 mil sementes em 2–3 s;
  - ICON-EU incompleto.
- **ERA5:** Kristin, Leslie e Ophelia têm todos os níveis de 3 em 3 h (passos 0 e +3), com 27 níveis.
- **Leitura só do arquivo:** `archive.load_field(model_id, run, step, key, domain)` não usa a rede.
- **Instantes com todos os níveis:** `scene3d.scene_times(model_id, ev)` dá-os, com corrida e passo.
- **Centro do sistema:** `cases.track_analysis(model, ev, sysd)` dá-o de 3 em 3 h (6 em 6 no AIFS).
- **Limite da área:** as trajetórias param ao sair da área arquivada. A corrente quente sobe em direção ao norte e pode sair pelo limite norte, por isso os critérios avaliam o que acontece dentro da área (subida medida até ao ponto de saída).
- **Modelo 3D existente:**
  - instantes FW3D em altura geométrica;
  - `Viewer` com camadas, vistas (`views.js`), textos (`i18n.js`), controlos (`controls.js`) e exportações (`exporter.js`, `htmlpage.js`);
  - estado em `S3` (`app.js`);
  - um instante construído de cada vez (`scene3d.build_frame`).
- Interface em PT-PT; textos do visualizador em PT e EN.

## Abordagens consideradas

| Abordagem | A favor | Contra |
|---|---|---|
| **1. Servidor, Python/numpy** — escolhida | Mesmo código e acesso ao arquivo que o Modelo 3D; testável com pytest; resultado pequeno (JSON) e em cache; entra sem esforço nas exportações | Cálculo no servidor (alguns segundos na primeira vez) |
| 2. Navegador, JavaScript | Permitiria lançar partículas à mão | Mais 3 volumes de vento por instante (~1,5 MB cada); cálculo repetido em cada computador da aula; partículas à mão estão fora do âmbito |
| 3. LAGRANTO / HYSPLIT | Referência na investigação | Instalação à parte (Fortran), não empacotável na app para Mac e Windows |

## Desenho

### Servidor (`backend/app/trajectories.py`, novo)

- **Vento:**
  - para cada instante de `scene_times` entre a partida e a partida + 48 h, lê do arquivo u, v, w, gh e sp em todos os níveis;
  - fica num cubo (tempo, nível, lat, lon) na grelha nativa, na área arquivada inteira (não na caixa da vista).
- **Integração:**
  - Heun (RK2), passo de 1 h, vetorizada sobre todas as sementes;
  - interpolação trilinear em lon, lat e p (linear em p), linear no tempo;
  - abaixo do solo (p > sp) a parcela fica no nível mais baixo acima do solo;
  - fora da área a trajetória termina e fica marcada.
- **Saída por hora:** lon, lat, p e altura geométrica z, interpolada de gh na posição e na hora, para ficar na geometria do Modelo 3D.
- **Sementes:**
  - grelha de 0,5° num círculo de 1500 km à volta do centro do sistema à hora de partida;
  - níveis 1000–800 hPa de 25 em 25 hPa (correntes quente e fria) e 500–250 hPa de 50 em 50 hPa (intrusão seca);
  - na ordem das dezenas de milhares de trajetórias.
- **Classificação:** os critérios do objetivo 2. O centro em cada hora vem da trajetória do sistema, interpolada no tempo, e dá a distância e o ângulo para a rotação da corrente fria.
- **Redução para a vista:**
  - até 150 trajetórias por corrente, escolhidas de forma espacialmente espalhada (por exemplo, por células da grelha de sementes), para a vista ser legível;
  - guarda-se o total de cada corrente.
- **Pedido:** `GET /api/cases/{eid}/scene3d/trajectories?model&system&release`, que devolve JSON:
  - `{"release", "hours": [ISO…], "streams": {"wcb": [{"pts": [[lon, lat, p, z], …], "end": "ok|left|ground"}], "ccb": […], "di": […]}`;
  - `"counts": {"seeds": N, "wcb": n, "ccb": n, "di": n}`, `"criteria": {…}`, `"step_h": 6|3`;
  - cache em disco como os instantes;
  - um cálculo de cada vez.
  - Erro 404 em PT quando não há análises suficientes depois da partida (menos de 36 h) ou o sistema não tem trajetória.
- **Meta:** o pedido de meta do Modelo 3D passa a indicar as horas de partida possíveis e a de omissão (objetivo 5).

### Interface

- **`views.js` e `i18n.js`:**
  - camada `trajectories` com sub-ligação por corrente e número de trajetórias visíveis (por omissão 60 por corrente);
  - vista `correntes` com explicação PT e EN, que inclui a limitação dos dados.
- **`viewer.js`:**
  - linhas finas por corrente, uma `LineSegments` por corrente com cor própria e opacidade baixa;
  - partículas (`InstancedMesh` de esferas) e rasto das 6 h anteriores (linhas mais grossas e opacas), atualizados quando muda a hora;
  - coordenadas: lon e lat para km como o resto da cena, z da trajetória, mesmo grupo com exagero vertical;
  - partes fora da caixa da vista não são desenhadas.
- **Tempo:**
  - com as trajetórias visíveis, o tempo da vista passa a ser horário entre a primeira e a última hora das trajetórias;
  - os campos mostrados são os da última análise ≤ hora;
  - a barra de tempo e o rótulo mostram a hora e a análise usada;
  - sem trajetórias, o comportamento é o da versão 1.6.0.
- **`controls.js`:** lista da hora de partida, contagens por corrente e as novas camadas no painel.
- **Exportações:**
  - `overlayInfo` acrescenta as correntes, a hora de partida e a nota dos dados;
  - o vídeo «animação no tempo» avança de hora a hora com as trajetórias visíveis;
  - `exportHTML` embute o JSON das trajetórias.
- **`app.js`:** pede as trajetórias quando a vista «Correntes de ar» ou a camada é ligada, e ao mudar a hora de partida, com o mesmo contador de geração.

## Fases

1. Cálculo, classificação e pedido no servidor, com testes.
2. Linhas, partículas, rasto, vista, controlos e tempo horário na interface.
3. Exportações (PNG, MP4, HTML) com as trajetórias.

Nova versão só no fim e só se o utilizador pedir.

## Deixado ao construtor

- Estrutura interna do integrador e da interpolação, desde que vetorizada e dentro dos ~10 s.
- Escolha exata das trajetórias mostradas (espalhamento espacial), desde que legível.
- Raio das partículas, espessura e opacidade das linhas e do rasto, coerentes com as cores do Modelo 3D.
- Formato da cache e nome do ficheiro.
