const DAY = 86400000;

function utc(date) {
  return Date.parse(date + "T00:00:00Z");
}
function iso(time) {
  return new Date(time).toISOString().slice(0, 10);
}

export function parseQuotes(csv, {includeDividends = true, requireBoth = false} = {}) {
  const [header, ...lines] = csv.trim().split(/\r?\n/);
  const cols = header.replace(/^\uFEFF/, "").split(",");
  const d = cols.indexOf("Date"), adjusted = cols.indexOf("Adj Close"), close = cols.indexOf("Close");
  const p = includeDividends ? adjusted : close;
  if (d < 0 || p < 0 || (requireBoth && (adjusted < 0 || close < 0))) {
    throw new Error("歷史資料缺少所需的收盤價欄位。");
  }
  const isPrice = value => Number.isFinite(value) && value > 0;
  const rows = new Map();
  for (const line of lines) {
    const parts = line.split(",");
    const date = parts[d], price = Number(parts[p]);
    const paired = !requireBoth || (isPrice(Number(parts[adjusted])) && isPrice(Number(parts[close])));
    if (/^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(utc(date)) && isPrice(price) && paired) {
      rows.set(date, price);
    }
  }
  if (!rows.size) throw new Error("沒有可用的歷史報價。");
  return [...rows].sort(([a], [b]) => a.localeCompare(b));
}

function shiftMonth(month, offset) {
  const d = new Date(utc(month + "-01"));
  d.setUTCMonth(d.getUTCMonth() + offset);
  return iso(d.getTime()).slice(0, 7);
}

// Only compare against months both histories can simulate. Never pad pre-listing months.
export function availableRanges(histories, now = new Date().toISOString().slice(0, 7)) {
  const ranges = {ytd: null, "1y": null, "3y": null, "5y": null, "10y": null, max: null};
  if (!histories.length || histories.some(rows => !rows.length)) return ranges;
  const bounds = histories.map(rows => {
    const months = new Map();
    for (const [date] of rows) {
      const month = date.slice(0, 7), time = utc(date);
      if (!months.has(month)) months.set(month, {first: time, last: time});
      else months.get(month).last = time;
    }
    return months;
  });
  const latestFirst = histories.map(rows => rows[0][0].slice(0, 7)).sort().at(-1);
  const earliestLast = histories.map(rows => rows.at(-1)[0].slice(0, 7)).sort()[0];
  const validStart = m => bounds.every(b => b.has(m) && b.get(m).first - utc(m + "-01") <= 7 * DAY);
  let to = [shiftMonth(now, -1), earliestLast].sort()[0];
  for (; to >= latestFirst; to = shiftMonth(to, -1)) {
    const lastDay = utc(shiftMonth(to, 1) + "-01") - DAY;
    if (!bounds.every(b => b.has(to) && lastDay - b.get(to).last <= 7 * DAY)) continue;
    let earliest = null;
    for (let m = to; m >= latestFirst && bounds.every(b => b.has(m)); m = shiftMonth(m, -1)) {
      if (validStart(m)) earliest = m;
    }
    if (!earliest) continue;
    const range = from => from >= earliest && from <= to && validStart(from) ? {from, to} : null;
    ranges.max = range(earliest);
    ranges.ytd = range(now.slice(0, 4) + "-01");
    for (const years of [1, 3, 5, 10]) ranges[years + "y"] = range(shiftMonth(to, 1 - years * 12));
    break;
  }
  return ranges;
}

export function monthWindow(from, to, now = new Date().toISOString().slice(0, 7)) {
  const pattern = /^\d{4}-(0[1-9]|1[0-2])$/;
  if (!pattern.test(from) || !pattern.test(to) || from > to || to >= now) {
    throw new Error("請選有效的起訖月份，結束月份必須是已結束的月份。");
  }
  const months = [];
  for (let start = utc(from + "-01"); iso(start).slice(0, 7) <= to;) {
    const d = new Date(start);
    d.setUTCMonth(d.getUTCMonth() + 1);
    const after = d.getTime();
    months.push({start, after});
    start = after;
  }
  return months;
}

// false = monthly, true = weekly; the single-deposit method shares the same valuation logic.
export function simulate(quotes, months, monthlyCents, mode = false) {
  const lump = mode === "lump", weekly = mode === true;
  if (!months.length || !Number.isSafeInteger(monthlyCents) || monthlyCents < 5) {
    throw new Error("每月投入至少 0.05，且只能到小數第二位。");
  }
  const first = iso(months[0].start), last = iso(months.at(-1).after - DAY);
  const selected = quotes.filter(([date]) => date >= first && date <= last);
  // A <=7 day allowance accepts normal weekends and holidays without accepting missing months.
  if (!selected.length || utc(selected[0][0]) - utc(first) > 7 * DAY ||
      utc(last) - utc(selected.at(-1)[0]) > 7 * DAY) {
    throw new Error("這段期間的開頭或結尾缺少報價，請縮短日期，使用兩邊都有資料的月份。");
  }
  const quotesByDate = new Map(selected);
  const contributions = new Map();
  const purchases = new Map();
  const byMonth = new Map();
  for (const row of selected) {
    const key = row[0].slice(0, 7);
    if (!byMonth.has(key)) byMonth.set(key, []);
    byMonth.get(key).push(row);
  }
  for (const {start, after} of months) {
    const dates = byMonth.get(iso(start).slice(0, 7)) ?? [];
    if (!dates.length) throw new Error(iso(start).slice(0, 7) + " 缺少整月報價，無法公平比較。");
    if (lump) {
      if (start === months[0].start) {
        const amount = monthlyCents * months.length;
        if (!Number.isSafeInteger(amount)) throw new Error("單筆本金超出試算範圍。");
        contributions.set(dates[0][0], amount);
        purchases.set(dates[0][0], amount);
      }
      continue;
    }
    const slots = [];
    if (weekly) {
      for (let day = start; day < after; day += DAY) {
        if (new Date(day).getUTCDay() === 1) slots.push(day);
      }
    } else {
      slots.push(start);
    }
    slots.forEach((day, index) => {
      const amount = Math.floor(monthlyCents / slots.length) + (index < monthlyCents % slots.length ? 1 : 0);
      contributions.set(iso(day), amount);
      const next = dates.find(([date]) => date >= iso(day));
      if (next) purchases.set(next[0], (purchases.get(next[0]) ?? 0) + amount);
    });
  }
  let units = 0, paid = 0, cash = 0, price = 0, peak = 0, drawdown = 0, orders = 0;
  const series = [];
  for (let day = utc(first); day <= utc(last); day += DAY) {
    const date = iso(day);
    const contribution = contributions.get(date) ?? 0;
    paid += contribution;
    cash += contribution;
    if (quotesByDate.has(date)) {
      price = quotesByDate.get(date);
      peak = Math.max(peak, price);
      drawdown = Math.min(drawdown, price / peak - 1);
      const amount = purchases.get(date) ?? 0;
      if (amount) {
        units += (amount / 100) / price;
        cash -= amount;
        orders++;
      }
    }
    series.push({ date, paid: paid / 100, value: units * price + cash / 100 });
  }
  const final = series.at(-1);
  return {
    series, paid: final.paid, value: final.value, gain: final.value - final.paid,
    drawdown, quoteDate: selected.at(-1)[0], cash: cash / 100, orders,
  };
}


// Same duration, forward-only monthly starts. Contributions cancel out of the
// lump-minus-monthly return difference; use a prefix sum of inverse buy prices.
export function rollingLumpGap(quotes, length, now = new Date().toISOString().slice(0, 7), dcaStyle = "monthly") {
  if (!Number.isSafeInteger(length) || length < 1) return null;
  const coverage = availableRanges([quotes], now).max;
  if (!coverage) return null;
  const all = monthWindow(coverage.from, coverage.to, now);
  if (length > all.length) return null;
  const buckets = new Map();
  for (const row of quotes) {
    const key = row[0].slice(0, 7);
    if (!buckets.has(key)) buckets.set(key, {first:row,last:row});
    else buckets.get(key).last = row;
  }
  const quotesByMonth = all.map(m => buckets.get(iso(m.start).slice(0, 7)));
  const prefix = [0];
  for (const {first} of quotesByMonth) prefix.push(prefix.at(-1) + 1 / first[1]);
  const gaps = [];
  for (let i = 0; i + length <= all.length; i++) {
    const end = i + length - 1;
    const first = quotesByMonth[i].first, last = quotesByMonth[end].last;
    if (utc(first[0]) - all[i].start > 7 * DAY || all[end].after - DAY - utc(last[0]) > 7 * DAY) continue;
    let gap;
    if (dcaStyle === "weekly") {
      // Weekly buys follow each Monday's next quote, so reuse the simulation instead of month-start prices.
      const window = all.slice(i, end + 1);
      const lump = simulate(quotes, window, 10000, "lump"), weekly = simulate(quotes, window, 10000, true);
      gap = lump.value / lump.paid - weekly.value / weekly.paid;
    } else {
      gap = last[1] * (1 / first[1] - (prefix[end+1] - prefix[i]) / length);
    }
    gaps.push(Math.abs(gap) <= 1e-9 ? 0 : gap);
  }
  if (!gaps.length) return null;
  gaps.sort((a,b) => a-b);
  const mid = Math.floor(gaps.length / 2);
  return {count:gaps.length, wins:gaps.filter(v => v > 0).length, ties:gaps.filter(v => v === 0).length,
    median:gaps.length % 2 ? gaps[mid] : (gaps[mid-1]+gaps[mid])/2, worst:gaps[0]};
}

// Each asset date uses only an already available FX close. A long gap
// cuts coverage rather than silently substituting current or future rates.
export function convertQuotes(quotes, fx, from, to, maxAgeDays = 7) {
  if (!["TWD", "USD"].includes(from) || !["TWD", "USD"].includes(to)) {
    throw new Error("不支援的試算幣別。");
  }
  if (from === to) return quotes;
  let index = -1, output = [], lastSegment = [];
  for (const [day, price] of quotes) {
    while (index + 1 < fx.length && fx[index + 1][0] < day) index++;
    const rate = fx[index];
    if (!rate || utc(day) - utc(rate[0]) > maxAgeDays * DAY || !Number.isFinite(rate[1]) || rate[1] <= 0) {
      if (output.length) lastSegment = output;
      output = [];
      continue;
    }
    output.push([day, from === "USD" ? price * rate[1] : price / rate[1]]);
  }
  return output.length ? output : lastSegment;
}

// Asset search box: entries are {value, label}. Returns the matching values and the value the <select> should show.
// A term that matches moves the selection to the first match so typing visibly changes the page;
// an already-matching selection, an empty term or a term with no match leaves it alone.
export function searchAssets(entries, term, selected) {
  const needle = String(term).trim().toLocaleLowerCase();
  const matches = entries
    .filter(({value, label}) => !needle || [value, label].some(text => String(text).toLocaleLowerCase().includes(needle)))
    .map(({value}) => value);
  return {matches, selected};
}

/** Accept only a complete, known pair and an already closed date range from the ranking. */
export function rankComparison(search, known, currentMonth) {
  const params = new URLSearchParams(search);
  const keys = ["a", "b", "from", "to", "currency", "dividends"];
  if (keys.some(key => params.getAll(key).length !== 1)) return null;
  const [a, b, from, to, currency, dividends] = keys.map(key => params.get(key));
  if (a === b || !known.has(a) || !known.has(b) ||
      !["TWD", "USD"].includes(currency) || !["0", "1"].includes(dividends)) return null;
  try { monthWindow(from, to, currentMonth); }
  catch { return null; }
  return {a, b, from, to, currency, includeDividends: dividends === "1"};
}

const STYLE_LABEL = { monthly: "每月定投", weekly: "每週定投", lump: "單筆" };
const SIM_MODE = { monthly: false, weekly: true, lump: "lump" };
const BUDGET_FMT = new Intl.NumberFormat("zh-TW", { maximumFractionDigits: 2 });
const styleOf = value => (value === "weekly" || value === "lump") ? value : "monthly";

/** Resolve per-side investment styles (monthly / weekly / lump), labels, chart cashflow mode, and rolling-stat eligibility. */
export function resolveComparison({ a, b, styleA = "monthly", styleB = "monthly", names = {} }) {
  const labelFor = ticker => names[ticker] ?? ticker;
  const sA = styleOf(styleA);
  const sB = styleOf(styleB);
  const sameAsset = a === b;
  if (sameAsset && sA === sB) {
    throw new Error("同一標的請選不同投入方式");
  }
  const differentCashflows = sA !== sB;
  const hasLump = sA === "lump" || sB === "lump";
  return {
    sameAsset,
    sides: [sA, sB].map((style, index) => {
      const ticker = index === 0 ? a : b;
      return { ticker, simMode: SIM_MODE[style], style, label: labelFor(ticker) + " · " + STYLE_LABEL[style] };
    }),
    differentCashflows,
    hasLump,
    bothLump: sA === "lump" && sB === "lump",
    showRolling: sameAsset && differentCashflows && hasLump,
    rollingStyle: sA === "lump" ? sB : sA,
  };
}

/** Build 3 chart lines (shared cumulative contribution) or 4 lines (separate cumulative contributions). */
export function buildChartLines(results, differentCashflows) {
  const lines = results.map(v => ({ label: v.label, values: v.series.map(p => p.value) }));
  results.slice(0, differentCashflows ? 2 : 1).forEach(v => lines.push({
    label: differentCashflows ? v.label + " 累計投入" : "兩組累計投入",
    values: v.series.map(p => p.paid),
  }));
  return lines;
}

/** Map one-click comparison presets to form state. */
export function presetState(preset, currentA) {
  if (preset === "same-lump") {
    return { a: currentA, b: currentA, styleA: "lump", styleB: "monthly" };
  }
  if (preset === "same-weekly") {
    return { a: currentA, b: currentA, styleA: "monthly", styleB: "weekly" };
  }
  const [a, b] = preset;
  return { a, b, styleA: "monthly", styleB: "monthly" };
}

/** Format live lump-sum principal hint under the monthly budget field when either side uses lump sum. */
export function formatLumpBudgetHint({ styleA, styleB, budget, from, to, now = new Date().toISOString().slice(0, 7) }) {
  if (styleA !== "lump" && styleB !== "lump") return "";
  if (!Number.isFinite(budget) || budget <= 0 || !from || !to) return "單筆本金 = 每月預算 × 月數";
  try {
    const months = monthWindow(from, to, now).length;
    const total = Math.round(budget * 100) * months / 100;
    return "單筆本金 = " + BUDGET_FMT.format(budget) + " × " + months + " 個月 = " + BUDGET_FMT.format(total);
  } catch {
    return "單筆本金 = 每月預算 × 月數";
  }
}
