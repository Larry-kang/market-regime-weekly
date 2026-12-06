from datetime import date, datetime, timedelta, timezone
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import observatory as o

TODAY = date(2026, 12, 6)


def payload(*days):
    return {"metadata": {"error": None}, "data": [
        {"timestamp": str(int(datetime(2026, 12, d, tzinfo=timezone.utc).timestamp())),
         "value": str(v), "value_classification": label} for d, v, label in days
    ]}


class ObservatoryTests(unittest.TestCase):
    def test_data_dates_and_source_classifications(self):
        values = o.parse_fng(payload((7, 3, "Extreme Fear"), (6, 8, "Extreme Fear"),
                               (4, 55, "Neutral"), (5, 101, "Greed")), TODAY)
        self.assertEqual(values, [(date(2026, 12, 4), 55, "中性"), (TODAY, 8, "極度恐懼")])
        self.assertFalse(o.parse_fng(payload((6, 8, "Extreme Fear"), (6, 10, "Extreme Fear")), TODAY))

    def test_optional_source_failure_is_nonblocking(self):
        def offline(*args, **kwargs):
            raise TimeoutError()
        self.assertEqual(o.fetch_fng(TODAY, opener=offline), [])
        self.assertEqual(o.parse_fng({"metadata": {"error": "error"}, "data": []}, TODAY), [])

    def test_price_does_not_read_current_utc_day(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            with gzip.open(root / "test.csv.gz", "wt", encoding="utf-8") as f:
                f.write("Date,Adj Close\n2026-12-05,50\n2026-12-06,100\n")
            self.assertEqual(o.prices("test", TODAY, root), [(date(2026, 12, 5), 50.0)])

    def test_freshness_and_horizon_data(self):
        rows = [(TODAY - timedelta(days=2000-i), 100+i) for i in range(2000)]
        snap = o.describe(rows, TODAY, 2)
        self.assertEqual(snap["date"], TODAY - timedelta(days=1))
        self.assertGreater(snap["short"][0], 0)
        self.assertGreater(snap["medium"][0], 0)
        self.assertGreater(snap["long"][0], 0)
        self.assertEqual(snap["drawdown"], 0)
        self.assertIsNone(o.describe(rows, TODAY+timedelta(days=5), 2))
        self.assertIsNone(o.describe(rows[-20:], TODAY, 2)["medium"])

    def test_vix_252_preceding_samples(self):
        rows = [(TODAY - timedelta(days=253-i), i+1) for i in range(253)]
        self.assertEqual(o.vix_context(rows, TODAY)[2], 100)
        self.assertIsNone(o.vix_context(rows[1:], TODAY))
        self.assertIsNone(o.vix_context(rows, TODAY+timedelta(days=6)))
