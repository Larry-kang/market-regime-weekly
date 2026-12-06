from datetime import datetime, date, timezone
import unittest

from scripts import close_date_layout as dates


class CloseDateTests(unittest.TestCase):
    def test_cutoffs_use_market_timezone(self):
        now = datetime(2026, 12, 4, 5, 34, tzinfo=timezone.utc)
        self.assertEqual(dates.cutoff("BTC-USD", now), date(2026, 12, 4))
        self.assertEqual(dates.cutoff("_TWII", now), date(2026, 12, 4))
        self.assertEqual(dates.cutoff("_TWII", now.replace(minute=40)), date(2026, 12, 5))
        before = datetime(2026, 12, 4, 22, 59, tzinfo=timezone.utc)
        self.assertEqual(dates.cutoff("QQQ", before), date(2026, 12, 4))
        self.assertEqual(dates.cutoff("QQQ", before.replace(hour=23)), date(2026, 12, 5))

    def test_weekend_prices_from_latest_completed_rows(self):
        now = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)
        rows = [(date(2026, 12, 4), 50), (date(2026, 12, 5), 66), (date(2026, 12, 6), 100)]
        def provider(symbol, before):
            return [x for x in rows if x[0] < before and (symbol == "BTC-USD" or x[0].weekday() < 5)]
        self.assertEqual(dates.close_as_of("BTC-USD", now, provider), (date(2026, 12, 5), 66, False))
        self.assertEqual(dates.close_as_of("QQQ", now, provider), (date(2026, 12, 4), 50, False))
        self.assertIsNone(dates.close_as_of("BTC-USD", now, lambda *_: []))
        self.assertTrue(dates.close_as_of("BTC-USD", now.replace(day=20), provider)[2])
