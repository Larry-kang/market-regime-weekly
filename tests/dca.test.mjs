import {test} from "node:test";
import assert from "node:assert/strict";
import {availableRanges, buildChartLines, formatLumpBudgetHint, monthWindow, parseQuotes, presetState, rankComparison, resolveComparison, rollingLumpGap, searchAssets, simulate} from "../docs/assets/dca-core.js";
const june = monthWindow("2026-06","2026-06","2026-07");
const quotes=[["2026-06-01",100],["2026-06-08",80],["2026-06-15",100],["2026-06-22",100],["2026-06-29",100],["2026-06-30",100]];

test("five Mondays and integer cents use exactly the same monthly budget",()=>{
  const monthly=simulate(quotes,june,10001),weekly=simulate(quotes,june,10001,true);
  assert.equal(monthly.paid,100.01);
  assert.equal(weekly.paid,monthly.paid);
  assert.equal(weekly.orders,5);
  assert.ok(Math.abs(weekly.value-105.01) < 1e-8);
  assert.ok(Math.abs(weekly.drawdown+0.2) < 1e-8);
});
test("moves a purchase to the next quote and retains an unmatched slot in cash",()=>{
  const market=quotes.filter(([date])=>date<"2026-06-29").map(([d,p])=>[d==="2026-06-01"?"2026-06-02":d,p]).concat([["2026-06-26",100]]);
  const weekly=simulate(market,june,10000,true);
  assert.equal(weekly.orders,4);
  assert.equal(weekly.cash,20);
  assert.equal(weekly.paid,100);
  assert.equal(weekly.quoteDate,"2026-06-26");
});
test("drops malformed values and compares adjusted rather than raw close",()=>{
  assert.deepEqual(parseQuotes("Date,Close,Adj Close\n2026-06-02,10,5\n2026-06-01,5,4\n2026-06-03,6,\n"),[["2026-06-01",4],["2026-06-02",5]]);
});
test("rejects partial current months, unsupported range and missing history",()=>{
  assert.throws(()=>monthWindow("2026-06","2026-07","2026-07"));
  assert.throws(()=>monthWindow("2026-02","2026-01","2026-07"));
  assert.throws(()=>simulate(quotes.slice(2),june,10000));
});
test("every week uses exactly the same cents as monthly across different month lengths",()=>{
  const months=monthWindow("2026-05","2026-06","2026-07");
  const flat=[];
  for(let d=months[0].start;d<months.at(-1).after;d+=86400000)flat.push([new Date(d).toISOString().slice(0,10),50]);
  const monthly=simulate(flat,months,10001);
  const weekly=simulate(flat,months,10001,true);
  assert.equal(monthly.paid,200.02);
  assert.equal(weekly.paid,monthly.paid);
  assert.ok(Math.abs(weekly.value-monthly.value)<1e-8);
});

const monthsOf = (from, to) => monthWindow(from, to, "2040-01").flatMap(({start,after}) =>
  [start+86400000,after-86400000].map(day=>[new Date(day).toISOString().slice(0,10),100]));

test("compares exact lookbacks and full overlapping history, without the 120-month cap",()=>{
  const btc=monthsOf("2016-08","2026-12"), qqq=monthsOf("2016-09","2026-11");
  const ranges=availableRanges([btc,qqq],"2026-12");
  assert.deepEqual(ranges.ytd,{from:"2026-01",to:"2026-11"});
  assert.deepEqual(ranges["1y"],{from:"2025-12",to:"2026-11"});
  assert.deepEqual(ranges["3y"],{from:"2023-12",to:"2026-11"});
  assert.deepEqual(ranges["5y"],{from:"2021-12",to:"2026-11"});
  assert.deepEqual(ranges["10y"],{from:"2016-12",to:"2026-11"});
  assert.deepEqual(ranges.max,{from:"2016-09",to:"2026-11"});
  const months=monthWindow(ranges.max.from,ranges.max.to,"2026-12");
  assert.equal(months.length,123);
  assert.equal(simulate(btc,months,100).paid,123);
});

test("disables presets before listing and excludes sparse terminal months and a mid-month listing",()=>{
  const btc=monthsOf("2021-01","2026-12");
  const ibit=[["2024-01-11",100],["2024-01-31",100],...monthsOf("2024-02","2026-10"),["2026-11-04",100]];
  const ranges=availableRanges([btc,ibit],"2026-12");
  assert.deepEqual(ranges.max,{from:"2024-02",to:"2026-10"});
  assert.equal(ranges["3y"],null);
  assert.equal(ranges["5y"],null);
  assert.equal(ranges["10y"],null);
  assert.deepEqual(ranges.ytd,{from:"2026-01",to:"2026-10"});
});

test("a missing middle month limits overlap; YTD is unavailable in January",()=>{
  const quotes=monthsOf("2024-01","2026-12").filter(([d])=>!d.startsWith("2026-05"));
  const ranges=availableRanges([quotes],"2027-01");
  assert.deepEqual(ranges.max,{from:"2026-06",to:"2026-12"});
  assert.equal(ranges.ytd,null);
  assert.equal(ranges["1y"],null);
});


test("historical FX is strictly earlier; same-day and future values are never used", async () => {
  const {convertQuotes} = await import("../docs/assets/dca-core.js");
  const prices = [["2026-01-02", 10], ["2026-01-05", 20]];
  const rates = [["2026-01-01",30], ["2026-01-02",32], ["2026-01-05",99]];
  assert.deepEqual(convertQuotes(prices,rates,"USD","TWD"), [["2026-01-02",300],["2026-01-05",640]]);
  assert.deepEqual(convertQuotes([["2026-01-02",300]],rates,"TWD","USD"), [["2026-01-02",10]]);
  assert.equal(convertQuotes(prices,[],"USD","USD"),prices);
});

test("a stale FX interval breaks coverage instead of stitching across a gap", async () => {
  const {convertQuotes} = await import("../docs/assets/dca-core.js");
  const rows = [["2026-01-02",10],["2026-01-31",12],["2026-02-02",20],["2026-02-28",23]];
  const rates = [["2026-01-01",30],["2026-02-01",32],["2026-02-27",31]];
  assert.deepEqual(convertQuotes(rows,rates,"USD","TWD"), [["2026-02-02",640],["2026-02-28",713]]);
});

test("toggle changes price basis without changing available dates or contributions", () => {
  const csv = "Date,Close,Adj Close\n2026-06-01,100,90\n2026-06-15,,95\n2026-06-23,98,\n2026-06-30,100,100";
  const total = parseQuotes(csv, {requireBoth:true});
  const price = parseQuotes(csv, {includeDividends:false, requireBoth:true});
  assert.deepEqual(total.map(([day])=>day), price.map(([day])=>day));
  assert.deepEqual(availableRanges([total],"2026-07"), availableRanges([price],"2026-07"));
  const withIncome = simulate(total, june, 10000);
  const withoutIncome = simulate(price, june, 10000);
  assert.equal(withIncome.paid, withoutIncome.paid);
  assert.equal(withIncome.quoteDate, withoutIncome.quoteDate);
  assert.ok(Math.abs(withIncome.value - 100 / 90 * 100) < 1e-8);
  assert.equal(withoutIncome.value, 100);
  assert.throws(() => parseQuotes("Date,Adj Close\n2026-06-01,90", {includeDividends:false}), /收盤價欄位/);
});

test("lump matches one month, then differs on a rising two-month price path", () => {
  const history=[["2026-05-04",100],["2026-05-29",150],["2026-06-01",200],["2026-06-30",300]];
  const may=monthWindow("2026-05","2026-05","2026-07");
  assert.equal(simulate(history,may,10000,"lump").value,simulate(history,may,10000).value);
  const window=monthWindow("2026-05","2026-06","2026-07");
  const lump=simulate(history,window,10000,"lump"), dca=simulate(history,window,10000);
  assert.equal(lump.paid,200); assert.equal(lump.paid,dca.paid);
  assert.equal(lump.orders,1); assert.equal(dca.orders,2);
  assert.equal(lump.value,600); assert.equal(dca.value,450);
  assert.equal(lump.series[0].paid,0);
  assert.equal(lump.series[3].paid,200);
});

test("rolling lump compares same-length completed windows without counting ties as wins", () => {
  const history=[["2026-04-01",100],["2026-04-30",100],["2026-05-01",200],["2026-05-29",200],["2026-06-01",100],["2026-06-30",100],["2026-07-01",9999]];
  const matched=rollingLumpGap(history,2,"2026-07");
  assert.equal(matched.count,2); assert.equal(matched.wins,1); assert.equal(matched.ties,0);
  assert.ok(Math.abs(matched.median-.125)<1e-9);
  assert.ok(Math.abs(matched.worst+.25)<1e-9);
  assert.equal(rollingLumpGap(history,1,"2026-07").ties,3);
  assert.equal(rollingLumpGap(history,4,"2026-07"),null);
});
import "./updown.test.mjs";

const assets=[
  {value:"BTC-USD",label:"比特幣 BTC-USD"},
  {value:"0050.TW",label:"元大台灣50 0050.TW"},
  {value:"QQQ",label:"Invesco QQQ"},
  {value:"QQQI",label:"NEOS Nasdaq-100 High Income QQQI"},
];
test("typing filters assets without changing the current selection",()=>{
  const found=searchAssets(assets,"QQQ","BTC-USD");
  assert.deepEqual(found.matches,["QQQ","QQQI"]);
  assert.equal(found.selected,"BTC-USD");
  assert.equal(searchAssets(assets," 0050 ","BTC-USD").selected,"BTC-USD");
  assert.equal(searchAssets(assets,"nasdaq","BTC-USD").selected,"BTC-USD");
});
test("asset search keeps a selection that already matches, an unmatched term, and an empty term",()=>{
  assert.equal(searchAssets(assets,"QQQ","QQQI").selected,"QQQI");
  const none=searchAssets(assets,"zzz","BTC-USD");
  assert.deepEqual(none.matches,[]);
  assert.equal(none.selected,"BTC-USD");
  const all=searchAssets(assets,"","BTC-USD");
  assert.equal(all.matches.length,4);
  assert.equal(all.selected,"BTC-USD");
});

test("resolveComparison allows independent A/B investment styles and formats card titles", () => {
  const names = { "0050.TW": "元大台灣50", QQQ: "Invesco QQQ" };
  const bothDca = resolveComparison({ mode: "assets", a: "0050.TW", b: "QQQ", styleA: "dca", styleB: "dca", names });
  assert.equal(bothDca.differentCashflows, false);
  assert.equal(bothDca.hasLump, false);
  assert.equal(bothDca.showRolling, false);
  assert.deepEqual(bothDca.sides.map(s => [s.ticker, s.simMode, s.label]), [
    ["0050.TW", false, "元大台灣50 · 每月定投"],
    ["QQQ", false, "Invesco QQQ · 每月定投"],
  ]);

  const bothLump = resolveComparison({ mode: "assets", a: "0050.TW", b: "QQQ", styleA: "lump", styleB: "lump", names });
  assert.equal(bothLump.differentCashflows, false);
  assert.equal(bothLump.hasLump, true);
  assert.equal(bothLump.bothLump, true);
  assert.equal(bothLump.showRolling, false);
  assert.deepEqual(bothLump.sides.map(s => [s.ticker, s.simMode, s.label]), [
    ["0050.TW", "lump", "元大台灣50 · 單筆"],
    ["QQQ", "lump", "Invesco QQQ · 單筆"],
  ]);
});

test("resolveComparison allows same asset with different styles and enables rolling stats", () => {
  const names = { "0050.TW": "元大台灣50" };
  const sameMixed = resolveComparison({ mode: "assets", a: "0050.TW", b: "0050.TW", styleA: "lump", styleB: "dca", names });
  assert.equal(sameMixed.sameAsset, true);
  assert.equal(sameMixed.differentCashflows, true);
  assert.equal(sameMixed.hasLump, true);
  assert.equal(sameMixed.showRolling, true);
  assert.deepEqual(sameMixed.sides.map(s => [s.ticker, s.simMode, s.label]), [
    ["0050.TW", "lump", "元大台灣50 · 單筆"],
    ["0050.TW", false, "元大台灣50 · 每月定投"],
  ]);

  const reversed = resolveComparison({ mode: "assets", a: "0050.TW", b: "0050.TW", styleA: "dca", styleB: "lump", names });
  assert.equal(reversed.showRolling, true);
  assert.equal(reversed.differentCashflows, true);
});

test("resolveComparison blocks same asset with same investment style", () => {
  assert.throws(
    () => resolveComparison({ mode: "assets", a: "0050.TW", b: "0050.TW", styleA: "dca", styleB: "dca" }),
    /同一標的請選不同投入方式/
  );
  assert.throws(
    () => resolveComparison({ mode: "assets", a: "0050.TW", b: "0050.TW", styleA: "lump", styleB: "lump" }),
    /同一標的請選不同投入方式/
  );
});

test("resolveComparison allows cross-asset mixed styles without rolling stats", () => {
  const names = { "0050.TW": "元大台灣50", QQQ: "Invesco QQQ" };
  const crossMixed = resolveComparison({ mode: "assets", a: "0050.TW", b: "QQQ", styleA: "lump", styleB: "dca", names });
  assert.equal(crossMixed.sameAsset, false);
  assert.equal(crossMixed.differentCashflows, true);
  assert.equal(crossMixed.hasLump, true);
  assert.equal(crossMixed.showRolling, false);
});

test("resolveComparison handles frequency mode without rolling stats", () => {
  const names = { "0050.TW": "元大台灣50" };
  const freq = resolveComparison({ mode: "frequency", a: "0050.TW", b: "QQQ", styleA: "lump", styleB: "dca", names });
  assert.equal(freq.sameAsset, true);
  assert.equal(freq.differentCashflows, true);
  assert.equal(freq.hasLump, false);
  assert.equal(freq.showRolling, false);
  assert.deepEqual(freq.sides.map(s => [s.ticker, s.simMode, s.label]), [
    ["0050.TW", false, "元大台灣50 每月"],
    ["0050.TW", true, "元大台灣50 每週"],
  ]);
});

test("buildChartLines returns 3 lines for same cashflow style and 4 lines for mixed", () => {
  const sample = [
    { label: "A · 單筆", series: [{ value: 110, paid: 100 }, { value: 120, paid: 100 }] },
    { label: "B · 每月定投", series: [{ value: 55, paid: 50 }, { value: 115, paid: 100 }] },
  ];
  const three = buildChartLines(sample, false);
  assert.equal(three.length, 3);
  assert.equal(three[2].label, "兩組累計投入");

  const four = buildChartLines(sample, true);
  assert.equal(four.length, 4);
  assert.equal(four[2].label, "A · 單筆 累計投入");
  assert.equal(four[3].label, "B · 每月定投 累計投入");
});

test("presetState configures same-asset lump vs dca and existing pair presets", () => {
  assert.deepEqual(presetState("same-lump", "2330.TW"), {
    mode: "assets", a: "2330.TW", b: "2330.TW", styleA: "lump", styleB: "dca",
  });
  assert.deepEqual(presetState(["0050.TW", "QQQ"], "2330.TW"), {
    mode: "assets", a: "0050.TW", b: "QQQ", styleA: "dca", styleB: "dca",
  });
});

test("formatLumpBudgetHint shows live principal calculation only when lump is active", () => {
  assert.equal(
    formatLumpBudgetHint({ mode: "assets", styleA: "lump", styleB: "dca", budget: 10000, from: "2025-01", to: "2025-12", now: "2026-01" }),
    "單筆本金 = 10,000 × 12 個月 = 120,000"
  );
  assert.equal(
    formatLumpBudgetHint({ mode: "assets", styleA: "dca", styleB: "lump", budget: 300, from: "2025-07", to: "2025-12", now: "2026-01" }),
    "單筆本金 = 300 × 6 個月 = 1,800"
  );
  assert.equal(
    formatLumpBudgetHint({ mode: "assets", styleA: "dca", styleB: "dca", budget: 10000, from: "2025-01", to: "2025-12", now: "2026-01" }),
    ""
  );
  assert.equal(
    formatLumpBudgetHint({ mode: "frequency", styleA: "lump", styleB: "dca", budget: 10000, from: "2025-01", to: "2025-12", now: "2026-01" }),
    ""
  );
});

test("rankComparison keeps URL backward compatibility and defaults both styles to dca", () => {
  const known = new Set(["0050.TW", "QQQ"]);
  const parsed = rankComparison("?a=0050.TW&b=QQQ&from=2025-01&to=2025-12&currency=TWD&dividends=1", known, "2026-01");
  assert.deepEqual(parsed, {
    a: "0050.TW", b: "QQQ", from: "2025-01", to: "2025-12", currency: "TWD", includeDividends: true,
  });
  const resolved = resolveComparison({ mode: "assets", a: parsed.a, b: parsed.b });
  assert.deepEqual(resolved.sides.map(s => s.style), ["dca", "dca"]);
});
