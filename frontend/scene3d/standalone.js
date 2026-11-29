// Entry point of the exported HTML page: reads the embedded data and mounts the viewer and
// its controls (no export buttons, language fixed at export time).
import { Viewer } from "fw3d/viewer.js";
import { mountControls } from "fw3d/controls.js";
import { parseFrame } from "fw3d/format.js";

const data = JSON.parse(document.getElementById("fw3d-data").textContent);
const host = document.getElementById("fw3d");
const buf = (b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)).buffer;

const viewer = new Viewer(host, { lang: data.lang });
viewer.setScene(data.meta);
viewer.current = data.state.frame;
const times = data.meta.times.map((t, i) => ({ ...t, available: !!data.frames[i] }));
const tr = data.trajectories;
const controls = mountControls(viewer, host, { lang: data.lang, times, releases: tr ? [tr.release] : [],
  release: tr ? tr.release : null });
data.frames.forEach((f, i) => { if (f) viewer.setFrame(i, parseFrame(buf(f))); });
if (tr) viewer.setTrajectories(tr);
viewer.state = data.state;
controls.refresh();
window.__fw3d = viewer;
