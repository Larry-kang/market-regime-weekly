"""Bounded USD spot daily candle fallback for the BTC market-data updater."""
from datetime import date, timedelta
from math import isfinite
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd


COINBASE_BTC_DAILY = "https://api.exchange.coinbase.com/products/BTC-USD/candles"
COINBASE_SOURCE = "Coinbase Exchange"
BTC_SYMBOL = "BTC-USD"
LOOKBACK_DAYS = 7
MAX_OVERLAP_CLOSE_DEVIATION = 0.01


def missing_recent_closes(history: pd.DataFrame, expected: date) -> pd.DatetimeIndex:
    if history.empty:
        return pd.DatetimeIndex([])
    start = max(history.index[0].date(), expected - timedelta(days=LOOKBACK_DAYS - 1))
    return pd.date_range(start, expected, freq="D").difference(history.index)


def download_coinbase_btc_daily(start: date, expected: date) -> pd.DataFrame:
    # Coinbase may include candles before "start" or at the right-hand edge.
    query = urlencode({
        "granularity": 86400,
        "start": f"{start.isoformat()}T00:00:00Z",
        "end": f"{(expected + timedelta(days=1)).isoformat()}T00:00:00Z",
    })
    request = Request(f"{COINBASE_BTC_DAILY}?{query}", headers={
        "Accept": "application/json",
        "User-Agent": "Larry-Market-Observation/1.0",
    })
    with urlopen(request, timeout=8) as response:
        result = json.load(response)
    if not isinstance(result, list):
        raise ValueError("invalid Coinbase candle response")

    rows = {}
    for item in result:
        if not isinstance(item, list) or len(item) != 6:
            raise ValueError("invalid Coinbase candle tuple")
        stamp, low, high, open_, close, _volume = item
        if not isinstance(stamp, int) or stamp % 86400 != 0:
            raise ValueError("Coinbase daily candle is not on a UTC daily boundary")
        day = pd.Timestamp(stamp, unit="s")
        if not start <= day.date() <= expected:
            continue
        o, h, l, c = (float(v) for v in (open_, high, low, close))
        if not all(isfinite(v) and v > 0 for v in (o, h, l, c)) or not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError("invalid Coinbase OHLC values")
        if day in rows:
            raise ValueError("duplicate UTC Coinbase candle")
        # Venue volume must not be compared with Yahoo's aggregate volume.
        rows[day] = (o, h, l, c, c, float("nan"), COINBASE_SOURCE)
    if not rows:
        raise ValueError("no Coinbase candles in requested UTC window")
    return pd.DataFrame.from_dict(
        rows, orient="index",
        columns=["Open", "High", "Low", "Close", "Adj Close", "Volume", "Source"],
    ).sort_index()


def merge_btc_gap(
    history: pd.DataFrame, backup: pd.DataFrame,
    missing: pd.DatetimeIndex, expected: date,
) -> pd.DataFrame:
    if missing.empty:
        return history
    backup = backup[backup.index.date <= expected]
    if backup.empty or not missing.isin(backup.index).all():
        raise ValueError("Coinbase response does not cover every missing UTC date")

    shared = history.index.intersection(backup.index)
    if "Source" in history:
        shared = shared[~history.loc[shared, "Source"].eq(COINBASE_SOURCE).to_numpy()]
    if shared.empty:
        raise ValueError("no Yahoo close overlaps with Coinbase for comparison")
    a = history.loc[shared, "Close"].astype(float)
    b = backup.loc[shared, "Close"].astype(float)
    deviation = ((b - a).abs() / a)
    if not all(isfinite(x) and x <= MAX_OVERLAP_CLOSE_DEVIATION for x in deviation):
        raise ValueError("Coinbase and Yahoo overlap differs by more than 1%")

    imported = backup.loc[missing].copy()
    imported["Volume"] = float("nan")
    imported["Source"] = COINBASE_SOURCE
    return pd.concat([history, imported]).sort_index()
