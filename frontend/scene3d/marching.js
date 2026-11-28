// Isosurfaces (marching tetrahedra) and isolines (marching squares). Pure module: no imports.
//
// values[k*ny*nx + j*nx + i] with i → coords.x, j → coords.y, k → coords.z (any spacing).
// sense "above": the region of interest is value ≥ iso; "below": value ≤ iso. NaN is always
// outside. Normals come from the field gradient and point out of the selected region.

// cube corners (di, dj, dk) and the six tetrahedra around the 0–6 diagonal (Freudenthal
// split: neighbouring cubes share faces consistently, so the surface is watertight)
const CORNERS = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]];
const TETS = [[0, 5, 1, 6], [0, 1, 2, 6], [0, 2, 3, 6], [0, 3, 7, 6], [0, 7, 4, 6], [0, 4, 5, 6]];

export function marchingCubes(values, dims, iso, coords, sense = "above") {
  const [nz, ny, nx] = dims;
  const empty = { positions: new Float32Array(0), normals: new Float32Array(0) };
  if (nx < 2 || ny < 2 || nz < 2) return empty;
  const sgn = sense === "below" ? -1 : 1;
  const N = nx * ny * nz, nxy = nx * ny;
  const inside = new Uint8Array(N);
  let any = 0;
  for (let p = 0; p < N; p++) {
    const val = values[p];
    if (val === val && sgn * (val - iso) >= 0) { inside[p] = 1; any++; }   // val === val: not NaN
  }
  if (any === 0 || any === N) return empty;
  const { x: cx, y: cy, z: cz } = coords;

  // growable output buffers
  let cap = 1 << 15, len = 0;
  let pos = new Float32Array(cap), nor = new Float32Array(cap);
  const grow = () => {
    cap *= 2;
    const p2 = new Float32Array(cap); p2.set(pos); pos = p2;
    const n2 = new Float32Array(cap); n2.set(nor); nor = n2;
  };

  // gradient at a grid point (central differences; 0 across NaN), computed on demand
  const g = new Float32Array(3);
  const d1 = (a, b, da) => (a !== a || b !== b ? 0 : (b - a) / da);
  const grad = (p, out, o) => {
    const i = p % nx, j = ((p - i) / nx) % ny, k = (p - i - j * nx) / nxy;
    const i0 = i > 0 ? i - 1 : 0, i1 = i < nx - 1 ? i + 1 : nx - 1;
    const j0 = j > 0 ? j - 1 : 0, j1 = j < ny - 1 ? j + 1 : ny - 1;
    const k0 = k > 0 ? k - 1 : 0, k1 = k < nz - 1 ? k + 1 : nz - 1;
    const b = k * nxy + j * nx;
    out[o] = d1(values[b + i0], values[b + i1], cx[i1] - cx[i0]);
    out[o + 1] = d1(values[k * nxy + j0 * nx + i], values[k * nxy + j1 * nx + i], cy[j1] - cy[j0]);
    out[o + 2] = d1(values[k0 * nxy + j * nx + i], values[k1 * nxy + j * nx + i], cz[k1] - cz[k0]);
  };
  const ga = new Float32Array(3), gb = new Float32Array(3);

  const vertex = (a, b) => {
    // a inside, b outside (flat indices): position and gradient interpolated along the edge
    const va = values[a], vb = values[b];
    let t = vb !== vb || vb === va ? 0.5 : (iso - va) / (vb - va);
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    const ia = a % nx, ja = ((a - ia) / nx) % ny, ka = (a - ia - ja * nx) / nxy;
    const ib = b % nx, jb = ((b - ib) / nx) % ny, kb = (b - ib - jb * nx) / nxy;
    if (len + 3 > cap) grow();
    pos[len] = cx[ia] + t * (cx[ib] - cx[ia]);
    pos[len + 1] = cy[ja] + t * (cy[jb] - cy[ja]);
    pos[len + 2] = cz[ka] + t * (cz[kb] - cz[ka]);
    grad(a, ga, 0); grad(b, gb, 0);
    // outward = towards decreasing "inside-ness": −sgn·∇v
    let x = -sgn * (ga[0] + t * (gb[0] - ga[0]));
    let y = -sgn * (ga[1] + t * (gb[1] - ga[1]));
    let z = -sgn * (ga[2] + t * (gb[2] - ga[2]));
    const l = Math.hypot(x, y, z);
    if (l > 0) { x /= l; y /= l; z /= l; } else { x = 0; y = 0; z = 1; }
    nor[len] = x; nor[len + 1] = y; nor[len + 2] = z;
    len += 3;
  };

  // makes the last triangle's winding agree with its (outward) vertex normals, so that
  // front faces point out of the selected region (double-sided materials rely on it)
  const orient = () => {
    const p = len - 9;
    const ax = pos[p + 3] - pos[p], ay = pos[p + 4] - pos[p + 1], az = pos[p + 5] - pos[p + 2];
    const bx = pos[p + 6] - pos[p], by = pos[p + 7] - pos[p + 1], bz = pos[p + 8] - pos[p + 2];
    const fx = ay * bz - az * by, fy = az * bx - ax * bz, fz = ax * by - ay * bx;
    const sx = nor[p] + nor[p + 3] + nor[p + 6], sy = nor[p + 1] + nor[p + 4] + nor[p + 7];
    const sz = nor[p + 2] + nor[p + 5] + nor[p + 8];
    if (fx * sx + fy * sy + fz * sz < 0) {
      for (let k = 0; k < 3; k++) {
        let tmp = pos[p + 3 + k]; pos[p + 3 + k] = pos[p + 6 + k]; pos[p + 6 + k] = tmp;
        tmp = nor[p + 3 + k]; nor[p + 3 + k] = nor[p + 6 + k]; nor[p + 6 + k] = tmp;
      }
    }
  };

  const off = CORNERS.map(([di, dj, dk]) => dk * nxy + dj * nx + di);
  const idx = new Int32Array(8);
  const ins = new Int32Array(4), out = new Int32Array(4);
  for (let k = 0; k < nz - 1; k++) for (let j = 0; j < ny - 1; j++) {
    const row = k * nxy + j * nx;
    for (let i = 0; i < nx - 1; i++) {
      const base = row + i;
      let cnt = 0;
      for (let c = 0; c < 8; c++) { idx[c] = base + off[c]; cnt += inside[idx[c]]; }
      if (cnt === 0 || cnt === 8) continue;
      for (let t = 0; t < 6; t++) {
        const tet = TETS[t];
        let ni = 0, no = 0;
        for (let c = 0; c < 4; c++) {
          const q = idx[tet[c]];
          if (inside[q]) ins[ni++] = q; else out[no++] = q;
        }
        if (ni === 0 || ni === 4) continue;
        if (ni === 1) {
          vertex(ins[0], out[0]); vertex(ins[0], out[1]); vertex(ins[0], out[2]); orient();
        } else if (ni === 3) {
          vertex(ins[0], out[0]); vertex(ins[1], out[0]); vertex(ins[2], out[0]); orient();
        } else {     // two in, two out: a quad split in two triangles
          vertex(ins[0], out[0]); vertex(ins[0], out[1]); vertex(ins[1], out[0]); orient();
          vertex(ins[1], out[0]); vertex(ins[0], out[1]); vertex(ins[1], out[1]); orient();
        }
      }
    }
  }
  return { positions: pos.slice(0, len), normals: nor.slice(0, len) };
}

// ------------------------------------------------------------------ isolines
export function contourLines(values, dims, level, coords) {
  const [ny, nx] = dims;
  const { x: cx, y: cy } = coords;
  const out = [];
  const at = (i, j) => values[j * nx + i];
  // point on the edge between grid points (i0,j0) and (i1,j1)
  const edge = (i0, j0, i1, j1) => {
    const a = at(i0, j0), b = at(i1, j1);
    const t = b === a ? 0.5 : (level - a) / (b - a);
    return [cx[i0] + t * (cx[i1] - cx[i0]), cy[j0] + t * (cy[j1] - cy[j0])];
  };
  for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
    const v0 = at(i, j), v1 = at(i + 1, j), v2 = at(i + 1, j + 1), v3 = at(i, j + 1);
    if (Number.isNaN(v0) || Number.isNaN(v1) || Number.isNaN(v2) || Number.isNaN(v3)) continue;
    const c = (v0 >= level ? 1 : 0) | (v1 >= level ? 2 : 0) | (v2 >= level ? 4 : 0) | (v3 >= level ? 8 : 0);
    if (c === 0 || c === 15) continue;
    // edges: e0 bottom (0–1), e1 right (1–2), e2 top (3–2), e3 left (0–3)
    const E = [() => edge(i, j, i + 1, j), () => edge(i + 1, j, i + 1, j + 1),
      () => edge(i, j + 1, i + 1, j + 1), () => edge(i, j, i, j + 1)];
    const seg = (a, b) => { const p = E[a](), q = E[b](); out.push(p[0], p[1], q[0], q[1]); };
    const centre = (v0 + v1 + v2 + v3) / 4 >= level;
    switch (c) {
      case 1: case 14: seg(0, 3); break;
      case 2: case 13: seg(0, 1); break;
      case 3: case 12: seg(1, 3); break;
      case 4: case 11: seg(1, 2); break;
      case 6: case 9: seg(0, 2); break;
      case 7: case 8: seg(2, 3); break;
      case 5: if (centre) { seg(0, 1); seg(2, 3); } else { seg(0, 3); seg(1, 2); } break;
      case 10: if (centre) { seg(0, 3); seg(1, 2); } else { seg(0, 1); seg(2, 3); } break;
      default: break;
    }
  }
  return Float32Array.from(out);
}
