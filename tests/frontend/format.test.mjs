import { test } from "node:test";
import assert from "node:assert/strict";
import { parseFrame } from "../../frontend/scene3d/format.js";

function buildFrame(fields) {
  // fields: [{name, shape, lo, scale, q: number[]}]
  let offset = 0;
  const meta = fields.map((f) => { const m = { name: f.name, shape: f.shape, lo: f.lo, scale: f.scale, offset }; offset += f.q.length * 2; return m; });
  let json = JSON.stringify({ version: 1, model: "gfs", run: "2026111112", step: 0, valid: "2026-11-11T12:00:00",
    lats: [30, 30.5], lons: [-10, -9.5, -9], z: [0], sheets: [], fields: meta });
  if ((8 + json.length) % 2) json += " ";
  const head = new TextEncoder().encode(json);
  const buf = new ArrayBuffer(8 + head.length + offset);
  const u8 = new Uint8Array(buf);
  u8.set([70, 87, 51, 68], 0);                       // "FW3D"
  new DataView(buf).setUint32(4, head.length, true);
  u8.set(head, 8);
  const dv = new DataView(buf, 8 + head.length);
  let o = 0;
  for (const f of fields) for (const q of f.q) { dv.setUint16(o, q, true); o += 2; }
  return buf;
}

test("parseFrame decodes values, restores NaN and keeps shapes", () => {
  const buf = buildFrame([{ name: "msl", shape: [2, 3], lo: 1000, scale: 0.01, q: [0, 100, 65535, 200, 300, 65534] }]);
  const { header, fields } = parseFrame(buf);
  assert.equal(header.run, "2026111112");
  const f = fields.get("msl");
  assert.deepEqual(f.shape, [2, 3]);
  assert.ok(f.data instanceof Float32Array);
  assert.ok(Math.abs(f.data[1] - 1001) < 0.005);
  assert.ok(Number.isNaN(f.data[2]));
  assert.ok(Math.abs(f.data[5] - (1000 + 655.34)) < 0.01);
});

test("parseFrame rejects buffers without the FW3D magic", () => {
  const buf = buildFrame([{ name: "x", shape: [1], lo: 0, scale: 1, q: [1] }]);
  new Uint8Array(buf)[0] = 88;
  assert.throws(() => parseFrame(buf), /not a FW3D frame/);
});
