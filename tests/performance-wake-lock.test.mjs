import test from "node:test";
import assert from "node:assert/strict";
import {createWakeLockController, readWakePreference, writeWakePreference} from "../docs/assets/wake-lock-core.js";

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return {promise, resolve, reject};
}
class Sentinel extends EventTarget {
  released = false;
  releaseCount = 0;
  async release() {
    this.releaseCount += 1;
    if (!this.released) {
      this.released = true;
      this.dispatchEvent(new Event("release"));
    }
  }
  interrupt() { this.released = true; this.dispatchEvent(new Event("release")); }
}
const tick = () => new Promise(resolve => setImmediate(resolve));
function setup() {
  const asks = [], updates = [];
  const controller = createWakeLockController({
    requestScreenLock: () => {
      const next = deferred();
      asks.push(next);
      return next.promise;
    },
    onChange: state => updates.push(state),
  });
  return {controller, asks, updates, state: () => updates.at(-1)};
}
test("off by default; only request for a live DCA page when user opts in", async () => {
  const {controller, asks, state} = setup();
  controller.setContext(true, true);
  assert.equal(asks.length, 0);
  assert.deepEqual(state(), {enabled:false,status:"off"});
  controller.setEnabled(true);
  assert.equal(state().status, "requesting");
  const lock = new Sentinel();
  asks[0].resolve(lock); await tick();
  assert.equal(state().status, "active");
  controller.setEnabled(false); await tick();
  assert.equal(lock.released, true);
  assert.deepEqual(state(), {enabled:false,status:"off"});
});
test("hidden or leaving scope releases, returning visible reacquires without duplicate requests", async () => {
  const {controller, asks, state} = setup();
  controller.setEnabled(true);
  controller.setContext(true, true);
  const first = new Sentinel();
  asks[0].resolve(first); await tick();
  controller.setContext(true,false);
  assert.equal(first.releaseCount,1);
  assert.equal(state().status,"paused");
  controller.setContext(true,true);
  controller.setContext(true,true);
  assert.equal(asks.length,2);
  const second = new Sentinel();
  asks[1].resolve(second); await tick();
  controller.setContext(false,true);
  assert.equal(second.releaseCount,1);
  controller.setContext(true,true);
  assert.equal(asks.length,3);
});
test("a stale pending request is released even after the target becomes active again", async () => {
  const {controller, asks, state} = setup();
  controller.setContext(true,true);
  controller.setEnabled(true);
  controller.setContext(false,true);
  controller.setContext(true,true);
  const old = new Sentinel();
  asks[0].resolve(old); await tick();
  assert.equal(old.releaseCount,1);
  assert.equal(asks.length,2);
  assert.equal(state().status,"requesting");
  const fresh = new Sentinel();
  asks[1].resolve(fresh); await tick();
  assert.equal(state().status,"active");
});
test("turning off while request pending never acquires a lasting lock", async () => {
  const {controller, asks, state} = setup();
  controller.setContext(true,true);
  controller.setEnabled(true);
  controller.setEnabled(false);
  const stale = new Sentinel();
  asks[0].resolve(stale); await tick();
  assert.equal(stale.releaseCount,1);
  assert.equal(asks.length,1);
  assert.equal(state().status,"off");
});
test("denial and unsolicited release expose real state without a retry loop", async () => {
  const {controller, asks, state} = setup();
  controller.setContext(true,true);
  controller.setEnabled(true);
  asks[0].reject(new Error("Denied")); await tick();
  assert.equal(state().status,"unavailable");
  controller.setContext(true,true);
  assert.equal(asks.length,1);
  controller.setContext(true,false);
  controller.setContext(true,true);
  const lock = new Sentinel();
  asks[1].resolve(lock); await tick();
  lock.interrupt();
  assert.equal(state().status,"unavailable");
  assert.equal(asks.length,2);
  controller.setContext(true,false);
  controller.setContext(true,true);
  assert.equal(asks.length,3);
});
test("unsupported APIs and blocked storage do not throw", () => {
  const states=[];
  const controller=createWakeLockController({requestScreenLock:null,onChange:x=>states.push(x)});
  controller.setContext(true,true);
  assert.equal(states.at(-1).status,"unsupported");
  controller.setEnabled(true);
  assert.equal(states.at(-1).status,"unsupported");
  const storage={getItem(){throw Error("blocked")},setItem(){throw Error("blocked")}};
  assert.equal(readWakePreference(storage), false);
  assert.doesNotThrow(()=>writeWakePreference(storage,true));
  const map=new Map();
  const good={getItem:key=>map.get(key),setItem:(key,value)=>map.set(key,value)};
  assert.equal(readWakePreference(good),false);
  writeWakePreference(good,true);
  assert.equal(readWakePreference(good),true);
  writeWakePreference(good,false);
  assert.equal(readWakePreference(good),false);
});