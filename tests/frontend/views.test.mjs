import { test } from "node:test";
import assert from "node:assert/strict";
import { STRINGS, t } from "../../frontend/scene3d/i18n.js";
import { DEFAULTS, LAYERS, VIEWS } from "../../frontend/scene3d/views.js";

test("pt and en have the same keys", () => {
  const pt = Object.keys(STRINGS.pt).sort(), en = Object.keys(STRINGS.en).sort();
  assert.deepEqual(en, pt);
  for (const k of pt) assert.ok(STRINGS.pt[k] && STRINGS.en[k], `empty string for ${k}`);
});

test("views reference existing layers and strings", () => {
  const ids = new Set(LAYERS.map((l) => l.id));
  assert.deepEqual(VIEWS.map((v) => v.id), ["geral", "nucleo", "tropopausa", "jato", "nuvem", "vertical", "correntes"]);
  for (const v of VIEWS) {
    for (const id of Object.keys(v.layers)) assert.ok(ids.has(id), `${v.id} → ${id}`);
    assert.ok(STRINGS.pt[v.captionKey], v.captionKey);
    assert.ok(STRINGS.pt[v.titleKey], v.titleKey);
    assert.ok(["south", "west", "top", "oblique"].includes(v.camera));
  }
  for (const l of LAYERS) assert.ok(STRINGS.pt[l.labelKey], l.labelKey);
});

test("isosurface layers carry the design values", () => {
  const by = Object.fromEntries(LAYERS.map((l) => [l.id, l]));
  assert.deepEqual([by.warm.field, by.warm.iso, by.warm.sense], ["tanom", 3, "above"]);
  assert.deepEqual([by.cold.field, by.cold.iso, by.cold.sense], ["tanom", -3, "below"]);
  assert.deepEqual([by.pv.field, by.pv.iso, by.pv.colorBy], ["pv", 2, "height"]);
  assert.deepEqual([by.jet.field, by.jet.iso], ["wspd", 50]);
  assert.deepEqual([by.cloud.field, by.cloud.iso], ["rh", 90]);
  assert.deepEqual([by.ascent.field, by.ascent.iso, by.ascent.sense], ["omega", -0.5, "below"]);
  assert.deepEqual([by.descent.field, by.descent.iso, by.descent.sense], ["omega", 0.3, "above"]);
  assert.deepEqual(DEFAULTS, { exaggeration: 50, deformation: 20, arrowsLevel: 300, trajCount: 60 });
});

test("t substitutes variables and falls back to the key", () => {
  assert.equal(t("exag", "pt", { n: 50 }), "Exagero vertical ×50");
  assert.equal(t("exag", "en", { n: 50 }), "Vertical exaggeration ×50");
  assert.equal(t("no.such.key", "pt"), "no.such.key");
});

test("the deformation note states its reference (each latitude's mean)", () => {
  assert.match(t("deform", "pt", { n: 20 }), /×20.*m[ée]dia de cada latitude/);
  assert.match(t("deform", "en", { n: 20 }), /×20.*each latitude/);
});

test("airstream layers and the «Correntes de ar» view", () => {
  const by = Object.fromEntries(LAYERS.map((l) => [l.id, l]));
  assert.deepEqual(["wcb", "ccb", "di"].map((id) => [by[id].kind, by[id].stream, by[id].color]),
    [["traj", "wcb", "#d7301f"], ["traj", "ccb", "#2c7fb8"], ["traj", "di", "#8c510a"]]);
  const v = VIEWS.find((x) => x.id === "correntes");
  assert.deepEqual(Object.keys(v.layers).sort(), ["ccb", "coast", "di", "isobars", "terrain", "wcb"]);
  for (const k of ["traj.count", "traj.noDI", "traj.note", "traj.release", "ctl.release", "ctl.trajCount", "time.fields"]) {
    assert.ok(STRINGS.pt[k] && STRINGS.en[k], k);
  }
  const s = t("traj.count", "pt", { n: 0, N: 12000 });
  assert.ok(s.includes("0") && s.includes("12000"));
  assert.match(t("traj.note", "pt", { h: 6 }), /6/);
});
