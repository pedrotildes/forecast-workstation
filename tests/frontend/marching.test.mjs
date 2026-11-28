import { test } from "node:test";
import assert from "node:assert/strict";
import { marchingCubes, contourLines } from "../../frontend/scene3d/marching.js";

const range = (n, d = 1) => Float32Array.from({ length: n }, (_, i) => i * d);

function sphere(n = 24, c = 11.5) {
  const v = new Float32Array(n * n * n);
  for (let k = 0; k < n; k++) for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    v[k * n * n + j * n + i] = Math.hypot(i - c, j - c, k - c);
  }
  return { v, dims: [n, n, n], coords: { x: range(n), y: range(n), z: range(n) }, c };
}

test("sphere: vertices on the radius, normals point outwards", () => {
  const { v, dims, coords, c } = sphere();
  const { positions, normals } = marchingCubes(v, dims, 8, coords, "below");
  assert.ok(positions.length > 0 && positions.length % 9 === 0);
  assert.equal(normals.length, positions.length);
  for (let p = 0; p < positions.length; p += 3) {
    const dx = positions[p] - c, dy = positions[p + 1] - c, dz = positions[p + 2] - c;
    const r = Math.hypot(dx, dy, dz);
    assert.ok(Math.abs(r - 8) < 0.5, `radius ${r}`);
    const dot = (normals[p] * dx + normals[p + 1] * dy + normals[p + 2] * dz) / r;
    assert.ok(dot > 0.95, `normal·radial ${dot}`);
  }
});

test("non-uniform coordinates are honoured", () => {
  const { v, dims, c } = sphere();
  const n = dims[0];
  const coords = { x: range(n, 2), y: range(n), z: range(n, 0.5) };
  const { positions } = marchingCubes(v, dims, 8, coords, "below");
  for (let p = 0; p < positions.length; p += 3) {
    const r = Math.hypot(positions[p] / 2 - c, positions[p + 1] - c, positions[p + 2] / 0.5 - c);
    assert.ok(Math.abs(r - 8) < 0.5);
  }
});

test("iso value outside the data range gives an empty surface", () => {
  const { v, dims, coords } = sphere();
  for (const [iso, sense] of [[1000, "above"], [-5, "below"]]) {
    const { positions, normals } = marchingCubes(v, dims, iso, coords, sense);
    assert.equal(positions.length, 0);
    assert.equal(normals.length, 0);
  }
});

test("all-NaN field gives an empty surface", () => {
  const v = new Float32Array(4 * 4 * 4).fill(NaN);
  const { positions } = marchingCubes(v, [4, 4, 4], 1, { x: range(4), y: range(4), z: range(4) });
  assert.equal(positions.length, 0);
});

test("NaN region produces no vertices", () => {
  const { v, dims, coords } = sphere();
  const n = dims[0];
  for (let k = 0; k < n; k++) for (let j = 0; j < n; j++) for (let i = 0; i < n / 2; i++) v[k * n * n + j * n + i] = NaN;
  const { positions } = marchingCubes(v, dims, 8, coords, "below");
  assert.ok(positions.length > 0);
  for (let p = 0; p < positions.length; p += 3) assert.ok(positions[p] >= n / 2 - 1 - 1e-6);
});

test("contourLines: circle at the right radius, NaN cells skipped", () => {
  const n = 40, c = 19.5;
  const v = new Float32Array(n * n);
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) v[j * n + i] = Math.hypot(i - c, j - c);
  const seg = contourLines(v, [n, n], 5, { x: range(n), y: range(n) });
  assert.ok(seg.length > 0 && seg.length % 4 === 0);
  for (let p = 0; p < seg.length; p += 2) assert.ok(Math.abs(Math.hypot(seg[p] - c, seg[p + 1] - c) - 5) < 0.3);
  v.fill(NaN);
  assert.equal(contourLines(v, [n, n], 5, { x: range(n), y: range(n) }).length, 0);
});

test("triangle winding agrees with the outward normal (front faces point out)", () => {
  const { v, dims, coords, c } = sphere();
  const { positions: P } = marchingCubes(v, dims, 8, coords, "below");
  let bad = 0;
  for (let p = 0; p < P.length; p += 9) {
    const ax = P[p + 3] - P[p], ay = P[p + 4] - P[p + 1], az = P[p + 5] - P[p + 2];
    const bx = P[p + 6] - P[p], by = P[p + 7] - P[p + 1], bz = P[p + 8] - P[p + 2];
    const nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
    const cx = (P[p] + P[p + 3] + P[p + 6]) / 3 - c, cy = (P[p + 1] + P[p + 4] + P[p + 7]) / 3 - c, cz = (P[p + 2] + P[p + 5] + P[p + 8]) / 3 - c;
    if (nx * cx + ny * cy + nz * cz < 0) bad++;
  }
  assert.equal(bad, 0, `${bad} of ${P.length / 9} triangles wound inwards`);
});
