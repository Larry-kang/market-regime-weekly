"""Publication cutoff for daily equity bars, using each exchange's local time."""
from datetime import time, timedelta

try:
    from .crypto_close import UTC_DAILY_SYMBOLS, completed_crypto_history, utc_daily_date
    from .market_universe import DATA_ASSETS
    from .report_calendar import NEW_YORK, TPE, is_session
except ImportError:  # direct script execution
    from crypto_close import UTC_DAILY_SYMBOLS, completed_crypto_history, utc_daily_date
    from market_universe import DATA_ASSETS
    from report_calendar import NEW_YORK, TPE, is_session

US_INDEX_SYMBOLS = frozenset({"^GSPC", "^NDX"})
US_EQUITY_SYMBOLS = US_INDEX_SYMBOLS | frozenset(
    spec["symbol"]
    for spec in DATA_ASSETS
    if not any(c in spec["symbol"] for c in ".^=")
    and (spec["category"] in {"equity", "strategy_security"} or
         spec["category"].startswith("btc_") or spec["category"].endswith("_etf"))
)


def expected_completed_close(symbol, as_of):
    """Latest eligible date for a supported market, or None for other series."""
    if symbol in UTC_DAILY_SYMBOLS:
        return utc_daily_date(as_of) - timedelta(days=1)
    if symbol in {"^TWII", "_TWII"} or symbol.endswith((".TW", ".TWO")):
        zone, cutoff, calendar_symbol = TPE, time(13, 35), "^TWII"
    elif symbol in US_EQUITY_SYMBOLS:
        # The extra hour allows the daily source to settle. On early-close days
        # we intentionally keep this later publication window as well.
        zone, cutoff, calendar_symbol = NEW_YORK, time(17), "QQQ"
    else:
        return None

    local = as_of.astimezone(zone)
    day = local.date() - timedelta(days=local.time() < cutoff)
    while not is_session(calendar_symbol, day):
        day -= timedelta(days=1)
    return day


def completed_equity_history(symbol, history, as_of):
    if history.empty or symbol in UTC_DAILY_SYMBOLS:
        return history
    expected = expected_completed_close(symbol, as_of)
    return history if expected is None else history[history.index.date <= expected]


def completed_daily_history(symbol, history, as_of):
    return completed_equity_history(
        symbol, completed_crypto_history(symbol, history, as_of), as_of
    )
