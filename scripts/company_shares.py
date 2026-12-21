"""Periodic SEC share snapshots and offline US equity estimates.

The issuer allowlist is deliberately limited to verified single-class USD common
stock. The SEC concept endpoint aggregates whole-entity facts, not share classes.
"""
import csv
import gzip
import json
import os
import re
import time
from datetime import date, datetime
from math import isfinite
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data" / "company-shares.json"
HISTORY = ROOT / "data" / "market_history"
ISSUERS = {
    "AAPL": ("Apple", "0000320193"),
    "AMZN": ("Amazon", "0001018724"),
    "AVGO": ("Broadcom", "0001730168"),
    "MSFT": ("Microsoft", "0000789019"),
    "NVDA": ("NVIDIA", "0001045810"),
}
TAG = "EntityCommonStockSharesOutstanding"
FORMS = {"10-Q", "10-K", "10-Q/A", "10-K/A"}
AGE = 120
SEC = "https://data.sec.gov/api/xbrl/companyconcept"
NY = ZoneInfo("America/New_York")


def sec_facts(payload, cik, today):
    if not isinstance(payload, dict) or (
        payload.get("cik"), payload.get("taxonomy"), payload.get("tag")
    ) != (int(cik), "dei", TAG):
        return []
    units = payload.get("units")
    rows = units.get("shares") if isinstance(units, dict) else None
    if not isinstance(rows, list):
        return []
    values = {}
    for row in rows:
        try:
            end, filed = date.fromisoformat(row["end"]), date.fromisoformat(row["filed"])
            shares, form, accn = row["val"], row["form"], row["accn"]
            if (row.get("start") or form not in FORMS or type(shares) is not int
                    or not 0 < shares <= 10**13 or not end <= filed <= today
                    or (today-end).days > 2*AGE
                    or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accn)):
                continue
        except (KeyError, TypeError, ValueError):
            continue
        key = (end, filed, accn)
        fact = {"shares": shares, "as_of": end.isoformat(), "filed": filed.isoformat(),
                "form": form, "accession": accn,
                "source": "https://www.sec.gov/Archives/edgar/data/"
                          f"{int(cik)}/{accn.replace('-', '')}/{accn}-index.htm"}
        if (key in values and values[key] != fact):
            return []
        values[key] = fact
    ordered = [values[key] for key in sorted(values, reverse=True)]
    # The endpoint doesn't expose class dimensions. Don't select among
    # conflicting figures reported for the same date and filing day.
    seen = {}
    for fact in ordered:
        day = (fact["as_of"], fact["filed"])
        if day in seen and seen[day] != fact["shares"]:
            return []
        seen[day] = fact["shares"]
    return ordered[:4]


def load_json(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def merge_snapshot(old, new):
    out = dict(old)
    for symbol, facts in new.items():
        if not facts:
            continue
        current = [*old.get(symbol, []), *facts]
        distinct = {}
        for fact in current:
            key = tuple(fact[k] for k in ("as_of", "filed", "accession"))
            # Keep the verified prior version if the same filing unexpectedly changes.
            distinct.setdefault(key, fact)
        out[symbol] = [distinct[key] for key in sorted(distinct, reverse=True)[:4]]
    return out


DEFAULT_USER_AGENT = "MarketRegimeWeekly contact@larrykang.com"


def sec_user_agent():
    return (os.getenv("SEC_USER_AGENT") or DEFAULT_USER_AGENT).strip()


def fetch_concept(cik):
    url = f"{SEC}/CIK{cik}/dei/{TAG}.json"
    with urlopen(Request(url, headers={"User-Agent": sec_user_agent()}), timeout=20) as response:
        return json.loads(response.read(2_000_001))


def refresh(path=SNAPSHOT, fetch=fetch_concept, pause=time.sleep, now=None):
    today = (now or datetime.now(NY)).date()
    snap = load_json(path)
    previous = snap.get("issuers", {})
    updates = {}
    for symbol, (_, cik) in ISSUERS.items():
        try:
            facts = sec_facts(fetch(cik), cik, today)
        except (OSError, ValueError):
            facts = []
        if facts:
            updates[symbol] = facts
        if facts:
            print(f"[ok] {symbol}: {len(facts)} usable filings")
        else:
            print(f"[warning] {symbol}: no valid SEC update; keeping prior data")
        pause(0.6)
    updated = merge_snapshot(previous, updates)
    if updated != previous:
        snap.update({"schema_version": 1, "issuers": updated})
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(snap, ensure_ascii=False, indent=2, sort_keys=True)+"\n",
                       encoding="utf-8")
        tmp.replace(path)
    return len(updates)


def price_basis(symbol, cutoff, root=HISTORY):
    try:
        with gzip.open(root / f"{symbol}.csv.gz", "rt", encoding="utf-8", newline="") as f:
            points = {}
            for row in csv.DictReader(f):
                day = date.fromisoformat(row["Date"])
                if day >= cutoff:
                    continue
                close = float(row["Close"])
                if not isfinite(close) or close <= 0 or day in points:
                    return []
                raw = row.get("Stock Splits")
                split = float(raw) if raw else None
                if split is not None and (not isfinite(split) or split < 0):
                    return []
                points[day] = (close, split)
            return [(d, *points[d]) for d in sorted(points)]
    except (OSError, TypeError, ValueError, KeyError, EOFError):
        return []


def estimate(facts, bars, today, verified_through=""):
    if not bars:
        return None
    last_day, close, _ = bars[-1]
    if not 0 <= (today-last_day).days <= 5 or not (isfinite(close) and close > 0):
        return None
    for f in sorted(facts, key=lambda x:(x["as_of"], x["filed"]), reverse=True):
        shares_day, filed = date.fromisoformat(f["as_of"]), date.fromisoformat(f["filed"])
        # Date-only SEC records cannot prove a filing was public at that day's close.
        if not shares_day <= filed < last_day or not 0 <= (today-shares_day).days <= AGE:
            continue
        window = [(d, split) for d, _, split in bars if shares_day < d <= last_day]
        if any(split not in (None, 0) or
               (split is None and d.isoformat() > verified_through) for d, split in window):
            return None
        usd = close*f["shares"]
        return {"size_usd": usd, "value_date": last_day.isoformat(),
                "shares_date": f["as_of"], "filed": f["filed"], "source": f["source"]}
    return None


if __name__ == "__main__":
    raise SystemExit(0 if refresh() else 1)
