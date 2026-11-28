// FW3D frame format v1 (see backend/app/scene3d.py encode_frame). Pure module: no imports.
//   "FW3D" | uint32 LE header length N | JSON header (N bytes) | uint16 LE arrays
//   value = lo + q·scale, q = 65535 → NaN.

export function parseFrame(buf) {
  const u8 = new Uint8Array(buf);
  if (u8.length < 8 || u8[0] !== 70 || u8[1] !== 87 || u8[2] !== 51 || u8[3] !== 68) {
    throw new Error("not a FW3D frame");
  }
  const n = new DataView(buf).getUint32(4, true);
  const header = JSON.parse(new TextDecoder().decode(u8.subarray(8, 8 + n)));
  const base = 8 + n;
  const fields = new Map();
  for (const f of header.fields) {
    const size = f.shape.reduce((a, b) => a * b, 1);
    const q = new Uint16Array(buf, base + f.offset, size);   // base + offset is even
    const data = new Float32Array(size);
    for (let i = 0; i < size; i++) data[i] = q[i] === 65535 ? NaN : f.lo + q[i] * f.scale;
    fields.set(f.name, { shape: f.shape, data });
  }
  return { header, fields };
}
