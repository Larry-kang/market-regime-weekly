"""Verifiable ETF AUM pipeline (46 US + 23 TW = 69 ETFs) with snapshot fallback.

Sources:
- US ETFs (46): Official issuer pages (SSGA SPY, iShares IVV, NEOS BTCI) and
  Yahoo Finance totalAssets / netAssets (USD-validated).
- Taiwan ETFs (23, incl. .TWO bond ETFs): Official TWSE MIS ETF feed
  (issued beneficiary units x NAV) with TWSE OpenAPI t187ap47_L x STOCK_DAY_ALL
  fallback for TWSE listings, converted to USD via prior-date TWD=X FX.
- Zero fabrication: any ETF without a fresh verifiable figure is emitted under
  pending ("規模待補").
"""
from __future__ import annotations

from calendar import month_abbr
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
from math import isfinite
from pathlib import Path
import re
from runpy import run_path
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).parent
SNAPSHOT = ROOT / "data" / "etf-aum.json"
HISTORY = ROOT / "data" / "market_history"

dates = run_path(str(HERE / "close_date_layout.py"))
model = run_path(str(HERE / "observatory.py"))
universe = run_path(str(HERE / "market_universe.py"))

TWSE_MIS_ETF_URL = "https://mis.twse.com.tw/stock/data/all_etf.txt"
TWSE_ETF_BASIC_URL = "https://openapi.twse.com.tw/v1/opendata/t187ap47_L"
TWSE_TRADES_URL = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"

ISSUER_PAGES = {
    "ivv": ("IVV", "iShares Core S&P 500 ETF", "https://www.ishares.com/us/products/239726/ishares-core-sp-500-etf-ivv"),
    "spy": ("SPY", "SPDR S&P 500 ETF Trust", "https://www.ssga.com/us/en/intermediary/etfs/spdr-sp-500-etf-trust-spy"),
    "btci": ("BTCI", "NEOS Bitcoin High Income ETF", "https://neosfunds.com/btci/"),
}

# Explicit 69-ETF ranking universe: 46 US + 23 TW.
US_ETF_SYMBOLS = (
    "SPY", "VOO", "IVV", "VTI", "QQQ", "VXUS", "BND", "IBIT",
    "GLD", "SLV", "PPLT", "PALL", "CPER", "SMH", "SCHD", "JEPI",
    "JEPQ", "TQQQ", "QLD", "QQQI", "SPYI", "BTCI", "BITU", "BITX",
    "BOXX", "MAGS", "MOAT", "ISPY", "PFF", "QYLD", "YMAG", "NTSD",
    "VT", "VEA", "VWO", "VUG", "VTV", "VIG", "AGG", "TLT",
    "SGOV", "FBTC", "ETHA", "SOXX", "XLK", "XLF",
)

TW_ETF_SYMBOLS = (
    "0050.TW", "0056.TW", "00713.TW", "00878.TW", "00662.TW",
    "0051.TW", "0052.TW", "00692.TW", "006208.TW", "00631L.TW",
    "00646.TW", "00679B.TWO", "00687B.TWO", "00757.TW", "00909.TW",
    "00915.TW", "00919.TW", "00929.TW", "00937B.TWO", "00940.TW",
    "00948B.TWO", "00670L.TW", "00685L.TW",
)

# Strategy Inc. common stock and preferreds are NOT ETFs.
NON_ETF_EXCLUDED = frozenset({"MSTR", "STRC", "STRD", "STRF", "STRK"})

US_ETF_SET = frozenset(US_ETF_SYMBOLS)
TW_ETF_SET = frozenset(TW_ETF_SYMBOLS)
ALL_ETF_SET = US_ETF_SET | TW_ETF_SET

MAX_LIVE_AGE_DAYS = 7
MAX_SNAPSHOT_AGE_DAYS = 30

PENDING_ETF_REASON_ZH = {
    "aum_source_unavailable": "ETF 官方／公開規模暫時無法取得",
    "aum_stale": "ETF 規模資料過舊待更新",
}


def number(value):
    try:
        n = float(str(value).replace(",", "").strip())
    except (ValueError, TypeError):
        return None
    return n if isfinite(n) and n > 0 else None


def roc_date(value):
    if not isinstance(value, str) or len(value) != 7 or not value.isdecimal():
        raise ValueError("Invalid ROC date")
    return date(int(value[:3]) + 1911, int(value[3:5]), int(value[5:]))


def etf_registry() -> list[dict]:
    """Return the exact 69-ETF ranking registry resolved from DATA_ASSETS."""
    by_symbol = {a["symbol"]: a for a in universe["DATA_ASSETS"]}
    entries: list[dict] = []
    for sym in US_ETF_SYMBOLS:
        spec = by_symbol[sym]
        entries.append({
            "key": spec["key"],
            "symbol": sym,
            "label": spec["label"],
            "market": "us",
            "code": sym,
        })
    for sym in TW_ETF_SYMBOLS:
        spec = by_symbol[sym]
        code = sym.split(".")[0]
        entries.append({
            "key": spec["key"],
            "symbol": sym,
            "label": spec["label"],
            "market": "tw",
            "code": code,
        })
    return entries


def fetch_bytes(url: str, max_bytes: int = 15_000_000, retries: int = 4) -> bytes:
    for attempt in range(retries):
        try:
            req = Request(url, headers={"User-Agent": "MarketRegimeWeekly contact@larrykang.com"})
            with urlopen(req, timeout=25) as resp:
                buf = resp.read(max_bytes + 1)
            return buf if len(buf) <= max_bytes else b""
        except (URLError, OSError, ValueError):
            if attempt + 1 < retries:
                time.sleep(0.8 * (attempt + 1))
    return b""


def fetch_json(url: str):
    raw = fetch_bytes(url)
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return None


def _prior_fx(obs_day: date, fx: list[tuple[date, float]]):
    prior = [(d, v) for d, v in fx if 0 < (obs_day - d).days <= 7 and number(v)]
    return max(prior) if prior else None


def parse_tw_mis_etfs(payload, registry: list[dict], fx: list[tuple[date, float]], now: datetime) -> dict[str, dict]:
    """Parse TWSE MIS all_etf.txt (covers both .TW and .TWO ETFs)."""
    if not isinstance(payload, dict) or not isinstance(payload.get("a1"), list):
        return {}
    by_code = {r["code"]: r for r in registry if r["market"] == "tw"}
    today_tw = now.astimezone(ZoneInfo("Asia/Taipei")).date()
    rows: dict[str, dict] = {}
    for grp in payload["a1"]:
        if not isinstance(grp, dict):
            continue
        for item in grp.get("msgArray", []):
            if not isinstance(item, dict):
                continue
            code = str(item.get("a", "")).strip()
            spec = by_code.get(code)
            if not spec or spec["key"] in rows:
                continue
            units = number(item.get("c"))
            nav = number(item.get("f"))
            raw_day = str(item.get("i", "")).strip()
            if not units or not nav or len(raw_day) != 8 or not raw_day.isdecimal():
                continue
            try:
                obs_day = date(int(raw_day[:4]), int(raw_day[4:6]), int(raw_day[6:8]))
            except ValueError:
                continue
            if not (0 <= (today_tw - obs_day).days <= MAX_LIVE_AGE_DAYS):
                continue
            fx_match = _prior_fx(obs_day, fx)
            if not fx_match:
                continue
            fx_day, rate = fx_match
            aum_twd = units * nav
            usd = aum_twd / rate
            if not number(usd):
                continue
            rows[spec["key"]] = {
                "key": spec["key"],
                "label": spec["label"],
                "symbol": spec["symbol"],
                "kind": "etf",
                "market": "tw",
                "size_usd": round(usd, 2),
                "aum_local": round(aum_twd, 2),
                "currency": "TWD",
                "units": round(units, 2),
                "nav": round(nav, 4),
                "value_date": obs_day.isoformat(),
                "fx_date": fx_day.isoformat(),
                "source": TWSE_MIS_ETF_URL,
                "source_label": "證交所／櫃買 ETF 淨值與發行單位",
            }
    return rows


def parse_twse_t187ap47_fallback(t47_payload, trades_payload, registry: list[dict], fx: list[tuple[date, float]], now: datetime) -> dict[str, dict]:
    """Fallback for TWSE-listed ETFs using t187ap47_L units x STOCK_DAY_ALL close."""
    if not isinstance(t47_payload, list) or not isinstance(trades_payload, list):
        return {}
    by_code = {r["code"]: r for r in registry if r["market"] == "tw" and r["symbol"].endswith(".TW")}
    today_tw = now.astimezone(ZoneInfo("Asia/Taipei")).date()
    units_by_code = {}
    for row in t47_payload:
        if not isinstance(row, dict):
            continue
        code = str(row.get("基金代號", "")).strip()
        if code in by_code:
            units_by_code[code] = row
    close_by_code = {}
    for row in trades_payload:
        if not isinstance(row, dict):
            continue
        code = str(row.get("Code", "")).strip()
        if code in by_code:
            close_by_code[code] = row
    rows: dict[str, dict] = {}
    for code in units_by_code.keys() & close_by_code.keys():
        spec = by_code[code]
        try:
            u_day = roc_date(units_by_code[code].get("出表日期", ""))
            c_day = roc_date(close_by_code[code].get("Date", ""))
        except ValueError:
            continue
        units = number(units_by_code[code].get("發行單位數/轉換數"))
        close = number(close_by_code[code].get("ClosingPrice"))
        if not units or not close:
            continue
        if not (0 <= (today_tw - u_day).days <= MAX_LIVE_AGE_DAYS and 0 <= (today_tw - c_day).days <= MAX_LIVE_AGE_DAYS):
            continue
        fx_match = _prior_fx(c_day, fx)
        if not fx_match:
            continue
        fx_day, rate = fx_match
        aum_twd = units * close
        usd = aum_twd / rate
        if not number(usd):
            continue
        rows[spec["key"]] = {
            "key": spec["key"],
            "label": spec["label"],
            "symbol": spec["symbol"],
            "kind": "etf",
            "market": "tw",
            "size_usd": round(usd, 2),
            "aum_local": round(aum_twd, 2),
            "currency": "TWD",
            "units": round(units, 2),
            "nav": round(close, 4),
            "value_date": c_day.isoformat(),
            "shares_date": u_day.isoformat(),
            "fx_date": fx_day.isoformat(),
            "source": TWSE_ETF_BASIC_URL,
            "source_label": "證交所 ETF 發行單位數 × 收盤價",
        }
    return rows


def parse_issuer_html(key: str, html: str, now: datetime) -> dict | None:
    """Parse official issuer HTML pages for IVV, SPY, and BTCI."""
    page = unescape(html)
    today = now.astimezone(dates["market_zone"]("SPY")).date()
    cutoff = dates["cutoff"]("SPY", now)
    if key == "ivv":
        match = re.search(
            r'"name":"Net Assets of Fund","value":"\$([0-9,.]+)","unitText":"USD","valueReference":\{[^{}]*"value":"([A-Z][a-z]{2} [0-9]{1,2}, [0-9]{4})"',
            page,
        )
        if not match:
            return None
        amount, date_text = match.groups()
        try:
            month, day, year = date_text.replace(",", "").split()
            stamp = date(int(year), list(month_abbr).index(month), int(day))
        except ValueError:
            return None
        usd = number(amount)
        if not usd or not (0 <= (today - stamp).days <= 5) or stamp >= cutoff:
            return None
    elif key == "spy":
        match = re.search(
            r'"label":"Assets Under Management","value":"\$[0-9,.]+ M","asOfDate":"[^"]+","asOfDateSimple":"([A-Z][a-z]{2} [0-9]{1,2}, [0-9]{4})","originalValue":"([0-9.]+)"',
            page,
        )
        if not match:
            return None
        date_text, amount = match.groups()
        try:
            month, day, year = date_text.replace(",", "").split()
            stamp = date(int(year), list(month_abbr).index(month), int(day))
        except ValueError:
            return None
        usd = number(amount)
        if not usd or not (0 <= (today - stamp).days <= 5) or stamp >= cutoff:
            return None
    elif key == "btci":
        match = re.search(
            r'Net Assets\s*</td>\s*<td[^>]*>\s*\$([0-9,]+(?:\.[0-9]+)?)\s*</td>',
            page,
            re.IGNORECASE,
        )
        if not match:
            return None
        usd = number(match.group(1))
        if not usd:
            return None
        stamp = min(today, cutoff - timedelta(days=1))
    else:
        return None

    symbol, label, source = ISSUER_PAGES[key]
    return {
        "key": key,
        "label": label,
        "symbol": symbol,
        "kind": "etf",
        "market": "us",
        "size_usd": round(usd, 2),
        "currency": "USD",
        "value_date": stamp.isoformat(),
        "source": source,
        "source_label": "基金發行商",
    }


def parse_yahoo_us_etf(entry: dict, info: dict | None, now: datetime) -> dict | None:
    """Validate and extract USD AUM from Yahoo Finance ticker info."""
    if not isinstance(info, dict):
        return None
    currency = info.get("currency")
    if currency != "USD":
        return None
    raw = info.get("totalAssets")
    if raw is None:
        raw = info.get("netAssets")
    usd = number(raw)
    if not usd:
        return None
    today_us = now.astimezone(dates["market_zone"]("SPY")).date()
    cutoff = dates["cutoff"]("SPY", now)
    obs_day = min(today_us, cutoff - timedelta(days=1))
    return {
        "key": entry["key"],
        "label": entry["label"],
        "symbol": entry["symbol"],
        "kind": "etf",
        "market": "us",
        "size_usd": round(usd, 2),
        "currency": "USD",
        "value_date": obs_day.isoformat(),
        "source": f"https://finance.yahoo.com/quote/{entry['symbol']}/",
        "source_label": "Yahoo Finance",
    }


def _fetch_yahoo_us_info(symbol: str) -> dict | None:
    try:
        import yfinance as yf
        return yf.Ticker(symbol).info
    except Exception:
        return None


def fetch_live_etf_rows(now: datetime) -> dict[str, dict]:
    """Fetch live verifiable AUM for all 69 ETFs (46 US + 23 TW)."""
    registry = etf_registry()
    us_entries = [r for r in registry if r["market"] == "us"]
    fx = model["prices"]("TWD_X", now.astimezone(ZoneInfo("Asia/Taipei")).date() + timedelta(days=1))

    rows: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        tw_mis_future = pool.submit(fetch_json, TWSE_MIS_ETF_URL)
        issuer_futures = {
            key: pool.submit(fetch_bytes, item[2], 5_000_000)
            for key, item in ISSUER_PAGES.items()
        }
        yf_futures = {
            entry["key"]: pool.submit(_fetch_yahoo_us_info, entry["symbol"])
            for entry in us_entries
        }

        # 1. Taiwan 23 ETFs via TWSE MIS all_etf.txt
        tw_mis = tw_mis_future.result()
        rows.update(parse_tw_mis_etfs(tw_mis, registry, fx, now))

        # Secondary TWSE fallback if any .TW ETF missed MIS
        missing_twse = [
            r for r in registry
            if r["market"] == "tw" and r["symbol"].endswith(".TW") and r["key"] not in rows
        ]
        if missing_twse:
            t47 = fetch_json(TWSE_ETF_BASIC_URL)
            trades = fetch_json(TWSE_TRADES_URL)
            for k, v in parse_twse_t187ap47_fallback(t47, trades, registry, fx, now).items():
                rows.setdefault(k, v)

        # 2. US issuer pages first (SPY, IVV, BTCI)
        for key, fut in issuer_futures.items():
            raw = fut.result()
            if raw:
                parsed = parse_issuer_html(key, raw.decode("utf-8", errors="replace"), now)
                if parsed:
                    rows[key] = parsed

        # 3. Yahoo Finance for remaining US ETFs
        for entry in us_entries:
            key = entry["key"]
            if key in rows:
                continue
            info = yf_futures[key].result()
            parsed = parse_yahoo_us_etf(entry, info, now)
            if parsed:
                rows[key] = parsed

    return rows


def load_snapshot(path: Path = SNAPSHOT) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and data.get("schema_version") == 1 else {}
    except (OSError, ValueError):
        return {}


def _valid_snapshot_row(row: dict, entry: dict, now: datetime) -> dict | None:
    if not isinstance(row, dict):
        return None
    usd = number(row.get("size_usd"))
    vdate = row.get("value_date")
    if not usd or not isinstance(vdate, str):
        return None
    try:
        obs_day = date.fromisoformat(vdate)
    except ValueError:
        return None
    today_utc = now.astimezone(timezone.utc).date()
    if (today_utc - obs_day).days > MAX_SNAPSHOT_AGE_DAYS or (obs_day - today_utc).days > 2:
        return None
    out = dict(row)
    out["key"] = entry["key"]
    out["symbol"] = entry["symbol"]
    out["label"] = entry["label"]
    out["kind"] = "etf"
    out["market"] = entry["market"]
    out["size_usd"] = round(usd, 2)
    return out


def resolve_etf_rows(
    now: datetime,
    *,
    live_fetch: bool = False,
    snapshot_path: Path = SNAPSHOT,
    history_root: Path = HISTORY,
) -> tuple[list[dict], list[dict]]:
    """Resolve all 69 ETFs into (ranked_rows, pending_rows) with zero fabrication."""
    registry = etf_registry()
    snap = load_snapshot(snapshot_path)
    snap_funds = snap.get("funds", {}) if isinstance(snap, dict) else {}
    snap_pending = snap.get("pending", {}) if isinstance(snap, dict) else {}
    live_rows = fetch_live_etf_rows(now) if live_fetch else {}

    ranked: list[dict] = []
    pending: list[dict] = []
    for entry in registry:
        key = entry["key"]
        row = live_rows.get(key)
        if row is None:
            row = _valid_snapshot_row(snap_funds.get(key), entry, now)
        if row is not None:
            ranked.append(row)
        else:
            filename = entry["symbol"].replace("^", "_").replace("=", "_") + ".csv.gz"
            reason_code = snap_pending.get(key, "aum_source_unavailable")
            pending.append({
                "key": key,
                "symbol": entry["symbol"],
                "label": entry["label"],
                "kind": "etf",
                "has_daily_history": (history_root / filename).is_file(),
                "reason": PENDING_ETF_REASON_ZH.get(reason_code, "ETF 規模待補"),
            })
    ranked.sort(key=lambda r: (-r["size_usd"], r["key"]))
    pending.sort(key=lambda r: r["symbol"])
    return ranked, pending


def write_snapshot(now: datetime | None = None, path: Path = SNAPSHOT) -> dict:
    """Refresh live ETF AUM and write committed snapshot fallback."""
    now = now or datetime.now(timezone.utc)
    registry = etf_registry()
    existing = load_snapshot(path).get("funds", {})
    live = fetch_live_etf_rows(now)
    funds: dict[str, dict] = {}
    pending: dict[str, str] = {}
    for entry in registry:
        key = entry["key"]
        if key in live:
            funds[key] = live[key]
        else:
            fallback = _valid_snapshot_row(existing.get(key), entry, now)
            if fallback is not None:
                funds[key] = fallback
            else:
                pending[key] = "aum_source_unavailable"
    payload = {
        "schema_version": 1,
        "generated_at": now.isoformat(),
        "currency": "USD",
        "counts": {
            "total": len(registry),
            "ranked": len(funds),
            "pending": len(pending),
            "us_ranked": sum(1 for r in funds.values() if r.get("market") == "us"),
            "tw_ranked": sum(1 for r in funds.values() if r.get("market") == "tw"),
        },
        "funds": dict(sorted(funds.items())),
        "pending": dict(sorted(pending.items())),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    snap = write_snapshot()
    print(json.dumps(snap["counts"], ensure_ascii=False))
