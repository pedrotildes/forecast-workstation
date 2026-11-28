// Exports of the 3-D view: PNG image, MP4 video and standalone HTML page.
import { overlayInfo, drawOverlay } from "fw3d/overlay.js";
import { t } from "fw3d/i18n.js";

export function exportName(viewer, meta, ext) {
  const tm = meta.times[viewer.current];
  const valid = tm ? tm.time.slice(0, 13).replace(/[-T:]/g, "") : "";
  const slug = (s) => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_|_$/g, "");
  return `${slug(meta.event.name)}_${meta.model.id}_${valid}_${viewer.view || "3d"}.${ext}`;
}

export function composeFrame(viewer, meta, { width, height, background, lang }) {
  const canvas = viewer.renderTo(width, height, background, lang);
  drawOverlay(canvas.getContext("2d"), width, height, overlayInfo(viewer, meta, lang), background);
  return canvas;
}

export async function exportPNG(viewer, meta, { width, height, background = "white", lang = "pt" }) {
  const canvas = composeFrame(viewer, meta, { width, height, background, lang });
  return await new Promise((res, rej) => canvas.toBlob((b) => (b ? res(b) : rej(new Error("PNG"))), "image/png"));
}

// ------------------------------------------------------------------ video
// The sequence of what each video frame shows: an analysis index and a camera angle.
function videoPlan(viewer, { mode, fps, secondsPerStep, orbitSeconds, secondsPerHour }) {
  const plan = [];
  if (mode === "time" && viewer.trajVisible && viewer.trajVisible()) {
    // airstreams shown: the parcels move hour by hour
    const per = Math.max(1, Math.round(fps * secondsPerHour));
    viewer.traj.hours.forEach((_, h) => { for (let k = 0; k < per; k++) plan.push({ hour: h, frame: -1, angle: 0 }); });
  } else if (mode === "orbit") {
    const n = Math.round(fps * orbitSeconds);
    for (let k = 0; k < n; k++) plan.push({ frame: viewer.current, angle: (k / n) * Math.PI * 2 });
  } else {
    const per = Math.max(1, Math.round(fps * secondsPerStep));
    viewer.frames.forEach((f, i) => { if (f) for (let k = 0; k < per; k++) plan.push({ frame: i, angle: 0 }); });
  }
  return plan;
}

const even = (n) => Math.max(2, Math.round(n / 2) * 2);

export async function exportVideo(viewer, meta, opts = {}) {
  const { mode = "time", fps = 30, secondsPerStep = 1, orbitSeconds = 12, secondsPerHour = 0.25, lang = "pt",
    background = "dark", onProgress = () => {}, signal } = opts;
  const width = even(opts.width || 1920), height = even(opts.height || 1080);
  const saved = viewer.state;
  const plan = videoPlan(viewer, { mode, fps, secondsPerStep, orbitSeconds, secondsPerHour });
  if (!plan.length) throw new Error(t("exp.noVideo", lang));
  const target = viewer.controls.target.clone();
  const start = viewer.camera.position.clone().sub(target);
  const out = document.createElement("canvas");
  out.width = width; out.height = height;
  const draw = (step) => {
    if (step.hour !== undefined) { if (viewer.hour !== step.hour) viewer.setHour(step.hour); }
    else if (viewer.current !== step.frame) viewer.showFrame(step.frame);
    if (mode === "orbit") {
      const c = Math.cos(step.angle), s = Math.sin(step.angle);
      viewer.camera.position.set(target.x + start.x * c - start.z * s, target.y + start.y, target.z + start.x * s + start.z * c);
      viewer.camera.lookAt(target);
    }
    viewer.exportFrame(out);
    drawOverlay(out.getContext("2d"), width, height, overlayInfo(viewer, meta, lang), background);
  };
  const aborted = () => signal && signal.aborted;
  const interactive = viewer.controls.enabled;
  viewer.controls.enabled = false;              // no dragging while the video is recorded
  viewer.beginExport(width, height, background, lang);
  try {
    // ---- WebCodecs (frame-exact H.264)
    const codec = width * height > 1920 * 1088 ? "avc1.640033" : "avc1.640028";
    const cfg = { codec, width, height, bitrate: Math.round(width * height * fps * 0.12), framerate: fps };
    const webcodecs = typeof VideoEncoder !== "undefined" && (await VideoEncoder.isConfigSupported(cfg).catch(() => ({}))).supported;
    if (webcodecs) {
      const { Muxer, ArrayBufferTarget } = await import("mp4-muxer");
      const muxer = new Muxer({ target: new ArrayBufferTarget(), video: { codec: "avc", width, height, frameRate: fps },
        fastStart: "in-memory" });
      let failure = null;
      const enc = new VideoEncoder({ output: (chunk, m) => muxer.addVideoChunk(chunk, m), error: (e) => { failure = e; } });
      enc.configure(cfg);
      for (let k = 0; k < plan.length; k++) {
        if (aborted()) { enc.close(); throw new DOMException("cancelado", "AbortError"); }
        if (failure) throw failure;
        draw(plan[k]);
        const vf = new VideoFrame(out, { timestamp: Math.round((k * 1e6) / fps), duration: Math.round(1e6 / fps) });
        enc.encode(vf, { keyFrame: k % (fps * 2) === 0 });
        vf.close();
        while (enc.encodeQueueSize > 8) await new Promise((r) => setTimeout(r, 5));
        if (k % 5 === 0) { onProgress(k / plan.length); await new Promise((r) => setTimeout(r, 0)); }
      }
      await enc.flush();
      if (failure) throw failure;
      muxer.finalize();
      onProgress(1);
      return { blob: new Blob([muxer.target.buffer], { type: "video/mp4" }), ext: "mp4", warning: null };
    }
    // ---- MediaRecorder fallback (real time)
    if (typeof MediaRecorder === "undefined" || !out.captureStream) throw new Error(t("exp.noVideo", lang));
    const mp4 = MediaRecorder.isTypeSupported("video/mp4;codecs=avc1") ? "video/mp4;codecs=avc1"
      : MediaRecorder.isTypeSupported("video/mp4") ? "video/mp4" : null;
    const mime = mp4 || "video/webm";
    const rec = new MediaRecorder(out.captureStream(fps), { mimeType: mime, videoBitsPerSecond: cfg.bitrate });
    const chunks = [];
    rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
    const done = new Promise((res) => { rec.onstop = res; });
    rec.start();
    for (let k = 0; k < plan.length; k++) {
      if (aborted()) break;
      const t0 = performance.now();
      draw(plan[k]);
      if (k % 5 === 0) onProgress(k / plan.length);
      await new Promise((r) => setTimeout(r, Math.max(0, 1000 / fps - (performance.now() - t0))));
    }
    rec.stop();
    await done;
    if (aborted()) throw new DOMException("cancelado", "AbortError");
    onProgress(1);
    return { blob: new Blob(chunks, { type: mime }), ext: mp4 ? "mp4" : "webm", warning: mp4 ? null : t("exp.webm", lang) };
  } finally {
    viewer.endExport();
    viewer.controls.enabled = interactive;
    viewer.state = saved;
  }
}

// ------------------------------------------------------------------ standalone HTML page
export async function exportHTML(viewer, meta, frames, { lang = "pt", scope = "all", trajectories = null } = {}) {
  const { buildPage, MODULES, toBase64 } = await import("fw3d/htmlpage.js");
  const sources = {};
  await Promise.all(MODULES.map(async ([spec, path]) => {
    const r = await fetch(`/static/${path}`);
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
    sources[spec] = await r.text();
  }));
  let m = meta, fr = frames, state = viewer.state;
  if (scope === "current") {
    const i = viewer.current;
    m = { ...meta, times: [meta.times[i]] };
    fr = [frames[i]];
    state = { ...state, frame: 0 };
  }
  const data = { meta: m, lang, state, frames: fr.map((b) => (b ? toBase64(new Uint8Array(b)) : null)),
    trajectories: trajectories && viewer.trajVisible && viewer.trajVisible() ? trajectories : null };
  const title = t("html.title", lang, { event: meta.event.name, model: meta.model.name });
  const footer = `${meta.event.name} — ${meta.model.name} · ` +
    t("html.footer", lang, { date: new Date().toISOString().slice(0, 10), src: meta.model.source || meta.model.name });
  return new Blob([buildPage({ sources, data, lang, title, footer })], { type: "text/html" });
}
