// Controls drawn over the 3-D view (time bar, teaching views, explanation, layers, camera,
// full screen). Everything lives inside `host`, so it works in full screen and in the exported
// HTML page; the CSS is injected here for the same reason.
import { t } from "fw3d/i18n.js";
import { VIEWS } from "fw3d/views.js";

const CSS = `
.s3d-ui { position: absolute; inset: 0; pointer-events: none; font: 13px/1.35 system-ui, -apple-system, "Segoe UI", sans-serif; color: #dbe3ec; }
.s3d-ui > * { pointer-events: auto; }
.s3d-panel { background: rgba(14, 17, 22, .86); border: 1px solid #2a333e; border-radius: 8px; }
.s3d-left { position: absolute; left: 10px; top: 10px; display: flex; flex-direction: column; align-items: flex-start; gap: 6px; max-width: calc(100% - 140px); }
.s3d-views { display: flex; flex-wrap: wrap; gap: 4px; padding: 5px; }
.s3d-ui button { font: inherit; color: inherit; background: #1b222b; border: 1px solid #2a333e; border-radius: 6px; padding: 4px 9px; cursor: pointer; }
.s3d-ui button:hover { border-color: #4cc2ff; }
.s3d-ui button.on { background: #4cc2ff; color: #04121c; border-color: #4cc2ff; font-weight: 600; }
.s3d-ui button:disabled { opacity: .45; cursor: default; }
.s3d-caption { width: min(380px, 100%); padding: 9px 11px; }
.s3d-caption h4 { margin: 0 0 4px; font-size: 13px; color: #4cc2ff; }
.s3d-caption p { margin: 0; }
.s3d-caption.collapsed p { display: none; }
.s3d-caption .s3d-x { float: right; padding: 0 6px; margin-left: 8px; }
.s3d-side { position: absolute; right: 10px; top: 10px; display: flex; flex-direction: column; align-items: flex-end; gap: 6px; max-height: calc(100% - 80px); }
.s3d-side .row { display: flex; gap: 4px; }
.s3d-layers { width: 290px; overflow-y: auto; padding: 8px 10px; max-height: calc(100vh - 260px); }
.s3d-max .s3d-layers, :fullscreen .s3d-layers { max-height: calc(100vh - 220px); }
.s3d-ui input, .s3d-ui select { width: auto; margin: 0; }
.s3d-ui input[type=checkbox] { flex: none; accent-color: #4cc2ff; }
.s3d-ui input[type=range] { padding: 0; border: 0; background: transparent; }
.s3d-ui select { background: #1b222b; color: inherit; border: 1px solid #2a333e; border-radius: 5px; padding: 2px 4px; font: inherit; }
.s3d-layers.hidden, .s3d-ui .hidden { display: none; }
.s3d-layers h5 { margin: 8px 0 4px; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: #8b98a8; }
.s3d-layer { padding: 3px 0; border-bottom: 1px solid #222a33; }
.s3d-layer label { display: flex; align-items: flex-start; justify-content: flex-start; gap: 7px; cursor: pointer; text-align: left; font-weight: 400; }
.s3d-layer label span { flex: 1; }
.s3d-layer .s3d-sl { display: flex; align-items: center; gap: 6px; margin: 2px 0 2px 22px; color: #8b98a8; font-size: 12px; }
.s3d-layer input[type=range], .s3d-range input[type=range] { flex: 1; accent-color: #4cc2ff; }
.s3d-layer.off .s3d-sl { display: none; }
.s3d-layer.na { opacity: .5; }
.s3d-range { display: flex; align-items: center; gap: 6px; margin: 4px 0; }
.s3d-range span { min-width: 34px; text-align: right; }
.s3d-sw { width: 12px; height: 12px; border-radius: 3px; display: inline-block; flex: none; border: 1px solid rgba(255,255,255,.25); }
.s3d-time { position: absolute; left: 50%; transform: translateX(-50%); bottom: 10px; display: flex; align-items: center; gap: 8px; padding: 6px 10px; width: min(640px, calc(100% - 20px)); }
.s3d-time input[type=range] { flex: 1; accent-color: #4cc2ff; }
.s3d-time .s3d-t { min-width: 150px; text-align: center; font-weight: 600; white-space: nowrap; }
.s3d-ticks { position: absolute; left: 0; right: 0; bottom: 2px; height: 3px; pointer-events: none; }
.s3d-legend { position: absolute; right: 10px; bottom: 58px; padding: 7px 10px; max-width: 300px; }
.s3d-legend div { display: flex; align-items: center; gap: 7px; margin: 2px 0; }
.s3d-ramp { width: 120px; height: 10px; border-radius: 3px; }
.s3d-legend small { color: #8b98a8; }
.s3d-badge { position: absolute; left: 12px; bottom: 58px; padding: 3px 8px; border-radius: 4px; background: rgba(11, 13, 17, .75); color: #8b98a8; font-size: 12px; pointer-events: none; }
.s3d-max { position: fixed !important; inset: 0 !important; z-index: 1000; }
@media (max-width: 760px) { .s3d-legend { display: none; } }
`;

function injectCss() {
  if (document.getElementById("s3d-css")) return;
  const st = document.createElement("style");
  st.id = "s3d-css";
  st.textContent = CSS;
  document.head.appendChild(st);
}

function el(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html !== undefined) e.innerHTML = html;
  return e;
}

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
const rgb = (c) => `rgb(${c.map(Math.round).join(",")})`;

export function fmtTime(iso, lang) {
  const d = new Date(iso + (iso.endsWith("Z") ? "" : "Z"));
  const p = (n) => String(n).padStart(2, "0");
  const hh = `${p(d.getUTCHours())} UTC`;
  return lang === "en" ? `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())} ${hh}`
    : `${p(d.getUTCDate())}/${p(d.getUTCMonth() + 1)}/${d.getUTCFullYear()} ${hh}`;
}

export function mountControls(viewer, host, opts = {}) {
  injectCss();
  const lang = opts.lang || "pt";
  const TRAJ = new Set(["wcb", "ccb", "di"]);
  let release = opts.release || null;
  const needTraj = () => { if (!viewer.traj && opts.onTrajNeeded) opts.onTrajNeeded(release); };
  const times = opts.times || [];
  const avail = times.map((x) => (x.available === undefined ? null : x.available));
  const ui = el("div", "s3d-ui");
  host.appendChild(ui);
  // the viewer's badge moves into the overlay's stacking context
  viewer.badge.style.bottom = "58px";

  // ---- teaching views
  const left = el("div", "s3d-left");
  ui.appendChild(left);
  const views = el("div", "s3d-views s3d-panel");
  for (const v of VIEWS) {
    const b = el("button", "", esc(t(v.titleKey, lang)));
    b.dataset.v = v.id;
    b.onclick = () => {
      viewer.applyView(v.id);
      if (Object.keys(v.layers).some((id) => TRAJ.has(id))) needTraj();
      renderLayers();
    };
    views.appendChild(b);
  }
  left.appendChild(views);

  // ---- explanation
  const cap = el("div", "s3d-caption s3d-panel");
  const capBtn = el("button", "s3d-x", "–");
  capBtn.title = t("ctl.hideCaption", lang);
  capBtn.onclick = () => {
    cap.classList.toggle("collapsed");
    const c = cap.classList.contains("collapsed");
    capBtn.textContent = c ? "+" : "–";
    capBtn.title = t(c ? "ctl.showCaption" : "ctl.hideCaption", lang);
  };
  const capH = el("h4"), capP = el("p");
  cap.append(capBtn, capH, capP);
  left.appendChild(cap);

  // ---- right side: buttons + layers panel
  const side = el("div", "s3d-side");
  const row = el("div", "row");
  const bLayers = el("button", "", esc(t("ctl.layers", lang)));
  const bFull = el("button", "", "⛶");
  bFull.title = t("ctl.fullscreen", lang);
  row.append(bLayers, bFull);
  const panel = el("div", "s3d-layers s3d-panel hidden");
  bLayers.onclick = () => { panel.classList.toggle("hidden"); bLayers.classList.toggle("on", !panel.classList.contains("hidden")); };
  side.append(row, panel);
  ui.appendChild(side);

  const isFull = () => document.fullscreenElement === host || host.classList.contains("s3d-max");
  bFull.onclick = async () => {
    if (isFull()) {
      if (document.fullscreenElement) await document.exitFullscreen().catch(() => {});
      host.classList.remove("s3d-max");
    } else {
      try { await host.requestFullscreen(); } catch { host.classList.add("s3d-max"); }
    }
    setTimeout(() => { viewer.resize(); updateFull(); }, 50);
  };
  const updateFull = () => {
    bFull.classList.toggle("on", isFull());
    bFull.title = t(isFull() ? "ctl.exitFullscreen" : "ctl.fullscreen", lang);
  };
  const onFs = () => { if (!document.fullscreenElement) host.classList.remove("s3d-max"); viewer.resize(); updateFull(); };
  document.addEventListener("fullscreenchange", onFs);

  function fmtVal(v) { return lang === "pt" ? String(v).replace(".", ",") : String(v); }

  function renderLayers() {
    panel.innerHTML = "";
    panel.appendChild(el("h5", "", esc(t("ctl.layers", lang))));
    for (const l of viewer.layerInfo()) {
      const box = el("div", "s3d-layer" + (l.visible ? "" : " off") + (l.available ? "" : " na"));
      const lab = el("label");
      const cb = el("input");
      cb.type = "checkbox"; cb.checked = l.visible; cb.disabled = !l.available;
      cb.onchange = () => {
        viewer.setLayer(l.id, { visible: cb.checked });
        if (cb.checked && l.kind === "traj") needTraj();
        renderLayers();
      };
      const txt = el("span", "", esc(t(l.labelKey, lang, { v: fmtVal(l.iso) })) +
        (l.available ? "" : ` <small>(${esc(t("layer.unavailable", lang))})</small>`));
      lab.append(cb, txt);
      box.appendChild(lab);
      if (l.kind === "iso") {
        const s1 = el("div", "s3d-sl");
        const r = el("input"); r.type = "range"; r.min = l.min; r.max = l.max; r.step = l.step; r.value = l.iso;
        const out = el("span", "", `${fmtVal(l.iso)} ${esc(t(l.unit, lang))}`);
        r.oninput = () => { out.textContent = `${fmtVal(+r.value)} ${t(l.unit, lang)}`; };
        r.onchange = () => { viewer.setLayer(l.id, { iso: +r.value }); renderLayers(); };
        s1.append(el("span", "", esc(t("ctl.value", lang))), r, out);
        const s2 = el("div", "s3d-sl");
        const o = el("input"); o.type = "range"; o.min = 0.1; o.max = 1; o.step = 0.05; o.value = l.opacity;
        o.oninput = () => viewer.setLayer(l.id, { opacity: +o.value });
        s2.append(el("span", "", esc(t("ctl.opacity", lang))), o);
        box.append(s1, s2);
      }
      if (l.kind === "sheets") {
        const s1 = el("div", "s3d-sl");
        for (const p of [850, 500, 300]) {
          const c = el("input"); c.type = "checkbox"; c.checked = l.levels?.[p] !== false;
          c.onchange = () => viewer.setLayer("sheets", { levels: { ...l.levels, [p]: c.checked } });
          const lb = el("label"); lb.style.cssText = "display:inline-flex;gap:3px;align-items:center";
          lb.append(c, el("span", "", `${p}`));
          s1.appendChild(lb);
        }
        s1.appendChild(el("span", "", "hPa"));
        const s2 = el("div", "s3d-sl");
        const o = el("input"); o.type = "range"; o.min = 0.2; o.max = 1; o.step = 0.05; o.value = l.opacity;
        o.oninput = () => viewer.setLayer("sheets", { opacity: +o.value });
        s2.append(el("span", "", esc(t("ctl.opacity", lang))), o);
        box.append(s1, s2);
      }
      if (l.kind === "arrows") {
        const s1 = el("div", "s3d-sl");
        const sel = el("select");
        for (const p of [850, 500, 300]) sel.appendChild(Object.assign(el("option", "", `${p} hPa`), { value: p }));
        sel.value = l.level;
        sel.onchange = () => viewer.setLayer("arrows", { level: +sel.value });
        s1.append(el("span", "", esc(t("ctl.level", lang))), sel);
        box.appendChild(s1);
      }
      panel.appendChild(box);
    }
    // vertical scale
    if ((opts.releases || []).length) {
      panel.appendChild(el("h5", "", esc(t("view.correntes.title", lang))));
      const r1 = el("div", "s3d-range");
      const sel = el("select", "s3d-release");
      for (const iso of opts.releases) sel.appendChild(Object.assign(el("option", "", esc(fmtTime(iso, lang))), { value: iso }));
      sel.value = release;
      sel.onchange = () => { release = sel.value; if (opts.onRelease) opts.onRelease(release); };
      r1.append(el("span", "", esc(t("ctl.release", lang))), sel);
      panel.appendChild(r1);
      const cnt = (viewer.layerInfo().find((x) => x.kind === "traj") || {}).count || 60;
      panel.appendChild(el("div", "", `<small>${esc(t("ctl.trajCount", lang))}</small>`));
      panel.appendChild(range(10, 150, 10, cnt, (n) => { for (const id of TRAJ) viewer.setLayer(id, { count: n }); },
        (n) => `${n}`));
    }
    panel.appendChild(el("h5", "", esc(t("ctl.exag", lang))));
    panel.appendChild(range(10, 150, 5, viewer.exaggeration, (v) => viewer.setExaggeration(v), (v) => `×${v}`));
    panel.appendChild(el("h5", "", esc(t("ctl.deform", lang))));
    panel.appendChild(range(1, 50, 1, viewer.deformation, (v) => viewer.setDeformation(v), (v) => `×${v}`));
    // camera
    panel.appendChild(el("h5", "", esc(t("ctl.camera", lang))));
    const cams = el("div", "row");
    cams.style.cssText = "display:flex;flex-wrap:wrap;gap:4px";
    for (const c of ["south", "west", "top", "oblique"]) {
      const b = el("button", "", esc(t(`cam.${c}`, lang)));
      b.onclick = () => viewer.setCamera(c);
      cams.appendChild(b);
    }
    panel.appendChild(cams);
  }

  function range(min, max, step, value, apply, fmt) {
    const d = el("div", "s3d-range");
    const r = el("input"); r.type = "range"; r.min = min; r.max = max; r.step = step; r.value = value;
    const o = el("span", "", fmt(value));
    r.oninput = () => { o.textContent = fmt(+r.value); apply(+r.value); };
    d.append(r, o);
    return d;
  }

  // ---- legend
  const legend = el("div", "s3d-legend s3d-panel");
  ui.appendChild(legend);

  // ---- time bar
  const bar = el("div", "s3d-time s3d-panel");
  const bPrev = el("button", "", "◀"), bPlay = el("button", "", "▶"), bNext = el("button", "", "▶|");
  bPrev.title = t("ctl.prev", lang); bNext.title = t("ctl.next", lang); bPlay.title = t("ctl.play", lang);
  const slider = el("input"); slider.type = "range"; slider.min = 0; slider.max = Math.max(0, times.length - 1); slider.step = 1;
  const label = el("span", "s3d-t");
  bar.append(bPrev, bPlay, bNext, slider, label);
  if (times.length > 1 || (opts.releases || []).length) ui.appendChild(bar);

  const loaded = (i) => !!viewer.frames[i] && avail[i] !== false;
  const go = (i) => { if (loaded(i)) viewer.showFrame(i); };
  const hourly = () => viewer.trajVisible && viewer.trajVisible();
  const nHours = () => (viewer.traj ? viewer.traj.hours.length : 0);
  const stepHour = (d) => viewer.setHour((viewer.hour + d + nHours()) % nHours());
  const nextLoaded = (from, dir) => {
    for (let k = 1; k <= times.length; k++) {
      const i = (from + dir * k + times.length * 2) % times.length;
      if (loaded(i)) return i;
    }
    return from;
  };
  bPrev.onclick = () => (hourly() ? stepHour(-1) : go(nextLoaded(viewer.current, -1)));
  bNext.onclick = () => (hourly() ? stepHour(1) : go(nextLoaded(viewer.current, 1)));
  slider.oninput = () => {
    const i = +slider.value;
    if (hourly()) { viewer.setHour(i); return; }
    if (loaded(i)) go(i); else label.textContent = `${fmtTime(times[i].time, lang)} · ${t("ctl.unavailable", lang)}`;
  };
  let timer = null;
  const stopPlay = () => { clearInterval(timer); timer = null; bPlay.textContent = "▶"; bPlay.title = t("ctl.play", lang); };
  bPlay.onclick = () => {
    if (timer) { stopPlay(); return; }
    bPlay.textContent = "❚❚"; bPlay.title = t("ctl.pause", lang);
    timer = setInterval(() => (hourly() ? stepHour(1) : go(nextLoaded(viewer.current, 1))), hourly() ? 250 : 1000);
  };

  function update() {
    for (const b of views.querySelectorAll("button")) b.classList.toggle("on", b.dataset.v === viewer.view);
    const v = VIEWS.find((x) => x.id === viewer.view);
    capH.textContent = v ? t(v.titleKey, lang) : "";
    capP.textContent = v ? t(v.captionKey, lang) : "";
    const i = viewer.current;
    if (hourly() && viewer.hour >= 0) {
      slider.max = nHours() - 1;
      slider.value = viewer.hour;
      const fieldT = times[i] ? fmtTime(times[i].time, lang) : "";
      label.textContent = `${fmtTime(viewer.traj.hours[viewer.hour], lang)} · ${t("time.fields", lang, { t: fieldT })}`;
    } else if (i >= 0 && times[i]) {
      slider.max = Math.max(0, times.length - 1);
      slider.value = i;
      label.textContent = fmtTime(times[i].time, lang);
    }
    legend.innerHTML = "";
    for (const e of viewer.legend(lang)) {
      const d = el("div");
      if (e.ramp) {
        const lo = e.ramp[0], hi = e.ramp[e.ramp.length - 1];
        const stops = e.ramp.map(([v, c]) => `${rgb(c)} ${((v - lo[0]) / (hi[0] - lo[0]) * 100).toFixed(0)}%`).join(",");
        d.innerHTML = `<small>${esc(fmtVal(lo[0]))}</small><span class="s3d-ramp" style="background:linear-gradient(90deg,${stops})"></span><small>${esc(fmtVal(hi[0]))}</small> <span>${esc(e.label)}</span>`;
      } else {
        d.innerHTML = `<span class="s3d-sw" style="background:${e.color}"></span><span>${esc(e.label)}</span>`;
      }
      legend.appendChild(d);
    }
    legend.classList.toggle("hidden", !legend.children.length);
  }

  const prev = viewer.onchange;
  viewer.onchange = () => { update(); if (prev) prev(); };
  renderLayers();
  update();

  return {
    stop: stopPlay,
    setTimeIndex(i) { go(i); },
    setAvailable(i, ok) { avail[i] = ok; },
    refresh() { renderLayers(); update(); },
    destroy() {
      stopPlay();
      document.removeEventListener("fullscreenchange", onFs);
      viewer.onchange = prev;
      ui.remove();
    },
  };
}
