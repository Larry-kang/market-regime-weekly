"""Yahoo BTC/ETH daily bars use UTC dates; never treat today's bar as a close."""
from datetime import datetime, timezone

UTC_DAILY_SYMBOLS = frozenset({"BTC-USD", "ETH-USD"})


def utc_daily_date(as_of):
    return as_of.astimezone(timezone.utc).date()


def completed_crypto_history(symbol, history, as_of=None):
    if symbol not in UTC_DAILY_SYMBOLS or history.empty:
        return history
    cutoff = utc_daily_date(as_of or datetime.now(timezone.utc))
    return history[history.index.date < cutoff]
