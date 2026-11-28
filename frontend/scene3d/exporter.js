// Exports of the 3-D view: PNG image (this file), MP4 video and standalone HTML page (below).
import { overlayInfo, drawOverlay } from "fw3d/overlay.js";

export function exportName(viewer, meta, ext) {
  const t = meta.times[viewer.current];
  const valid = t ? t.time.slice(0, 13).replace(/[-T:]/g, "") : "";
  const slug = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_|_$/g, "");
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
