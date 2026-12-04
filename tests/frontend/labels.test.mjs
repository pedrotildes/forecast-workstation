import { test } from "node:test";
import assert from "node:assert/strict";
import { optionLabel } from "../../frontend/labels.js";

test("optionLabel omits empty units", () => {
  assert.equal(optionLabel({ name: "A", units: "" }), "A");
  assert.equal(optionLabel({ name: "A" }), "A");
  assert.equal(optionLabel({ name: "A", units: "m" }), "A (m)");
});
