"""Monthly boundary and source-filter tests for the performance ranking build."""
import unittest
from datetime import date
from scripts.performance_ranking_layout import ranking_window, build_slice


class RankingBuildTests(unittest.TestCase):
    def test_most_recent_complete_month_and_sessions(self):
        start, end, sessions, first = ranking_window(date(2026, 12, 19), "us", 1)
        self.assertEqual((start, end), ("2025-12", "2026-11"))
        self.assertEqual(sessions[-1], "2026-11-30")
        self.assertNotIn("2026-11-26", sessions)  # Thanksgiving.
        self.assertEqual(len(first), 12)

    def test_taiwan_known_closures_do_not_hide_real_missing_sessions(self):
        _, _, sessions, anchors = ranking_window(date(2026, 12, 19), "tw", 10)
        for day in ("2019-08-09", "2019-09-30", "2023-08-03", "2024-07-24", "2024-07-25", "2024-10-02", "2024-10-03", "2024-10-31", "2026-07-10"):
            self.assertNotIn(day, sessions)
        self.assertIn("2019-09-09", sessions)
        self.assertIn("2021-04-06", sessions)
        self.assertIn("2025-08-01", sessions)
        self.assertIn("2024-10-01", anchors)


    def test_ignores_wrong_market_and_fails_closed_on_missing_history(self):
        market_rows = [
            dict(symbol="A", label="A", market="us", currency="USD", group="stock", subtype="stock", leverage=None),
            dict(symbol="B", label="B", market="tw", currency="TWD", group="stock", subtype="stock", leverage=None),
        ]
        payload = build_slice(date(2026, 12, 19), "us", 1, market_rows, {})
        self.assertEqual(payload["schema_version"], 1)
        usd = payload["variants"]["USD-adjusted"]
        self.assertEqual(usd["rows"], [])
        self.assertIsNone(usd["benchmark"])
        self.assertEqual([row["symbol"] for row in usd["excluded"]], ["A"])
