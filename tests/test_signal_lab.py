import unittest
from datetime import date, timedelta
from unittest.mock import patch

from scripts import signal_lab as lab


def rising(count=1600):
    start = date(2018, 1, 1)
    return [(start + timedelta(days=i), 100+i/100) for i in range(count)]


class SignalLabTests(unittest.TestCase):
    def test_short_rule_uses_only_rows_available_on_signal_day(self):
        rows = rising()
        end = 35
        self.assertEqual(lab.signal(rows[:36], end, "short"), lab.signal(rows, end, "short"))
        self.assertEqual(lab.signal(rows, 10, "short")[0], "unavailable")
        rows[end] = (rows[end][0], 50)
        self.assertEqual(lab.signal(rows, end, "short")[0], "sell")

    def test_medium_uptrend_and_long_warmup(self):
        rows = rising()
        self.assertEqual(lab.signal(rows, 240, "medium")[0], "buy")
        self.assertEqual(lab.signal(rows, 240, "long")[0], "unavailable")

    def test_observations_start_next_close_and_do_not_share_return_bars(self):
        rows = rising(70)
        rows[20] = (rows[20][0], 50)
        with patch.object(lab, "signal", return_value=("hold", "")) as s:
            samples = lab.observations(rows, "short", rows[20][0])
        self.assertEqual([arg.args[1] for arg in s.call_args_list], [20, 35, 50])
        self.assertAlmostEqual(samples[0][1], 100*(rows[35][1]/rows[21][1]-1))

    def test_fixed_date_excludes_same_utc_day_and_future_prices(self):
        cutoff = date(2026, 12, 6)
        for symbol in lab.ASSETS.values():
            data = lab.load_prices(symbol, as_of=cutoff)
            self.assertTrue(data and data[-1][0] < cutoff)

    def test_stale_input_never_gets_current_signal(self):
        with patch.object(lab, "load_prices", return_value=rising()):
            result = lab.evaluate(as_of=date(2026, 12, 6))
        for asset in result.values():
            self.assertTrue(asset["is_stale"])
            for item in asset["horizons"].values():
                self.assertEqual(item["signal"][0], "unavailable")

    def test_no_spread_reported_from_one_sample(self):
        stats = lab.stats([("sell", 4.0, -9.0)])
        self.assertEqual(stats["sell"]["n"], 1)
        self.assertIsNone(stats["sell"]["iqr"])
        self.assertEqual(stats["baseline"]["median_drawdown"], -9.0)


if __name__ == "__main__":
    unittest.main()
