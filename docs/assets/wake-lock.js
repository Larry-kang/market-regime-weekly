import {createWakeLockController, readWakePreference, writeWakePreference, WAKE_PREFERENCE_KEY} from "./wake-lock-core.js";

function storage() {
  try { return window.localStorage; } catch { return null; }
}
const messages = {
  off: "已關閉",
  requesting: "啟用中…",
  active: "常亮中",
  paused: "暫停",
  unavailable: "系統未允許或已停止",
  unsupported: "此瀏覽器不支援",
};
let root = null, currentState;
let pageActive = true;
const boundControls = new WeakSet();
let preference = readWakePreference(storage());
const render = state => {
  currentState = state;
  if (!root) return;
  const button = root.querySelector("button");
  button.setAttribute("aria-pressed", String(state.enabled));
  button.disabled = state.status === "unsupported";
  const status = root.querySelector("[data-wake-status]");
  const message = messages[state.status];
  if (status.textContent !== message) status.textContent = message;
  root.hidden = false;
};
const controller = createWakeLockController({
  requestScreenLock: typeof navigator.wakeLock?.request === "function"
    ? () => navigator.wakeLock.request("screen") : null,
  onChange: render,
});
controller.setEnabled(preference);
function syncVisibility() {
  controller.setContext(pageActive && Boolean(root?.isConnected), document.visibilityState === "visible");
}
function mount() {
  const next = document.querySelector("[data-dca-wake]");
  if (root !== next) {
    // Material instant navigation replaces the DCA page without unloading the module.
    controller.setContext(false, false);
    root = next;
    if (root) {
      if (!boundControls.has(root)) {
        boundControls.add(root);
        root.querySelector("button").addEventListener("click", () => {
          preference = !preference;
          writeWakePreference(storage(), preference);
          controller.setEnabled(preference);
        });
      }
      render(currentState);
    }
  }
  syncVisibility();
}
document.addEventListener("visibilitychange", syncVisibility);
window.addEventListener("pagehide", () => { pageActive = false; controller.setContext(false, false); });
window.addEventListener("pageshow", () => { pageActive = true; mount(); });
window.addEventListener("storage", event => {
  if (event.key !== WAKE_PREFERENCE_KEY) return;
  preference = readWakePreference(storage());
  controller.setEnabled(preference);
});
if (window.document$?.subscribe) window.document$.subscribe(mount);
else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
else mount();