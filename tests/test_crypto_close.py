import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts.generate_site import load_cached_history, save_cached_history
from scripts.market_snapshot import build_market_snapshot
from scripts.update_market_data import refresh_market_history


class CompletedCryptoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.now = datetime.fromisoformat("2026-12-07T13:53:00+08:00")
        self.bars = pd.DataFrame(
            {"Close": [100.0, 105.0, 110.0]},
            index=pd.date_range("2026-12-05", periods=3),
        )

    def test_refresh_replaces_old_partial_then_drops_live_bar(self):
        old = self.bars.iloc[:2].copy()
        old.iloc[-1, 0] = 1
        save_cached_history("BTC-USD", old, cache_dir=self.cache)
        with patch("scripts.update_market_data.datetime") as clock, patch(
            "scripts.update_market_data._download_market_history", return_value=self.bars
        ):
            clock.now.return_value = self.now
            result = refresh_market_history("BTC-USD", cache_dir=self.cache)
        self.assertEqual(list(result.Close), [100.0, 105.0])
        self.assertEqual(list(load_cached_history("BTC-USD", cache_dir=self.cache).Close), [100.0, 105.0])

    def test_refresh_preserves_last_confirmed_close_across_provider_gap(self):
        save_cached_history("ETH-USD", self.bars.iloc[:1], cache_dir=self.cache)
        for fresh in (self.bars.iloc[:1], self.bars.iloc[2:]):
            with self.subTest(fresh=fresh.index):
                with patch("scripts.update_market_data.datetime") as clock, patch(
                    "scripts.update_market_data._download_market_history", return_value=fresh
                ):
                    clock.now.return_value = self.now
                    result = refresh_market_history("ETH-USD", cache_dir=self.cache)
                    self.assertEqual(list(result.Close), [100.0])
                    snapshot = build_market_snapshot(self.cache, self.now.isoformat())
                    self.assertTrue(snapshot["assets"]["eth"]["missing_latest_close"])

    def test_snapshot_uses_utc_boundary_not_taipei_midnight(self):
        for symbol in ("BTC-USD", "ETH-USD"):
            save_cached_history(symbol, self.bars, cache_dir=self.cache)
        equity = self.bars.copy()
        equity.index = pd.to_datetime(["2026-12-04", "2026-12-07", "2026-12-08"])
        save_cached_history("QQQ", equity, cache_dir=self.cache)
        before = build_market_snapshot(self.cache, "2026-12-07T07:59:59+08:00")
        after = build_market_snapshot(self.cache, "2026-12-07T08:00:00+08:00")
        for key in ("btc", "eth"):
            self.assertEqual(before["assets"][key]["latest_date"], "2026-12-05")
            self.assertEqual(after["assets"][key]["latest_date"], "2026-12-06")
        self.assertEqual(before["assets"]["qqq"]["latest_date"], "2026-12-04")
        self.assertEqual(after["assets"]["qqq"]["latest_date"], "2026-12-04")

class BtcPublicationRecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.now = datetime.fromisoformat("2026-12-19T08:30:00+08:00")
        self.primary = pd.DataFrame(
            {"Close": [100.0, 104.0, 200.0], "Volume": [1000.0, 1200.0, 3000.0]},
            index=pd.to_datetime(["2026-12-16", "2026-12-17", "2026-12-19"]),
        )
        self.backup = pd.DataFrame(
            {"Open": [100.0, 104.0, 106.0], "High": [107.0, 109.0, 110.0],
             "Low": [99.0, 102.0, 102.0], "Close": [104.2, 106.0, 108.0]},
            index=pd.to_datetime(["2026-12-17", "2026-12-18", "2026-12-19"]),
        )

    def refresh(self, primary, backup, symbol="BTC-USD"):
        with patch("scripts.update_market_data.datetime") as clock, patch(
            "scripts.update_market_data._download_market_history", return_value=primary
        ), patch("scripts.update_market_data.download_coinbase_btc_daily", return_value=backup, create=True) as source:
            clock.now.return_value = self.now
            result = refresh_market_history(symbol, cache_dir=self.cache)
        return result, source

    def test_stale_btc_uses_only_completed_missing_backup_rows(self):
        result, source = self.refresh(self.primary, self.backup)
        source.assert_called_once()
        self.assertEqual(result.index[-1].date().isoformat(), "2026-12-18")
        self.assertEqual(list(result.Close), [100.0, 104.0, 106.0])
        self.assertTrue(pd.isna(result.Volume.iloc[-1]))
        latest = build_market_snapshot(self.cache, self.now.isoformat())["assets"]["btc"]
        self.assertEqual(latest["latest_close_source"], "Coinbase Exchange")
        self.assertFalse(latest["missing_latest_close"])
        self.assertIsNone(latest["volume"])

    def test_backup_without_agreement_or_missing_date_keeps_primary(self):
        mismatched = self.backup.copy()
        mismatched.iloc[0, mismatched.columns.get_loc("Close")] = 90
        for backup in (mismatched, self.backup.iloc[[0, 2]]):
            with self.subTest(backup=backup):
                result, source = self.refresh(self.primary, backup)
                source.assert_called_once()
                self.assertEqual(result.index[-1].date().isoformat(), "2026-12-17")

    def test_yahoo_can_reconcile_backup_without_calling_it_again(self):
        self.refresh(self.primary, self.backup)
        final = self.primary.copy()
        final.loc[pd.Timestamp("2026-12-18")] = [106.1, 1500.0]
        result, source = self.refresh(final, self.backup)
        source.assert_not_called()
        self.assertEqual(result.iloc[-1].Close, 106.1)
        self.assertNotEqual(result.iloc[-1].get("Source"), "Coinbase Exchange")

    def test_no_backup_for_non_btc(self):
        result, source = self.refresh(self.primary, self.backup, symbol="ETH-USD")
        source.assert_not_called()
        self.assertEqual(result.index[-1].date().isoformat(), "2026-12-17")

    def test_scheduled_catch_up_refreshes_only_when_cache_stale(self):
        from scripts.update_market_data import update_market_data

        save_cached_history("BTC-USD", self.primary.iloc[:2], cache_dir=self.cache)
        complete = self.primary.iloc[:2].copy()
        complete.loc[pd.Timestamp("2026-12-18")] = [106.0, float("nan")]
        with (
            patch("scripts.update_market_data.datetime") as clock,
            patch("scripts.update_market_data.DATA_ASSETS", []),
            patch("scripts.update_market_data.refresh_market_history", return_value=complete) as refresh,
        ):
            clock.now.return_value = self.now
            self.assertEqual(update_market_data(self.cache, group="us"), [])
            refresh.assert_not_called()
            self.assertEqual(
                update_market_data(self.cache, group="us", recover_btc=True),
                [("BTC-USD", 3, "2026-12-18")],
            )
            refresh.assert_called_once_with("BTC-USD", cache_dir=self.cache)
            refresh.reset_mock()
            save_cached_history("BTC-USD", complete, cache_dir=self.cache)
            self.assertEqual(update_market_data(self.cache, group="tw", recover_btc=True), [])
            refresh.assert_not_called()

    def test_source_error_keeps_stale_cache_visible_and_unmodified(self):
        save_cached_history("BTC-USD", self.primary.iloc[:2], cache_dir=self.cache)
        with (
            patch("scripts.update_market_data.datetime") as clock,
            patch("scripts.update_market_data._download_market_history", side_effect=RuntimeError("Yahoo unavailable")),
            patch("scripts.update_market_data.download_coinbase_btc_daily", side_effect=TimeoutError("backup timed out")),
        ):
            clock.now.return_value = self.now
            result = refresh_market_history("BTC-USD", cache_dir=self.cache)
        self.assertEqual(list(result.Close), [100.0, 104.0])
        self.assertTrue(build_market_snapshot(self.cache, self.now.isoformat())["assets"]["btc"]["missing_latest_close"])
