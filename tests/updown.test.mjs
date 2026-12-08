import {test} from "node:test";
import assert from "node:assert/strict";
import {STORAGE_KEY, hasToggleTargets, loadMode, normalizeMode, parseChange, resolveColors, saveMode} from "../docs/assets/updown-core.js";

test("parseChange adds an arrow, a true minus sign and an aria label", () => {
  assert.deepEqual(parseChange("+1.59%"), {dir: "up", text: "▲ +1.59%", label: "上漲 1.59%"});
  assert.deepEqual(parseChange("-28.25%"), {dir: "down", text: "▼ −28.25%", label: "下跌 28.25%"});
  assert.deepEqual(parseChange("−19.14%"), {dir: "down", text: "▼ −19.14%", label: "下跌 19.14%"});
  assert.deepEqual(parseChange(" +1,234.5% "), {dir: "up", text: "▲ +1,234.5%", label: "上漲 1,234.5%"});
});

test("zero change is flat, not up or down", () => {
  assert.deepEqual(parseChange("+0.00%"), {dir: "flat", text: "＝ 0.00%", label: "持平 0.00%"});
  assert.deepEqual(parseChange("-0%"), {dir: "flat", text: "＝ 0%", label: "持平 0%"});
});

test("parseChange ignores anything that is not a bare signed percentage", () => {
  for (const value of ["", "43,018.34（2026-12-05）", "中", "1.59%", "+1.59% / 2", "+abc%"]) {
    assert.equal(parseChange(value), null, value);
  }
});

test("normalizeMode accepts only the three known modes", () => {
  assert.equal(normalizeMode("red-up"), "red-up");
  assert.equal(normalizeMode("green-up"), "green-up");
  assert.equal(normalizeMode("market"), "market");
  for (const bad of [null, undefined, "", "blue-up", "RED-UP"]) assert.equal(normalizeMode(bad), "market");
});

test("resolveColors follows market in market mode and the explicit choice otherwise", () => {
  assert.deepEqual(resolveColors("market", "tw"), {up: "red", down: "green"});
  for (const market of ["us", "crypto", "global", undefined]) {
    assert.deepEqual(resolveColors("market", market), {up: "green", down: "red"}, String(market));
  }
  for (const market of ["tw", "us", "crypto"]) {
    assert.deepEqual(resolveColors("red-up", market), {up: "red", down: "green"});
    assert.deepEqual(resolveColors("green-up", market), {up: "green", down: "red"});
  }
});

test("mode is persisted under mrw-updown and survives a reload", () => {
  const store = new Map();
  const storage = {getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, v)};
  assert.equal(STORAGE_KEY, "mrw-updown");
  assert.equal(loadMode(storage), "market");
  assert.equal(saveMode(storage, "green-up"), "green-up");
  assert.equal(store.get("mrw-updown"), "green-up");
  assert.equal(loadMode(storage), "green-up");
});

test("storage that throws never breaks the page", () => {
  const broken = {getItem() { throw new Error("denied"); }, setItem() { throw new Error("denied"); }};
  assert.equal(loadMode(broken), "market");
  assert.equal(saveMode(broken, "red-up"), "red-up");
  assert.equal(loadMode(null), "market");
});

test("the toggle only mounts where something can change colour", () => {
  const page = (...present) => ({querySelector: selector => selector.split(",").some(part => present.includes(part.trim())) ? {} : null});
  assert.equal(hasToggleTargets(page("[data-market]")), true);
  assert.equal(hasToggleTargets(page(".dca-tool")), true);
  assert.equal(hasToggleTargets(page(".observatory-entry", "h1")), false);
  assert.equal(hasToggleTargets(page()), false);
  assert.equal(hasToggleTargets(null), false);
});
