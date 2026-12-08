// Up/down colour convention helpers (pure functions; DOM glue lives in updown.js).
export const STORAGE_KEY = "mrw-updown";

// The toggle only makes sense where something can change colour: data-market cells (daily report, observatory) or the DCA tool.
export const TOGGLE_TARGETS = "[data-market], .dca-tool";

export function hasToggleTargets(root) {
  return Boolean(root && root.querySelector(TOGGLE_TARGETS));
}

const MODES = ["market", "red-up", "green-up"];
const CHANGE = /^([+\-−])(\d[\d,]*(?:\.\d+)?)%$/;

export function normalizeMode(value) {
  return MODES.includes(value) ? value : "market";
}

export function parseChange(text) {
  const match = CHANGE.exec(String(text).trim());
  if (!match) return null;
  const [, sign, digits] = match;
  const magnitude = `${digits}%`;
  if (Number(digits.replace(/,/g, "")) === 0) return {dir: "flat", text: `＝ ${magnitude}`, label: `持平 ${magnitude}`};
  return sign === "+"
    ? {dir: "up", text: `▲ +${magnitude}`, label: `上漲 ${magnitude}`}
    : {dir: "down", text: `▼ −${magnitude}`, label: `下跌 ${magnitude}`};
}

// "market" follows the asset's market: Taiwan stocks red-up/green-down, everything else green-up/red-down.
export function resolveColors(mode, market) {
  const redUp = mode === "red-up" || (mode === "market" && market === "tw");
  return redUp ? {up: "red", down: "green"} : {up: "green", down: "red"};
}

export function loadMode(storage) {
  try {
    return normalizeMode(storage && storage.getItem(STORAGE_KEY));
  } catch {
    return "market";
  }
}

export function saveMode(storage, mode) {
  const value = normalizeMode(mode);
  try {
    storage.setItem(STORAGE_KEY, value);
  } catch {
    // Private mode or blocked storage: the choice still applies for this page view.
  }
  return value;
}
