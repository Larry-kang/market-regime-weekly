"""Periodic SEC share snapshots and offline US equity estimates.

Covers the deduplicated US equity universe (S&P 500 + Nasdaq-100 + core/DCA US
equities) with strict multi-class and cross-listing deduplication:
- Secondary share classes sharing a CIK (e.g. GOOG->GOOGL, FOX->FOXA, NWS->NWSA)
  are excluded from ISSUERS so each company is ranked at most once.
- Cross-listed ADRs whose underlying company is already ranked in another market
  (TSM -> 2330.TW) are excluded to prevent double-counting.
- Share counts use official SEC EDGAR 10-K/10-Q XBRL facts in strict priority:
  1. dei:EntityCommonStockSharesOutstanding (cover-page point-in-time total)
  2. us-gaap:CommonStockSharesOutstanding (balance-sheet point-in-time total)
  3. us-gaap:WeightedAverageNumberOfSharesOutstandingBasic (quarterly basic
     weighted-average total across all share classes for multi-class US filers,
     excluding unequal-economic-ratio structures like BRK-B).
- Foreign private issuers (20-F) or special structures without clean SEC totals
  are recorded under 'pending' with explicit reasons rather than fabricating data.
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
from runpy import run_path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data" / "company-shares.json"
HISTORY = ROOT / "data" / "market_history"

# Secondary share classes that share an SEC CIK with a primary listing.
DUPLICATE_SHARE_CLASSES = {
    "GOOG": "GOOGL",
    "FOX": "FOXA",
    "NWS": "NWSA",
}

# Cross-listed ADRs already ranked via their home-market primary listing.
CROSS_LISTED_EXCLUDED = {
    "TSM": "2330.TW",
}

# Issuers whose WeightedAverageNumberOfSharesOutstandingBasic is reported in
# non-1:1 share-class equivalents (e.g. BRK-B is 1/1500th of Class A).
WAVG_EXCLUDED = frozenset({"BRK-B"})


def build_issuers() -> dict[str, tuple[str, str]]:
    """Build canonical US issuer map (symbol -> (label, 10-digit CIK)) from universe registries."""
    universe = run_path(str(Path(__file__).with_name("market_universe.py")))
    assets = universe["load_universe_registry"]()
    issuers: dict[str, tuple[str, str]] = {}
    seen_ciks: dict[str, str] = {}
    for spec in assets:
        if spec.get("category") != "equity" and spec.get("symbol") != "MSTR":
            continue
        symbol = spec["symbol"]
        if symbol in DUPLICATE_SHARE_CLASSES or symbol in CROSS_LISTED_EXCLUDED:
            continue
        cik = str(spec.get("cik") or "").strip()
        if not re.fullmatch(r"\d{10}", cik):
            continue
        if cik in seen_ciks:
            continue
        seen_ciks[cik] = symbol
        issuers[symbol] = (spec["label"], cik)
    return issuers


ISSUERS = build_issuers()
TAG = "EntityCommonStockSharesOutstanding"
GAAP_SHARES_TAG = "CommonStockSharesOutstanding"
WAVG_BASIC_TAG = "WeightedAverageNumberOfSharesOutstandingBasic"
FORMS = {"10-Q", "10-K", "10-Q/A", "10-K/A"}
AGE = 120
SEC = "https://data.sec.gov/api/xbrl/companyconcept"
NY = ZoneInfo("America/New_York")
DEFAULT_USER_AGENT = "MarketRegimeWeekly contact@larrykang.com"
RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}


def sec_facts(payload, cik, today, taxonomy="dei", tag=TAG):
    if not isinstance(payload, dict) or (
        payload.get("cik"), payload.get("taxonomy"), payload.get("tag")
    ) != (int(cik), taxonomy, tag):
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
                    or (today - end).days > 2 * AGE
                    or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accn)):
                continue
        except (KeyError, TypeError, ValueError):
            continue
        key = (end, filed, accn)
        fact = {"shares": shares, "as_of": end.isoformat(), "filed": filed.isoformat(),
                "form": form, "accession": accn,
                "source": "https://www.sec.gov/Archives/edgar/data/"
                          f"{int(cik)}/{accn.replace('-', '')}/{accn}-index.htm"}
        if taxonomy != "dei":
            fact["basis"] = f"{taxonomy}:{tag}"
        if (key in values and values[key] != fact):
            return []
        values[key] = fact
    ordered = [values[key] for key in sorted(values, reverse=True)]
    seen = {}
    for fact in ordered:
        day = (fact["as_of"], fact["filed"])
        if day in seen and seen[day] != fact["shares"]:
            return []
        seen[day] = fact["shares"]
    return ordered[:4]


def wavg_basic_facts(payload, cik, today):
    """Extract unambiguous recent quarterly/annual basic weighted-average shares."""
    if not isinstance(payload, dict) or (
        payload.get("cik"), payload.get("taxonomy"), payload.get("tag")
    ) != (int(cik), "us-gaap", WAVG_BASIC_TAG):
        return []
    units = payload.get("units")
    rows = units.get("shares") if isinstance(units, dict) else None
    if not isinstance(rows, list):
        return []
    by_key = {}
    for row in rows:
        try:
            start = date.fromisoformat(row["start"])
            end = date.fromisoformat(row["end"])
            filed = date.fromisoformat(row["filed"])
            shares, form, accn = row["val"], row["form"], row["accn"]
            if (form not in FORMS or type(shares) is not int
                    or not 0 < shares <= 10**13 or not start < end <= filed <= today
                    or (today - end).days > 2 * AGE
                    or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accn)):
                continue
            span = (end - start).days
            if span > 380:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        key = (end, -span, filed, accn)
        fact = {
            "shares": shares,
            "as_of": end.isoformat(),
            "filed": filed.isoformat(),
            "form": form,
            "accession": accn,
            "basis": f"us-gaap:{WAVG_BASIC_TAG}",
            "source": "https://www.sec.gov/Archives/edgar/data/"
                      f"{int(cik)}/{accn.replace('-', '')}/{accn}-index.htm",
        }
        if key in by_key and by_key[key] != fact:
            return []
        by_key[key] = fact
    if not by_key:
        return []
    # Pick shortest reporting span per (end, filed), ordered newest first.
    ordered = []
    seen_day = {}
    for key in sorted(by_key, reverse=True):
        fact = by_key[key]
        day = (fact["as_of"], fact["filed"])
        if day in seen_day:
            if key[1] == seen_day[day][0] and fact["shares"] != seen_day[day][1]:
                return []
            continue
        seen_day[day] = (key[1], fact["shares"])
        ordered.append(fact)
    return ordered[:4]


def classify_sec_failure(payload, cik, today) -> str:
    """Return a transparent reason when SEC XBRL yields no unambiguous recent count."""
    if payload is None:
        return "sec_concept_unavailable"
    if not isinstance(payload, dict) or (
        payload.get("cik"), payload.get("taxonomy"), payload.get("tag")
    ) != (int(cik), "dei", TAG):
        return "sec_concept_unavailable"
    units = payload.get("units")
    rows = units.get("shares") if isinstance(units, dict) else None
    if not isinstance(rows, list) or not rows:
        return "sec_concept_unavailable"
    recent = []
    for row in rows:
        try:
            end, filed = date.fromisoformat(row["end"]), date.fromisoformat(row["filed"])
            shares, form, accn = row["val"], row["form"], row["accn"]
            if (row.get("start") or form not in FORMS or type(shares) is not int
                    or not 0 < shares <= 10**13 or not end <= filed <= today
                    or (today - end).days > 2 * AGE
                    or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accn)):
                continue
            recent.append((end, filed, shares))
        except (KeyError, TypeError, ValueError):
            continue
    if not recent:
        return "sec_stale_or_no_recent_10k_10q"
    return "sec_multiclass_or_ambiguous"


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
            distinct.setdefault(key, fact)
        out[symbol] = [distinct[key] for key in sorted(distinct, reverse=True)[:4]]
    return out


def sec_user_agent():
    return (os.getenv("SEC_USER_AGENT") or DEFAULT_USER_AGENT).strip()


def fetch_concept(cik, taxonomy="dei", tag=TAG, retries=4, sleep=time.sleep):
    """Fetch an SEC EDGAR XBRL companyconcept JSON with 429/5xx backoff.

    Returns None on HTTP 404 (concept absent, e.g. 20-F foreign private issuers).
    """
    url = f"{SEC}/CIK{cik}/{taxonomy}/{tag}.json"
    last_err = None
    for attempt in range(retries):
        try:
            req = Request(url, headers={"User-Agent": sec_user_agent(), "Accept-Encoding": "identity"})
            with urlopen(req, timeout=20) as response:
                return json.loads(response.read(2_000_001))
        except HTTPError as exc:
            if exc.code == 404:
                return None
            last_err = exc
            if exc.code in RETRYABLE_HTTP_CODES and attempt + 1 < retries:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    delay = float(retry_after) if retry_after is not None else 0.5 * (2 ** attempt)
                except ValueError:
                    delay = 0.5 * (2 ** attempt)
                sleep(max(0.0, min(delay, 10.0)))
                continue
            raise
        except (URLError, OSError, ValueError) as exc:
            last_err = exc
            if attempt + 1 < retries:
                sleep(0.5 * (2 ** attempt))
                continue
            raise
    if last_err:
        raise last_err
    return None


def _has_fresh(facts, today) -> bool:
    return any((today - date.fromisoformat(f["as_of"])).days <= AGE for f in facts)


def refresh(path=SNAPSHOT, fetch=fetch_concept, pause=time.sleep, now=None):
    today = (now or datetime.now(NY)).date()
    snap = load_json(path)
    previous = snap.get("issuers", {})
    updates = {}
    pending = {}
    supports_tax = fetch is fetch_concept
    for symbol, (_, cik) in sorted(ISSUERS.items()):
        payload = None
        fetch_failed = False
        facts = []
        try:
            payload = fetch(cik)
            if payload is not None:
                facts = sec_facts(payload, cik, today)
        except (OSError, ValueError):
            fetch_failed = True
        pause(0.15)

        if supports_tax and not _has_fresh(facts, today):
            # Fallback 1: balance-sheet us-gaap:CommonStockSharesOutstanding
            try:
                p_gaap = fetch(cik, taxonomy="us-gaap", tag=GAAP_SHARES_TAG)
                f_gaap = sec_facts(p_gaap, cik, today, taxonomy="us-gaap", tag=GAAP_SHARES_TAG) if p_gaap else []
                if _has_fresh(f_gaap, today):
                    facts = f_gaap
            except (OSError, ValueError):
                pass
            pause(0.13)

        if supports_tax and not _has_fresh(facts, today) and symbol not in WAVG_EXCLUDED:
            # Fallback 2: income-statement us-gaap:WeightedAverageNumberOfSharesOutstandingBasic
            try:
                p_wavg = fetch(cik, taxonomy="us-gaap", tag=WAVG_BASIC_TAG)
                f_wavg = wavg_basic_facts(p_wavg, cik, today) if p_wavg else []
                if _has_fresh(f_wavg, today):
                    facts = f_wavg
            except (OSError, ValueError):
                pass
            pause(0.13)

        if facts:
            updates[symbol] = facts
            if not _has_fresh(facts, today):
                pending[symbol] = "sec_stale_or_no_recent_10k_10q"
            print(f"[ok] {symbol}: {len(facts)} usable filings")
        else:
            reason = "sec_fetch_error" if fetch_failed else (
                "sec_multiclass_unequal_ratio" if symbol in WAVG_EXCLUDED else classify_sec_failure(payload, cik, today)
            )
            if symbol not in previous:
                pending[symbol] = reason
            print(f"[warning] {symbol}: {reason}; keeping prior data if any")

    updated = merge_snapshot(previous, updates)
    updated = {sym: facts for sym, facts in updated.items() if sym in ISSUERS}
    excluded = {
        "duplicate_share_classes": dict(sorted(DUPLICATE_SHARE_CLASSES.items())),
        "cross_listed": dict(sorted(CROSS_LISTED_EXCLUDED.items())),
    }
    new_snap = dict(snap)
    new_snap.update({
        "schema_version": 1,
        "issuers": updated,
        "pending": dict(sorted(pending.items())),
        "excluded": excluded,
    })
    if new_snap != snap:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(new_snap, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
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
    if not 0 <= (today - last_day).days <= 5 or not (isfinite(close) and close > 0):
        return None
    for f in sorted(facts, key=lambda x: (x["as_of"], x["filed"]), reverse=True):
        shares_day, filed = date.fromisoformat(f["as_of"]), date.fromisoformat(f["filed"])
        if not shares_day <= filed < last_day or not 0 <= (today - shares_day).days <= AGE:
            continue
        window = [(d, split) for d, _, split in bars if shares_day < d <= last_day]
        if any(split not in (None, 0) or
               (split is None and d.isoformat() > verified_through) for d, split in window):
            return None
        usd = close * f["shares"]
        return {"size_usd": usd, "value_date": last_day.isoformat(),
                "shares_date": f["as_of"], "filed": f["filed"], "source": f["source"]}
    return None


if __name__ == "__main__":
    raise SystemExit(0 if refresh() else 1)
