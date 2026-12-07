"""Completed bar cutoffs for the website's cached indicators."""
from datetime import time, timedelta, timezone
from pathlib import Path
from runpy import run_path
from zoneinfo import ZoneInfo

model = run_path(str(Path(__file__).with_name("observatory.py")))
crypto = run_path(str(Path(__file__).with_name("crypto_close.py")))
UTC_DAILY_SYMBOLS = crypto["UTC_DAILY_SYMBOLS"]


def market_zone(symbol):
    if symbol in UTC_DAILY_SYMBOLS:
        return timezone.utc
    return ZoneInfo("Asia/Taipei" if symbol in {"^TWII", "_TWII"} else "America/New_York")


def cutoff(symbol, now):
    """Exclusive local bar date; never publish an in-progress UTC crypto candle."""
    local = now.astimezone(market_zone(symbol))
    if symbol in UTC_DAILY_SYMBOLS:
        return local.date()
    after = time(13, 35) if symbol in {"^TWII", "_TWII"} else time(18)
    return local.date() + timedelta(days=local.time() >= after)


def is_stale(symbol, now, day):
    limit = 2 if symbol in UTC_DAILY_SYMBOLS else 5
    return (now.astimezone(market_zone(symbol)).date() - day).days > limit


def close_as_of(symbol, now, read=None):
    read = model["prices"] if read is None else read
    rows = read(symbol, cutoff(symbol, now))
    if not rows:
        return None
    day, price = rows[-1]
    return day, price, is_stale(symbol, now, day)
