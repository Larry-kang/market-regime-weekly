"""Read-only indicators for the observatory; independent of market collection."""
import csv
import gzip
import json
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
from statistics import mean, stdev
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1] / "data" / "market_history"
FNG_URL = "https://api.alternative.me/fng/?limit=30"
FNG_SOURCE = "https://alternative.me/crypto/fear-and-greed-index/"
FNG_LABELS = {"Extreme Fear": "極度恐懼", "Fear": "恐懼", "Neutral": "中性",
              "Greed": "貪婪", "Extreme Greed": "極度貪婪"}


def prices(symbol, today, root=ROOT, *, field="Adj Close"):
    try:
        with gzip.open(root / f"{symbol}.csv.gz", "rt", encoding="utf-8", newline="") as f:
            out = {}
            for row in csv.DictReader(f):
                day = date.fromisoformat(row["Date"])
                if day >= today:
                    continue
                p = float(row[field])
                if p <= 0 or not isfinite(p) or day in out:
                    return []
                out[day] = p
            return sorted(out.items())
    except (OSError, ValueError, KeyError, TypeError, EOFError):
        return []


def pct(price, ref):
    return 100 * (price / ref - 1)


def describe(rows, today, max_age):
    if not rows or (today - rows[-1][0]).days > max_age:
        return None
    day, price = rows[-1]
    closes = [p for _, p in rows]
    ma = {n: mean(closes[-n:]) for n in (5, 20, 50, 200) if len(closes) >= n}
    weeks = {}
    monday = day - timedelta(days=day.weekday())
    for d, p in rows:
        if d < monday:
            weeks[d - timedelta(days=d.weekday())] = p
    weekly = list(weeks.values())
    lookback = day - timedelta(weeks=52)
    peak = max(p for d, p in rows if d >= lookback) if rows[0][0] <= lookback else None
    vol_rank = None
    if len(closes) >= 273:
        returns = [b / a - 1 for a, b in zip(closes[-273:], closes[-272:])]
        vols = [stdev(returns[i-20:i]) for i in range(20, len(returns) + 1)]
        vol_rank = 100 * sum(x <= vols[-1] for x in vols[:-1]) / 252
    return {"date": day, "short": (pct(price, ma[20]), pct(ma[5], ma[20])) if 20 in ma else None,
            "medium": (pct(price, ma[50]), pct(ma[50], ma[200])) if 200 in ma else None,
            "long": (pct(price, mean(weekly[-200:])), None) if len(weekly) >= 200 else None,
            "drawdown": pct(price, peak) if peak is not None else None, "vol_rank": vol_rank}


def vix_context(rows, today):
    if len(rows) < 253 or (today - rows[-1][0]).days > 5:
        return None
    day, value = rows[-1]
    return day, value, 100 * sum(old <= value for _, old in rows[-253:-1]) / 252


def parse_fng(payload, today):
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return []
    if not isinstance(payload.get("metadata"), dict) or payload["metadata"].get("error") is not None:
        return []
    by_day = {}
    for row in payload["data"]:
        try:
            stamp = datetime.fromtimestamp(int(row["timestamp"]), timezone.utc).date()
            value = int(str(row["value"]))
            label = FNG_LABELS[row["value_classification"]]
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
        if 0 <= value <= 100 and 0 <= (today - stamp).days < 30:
            if stamp in by_day and by_day[stamp] != (value, label):
                return []
            by_day[stamp] = (value, label)
    return [(day, *pair) for day, pair in sorted(by_day.items())]


def fetch_fng(today, opener=urlopen):
    try:
        request = Request(FNG_URL, headers={"User-Agent": "MarketObservatory/1.0 (GitHub Pages build)"})
        with opener(request, timeout=5) as response:
            body = response.read(65537)
            if len(body) > 65536:
                return []
        return parse_fng(json.loads(body), today)
    except (OSError, ValueError, EOFError):
        return []
