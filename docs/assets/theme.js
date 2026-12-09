// Header theme switch. Mounts a 經典／像素 button group into the Material header, keeps it in sync with
// <html data-theme>, and survives Material's instant navigation. Only writes mrw-theme and data-theme.
import {applyTheme, loadTheme, saveTheme, switchModel} from "./theme-core.js";

const registry = window.MRW_THEME; // published by the inline <head> script in overrides/main.html

// The theme in effect for this page view. Module state survives Material instant navigation, so a choice made while
// storage is blocked or full is not lost when init() runs again.
let currentTheme = null;

function storage() {
  try { return window.localStorage; } catch { return null; }
}

function current() {
  return document.documentElement.getAttribute("data-theme");
}

function sync() {
  const active = new Map(switchModel(registry, current()).map(item => [item.id, item.pressed]));
  document.querySelectorAll(".theme-switch button").forEach(button => {
    button.setAttribute("aria-pressed", String(active.get(button.dataset.themeId) === true));
  });
}

function choose(id) {
  currentTheme = saveTheme(storage(), id, registry);
  applyTheme(document.documentElement, currentTheme, registry);
  sync();
}

function mount() {
  const inner = document.querySelector(".md-header__inner");
  if (!inner || inner.querySelector(".theme-switch")) return;
  const group = document.createElement("div");
  group.className = "theme-switch";
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", "網站主題");
  for (const item of switchModel(registry, current())) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.themeId = item.id;
    button.textContent = item.label;
    button.addEventListener("click", () => choose(item.id));
    group.append(button);
  }
  const search = inner.querySelector('label.md-header__button[for="__search"]');
  if (search) search.before(group);
  else inner.append(group);
}

function readStored() {
  currentTheme = loadTheme(storage(), registry);
}

function init() {
  if (currentTheme === null) readStored(); // first load of this document only
  applyTheme(document.documentElement, currentTheme, registry);
  mount();
  sync();
}

if (registry) {
  // Another tab changed the theme.
  window.addEventListener("storage", event => { if (event.key === registry.key) { readStored(); init(); } });
  if (window.document$ && window.document$.subscribe) window.document$.subscribe(init);
  else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
}
