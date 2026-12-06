from datetime import date, datetime, timezone
from types import SimpleNamespace
import unittest

import pandas as pd

from scripts import live_market_layout as live


class LiveMarketTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 6, 10, tzinfo=timezone.utc)
        idx = pd.date_range(end="2026-12-06", periods=1600)
        self.history = pd.DataFrame({"Close": [100 + n / 10 + (n % 13) for n in range(len(idx))]}, index=idx)
        self.btc = live.ASSETS["btc"]

    def test_in_progress_bar_cannot_change_snapshot_but_next_build_uses_it(self):
        before = self.history.copy()
        self.history.iloc[-1, 0] = 3
        original, _, _ = live.current_snapshot(self.btc, self.now, lambda _: before)
        filtered, day, status = live.current_snapshot(self.btc, self.now, lambda _: self.history)
        self.assertIsNone(status)
        self.assertEqual(day, date(2026, 12, 5))
        self.assertEqual(original["daily_rsi"], filtered["daily_rsi"])
        self.assertEqual(original["stage"], filtered["stage"])
        next_close, day, status = live.current_snapshot(self.btc, self.now.replace(day=7), lambda _: self.history)
        self.assertIsNone(status)
        self.assertEqual(day, date(2026, 12, 6))
        self.assertEqual(next_close["close"], 3)
        self.assertNotEqual(next_close["daily_rsi"], filtered["daily_rsi"])
        self.assertNotEqual(next_close["stage"], filtered["stage"])

    def test_stale_or_insufficient_data_has_no_directional_call(self):
        for history in (self.history.iloc[-15:], self.history.iloc[:-30], pd.DataFrame()):
            state = live.current_snapshot(self.btc, self.now, lambda _: history)
            self.assertIsNone(state[0])
            page = live.asset_page(self.btc, state, "# BTC\n\nOld conclusion")
            self.assertIn("暫不顯示市場判斷", page)
            self.assertNotIn("Old conclusion", page)
        mixed = {k: (None, None, "暫無行情") for k in live.ASSETS}
        mixed["btc"] = ({"stage": "復甦"}, date(2026, 12, 5), None)
        self.assertIn("1 個可判讀：1 個復甦", live.market_summary(mixed))
        self.assertIn("未更新或不足", live.market_summary(mixed))

    def test_home_uses_live_snapshot_when_archives_are_unchanged(self):
        archive_nav = '<nav><a href="daily/2026-12-04/">日報</a></nav>'
        original = f'# 首頁\n{archive_nav}\n<div class="note-card report-summary">舊摘要</div>'
        states = {k: (None, None, "暫無行情") for k in live.ASSETS}
        states["btc"] = live.current_snapshot(self.btc, self.now, lambda _: self.history)
        updated = live.home(original, states)
        self.assertIn(archive_nav, updated)
        self.assertNotIn("舊摘要", updated)
        self.assertIn('datetime="2026-12-05"', updated)
        for path in ("daily/2026-12-04.md", "weekly/2026-11-30.md", "weekly/index.md", "dca.md"):
            page = SimpleNamespace(file=SimpleNamespace(src_uri=path))
            self.assertEqual(live.on_page_markdown(original, page, None, None), original)
