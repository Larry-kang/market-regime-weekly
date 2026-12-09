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
