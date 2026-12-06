"""Research-only horizon rules. No network, external dependencies, or orders."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
from bisect import bisect_left
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
from statistics import mean, median, quantiles, stdev

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {"BTC": "BTC-USD", "QQQ": "QQQ"}
HORIZONS = {"short": (14, "短期 · 1–2 週"), "medium": (90, "中期 · 1–3 個月"), "long": (365, "長期 · 6–12 個月以上")}
LABELS = {"buy": "買入", "hold": "持有／觀望", "sell": "賣出", "unavailable": "資料不足"}
EVALUATION_START = date(2022, 1, 1)


def load_prices(symbol, root=ROOT, as_of=None):
    rows = []
    with gzip.open(root / "data" / "market_history" / f"{symbol}.csv.gz", "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            day = date.fromisoformat(row["Date"])
            if as_of is not None and day >= as_of:
                continue
            price = float(row["Adj Close"])
            if not isfinite(price) or price <= 0 or (rows and day <= rows[-1][0]):
                raise ValueError(f"Invalid or unordered price: {symbol} {day}")
            rows.append((day, price))
    return rows


def rsi14(closes):
    delta = [right-left for left, right in zip(closes[-15:], closes[-14:])]
    up, down = sum(max(0, x) for x in delta), sum(max(0, -x) for x in delta)
    return 100 * up / (up + down) if up + down else 50.0


def signal(rows, end, horizon):
    closes = [p for _, p in rows[:end+1]]
    close = closes[-1]
    if horizon == "short":
        if len(closes) < 21:
            return "unavailable", "至少需要 21 筆日線"
        ma5, ma20, rsi = mean(closes[-5:]), mean(closes[-20:]), rsi14(closes)
        floor = min(closes[-21:-1])
        label = "sell" if close < floor or (close < ma20 and rsi < 40) else (
            "buy" if close > ma5 > ma20 and 55 <= rsi < 70 else "hold")
        return label, f"收盤 {close:,.2f}；5D {ma5:,.2f}；20D {ma20:,.2f}；RSI(14) {rsi:.1f}；前 20 筆收盤低點 {floor:,.2f}"
    if horizon == "medium":
        if len(closes) < 200:
            return "unavailable", "至少需要 200 筆日線"
        ma50, ma200 = mean(closes[-50:]), mean(closes[-200:])
        slope = (ma50 / mean(closes[-60:-10]) - 1) * 100
        label = "buy" if close > ma50 > ma200 and slope > 0 else (
            "sell" if close < ma50 < ma200 and slope < 0 else "hold")
        return label, f"收盤 {close:,.2f}；50D {ma50:,.2f}；200D {ma200:,.2f}；50D 較 10 筆前 {slope:+.2f}%"
    end_day = rows[end][0]
    monday = end_day - timedelta(days=end_day.weekday())
    weeks = {}
    for day, price in rows[:end+1]:
        if day >= monday:
            break
        weeks[day - timedelta(days=day.weekday())] = price
    w = list(weeks.values())
    if len(w) < 200:
        return "unavailable", "至少需要 200 個已結束的日曆週"
    ma20, ma50, ma200 = (mean(w[-n:]) for n in (20, 50, 200))
    rsi = rsi14(w)
    dist = (close / ma200 - 1) * 100
    label = "buy" if close > ma200 and ma20 > ma50 > ma200 and 50 <= rsi < 70 and dist < 25 else (
        "sell" if close < ma200 and ma20 < ma50 and rsi < 45 else "hold")
    return label, f"收盤 {close:,.2f}；20W／50W／200W {ma20:,.2f}／{ma50:,.2f}／{ma200:,.2f}；週 RSI(14) {rsi:.1f}；200W 乖離 {dist:+.1f}%"


def observations(rows, horizon, start=EVALUATION_START):
    """Fixed cadence; enter next available close, never signal-day close."""
    if not rows:
        return []
    dates = [d for d, _ in rows]
    window_days = HORIZONS[horizon][0]
    end = max(0, bisect_left(dates, start))
    out = []
    while end + 1 < len(rows):
        entry = end + 1
        exit_ = bisect_left(dates, dates[entry] + timedelta(days=window_days))
        if exit_ >= len(rows):
            break
        label, _ = signal(rows, end, horizon)
        if label != "unavailable":
            prices = [p for _, p in rows[entry:exit_+1]]
            peak, worst = prices[0], 0.0
            for price in prices:
                peak = max(peak, price)
                worst = min(worst, (price / peak - 1) * 100)
            out.append((label, (prices[-1] / prices[0] - 1) * 100, worst))
        end = exit_
    return out


def stats(samples):
    outcomes = defaultdict(list)
    for label, change, drawdown in samples:
        for key in (label, "baseline"):
            outcomes[key].append((change, drawdown))
    return {key: {
        "n": len(group), "median_return": median(x for x, _ in group),
        "median_drawdown": median(dd for _, dd in group),
        "iqr": quantiles([x for x, _ in group], n=4, method="inclusive")[::2] if len(group) > 1 else None,
    } for key, group in outcomes.items()}


def risk_context(rows):
    prices = [p for _, p in rows]
    if rows and (rows[-1][0] - rows[0][0]).days >= 364:
        peak = max(p for d, p in rows if d >= rows[-1][0] - timedelta(weeks=52))
    else:
        peak = None
    returns = [b/a-1 for a, b in zip(prices[-273:], prices[-272:])] if len(prices) >= 273 else []
    vol = [stdev(returns[i-20:i]) for i in range(20, len(returns)+1)]
    pct = 100 * sum(x <= vol[-1] for x in vol[:-1]) / (len(vol)-1) if len(vol) > 1 else None
    return {
        "52w_drawdown": (prices[-1] / peak - 1) * 100 if peak else None,
        "20d_vol_percentile": pct,
    }


def evaluate(root=ROOT, as_of=None):
    now = as_of or datetime.now(timezone.utc).date()
    result = {}
    for asset, symbol in ASSETS.items():
        rows = load_prices(symbol, root, now)
        current = rows[-1][0] if rows else None
        # Calendar-day guard tolerates ordinary QQQ weekends/holidays.
        is_stale = not current or (now-current).days > (2 if asset == "BTC" else 5)
        records = {}
        for h in HORIZONS:
            records[h] = {
                "signal": ("unavailable", "行情未更新或無收盤資料") if is_stale else signal(rows, len(rows)-1, h),
                "history": stats(observations(rows, h)),
            }
        result[asset] = {"date": str(current) if current else None, "is_stale": is_stale,
                         "risk": risk_context(rows), "horizons": records}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args()
    print(json.dumps(evaluate(as_of=args.as_of), ensure_ascii=True, indent=2))
