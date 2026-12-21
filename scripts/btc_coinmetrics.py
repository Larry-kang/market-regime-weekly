"""Historical BTC USD reference price splice from Coin Metrics (CC BY-NC 4.0)."""
from __future__ import annotations

from datetime import date
import io
from math import isfinite
from urllib.request import Request, urlopen

import pandas as pd

COINMETRICS_BTC_URL = "https://raw.githubusercontent.com/coinmetrics/data/master/csv/btc.csv"
COINMETRICS_SOURCE = "coinmetrics_cc_by_nc"
COINMETRICS_BTC_START = date(2010, 7, 18)
COINMETRICS_BTC_END = date(2014, 9, 16)
HISTORY_COLUMNS = ["Open", "High", "Low", "Close", "Adj Close", "Volume", "Source"]


def parse_coinmetrics_btc_csv(csv_text: str) -> pd.DataFrame:
    """Parse Coin Metrics BTC CSV strictly for 2010-07-18..2014-09-16.

    Never backfills or fabricates pre-2010-07-18 prices.
    """
    raw = pd.read_csv(io.StringIO(csv_text), usecols=["time", "PriceUSD"])
    rows: dict[pd.Timestamp, tuple] = {}
    for _, row in raw.iterrows():
        raw_time = row.get("time")
        raw_price = row.get("PriceUSD")
        if pd.isna(raw_time) or pd.isna(raw_price):
            continue
        day = pd.Timestamp(str(raw_time).strip()).normalize()
        if getattr(day, "tz", None) is not None:
            day = day.tz_localize(None)
        if not (COINMETRICS_BTC_START <= day.date() <= COINMETRICS_BTC_END):
            continue
        price = float(raw_price)
        if not (isfinite(price) and price > 0):
            continue
        rows[day] = (price, price, price, price, price, float("nan"), COINMETRICS_SOURCE)
    if not rows:
        raise ValueError("no valid Coin Metrics BTC PriceUSD rows in 2010-07-18..2014-09-16")
    return pd.DataFrame.from_dict(rows, orient="index", columns=HISTORY_COLUMNS).sort_index()


def download_coinmetrics_btc_daily(
    url: str = COINMETRICS_BTC_URL,
    timeout: int = 20,
) -> pd.DataFrame:
    request = Request(url, headers={
        "Accept": "text/csv,text/plain,*/*",
        "User-Agent": "Larry-Market-Observation/1.0",
    })
    with urlopen(request, timeout=timeout) as response:
        csv_text = response.read().decode("utf-8")
    return parse_coinmetrics_btc_csv(csv_text)


def splice_coinmetrics_btc(
    yahoo_history: pd.DataFrame,
    coinmetrics_history: pd.DataFrame,
) -> pd.DataFrame:
    """Prepend Coin Metrics 2010-07-18..2014-09-16 ahead of Yahoo 2014-09-17+."""
    if coinmetrics_history.empty:
        return yahoo_history
    cm = coinmetrics_history.copy()
    cm.index = pd.to_datetime(cm.index)
    if getattr(cm.index, "tz", None) is not None:
        cm.index = cm.index.tz_localize(None)
    cm = cm[(cm.index.date >= COINMETRICS_BTC_START) & (cm.index.date <= COINMETRICS_BTC_END)]
    if not yahoo_history.empty:
        cm = cm[~cm.index.isin(yahoo_history.index)]
    if cm.empty:
        return yahoo_history
    cm["Source"] = COINMETRICS_SOURCE
    cm["Volume"] = float("nan")
    combined = pd.concat([cm, yahoo_history])
    return combined[~combined.index.duplicated(keep="last")].sort_index()
