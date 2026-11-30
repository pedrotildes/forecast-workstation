// «Receitas» tab: MetPy recipes (.py files in the teacher's folder) run by the server in a
// child process. The pure functions at the top build the request and the error view and are
// tested in node (tests/frontend/recipes.test.mjs); the DOM part starts at showRecipes().
import { PLACES } from "./places.js";
import { LINES } from "./xsect.js";
import { saveBlob } from "./scene3d/save.js";

// ======================================================================= pure functions
const KINDS = ["ponto", "linha", "regiao", "nenhum"];

/** Which location selector the recipe needs (header `Dados:`); the server's default is «região». */
export function locationKind(info) {
  return info && KINDS.includes(info.dados) ? info.dados : "regiao";
}

function num(v, what) {
  const s = String(v ?? "").trim().replace(",", ".");
  const x = typeof v === "number" ? v : Number(s);
  if ((typeof v !== "number" && s === "") || !Number.isFinite(x)) {
    throw new Error(`${what} tem de ser um número (está «${v ?? ""}»).`);
  }
  return x;
}

function point(o, what) {
  o = o || {};
  return { lat: num(o.lat, `A latitude ${what}`), lon: num(o.lon, `A longitude ${what}`), nome: String(o.nome || "") };
}

// value of one parameter with the header's type: an option keeps the option's own type, a free
// field is a number when the default is a number (Portuguese decimal comma accepted)
function paramValue(param, raw) {
  if (raw === undefined || raw === null) return param.valor;
  if (Array.isArray(param.opcoes) && param.opcoes.length) {
    const hit = param.opcoes.find((o) => String(o) === String(raw));
    if (hit !== undefined) return hit;
  }
  if (typeof param.valor === "number") return num(raw, `O parâmetro «${param.nome}»`);
  return String(raw);
}

/** Body of `POST /api/recipes/run` from the form state. Throws an Error with a readable message. */
export function buildRequest(info, form) {
  const req = { id: info.id, fonte: form.fonte === "caso" ? "caso" : "previsao", modelo: form.modelo };
  if (req.fonte === "caso") {
    req.evento = form.evento;
    req.instante = form.instante;
  } else {
    req.run = form.run;
    req.passo = Math.trunc(num(form.passo ?? 0, "A passada"));
  }
  const kind = locationKind(info);
  if (kind === "ponto") req.ponto = point(form.ponto, "do ponto");
  else if (kind === "linha") {
    const l = form.linha || {};
    req.linha = { a: point(l.a, "do ponto A"), b: point(l.b, "do ponto B") };
  } else if (kind === "regiao") req.regiao = form.regiao;
  const p = form.p || {};
  req.p = Object.fromEntries((info.params || []).map((pr) => [pr.nome, paramValue(pr, p[pr.nome])]));
  return req;
}

/** How to draw one parameter: a list when the header gives options, else a text field. A default
 * that is not among the options comes first in the list, so the form shows what buildRequest sends. */
export function paramWidget(param) {
  const value = String(param.valor);
  if (Array.isArray(param.opcoes) && param.opcoes.length) {
    const options = param.opcoes.map(String);
    return { tag: "select", options: options.includes(value) ? options : [value, ...options], value };
  }
  return { tag: "input", value };
}

/** The error box: title, code line with a caret under the column, message, hint, details. */
export function errorView(err) {
  const e = err || {};
  const lines = [];
  if (e.codigo) {
    const pre = e.linha != null ? `${e.linha} │ ` : "";
    lines.push(pre + e.codigo);
    if (e.coluna) {
      const col = Math.min(Math.max(1, e.coluna), e.codigo.length + 1);
      lines.push(" ".repeat(pre.length + col - 1) + "^");
    }
  }
  if (e.mensagem) lines.push(...String(e.mensagem).split("\n"));
  const v = { title: e.titulo || "Erro na receita", lines };
  if (e.dica) v.hint = e.dica;
  if (e.detalhes) v.details = e.detalhes;
  return v;
}

const H3 = 3 * 3600e3;
function parseT(s) {
  const t = String(s || "").trim().replace(" ", "T");
  const ms = /([+-]\d\d:?\d\d|Z)$/.test(t) ? Date.parse(t) : Date.parse(t + "Z");
  return Number.isNaN(ms) ? Date.parse(t) : ms;
}
const tag = (ms) => new Date(ms).toISOString().slice(0, 13).replace(/[-T]/g, "");

/** Analysis instants of an event, every 3 h between its start and end, as "YYYYMMDDHH". */
export function caseInstants(ev) {
  const t0 = parseT(ev && ev.start), t1 = parseT(ev && ev.end);
  if (Number.isNaN(t0) || Number.isNaN(t1)) return [];
  const out = [];
  for (let t = Math.ceil(t0 / H3) * H3; t <= t1 && out.length < 400; t += H3) out.push(tag(t));
  return out;
}

/** Points (each {lat, lon}) outside a region extent [lon0, lon1, lat0, lat1]. */
export function outsideRegion(pts, extent) {
  if (!extent) return [];
  const [lo0, lo1, la0, la1] = extent;
  return pts.filter((p) => !(+p.lon >= lo0 && +p.lon <= lo1 && +p.lat >= la0 && +p.lat <= la1));
}

export const POLL_TRIES = 3;

/** After one poll of the job (`status` = HTTP status, 0 when the request itself failed): a
 *  network or server failure is retried up to POLL_TRIES times in a row; 404 means the server no
 *  longer knows the job (restarted) and ends the tracking at once. */
export function pollStep(fails, status) {
  if (status >= 200 && status < 300) return { fails: 0, stop: false, note: "" };
  if (status === 404) {
    return { fails, stop: true, note: "", error: { titulo: "Perdeu-se o contacto com o trabalho",
      mensagem: "O trabalho já não existe no servidor (a aplicação foi reiniciada?)." } };
  }
  const n = fails + 1;
  if (n > POLL_TRIES) {
    return { fails: n, stop: true, note: "", error: { titulo: "Perdeu-se o contacto com o trabalho",
      mensagem: `Sem resposta do servidor ${n} vezes seguidas. A receita pode ainda estar a correr.` } };
  }
  return { fails: n, stop: false, note: `sem ligação ao servidor… a tentar de novo (${n}/${POLL_TRIES})` };
}

// ======================================================================= DOM
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (t) => String(t ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const enc = encodeURIComponent;
const WK = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
const MON = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const hourLabel = (ms) => {
  const d = new Date(ms);
  return `${WK[d.getUTCDay()]} ${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${String(d.getUTCHours()).padStart(2, "0")} UTC`;
};
const tagMs = (s) => Date.UTC(+s.slice(0, 4), +s.slice(4, 6) - 1, +s.slice(6, 8), +s.slice(8, 10));

async function getJSON(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(await detail(r));
  return r.json();
}
async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body) });
  return r;
}
async function detail(r) {
  const d = (await r.json().catch(() => ({}))).detail;
  return typeof d === "string" ? d : d ? JSON.stringify(d) : `${r.status} ${r.statusText}`;
}

const L0 = LINES[0];
const RC = {
  list: [], sel: null, folder: "", models: null, regions: null, events: [], runs: {}, steps: {},
  pv: {},                                   // parameter values per recipe id
  f: { fonte: "previsao", modelo: "gfs", run: null, passo: 0, evento: null, cmodelo: null, instante: null,
    regiao: "iberia", place: "Lisboa", lat: "38.72", lon: "-9.14",
    line: L0[0], la0: String(L0[1]), lo0: String(L0[2]), la1: String(L0[3]), lo1: String(L0[4]), na: L0[5], nb: L0[6] },
  job: null, jobOf: null, st: null, gen: 0, timer: null, bound: false, fails: 0, note: "",
};
const current = () => RC.list.find((r) => r.id === RC.sel) || null;
const event = () => RC.events.find((e) => e.id === RC.f.evento) || null;
const region = (id) => (RC.regions || []).find((r) => r.id === id) || null;
const running = () => !!(RC.st && RC.st.estado === "a correr");

function msg(text, err = false) {
  const m = $("#rc-msg");
  if (!m) return;
  m.textContent = text || "";
  m.classList.toggle("err", !!err);
}

/** Entry point from app.js setTab("recipes"). */
export async function showRecipes() {
  bindSide();
  // the app stays open all day: new model runs (and new steps of a run still arriving) must show
  // up, so the lists are fetched again on each visit; fillRuns/fillSteps keep the selection
  RC.runs = {};
  RC.steps = {};
  await Promise.all([loadList(), loadStatic()]);
  try { RC.events = await getJSON("/api/events"); } catch (e) { RC.events = []; }
  renderPanel();
}

function bindSide() {
  if (RC.bound) return;
  RC.bound = true;
  $("#rc-folder").onclick = async () => {
    const r = await post("/api/recipes/folder/open");
    msg(r.ok ? "" : "Não foi possível abrir a pasta: " + await detail(r), !r.ok);
  };
  $("#rc-restore").onclick = async () => {
    const r = await post("/api/recipes/restore");
    if (!r.ok) { msg("Não foi possível restaurar: " + await detail(r), true); return; }
    const { copiados } = await r.json();
    msg(copiados.length ? `Restaurados: ${copiados.join(", ")}.` : "Os exemplos já estão todos na pasta.");
    await loadList();
    renderPanel();
  };
  $("#rc-reload").onclick = async () => { msg(""); await loadList(); renderPanel(); };
}

async function loadList() {
  try {
    const r = await fetch("/api/recipes");
    if (!r.ok) throw new Error(await detail(r));
    RC.folder = decodeURIComponent(r.headers.get("X-Receitas-Pasta") || "");
    RC.list = await r.json();
  } catch (e) {
    RC.list = [];
    msg("Não foi possível ler as receitas: " + e.message, true);
  }
  if (!current()) RC.sel = RC.list.length ? RC.list[0].id : null;
  $("#rc-path").textContent = RC.folder ? `Pasta: ${RC.folder}` : "";
  $("#rc-list").innerHTML = RC.list.length ? RC.list.map((r) => `<button class="ev-card rc-card ${r.id === RC.sel ? "on" : ""}" data-id="${esc(r.id)}">
      <b>${r.avisos && r.avisos.length ? `<span class="rc-warn-ico" title="${esc(r.avisos.join("\n"))}">⚠</span> ` : ""}${esc(r.nome)}</b>
      ${r.descricao ? `<small>${esc(r.descricao)}</small>` : ""}</button>`).join("")
    : `<p class="hint">Não há receitas na pasta. Use «Restaurar exemplos».</p>`;
  $$("#rc-list .rc-card").forEach((b) => b.onclick = () => {
    RC.sel = b.dataset.id;
    $$("#rc-list .rc-card").forEach((x) => x.classList.toggle("on", x === b));
    renderPanel();
  });
}

async function loadStatic() {
  if (!RC.models) {
    try { RC.models = await getJSON("/api/models"); } catch (e) { RC.models = []; }
  }
  if (!RC.regions) {
    try { RC.regions = await getJSON("/api/regions"); } catch (e) { RC.regions = []; }
  }
}

// ----------------------------------------------------------------------- panel
function renderPanel() {
  const box = $("#rc-panel");
  const info = current();
  if (!info) {
    box.innerHTML = `<h2>Receitas</h2><p class="sub">Escolha uma receita na barra lateral.</p>`;
    return;
  }
  const pv = RC.pv[info.id] || (RC.pv[info.id] = {});
  box.innerHTML = `<h2>${esc(info.nome)}</h2>
    ${info.descricao ? `<div class="sub">${esc(info.descricao)}</div>` : ""}
    ${(info.avisos || []).map((a) => `<div class="rc-warn">⚠ ${esc(a)}</div>`).join("")}
    <div class="rc-form">
      <div class="rc-field"><span>Fonte</span>
        <div class="seg" id="rc-fonte"><button data-f="previsao">Previsão</button><button data-f="caso">Caso</button></div></div>
      <div id="rc-src" class="rc-grid"></div>
      <div id="rc-loc"></div>
      ${info.params && info.params.length ? `<h3>Parâmetros</h3><div id="rc-params" class="rc-grid"></div>` : ""}
    </div>
    <div class="ev-actions">
      <button class="primary" id="rc-run">Correr</button>
      <button id="rc-stop" disabled>Parar</button>
      <button id="rc-open">Abrir no editor</button>
      <button id="rc-dup">Duplicar</button>
      <button id="rc-save" disabled>Guardar figura</button>
    </div>
    <div id="rc-savebox" class="rc-savebox hidden"></div>
    <div id="rc-state" class="sub"></div>
    <div id="rc-error" class="rc-error hidden"></div>
    <div id="rc-figs" class="rc-figs"></div>
    <h3>Saída</h3>
    <pre id="rc-out" class="rc-out"></pre>`;
  $$("#rc-fonte button").forEach((b) => b.onclick = () => { RC.f.fonte = b.dataset.f; renderSource(); });
  if (info.params && info.params.length) {
    $("#rc-params").innerHTML = info.params.map((pr) => {
      const w = paramWidget(pr);
      const v = pv[pr.nome] ?? w.value;
      const field = w.tag === "select"
        ? `<select data-p="${esc(pr.nome)}">${w.options.map((o) => `<option ${o === String(v) ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`
        : `<input data-p="${esc(pr.nome)}" value="${esc(v)}" ${typeof pr.valor === "number" ? 'inputmode="decimal"' : ""}>`;
      return `<label class="rc-field"><span>${esc(pr.nome)}</span>${field}</label>`;
    }).join("");
    $$("#rc-params [data-p]").forEach((el) => el.onchange = () => { pv[el.dataset.p] = el.value; });
  }
  $("#rc-run").onclick = () => runRecipe();
  $("#rc-stop").onclick = stopRecipe;
  $("#rc-open").onclick = async () => {
    const r = await post(`/api/recipes/${enc(info.id)}/open`);
    setState(r.ok ? "Aberta no editor. Depois de gravar, carregue em «Atualizar lista» se mudou o cabeçalho."
      : "Não foi possível abrir: " + await detail(r));
  };
  $("#rc-dup").onclick = async () => {
    const r = await post(`/api/recipes/${enc(info.id)}/duplicate`);
    if (!r.ok) { setState("Não foi possível duplicar: " + await detail(r)); return; }
    const { id } = await r.json();
    RC.pv[id] = { ...pv };
    RC.sel = id;
    await loadList();
    renderPanel();
    setState(`Criada a cópia «${id}». Abra-a no editor para a alterar.`);
  };
  $("#rc-save").onclick = toggleSave;
  renderSource();
  renderJob();
}

function setState(text) {
  const s = $("#rc-state");
  if (s) s.textContent = text;
}

// ----------------------------------------------------------------------- source (Previsão / Caso)
async function renderSource() {
  const f = RC.f;
  $$("#rc-fonte button").forEach((b) => b.classList.toggle("on", b.dataset.f === f.fonte));
  const box = $("#rc-src");
  if (f.fonte === "caso") {
    if (!RC.events.length) {
      box.innerHTML = `<p class="hint">Não há eventos arquivados. Crie um no separador Eventos.</p>`;
      f.evento = null;
      renderLocation();
      return;
    }
    if (!event()) f.evento = RC.events[RC.events.length - 1].id;
    const ev = event();
    const avail = (RC.models || []).map((m) => m.id);
    const ms = (ev.models || []).filter((m) => !avail.length || avail.includes(m));
    if (!ms.includes(f.cmodelo)) f.cmodelo = ms[0] || null;
    const times = caseInstants(ev);
    if (!times.includes(f.instante)) f.instante = times[Math.floor(times.length / 2)] || null;
    box.innerHTML = `<label class="rc-field rc-wide"><span>Evento</span><select id="rc-ev">${RC.events.map((e) =>
        `<option value="${esc(e.id)}" ${e.id === f.evento ? "selected" : ""}>${esc(e.name)}</option>`).join("")}</select></label>
      <label class="rc-field"><span>Modelo</span><select id="rc-cmodel">${ms.map((m) =>
        `<option value="${esc(m)}" ${m === f.cmodelo ? "selected" : ""}>${esc(modelName(m))}</option>`).join("")}</select></label>
      <label class="rc-field"><span>Instante</span><select id="rc-inst">${times.map((t) =>
        `<option value="${t}" ${t === f.instante ? "selected" : ""}>${hourLabel(tagMs(t))}</option>`).join("")}</select></label>`;
    $("#rc-ev").onchange = (e) => { f.evento = e.target.value; renderSource(); };
    $("#rc-cmodel").onchange = (e) => { f.cmodelo = e.target.value; };
    $("#rc-inst").onchange = (e) => { f.instante = e.target.value; };
    renderLocation();
    return;
  }
  const models = RC.models || [];
  if (models.length && !models.some((m) => m.id === f.modelo)) f.modelo = models[0].id;
  box.innerHTML = `<label class="rc-field"><span>Modelo</span><select id="rc-model">${models.map((m) =>
      `<option value="${esc(m.id)}" ${m.id === f.modelo ? "selected" : ""}>${esc(m.name)}</option>`).join("")}</select></label>
    <label class="rc-field"><span>Corrida</span><select id="rc-runsel"><option>a carregar…</option></select></label>
    <label class="rc-field"><span>Passada</span><select id="rc-step"></select></label>`;
  $("#rc-model").onchange = (e) => { f.modelo = e.target.value; f.run = null; renderSource(); };
  renderLocation();
  await fillRuns();
}

const modelName = (id) => ((RC.models || []).find((m) => m.id === id) || {}).name || id;

async function fillRuns() {
  const f = RC.f, model = f.modelo;
  let runs = RC.runs[model];
  if (!runs) {
    try { runs = RC.runs[model] = await getJSON(`/api/models/${enc(model)}/runs`); } catch (e) {
      const sel = $("#rc-runsel");
      if (sel && f.modelo === model && f.fonte === "previsao") sel.innerHTML = `<option value="">sem corridas (${esc(e.message)})</option>`;
      return;
    }
  }
  const sel = $("#rc-runsel");
  if (!sel || f.modelo !== model || f.fonte !== "previsao") return;     // the form changed meanwhile
  if (!runs.some((r) => r.run === f.run)) f.run = runs.length ? runs[0].run : null;
  sel.innerHTML = runs.map((r) => `<option value="${r.run}" ${r.run === f.run ? "selected" : ""}>${esc(r.label)}</option>`).join("");
  sel.onchange = (e) => { f.run = e.target.value; delete RC.steps[`${model}/${f.run}`]; fillSteps(); };
  await fillSteps();
}

async function fillSteps() {
  const f = RC.f, model = f.modelo, run = f.run;
  const st = $("#rc-step");
  if (!st || !run) { if (st) st.innerHTML = ""; return; }
  const key = `${model}/${run}`;
  let steps = RC.steps[key] || ((RC.runs[model] || []).find((r) => r.run === run) || {}).steps;
  if (!steps) {
    st.innerHTML = `<option>a carregar…</option>`;
    try { steps = await getJSON(`/api/models/${enc(model)}/runs/${run}/steps`); } catch (e) { steps = []; }
  }
  RC.steps[key] = steps;
  if (f.modelo !== model || f.run !== run || !$("#rc-step")) return;
  if (!steps.includes(+f.passo)) f.passo = steps.length ? steps[0] : 0;
  const t0 = tagMs(run);
  st.innerHTML = steps.map((s) => `<option value="${s}" ${s === +f.passo ? "selected" : ""}>+${s} h · ${hourLabel(t0 + s * 3600e3)}</option>`).join("");
  st.onchange = (e) => { f.passo = +e.target.value; };
}

// ----------------------------------------------------------------------- location
function renderLocation() {
  const info = current(), f = RC.f, box = $("#rc-loc");
  if (!info || !box) return;
  const kind = locationKind(info);
  const caso = f.fonte === "caso";
  if (kind === "ponto") {
    box.innerHTML = `<h3>Ponto</h3><div class="rc-grid">
      <label class="rc-field rc-wide"><span>Local</span><select id="rc-place"><option value="">— coordenadas —</option>${PLACES.map((p) =>
        `<option ${p[0] === f.place ? "selected" : ""}>${esc(p[0])}</option>`).join("")}</select></label>
      <label class="rc-field"><span>Latitude</span><input id="rc-lat" value="${esc(f.lat)}" inputmode="decimal"></label>
      <label class="rc-field"><span>Longitude</span><input id="rc-lon" value="${esc(f.lon)}" inputmode="decimal"></label></div>
      <div id="rc-out-reg" class="rc-warn hidden"></div>`;
    $("#rc-place").onchange = (e) => {
      const p = PLACES.find((x) => x[0] === e.target.value);
      f.place = e.target.value;
      if (p) { f.lat = String(p[1]); f.lon = String(p[2]); $("#rc-lat").value = f.lat; $("#rc-lon").value = f.lon; }
      checkRegion();
    };
    const coord = () => {
      f.lat = $("#rc-lat").value; f.lon = $("#rc-lon").value;
      const p = PLACES.find((x) => x[1] === +f.lat && x[2] === +f.lon);
      f.place = p ? p[0] : "";
      $("#rc-place").value = f.place;
      checkRegion();
    };
    $("#rc-lat").onchange = coord; $("#rc-lon").onchange = coord;
  } else if (kind === "linha") {
    const ab = (k, la, lo) => `<b class="rc-ab">${k}</b>
      <label class="rc-field"><span>Latitude</span><input id="rc-${la}" value="${esc(f[la])}" inputmode="decimal"></label>
      <label class="rc-field"><span>Longitude</span><input id="rc-${lo}" value="${esc(f[lo])}" inputmode="decimal"></label>`;
    box.innerHTML = `<h3>Linha</h3>
      <label class="rc-field"><span>Linha</span><select id="rc-line"><option value="">— coordenadas —</option>${LINES.map((l) =>
        `<option ${l[0] === f.line ? "selected" : ""}>${esc(l[0])}</option>`).join("")}</select></label>
      <div class="rc-ab-row">${ab("A", "la0", "lo0")}</div><div class="rc-ab-row">${ab("B", "la1", "lo1")}</div>
      <div id="rc-out-reg" class="rc-warn hidden"></div>`;
    $("#rc-line").onchange = (e) => {
      const l = LINES.find((x) => x[0] === e.target.value);
      f.line = e.target.value;
      if (l) {
        [f.la0, f.lo0, f.la1, f.lo1] = l.slice(1, 5).map(String);
        [f.na, f.nb] = [l[5], l[6]];
        for (const k of ["la0", "lo0", "la1", "lo1"]) $(`#rc-${k}`).value = f[k];
      }
      checkRegion();
    };
    for (const k of ["la0", "lo0", "la1", "lo1"]) {
      $(`#rc-${k}`).onchange = (e) => {
        f[k] = e.target.value;
        f.line = ""; f.na = ""; f.nb = "";
        $("#rc-line").value = "";
        checkRegion();
      };
    }
  } else if (kind === "regiao") {
    const ev = caso ? event() : null;
    const rid = caso ? ((ev && ev.region) || "nea") : f.regiao;
    const regs = RC.regions || [];
    if (!caso && regs.length && !regs.some((r) => r.id === f.regiao)) f.regiao = regs[0].id;
    box.innerHTML = `<h3>Região</h3><label class="rc-field"><span>Região${caso ? " (a do evento)" : ""}</span>
      <select id="rc-reg" ${caso ? "disabled" : ""}>${regs.map((r) =>
        `<option value="${esc(r.id)}" ${r.id === rid ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select></label>`;
    if (!caso) $("#rc-reg").onchange = (e) => { f.regiao = e.target.value; };
  } else {
    box.innerHTML = "";
  }
  checkRegion();
}

// in a case the point/line must lie inside the event's region: warn before running
function checkRegion() {
  const w = $("#rc-out-reg");
  if (!w) return;
  const f = RC.f, ev = f.fonte === "caso" ? event() : null;
  const reg = ev ? region(ev.region || "nea") : null;
  const kind = locationKind(current());
  const pts = kind === "ponto" ? [{ lat: f.lat, lon: f.lon }]
    : kind === "linha" ? [{ lat: f.la0, lon: f.lo0 }, { lat: f.la1, lon: f.lo1 }] : [];
  const out = reg ? outsideRegion(pts, reg.extent) : [];
  w.classList.toggle("hidden", !out.length);
  if (out.length) {
    const [lo0, lo1, la0, la1] = reg.extent;
    w.textContent = `⚠ ${kind === "ponto" ? "O ponto está" : "A linha sai"} fora da região do evento (${reg.name}: `
      + `${lo0}…${lo1}°E, ${la0}…${la1}°N). A receita vai recusar correr.`;
  }
}

function formData() {
  const f = RC.f, info = current();
  const caso = f.fonte === "caso";
  const ev = caso ? event() : null;
  return {
    fonte: f.fonte, modelo: caso ? f.cmodelo : f.modelo, run: f.run, passo: f.passo,
    evento: f.evento, instante: f.instante,
    regiao: caso ? ((ev && ev.region) || "nea") : f.regiao,
    ponto: { lat: f.lat, lon: f.lon, nome: f.place },
    linha: { a: { lat: f.la0, lon: f.lo0, nome: f.na }, b: { lat: f.la1, lon: f.lo1, nome: f.nb } },
    p: RC.pv[info.id] || {},
  };
}

// ----------------------------------------------------------------------- run / stop / poll
async function runRecipe(again = false) {
  const info = current();
  if (!info) return;
  const form = formData();
  if (form.fonte === "previsao" && !form.run) { showError({ titulo: "Falta a corrida", mensagem: "Escolha um modelo com corridas disponíveis." }); return; }
  if (form.fonte === "caso" && !form.evento) { showError({ titulo: "Falta o evento", mensagem: "Não há eventos arquivados. Crie um no separador Eventos." }); return; }
  let body;
  try { body = buildRequest(info, form); } catch (e) { showError({ titulo: "Verifique o formulário", mensagem: e.message }); return; }
  $("#rc-run").disabled = true;
  let r;
  try { r = await post("/api/recipes/run", body); } catch (e) {
    $("#rc-run").disabled = false;
    showError({ titulo: "Sem ligação ao servidor", mensagem: e.message });
    return;
  }
  if (r.status === 409) {
    $("#rc-run").disabled = false;
    if (again || !running() || !RC.job) {
      showError({ titulo: "Já está a correr uma receita", mensagem: "Foi iniciada noutra janela da aplicação. Espere que termine ou pare-a lá." });
      return;
    }
    if (!confirm("Já está a correr uma receita. Parar e correr esta?")) return;
    await post(`/api/recipes/job/${enc(RC.job)}/stop`);
    return runRecipe(true);
  }
  if (!r.ok) {
    $("#rc-run").disabled = false;
    showError({ titulo: "Não foi possível correr a receita", mensagem: await detail(r) });
    return;
  }
  const { job } = await r.json();
  clearTimeout(RC.timer);
  RC.job = job; RC.jobOf = info.id;
  RC.st = { estado: "a correr", fase: "A iniciar…", figuras: 0, saida: "", erro: null, aviso: null, segundos: 0 };
  RC.fails = 0; RC.note = "";
  $("#rc-savebox").classList.add("hidden");
  renderJob();
  poll(++RC.gen);
}

async function stopRecipe() {
  if (!RC.job || !running()) return;
  $("#rc-stop").disabled = true;
  await post(`/api/recipes/job/${enc(RC.job)}/stop`).catch(() => null);
}

async function poll(gen) {
  if (gen !== RC.gen) return;
  let status = 0, st = null;
  try {
    const r = await fetch(`/api/recipes/job/${enc(RC.job)}`);
    status = r.status;
    if (r.ok) st = await r.json();
  } catch (e) {
    status = 0;                               // no answer (server down, network): try again
  }
  if (gen !== RC.gen) return;
  const step = pollStep(RC.fails, status);
  RC.fails = step.fails;
  RC.note = step.note;
  if (st) RC.st = st;
  else if (step.stop) RC.st = { ...RC.st, estado: "erro", fase: "Erro", erro: step.error };
  renderJob();
  if (running()) RC.timer = setTimeout(() => poll(gen), step.note ? 2000 : 1000);
}

const STATE = { "parado": "Parada.", "tempo esgotado": "A receita excedeu o tempo limite e foi parada.", "erro": "A receita terminou com um erro." };
const secs = (s) => `${(+s || 0).toFixed(1).replace(".", ",")} s`;

function renderJob() {
  const runBtn = $("#rc-run");
  if (!runBtn) return;
  const st = RC.st, mine = st && RC.jobOf === RC.sel, busy = running();
  runBtn.disabled = busy && mine;
  runBtn.textContent = busy && mine ? st.fase || "A correr…" : "Correr";
  runBtn.classList.toggle("busy", busy && mine);
  $("#rc-stop").disabled = !busy;
  $("#rc-save").disabled = !(mine && !busy && st.figuras > 0);
  if (!mine) {
    const other = busy ? (RC.list.find((r) => r.id === RC.jobOf) || { nome: RC.jobOf }).nome : null;
    setState(other ? `A correr outra receita («${other}»): ${st.fase}` : "");
    $("#rc-error").classList.add("hidden");
    $("#rc-figs").innerHTML = "";
    $("#rc-out").textContent = "";
    return;
  }
  const n = st.figuras || 0;
  setState(busy ? `${st.fase || "A correr…"} · ${secs(st.segundos)}${RC.note ? ` · ${RC.note}` : ""}`
    : st.estado === "terminado" ? `Terminada em ${secs(st.segundos)} · ${n} figura${n === 1 ? "" : "s"}`
    : `${STATE[st.estado] || st.estado} (${secs(st.segundos)})`);
  const out = $("#rc-out");
  const atEnd = out.scrollTop + out.clientHeight >= out.scrollHeight - 4;
  out.textContent = st.saida || (busy ? "" : "(a receita não imprimiu nada)");
  out.classList.toggle("empty", !st.saida);
  if (atEnd) out.scrollTop = out.scrollHeight;
  if (st.erro) showError(st.erro);
  else if (st.aviso) showWarn(st.aviso);
  else $("#rc-error").classList.add("hidden");
  const figs = $("#rc-figs"), key = `${RC.job}:${busy ? 0 : n}`;
  if (figs.dataset.key !== key) {
    figs.dataset.key = key;
    figs.innerHTML = busy ? "" : Array.from({ length: n }, (_, i) => `<figure><img src="${figUrl(i + 1, "png")}" alt="Figura ${i + 1}">
      ${n > 1 ? `<figcaption>Figura ${i + 1}</figcaption>` : ""}</figure>`).join("");
    $$("figure", figs).forEach((fg) => fg.onclick = () => {
      const z = document.createElement("div");
      z.className = "al-zoom";
      z.innerHTML = `<img src="${fg.querySelector("img").src}">`;
      z.onclick = () => z.remove();
      document.body.appendChild(z);
    });
  }
}

const figUrl = (n, ext, dpi) => `/api/recipes/job/${enc(RC.job)}/fig/${n}.${ext}${dpi ? `?dpi=${dpi}` : ""}`;

function showError(err) {
  const v = errorView(err);
  const box = $("#rc-error");
  if (!box) return;
  box.className = "rc-error";
  box.innerHTML = `<b>${esc(v.title)}</b>
    ${v.lines.length ? `<pre class="rc-code">${esc(v.lines.join("\n"))}</pre>` : ""}
    ${v.hint ? `<div class="rc-hint">💡 ${esc(v.hint)}</div>` : ""}
    ${v.details ? `<details><summary>Ver detalhes</summary><pre>${esc(v.details)}</pre></details>` : ""}`;
}

function showWarn(text) {
  const box = $("#rc-error");
  box.className = "rc-error rc-warnbox";
  box.innerHTML = `<b>⚠ ${esc(text)}</b>`;
}

// ----------------------------------------------------------------------- saving figures
function toggleSave() {
  const box = $("#rc-savebox");
  if (!box.classList.contains("hidden")) { box.classList.add("hidden"); return; }
  const n = (RC.st && RC.st.figuras) || 0;
  box.innerHTML = `<label class="rc-field"><span>Formato</span><select id="rc-fmt">
      <option value="png">PNG (300 dpi)</option><option value="pdf">PDF</option></select></label>
    ${n > 1 ? `<label class="rc-field"><span>Figura</span><select id="rc-fign"><option value="all">Todas</option>${
      Array.from({ length: n }, (_, i) => `<option value="${i + 1}">Figura ${i + 1}</option>`).join("")}</select></label>` : ""}
    <button class="primary" id="rc-dosave">Guardar</button>`;
  box.classList.remove("hidden");
  $("#rc-dosave").onclick = saveFigures;
}

async function saveFigures() {
  const ext = $("#rc-fmt").value, sel = $("#rc-fign") ? $("#rc-fign").value : "1";
  const n = RC.st.figuras || 0, rid = RC.jobOf;
  const which = sel === "all" ? Array.from({ length: n }, (_, i) => i + 1) : [+sel];
  $("#rc-savebox").classList.add("hidden");
  const saved = [];
  try {
    for (const k of which) {
      const r = await fetch(figUrl(k, ext, ext === "png" ? 300 : 0));
      if (!r.ok) throw new Error(await detail(r));
      const path = await saveBlob(await r.blob(), `${rid}_${k}.${ext}`);
      if (path) saved.push(path);
    }
    setState(saved.length ? `Guardada${saved.length > 1 ? "s" : ""}: ${saved.join(", ")}` : "Gravação cancelada.");
  } catch (e) {
    setState("Não foi possível guardar a figura: " + e.message);
  }
}
