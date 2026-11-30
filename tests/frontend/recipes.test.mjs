import { test } from "node:test";
import assert from "node:assert/strict";
import { buildRequest, paramWidget, locationKind, errorView, caseInstants, outsideRegion, pollStep } from "../../frontend/recipes.js";
import { PLACES } from "../../frontend/places.js";

test("buildRequest previsão + ponto + params tipados", () => {
  const info = { id: "skewt", dados: "ponto", params: [{ nome: "topo", valor: 100, opcoes: null },
    { nome: "parcela", valor: "ML", opcoes: ["SB", "ML", "MU"] }] };
  const req = buildRequest(info, { fonte: "previsao", modelo: "gfs", run: "2026113000", passo: "24",
    ponto: { lat: "38.72", lon: "-9.14", nome: "Lisboa" }, p: { topo: "150", parcela: "MU" } });
  assert.deepEqual(req, { id: "skewt", fonte: "previsao", modelo: "gfs", run: "2026113000", passo: 24,
    ponto: { lat: 38.72, lon: -9.14, nome: "Lisboa" }, p: { topo: 150, parcela: "MU" } });
});

test("buildRequest caso usa evento e instante, sem run/passo", () => {
  const info = { id: "mapa θ", dados: "regiao", params: [{ nome: "nivel", valor: 850, opcoes: [925, 850, 700] },
    { nome: "fator", valor: 1.5, opcoes: null }] };
  const req = buildRequest(info, { fonte: "caso", modelo: "era5", run: "2026113000", passo: "6",
    evento: "kristin-2026", instante: "2026012812", regiao: "nea",
    ponto: { lat: "1", lon: "2", nome: "" }, p: { nivel: "700" } });
  assert.deepEqual(req, { id: "mapa θ", fonte: "caso", modelo: "era5", evento: "kristin-2026",
    instante: "2026012812", regiao: "nea", p: { nivel: 700, fator: 1.5 } });
});

test("buildRequest linha e nenhum", () => {
  const linha = buildRequest({ id: "corte", dados: "linha", params: [] }, { fonte: "previsao", modelo: "gfs",
    run: "2026113000", passo: 0, linha: { a: { lat: "32.65", lon: "-16.91", nome: "Funchal" },
      b: { lat: "38.72", lon: "-9.14", nome: "Lisboa" } }, p: {} });
  assert.deepEqual(linha.linha, { a: { lat: 32.65, lon: -16.91, nome: "Funchal" },
    b: { lat: 38.72, lon: -9.14, nome: "Lisboa" } });
  assert.equal(linha.passo, 0);
  const nada = buildRequest({ id: "x", dados: "nenhum", params: [] }, { fonte: "previsao", modelo: "gfs",
    run: "2026113000", passo: "3", regiao: "europe", ponto: { lat: 1, lon: 2 }, p: {} });
  assert.deepEqual(nada, { id: "x", fonte: "previsao", modelo: "gfs", run: "2026113000", passo: 3, p: {} });
});

test("buildRequest recusa um número mal escrito", () => {
  const info = { id: "x", dados: "nenhum", params: [{ nome: "topo", valor: 100, opcoes: null }] };
  assert.throws(() => buildRequest(info, { fonte: "previsao", modelo: "gfs", run: "2026113000", passo: 0,
    p: { topo: "cem" } }), /«topo».*número/);
  // a vírgula decimal portuguesa é aceite
  const ok = buildRequest(info, { fonte: "previsao", modelo: "gfs", run: "2026113000", passo: 0, p: { topo: "1,5" } });
  assert.equal(ok.p.topo, 1.5);
});

test("paramWidget: opções → select; sem opções → input", () => {
  assert.deepEqual(paramWidget({ nome: "parcela", valor: "ML", opcoes: ["SB", "ML", "MU"] }),
    { tag: "select", options: ["SB", "ML", "MU"], value: "ML" });
  assert.deepEqual(paramWidget({ nome: "nivel", valor: 850, opcoes: [925, 850, 700] }),
    { tag: "select", options: ["925", "850", "700"], value: "850" });
  assert.deepEqual(paramWidget({ nome: "topo", valor: 100, opcoes: null }), { tag: "input", value: "100" });
  assert.deepEqual(paramWidget({ nome: "titulo", valor: "Olá", opcoes: [] }), { tag: "input", value: "Olá" });
});

test("valor inicial fora das opções: o select mostra o mesmo valor que se envia", () => {
  const pr = { nome: "nivel", valor: 300, opcoes: [850, 700, 500] };
  const w = paramWidget(pr);
  assert.deepEqual(w, { tag: "select", options: ["300", "850", "700", "500"], value: "300" });
  const info = { id: "m", dados: "nenhum", params: [pr] };
  const base = { fonte: "previsao", modelo: "gfs", run: "2026113000", passo: 0 };
  assert.equal(buildRequest(info, { ...base, p: {} }).p.nivel, 300);
  assert.equal(String(buildRequest(info, { ...base, p: {} }).p.nivel), w.value);
  assert.equal(buildRequest(info, { ...base, p: { nivel: "300" } }).p.nivel, 300);
  assert.equal(buildRequest(info, { ...base, p: { nivel: "700" } }).p.nivel, 700);
  // o servidor já põe o valor inicial nas opções: não se repete
  assert.deepEqual(paramWidget({ ...pr, opcoes: [300, 850, 700, 500] }).options, ["300", "850", "700", "500"]);
});

test("locationKind segue Dados:, com região por omissão", () => {
  assert.equal(locationKind({ dados: "ponto" }), "ponto");
  assert.equal(locationKind({ dados: "linha" }), "linha");
  assert.equal(locationKind({ dados: "nenhum" }), "nenhum");
  assert.equal(locationKind({ dados: "regiao" }), "regiao");
  assert.equal(locationKind({}), "regiao");
});

test("errorView com linha, coluna e dica", () => {
  const v = errorView({ titulo: "Erro de sintaxe na linha 7", mensagem: "invalid syntax", linha: 7, coluna: 5,
    codigo: "x = = 3", dica: "Verifique os sinais de igual.", detalhes: "" });
  assert.deepEqual(v, { title: "Erro de sintaxe na linha 7",
    lines: ["7 │ x = = 3", "        ^", "invalid syntax"], hint: "Verifique os sinais de igual." });
  const k = errorView({ titulo: "Erro na linha 12: KeyError", mensagem: "'temperatura'", linha: 12, coluna: null,
    codigo: "ds['temperatura']", dica: "", detalhes: "Traceback…" });
  assert.deepEqual(k, { title: "Erro na linha 12: KeyError", lines: ["12 │ ds['temperatura']", "'temperatura'"],
    details: "Traceback…" });
  const r = errorView({ titulo: "A receita não pôde obter os dados", mensagem: "Linha 1\nLinha 2", linha: null,
    coluna: null, codigo: "", dica: "", detalhes: "" });
  assert.deepEqual(r, { title: "A receita não pôde obter os dados", lines: ["Linha 1", "Linha 2"] });
});

test("caseInstants: de 3 em 3 h entre o início e o fim do evento", () => {
  assert.deepEqual(caseInstants({ start: "2026-01-27T22:00", end: "2026-01-28T06:00" }),
    ["2026012800", "2026012803", "2026012806"]);
  assert.deepEqual(caseInstants({ start: "2026-01-28T00:00:00Z", end: "2026-01-28T03:00:00Z" }),
    ["2026012800", "2026012803"]);
});

test("outsideRegion: pontos fora da caixa lon0/lon1/lat0/lat1", () => {
  const nea = [-33, 6, 28.5, 48];
  assert.deepEqual(outsideRegion([{ lat: "38.72", lon: "-9.14" }], nea), []);
  assert.deepEqual(outsideRegion([{ lat: 38.72, lon: -9.14 }, { lat: 55, lon: 0 }], nea), [{ lat: 55, lon: 0 }]);
  assert.deepEqual(outsideRegion([{ lat: 55, lon: 0 }], null), []);
});

test("PLACES é a lista partilhada de locais", () => {
  assert.ok(PLACES.length > 10);
  assert.deepEqual(PLACES[0], ["Lisboa", 38.72, -9.14]);
});

test("pollStep: aguenta 3 falhas de rede seguidas; 404 acaba logo", () => {
  assert.deepEqual(pollStep(0, 200), { fails: 0, stop: false, note: "" });
  let s = pollStep(0, 0);
  assert.equal(s.fails, 1); assert.equal(s.stop, false); assert.match(s.note, /sem ligação.*1\/3/);
  s = pollStep(s.fails, 502);                       // erro do servidor: também se tenta de novo
  assert.equal(s.fails, 2); assert.equal(s.stop, false);
  s = pollStep(s.fails, 0);
  assert.equal(s.fails, 3); assert.equal(s.stop, false); assert.match(s.note, /3\/3/);
  assert.deepEqual(pollStep(s.fails, 200), { fails: 0, stop: false, note: "" });   // voltou
  s = pollStep(3, 0);
  assert.equal(s.stop, true); assert.match(s.error.titulo, /Perdeu-se o contacto/);
  s = pollStep(0, 404);
  assert.equal(s.stop, true); assert.match(s.error.mensagem, /já não existe/);
});
