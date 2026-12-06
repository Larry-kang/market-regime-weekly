const DAY = 86400000;

function utc(date) {
  return Date.parse(date + "T00:00:00Z");
}
function iso(time) {
  return new Date(time).toISOString().slice(0, 10);
}

export function parseQuotes(csv) {
  const [header, ...lines] = csv.trim().split(/\r?\n/);
  const cols = header.replace(/^\uFEFF/, "").split(",");
  const d = cols.indexOf("Date"), p = cols.indexOf("Adj Close");
  if (d < 0 || p < 0) throw new Error("資料缺少日期或調整後收盤價。");
  const rows = new Map();
  for (const line of lines) {
    const parts = line.split(",");
    const date = parts[d], price = Number(parts[p]);
    if (/^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(utc(date)) && Number.isFinite(price) && price > 0) {
      rows.set(date, price);
    }
  }
  if (!rows.size) throw new Error("沒有可用的歷史報價。");
  return [...rows].sort(([a], [b]) => a.localeCompare(b));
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
    if (months.length > 120) throw new Error("最多比較 120 個月。");
    start = after;
  }
  return months;
}

export function simulate(quotes, months, monthlyCents, weekly = false) {
  if (!months.length || !Number.isSafeInteger(monthlyCents) || monthlyCents < 5) {
    throw new Error("每月投入至少 US$0.05，且只能到小數第二位。");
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
  for (const {start, after} of months) {
    const dates = selected.filter(([date]) => date >= iso(start) && date < iso(after));
    if (!dates.length) throw new Error(iso(start).slice(0, 7) + " 缺少整月報價，無法公平比較。");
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
