"""Yahoo crypto daily bars use UTC dates; never treat today's bar as a close."""
from datetime import datetime, timezone

try:
    from .market_universe import DATA_ASSETS
except ImportError:  # standalone script and MkDocs hook
    from pathlib import Path
    from runpy import run_path

    DATA_ASSETS = run_path(str(Path(__file__).with_name("market_universe.py")))["DATA_ASSETS"]

UTC_DAILY_SYMBOLS = frozenset(row["symbol"] for row in DATA_ASSETS if row["category"] == "crypto")


def utc_daily_date(as_of):
    return as_of.astimezone(timezone.utc).date()


def completed_crypto_history(symbol, history, as_of=None):
    if symbol not in UTC_DAILY_SYMBOLS or history.empty:
        return history
    cutoff = utc_daily_date(as_of or datetime.now(timezone.utc))
    return history[history.index.date < cutoff]
