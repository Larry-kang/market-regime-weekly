import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import vm from "node:vm";
import {applyTheme, loadTheme, normalizeTheme, saveTheme, switchModel} from "../docs/assets/theme-core.js";

const registry = {key: "mrw-theme", default: "classic", themes: [{id: "classic", label: "經典"}, {id: "pixel", label: "像素"}]};
const memory = (seed = {}) => {
  const data = {...seed};
  return {getItem: k => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); }, data};
};

test("normalizeTheme keeps registered ids and falls back to the default", () => {
  assert.equal(normalizeTheme("pixel", registry), "pixel");
  assert.equal(normalizeTheme("classic", registry), "classic");
  for (const bad of [null, undefined, "", "Pixel", "neon", "__proto__"]) assert.equal(normalizeTheme(bad, registry), "classic", String(bad));
});

test("a theme added to the registry works without touching the functions", () => {
  const more = {...registry, themes: [...registry.themes, {id: "paper", label: "紙本"}]};
  assert.equal(normalizeTheme("paper", more), "paper");
  assert.deepEqual(switchModel(more, "paper").map(t => [t.id, t.pressed]), [["classic", false], ["pixel", false], ["paper", true]]);
});

test("loadTheme reads the registry key and survives blocked storage", () => {
  assert.equal(loadTheme(memory({"mrw-theme": "pixel"}), registry), "pixel");
  assert.equal(loadTheme(memory(), registry), "classic");
  assert.equal(loadTheme(memory({"mrw-theme": "junk"}), registry), "classic");
  assert.equal(loadTheme(null, registry), "classic");
  assert.equal(loadTheme({getItem() { throw new Error("denied"); }}, registry), "classic");
});

test("saveTheme stores only valid ids, never touches other keys, and tolerates blocked storage", () => {
  const store = memory({"mrw-updown": "red-up", "__palette": "x"});
  assert.equal(saveTheme(store, "pixel", registry), "pixel");
  assert.deepEqual(store.data, {"mrw-updown": "red-up", "__palette": "x", "mrw-theme": "pixel"});
  assert.equal(saveTheme(store, "neon", registry), "classic");
  assert.equal(store.data["mrw-theme"], "classic");
  assert.equal(saveTheme({setItem() { throw new Error("full"); }}, "pixel", registry), "pixel");
});

test("applyTheme sets only data-theme on the root element", () => {
  const attrs = {};
  const root = {setAttribute: (k, v) => { attrs[k] = v; }};
  assert.equal(applyTheme(root, "pixel", registry), "pixel");
  assert.deepEqual(attrs, {"data-theme": "pixel"});
  applyTheme(root, "bogus", registry);
  assert.equal(attrs["data-theme"], "classic");
});

test("switchModel lists every registered theme in order and marks exactly one pressed", () => {
  assert.deepEqual(switchModel(registry, "pixel"), [
    {id: "classic", label: "經典", pressed: false},
    {id: "pixel", label: "像素", pressed: true},
  ]);
  assert.deepEqual(switchModel(registry, "nonsense").map(t => t.pressed), [true, false]);
});

// ---- the inline <head> script, taken from the real built page ---------------------------------------------------
const site = process.env.MRW_THEME_SITE;
const inlineSource = () => {
  const html = readFileSync(join(site, "index.html"), "utf8");
  const head = html.slice(html.indexOf("<head"), html.indexOf("</head>"));
  const found = [...head.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]).find(s => s.includes("mrw-theme"));
  assert.ok(found, "no inline theme script in <head>");
  return found;
};
function runInline(storage) {
  const attrs = {};
  const window = {};
  window.localStorage = storage;
  vm.runInNewContext(inlineSource(), {
    window,
    document: {documentElement: {setAttribute: (k, v) => { attrs[k] = v; }, getAttribute: k => attrs[k] ?? null}},
    localStorage: storage,
  });
  return {attrs, window};
}

test("inline script applies the saved theme", {skip: !site && "MRW_THEME_SITE not set (run via tests/test_theme_node.py)"}, () => {
  assert.equal(runInline(memory({"mrw-theme": "pixel"})).attrs["data-theme"], "pixel");
});

test("inline script falls back to classic for missing, junk or blocked storage", {skip: !site && "MRW_THEME_SITE not set"}, () => {
  assert.equal(runInline(memory()).attrs["data-theme"], "classic");
  assert.equal(runInline(memory({"mrw-theme": "neon"})).attrs["data-theme"], "classic");
  assert.equal(runInline({getItem() { throw new Error("denied"); }}).attrs["data-theme"], "classic");
});

test("inline script publishes the registry for theme.js", {skip: !site && "MRW_THEME_SITE not set"}, () => {
  const {window} = runInline(memory());
  assert.deepEqual(JSON.parse(JSON.stringify(window.MRW_THEME)), registry);
});
