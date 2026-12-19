"""Build versioned performance-ranking slices from the existing local market cache."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
import csv
import gzip
import json
import math

from runpy import run_path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TW_SPECIAL_CLOSURES = run_path(str(HERE / "performance_calendar.py"))["TW_SPECIAL_CLOSURES"]
classify = run_path(str(HERE / "performance_catalog.py"))["classify"]
compare_window = run_path(str(HERE / "performance_engine.py"))["compare_window"]
calendar = run_path(str(HERE / "report_calendar.py"))
NEW_YORK, TPE, is_session = (calendar[name] for name in ("NEW_YORK", "TPE", "is_session"))
MARKETS = {"tw": ("^TWII", "0050.TW", "0050 元大台灣50", "TWD", TPE),
           "us": ("^GSPC", "VOO", "VOO Vanguard S&P 500", "USD", NEW_YORK)}
PERIODS = (1, 3, 5, 10)

def ranking_window(as_of: date, market: str, years: int):
    """Return a common period per exchange, never the still-open local month."""
    calendar_symbol = MARKETS[market][0]
    end = as_of.replace(day=1) - timedelta(days=1)
    begin = date(end.year - years + int(end.month == 12), end.month % 12 + 1, 1)
    sessions, anchors = [], []
    for offset in range((end - begin).days + 1):
        day = begin + timedelta(days=offset)
        iso = day.isoformat()
        if not is_session(calendar_symbol, day) or (market == "tw" and iso in TW_SPECIAL_CLOSURES):
            continue
        if not sessions or sessions[-1][:7] != iso[:7]:
            anchors.append(iso)
        sessions.append(iso)
    return begin.isoformat()[:7], end.isoformat()[:7], sessions, anchors


def _quotes(symbol: str, cache: Path):
    basename = symbol.replace("^", "_").replace("=", "_")
    result = {"price": {}, "adjusted": {}}
    try:
        with gzip.open(cache / (basename + ".csv.gz"), "rt", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                day = row.get("Date") or ""
                try:
                    if date.fromisoformat(day).isoformat() != day:
                        continue
                    close, adjusted = float(row.get("Close") or ""), float(row.get("Adj Close") or "")
                    if not all(math.isfinite(x) and x > 0 for x in (close, adjusted)):
                        continue
                except (ValueError, TypeError):
                    continue
                result["price"][day] = close
                result["adjusted"][day] = adjusted
    except (OSError, EOFError, UnicodeError, csv.Error):
        return {"price": {}, "adjusted": {}}
    return result


def build_slice(as_of: date, market: str, years: int, catalog, histories):
    start, end, sessions, anchors = ranking_window(as_of, market, years)
    _, benchmark, benchmark_label, market_currency, _ = MARKETS[market]
    last = sessions[-1]
    market_rows = [row for row in catalog if row["market"] == market]
    result = {"schema_version": 1, "market": market, "years": years,
              "from": start, "to": end, "valuation_date": last, "variants": {}}
    fx = sorted(histories.get("TWD=X", {}).get("price", {}).items())
    for currency in ("TWD", "USD"):
        for variant in ("adjusted", "price"):
            def calc(symbol):
                return compare_window(histories.get(symbol, {}).get(variant, {}),
                                      sessions, anchors, last, currency, market_currency, fx)

            benchmark_row = None
            try:
                benchmark_row = {"symbol": benchmark, "label": benchmark_label, **calc(benchmark)}
            except ValueError:
                pass
            rows, excluded = [], []
            for row in market_rows:
                identity = {k: row[k] for k in ("symbol", "label", "group", "subtype", "leverage")}
                try:
                    rows.append({**identity, **calc(row["symbol"])})
                except ValueError as error:
                    reason = str(error)
                    excluded.append({**identity, "reason": reason if reason in {"history", "missing_session", "fx"} else "history"})
            result["variants"][f"{currency}-{variant}"] = {
                "benchmark": benchmark_row, "rows": rows, "excluded": excluded,
            }
    return result


def on_files(files, config):
    from mkdocs.structure.files import File

    docs = Path(config["docs_dir"])
    cache = ROOT / "data" / "market_history"
    manifest = json.loads((docs / "data" / "universe.json").read_text(encoding="utf-8"))
    catalog = classify(manifest["assets"])
    symbols = {row["symbol"] for row in catalog} | {"TWD=X", "0050.TW", "VOO"}
    histories = {symbol: _quotes(symbol, cache) for symbol in sorted(symbols)}
    for market, (_, _, _, _, zone) in MARKETS.items():
        as_of = datetime.now(zone).date()
        for years in PERIODS:
            payload = build_slice(as_of, market, years, catalog, histories)
            files.append(File.generated(config, f"data/performance/{market}-{years}.json",
                         content=json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))))
    return files
