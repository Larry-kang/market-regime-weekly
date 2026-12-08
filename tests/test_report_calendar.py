from __future__ import annotations

import unittest
from datetime import date, datetime
from pathlib import Path
from runpy import run_path
from zoneinfo import ZoneInfo

import pandas as pd

from scripts import report_calendar as rc

TPE = ZoneInfo("Asia/Taipei")
LAYOUT = run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "close_date_layout.py"))


def tpe(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=TPE)


class ReportDateTests(unittest.TestCase):
    def test_monday_run_delayed_past_midnight_is_still_mondays_report(self) -> None:
        # generate-daily for Mon 2026-12-07 actually ran Tue 03:04 Taipei.
        self.assertEqual(rc.default_report_date(tpe("2026-12-08T03:04")), date(2026, 12, 7))

    def test_report_day_starts_at_1400_taipei(self) -> None:
        self.assertEqual(rc.default_report_date(tpe("2026-12-08T13:59")), date(2026, 12, 7))
        self.assertEqual(rc.default_report_date(tpe("2026-12-08T14:00")), date(2026, 12, 8))

    def test_weekend_and_monday_morning_map_to_friday(self) -> None:
        self.assertEqual(rc.default_report_date(tpe("2026-12-12T10:00")), date(2026, 12, 11))
        self.assertEqual(rc.default_report_date(tpe("2026-12-14T09:00")), date(2026, 12, 11))

    def test_parse_rejects_bad_dates(self) -> None:
        self.assertEqual(rc.parse_report_date("2026-12-07"), date(2026, 12, 7))
        with self.assertRaises(ValueError):
            rc.parse_report_date("2026-12-06")  # Sunday: no daily report
        with self.assertRaises(ValueError):
            rc.parse_report_date("12/07")


class CutoffTests(unittest.TestCase):
    def test_bars_are_capped_to_completed_closes_for_the_report_day(self) -> None:
        day = date(2026, 12, 8)
        self.assertEqual(rc.last_allowed_bar("BTC-USD", day), date(2026, 12, 7))
        self.assertEqual(rc.last_allowed_bar("^TWII", day), date(2026, 12, 8))
        for symbol in ["^GSPC", "QQQ", "GC=F", "^TNX", "DX-Y.NYB", "^VIX"]:
            self.assertEqual(rc.last_allowed_bar(symbol, day), date(2026, 12, 7), symbol)

    def test_cutoff_matches_homepage_close_rule(self) -> None:
        for day in [date(2026, 12, 7), date(2026, 12, 8), date(2026, 7, 6)]:
            as_of = rc.report_as_of(day)
            for symbol in ["BTC-USD", "ETH-USD", "^TWII", "^GSPC", "QQQ", "GC=F"]:
                self.assertEqual(rc.bar_cutoff(symbol, day), LAYOUT["cutoff"](symbol, as_of), (symbol, day))

    def test_cap_history_drops_provisional_bars(self) -> None:
        history = pd.DataFrame(
            {"Close": [3783.3, 3790.5, 3804.1]},
            index=pd.to_datetime(["2026-12-04", "2026-12-07", "2026-12-08"]),
        )
        capped = rc.cap_history("GC=F", history, date(2026, 12, 7))
        self.assertEqual(capped.index[-1].date(), date(2026, 12, 4))


class ExpectedCloseTests(unittest.TestCase):
    def test_monday_report_expectations(self) -> None:
        day = date(2026, 12, 7)
        self.assertEqual(rc.expected_close("BTC-USD", day), date(2026, 12, 6))
        self.assertEqual(rc.expected_close("^TWII", day), date(2026, 12, 7))
        self.assertEqual(rc.expected_close("^GSPC", day), date(2026, 12, 4))

    def test_us_holiday_is_skipped(self) -> None:
        # Friday after Thanksgiving (2026-11-26): last US session is Wednesday.
        self.assertEqual(rc.expected_close("QQQ", date(2026, 11, 27)), date(2026, 11, 25))
        # Monday 11-30 expects Friday 11-27; a Wednesday close is one session behind, not two.
        self.assertEqual(rc.trading_day_lag("QQQ", date(2026, 11, 25), rc.expected_close("QQQ", date(2026, 11, 30))), 1)

    def test_taiwan_lunar_new_year_closure_is_not_stale(self) -> None:
        # TWSE: last session 2026-02-11, no trading 02-12..02-20, reopens 02-23.
        self.assertEqual(rc.expected_close("^TWII", date(2026, 2, 18)), date(2026, 2, 11))
        self.assertEqual(rc.trading_day_lag("^TWII", date(2026, 2, 11), date(2026, 2, 23)), 1)

    def test_lag_counts_sessions_not_calendar_days(self) -> None:
        self.assertEqual(rc.trading_day_lag("^GSPC", date(2026, 12, 4), date(2026, 12, 8)), 2)
        self.assertEqual(rc.trading_day_lag("BTC-USD", date(2026, 12, 5), date(2026, 12, 7)), 2)
        self.assertEqual(rc.trading_day_lag("BTC-USD", date(2026, 12, 7), date(2026, 12, 7)), 0)


class FreshnessTests(unittest.TestCase):
    CURRENT = {
        "BTC-USD": date(2026, 12, 7),
        "^TWII": date(2026, 12, 8),
        "^GSPC": date(2026, 12, 7),
        "QQQ": date(2026, 12, 7),
    }

    def test_current_data_is_fresh_for_todays_report(self) -> None:
        self.assertEqual(rc.freshness_problems(self.CURRENT, date(2026, 12, 8)), [])

    def test_one_trading_day_lag_is_tolerated(self) -> None:
        self.assertEqual(rc.freshness_problems(self.CURRENT, date(2026, 12, 9)), [])

    def test_more_than_one_trading_day_lag_fails_every_stale_core_asset(self) -> None:
        problems = rc.freshness_problems(self.CURRENT, date(2026, 12, 10))
        self.assertEqual(len(problems), 4)
        self.assertTrue(any("BTC-USD" in p and "2026-12-07" in p and "2026-12-09" in p for p in problems))

    def test_missing_core_asset_is_a_problem(self) -> None:
        closes = dict(self.CURRENT)
        del closes["QQQ"]
        self.assertEqual(len(rc.freshness_problems(closes, date(2026, 12, 8))), 1)

    def test_stale_btc_like_dec_6_gap_is_tolerated_for_one_day(self) -> None:
        closes = {"BTC-USD": date(2026, 12, 5), "^TWII": date(2026, 12, 7),
                  "^GSPC": date(2026, 12, 4), "QQQ": date(2026, 12, 4)}
        self.assertEqual(rc.freshness_problems(closes, date(2026, 12, 7)), [])
        problems = rc.freshness_problems(closes, date(2026, 12, 8))
        self.assertEqual(len(problems), 1)
        self.assertIn("BTC-USD: latest close 2026-12-05, expected 2026-12-07", problems[0])


if __name__ == "__main__":
    unittest.main()
