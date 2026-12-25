export const WAKE_PREFERENCE_KEY = "mrw-dca-wake-lock";

export function readWakePreference(storage) {
  try { return storage?.getItem(WAKE_PREFERENCE_KEY) === "on"; }
  catch { return false; }
}
export function writeWakePreference(storage, enabled) {
  try { storage?.setItem(WAKE_PREFERENCE_KEY, enabled ? "on" : "off"); }
  catch { /* Storage is optional; current page preference still works. */ }
}

// A request can resolve after the page or preference has changed. Ignore stale
// requests and release their sentinel; the next visible scope requests afresh.
export function createWakeLockController({requestScreenLock, onChange = () => {}}) {
  const supported = typeof requestScreenLock === "function";
  let enabled = false, activePage = false, visible = false;
  let sentinel = null, pending = false, generation = 0;
  let lastState;
  const wanted = () => supported && enabled && activePage && visible;
  function publish(status) {
    if (lastState?.enabled === enabled && lastState.status === status) return;
    lastState = {enabled, status};
    onChange(lastState);
  }
  function release(lock) {
    if (!lock || lock.released) return;
    // Don't let release notifications belonging to old locks affect a new lock.
    try { Promise.resolve(lock.release()).catch(() => {}); } catch {}
  }
  function clearLock() {
    const lock = sentinel;
    sentinel = null;
    release(lock);
  }
  function reconcile() {
    if (!wanted()) {
      clearLock();
      publish(!supported ? "unsupported" : !enabled ? "off" : "paused");
      return;
    }
    if (sentinel && !sentinel.released) { publish("active"); return; }
    if (pending) { publish("requesting"); return; }
    sentinel = null;
    pending = true;
    const attempt = generation;
    publish("requesting");
    let request;
    try { request = requestScreenLock(); }
    catch (error) { request = Promise.reject(error); }
    Promise.resolve(request).then(lock => {
      pending = false;
      if (attempt !== generation || !wanted()) {
        release(lock);
        reconcile();
        return;
      }
      if (!lock || lock.released) { publish("unavailable"); return; }
      sentinel = lock;
      lock.addEventListener("release", () => {
        if (sentinel !== lock) return;
        sentinel = null;
        publish(wanted() ? "unavailable" : enabled ? "paused" : "off");
        // Low battery/power saving may revoke the lock; do not loop.
      }, {once:true});
      publish("active");
    }, () => {
      pending = false;
      if (attempt !== generation || !wanted()) reconcile();
      else publish("unavailable");
    });
  }
  reconcile();
  return {
    setEnabled(next) {
      next = Boolean(next);
      if (enabled === next) return;
      enabled = next;
      generation += 1;
      reconcile();
    },
    setContext(nextPage, nextVisible) {
      nextPage = Boolean(nextPage);
      nextVisible = Boolean(nextVisible);
      if (activePage === nextPage && visible === nextVisible) return;
      activePage = nextPage;
      visible = nextVisible;
      generation += 1;
      reconcile();
    },
  };
}