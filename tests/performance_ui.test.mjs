import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  DEFAULT_RANKING_STATE,
  buildDcaCompareUrl,
  filterRankingRows,
  formatRankingPercent,
  normalizeSubtype,
  parseRankingState,
  rankingCoverage,
  rankingSubtypeOptions,
  rankingStateToSearchParams,
  rankingVariantKey,
  resolveRankingCurrency,
} from "../docs/assets/performance-ranking.js";

const rows = [
  { symbol: "0050.TW", label: "元大台灣50", group: "etf", subtype: "broad", leverage: null, lump: 0.30, dca: 0.20, drawdown: -0.25 },
  { symbol: "0056.TW", label: "元大高股息", group: "etf", subtype: "equity-income", leverage: null, lump: 0.10, dca: 0.40, drawdown: -0.20 },
  { symbol: "00679B.TW", label: "元大美債20年", group: "etf", subtype: "bond", leverage: null, lump: null, dca: 0.05, drawdown: -0.08 },
  { symbol: "2330.TW", label: "台積電", group: "stock", subtype: null, leverage: null, lump: 0.90, dca: 0.50, drawdown: -0.40 },
  { symbol: "00631L.TW", label: "元大台灣50正2", group: "leveraged", subtype: null, leverage: 2, lump: -0.10, dca: 0.60, drawdown: -0.60 },
  { symbol: "0052.TW", label: "富邦科技", group: "etf", subtype: "sector", leverage: null, lump: 0.30, dca: 0.20, drawdown: -0.30 },
];

test("defaults are lump, Taiwan ETF, 3 years, automatic currency and adjusted basis", () => {
  assert.deepEqual(parseRankingState(""), DEFAULT_RANKING_STATE);
  assert.equal(DEFAULT_RANKING_STATE.mode, "lump");
  assert.equal(DEFAULT_RANKING_STATE.market, "tw");
  assert.equal(DEFAULT_RANKING_STATE.type, "etf");
  assert.equal(DEFAULT_RANKING_STATE.years, 3);
  assert.equal(DEFAULT_RANKING_STATE.currency, "auto");
  assert.equal(DEFAULT_RANKING_STATE.basis, "adjusted");
});

test("invalid URL values fall back per field instead of breaking the page", () => {
  const state = parseRankingState("?mode=weekly&market=mars&type=crypto&years=7&currency=EUR&basis=raw&subtype=%20");
  assert.deepEqual(state, DEFAULT_RANKING_STATE);
});

test("valid URL values round-trip and subtype only applies to ETF", () => {
  const state = parseRankingState("?mode=dca&market=us&type=etf&years=5&currency=TWD&basis=price&subtype=Bond");
  assert.equal(state.subtype, "bond");
  assert.deepEqual(parseRankingState(rankingStateToSearchParams(state)), state);

  const stock = parseRankingState("?type=stock&subtype=bond");
  assert.equal(stock.subtype, "all");
  assert.equal(rankingStateToSearchParams(stock).has("subtype"), false);
});

test("subtype normalization handles spacing, underscores and clearly invalid values", () => {
  assert.equal(normalizeSubtype(" equity income "), "equity-income");
  assert.equal(normalizeSubtype("EQUITY_INCOME"), "equity-income");
  assert.equal(normalizeSubtype(""), "all");
  assert.equal(normalizeSubtype(null), "all");
  assert.equal(normalizeSubtype("x".repeat(60)), "all");
});

test("automatic currency follows the market; variant keys use currency-basis", () => {
  assert.equal(resolveRankingCurrency({ market: "tw", currency: "auto" }), "TWD");
  assert.equal(resolveRankingCurrency({ market: "us", currency: "auto" }), "USD");
  assert.equal(resolveRankingCurrency({ market: "us", currency: "TWD" }), "TWD");
  assert.equal(rankingVariantKey({ market: "us", currency: "auto", basis: "price" }), "USD-price");
  assert.equal(rankingVariantKey(DEFAULT_RANKING_STATE), "TWD-adjusted");
});

test("rows filter by type, sort by the selected mode, and put null returns last", () => {
  const lumpEtf = filterRankingRows(rows, DEFAULT_RANKING_STATE).map((r) => r.symbol);
  assert.deepEqual(lumpEtf, ["0050.TW", "0052.TW", "0056.TW", "00679B.TW"]);

  const dcaEtf = filterRankingRows(rows, { ...DEFAULT_RANKING_STATE, mode: "dca" }).map((r) => r.symbol);
  assert.deepEqual(dcaEtf.slice(0, 2), ["0056.TW", "0050.TW"]);

  assert.deepEqual(
    filterRankingRows(rows, { ...DEFAULT_RANKING_STATE, type: "stock" }).map((r) => r.symbol),
    ["2330.TW"],
  );
  assert.deepEqual(
    filterRankingRows(rows, { ...DEFAULT_RANKING_STATE, type: "leveraged" }).map((r) => r.symbol),
    ["00631L.TW"],
  );
});

test("ETF subtype filters when represented and falls back to all ETF rows otherwise", () => {
  assert.deepEqual(
    filterRankingRows(rows, { ...DEFAULT_RANKING_STATE, subtype: "bond" }).map((r) => r.symbol),
    ["00679B.TW"],
  );
  const fallback = filterRankingRows(rows, { ...DEFAULT_RANKING_STATE, subtype: "foreign" });
  assert.equal(fallback.length, 4);
  assert.ok(fallback.every((r) => r.group === "etf"));
});

test("subtype options are offered only when represented, with all as fallback", () => {
  assert.deepEqual(rankingSubtypeOptions(rows, "stock"), [{ value: "all", label: "全部" }]);
  assert.deepEqual(rankingSubtypeOptions([], "etf"), [{ value: "all", label: "全部" }]);

  const options = rankingSubtypeOptions(rows, "etf");
  assert.equal(options[0].value, "all");
  assert.deepEqual(
    options.slice(1).map((o) => o.value).sort(),
    ["bond", "broad", "equity-income", "sector"],
  );
  assert.ok(options.every((o) => o.label.length > 0));
  assert.ok(!options.some((o) => o.value === "foreign"));
});

test("coverage counts the selected type and its excluded entries", () => {
  const variant = {
    rows,
    excluded: [
      { symbol: "OLD.TW", label: "舊標的", group: "etf", reason: "history" },
      { symbol: "2330.TW", label: "台積電", group: "stock", reason: "missing_session" },
    ],
  };
  assert.deepEqual(rankingCoverage(variant, DEFAULT_RANKING_STATE), {
    shown: 4,
    totalForType: 4,
    excludedForType: 1,
  });
  assert.equal(rankingCoverage(variant, { ...DEFAULT_RANKING_STATE, type: "stock" }).excludedForType, 1);
});

test("fractional returns format as signed percents and missing values as a dash", () => {
  assert.equal(formatRankingPercent(0.345), "+34.5%");
  assert.equal(formatRankingPercent(-0.182), "−18.2%");
  assert.equal(formatRankingPercent(0), "0.0%");
  assert.equal(formatRankingPercent(null), "—");
  assert.equal(formatRankingPercent(Number.NaN), "—");
});

test("DCA compare URL resolves to the sibling DCA page with explicit parameters", () => {
  const href = buildDcaCompareUrl("https://example.test/dca/ranking/", {
    a: "0050.TW",
    b: "QQQ",
    from: "2023-04",
    to: "2026-03",
    currency: "USD",
    dividends: false,
  });
  const url = new URL(href);
  assert.equal(url.pathname, "/dca/");
  assert.equal(url.searchParams.get("a"), "0050.TW");
  assert.equal(url.searchParams.get("b"), "QQQ");
  assert.equal(url.searchParams.get("from"), "2023-04");
  assert.equal(url.searchParams.get("to"), "2026-03");
  assert.equal(url.searchParams.get("currency"), "USD");
  assert.equal(url.searchParams.get("dividends"), "0");

  const included = new URL(buildDcaCompareUrl("https://example.test/dca/ranking/?mode=dca", {
    a: "A", b: "B", from: "2023-01", to: "2026-01", currency: "TWD", dividends: true,
  }));
  assert.equal(included.searchParams.get("dividends"), "1");
});

test("browser module never assigns data through HTML injection and loads local JSON only", () => {
  const js = readFileSync(new URL("../docs/assets/performance-ranking.js", import.meta.url), "utf8");
  assert.ok(!js.includes(".innerHTML"), "must not use innerHTML");
  assert.ok(js.includes("../data/performance/"), "must fetch the local performance JSON path");
  assert.ok(js.includes("import.meta.url"), "must resolve JSON relative to the module");
  assert.ok(!/fetch\(\s*["']https?:\/\//.test(js), "must not fetch external URLs");
});

test("ranking page mounts on the data attribute and links back to the sibling DCA page", () => {
  const md = readFileSync(new URL("../docs/dca/ranking.md", import.meta.url), "utf8");
  assert.ok(md.includes("data-performance-ranking"));
  assert.ok(md.includes('href="../"') || md.includes("](../)"));
});

test("compact filters expose real controls, accessible disclosure targets, and a quotation summary", () => {
  const md = readFileSync(new URL("../docs/dca/ranking.md", import.meta.url), "utf8");
  assert.match(md, /<button[^>]*data-filter-toggle[^>]*aria-expanded="false"[^>]*aria-controls="perf-tool-types perf-tool-secondary"/);
  for (const id of ["perf-tool-types", "perf-tool-secondary"]) {
    assert.equal(md.split('id="' + id + '"').length - 1, 1);
  }
  for (const name of ["market", "type", "mode", "years", "currency", "basis", "subtype"]) {
    assert.match(md, new RegExp('name="' + name + '"'));
  }
  assert.match(md, /data-current-view aria-live="polite"/);
  assert.match(md, /data-quote-summary/);
});
