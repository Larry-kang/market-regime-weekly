from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import holidays
import pandas as pd

try:
    from .btc_close_fallback import (BTC_SYMBOL, download_coinbase_btc_daily, merge_btc_gap, missing_recent_closes)
    from .btc_coinmetrics import (COINMETRICS_BTC_START, download_coinmetrics_btc_daily, splice_coinmetrics_btc)
    from .crypto_close import UTC_DAILY_SYMBOLS, utc_daily_date
    from .equity_close import completed_daily_history
    from .generate_site import (
        CACHE_LOOKBACK_DAYS,
        HISTORY_DIR,
        TZ,
        _download_market_history,
        _normalize_history,
        load_cached_history,
        save_cached_history,
    )
    from .market_snapshot import write_market_snapshot, write_universe_manifest
    from .market_universe import COLLECTION_GROUPS, DATA_ASSETS, collection_group
    from .performance_calendar import TW_SPECIAL_CLOSURES
    from .twse_official import restore_official_rows
except ImportError:  # pragma: no cover - direct script execution
    from btc_close_fallback import (BTC_SYMBOL, download_coinbase_btc_daily, merge_btc_gap, missing_recent_closes)
    from btc_coinmetrics import (COINMETRICS_BTC_START, download_coinmetrics_btc_daily, splice_coinmetrics_btc)
    from crypto_close import UTC_DAILY_SYMBOLS, utc_daily_date
    from equity_close import completed_daily_history
    from generate_site import (
        CACHE_LOOKBACK_DAYS,
        HISTORY_DIR,
        TZ,
        _download_market_history,
        _normalize_history,
        load_cached_history,
        save_cached_history,
    )
    from market_snapshot import write_market_snapshot, write_universe_manifest
    from market_universe import COLLECTION_GROUPS, DATA_ASSETS, collection_group
    from performance_calendar import TW_SPECIAL_CLOSURES
    from twse_official import restore_official_rows


def is_tw_etf(symbol: str) -> bool:
    return symbol.endswith((".TW", ".TWO")) and symbol.split(".", 1)[0].startswith("00")


def clean_tw_etf_zero_volume(
    symbol: str,
    df: pd.DataFrame,
) -> pd.DataFrame:
    """Remove synthetic zero-volume padding rows from TW ETF histories.

    1. Drops all leading zero-volume rows strictly before the first positive-volume
       bar (e.g. Yahoo 2008 padding on 0056/0051/0052 and pre-IPO NAV rows on 006208).
    2. Drops interior flat-OHLC zero-volume rows on non-trading days (weekends,
       official Taiwan holidays, and verified TW_SPECIAL_CLOSURES), while preserving
       valid TWSE trading sessions (including split suspensions and Yahoo volume=0
       glitches on open sessions).
    """
    if not is_tw_etf(symbol) or df.empty or "Volume" not in df.columns:
        return df

    cleaned = df.sort_index()
    vol = pd.to_numeric(cleaned["Volume"], errors="coerce").fillna(0.0)
    pos_mask = vol > 0
    if pos_mask.any():
        first_pos = cleaned.index[pos_mask][0]
        cleaned = cleaned.loc[cleaned.index >= first_pos]

    if not cleaned.empty:
        years = sorted({int(d.year) for d in cleaned.index})
        tw_holidays = holidays.country_holidays("TW", years=years)
        vol = pd.to_numeric(cleaned["Volume"], errors="coerce").fillna(0.0)
        flat_ohlc = (
            cleaned["Open"].eq(cleaned["High"])
            & cleaned["High"].eq(cleaned["Low"])
            & cleaned["Low"].eq(cleaned["Close"])
        ) if {"Open", "High", "Low", "Close"}.issubset(cleaned.columns) else pd.Series(True, index=cleaned.index)
        non_trading = pd.Series(
            [
                d.weekday() >= 5
                or d.date() in tw_holidays
                or d.date().isoformat() in TW_SPECIAL_CLOSURES
                for d in cleaned.index
            ],
            index=cleaned.index,
        )
        drop_mask = (vol <= 0) & flat_ohlc & non_trading
        if drop_mask.any():
            cleaned = cleaned.loc[~drop_mask]

    return cleaned


def refresh_market_history(
    symbol: str,
    cache_dir: Path = HISTORY_DIR,
    full_rebuild: bool = False,
    period: str = "max",
    retries: int = 3,
    cache_lookback_days: int = CACHE_LOOKBACK_DAYS,
) -> pd.DataFrame:
    """Refresh one daily history cache.

    Any non-empty cache is refreshed incrementally. This is intentional: newer
    products such as IBIT/BITU/Strategy preferred securities cannot satisfy the
    legacy 1,000-row history threshold even when their cache already contains
    their full listed history. Use --full-rebuild when a cache needs repair.
    """
    as_of = datetime.now(timezone.utc)
    # A failed rebuild must not discard the previous validated cache.
    cached = pd.DataFrame() if full_rebuild else load_cached_history(symbol, cache_dir=cache_dir)
    try:
        if cached.empty:
            fresh = _download_market_history(symbol, period=period, retries=retries)
        else:
            start = cached.index[-1] - timedelta(days=cache_lookback_days)
            end = datetime.now(TZ).date() + timedelta(days=1)
            fresh = _download_market_history(
                symbol,
                period=period,
                retries=retries,
                start=start.date().isoformat(),
                end=end.isoformat(),
            )
    except RuntimeError:
        if symbol != BTC_SYMBOL or cached.empty:
            raise
        print(f"[warning] {symbol}: Yahoo refresh unavailable; checking cached UTC coverage")
        fresh = pd.DataFrame()

    fresh = completed_daily_history(symbol, fresh, as_of)
    # The cache contains verified closes only. A provider gap must not replace
    # the last confirmed close or block publishing other markets.
    combined = completed_daily_history(symbol, _normalize_history(pd.concat([cached, fresh])), as_of)
    if is_tw_etf(symbol) and not combined.empty:
        combined = clean_tw_etf_zero_volume(symbol, combined)
    if combined.empty:
        raise RuntimeError(f"{symbol}: no completed daily bars")
    combined = restore_official_rows(
        symbol, combined, fresh, as_of, require_coverage=full_rebuild and period == "max"
    )
    if symbol == BTC_SYMBOL:
        if full_rebuild and combined.index[0].date() > COINMETRICS_BTC_START:
            try:
                cm = download_coinmetrics_btc_daily()
                combined = splice_coinmetrics_btc(combined, cm)
                print(f"[splice] {symbol}: prepended {len(cm)} Coin Metrics rows (2010-07-18..2014-09-16)")
            except (OSError, ValueError, TypeError) as exc:
                print(f"[warning] {symbol}: Coin Metrics splice skipped: {exc}")
        expected = utc_daily_date(as_of) - timedelta(days=1)
        missing = missing_recent_closes(combined, expected)
        if not missing.empty:
            try:
                backup = download_coinbase_btc_daily(
                    missing[0].date() - timedelta(days=2), expected
                )
                combined = merge_btc_gap(combined, backup, missing, expected)
            except (OSError, ValueError, TypeError) as exc:
                print(f"[warning] {symbol}: Coinbase fallback rejected: {exc}")
            else:
                dates = ", ".join(d.date().isoformat() for d in missing)
                print(f"[fallback] {symbol}: filled {dates} from Coinbase Exchange")
    if symbol in UTC_DAILY_SYMBOLS:
        expected = utc_daily_date(as_of) - timedelta(days=1)
        if combined.index[-1].date() < expected:
            print(f"[warning] {symbol}: missing UTC close for {expected}; retaining {combined.index[-1].date()}")
    save_cached_history(symbol, combined, cache_dir=cache_dir)
    return combined


def update_market_data(
    cache_dir: Path = HISTORY_DIR,
    full_rebuild: bool = False,
    group: str = "all",
    recover_btc: bool = False,
    workers: int = 4,
) -> list[tuple[str, int, str]]:
    """Refresh the shared data universe without generating public reports."""
    updated: list[tuple[str, int, str]] = []
    required_failures: list[str] = []
    cache_dir.mkdir(parents=True, exist_ok=True)

    if group not in ("all", *COLLECTION_GROUPS):
        raise ValueError(f"Unknown collection group: {group}")
    selected = [
        spec for spec in DATA_ASSETS
        if group == "all" or collection_group(spec) == group
    ]

    def _run_one(spec: dict):
        symbol = spec["symbol"]
        try:
            print(f"[update] {spec['label']} ({symbol})")
            history = refresh_market_history(
                symbol,
                cache_dir=cache_dir,
                full_rebuild=full_rebuild,
            )
            latest = history.index[-1].date().isoformat()
            print(f"[ok] {symbol}: rows={len(history)}, latest={latest}")
            return (symbol, len(history), latest), None
        except Exception as exc:
            level = "required" if spec.get("required", False) else "optional"
            print(f"[warning] {symbol} ({level}) update failed: {exc}")
            err = f"{symbol}: {exc}" if spec.get("required", False) else None
            return None, err

    max_workers = max(1, int(workers))
    if max_workers == 1 or len(selected) <= 1:
        results = [_run_one(spec) for spec in selected]
    else:
        with ThreadPoolExecutor(max_workers=min(max_workers, len(selected))) as pool:
            results = list(pool.map(_run_one, selected))

    for item, err in results:
        if item is not None:
            updated.append(item)
        if err is not None:
            required_failures.append(err)

    # Reuse an existing scheduled market run if the crypto slot missed a UTC close.
    # This is best effort and never broadens the normal scoped collection.
    if recover_btc and group in ("us", "tw") and not full_rebuild:
        as_of = datetime.now(timezone.utc)
        expected = utc_daily_date(as_of) - timedelta(days=1)
        cached = completed_daily_history(
            BTC_SYMBOL, load_cached_history(BTC_SYMBOL, cache_dir=cache_dir), as_of
        )
        if not cached.empty and not missing_recent_closes(cached, expected).empty:
            try:
                btc = refresh_market_history(BTC_SYMBOL, cache_dir=cache_dir)
                summary = (BTC_SYMBOL, len(btc), btc.index[-1].date().isoformat())
                updated.append(summary)
                print(f"[catch-up] {BTC_SYMBOL}: latest={summary[-1]}, expected={expected}")
            except Exception as exc:
                print(f"[warning] {BTC_SYMBOL}: scheduled catch-up failed: {exc}")

    if required_failures:
        joined = "; ".join(required_failures)
        raise RuntimeError(f"Required market data update failed: {joined}")

    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Update shared durable market data")
    parser.add_argument(
        "--full-rebuild",
        action="store_true",
        help="Download full available history and replace cache only after validation",
    )
    parser.add_argument("--group", choices=("all", *COLLECTION_GROUPS), default="all")
    parser.add_argument("--recover-btc", action="store_true", help="Catch up stale BTC on an existing US/TW run")
    parser.add_argument("--workers", type=int, default=4, help="Bounded concurrent Yahoo fetch workers (default: 4)")
    args = parser.parse_args()
    update_market_data(full_rebuild=args.full_rebuild, group=args.group, recover_btc=args.recover_btc, workers=args.workers)
    snapshot = write_market_snapshot()
    universe = write_universe_manifest()
    print(f"[publish] snapshot={snapshot}")
    print(f"[publish] universe={universe}")


if __name__ == "__main__":
    main()
