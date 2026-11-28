// 3-D model of a depression — Three.js scene.
//
// Local coordinates (inside the `world` group): x east and y north in km from the centre of the
// box, z height in km. The group is rotated so that z points up (world y) and north is world −z,
// and scaled along z by the vertical exaggeration — changing it never rebuilds meshes.
import * as THREE from "three";
import { OrbitControls } from "three/addons/OrbitControls.js";
import { contourLines } from "fw3d/marching.js";
import { t } from "fw3d/i18n.js";
import { DEFAULTS } from "fw3d/views.js";

const KM_DEG = 111.2;
const TOP_KM = 16;
const BG = { dark: 0x0b0d11, white: 0xffffff };

// terrain colours (m → rgb)
const TERRAIN = [[0, [79, 121, 66]], [400, [138, 154, 91]], [900, [181, 155, 106]], [1800, [150, 120, 90]],
  [2800, [232, 232, 232]]];
const SEA = [35, 65, 90];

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
    this.layers = { terrain: { visible: true }, coast: { visible: true }, isobars: { visible: true } };
    this.cameraId = "oblique";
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
    for (const id of ["terrain", "coast", "isobars", "box"]) {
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
    const b = meta.box;
    this.lat0 = (b.lat0 + b.lat1) / 2;
    this.lon0 = (b.lon0 + b.lon1) / 2;
    this.kx = KM_DEG * Math.cos(this.lat0 * Math.PI / 180);
    this.extent = { x0: this.X(b.lon0), x1: this.X(b.lon1), y0: this.Y(b.lat0), y1: this.Y(b.lat1) };
    for (const id of ["terrain", "coast", "isobars", "box"]) this.clear(id);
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
      const s = label(`${z} ${t("axis.km", this.lang)}`, { height: hv });
      s.position.copy(this.W(x0, y0, z)).add(new THREE.Vector3(-hl * 1.6, 0, hl * 0.3));
      this.axes.add(s);
    }
    for (const r of this.meta.p_ref || []) {
      if (![850, 700, 500, 300, 200, 100].includes(r.p)) continue;
      const s = label(t("axis.hpa", this.lang, { p: r.p }), { height: hv * 0.85, color: "#9fb3c8" });
      s.position.copy(this.W(x0, y1, r.z / 1000)).add(new THREE.Vector3(-hl * 2.2, 0, 0));
      this.axes.add(s);
    }
    // latitude / longitude along the west and south edges of the floor
    const b = this.meta.box;
    const step = Math.max(b.lat1 - b.lat0, b.lon1 - b.lon0) > 40 ? 10 : 5;
    const fmtLat = (v) => `${Math.abs(v)}°${v >= 0 ? "N" : "S"}`;
    const fmtLon = (v) => `${Math.abs(v)}°${v >= 0 ? (this.lang === "pt" ? "E" : "E") : "W"}`;
    for (let la = Math.ceil(b.lat0 / step) * step; la <= b.lat1; la += step) {
      const s = label(fmtLat(la), { height: hl * 0.9, color: "#b8c4d2" });
      s.position.copy(this.W(x0, this.Y(la), 0)).add(new THREE.Vector3(-hl * 1.8, 0, 0));
      this.axes.add(s);
    }
    for (let lo = Math.ceil(b.lon0 / step) * step; lo <= b.lon1; lo += step) {
      const s = label(fmtLon(lo), { height: hl * 0.9, color: "#b8c4d2" });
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
      frame: this.current, view: this.view, exaggeration: this.exaggeration, deformation: this.deformation,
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
    this.render();
  }

  // ------------------------------------------------------------------ rendering
  resize() {
    const w = this.container.clientWidth || 800, h = this.container.clientHeight || 600;
    this.renderer.setSize(w, h, false);
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.render();
  }

  render() {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => {
      this._raf = 0;
      this.renderer.render(this.scene, this.camera);
    });
  }

  // draws the current view at width × height on a new 2-D canvas (exports)
  renderTo(width, height, background = "white") {
    const r = this.renderer;
    const max = Math.min(r.capabilities.maxTextureSize, r.getContext().getParameter(r.getContext().MAX_RENDERBUFFER_SIZE));
    if (width > max || height > max) {
      const e = new Error(t("exp.tooLarge", this.lang, { w: width, h: height, max }));
      e.code = "too_large";
      throw e;
    }
    const size = new THREE.Vector2();
    r.getSize(size);
    const ratio = r.getPixelRatio();
    const aspect = this.camera.aspect;
    r.setPixelRatio(1);
    r.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    if (background === "transparent") r.setClearColor(0x000000, 0);
    else r.setClearColor(BG[background] ?? BG.white, 1);
    r.render(this.scene, this.camera);
    const out = document.createElement("canvas");
    out.width = width; out.height = height;
    out.getContext("2d").drawImage(r.domElement, 0, 0);
    r.setClearColor(BG.dark, 1);
    r.setPixelRatio(ratio);
    r.setSize(size.x, size.y, false);
    this.camera.aspect = aspect;
    this.camera.updateProjectionMatrix();
    this.render();
    return out;
  }

  dispose() {
    this._resize.disconnect();
    this.controls.dispose();
    disposeTree(this.scene);
    this.renderer.dispose();
    this.container.innerHTML = "";
  }
}
