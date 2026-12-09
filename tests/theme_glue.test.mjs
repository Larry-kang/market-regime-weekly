// Runs the real docs/assets/theme.js inside node:test with a tiny DOM shim, so the glue that survives
// Material instant navigation can be unit-tested. A "page load" = fresh module instance; instant navigation
// = calling the captured document$ subscriber again (what Material does after swapping the page content).
import {after, before, test} from "node:test";
import assert from "node:assert/strict";
import {copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {dirname, join} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";

const ASSETS = join(dirname(fileURLToPath(import.meta.url)), "..", "docs", "assets");
const REGISTRY = {key: "mrw-theme", default: "classic", themes: [{id: "classic", label: "經典"}, {id: "pixel", label: "像素"}]};

// theme-core.js only exports if node treats it as an ES module; it does when the nearest package.json says so,
// otherwise (older node, no "type" in package.json) copy the two files into a temp folder that has one.
// Each "page load" gets its own temp copy of the two modules (+ "type": "module"), so the browser module cache
// is reproduced: a fresh copy = fresh module state; instant navigation reuses the same module instance.
let tmp;
function freshCopy() {
  tmp ||= mkdtempSync(join(tmpdir(), "mrw-theme-glue-"));
  const dir = join(tmp, "load-" + (++load));
  mkdirSync(dir, {recursive: true});
  copyFileSync(join(ASSETS, "theme-core.js"), join(dir, "theme-core.js"));
  copyFileSync(join(ASSETS, "theme.js"), join(dir, "theme.js"));
  writeFileSync(join(dir, "package.json"), '{"type":"module"}');
  return dir;
}
let modules, load;

class El {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.handlers = {}; this.className = ""; this.dataset = {}; this.textContent = ""; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }
  click() { for (const fn of this.handlers.click || []) fn({target: this}); }
  append(kid) { this.kids.push(kid); }
  before(node) {
    const i = this.parent.kids.indexOf(this);
    node.parent = this.parent;
    this.parent.kids.splice(i, 0, node);
  }
  querySelectorAll(sel) { return collect(this, sel, false); }
  querySelector(sel) { return collect(this, sel, false)[0] || null; }
}
function matches(el, sel) {
  if (sel === ".theme-switch") return el.className === "theme-switch";
  if (sel === ".theme-switch button") return el.tag === "button";
  if (sel === ".md-header__inner") return el.className === "md-header__inner";
  if (sel === 'label.md-header__button[for="__search"]') return el.tag === "label" && el.attrs.for === "__search";
  throw new Error("shim: unsupported selector " + sel);
}
function collect(root, sel, includeRoot = true) {
  const out = [];
  const visit = (el, top) => {
    if (!(top && !includeRoot) && matches(el, sel)) out.push(el);
    for (const kid of el.kids) visit(kid, false);
  };
  visit(root, true);
  return out;
}

// storage flavours ---------------------------------------------------------------------------
const memory = () => {
  const data = new Map();
  return {data, getItem: k => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v))};
};
const throwing = (name) => () => { const e = new Error(name); e.name = name; throw e; };
const storageFlavours = {
  "getItem and setItem throw": () => ({getItem: throwing("SecurityError"), setItem: throwing("SecurityError")}),
  "setItem throws QuotaExceededError": () => ({getItem: () => null, setItem: throwing("QuotaExceededError")}),
};

function page({storageObj, getStorageThrows = false} = {}) {
  // New "page": fresh DOM + a captured document$ subscriber. The <html> element is kept across instant nav (like Material).
  const root = new El("html");
  const header = new El("nav"); header.className = "md-header__inner";
  const search = new El("label"); search.attrs.for = "__search"; search.parent = header;
  header.append(search);
  root.append(header);
  const listeners = {};
  const subscribers = [];
  const win = {
    MRW_THEME: REGISTRY,
    document$: {subscribe: fn => { subscribers.push(fn); fn(doc); }},   // Material calls subscribers immediately
    addEventListener: (type, fn) => { (listeners[type] ||= []).push(fn); },
  };
  Object.defineProperty(win, "localStorage", {
    configurable: true,
    get() { if (getStorageThrows) throw new DOMException("blocked", "SecurityError"); return storageObj; },
  });
  const doc = {
    documentElement: root,
    readyState: "complete",
    addEventListener() {},
    querySelector: sel => (matches(header, sel) ? header : collect(root, sel, true)[0] || null),
    querySelectorAll: sel => collect(header, sel, true).filter(el => el.tag === "button"),
    createElement: tag => new El(tag),
  };
  return {
    win, doc, root, subscribers, listeners,
    theme: () => root.getAttribute("data-theme"),
    buttons: () => [...collect(header, ".theme-switch button", true)],
    pressed: () => [...collect(header, ".theme-switch button", true)].filter(b => b.getAttribute("aria-pressed") === "true").map(b => b.textContent),
    clickTheme(label) {
      const button = [...collect(header, ".theme-switch button", true)].find(b => b.textContent === label);
      assert.ok(button, `no theme button labelled ${label}`);
      button.click();
    },
    instantNav() {
      // Material swaps content and emits on document$. The header persists; <html data-theme> persists.
      for (const fn of subscribers) fn(doc);
    },
    storageEvent(key) {
      for (const fn of listeners.storage || []) fn({key});
    },
  };
}

async function boot(options) {
  const p = page(options);
  globalThis.window = p.win;
  globalThis.document = p.doc;
  globalThis.localStorage = options.getStorageThrows ? undefined : options.storageObj;
  await import(pathToFileURL(join(freshCopy(), "theme.js")).href);
  return p;
}

before(() => { load = 0; });
after(() => { if (tmp) rmSync(tmp, {recursive: true, force: true}); });

test("sanity: the shim mounts the switch and instant nav keeps the subscriber", async () => {
  const p = await boot({storageObj: memory()});
  assert.equal(p.theme(), "classic");
  assert.deepEqual(p.buttons().map(b => b.textContent), ["經典", "像素"]);
  assert.equal(p.subscribers.length, 1, "theme.js must subscribe to document$ for instant navigation");
});

for (const [name, make] of Object.entries(storageFlavours)) {
  test(`choosing 像素 survives instant navigation when ${name}`, async () => {
    const p = await boot({storageObj: make()});
    p.clickTheme("像素");
    assert.equal(p.theme(), "pixel");
    for (let i = 1; i <= 3; i++) {
      p.instantNav();
      assert.equal(p.theme(), "pixel", `instant navigation #${i} snapped back`);
      assert.deepEqual(p.pressed(), ["像素"], `instant navigation #${i}: pressed state`);
    }
  });
}

test("choosing 像素 survives instant navigation when localStorage itself is unavailable", async () => {
  const p = await boot({getStorageThrows: true});
  p.clickTheme("像素");
  assert.equal(p.theme(), "pixel");
  for (let i = 1; i <= 3; i++) {
    p.instantNav();
    assert.equal(p.theme(), "pixel", `instant navigation #${i} snapped back`);
  }
});

test("a choice made while storage is blocked can be changed back to 經典 and stays", async () => {
  const p = await boot({storageObj: storageFlavours["getItem and setItem throw"]()});
  p.clickTheme("像素");
  p.instantNav();
  p.clickTheme("經典");
  p.instantNav();
  assert.equal(p.theme(), "classic");
});

test("a storage event from another tab still updates the theme", async () => {
  const store = memory();
  const p = await boot({storageObj: store});
  p.clickTheme("像素");
  p.instantNav();
  store.data.set("mrw-theme", "classic");
  p.storageEvent("mrw-theme");
  assert.equal(p.theme(), "classic", "another tab switching to classic must be followed");
  store.data.set("mrw-theme", "pixel");
  p.storageEvent("mrw-theme");
  assert.equal(p.theme(), "pixel");
});

test("a storage event for an unrelated key is ignored", async () => {
  const store = memory();
  const p = await boot({storageObj: store});
  p.clickTheme("像素");
  p.storageEvent("mrw-updown");
  assert.equal(p.theme(), "pixel");
});

test("with working storage the choice is saved and restored across instant navigation (no regression)", async () => {
  const store = memory();
  const p = await boot({storageObj: store});
  p.clickTheme("像素");
  assert.equal(store.data.get("mrw-theme"), "pixel");
  p.instantNav();
  assert.equal(p.theme(), "pixel");
  p.clickTheme("經典");
  assert.equal(store.data.get("mrw-theme"), "classic");
  p.instantNav();
  assert.equal(p.theme(), "classic");
});

test("first load still reads the saved theme", async () => {
  const store = memory();
  store.data.set("mrw-theme", "pixel");
  const p = await boot({storageObj: store});
  assert.equal(p.theme(), "pixel");
});
