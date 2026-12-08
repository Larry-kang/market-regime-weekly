from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts.site_ext import apply, data_as_of_note, stale_assets

apply()
from scripts.generate_site import ASSETS, is_latest_report
from scripts.validate_generated_site import validate_generated_site


class DailyNoteTests(unittest.TestCase):
    def test_complete_previous_day_close_is_not_flagged_when_expected(self) -> None:
        # BTC (UTC) and US closes for a Taipei report day are always the previous day.
        self.assertEqual(data_as_of_note("2026-12-07", "2026-12-08", "2026-12-07"), "")
        self.assertIn("資料截至 2026-12-05", data_as_of_note("2026-12-05", "2026-12-08", "2026-12-07"))

    def test_stale_assets_use_expected_close_dates(self) -> None:
        snaps = {spec["key"]: {"close_date": "2026-12-07", "expected_close_date": "2026-12-07"} for spec in ASSETS}
        snaps["taiex"] = {"close_date": "2026-12-08", "expected_close_date": "2026-12-08"}
        self.assertEqual(stale_assets(snaps, "2026-12-08"), [])
        snaps["btc"]["close_date"] = "2026-12-05"
        self.assertEqual(stale_assets(snaps, "2026-12-08"), ["BTC（2026-12-05）"])


class BackfillTests(unittest.TestCase):
    def test_backfill_does_not_replace_newer_latest_report(self) -> None:
        existing = ["2026-12-04", "2026-12-08"]
        self.assertFalse(is_latest_report(date(2026, 12, 7), existing))
        self.assertTrue(is_latest_report(date(2026, 12, 8), existing))
        self.assertTrue(is_latest_report(date(2026, 12, 9), existing))
        self.assertTrue(is_latest_report(date(2026, 12, 9), []))



class DailyValidationTests(unittest.TestCase):
    def _site(self, homepage_daily: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        daily = root / "docs" / "daily"
        daily.mkdir(parents=True)
        for day in ["2026-12-07", "2026-12-08"]:
            (daily / f"{day}.md").write_text("# report\n", encoding="utf-8")
        (daily / "index.md").write_text('<a href="2026-12-08/">x</a> <a href="2026-12-07/">y</a>', encoding="utf-8")
        (root / "docs" / "index.md").write_text(f'<a href="daily/{homepage_daily}/">latest</a>', encoding="utf-8")
        return root

    def test_backfilled_report_validates_against_newest_homepage_link(self) -> None:
        validate_generated_site(self._site("2026-12-08"), "2026-12-07", "daily")

    def test_homepage_must_link_newest_daily_report(self) -> None:
        with self.assertRaises(SystemExit):
            validate_generated_site(self._site("2026-12-07"), "2026-12-07", "daily")


if __name__ == "__main__":
    unittest.main()
