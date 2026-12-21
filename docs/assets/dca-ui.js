import {availableRanges, buildChartLines, convertQuotes, formatLumpBudgetHint, monthWindow, parseQuotes, presetState, rankComparison, resolveComparison, rollingLumpGap, searchAssets, simulate} from "./dca-core.js";

const colors = ["var(--dca-a)", "var(--dca-b)", "var(--dca-base)", "var(--dca-base)"];
const dashes = ["", "8 4", "2 5", "10 4 2 4"];
const cache = new Map();
const pct = new Intl.NumberFormat("zh-TW", {style:"percent", maximumFractionDigits:2});
const pp = new Intl.NumberFormat("zh-TW", {signDisplay:"exceptZero", maximumFractionDigits:2});
const SVG = "http://www.w3.org/2000/svg";

function node(tag, text) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
}

function svgElem(tag, attrs, text) {
  const el = document.createElementNS(SVG, tag);
  for (const [key,value] of Object.entries(attrs)) el.setAttribute(key, String(value));
  if (text !== undefined) el.textContent = text;
  return el;
}

async function quotesFor(ticker, options) {
  if (!cache.has(ticker)) {
    const pending = fetchQuotes(ticker).catch(error => {
      if (cache.get(ticker) === pending) cache.delete(ticker);
      throw error;
    });
    cache.set(ticker, pending);
  }
  return parseQuotes(await cache.get(ticker), options);
}

async function fetchQuotes(ticker) {
  if (typeof DecompressionStream !== "function") throw new Error("此瀏覽器不支援歷史資料解壓縮，請改用新版 Chrome、Safari 或 Firefox。");
  const filename = ticker.replace(/[^A-Z0-9_.-]/gi, "_") + ".csv.gz";
  const url = new URL("./dca-history/" + filename, import.meta.url);
  const response = await fetch(url, {credentials:"omit", signal:AbortSignal.timeout(12000)});
  if (!response.ok || !response.body) throw new Error("暫時無法下載 " + ticker + " 資料，請稍後重試。");
  const bytes = new Uint8Array(await response.arrayBuffer());
  return bytes[0] === 31 && bytes[1] === 139
    ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text()
    : new TextDecoder().decode(bytes);
}

function drawChart(target, legend, results, differentCashflows) {
  const lines = buildChartLines(results, differentCashflows);
  const peak = lines.reduce((m, l) => l.values.reduce((high, x) => Math.max(high, x), m), 1);
  const magnitude = 10 ** Math.floor(Math.log10(peak / 4));
  const step = [1, 2, 2.5, 5, 10].find(n => n * magnitude >= peak / 4) * magnitude;
  const max = step * 4;
  const compact = target.closest(".dca-tool").clientWidth < 480;
  const w = compact ? 420 : 720, h = 300, left = compact ? 62 : 86, right = w - 28, top = 20, bottom = 252;
  const svg = svgElem("svg", {viewBox:"0 0 "+w+" "+h,role:"img","aria-label":"資產價值及累計投入走勢。精確期末金額見上方比較結果。"});
  const number = new Intl.NumberFormat("en", {notation:"compact",maximumFractionDigits:2});
  for (let i=0;i<=4;i++) {
    const y = bottom - (bottom-top)*i/4;
    svg.append(svgElem("line",{x1:left,x2:right,y1:y,y2:y,stroke:"var(--dca-border)"}),
      svgElem("text",{x:left-10,y:y+5,"text-anchor":"end",fill:"var(--dca-muted)","font-size":17},number.format(max*i/4)));
  }
  const timeline = results[0].series;
  const ticks = compact ? [0, 1] : [0, 0.33, 0.67, 1];
  for (const progress of ticks) {
    const date = timeline[Math.round(progress*(timeline.length-1))].date.slice(0,7);
    const x = left + (right-left)*progress, align = progress === 0 ? "start" : progress === 1 ? "end" : "middle";
    svg.append(svgElem("text",{x,y:h-16,"text-anchor":align,fill:"var(--dca-muted)","font-size":18},date));
  }
  legend.replaceChildren();
  lines.forEach((line,i)=>{
    const last = line.values.length-1;
    const plot = line.values.map((v,k)=>
      ((left+(right-left)*k/Math.max(last,1)).toFixed(1)+","+(bottom-(bottom-top)*v/max).toFixed(1))).join(" ");
    svg.append(svgElem("polyline",{points:plot,fill:"none",stroke:colors[i],"stroke-width":2.5,"stroke-dasharray":dashes[i],"vector-effect":"non-scaling-stroke"}));
    const item=node("li",line.label);
    item.dataset.line=i;
    legend.append(item);
  });
  target.replaceChildren(svg);
}


function install(root) {
  if (!root || root.dataset.ready) return;
  root.dataset.ready = "true";
  const form = root.querySelector("form"), f = form.elements, results = root.querySelector("[data-results]");
  const status = root.querySelector("[data-status]"), submit = form.querySelector("[type=submit]");
  const coverage = root.querySelector("#dca-coverage");
  const buttons = [...form.querySelectorAll("[data-range]")];
  const sourceGroups = [...f.assetA.querySelectorAll("optgroup")].map(g => g.cloneNode(true));
  const options = new Map(sourceGroups.flatMap(g => [...g.children].map(o=>[o.value,o])));
  const names = Object.fromEntries([...options].map(([k,o])=>[k,o.textContent]));
  const fmt = currency => new Intl.NumberFormat("zh-TW", {style:"currency", currency, maximumFractionDigits:2});
  const savedBudget = {TWD:10000, USD:300};
  const closedTw = new Set((root.dataset.twClosures || "").split(","));
  const incomingRank = rankComparison(window.location.search, options, new Date().toISOString().slice(0, 7));
  let requestedRankPeriod = incomingRank;
  if (incomingRank) {
    f.mode.value = "assets";
    f.assetA.value = incomingRank.a;
    f.assetB.value = incomingRank.b;
    f.styleA.value = "dca";
    f.styleB.value = "dca";
    f.currency.value = incomingRank.currency;
    f.includeDividends.checked = incomingRank.includeDividends;
    f.budget.value = savedBudget[incomingRank.currency];
    root.querySelector("[data-budget-label]").textContent = "每月預算（" + incomingRank.currency + "）";
    root.querySelector(".dca-custom").open = true;
  }
  let budgetCurrency = f.currency.value;
  const entries = [...options].map(([value, option]) => ({value, label: option.textContent}));
  const searchFields = [...root.querySelectorAll("[data-filter]")];
  for (const field of searchFields) {
    const container = field.closest(".dca-asset-field");
    const select = f[field.dataset.filter], hint = container.querySelector("[data-hint]");
    const clear = container.querySelector("[data-clear]");
    field.addEventListener("input", () => {
      const {matches, selected} = searchAssets(entries, field.value, select.value);
      const keep = new Set(matches).add(selected);
      const groups = sourceGroups.map(g => g.cloneNode(true));
      for (const group of groups) for (const option of [...group.children]) if (!keep.has(option.value)) option.remove();
      select.replaceChildren(...groups.filter(g=>g.children.length));
      select.value = selected;
      const term = field.value.trim();
      const unmatched = !!term && !matches.length;
      if (unmatched) field.setAttribute("aria-invalid", "true");
      else field.removeAttribute("aria-invalid");
      clear.hidden = !term;
      hint.textContent = !term ? "" : unmatched
        ? "找不到符合的標的。原選擇未變更；請修改或清除搜尋。"
        : matches.length + " 筆符合。請在下拉選單選擇；搜尋不會變更目前標的。";
    });
    clear.addEventListener("click", () => {
      field.value = "";
      field.dispatchEvent(new Event("input"));
      field.focus();
    });
  }
  function checkSearch() {
    const invalid = searchFields.find(field =>
      field.getAttribute("aria-invalid") === "true" && !field.closest("[hidden]"));
    if (!invalid) return true;
    setStatus("搜尋沒有結果。請修改或清除搜尋，再更新比較。", true);
    invalid.focus();
    return false;
  }
  const lumpHint = root.querySelector("[data-lump-budget]");
  const currentMonth = () => new Date().toISOString().slice(0, 7);
  function updateLumpHint() {
    if (!lumpHint) return;
    const text = formatLumpBudgetHint({
      mode: f.mode.value,
      styleA: f.styleA.value,
      styleB: f.styleB.value,
      budget: f.budget.valueAsNumber,
      from: f.from.value,
      to: f.to.value,
      now: currentMonth(),
    });
    lumpHint.textContent = text;
    lumpHint.hidden = !text;
  }
  function applyPreset(state) {
    for (const field of searchFields) {
      field.value = "";
      field.dispatchEvent(new Event("input"));
    }
    f.mode.value = state.mode;
    f.assetA.value = state.a;
    f.assetB.value = state.b;
    f.styleA.value = state.styleA;
    f.styleB.value = state.styleB;
    updateLumpHint();
    void refresh(true);
  }
  for (const shortcut of root.querySelectorAll("[data-pair]")) {
    const [a,b] = shortcut.dataset.pair.split(",");
    shortcut.disabled = !options.has(a) || !options.has(b);
    shortcut.addEventListener("click", () => applyPreset(presetState([a, b], f.assetA.value)));
  }
  const sameLumpBtn = root.querySelector("[data-same-lump]");
  if (sameLumpBtn) {
    sameLumpBtn.addEventListener("click", () => applyPreset(presetState("same-lump", f.assetA.value)));
  }
  let active = "1y", ranges = {}, data = null, revision = 0;
  const setRange = range => { f.from.value = range.from; f.to.value = range.to; updateLumpHint(); };
  function syncButtons() {
    for (const button of buttons) {
      const key = button.dataset.range;
      button.disabled = !ranges[key];
      button.setAttribute("aria-pressed", String(active === key && !!ranges[key]));
    }
  }
  function setStatus(message, isError = false) {
    status.textContent = message;
    status.dataset.error = String(isError);
    status.dataset.notice = "false";
  }
  function run(showResult = false) {
    if (!data || (showResult && !checkSearch()) || !form.reportValidity()) return;
    const {plan, histories, currency, includeDividends} = data;
    const money = fmt(currency);
    const from = f.from.value, to = f.to.value, budget = f.budget.valueAsNumber;
    updateLumpHint();
    try {
      const months = monthWindow(from, to);
      const cents = Math.round(budget * 100);
      const simulations = plan.sides.map((side, index) => ({
        ...simulate(histories[plan.sameAsset ? 0 : index], months, cents, side.simMode),
        label: side.label,
        ticker: side.ticker,
      }));
      const metrics = simulations.map((s, index) => {
        const card = node("section"); card.dataset.line = index;
        card.append(node("h3", s.label), node("small", "期末價值"));
        const value = node("p", money.format(s.value)); value.className = "dca-value";
        const gain = node("p", (s.gain > 0 ? "+" : "") + pct.format(s.gain / s.paid) + " · " + money.format(s.gain) + " 損益");
        gain.className = "dca-gain"; gain.dataset.gain = s.gain >= 0 ? "positive" : "negative";
        gain.dataset.market = options.get(s.ticker).dataset.currency === "TWD" ? "tw" : "us";
        card.append(value, gain);
        const dl = node("dl");
        for (const [label,val] of [["累計投入", money.format(s.paid)], ["標的最大回撤（"+currency+"）", pct.format(s.drawdown)], ["最後報價日", s.quoteDate]]) {
          dl.append(node("dt",label),node("dd",val));
        }
        if (s.cash > 0) {
          dl.append(node("dt", "期末待買入現金"), node("dd", money.format(s.cash)));
        }
        card.append(dl);
        return card;
      });
      root.querySelector("[data-currency-unit]").textContent = currency;
      root.querySelector("[data-period]").textContent = from + " → " + to + " · " + months.length + " 個月 · 每月 " + money.format(budget)
        + " · " + (includeDividends ? "含息再投入（估算）" : "僅價格（不含息）");
      root.querySelector("[data-metrics]").replaceChildren(...metrics);
      const assumption = root.querySelector("[data-lump-note]");
      assumption.hidden = !plan.hasLump;
      if (plan.hasLump) {
        assumption.textContent = "兩組期末累計投入皆為 " + money.format(simulations[0].paid) +
          (plan.bothLump
            ? "。單筆假設起始就有全額本金。"
            : "。單筆假設起始就有全額本金；定投曲線不含尚未到帳的預算。");
      }
      const rolling = root.querySelector("[data-rolling]");
      rolling.hidden = !plan.showRolling;
      if (plan.showRolling) {
        const stats = rollingLumpGap(histories[0], months.length, currentMonth());
        rolling.querySelector("p").textContent = !stats || stats.count < 2
          ? "同長度的可用歷史視窗不足兩組，暫不顯示統計。"
          : "以目前 " + months.length + " 個月長度，在共同的連續歷史裡每月換一次起點（" +
            stats.count + " 組）。單筆領先 " + pct.format(stats.wins / stats.count) + "，平手 " +
            pct.format(stats.ties / stats.count) + "。單筆相對定投的報酬差中位數 " +
            pp.format(stats.median * 100) + " 個百分點，最差 " + pp.format(stats.worst * 100) +
            " 個百分點。視窗會重疊，不代表未來勝率。";
      }
      results.hidden = false;
      drawChart(root.querySelector("[data-chart]"),root.querySelector("[data-legend]"),simulations,plan.differentCashflows);
      setStatus("已更新 " + from + " 至 " + to + " 的比較結果。");
      if (showResult) {
        const heading = root.querySelector("#dca-results");
        heading.focus({preventScroll:true});
        heading.scrollIntoView({block:"start"});
      }
    } catch (error) {
      results.hidden = true;
      setStatus(error.message, true);
    }
  }
  async function refresh(showResult = false) {
    const token = ++revision;
    const mode = f.mode.value, freq = mode === "frequency";
    const a = f.assetA.value, b = freq ? a : f.assetB.value;
    const styleA = f.styleA.value, styleB = f.styleB.value;
    root.querySelector("[data-second]").hidden = freq;
    root.querySelector("[data-first-label]").textContent = freq ? "標的" : "標的 A";
    f.assetB.disabled = freq;
    for (const group of root.querySelectorAll("[data-style-group]")) {
      group.hidden = freq;
      for (const radio of group.querySelectorAll("input")) radio.disabled = freq;
    }
    updateLumpHint();
    data = null;
    ranges = {};
    syncButtons();
    results.hidden = true;
    submit.disabled = true;
    coverage.textContent = "正在確認所選標的有資料的月份。";
    setStatus("");
    try {
      const plan = resolveComparison({ mode, a, b, styleA, styleB, names });
      const currency = f.currency.value;
      const tickers = [...new Set(plan.sides.map(s => s.ticker))];
      if (tickers.some(ticker=>!options.has(ticker))) throw new Error("請選擇可試算的標的。");
      const foreign = tickers.some(ticker=>options.get(ticker).dataset.currency !== currency);
      const includeDividends = f.includeDividends.checked;
      const [raw, fx] = await Promise.all([
        Promise.all(tickers.map(ticker => quotesFor(ticker, {includeDividends, requireBoth:true}))),
        foreign ? quotesFor("TWD=X") : [],
      ]);
      const histories = raw.map((hist, i) => {
        const fromCurrency = options.get(tickers[i]).dataset.currency;
        const traded = fromCurrency === "TWD" ? hist.filter(([day]) => !closedTw.has(day)) : hist;
        return convertQuotes(traded, fx, fromCurrency, currency);
      });
      if (token !== revision) return;
      ranges = availableRanges(histories, currentMonth());
      if (!ranges.max) throw new Error("兩組設定沒有可比較的完整月份。");
      data = {plan, histories, currency, includeDividends};
      const {from, to} = ranges.max;
      f.from.min = f.to.min = from;
      f.from.max = f.to.max = to;
      if (requestedRankPeriod) {
        const requested = requestedRankPeriod;
        requestedRankPeriod = null;
        if (requested.from < from || requested.to > to) {
          data = null;
          throw new Error("排行榜的期間不在目前可試算範圍，請另選期間。");
        }
        active = null;
        setRange(requested);
      } else if (active || !f.from.value || !f.to.value || f.from.value < from || f.to.value > to) {
        active = ranges[active] ? active : (ranges["1y"] ? "1y" : "max");
        setRange(ranges[active]);
      }
      syncButtons();
      coverage.textContent = "可比較 " + from + " 至 " + to + "，只計完整月份" + (foreign ? "及有效匯率資料。" : "。") +
        (buttons.some(button => button.disabled) ? " 灰色按鈕表示資料不足。" : "");
      run(showResult);
    } catch (error) {
      if (token !== revision) return;
      coverage.textContent = "暫無可用區間。";
      setStatus(error.name === "TimeoutError" ? "下載歷史報價逾時，請重試。" : error.message, true);
    } finally {
      if (token === revision) submit.disabled = false;
    }
  }
  for (const button of buttons) button.addEventListener("click", () => {
    active = button.dataset.range;
    setRange(ranges[active]);
    syncButtons();
    run();
  });
  form.addEventListener("change", event => {
    if (event.target.matches("[data-filter]")) return; // the search box only narrows the list; its select does the real change
    if (event.target.name === "currency") {
      savedBudget[budgetCurrency] = f.budget.value;
      budgetCurrency = f.currency.value;
      f.budget.value = savedBudget[budgetCurrency];
      root.querySelector("[data-budget-label]").textContent = "每月預算（" + budgetCurrency + "）";
      void refresh();
      return;
    }
    if (["mode", "assetA", "assetB", "styleA", "styleB", "includeDividends"].includes(event.target.name)) {
      void refresh();
      return;
    }
    if (["from", "to"].includes(event.target.name)) {
      active = null;
      syncButtons();
    }
    updateLumpHint();
    results.hidden = true;
    setStatus("設定已變更，按「更新比較」重新試算。");
    status.dataset.notice = "true";
  });
  for (const field of searchFields) field.addEventListener("keydown", event => {
    if (event.key !== "Enter" || event.isComposing) return;
    event.preventDefault();
    if (checkSearch()) f[field.dataset.filter].focus();
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (!checkSearch()) return;
    if (data) run(true);
    else void refresh(true);
  });
  // Native validation is invoked by run(), including after preset clicks.
  for (const input of [f.budget, f.from, f.to]) input.addEventListener("input", updateLumpHint);
  form.noValidate = true;
  void refresh();
}


function installReference(root) {
  if (!root || root.dataset.ready) return;
  root.dataset.ready = "true";
  const picker = root.querySelector("[data-reference-picker]");
  const range = root.querySelector("[data-reference-range]");
  const output = root.querySelector("[data-reference-output]");
  const graph = root.querySelector("[data-reference-chart]");
  let revision = 0;
  async function refresh(showResult = false) {
    const token = ++revision;
    graph.replaceChildren();
    output.textContent = "載入歷史序列…";
    try {
      const all = await quotesFor(picker.value);
      if (token !== revision) return;
      const last = all.at(-1);
      const end = Date.parse(last[0] + "T00:00:00Z");
      const lower = end - Number(range.value) * 86400000;
      const rows = all.filter(([d]) => Date.parse(d + "T00:00:00Z") >= lower);
      if (rows.length < 2) throw new Error("這個期間沒有足夠的歷史資料。");
      const first = rows[0], values = rows.map(row => row[1]);
      const label = picker.selectedOptions[0].textContent;
      const min = Math.min(...values), max = Math.max(...values), span = max-min || Math.max(1, max*.01);
      const start = Date.parse(first[0] + "T00:00:00Z");
      const y = p => 140 - (p - min) / span * 110;
      const svg = svgElem("svg",{viewBox:"0 0 520 180",role:"img","aria-label":label+" 歷史走勢"});
      const n = new Intl.NumberFormat("zh-TW",{maximumFractionDigits:2});
      for (const v of [min, min+span/2, min+span]) {
        svg.append(svgElem("line",{x1:72,x2:502,y1:y(v),y2:y(v),stroke:"var(--dca-border)"}),
          svgElem("text",{x:65,y:y(v)+4,"text-anchor":"end",fill:"var(--dca-muted)","font-size":14},n.format(v)));
      }
      const points = rows.map(([d,p])=>[72+430*(Date.parse(d+"T00:00:00Z")-start)/(end-start),y(p)].map(v=>v.toFixed(1)).join(",")).join(" ");
      svg.append(svgElem("polyline",{points,fill:"none",stroke:"var(--dca-a)","stroke-width":2,"vector-effect":"non-scaling-stroke"}),
        svgElem("text",{x:72,y:166,fill:"var(--dca-muted)","font-size":14},first[0]),
        svgElem("text",{x:502,y:166,"text-anchor":"end",fill:"var(--dca-muted)","font-size":14},last[0]));
      graph.replaceChildren(svg);
      output.textContent = first[0]+" 至 "+last[0]+" · "+n.format(first[1])+" → "+n.format(last[1])+"（原始序列單位）";
    } catch (error) {
      if (token === revision) output.textContent = "暫無可用參考資料：" + error.message;
    }
  }
  picker.addEventListener("change",refresh);
  range.addEventListener("change",refresh);
  void refresh();
}

function start(){install(document.querySelector("[data-dca]"));installReference(document.querySelector("[data-dca-reference]"));}
start();
if (typeof document$ !== "undefined") document$.subscribe(start);
