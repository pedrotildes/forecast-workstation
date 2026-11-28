// Standalone HTML page of the 3-D model: every module inlined through an import map of data:
// URLs, the data embedded as JSON, no server and no internet needed. Pure module: no imports.

// [specifier, path under /static] of everything the exported page runs
export const MODULES = [
  ["three", "vendor/three/three.module.min.js"],
  ["three/addons/OrbitControls.js", "vendor/three/OrbitControls.js"],
  ["fw3d/format.js", "scene3d/format.js"],
  ["fw3d/marching.js", "scene3d/marching.js"],
  ["fw3d/i18n.js", "scene3d/i18n.js"],
  ["fw3d/views.js", "scene3d/views.js"],
  ["fw3d/viewer.js", "scene3d/viewer.js"],
  ["fw3d/controls.js", "scene3d/controls.js"],
  ["fw3d/standalone.js", "scene3d/standalone.js"],
];

export function toBase64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function buildPage({ sources, data, lang, title, footer }) {
  const imports = {};
  for (const [spec, src] of Object.entries(sources)) {
    imports[spec] = "data:text/javascript;base64," + toBase64(new TextEncoder().encode(src));
  }
  // "<" escaped so no string inside the JSON can close the <script> element
  const json = JSON.stringify(data).replace(/</g, "\\u003c");
  return `<!doctype html>
<html lang="${esc(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title>
<style>
html, body { margin: 0; height: 100%; background: #0b0d11; color: #dbe3ec;
  font: 13px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif; }
#fw3d { position: fixed; left: 0; right: 0; top: 0; bottom: 26px; overflow: hidden; }
#fw3d canvas { display: block; width: 100%; height: 100%; }
footer { position: fixed; left: 0; right: 0; bottom: 0; height: 26px; line-height: 26px; padding: 0 10px;
  font-size: 11px; color: #8b98a8; background: #0e1116; border-top: 1px solid #2a333e;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
</style>
<script type="importmap">${JSON.stringify({ imports })}</script>
</head>
<body>
<div id="fw3d"></div>
<footer>${esc(footer)}</footer>
<script id="fw3d-data" type="application/json">${json}</script>
<script type="module">import "fw3d/standalone.js";</script>
</body>
</html>
`;
}
