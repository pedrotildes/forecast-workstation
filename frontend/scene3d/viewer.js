// 3-D model of a depression — Three.js scene.
//
// Local coordinates (inside the `world` group): x east and y north in km from the centre of the
// box, z height in km. The group is rotated so that z points up (world y) and north is world −z,
// and scaled along z by the vertical exaggeration — changing it never rebuilds meshes.
import * as THREE from "three";
import { OrbitControls } from "three/addons/OrbitControls.js";
import { contourLines, marchingCubes } from "fw3d/marching.js";
import { t } from "fw3d/i18n.js";
import { DEFAULTS, LAYERS, VIEWS } from "fw3d/views.js";

const KM_DEG = 111.2;
const TOP_KM = 16;
const BG = { dark: 0x0b0d11, white: 0xffffff };
// axis label colours on a dark (screen) or light (exported image) background
const INK = { light: { km: "#dbe3ec", hpa: "#9fb3c8", ll: "#b8c4d2" }, dark: { km: "#1d2733", hpa: "#3d5066", ll: "#33414f" } };

// terrain colours (m → rgb)
const TERRAIN = [[0, [79, 121, 66]], [400, [138, 154, 91]], [900, [181, 155, 106]], [1800, [150, 120, 90]],
  [2800, [232, 232, 232]]];
const SEA = [35, 65, 90];
// temperature anomaly (K), diverging; height of the 2 PVU surface (km), sequential
export const TANOM_RAMP = [[-6, [33, 102, 172]], [-3, [103, 169, 207]], [-1, [209, 229, 240]], [0, [247, 247, 247]],
  [1, [253, 219, 199]], [3, [239, 138, 98]], [6, [178, 24, 43]]];
export const HEIGHT_RAMP = [[4, [68, 1, 84]], [7, [59, 82, 139]], [9, [33, 145, 140]], [11, [94, 201, 98]],
  [14, [253, 231, 37]]];
const ISO_IDS = LAYERS.filter((l) => l.kind === "iso").map((l) => l.id);
const TRAJ_IDS = LAYERS.filter((l) => l.kind === "traj").map((l) => l.id);
const TRAIL_H = 6;                       // hours of bright trail behind each parcel
const LAYER = Object.fromEntries(LAYERS.map((l) => [l.id, l]));
const CACHE_MAX = 160;

function ramp(stops, v) {
  if (v <= stops[0][0]) return stops[0][1];
  for (let i = 1; i < stops.length; i++) {
    if (v <= stops[i][0]) {
      const [a, ca] = stops[i - 1], [b, cb] = stops[i];
      const f = (v - a) / (b - a);
      return ca.map((c, k) => c + f * (cb[k] - c));
    }
  }
  return stops[stops.length - 1][1];
}

function label(text, { color = "#dbe3ec", px = 30, height = 70, bg = null } = {}) {
  const c = document.createElement("canvas");
  const ctx = c.getContext("2d");
  ctx.font = `600 ${px}px system-ui, -apple-system, Segoe UI, sans-serif`;
  const w = Math.ceil(ctx.measureText(text).width) + 16;
  c.width = w; c.height = px + 14;
  ctx.font = `600 ${px}px system-ui, -apple-system, Segoe UI, sans-serif`;
  if (bg) { ctx.fillStyle = bg; ctx.fillRect(0, 0, c.width, c.height); }
  ctx.fillStyle = color;
  ctx.textBaseline = "middle";
  ctx.fillText(text, 8, c.height / 2);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true }));
  sp.scale.set(height * c.width / c.height, height, 1);
  sp.renderOrder = 10;
  return sp;
}

function disposeTree(obj) {
  obj.traverse((o) => {
    if (o.geometry) o.geometry.dispose();
    if (o.material) {
      for (const m of [].concat(o.material)) { if (m.map) m.map.dispose(); m.dispose(); }
    }
  });
}

export class Viewer {
  constructor(container, opts = {}) {
    this.container = container;
    this.lang = opts.lang || "pt";
    this.exaggeration = DEFAULTS.exaggeration;
    this.deformation = DEFAULTS.deformation;
    this.frames = [];
    this.current = -1;
    this.view = null;
    this.layers = {};
    for (const l of LAYERS) this.layers[l.id] = this.defaultLayer(l, false);
    this.cache = new Map();             // "frame|layer|iso" → BufferGeometry
    this.cameraId = "oblique";
    this.ink = INK.light;
    this.onchange = null;

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: false });
    this.renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    this.renderer.setClearColor(BG.dark, 1);
    container.appendChild(this.renderer.domElement);
    this.renderer.domElement.className = "s3d-canvas";

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(35, 1, 5, 60000);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x445566, 1.6));
    const sun = new THREE.DirectionalLight(0xffffff, 1.6);
    sun.position.set(-1500, 3000, 2000);
    this.scene.add(sun);

    this.world = new THREE.Group();
    this.world.rotation.x = -Math.PI / 2;
    this.world.scale.z = this.exaggeration;
    this.scene.add(this.world);
    this.groups = {};
    this.traj = null;
    this.hour = -1;
    for (const id of ["terrain", "coast", "isobars", "box", "sheets", "arrows", ...ISO_IDS, ...TRAJ_IDS]) {
      this.groups[id] = new THREE.Group();
      this.world.add(this.groups[id]);
    }
    this.axes = new THREE.Group();          // labels live in world space (not z-scaled)
    this.scene.add(this.axes);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.addEventListener("change", () => this.render());

    this.badge = document.createElement("div");
    this.badge.className = "s3d-badge";
    container.appendChild(this.badge);

    this._resize = new ResizeObserver(() => this.resize());
    this._resize.observe(container);
    this.resize();
  }

  // ------------------------------------------------------------------ scene setup
  setScene(meta) {
    this.meta = meta;
    this.frames = new Array(meta.times.length).fill(null);
    this.current = -1;
    this.grid = null;
    this.clearCache();
    if (!this.view) this.applyView("geral", { silent: true });
    const b = meta.box;
    this.lat0 = (b.lat0 + b.lat1) / 2;
    this.lon0 = (b.lon0 + b.lon1) / 2;
    this.kx = KM_DEG * Math.cos(this.lat0 * Math.PI / 180);
    this.extent = { x0: this.X(b.lon0), x1: this.X(b.lon1), y0: this.Y(b.lat0), y1: this.Y(b.lat1) };
    for (const id of Object.keys(this.groups)) this.clear(id);
    this.buildCoast();
    this.buildBox();
    this.buildAxes();
    this.setCamera(this.cameraId);
    this.updateBadge();
    this.render();
  }

  X(lon) { return (lon - this.lon0) * this.kx; }
  Y(lat) { return (lat - this.lat0) * KM_DEG; }

  clear(id) {
    const g = this.groups[id];
    for (const c of [...g.children]) { g.remove(c); disposeTree(c); }
  }

  setFrame(i, frame) {
    this.frames[i] = frame;
    if (!this.grid) this.buildGrid(frame);
    if (this.current === i) this.showFrame(i);
    this.schedulePrecompute();
  }

  buildGrid(frame) {
    const h = frame.header;
    const xs = Float32Array.from(h.lons, (l) => this.X(l));
    const ys = Float32Array.from(h.lats, (l) => this.Y(l));
    const zs = Float32Array.from(h.z, (z) => z / 1000);
    this.grid = { nx: xs.length, ny: ys.length, nz: zs.length, xs, ys, zs };
    this.terrain = frame.fields.get("terrain")?.data || new Float32Array(xs.length * ys.length);
    this.buildTerrain();
  }

  terrainAt(x, y) {
    const g = this.grid;
    if (!g) return 0;
    const fi = (x - g.xs[0]) / (g.xs[1] - g.xs[0]), fj = (y - g.ys[0]) / (g.ys[1] - g.ys[0]);
    const i = Math.max(0, Math.min(g.nx - 2, Math.floor(fi))), j = Math.max(0, Math.min(g.ny - 2, Math.floor(fj)));
    const u = Math.max(0, Math.min(1, fi - i)), v = Math.max(0, Math.min(1, fj - j));
    const T = this.terrain, n = g.nx;
    const a = T[j * n + i], b = T[j * n + i + 1], c = T[(j + 1) * n + i], d = T[(j + 1) * n + i + 1];
    const val = (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v;
    return Number.isNaN(val) ? 0 : val / 1000;
  }

  buildTerrain() {
    this.clear("terrain");
    const { nx, ny, xs, ys } = this.grid;
    const pos = new Float32Array(nx * ny * 3), col = new Float32Array(nx * ny * 3);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const p = j * nx + i;
      const h = Number.isNaN(this.terrain[p]) ? 0 : this.terrain[p];
      pos.set([xs[i], ys[j], h / 1000], p * 3);
      const c = h < 20 ? SEA : ramp(TERRAIN, h);
      col.set(c.map((v) => v / 255), p * 3);
    }
    const idx = [];
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
      const a = j * nx + i, b = a + 1, c = a + nx, d = c + 1;
      idx.push(a, b, d, a, d, c);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    geo.setIndex(idx);
    geo.computeVertexNormals();
    const mesh = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }));
    this.groups.terrain.add(mesh);
    this.groups.terrain.visible = this.layers.terrain.visible;
    this.buildCoast();      // coast drawn just above the relief
  }

  buildCoast() {
    this.clear("coast");
    const pts = [];
    for (const line of this.meta.coast || []) {
      for (let k = 0; k < line.length - 1; k++) {
        const [a, b] = [line[k], line[k + 1]];
        const xa = this.X(a[0]), ya = this.Y(a[1]), xb = this.X(b[0]), yb = this.Y(b[1]);
        pts.push(xa, ya, this.terrainAt(xa, ya) + 0.01, xb, yb, this.terrainAt(xb, yb) + 0.01);
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    this.groups.coast.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0xf2efe6 })));
    this.groups.coast.visible = this.layers.coast.visible;
  }

  buildBox() {
    this.clear("box");
    const { x0, x1, y0, y1 } = this.extent;
    const z1 = TOP_KM;
    const c = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
    const pts = [];
    for (let k = 0; k < 4; k++) {
      const [a, b] = [c[k], c[(k + 1) % 4]];
      pts.push(a[0], a[1], 0, b[0], b[1], 0, a[0], a[1], z1, b[0], b[1], z1, a[0], a[1], 0, a[0], a[1], z1);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    this.groups.box.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x55606e, transparent: true, opacity: 0.6 })));
  }

  // world position of a local point (labels are not inside the scaled group)
  W(x, y, zkm) { return new THREE.Vector3(x, zkm * this.exaggeration, -y); }

  buildAxes() {
    for (const c of [...this.axes.children]) { this.axes.remove(c); disposeTree(c); }
    if (!this.meta) return;
    const { x0, x1, y0, y1 } = this.extent;
    const span = Math.max(x1 - x0, y1 - y0);
    const hl = span / 45;                                     // label height (world units)
    // vertical axis: km at the south-west corner, ≈ hPa at the north-west corner; label size
    // and spacing follow the exaggeration so they never overlap
    const zstep = 2 * this.exaggeration < hl * 1.3 ? 4 : 2;
    const hv = Math.min(hl, zstep * this.exaggeration * 0.7);
    for (let z = 0; z <= TOP_KM; z += zstep) {
      const s = label(`${z} ${t("axis.km", this.lang)}`, { height: hv, color: this.ink.km });
      s.position.copy(this.W(x0, y0, z)).add(new THREE.Vector3(-hl * 1.6, 0, hl * 0.3));
      this.axes.add(s);
    }
    for (const r of this.meta.p_ref || []) {
      if (![850, 700, 500, 300, 200, 100].includes(r.p)) continue;
      const s = label(t("axis.hpa", this.lang, { p: r.p }), { height: hv * 0.85, color: this.ink.hpa });
      s.position.copy(this.W(x0, y1, r.z / 1000)).add(new THREE.Vector3(-hl * 2.2, 0, 0));
      this.axes.add(s);
    }
    // latitude / longitude along the west and south edges of the floor
    const b = this.meta.box;
    const step = Math.max(b.lat1 - b.lat0, b.lon1 - b.lon0) > 40 ? 10 : 5;
    const fmtLat = (v) => `${Math.abs(v)}°${v >= 0 ? "N" : "S"}`;
    const fmtLon = (v) => `${Math.abs(v)}°${v >= 0 ? "E" : "W"}`;
    for (let la = Math.ceil(b.lat0 / step) * step; la <= b.lat1; la += step) {
      const s = label(fmtLat(la), { height: hl * 0.9, color: this.ink.ll });
      s.position.copy(this.W(x0, this.Y(la), 0)).add(new THREE.Vector3(-hl * 1.8, 0, 0));
      this.axes.add(s);
    }
    for (let lo = Math.ceil(b.lon0 / step) * step; lo <= b.lon1; lo += step) {
      const s = label(fmtLon(lo), { height: hl * 0.9, color: this.ink.ll });
      s.position.copy(this.W(this.X(lo), y0, 0)).add(new THREE.Vector3(0, 0, hl * 1.4));
      this.axes.add(s);
    }
  }

  // ------------------------------------------------------------------ per instant
  showFrame(i) {
    this.current = i;
    const f = this.frames[i];
    if (!f) return;
    this.buildIsobars(f);
    this.buildSheets(f);
    this.buildArrows(f);
    for (const id of ISO_IDS) this.buildIso(id);
    this.applyVisibility();
    this.updateBadge();
    this.render();
    if (this.onchange) this.onchange();
  }

  buildIsobars(f) {
    this.clear("isobars");
    const msl = f.fields.get("msl");
    if (!msl || !this.grid) return;
    const { nx, ny, xs, ys } = this.grid;
    let lo = Infinity, hi = -Infinity;
    for (const v of msl.data) if (!Number.isNaN(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    const pts = [];
    for (let p = Math.ceil(lo / 4) * 4; p <= hi; p += 4) {
      const seg = contourLines(msl.data, [ny, nx], p, { x: xs, y: ys });
      for (let k = 0; k < seg.length; k += 4) {
        pts.push(seg[k], seg[k + 1], this.terrainAt(seg[k], seg[k + 1]) + 0.02,
          seg[k + 2], seg[k + 3], this.terrainAt(seg[k + 2], seg[k + 3]) + 0.02);
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    this.groups.isobars.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x111111 })));
    this.groups.isobars.visible = this.layers.isobars.visible;
  }


  // ------------------------------------------------------------------ layers
  applyView(id, { silent = false } = {}) {
    const v = VIEWS.find((x) => x.id === id) || VIEWS[0];
    this.view = v.id;
    for (const l of LAYERS) this.layers[l.id] = this.defaultLayer(l, v.layers[l.id]);
    if (silent) return;
    this.setCamera(v.camera);
    this.refresh();
  }

  defaultLayer(l, on) {
    const st = { visible: !!on, iso: l.iso, opacity: l.opacity };
    if (l.kind === "arrows") st.level = (on && on.level) || DEFAULTS.arrowsLevel;
    if (l.kind === "sheets") { st.levels = { 850: true, 500: true, 300: true }; st.opacity = 0.88; }
    if (l.kind === "traj") st.count = (this.layers[l.id] && this.layers[l.id].count) || DEFAULTS.trajCount;
    return st;
  }

  // empties the scene (a new event/model is being loaded): nothing of the previous one stays
  reset() {
    this.meta = null;
    this.frames = [];
    this.current = -1;
    this.grid = null;
    this.clearCache();
    this.traj = null;
    this.hour = -1;
    for (const id of Object.keys(this.groups)) this.clear(id);
    for (const c of [...this.axes.children]) { this.axes.remove(c); disposeTree(c); }
    this.badge.textContent = "";
    this.renderer.render(this.scene, this.camera);
  }

  setLayer(id, patch) {
    Object.assign(this.layers[id], patch);
    this.refresh(id);
  }

  refresh(id) {
    const f = this.frames[this.current];
    if (f) {
      if (!id || id === "sheets") this.buildSheets(f);
      if (!id || id === "arrows") this.buildArrows(f);
      for (const k of ISO_IDS) if (!id || id === k) this.buildIso(k);
    }
    for (const k of TRAJ_IDS) if (!id || id === k) this.buildTraj(k);
    this.applyVisibility();
    this.updateBadge();
    this.render();
    this.schedulePrecompute();
    if (this.onchange) this.onchange();
  }

  applyVisibility() {
    for (const [id, g] of Object.entries(this.groups)) {
      if (id === "box") continue;
      g.visible = !!this.layers[id]?.visible && this.available(id);
    }
  }

  available(id) {
    const l = LAYER[id];
    const f = this.frames[this.current] || this.frames.find((x) => x);
    if (!l || !f) return true;
    if (l.kind === "iso") return f.fields.has(l.field);
    if (l.kind === "sheets" || l.kind === "arrows") return (f.header.sheets || []).length > 0;
    if (l.kind === "isobars") return f.fields.has("msl");
    if (l.kind === "traj") return !!(this.traj || (this.meta && (this.meta.releases || []).length));
    return true;
  }

  layerInfo() {
    return LAYERS.map((l) => ({ id: l.id, kind: l.kind, visible: this.layers[l.id].visible, iso: this.layers[l.id].iso,
      opacity: this.layers[l.id].opacity, level: this.layers[l.id].level, levels: this.layers[l.id].levels,
      count: this.layers[l.id].count, color: l.color,
      unit: l.unit, min: l.min, max: l.max,
      step: l.step, labelKey: l.labelKey, available: this.available(l.id) }));
  }

  legend(lang = this.lang) {
    const out = [];
    for (const l of LAYERS) {
      const st = this.layers[l.id];
      if (!st.visible || !this.available(l.id)) continue;
      const v = Math.abs(st.iso) < 1 ? String(st.iso).replace(".", lang === "pt" ? "," : ".") : st.iso;
      if (l.kind === "sheets") out.push({ label: t("legend.tanom", lang), ramp: TANOM_RAMP });
      else if (l.kind === "iso" && l.colorBy === "height") {
        out.push({ label: t(l.labelKey, lang, { v }), color: "#21918c" });
        out.push({ label: t("legend.height", lang), ramp: HEIGHT_RAMP });
      } else if (l.kind === "iso") out.push({ label: t(l.labelKey, lang, { v }), color: l.color });
      else if (l.kind === "arrows") out.push({ label: `${t(l.labelKey, lang)} · ${st.level} hPa`, color: "#ffd166" });
      else if (l.kind === "traj" && this.traj) {
        const c = this.traj.counts || {};
        out.push({ label: `${t(l.labelKey, lang)} · ${t("traj.count", lang, { n: c[l.stream] ?? 0, N: c.seeds ?? 0 })}`,
          color: l.color });
        if (l.stream === "di" && !(c.di > 0)) out.push({ label: t("traj.noDI", lang), color: "rgba(0,0,0,0)" });
      }
    }
    return out;
  }


  // ------------------------------------------------------------------ airstream trajectories
  // data: JSON of /api/cases/{eid}/scene3d/trajectories; pts[k] is the parcel at hour k
  setTrajectories(data) {
    this.traj = data;
    this.hour = -1;
    for (const id of TRAJ_IDS) this.buildTraj(id);
    if (data) {
      const ft = this.meta && this.meta.times[this.current] ? this.meta.times[this.current].time : null;
      const k = ft ? data.hours.indexOf(ft) : -1;
      this.setHour(k >= 0 ? k : 0);
    }
    this.applyVisibility();
    this.render();
    if (this.onchange) this.onchange();
  }

  trajInfo() {
    if (!this.traj) return null;
    const { release, hours, counts, step_h } = this.traj;
    return { release, hours, counts, step_h };
  }

  trajVisible() {
    return !!this.traj && TRAJ_IDS.some((id) => this.layers[id] && this.layers[id].visible);
  }

  _inBox(lon, lat) {
    const b = this.meta && this.meta.box;
    return !b || (lon >= b.lon0 && lon <= b.lon1 && lat >= b.lat0 && lat <= b.lat1);
  }

  buildTraj(id) {
    this.clear(id);
    const l = LAYER[id], st = this.layers[id];
    if (!this.traj || !st || !st.visible) return;
    const list = (this.traj.streams[l.stream] || []).slice(0, st.count || DEFAULTS.trajCount);
    const pts = [];
    for (const tr of list) {
      const P = tr.pts;
      for (let k = 0; k < P.length - 1; k++) {
        const [a, b] = [P[k], P[k + 1]];
        if (!this._inBox(a[0], a[1]) || !this._inBox(b[0], b[1])) continue;
        pts.push(this.X(a[0]), this.Y(a[1]), a[3] / 1000, this.X(b[0]), this.Y(b[1]), b[3] / 1000);
      }
    }
    const g = this.groups[id];
    const lineGeo = new THREE.BufferGeometry();
    lineGeo.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    const lines = new THREE.LineSegments(lineGeo, new THREE.LineBasicMaterial({ color: l.color, transparent: true,
      opacity: 0.35, depthWrite: false }));
    lines.renderOrder = 4;
    g.add(lines);
    // moving parcels and their trails, updated by setHour()
    const span = Math.max(this.extent.x1 - this.extent.x0, this.extent.y1 - this.extent.y0);
    const parcels = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ color: l.color,
      size: span / 60, sizeAttenuation: true, depthTest: false }));
    parcels.renderOrder = 6;
    parcels.userData.role = "parcels";
    const trail = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: l.color }));
    trail.renderOrder = 5;
    trail.userData.role = "trail";
    g.add(trail, parcels);
    g.userData.list = list;
    this._placeParcels(id);
  }

  _placeParcels(id) {
    const g = this.groups[id];
    const list = g.userData.list;
    if (!list) return;
    const h = this.hour;
    const head = [], trail = [];
    for (const tr of list) {
      const P = tr.pts;
      if (h < 0 || h >= P.length) continue;
      const c = P[h];
      if (!this._inBox(c[0], c[1])) continue;
      head.push(this.X(c[0]), this.Y(c[1]), c[3] / 1000);
      for (let k = Math.max(0, h - TRAIL_H); k < h; k++) {
        const [a, b] = [P[k], P[k + 1]];
        if (!this._inBox(a[0], a[1]) || !this._inBox(b[0], b[1])) continue;
        trail.push(this.X(a[0]), this.Y(a[1]), a[3] / 1000, this.X(b[0]), this.Y(b[1]), b[3] / 1000);
      }
    }
    for (const o of g.children) {
      if (o.userData.role === "parcels") o.geometry.setAttribute("position", new THREE.Float32BufferAttribute(head, 3));
      if (o.userData.role === "trail") o.geometry.setAttribute("position", new THREE.Float32BufferAttribute(trail, 3));
    }
  }

  // hour index of the trajectories: parcels move hourly; the fields shown are those of the
  // latest analysis at or before that hour (never interpolated)
  setHour(i) {
    if (!this.traj) return;
    const n = this.traj.hours.length;
    this.hour = Math.max(0, Math.min(n - 1, i));
    const when = this.traj.hours[this.hour];
    let f = -1;
    if (this.meta) this.meta.times.forEach((t, k) => { if (t.time <= when && this.frames[k]) f = k; });
    for (const id of TRAJ_IDS) this._placeParcels(id);
    if (f >= 0 && f !== this.current) this.showFrame(f);
    else { this.render(); if (this.onchange) this.onchange(); }
  }

  // isosurface geometry of one frame (cached)
  isoGeometry(i, id) {
    const l = LAYER[id], st = this.layers[id], f = this.frames[i];
    if (!f || !this.grid || !f.fields.has(l.field)) return null;
    const key = `${i}|${id}|${st.iso}`;
    let geo = this.cache.get(key);
    if (geo) { this.cache.delete(key); this.cache.set(key, geo); return geo; }     // LRU touch
    const { nx, ny, nz, xs, ys, zs } = this.grid;
    const { positions, normals } = marchingCubes(f.fields.get(l.field).data, [nz, ny, nx], st.iso,
      { x: xs, y: ys, z: zs }, l.sense);
    geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setAttribute("normal", new THREE.BufferAttribute(normals, 3));
    if (l.colorBy === "height") {
      const col = new Float32Array(positions.length);
      for (let p = 0; p < positions.length; p += 3) col.set(ramp(HEIGHT_RAMP, positions[p + 2]).map((c) => c / 255), p);
      geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    }
    this.cache.set(key, geo);
    while (this.cache.size > CACHE_MAX) {
      const [k, g] = this.cache.entries().next().value;
      this.cache.delete(k);
      if (!this.groups[k.split("|")[1]]?.children.some((m) => m.geometry === g)) g.dispose();
    }
    return geo;
  }

  clearCache() {
    for (const g of this.cache.values()) g.dispose();
    this.cache.clear();
  }

  buildIso(id) {
    const g = this.groups[id];
    for (const c of [...g.children]) { g.remove(c); c.material.dispose(); }   // geometry stays cached
    const st = this.layers[id];
    if (!st.visible) return;
    const geo = this.isoGeometry(this.current, id);
    if (!geo || !geo.attributes.position.count) return;
    const l = LAYER[id];
    const mat = new THREE.MeshPhongMaterial({
      color: l.colorBy ? 0xffffff : l.color, vertexColors: !!l.colorBy, side: THREE.DoubleSide,
      transparent: st.opacity < 1, opacity: st.opacity, depthWrite: true, shininess: 25 });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.renderOrder = 2;
    g.add(mesh);
  }

  // pre-computes the visible isosurfaces of every loaded frame, one per tick
  schedulePrecompute() {
    if (this._pre) return;
    const step = () => {
      this._pre = 0;
      for (let i = 0; i < this.frames.length; i++) {
        if (!this.frames[i]) continue;
        for (const id of ISO_IDS) {
          const st = this.layers[id];
          if (!st.visible || this.cache.has(`${i}|${id}|${st.iso}`) || !this.frames[i].fields.has(LAYER[id].field)) continue;
          this.isoGeometry(i, id);
          this._pre = setTimeout(step, 0);
          return;
        }
      }
    };
    this._pre = setTimeout(step, 0);
  }

  // isobaric surfaces at the height of the geopotential; the deviation from the mean of each
  // latitude row is amplified by the deformation factor (×1 = true geometry), so the large-scale
  // north–south slope stays at true scale and only the local dips and rises are enlarged.
  // A surface never goes below the relief.
  sheetZ(gh) {
    const { nx, ny } = this.grid;
    const z = new Float32Array(nx * ny);
    for (let j = 0; j < ny; j++) {
      let sum = 0, n = 0;
      for (let i = 0; i < nx; i++) { const v = gh[j * nx + i]; if (!Number.isNaN(v)) { sum += v; n++; } }
      const mean = n ? sum / n : 0;
      for (let i = 0; i < nx; i++) {
        const q = j * nx + i, v = gh[q];
        const zz = (Number.isNaN(v) ? mean : mean + (v - mean) * this.deformation) / 1000;
        const floor = (Number.isNaN(this.terrain[q]) ? 0 : this.terrain[q]) / 1000 + 0.05;
        z[q] = Math.max(zz, floor);
      }
    }
    return z;
  }

  buildSheets(f) {
    this.clear("sheets");
    if (!this.grid || !this.layers.sheets.visible) return;
    const { nx, ny, xs, ys } = this.grid;
    this._sheetZ = {};
    const st = this.layers.sheets;
    for (const p of f.header.sheets || []) {
      const gh = f.fields.get(`gh_${p}`), ta = f.fields.get(`tanom_${p}`);
      if (!gh || (st.levels && st.levels[p] === false)) continue;
      const z = this.sheetZ(gh.data);
      this._sheetZ[p] = z;
      const pos = new Float32Array(nx * ny * 3), col = new Float32Array(nx * ny * 3);
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
        const q = j * nx + i;
        pos.set([xs[i], ys[j], z[q]], q * 3);
        const a = ta ? ta.data[q] : 0;
        col.set(ramp(TANOM_RAMP, Number.isNaN(a) ? 0 : a).map((c) => c / 255), q * 3);
      }
      const idx = [];
      for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
        const a = j * nx + i, b = a + 1, c = a + nx, d = c + 1;
        idx.push(a, b, d, a, d, c);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
      geo.setIndex(idx);
      geo.computeVertexNormals();
      const mesh = new THREE.Mesh(geo, new THREE.MeshPhongMaterial({ vertexColors: true, side: THREE.DoubleSide,
        transparent: st.opacity < 1, opacity: st.opacity, shininess: 15 }));
      mesh.renderOrder = 1;
      this.groups.sheets.add(mesh);
      // level name at the west edge
      const s = label(`${p} hPa`, { height: (this.extent.y1 - this.extent.y0) / 40, color: "#ffffff", bg: "rgba(11,13,17,.55)" });
      const jm = Math.floor(ny / 2);
      s.position.set(xs[0], ys[jm], z[jm * nx]);
      s.scale.z = 1;
      s.userData.fixed = true;
      this.groups.sheets.add(s);
    }
  }

  buildArrows(f) {
    this.clear("arrows");
    const st = this.layers.arrows;
    if (!this.grid || !st.visible) return;
    const p = (f.header.sheets || []).includes(st.level) ? st.level : (f.header.sheets || [])[0];
    const u = f.fields.get(`u_${p}`), v = f.fields.get(`v_${p}`), gh = f.fields.get(`gh_${p}`);
    if (!u || !v || !gh) return;
    const z = this.layers.sheets.visible && this._sheetZ?.[p] ? this._sheetZ[p] : Float32Array.from(gh.data, (x) => x / 1000);
    const { nx, ny, xs, ys } = this.grid;
    const k = 3, scale = 3.2;          // every 3rd point (~1.5°); 3.2 km per m/s
    const pts = [];
    for (let j = 1; j < ny - 1; j += k) for (let i = 1; i < nx - 1; i += k) {
      const q = j * nx + i;
      const uu = u.data[q], vv = v.data[q];
      if (Number.isNaN(uu) || Number.isNaN(vv)) continue;
      const x0 = xs[i], y0 = ys[j], z0 = z[q] + 0.15;
      const x1 = x0 + uu * scale, y1 = y0 + vv * scale;
      pts.push(x0, y0, z0, x1, y1, z0);
      const a = Math.atan2(vv, uu), hlen = Math.hypot(uu, vv) * scale * 0.3;
      for (const da of [2.6, -2.6]) pts.push(x1, y1, z0, x1 + hlen * Math.cos(a + da), y1 + hlen * Math.sin(a + da), z0);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    const lines = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0xffd166 }));
    lines.renderOrder = 3;
    this.groups.arrows.add(lines);
  }

  // ------------------------------------------------------------------ view controls
  setExaggeration(x) {
    this.exaggeration = x;
    this.world.scale.z = x;
    this.buildAxes();
    this.updateBadge();
    this.render();
    if (this.onchange) this.onchange();
  }

  setDeformation(x) {
    this.deformation = x;
    const f = this.frames[this.current];
    if (f) { this.buildSheets(f); this.buildArrows(f); }
    this.updateBadge();
    this.render();
    if (this.onchange) this.onchange();
  }

  setCamera(id) {
    this.cameraId = id;
    if (!this.extent) return;
    const { x0, x1, y0, y1 } = this.extent;
    const H = TOP_KM * this.exaggeration;
    // distance that fits the bounding sphere of the box in the narrower field of view
    const R = 0.5 * Math.hypot(x1 - x0, y1 - y0, H);
    const vfov = this.camera.fov * Math.PI / 360;
    const hfov = Math.atan(Math.tan(vfov) * this.camera.aspect);
    const D = R / Math.sin(Math.min(vfov, hfov)) * 0.95;
    const target = new THREE.Vector3((x0 + x1) / 2, H * 0.2, -(y0 + y1) / 2);
    const off = {
      south: [0, D * 0.26, D * 0.97],
      west: [-D * 0.97, D * 0.26, 0],
      top: [0, D, 0.01],
      oblique: [-D * 0.45, D * 0.55, D * 0.7],
    }[id] || [0, D * 0.5, D * 0.87];
    this.camera.position.set(target.x + off[0], target.y + off[1], target.z + off[2]);
    this.controls.target.copy(target);
    this.controls.update();
    this.render();
  }

  updateBadge() {
    let s = t("exag", this.lang, { n: this.exaggeration });
    if (this.layers.sheets?.visible) s += " · " + t("deform", this.lang, { n: this.deformation });
    this.badge.textContent = s;
  }

  get state() {
    return {
      frame: this.current, hour: this.hour, view: this.view, exaggeration: this.exaggeration,
      deformation: this.deformation,
      layers: JSON.parse(JSON.stringify(this.layers)),
      camera: { position: this.camera.position.toArray(), target: this.controls.target.toArray() },
    };
  }

  set state(s) {
    if (s.layers) this.layers = JSON.parse(JSON.stringify(s.layers));
    if (s.view !== undefined) this.view = s.view;
    if (s.deformation) this.deformation = s.deformation;
    if (s.exaggeration) this.setExaggeration(s.exaggeration);
    if (s.camera) {
      this.camera.position.fromArray(s.camera.position);
      this.controls.target.fromArray(s.camera.target);
      this.controls.update();
    }
    if (s.frame !== undefined && s.frame >= 0) this.showFrame(s.frame);
    for (const id of TRAJ_IDS) this.buildTraj(id);
    if (this.traj && s.hour !== undefined && s.hour >= 0) this.setHour(s.hour);
    this.render();
  }

  // ------------------------------------------------------------------ rendering
  resize() {
    if (this._export) return;
    const w = this.container.clientWidth || 800, h = this.container.clientHeight || 600;
    this.renderer.setSize(w, h, false);
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.render();
  }

  render() {
    if (this._raf || this._export) return;
    this._raf = requestAnimationFrame(() => {
      this._raf = 0;
      this.renderer.render(this.scene, this.camera);
    });
  }

  // exports: beginExport() sets the renderer to width × height (axis labels in the export
  // language, dark on light backgrounds), exportFrame() draws the current view onto a 2-D
  // canvas, endExport() restores the screen view. renderTo() does the three for one image.
  beginExport(width, height, background = "white", lang = this.lang) {
    const r = this.renderer;
    const gl = r.getContext();
    const max = Math.min(r.capabilities.maxTextureSize, gl.getParameter(gl.MAX_RENDERBUFFER_SIZE));
    if (width > max || height > max) {
      const e = new Error(t("exp.tooLarge", this.lang, { w: width, h: height, max }));
      e.code = "too_large";
      throw e;
    }
    const size = new THREE.Vector2();
    r.getSize(size);
    this._export = { size, ratio: r.getPixelRatio(), aspect: this.camera.aspect, lang: this.lang, ink: this.ink,
      width, height };
    this.lang = lang;
    this.ink = background === "dark" ? INK.light : INK.dark;
    this.buildAxes();
    r.setPixelRatio(1);
    r.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    if (background === "transparent") r.setClearColor(0x000000, 0);
    else r.setClearColor(BG[background] ?? BG.white, 1);
  }

  exportFrame(out = null) {
    const { width, height } = this._export;
    if (!out) { out = document.createElement("canvas"); out.width = width; out.height = height; }
    this.renderer.render(this.scene, this.camera);
    const ctx = out.getContext("2d");
    ctx.clearRect(0, 0, width, height);
    ctx.drawImage(this.renderer.domElement, 0, 0);
    return out;
  }

  endExport() {
    const e = this._export;
    if (!e) return;
    this._export = null;
    const r = this.renderer;
    this.lang = e.lang;
    this.ink = e.ink;
    this.buildAxes();
    r.setClearColor(BG.dark, 1);
    r.setPixelRatio(e.ratio);
    r.setSize(e.size.x, e.size.y, false);
    this.camera.aspect = e.aspect;
    this.camera.updateProjectionMatrix();
    this.render();
  }

  renderTo(width, height, background = "white", lang = this.lang) {
    this.beginExport(width, height, background, lang);
    try {
      return this.exportFrame();
    } finally {
      this.endExport();
    }
  }

  dispose() {
    this._resize.disconnect();
    this.controls.dispose();
    disposeTree(this.scene);
    this.renderer.dispose();
    this.container.innerHTML = "";
  }
}
