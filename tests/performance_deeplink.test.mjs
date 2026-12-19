import test from "node:test";
import assert from "node:assert/strict";
import {rankComparison} from "../docs/assets/dca-core.js";

const known = new Set(["0050.TW", "006208.TW"]);
const good = "?a=0050.TW&b=006208.TW&from=2023-12&to=2026-11&currency=TWD&dividends=0";
test("ranking parameter values can open the existing asset comparison", () => {
  assert.deepEqual(rankComparison(good, known, "2026-12"),
    {a:"0050.TW",b:"006208.TW",from:"2023-12",to:"2026-11",currency:"TWD",includeDividends:false});
});
test("malformed, unsupported or incomplete rank links cannot affect defaults", () => {
  for (const value of ["", good.replace("0050.TW","UNKNOWN"), good.replace("006208.TW","0050.TW"),
    good.replace("2026-11","2026-12"), good.replace("currency=TWD","currency=BTC"),
    good.replace("dividends=0","dividends=no"), good.replace("2023-12","2023-13"),
    good.replace("2023-12","2027-12"), good+"&a=006208.TW"]) {
    assert.equal(rankComparison(value,known,"2026-12"),null);
  }
});