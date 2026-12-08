from __future__ import annotations

import unittest

from scripts.generate_site import classify_daily_state, daily_overlay_from_snapshot


class DailyOverlayTests(unittest.TestCase):
    def test_overbought_rally_is_not_reported_as_unconditional_breakout(self) -> None:
        snapshot = {
            "close": 65000.0,
            "daily_close_prev": 64000.0,
            "daily_ma3": 64200.0,
            "daily_ma5": 63800.0,
            "daily_ma7": 63000.0,
            "daily_rsi6": 82.0,
            "daily_return_7d_pct": 6.5,
            "daily_volume_ratio": 0.72,
            "recent_high": 65400.0,
            "recent_low": 62000.0,
        }

        self.assertEqual(classify_daily_state(snapshot), "偏多震盪／接近壓力")

    def test_overlay_exposes_support_resistance_and_short_sample_limit(self) -> None:
        snapshot = {
            "close": 100.0,
            "daily_close_prev": 98.0,
            "daily_ma3": 99.0,
            "daily_ma5": 97.0,
            "daily_ma7": 95.0,
            "daily_rsi6": 72.0,
            "daily_return_7d_pct": 3.0,
            "daily_volume_ratio": 1.1,
            "recent_high": 102.0,
            "recent_low": 92.0,
        }

        overlay = daily_overlay_from_snapshot(snapshot)

        self.assertEqual(overlay["state"], "偏多但未確認突破")
        self.assertEqual(overlay["support"], "92.00–97.00")
        self.assertEqual(overlay["resistance"], "102.00")
        self.assertIn("RSI(6)", overlay["limitations"])

    def test_insufficient_daily_data_is_explicit(self) -> None:
        snapshot = {"close": 100.0}

        self.assertEqual(classify_daily_state(snapshot), "資料不足")
        self.assertEqual(daily_overlay_from_snapshot(snapshot)["confidence"], "低")


    def test_support_and_resistance_never_overlap_when_close_is_below_averages(self) -> None:
        # BTC 2026-12-05 case: support 40,864–51,925 overlapped resistance 43,018–61,417.
        snapshot = {
            "close": 43018.34,
            "daily_ma3": 46000.0,
            "daily_ma5": 51925.0,
            "daily_ma7": 54000.0,
            "daily_rsi6": 20.0,
            "daily_return_7d_pct": -18.0,
            "daily_volume_ratio": 1.0,
            "recent_high": 61417.0,
            "recent_low": 40864.0,
        }

        overlay = daily_overlay_from_snapshot(snapshot)

        self.assertEqual(overlay["support"], "40,864.00")
        self.assertEqual(overlay["resistance"], "51,925.00–61,417.00")

    def test_support_is_below_and_resistance_above_close(self) -> None:
        cases = [
            (100.0, 97.0, 95.0, 102.0, 92.0),
            (100.0, 103.0, 101.0, 110.0, 90.0),
            (100.0, 99.0, 104.0, 108.0, 96.0),
        ]
        for close, ma5, ma7, high, low in cases:
            snapshot = {
                "close": close, "daily_ma3": close, "daily_ma5": ma5, "daily_ma7": ma7,
                "daily_rsi6": 50.0, "daily_return_7d_pct": 0.0, "daily_volume_ratio": 1.0,
                "recent_high": high, "recent_low": low,
            }
            overlay = daily_overlay_from_snapshot(snapshot)
            support = [float(v.replace(",", "")) for v in overlay["support"].split("–")]
            resistance = [float(v.replace(",", "")) for v in overlay["resistance"].split("–")]
            with self.subTest(case=(close, ma5, ma7, high, low)):
                self.assertLess(max(support), close)
                self.assertGreater(min(resistance), close)

    def test_zone_is_unavailable_when_no_level_exists_on_that_side(self) -> None:
        snapshot = {
            "close": 100.0, "daily_ma3": 99.0, "daily_ma5": 98.0, "daily_ma7": 97.0,
            "daily_rsi6": 90.0, "daily_return_7d_pct": 5.0, "daily_volume_ratio": 1.0,
            "recent_high": 100.0, "recent_low": 95.0,
        }

        overlay = daily_overlay_from_snapshot(snapshot)

        self.assertEqual(overlay["resistance"], "N/A")
        self.assertEqual(overlay["support"], "95.00–98.00")


    def test_level_that_rounds_to_the_displayed_close_is_not_a_zone_edge(self) -> None:
        # DXY 2026-12-08: close 104.746 and MA 104.752 both display as 104.75.
        snapshot = {
            "close": 104.746, "daily_ma3": 104.6, "daily_ma5": 104.752, "daily_ma7": 104.9,
            "daily_rsi6": 40.0, "daily_return_7d_pct": 0.3, "daily_volume_ratio": 1.0,
            "recent_high": 105.31, "recent_low": 103.94,
        }

        overlay = daily_overlay_from_snapshot(snapshot)

        self.assertEqual(overlay["resistance"], "104.90–105.31")
        self.assertEqual(overlay["support"], "103.94")


if __name__ == "__main__":
    unittest.main()
