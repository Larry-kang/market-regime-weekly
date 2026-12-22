"""Restore documented, dated TWSE raw observations after a vendor refresh."""
from datetime import date
from decimal import Decimal
from functools import lru_cache
import json
import math
from pathlib import Path

import pandas as pd

try:
    from .equity_close import expected_completed_close
except ImportError:  # direct script execution
    from equity_close import expected_completed_close


REGISTRY = Path(__file__).resolve().parents[1] / "data" / "market_history" / "twse-official-corrections.json"
RAW_PRICES = ("Open", "High", "Low", "Close")


@lru_cache(maxsize=1)
def _corrections():
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    if registry["version"] != 1:
        raise ValueError("Unsupported TWSE correction registry version")
    records = {}
    for row in registry["records"]:
        day = date.fromisoformat(row["date"])
        previous = date.fromisoformat(row["previous_date"])
        symbol = row["symbol"]
        code, _, exchange = symbol.partition(".")
        source = (
            "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY"
            f"?date={day:%Y%m%d}&stockNo={code}&response=json"
        )
        prices = {key: Decimal(row[key.lower()]) for key in RAW_PRICES}
        o, h, low, close = prices.values()
        previous_close = Decimal(row["previous_close"])
        change = Decimal(row["change"])
        if not (
            exchange == "TW" and code.isascii() and code.isdigit()
            and row["provider_date"] == f"{day.year - 1911}/{day:%m/%d}"
            and row["source_url"] == source
            and 0 < (day - previous).days <= 7
            and all(p.is_finite() and p > 0 for p in (*prices.values(), previous_close))
            and low <= min(o, close) <= max(o, close) <= h
            and type(row["volume"]) is int and row["volume"] > 0
            and change.is_finite() and close - change == previous_close
            and row["corporate_action"] is False
            and day not in records.get(symbol, {})
        ):
            raise ValueError(f"Invalid TWSE correction: {symbol} {day}")
        raw = {key: float(value) for key, value in prices.items()}
        raw["Volume"] = row["volume"]
        records.setdefault(symbol, {})[day] = (raw, pd.Timestamp(previous), float(previous_close))
    return records


def _adjusted(frame, day):
    if day not in frame.index or "Adj Close" not in frame.columns:
        return None
    value = frame.at[day, "Adj Close"]
    return float(value) if pd.notna(value) and math.isfinite(value) and value > 0 else None


def restore_official_rows(symbol, combined, fresh, as_of, *, require_coverage=False):
    """Preserve raw OHLCV, letting the vendor determine the adjustment basis."""
    records = _corrections().get(symbol)
    if not records or combined.empty:
        return combined
    latest_completed = expected_completed_close(symbol, as_of)
    corrected = combined.copy()
    start = combined.index[0].date()
    updated = False
    for day, (raw, previous, previous_close) in records.items():
        if day > latest_completed:
            continue
        if day < start:
            if require_coverage:
                raise RuntimeError(f"{symbol}: full history starts after TWSE {day}")
            continue
        target = pd.Timestamp(day)
        # Use the latest vendor adjustment when observed. When the vendor
        # omitted this session, its exactly matching previous session supplies
        # the factor, but only for verified non-corporate-action dates.
        adjusted = _adjusted(fresh, target)
        if adjusted is None:
            prior = _adjusted(fresh, previous)
            if prior is not None:
                adjusted = raw["Close"] * prior / previous_close
            else:
                adjusted = _adjusted(combined, target)
                if adjusted is None:
                    prior = _adjusted(combined, previous)
                    if prior is not None:
                        adjusted = raw["Close"] * prior / previous_close
        if adjusted is None:
            raise RuntimeError(f"{symbol}: TWSE {day} lacks vendor adjustment context")
        for key, value in raw.items():
            corrected.loc[target, key] = value
        corrected.loc[target, "Adj Close"] = adjusted
        updated = True
    return corrected.sort_index() if updated else combined
