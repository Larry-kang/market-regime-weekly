import {monthWindow, parseQuotes, simulate} from "./dca-core.js";

const names = {"BTC-USD":"BTC", "ETH-USD":"ETH", QQQ:"QQQ", IBIT:"IBIT"};
const colors = ["#145478", "#9a4219", "#3c4b5d", "#3c4b5d"];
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
  const max = Math.max(1, ...lines.map(l=>Math.max(...l.values)));
  const compact = target.closest(".dca-tool").clientWidth < 480;
  const w = compact ? 420 : 720, h = 300, left = compact ? 62 : 86, right = w - 28, top = 20, bottom = 252;
  const svg = svgElem("svg", {viewBox:"0 0 "+w+" "+h,role:"img","aria-label":"資產價值及累計投入走勢。精確期末金額見上方比較結果。"});
  const number = new Intl.NumberFormat("zh-TW", {notation:"compact",maximumFractionDigits:1});
  for (let i=0;i<=4;i++) {
    const y = bottom - (bottom-top)*i/4;
    svg.append(svgElem("line",{x1:left,x2:right,y1:y,y2:y,stroke:"#c9d6e0"}),
      svgElem("text",{x:left-10,y:y+5,"text-anchor":"end",fill:"#33465d","font-size":17},number.format(max*i/4)));
  }
  const end = results[0].series.at(-1).date;
  for (const [date,x,align] of [[results[0].series[0].date,left,"start"],[end,right,"end"]]) {
    svg.append(svgElem("text",{x,y:h-16,"text-anchor":align,fill:"#33465d","font-size":18},date));
  }
  legend.replaceChildren();
  lines.forEach((line,i)=>{
    const last = line.values.length-1;
    const plot = line.values.map((v,k)=>
      ((left+(right-left)*k/last).toFixed(1)+","+(bottom-(bottom-top)*v/max).toFixed(1))).join(" ");
    svg.append(svgElem("polyline",{points:plot,fill:"none",stroke:colors[i],"stroke-width":2.5,"stroke-dasharray":dashes[i],"vector-effect":"non-scaling-stroke"}));
    const item=node("li",line.label);
    item.dataset.line=i;
    legend.append(item);
  });
  target.replaceChildren(svg);
}

function install(root) {
  if (!root || root.dataset.ready) return;
  root.dataset.ready="true";
  const form=root.querySelector("form"), f=form.elements, results=root.querySelector("[data-results]");
  const status=root.querySelector("[data-status]"), submit=form.querySelector("button");
  const setMode=()=>{
    const same=f.mode.value==="frequency";
    root.querySelector("[data-second]").hidden=same;
    f.assetB.disabled=same;
  };
  const today=new Date(), prev=new Date(Date.UTC(today.getUTCFullYear(),today.getUTCMonth()-1,1));
  const last=prev.toISOString().slice(0,7);
  f.to.value=last;
  f.to.max=last;
  f.from.max=last;
  f.from.min="2016-08";
  f.to.min="2016-08";
  f.from.value=new Date(Date.UTC(prev.getUTCFullYear(),prev.getUTCMonth()-11,1)).toISOString().slice(0,7);
  setMode();
  form.addEventListener("change",()=>{setMode(); if (!submit.disabled && !results.hidden) status.textContent="輸入已變更，請重新執行模擬。";});
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    const same=f.mode.value==="frequency", a=f.assetA.value, b=same?a:f.assetB.value;
    const from=f.from.value,to=f.to.value,budget=f.budget.valueAsNumber;
    results.hidden=true;
    submit.disabled=true;
    try {
      if(!same&&a===b)throw new Error("請選兩個不同的標的。");
      const months=monthWindow(from,to);
      const cents=Math.round(budget*100);
      status.textContent="讀取歷史報價並計算中…";
      const series=await Promise.all([...new Set([a,b])].map(quotesFor));
      const simulations=[
        {...simulate(series[0],months,cents,false),label:names[a]+(same?" 月扣":"")},
        {...simulate(same?series[0]:series[1],months,cents,same),label:names[b]+(same?" 週扣":"")},
      ];
      const metrics=simulations.map(s=>{
        const section=node("section"); section.append(node("h3",s.label));
        const dl=node("dl");
        for(const [label,val] of [["累計投入",usd.format(s.paid)],["期末價值",usd.format(s.value)],["損益",usd.format(s.gain)+"（"+pct.format(s.gain/s.paid)+"，非年化）"],["標的最大回撤",pct.format(s.drawdown)],["期末報價日",s.quoteDate],["未投入現金",usd.format(s.cash)]]) {
          dl.append(node("dt",label),node("dd",val));
        }
        section.append(dl);return section;
      });
      root.querySelector("[data-period]").textContent=from+" 至 "+to+"，共 "+months.length+" 個月；每月 "+usd.format(budget)+"。";
      root.querySelector("[data-metrics]").replaceChildren(...metrics);
      drawChart(root.querySelector("[data-chart]"),root.querySelector("[data-legend]"),simulations,same);
      results.hidden=false;
      status.textContent="模擬完成。";
    }catch(error){
      status.textContent=error.name==="TimeoutError"?"下載歷史報價逾時，請稍後重試。":error.message;
    }finally{
      submit.disabled=false;
    }
  });
}
function start(){install(document.querySelector("[data-dca]"));}
start();
if (typeof document$ !== "undefined") document$.subscribe(start);
