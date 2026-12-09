import tempfile
import unittest
from datetime import date, datetime
from unittest.mock import patch

import pandas as pd

from pathlib import Path

from scripts.update_market_data import refresh_market_history, save_cached_history, load_cached_history
from scripts.market_snapshot import _completed_history
from scripts.equity_close import completed_equity_history, expected_completed_close


class EquityCloseTests(unittest.TestCase):
    def setUp(self):
        self.history = pd.DataFrame(
            {"Close": [100.0, 105.0]}, index=pd.to_datetime(["2026-12-07", "2026-12-08"])
        )

    def test_incident_blocks_intraday_us_row_in_public_snapshot(self):
        incident = datetime.fromisoformat("2026-12-08T18:05:14+00:00")
        for symbol in ("^GSPC", "QQQ", "AAPL"):
            with self.subTest(symbol=symbol), patch(
                "scripts.market_snapshot.load_cached_history", return_value=self.history
            ):
                self.assertEqual(list(_completed_history(symbol, None, incident)["Close"]), [100.0])

    def test_refresh_does_not_persist_intraday_and_accepts_post_close_bar(self):
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp)
            save_cached_history("QQQ", self.history, cache_dir=cache)
            for raw, closes in [("18:05:14", [100.0]), ("22:01:00", [100.0, 105.0])]:
                with patch("scripts.update_market_data.datetime") as clock, patch(
                    "scripts.update_market_data._download_market_history", return_value=self.history
                ):
                    clock.now.return_value = datetime.fromisoformat(f"2026-12-08T{raw}+00:00")
                    self.assertEqual(list(refresh_market_history("QQQ", cache).Close), closes)
                self.assertEqual(list(load_cached_history("QQQ", cache_dir=cache).Close), closes)

    def test_new_york_time_handles_dst_and_publication_buffer(self):
        for raw, expected in [
            ("2026-12-08T21:59:00+00:00", date(2026, 12, 7)),
            ("2026-12-08T22:00:00+00:00", date(2026, 12, 8)),
            ("2026-07-07T20:59:00+00:00", date(2026, 7, 6)),
            ("2026-07-07T21:00:00+00:00", date(2026, 7, 7)),
            ("2026-12-25T23:00:00+00:00", date(2026, 12, 24)),
            ("2026-11-27T20:00:00+00:00", date(2026, 11, 25)),
            ("2026-11-27T22:00:00+00:00", date(2026, 11, 27)),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(expected_completed_close("QQQ", datetime.fromisoformat(raw)), expected)

    def test_taiwan_waits_for_1335_and_excludes_weekends(self):
        cases = [
            ("2026-12-08T05:34:00+00:00", date(2026, 12, 7)),
            ("2026-12-08T05:35:00+00:00", date(2026, 12, 8)),
            ("2026-12-12T07:00:00+00:00", date(2026, 12, 11)),
        ]
        for raw, expected in cases:
            for symbol in ("^TWII", "2330.TW"):
                self.assertEqual(expected_completed_close(symbol, datetime.fromisoformat(raw)), expected)

    def test_crypto_utc_and_unsupported_markets_unchanged(self):
        now = datetime.fromisoformat("2026-12-08T18:05:14+00:00")
        self.assertEqual(expected_completed_close("BTC-USD", now), date(2026, 12, 7))
        for symbol in ["GC=F", "TWD=X", "0700.HK", "^VIX"]:
            with self.subTest(symbol=symbol):
                self.assertIs(completed_equity_history(symbol, self.history, now), self.history)


if __name__ == "__main__":
    unittest.main()
