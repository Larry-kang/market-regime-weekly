import {availableRanges, monthWindow, parseQuotes, simulate} from "./dca-core.js";

const names = {"BTC-USD":"BTC", "ETH-USD":"ETH", QQQ:"QQQ", IBIT:"IBIT"};
const colors = ["var(--dca-a)", "var(--dca-b)", "var(--dca-base)", "var(--dca-base)"];
const dashes = ["", "8 4", "2 5", "10 4 2 4"];
const cache = new Map();
const usd = new Intl.NumberFormat("zh-TW", {style:"currency", currency:"USD", maximumFractionDigits:2});
const pct = new Intl.NumberFormat("zh-TW", {style:"percent", maximumFractionDigits:2});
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

async function quotesFor(ticker) {
  if (!(ticker in names)) throw new Error("請選擇支援的標的。");
  if (cache.has(ticker)) return cache.get(ticker);
  if (typeof DecompressionStream !== "function") throw new Error("此瀏覽器不支援歷史資料解壓縮，請改用新版 Chrome、Safari 或 Firefox。");
  const url = "https://raw.githubusercontent.com/Larry-kang/market-regime-weekly/main/data/market_history/" + ticker + ".csv.gz";
  const response = await fetch(url, {credentials:"omit", signal:AbortSignal.timeout(12000)});
  if (!response.ok || !response.body) throw new Error("暫時無法下載 " + names[ticker] + " 資料，請稍後重試。");
  const csv = await new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).text();
  const result = parseQuotes(csv);
  cache.set(ticker, result);
  return result;
}

function drawChart(target, legend, results, compareFrequency) {
  const lines = results.map(v=>({label:v.label, values:v.series.map(p=>p.value)}));
  results.slice(0, compareFrequency ? 2 : 1).forEach(v=>lines.push({
    label:compareFrequency ? v.label + " 累計投入" : "兩組累計投入",
    values:v.series.map(p=>p.paid),
  }));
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
  let active = "1y", ranges = {}, data = null, revision = 0;
  const currentMonth = () => new Date().toISOString().slice(0, 7);
  const setRange = range => { f.from.value = range.from; f.to.value = range.to; };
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
  function run() {
    if (!data || !form.reportValidity()) return;
    const {a, b, histories, same} = data;
    const from = f.from.value, to = f.to.value, budget = f.budget.valueAsNumber;
    try {
      const months = monthWindow(from, to);
      const cents = Math.round(budget * 100);
      const simulations = [
        {...simulate(histories[0], months, cents), label:names[a] + (same ? " 每月" : "")},
        {...simulate(histories[same ? 0 : 1], months, cents, same), label:names[b] + (same ? " 每週" : "")},
      ];
      const metrics = simulations.map((s, index) => {
        const card = node("section"); card.dataset.line = index;
        card.append(node("h3", s.label), node("small", "期末價值"));
        const value = node("p", usd.format(s.value)); value.className = "dca-value";
        const gain = node("p", (s.gain > 0 ? "+" : "") + pct.format(s.gain / s.paid) + " · " + usd.format(s.gain) + " 損益");
        gain.className = "dca-gain"; gain.dataset.gain = s.gain >= 0 ? "positive" : "negative";
        card.append(value, gain);
        const dl = node("dl");
        for (const [label,val] of [["累計投入", usd.format(s.paid)], ["標的最大回撤", pct.format(s.drawdown)], ["最後報價日", s.quoteDate], ["未投入現金", usd.format(s.cash)]]) {
          dl.append(node("dt",label),node("dd",val));
        }
        card.append(dl);
        return card;
      });
      root.querySelector("[data-period]").textContent = from + " → " + to + " · " + months.length + " 個月 · 每月 " + usd.format(budget);
      root.querySelector("[data-metrics]").replaceChildren(...metrics);
      results.hidden = false;
      drawChart(root.querySelector("[data-chart]"),root.querySelector("[data-legend]"),simulations,same);
      setStatus("已更新 " + from + " 至 " + to + " 的比較結果。");
    } catch (error) {
      results.hidden = true;
      setStatus(error.message, true);
    }
  }
  async function refresh() {
    const token = ++revision;
    const same = f.mode.value === "frequency", a = f.assetA.value, b = same ? a : f.assetB.value;
    root.querySelector("[data-second]").hidden = same;
    root.querySelector("[data-first-label]").textContent = same ? "標的" : "標的 A";
    f.assetB.disabled = same;
    data = null;
    ranges = {};
    syncButtons();
    results.hidden = true;
    submit.disabled = true;
    coverage.textContent = "正在確認所選標的有資料的月份。";
    setStatus("");
    try {
      if (!same && a === b) throw new Error("請選兩個不同標的，或改用每月 vs 每週。");
      const histories = await Promise.all([...new Set([a,b])].map(quotesFor));
      if (token !== revision) return;
      ranges = availableRanges(histories, currentMonth());
      if (!ranges.max) throw new Error("兩組設定沒有可比較的完整月份。");
      data = {a, b, histories, same};
      const {from, to} = ranges.max;
      f.from.min = f.to.min = from;
      f.from.max = f.to.max = to;
      if (active || !f.from.value || !f.to.value || f.from.value < from || f.to.value > to) {
        active = ranges[active] ? active : (ranges["1y"] ? "1y" : "max");
        setRange(ranges[active]);
      }
      syncButtons();
      coverage.textContent = "可比較 " + from + " 至 " + to + "，只計完整月份。" +
        (buttons.some(button => button.disabled) ? " 灰色按鈕表示資料不足。" : "");
      run();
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
    if (["mode", "assetA", "assetB"].includes(event.target.name)) {
      void refresh();
      return;
    }
    if (["from", "to"].includes(event.target.name)) {
      active = null;
      syncButtons();
    }
    results.hidden = true;
    setStatus("設定已變更，按「更新比較」重新試算。");
    status.dataset.notice = "true";
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (data) run();
    else void refresh();
  });
  // Native validation is invoked by run(), including after preset clicks.
  form.noValidate = true;
  void refresh();
}

function start(){install(document.querySelector("[data-dca]"));}
start();
if (typeof document$ !== "undefined") document$.subscribe(start);
