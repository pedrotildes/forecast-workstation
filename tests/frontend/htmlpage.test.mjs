import { test } from "node:test";
import assert from "node:assert/strict";
import { buildPage, MODULES } from "../../frontend/scene3d/htmlpage.js";

const decode = (url) => {
  assert.ok(url.startsWith("data:text/javascript;base64,"), url.slice(0, 40));
  return new TextDecoder().decode(Uint8Array.from(atob(url.split(",")[1]), (c) => c.charCodeAt(0)));
};

test("every module is mapped to a data: URL that decodes back to its source (UTF-8 safe)", () => {
  const sources = Object.fromEntries(MODULES.map(([spec]) => [spec, `// ${spec} — ação ±3 K\nexport const x = 1;`]));
  const html = buildPage({ sources, data: { frames: [] }, lang: "pt", title: "T", footer: "F" });
  const map = JSON.parse(html.match(/<script type="importmap">([\s\S]*?)<\/script>/)[1]).imports;
  assert.deepEqual(Object.keys(map).sort(), MODULES.map(([s]) => s).sort());
  for (const [spec, src] of Object.entries(sources)) assert.equal(decode(map[spec]), src);
  assert.ok(html.includes('import "fw3d/standalone.js"'));
});

test("embedded data survives a '</script>' inside a string and parses back", () => {
  const data = { meta: { event: { name: "a</script><b>" } }, frames: ["QUJD", null], lang: "pt" };
  const html = buildPage({ sources: {}, data, lang: "pt", title: "<x>", footer: "f" });
  const json = html.match(/<script id="fw3d-data" type="application\/json">([\s\S]*?)<\/script>/)[1];
  assert.deepEqual(JSON.parse(json), data);
  assert.ok(html.includes("<title>&lt;x&gt;</title>"));
  assert.ok(html.startsWith("<!doctype html>"));
  assert.ok(html.includes('<html lang="pt">'));
});
