// Title, legend, scale notes and data source drawn into exported images and video frames.
import { t } from "fw3d/i18n.js";
import { VIEWS } from "fw3d/views.js";
import { fmtTime } from "fw3d/controls.js";

export function overlayInfo(viewer, meta, lang) {
  const i = viewer.current;
  const time = meta.times[i] ? fmtTime(meta.times[i].time, lang) : "";
  const view = VIEWS.find((v) => v.id === viewer.view);
  const L = viewer.layers;
  const notes = [t("exag", lang, { n: viewer.exaggeration }) +
    (L.sheets?.visible ? " · " + t("deform", lang, { n: viewer.deformation }) : "")];
  if (L.sheets?.visible || L.warm?.visible || L.cold?.visible) notes.push(t("note.tanom", lang));
  let subtitle = t("analysis", lang, { t: time });
  if (viewer.trajVisible && viewer.trajVisible() && viewer.hour >= 0) {
    const tr = viewer.traj;
    subtitle = `${fmtTime(tr.hours[viewer.hour], lang)} · ${t("time.fields", lang, { t: time })}`;
    notes.push(t("traj.release", lang, { t: fmtTime(tr.release, lang) }) + " · " + t("traj.note", lang, { h: tr.step_h }));
  }
  notes.push(t("note.pref", lang));
  return {
    title: `${meta.event.name} — ${meta.model.name}`,
    subtitle: subtitle + (view ? ` · ${t(view.titleKey, lang)}` : ""),
    legend: viewer.legend(lang),
    notes,
    source: t("source", lang, { src: meta.model.source || meta.model.name }),
  };
}

const rgb = (c) => `rgb(${c.map(Math.round).join(",")})`;

export function drawOverlay(ctx, width, height, info, background = "white") {
  const dark = background === "dark";
  const fg = dark ? "#e8eef5" : "#111820", muted = dark ? "#a9b6c4" : "#3d4a58";
  const halo = dark ? "rgba(11,13,17,.85)" : "rgba(255,255,255,.9)";
  const u = Math.max(10, Math.round(width / 96));            // base text size
  const pad = Math.round(u * 1.2);
  const font = (px, w = 400) => `${w} ${px}px system-ui, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif`;
  const text = (s, x, y, px, color, weight = 400, align = "left") => {
    ctx.font = font(px, weight);
    ctx.textAlign = align;
    ctx.lineJoin = "round";
    ctx.lineWidth = Math.max(2, px / 5);
    ctx.strokeStyle = halo;
    ctx.strokeText(s, x, y);
    ctx.fillStyle = color;
    ctx.fillText(s, x, y);
  };
  ctx.save();
  ctx.textBaseline = "top";
  // title and subtitle, top left
  text(info.title, pad, pad, Math.round(u * 1.6), fg, 700);
  text(info.subtitle, pad, pad + u * 2.1, Math.round(u * 1.15), fg, 500);
  // notes and source, bottom left
  ctx.textBaseline = "alphabetic";
  const lines = [...info.notes, info.source];
  lines.forEach((s, k) => {
    const y = height - pad - (lines.length - 1 - k) * u * 1.35;
    text(s, pad, y, Math.round(u * (k === lines.length - 1 ? 0.9 : 0.95)), k === lines.length - 1 ? muted : fg);
  });
  // legend, bottom right (boxed)
  if (info.legend.length) {
    const lh = u * 1.5, sw = u, rampW = u * 9;
    ctx.font = font(Math.round(u * 0.95));
    const textW = Math.max(...info.legend.map((e) => ctx.measureText(e.label).width));
    const boxW = Math.max(...info.legend.map((e) => (e.ramp ? rampW + u * 3 : 0))) + textW + sw + u * 2.2;
    const boxH = info.legend.length * lh + u;
    const x0 = width - pad - boxW, y0 = height - pad - boxH;
    ctx.fillStyle = dark ? "rgba(14,17,22,.85)" : "rgba(255,255,255,.88)";
    ctx.strokeStyle = dark ? "#2a333e" : "#c9d1da";
    ctx.lineWidth = 1;
    ctx.fillRect(x0, y0, boxW, boxH);
    ctx.strokeRect(x0 + 0.5, y0 + 0.5, boxW - 1, boxH - 1);
    info.legend.forEach((e, k) => {
      const cy = y0 + u * 0.5 + k * lh + lh / 2;
      let x = x0 + u * 0.8;
      if (e.ramp) {
        const lo = e.ramp[0][0], hi = e.ramp[e.ramp.length - 1][0];
        const g = ctx.createLinearGradient(x, 0, x + rampW, 0);
        for (const [v, c] of e.ramp) g.addColorStop((v - lo) / (hi - lo), rgb(c));
        ctx.fillStyle = g;
        ctx.fillRect(x, cy - u * 0.35, rampW, u * 0.7);
        ctx.textBaseline = "middle";
        text(String(lo), x - u * 0.2, cy, Math.round(u * 0.8), muted, 400, "right");
        text(String(hi), x + rampW + u * 0.2, cy, Math.round(u * 0.8), muted);
        x += rampW + u * 2.4;
      } else {
        ctx.fillStyle = e.color;
        ctx.fillRect(x, cy - sw / 2, sw, sw);
        ctx.strokeStyle = dark ? "rgba(255,255,255,.3)" : "rgba(0,0,0,.35)";
        ctx.strokeRect(x + 0.5, cy - sw / 2 + 0.5, sw - 1, sw - 1);
        x += sw + u * 0.6;
      }
      ctx.textBaseline = "middle";
      text(e.label, x, cy, Math.round(u * 0.95), fg);
    });
  }
  ctx.restore();
}
