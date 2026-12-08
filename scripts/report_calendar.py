"""Trading-day rules for the public daily report.

A daily report is named for the Taipei weekday it covers (not the time the job
happened to run) and only uses bars that were complete at 14:00 Taipei that day:
TAIEX closes the same day, BTC/ETH use the previous UTC day, and US-listed
series use the previous New York session. The bar cutoff mirrors
``close_date_layout.cutoff`` so report close dates match the homepage.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

import holidays
import pandas as pd

TPE = ZoneInfo("Asia/Taipei")
NEW_YORK = ZoneInfo("America/New_York")
REPORT_TIME = time(14, 0)
UTC_DAILY_SYMBOLS = frozenset({"BTC-USD", "ETH-USD"})
TAIWAN_SYMBOLS = frozenset({"^TWII", "_TWII"})
CORE_SYMBOLS = ("BTC-USD", "^TWII", "^GSPC", "QQQ")
MAX_LAG_SESSIONS = 1


def default_report_date(now: datetime) -> date:
    """Latest Mon-Fri Taipei date whose 14:00 report time has passed."""
    local = now.astimezone(TPE)
    day = local.date() if local.time() >= REPORT_TIME else local.date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def parse_report_date(text: str) -> date:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text or ""):
        raise ValueError(f"invalid report date: {text!r}")
    day = date.fromisoformat(text)
    if day.weekday() >= 5:
        raise ValueError(f"daily reports cover weekdays only: {text}")
    return day


def report_as_of(day: date) -> datetime:
    return datetime.combine(day, REPORT_TIME, tzinfo=TPE)


def _market_zone(symbol: str):
    if symbol in UTC_DAILY_SYMBOLS:
        return timezone.utc
    return TPE if symbol in TAIWAN_SYMBOLS else NEW_YORK


def bar_cutoff(symbol: str, day: date) -> date:
    """Exclusive bar date for the report day (same rule as the homepage)."""
    local = report_as_of(day).astimezone(_market_zone(symbol))
    if symbol in UTC_DAILY_SYMBOLS:
        return local.date()
    after = time(13, 35) if symbol in TAIWAN_SYMBOLS else time(18)
    return local.date() + timedelta(days=local.time() >= after)


def last_allowed_bar(symbol: str, day: date) -> date:
    return bar_cutoff(symbol, day) - timedelta(days=1)


def cap_history(symbol: str, history: pd.DataFrame, day: date) -> pd.DataFrame:
    if history.empty:
        return history
    return history[history.index.date < bar_cutoff(symbol, day)]


@lru_cache(maxsize=None)
def _closed(market: str, year: int) -> frozenset[date]:
    return frozenset(holidays.financial_holidays(market, years=year))


def is_session(symbol: str, day: date) -> bool:
    if symbol in UTC_DAILY_SYMBOLS:
        return True
    if day.weekday() >= 5:
        return False
    market = "XTAI" if symbol in TAIWAN_SYMBOLS else "NYSE"
    return day not in _closed(market, day.year)


def expected_close(symbol: str, day: date) -> date:
    """Most recent session that should be complete for the report day."""
    candidate = last_allowed_bar(symbol, day)
    while not is_session(symbol, candidate):
        candidate -= timedelta(days=1)
    return candidate


def trading_day_lag(symbol: str, actual: date, expected: date) -> int:
    lag, cursor = 0, actual + timedelta(days=1)
    while cursor <= expected:
        lag += is_session(symbol, cursor)
        cursor += timedelta(days=1)
    return lag


def freshness_problems(close_dates: dict[str, date | None], day: date) -> list[str]:
    """Core assets whose latest close lags more than one trading session."""
    problems = []
    for symbol in CORE_SYMBOLS:
        expected = expected_close(symbol, day)
        actual = close_dates.get(symbol)
        if actual is None:
            problems.append(f"{symbol}: no completed close (expected {expected})")
            continue
        lag = trading_day_lag(symbol, actual, expected)
        if lag > MAX_LAG_SESSIONS:
            problems.append(f"{symbol}: latest close {actual}, expected {expected} ({lag} sessions behind)")
    return problems


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Print the daily report date (Asia/Taipei)")
    parser.add_argument("--report-date", default="", help="explicit YYYY-MM-DD (validated)")
    args = parser.parse_args(argv)
    try:
        day = parse_report_date(args.report_date) if args.report_date else default_report_date(datetime.now(TPE))
    except ValueError as exc:
        print(f"[report-date] ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
    print(day.isoformat())


if __name__ == "__main__":
    main()
