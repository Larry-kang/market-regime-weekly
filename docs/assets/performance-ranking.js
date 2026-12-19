const MODES = new Set(["lump", "dca"]);
const MARKETS = new Set(["tw", "us"]);
const TYPES = new Set(["etf", "stock", "leveraged"]);
const YEARS = new Set([1, 3, 5, 10]);
const CURRENCIES = new Set(["TWD", "USD"]);
const BASES = new Set(["adjusted", "price"]);
const GROUPS = new Set(["stock", "etf", "leveraged"]);
const EXCLUDE_REASONS = new Set(["history", "missing_session", "fx"]);
const PAGE_SIZE = 20;
const SUBTYPE_ORDER = ["broad", "sector", "foreign", "equity-income", "bond"];

export const DEFAULT_RANKING_STATE = Object.freeze({
  mode: "lump",
  market: "tw",
  type: "etf",
  years: 3,
  currency: "auto",
  basis: "adjusted",
  subtype: "all",
});

export const RANKING_SUBTYPE_LABELS = Object.freeze({
  broad: "大盤綜合型",
  sector: "產業型",
  foreign: "海外市場型",
  "equity-income": "股票收益型",
  bond: "債券型",
  bonds: "債券型",
  income: "股票收益型",
  other: "其他 ETF",
});

const TYPE_LABELS = { etf: "非槓桿 ETF", stock: "個股", leveraged: "每日槓桿 ETF" };
const MARKET_LABELS = { tw: "台股", us: "美股" };
const REASON_LABELS = {
  history: "歷史不足",
  missing_session: "缺少交易日日線",
  fx: "缺少匯率資料",
};

export function normalizeSubtype(value) {
  if (value === null || value === undefined) return "all";
  const text = String(value).trim().toLowerCase().replace(/[\s_]+/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, "");
  if (!text || text.length > 48 || /[\u0000-\u001f\u007f]/.test(text)) return "all";
  return text;
}

function toSearchParams(input) {
  if (!input) return new URLSearchParams();
  if (typeof URLSearchParams !== "undefined" && input instanceof URLSearchParams) return input;
  if (typeof input === "string") {
    const text = input.trim();
    if (!text) return new URLSearchParams();
    if (/^[a-z][a-z0-9+.-]*:\/\//i.test(text)) {
      try {
        return new URL(text).searchParams;
      } catch {
        return new URLSearchParams();
      }
    }
    return new URLSearchParams(text.replace(/^\?/, ""));
  }
  if (typeof URL !== "undefined" && input instanceof URL) return input.searchParams;
  if (typeof input === "object") {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(input)) {
      if (value !== null && value !== undefined) params.set(key, String(value));
    }
    return params;
  }
  return new URLSearchParams();
}

export function parseRankingState(input) {
  const params = toSearchParams(input);
  const get = (name) => {
    const value = params.get(name);
    return value === null ? "" : value.trim();
  };

  const mode = MODES.has(get("mode")) ? get("mode") : DEFAULT_RANKING_STATE.mode;
  const market = MARKETS.has(get("market")) ? get("market") : DEFAULT_RANKING_STATE.market;
  const type = TYPES.has(get("type")) ? get("type") : DEFAULT_RANKING_STATE.type;
  const yearsValue = Number(get("years"));
  const years = YEARS.has(yearsValue) ? yearsValue : DEFAULT_RANKING_STATE.years;
  const currencyRaw = get("currency").toUpperCase();
  const currency = currencyRaw === "AUTO" ? "auto" : CURRENCIES.has(currencyRaw) ? currencyRaw : DEFAULT_RANKING_STATE.currency;
  const basis = BASES.has(get("basis")) ? get("basis") : DEFAULT_RANKING_STATE.basis;
  const subtype = type === "etf" ? normalizeSubtype(get("subtype")) : "all";

  return { mode, market, type, years, currency, basis, subtype };
}

export function rankingStateToSearchParams(input) {
  const state = parseRankingState(input);
  const params = new URLSearchParams();
  params.set("mode", state.mode);
  params.set("market", state.market);
  params.set("type", state.type);
  params.set("years", String(state.years));
  params.set("currency", state.currency);
  params.set("basis", state.basis);
  if (state.type === "etf" && state.subtype !== "all") params.set("subtype", state.subtype);
  return params;
}

export function resolveRankingCurrency(input) {
  const currency = String(input?.currency || "").toUpperCase();
  if (CURRENCIES.has(currency)) return currency;
  return input?.market === "us" ? "USD" : "TWD";
}

export function rankingVariantKey(input) {
  const basis = BASES.has(input?.basis) ? input.basis : DEFAULT_RANKING_STATE.basis;
  return `${resolveRankingCurrency(input)}-${basis}`;
}

function finiteOrNull(value) {
  if (value === null || value === undefined || value === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function cleanText(value) {
  return typeof value === "string" ? value.trim() : value === null || value === undefined ? "" : String(value).trim();
}

function sanitizeRow(row) {
  if (!row || typeof row !== "object") return null;
  const symbol = cleanText(row.symbol);
  if (!symbol || !GROUPS.has(row.group)) return null;
  const subtype = row.subtype === null || row.subtype === undefined ? null : normalizeSubtype(row.subtype);
  const leverage = [2, 3].includes(Number(row.leverage)) ? Number(row.leverage) : null;
  return {
    symbol,
    label: cleanText(row.label) || symbol,
    group: row.group,
    subtype: subtype && subtype !== "all" ? subtype : null,
    leverage,
    lump: finiteOrNull(row.lump),
    dca: finiteOrNull(row.dca),
    drawdown: finiteOrNull(row.drawdown),
  };
}

function sanitizeRows(rows) {
  return (Array.isArray(rows) ? rows : []).map(sanitizeRow).filter(Boolean);
}

function sanitizeExcluded(entry) {
  if (!entry || typeof entry !== "object") return null;
  const symbol = cleanText(entry.symbol);
  if (!symbol || !GROUPS.has(entry.group)) return null;
  const reason = EXCLUDE_REASONS.has(entry.reason) ? entry.reason : "history";
  return { symbol, label: cleanText(entry.label) || symbol, group: entry.group, reason };
}

function sanitizeExcludedList(entries) {
  return (Array.isArray(entries) ? entries : []).map(sanitizeExcluded).filter(Boolean);
}

function sanitizeBenchmark(benchmark) {
  if (!benchmark || typeof benchmark !== "object") return null;
  const symbol = cleanText(benchmark.symbol);
  if (!symbol) return null;
  return {
    symbol,
    label: cleanText(benchmark.label) || symbol,
    lump: finiteOrNull(benchmark.lump),
    dca: finiteOrNull(benchmark.dca),
    drawdown: finiteOrNull(benchmark.drawdown),
  };
}

function sanitizeVariant(variant) {
  if (!variant || typeof variant !== "object") return { benchmark: null, rows: [], excluded: [] };
  return {
    benchmark: sanitizeBenchmark(variant.benchmark),
    rows: sanitizeRows(variant.rows),
    excluded: sanitizeExcludedList(variant.excluded),
  };
}

export function filterRankingRows(rows, input) {
  const state = parseRankingState(input);
  let base = sanitizeRows(rows).filter((row) => row.group === state.type);
  if (state.type === "etf" && state.subtype !== "all") {
    const specific = base.filter((row) => row.subtype === state.subtype);
    if (specific.length) base = specific;
  }
  return [...base].sort((a, b) => {
    const av = a[state.mode];
    const bv = b[state.mode];
    if (av === null && bv === null) return a.symbol < b.symbol ? -1 : a.symbol > b.symbol ? 1 : 0;
    if (av === null) return 1;
    if (bv === null) return -1;
    if (bv !== av) return bv - av;
    return a.symbol < b.symbol ? -1 : a.symbol > b.symbol ? 1 : 0;
  });
}

export function rankingSubtypeOptions(rows, type) {
  if (type !== "etf") return [{ value: "all", label: "全部" }];
  const present = new Set(
    sanitizeRows(rows)
      .filter((row) => row.group === "etf" && row.subtype)
      .map((row) => row.subtype),
  );
  const ordered = [
    ...SUBTYPE_ORDER.filter((value) => present.has(value)),
    ...[...present].filter((value) => !SUBTYPE_ORDER.includes(value)).sort(),
  ];
  return [
    { value: "all", label: "全部" },
    ...ordered.map((value) => ({ value, label: RANKING_SUBTYPE_LABELS[value] || value })),
  ];
}

export function rankingCoverage(variant, input) {
  const state = parseRankingState(input);
  const clean = sanitizeVariant(variant);
  return {
    shown: filterRankingRows(clean.rows, state).length,
    totalForType: clean.rows.filter((row) => row.group === state.type).length,
    excludedForType: clean.excluded.filter((entry) => entry.group === state.type).length,
  };
}

export function formatRankingPercent(value) {
  const number = finiteOrNull(value);
  if (number === null) return "—";
  const sign = number > 0 ? "+" : number < 0 ? "−" : "";
  return `${sign}${Math.abs(number * 100).toFixed(1)}%`;
}

export function buildDcaCompareUrl(baseHref, params = {}) {
  const url = new URL("../", baseHref);
  const put = (name, value) => {
    const text = cleanText(value);
    if (text) url.searchParams.set(name, text);
  };
  put("a", params.a);
  put("b", params.b);
  put("from", params.from);
  put("to", params.to);
  const currency = String(params.currency || "").toUpperCase();
  url.searchParams.set("currency", CURRENCIES.has(currency) ? currency : "TWD");
  const dividends = params.dividends === true || params.dividends === 1 || params.dividends === "1";
  url.searchParams.set("dividends", dividends ? "1" : "0");
  return url.href;
}

const datasetCache = new Map();
let activeController = null;
let popstateBound = false;

function createElement(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}

function fetchPerformance(market, years) {
  const key = `${market}-${years}`;
  if (datasetCache.has(key)) return datasetCache.get(key);
  const pending = (async () => {
    const url = new URL(`../data/performance/${market}-${years}.json`, import.meta.url);
    const response = await fetch(url, { credentials: "omit" });
    if (!response.ok) throw new Error("performance dataset request failed");
    const data = await response.json();
    if (
      !data || typeof data !== "object" || data.schema_version !== 1 ||
      data.market !== market || Number(data.years) !== years ||
      !data.variants || typeof data.variants !== "object"
    ) {
      throw new Error("performance dataset has an unsupported shape");
    }
    return data;
  })().catch((error) => {
    if (datasetCache.get(key) === pending) datasetCache.delete(key);
    throw error;
  });
  datasetCache.set(key, pending);
  return pending;
}

export function installPerformanceRanking(root) {
  if (typeof document === "undefined") return null;
  const target = root || document.querySelector("[data-performance-ranking]");
  if (!target || target.dataset.ready) return null;

  const form = target.querySelector("[data-ranking-form]");
  const tbody = target.querySelector("[data-ranking-body]");
  const caption = target.querySelector("[data-caption]");
  const returnHeading = target.querySelector("[data-return-heading]");
  const currentView = target.querySelector("[data-current-view]");
  const quoteSummary = target.querySelector("[data-quote-summary]");
  const filterToggle = target.querySelector("[data-filter-toggle]");
  const filterToggleLabel = target.querySelector("[data-filter-toggle-label]");
  const secondaryTools = target.querySelector("#perf-tool-secondary");
  const typeTools = target.querySelector("#perf-tool-types");
  const selectionHint = target.querySelector("[data-selection-hint]");
  const compareLink = target.querySelector("[data-compare-link]");
  const compareMsg = target.querySelector("[data-compare-msg]");
  const compareText = target.querySelector("[data-compare-text]");
  const benchmarkEl = target.querySelector("[data-benchmark]");
  const benchmarkName = target.querySelector("[data-benchmark-name]");
  const benchmarkValue = target.querySelector("[data-benchmark-value]");
  const coverageLine = target.querySelector("[data-coverage]");
  const status = target.querySelector("[data-status]");
  const errorBox = target.querySelector("[data-error]");
  const errorText = target.querySelector("[data-error-text]");
  const emptyBox = target.querySelector("[data-empty]");
  const tableCard = target.querySelector("[data-table-card]");
  const showMore = target.querySelector("[data-show-more]");
  const sortControl = target.querySelector("[data-ranking-sort]");
  const retryBtn = target.querySelector("[data-retry]");
  const resetBtn = target.querySelector("[data-reset]");
  const shorterBtn = target.querySelector("[data-shorter]");
  const resultsHeading = target.querySelector("[data-results-heading]");
  const subtypeField = target.querySelector("[data-subtype-field]");
  const subtypeSelect = target.querySelector("[data-subtype-select]");
  const covPeriod = target.querySelector("[data-coverage-period]");
  const covValuation = target.querySelector("[data-coverage-valuation]");
  const covCount = target.querySelector("[data-coverage-count]");
  const covExcluded = target.querySelector("[data-coverage-excluded]");
  const excludedWrap = target.querySelector("[data-excluded-wrap]");
  const excludedList = target.querySelector("[data-excluded-list]");
  const excludedEmpty = target.querySelector("[data-excluded-empty]");

  if (!form || !tbody || !subtypeSelect || !resultsHeading) return null;
  target.dataset.ready = "true";

  let state = parseRankingState(window.location.search);
  let dataset = null;
  let variant = { benchmark: null, rows: [], excluded: [] };
  let revision = 0;
  let visibleCount = PAGE_SIZE;
  const selected = new Set();
  let selectionNotice = "";

  function focusResultsHeadingIfLost() {
    const active = document.activeElement;
    if (active && active !== document.body && target.contains(active) && active.getClientRects().length === 0) {
      resultsHeading.focus({ preventScroll: true });
    }
  }

  function checkedValue(name, fallback) {
    const el = form.querySelector(`input[name="${name}"]:checked`);
    return el ? el.value : fallback;
  }

  function readFormState() {
    return parseRankingState({
      mode: checkedValue("mode", state.mode),
      market: checkedValue("market", state.market),
      type: checkedValue("type", state.type),
      years: checkedValue("years", String(state.years)),
      currency: checkedValue("currency", state.currency),
      basis: checkedValue("basis", state.basis),
      subtype: subtypeSelect.value,
    });
  }

  function syncControls() {
    for (const name of ["mode", "market", "type", "currency", "basis"]) {
      const el = form.querySelector(`input[name="${name}"][value="${state[name]}"]`);
      if (el) el.checked = true;
    }
    const yearEl = form.querySelector(`input[name="years"][value="${state.years}"]`);
    if (yearEl) yearEl.checked = true;
    if (subtypeField) subtypeField.hidden = state.type !== "etf";
    if ([...subtypeSelect.options].some((option) => option.value === state.subtype)) {
      subtypeSelect.value = state.subtype;
    } else {
      subtypeSelect.value = "all";
    }
  }

  function updateCurrentView() {
    const basis = state.basis === "adjusted" ? "含息" : "不含息";
    const quote = `${resolveRankingCurrency(state)}・${basis}`;
    if (quoteSummary) quoteSummary.textContent = quote;
    if (!currentView) return;
    const subtype = state.type === "etf" && state.subtype !== "all"
      ? RANKING_SUBTYPE_LABELS[state.subtype] || subtypeSelect.selectedOptions?.[0]?.textContent || state.subtype
      : "";
    currentView.textContent = [
      TYPE_LABELS[state.type], subtype, `${state.years} 年`,
      state.mode === "dca" ? "定期定額" : "單筆", quote,
    ].filter(Boolean).join("・");
  }

  function setFiltersExpanded(open) {
    form.classList.toggle("perf-filters-expanded", open);
    filterToggle?.setAttribute("aria-expanded", String(open));
    if (filterToggleLabel) filterToggleLabel.textContent = open ? "收合篩選" : "篩選";
  }

  filterToggle?.addEventListener("click", () => {
    setFiltersExpanded(filterToggle.getAttribute("aria-expanded") !== "true");
  });
  form.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || filterToggle?.getAttribute("aria-expanded") !== "true"
        || !filterToggle.getClientRects().length) return;
    if (event.target === filterToggle || secondaryTools?.contains(event.target) || typeTools?.contains(event.target)) {
      event.preventDefault();
      setFiltersExpanded(false);
      filterToggle.focus();
    }
  });

  function updateUrl() {
    try {
      const url = new URL(window.location.href);
      for (const name of ["mode", "market", "type", "years", "currency", "basis", "subtype"]) {
        url.searchParams.delete(name);
      }
      for (const [name, value] of rankingStateToSearchParams(state)) url.searchParams.set(name, value);
      window.history.replaceState(window.history.state, "", `${url.pathname}${url.search}${url.hash}`);
    } catch {
      // A blocked history API should not prevent the ranking from rendering.
    }
  }

  function resetCoverageDetails() {
    if (covPeriod) covPeriod.textContent = "—";
    if (covValuation) covValuation.textContent = "—";
    if (covCount) covCount.textContent = "—";
    if (covExcluded) covExcluded.textContent = "—";
    if (excludedList) excludedList.replaceChildren();
    if (excludedWrap) excludedWrap.hidden = true;
    if (excludedEmpty) excludedEmpty.hidden = false;
  }

  function setLoading() {
    status?.classList.remove("perf-visually-hidden");
    if (status) status.textContent = "正在載入排行資料…";
    if (errorBox) errorBox.hidden = true;
    if (emptyBox) emptyBox.hidden = true;
    if (tableCard) tableCard.hidden = true;
    if (benchmarkEl) benchmarkEl.hidden = true;
    if (showMore) showMore.hidden = true;
    if (compareLink) compareLink.hidden = true;
    if (compareMsg) compareMsg.hidden = true;
    if (coverageLine) coverageLine.textContent = "正在載入涵蓋期間…";
    resetCoverageDetails();
    focusResultsHeadingIfLost();
  }

  function setError() {
    status?.classList.remove("perf-visually-hidden");
    if (status) status.textContent = "";
    if (errorText) errorText.textContent = "暫時無法載入排行資料，請稍後重試。";
    if (errorBox) errorBox.hidden = false;
    if (emptyBox) emptyBox.hidden = true;
    if (tableCard) tableCard.hidden = true;
    if (benchmarkEl) benchmarkEl.hidden = true;
    if (showMore) showMore.hidden = true;
    if (compareLink) compareLink.hidden = true;
    if (compareMsg) compareMsg.hidden = true;
    if (coverageLine) coverageLine.textContent = "涵蓋期間無法載入。";
    resetCoverageDetails();
    focusResultsHeadingIfLost();
  }

  function subtypeLabelFor(row) {
    if (row.group === "etf" && row.subtype) return RANKING_SUBTYPE_LABELS[row.subtype] || row.subtype;
    if (row.group === "leveraged" && row.leverage) return `每日 ${row.leverage} 倍槓桿`;
    return null;
  }

  function renderRows() {
    const ranked = filterRankingRows(variant.rows, state).map((row, index) => ({...row, performanceRank: index + 1}));
    const riskOrder = sortControl?.value === "drawdown";
    const rows = riskOrder ? ranked.sort((a, b) => (b.drawdown ?? -Infinity) - (a.drawdown ?? -Infinity) || a.performanceRank - b.performanceRank) : ranked;
    const visibleSymbols = new Set(rows.map((row) => row.symbol));
    for (const symbol of [...selected]) {
      if (!visibleSymbols.has(symbol)) selected.delete(symbol);
    }
    const visible = rows.slice(0, visibleCount);
    const returnLabel = state.mode === "dca" ? "累計報酬（定期定額）" : "累計報酬（單筆持有）";

    if (caption) {
      caption.textContent =
        `${MARKET_LABELS[state.market]}・${TYPE_LABELS[state.type]}・${state.years} 年・` +
        `${state.mode === "dca" ? "定期定額" : "單筆持有"}，${riskOrder ? "按回撤較小排序；名次仍按報酬" : "依累計報酬由高至低"}`;
    }
    if (returnHeading) returnHeading.textContent = returnLabel;

    tbody.replaceChildren();
    visible.forEach((row) => {
      const tr = createElement("tr");

      const tdRank = createElement("td", "perf-rank");
      tdRank.dataset.label = "排名";
      tdRank.append(createElement("span", "perf-rank-value", String(row.performanceRank)));

      const tdAsset = createElement("td", "perf-asset");
      tdAsset.dataset.label = "標的";
      tdAsset.append(createElement("span", "perf-asset-name", row.label));
      tdAsset.append(" ", createElement("span", "perf-asset-ticker", row.symbol));
      const desc = subtypeLabelFor(row);
      if (desc) tdAsset.append(" ", createElement("span", "perf-asset-desc", desc));

      const value = row[state.mode];
      const tone = value !== null && value < 0 ? "perf-neg" : value !== null && value > 0 ? "perf-pos" : "";
      const tdRet = createElement("td", `perf-num${tone ? ` ${tone}` : ""}`);
      tdRet.dataset.label = returnLabel;
      tdRet.dataset.market = state.market;
      if (value !== null && value !== 0) {
        const gain = createElement("span", "dca-gain", formatRankingPercent(value));
        gain.dataset.gain = value > 0 ? "positive" : "negative";
        tdRet.append(gain);
      } else tdRet.textContent = formatRankingPercent(value);

      const tdDd = createElement("td", "perf-dd-cell");
      tdDd.dataset.label = "標的最大回撤";
      tdDd.textContent = formatRankingPercent(row.drawdown);

      const tdCompare = createElement("td", "perf-compare-cell");
      tdCompare.dataset.label = "加入比較";
      const label = createElement("label", "perf-compare-label");
      label.append(createElement("span", "perf-visually-hidden", `將 ${row.symbol} 加入比較`));
      const box = createElement("input", "perf-compare-check");
      box.type = "checkbox";
      box.value = row.symbol;
      box.checked = selected.has(row.symbol);
      box.setAttribute("aria-label", `將 ${row.symbol} 加入比較`);
      label.append(box);
      tdCompare.append(label);

      tr.append(tdRank, tdAsset, tdRet, tdDd, tdCompare);
      tbody.append(tr);
    });

    const hasRows = rows.length > 0;
    if (tableCard) tableCard.hidden = !hasRows;
    if (emptyBox) emptyBox.hidden = hasRows;
    if (shorterBtn) shorterBtn.hidden = hasRows || state.years === 1;
    if (benchmarkEl) benchmarkEl.hidden = !hasRows || !variant.benchmark;
    if (showMore) {
      showMore.hidden = !hasRows || rows.length <= PAGE_SIZE || visibleCount >= rows.length;
      if (!showMore.hidden) {
        showMore.textContent = `顯示更多（已顯示 ${visible.length} / ${rows.length} 檔）`;
      }
    }
    return rows;
  }

  function renderCoverageAndBenchmark(shown) {
    const period = dataset?.from && dataset?.to ? `${dataset.from} 至 ${dataset.to}` : "—";
    const valuation = dataset?.valuation_date || "—";
    const coverage = rankingCoverage(variant, state);
    const typeLabel = TYPE_LABELS[state.type];

    if (coverageLine) {
      const parts = [`資料期間 ${period}`];
      if (valuation !== "—") parts.push(`估值日 ${valuation}`);
      parts.push(shown > 0 ? `${typeLabel}共 ${shown} 檔` : `${typeLabel}尚無可顯示標的`);
      parts.push(`排除 ${coverage.excludedForType} 檔`);
      coverageLine.textContent = parts.join(" · ");
    }
    if (covPeriod) covPeriod.textContent = period;
    if (covValuation) covValuation.textContent = valuation;
    if (covCount) {
      covCount.textContent =
        coverage.totalForType !== shown
          ? `${shown} 檔（全部 ${coverage.totalForType} 檔，依子類別篩選）`
          : `${shown} 檔`;
    }
    if (covExcluded) covExcluded.textContent = `${coverage.excludedForType} 檔`;

    if (excludedList) {
      const excluded = variant.excluded.filter((entry) => entry.group === state.type);
      excludedList.replaceChildren(
        ...excluded.map((entry) => {
          const reasonLabel = REASON_LABELS[entry.reason] || entry.reason;
          return createElement("li", "", `${entry.symbol}（${entry.label}）— ${reasonLabel}`);
        }),
      );
      if (excludedWrap) excludedWrap.hidden = excluded.length === 0;
      if (excludedEmpty) excludedEmpty.hidden = excluded.length > 0;
    }

    if (benchmarkEl && variant.benchmark && shown > 0) {
      if (benchmarkName) {
        benchmarkName.textContent =
          variant.benchmark.label && variant.benchmark.label !== variant.benchmark.symbol
            ? `${variant.benchmark.label}（${variant.benchmark.symbol}）`
            : variant.benchmark.symbol;
      }
      if (benchmarkValue) benchmarkValue.textContent = formatRankingPercent(variant.benchmark[state.mode]);
      benchmarkEl.hidden = false;
    }
  }

  function updateSelectionUI() {
    const codes = [...selected];
    if (!selectionHint) return;
    selectionHint.hidden = state.mode !== "dca" && !codes.length && !selectionNotice;
    if (selectionNotice) {
      selectionHint.textContent = selectionNotice;
    } else if (state.mode !== "dca") {
      selectionHint.textContent =
        codes.length === 0
          ? "已勾選 0 項。單筆比較尚未支援，請切換至定期定額再比較兩檔標的。"
          : `已勾選 ${codes.length} 項（${codes.join("、")}）。單筆比較尚未支援，請切換至定期定額再前往 DCA 比較。`;
    } else if (codes.length === 0) {
      selectionHint.textContent = "已勾選 0 項，請勾選恰好 2 項以前往 DCA 比較。";
    } else if (codes.length === 1) {
      selectionHint.textContent = `已勾選 1 項（${codes[0]}），再勾選 1 項即可前往 DCA 比較。`;
    } else {
      selectionHint.textContent = `已勾選 2 項（${codes.join("、")}），可點「前往 DCA 比較」。`;
    }

    const canCompare =
      state.mode === "dca" && codes.length === 2 && dataset && dataset.from && dataset.to;
    if (compareLink) {
      if (canCompare) {
        compareLink.href = buildDcaCompareUrl(location.href, {
          a: codes[0],
          b: codes[1],
          from: dataset.from,
          to: dataset.to,
          currency: resolveRankingCurrency(state),
          dividends: state.basis === "adjusted",
        });
        compareLink.hidden = false;
      } else {
        compareLink.hidden = true;
      }
    }
    if (compareMsg && compareText) {
      if (state.mode !== "dca" && codes.length > 0) {
        compareText.textContent = "單筆比較尚未支援，請切換至定期定額後，再勾選恰好 2 檔前往 DCA 比較。";
        compareMsg.hidden = false;
      } else if (canCompare) {
        compareText.textContent =
          `將以 ${dataset.from} 至 ${dataset.to}、` +
          `${state.mode === "dca" ? "定期定額" : "單筆持有"}、` +
          `${resolveRankingCurrency(state)}、` +
          `${state.basis === "adjusted" ? "含息" : "不含息"}前往 DCA 比較：${codes.join(" 與 ")}。`;
        compareMsg.hidden = false;
      } else {
        compareMsg.hidden = true;
      }
    }
  }

  function rebuildSubtypeOptions(rows) {
    const options = rankingSubtypeOptions(rows, state.type);
    if (!options.some((option) => option.value === state.subtype)) state.subtype = "all";
    subtypeSelect.replaceChildren(
      ...options.map((option) => {
        const el = createElement("option", "", option.label);
        el.value = option.value;
        return el;
      }),
    );
    subtypeSelect.value = state.subtype;
    if (subtypeField) subtypeField.hidden = state.type !== "etf";
  }

  function render() {
    const rows = renderRows();
    renderCoverageAndBenchmark(rows.length);
    if (status) {
      status.classList.toggle("perf-visually-hidden", rows.length > 0);
      status.textContent = rows.length ? `排行資料已更新，共 ${rows.length} 檔。` : "此組合尚無可顯示的標的。";
    }
    updateSelectionUI();
    updateCurrentView();
    focusResultsHeadingIfLost();
  }

  async function load() {
    const token = ++revision;
    setLoading();
    try {
      const data = await fetchPerformance(state.market, state.years);
      if (token !== revision) return;
      dataset = data;
      variant = sanitizeVariant(data.variants?.[rankingVariantKey(state)]);
      rebuildSubtypeOptions(variant.rows);
      updateUrl();
      render();
    } catch {
      if (token !== revision) return;
      dataset = null;
      variant = { benchmark: null, rows: [], excluded: [] };
      setError();
    }
  }

  function applyExternalState(next, force = false) {
    const parsed = parseRankingState(next);
    if (!force && rankingStateToSearchParams(parsed).toString() === rankingStateToSearchParams(state).toString()) return;
    state = parsed;
    visibleCount = PAGE_SIZE;
    selectionNotice = "";
    syncControls();
    updateCurrentView();
    updateUrl();
    void load();
  }

  const controller = {
    root: target,
    applyExternalState,
  };
  activeController = controller;

  form.addEventListener("submit", (event) => event.preventDefault());
  form.addEventListener("change", () => {
    state = readFormState();
    visibleCount = PAGE_SIZE;
    selectionNotice = "";
    if (subtypeField) subtypeField.hidden = state.type !== "etf";
    updateCurrentView();
    updateUrl();
    void load();
  });

  sortControl?.addEventListener("change", () => { visibleCount = PAGE_SIZE; render(); });
  tbody.addEventListener("change", (event) => {
    const box = event.target;
    if (!box || !box.classList.contains("perf-compare-check")) return;
    if (box.checked) {
      if (selected.size >= 2) {
        box.checked = false;
        selectionNotice = "最多勾選 2 檔，請先取消一檔再勾選其他標的。";
        updateSelectionUI();
        return;
      }
      selected.add(box.value);
    } else {
      selected.delete(box.value);
    }
    selectionNotice = "";
    updateSelectionUI();
  });

  if (showMore) {
    showMore.addEventListener("click", () => {
      visibleCount += PAGE_SIZE;
      renderRows();
      updateSelectionUI();
      focusResultsHeadingIfLost();
    });
  }

  if (retryBtn) {
    retryBtn.addEventListener("click", () => {
      datasetCache.delete(`${state.market}-${state.years}`);
      void load();
    });
  }

  shorterBtn?.addEventListener("click", () => {
    applyExternalState({...state, years: 1}, true);
    form.querySelector('input[name="years"][value="1"]')?.focus();
  });
  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      selected.clear();
      applyExternalState(DEFAULT_RANKING_STATE, true);
    });
  }

  if (!popstateBound) {
    popstateBound = true;
    window.addEventListener("popstate", () => {
      if (!activeController || !activeController.root.isConnected) return;
      activeController.applyExternalState(window.location.search);
    });
  }

  syncControls();
  updateCurrentView();
  void load();
  return controller;
}

function start() {
  if (typeof document === "undefined") return;
  installPerformanceRanking(document.querySelector("[data-performance-ranking]"));
}

if (typeof document !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
  if (typeof document$ !== "undefined") document$.subscribe(start);
}
