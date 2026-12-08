// Up/down colour toggle + ▲▼ markers. Markets come from data-market attributes emitted at build time.
import {loadMode, parseChange, resolveColors, saveMode, hasToggleTargets} from "./updown-core.js";

const MODES = [["market", "依市場"], ["red-up", "紅漲綠跌"], ["green-up", "綠漲紅跌"]];
let mode = loadMode(safeStorage());

function safeStorage() {
  try { return window.localStorage; } catch { return null; }
}

function decorate(root) {
  root.querySelectorAll("[data-market] td, [data-market] dd").forEach(cell => {
    if (cell.querySelector(".chg")) return;
    const change = parseChange(cell.textContent);
    if (!change) return;
    const span = document.createElement("span");
    span.className = "chg";
    span.dataset.dir = change.dir;
    span.setAttribute("role", "img");
    span.setAttribute("aria-label", change.label);
    span.textContent = change.text;
    cell.replaceChildren(span);
  });
}

function paint(root) {
  root.querySelectorAll(".chg[data-dir], .dca-gain[data-gain]").forEach(el => {
    const dir = el.dataset.dir || (el.dataset.gain === "positive" ? "up" : "down");
    el.dataset.dir = dir;
    const market = (el.closest("[data-market]") || el).dataset.market;
    const colors = resolveColors(mode, market);
    el.dataset.tone = dir === "flat" ? "flat" : colors[dir];
  });
  root.querySelectorAll(".updown-toggle button").forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  });
}

function mountToggle() {
  const article = document.querySelector(".md-content__inner");
  const h1 = article && article.querySelector("h1");
  if (!h1 || !hasToggleTargets(article) || article.querySelector(".updown-toggle")) return;
  const box = document.createElement("div");
  box.className = "updown-toggle";
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", "漲跌配色");
  const label = document.createElement("span");
  label.textContent = "漲跌配色";
  box.append(label);
  for (const [value, text] of MODES) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.mode = value;
    button.textContent = text;
    button.addEventListener("click", () => {
      mode = saveMode(safeStorage(), value);
      paint(document);
    });
    box.append(button);
  }
  h1.after(box);
}

function init() {
  mode = loadMode(safeStorage());
  mountToggle();
  decorate(document);
  paint(document);
}

// The DCA page re-renders its result cards; repaint them when they appear.
let queued = false;
new MutationObserver(() => {
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => { queued = false; paint(document); });
}).observe(document.body, {childList: true, subtree: true});

if (window.document$ && window.document$.subscribe) window.document$.subscribe(init);
else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
