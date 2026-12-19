import math
import unittest

from scripts.performance_engine import compare_window


def base_kwargs(**overrides):
    kwargs = {
        "prices": {
            "2026-01-02": 100.0,
            "2026-01-05": 75.0,
            "2026-02-02": 50.0,
        },
        "sessions": ["2026-01-02", "2026-01-05", "2026-02-02"],
        "anchors": ["2026-01-02", "2026-02-02"],
        "final_date": "2026-02-02",
        "currency": "USD",
        "market_currency": "USD",
        "fx": (),
    }
    kwargs.update(overrides)
    return kwargs


class CompareWindowTests(unittest.TestCase):
    def assert_error(self, code, **overrides):
        with self.assertRaises(ValueError) as ctx:
            compare_window(**base_kwargs(**overrides))
        self.assertEqual(ctx.exception.args, (code,))

    def test_hand_calculation_100_to_50_over_two_months(self):
        # Lump: 50 / 100 - 1 = -0.50.
        # DCA anchors at 100 and 50: 50 * (1/100 + 1/50) / 2 - 1 = -0.25.
        # Drawdown over 100 -> 75 -> 50 is also -0.50.
        result = compare_window(**base_kwargs())
        self.assertAlmostEqual(result["lump"], -0.50, places=12)
        self.assertAlmostEqual(result["dca"], -0.25, places=12)
        self.assertAlmostEqual(result["drawdown"], -0.50, places=12)

    def test_drawdown_uses_running_peak_of_session_sequence(self):
        result = compare_window(**base_kwargs(
            prices={
                "2026-01-02": 100.0,
                "2026-01-05": 120.0,
                "2026-01-06": 60.0,
                "2026-02-02": 90.0,
            },
            sessions=["2026-01-02", "2026-01-05", "2026-01-06", "2026-02-02"],
        ))
        self.assertAlmostEqual(result["lump"], -0.10, places=12)
        self.assertAlmostEqual(result["dca"], -0.05, places=12)
        self.assertAlmostEqual(result["drawdown"], -0.50, places=12)

    def test_missing_middle_session_price_is_missing_session(self):
        prices = {
            "2026-01-02": 100.0,
            "2026-02-02": 50.0,
        }
        self.assert_error("missing_session", prices=prices)

    def test_missing_anchor_price_is_missing_session(self):
        prices = {
            "2026-01-02": 100.0,
            "2026-01-05": 80.0,
            "2026-02-03": 50.0,
        }
        self.assert_error(
            "missing_session",
            prices=prices,
            sessions=[
                "2026-01-02", "2026-01-05", "2026-02-02", "2026-02-03"
            ],
            final_date="2026-02-03",
        )

    def test_missing_final_price_is_missing_session(self):
        prices = {
            "2026-01-02": 100.0,
            "2026-01-05": 80.0,
            "2026-02-02": 60.0,
        }
        self.assert_error(
            "missing_session",
            prices=prices,
            sessions=[
                "2026-01-02", "2026-01-05", "2026-02-02", "2026-02-03"
            ],
            final_date="2026-02-03",
        )

    def test_empty_anchors_is_history(self):
        self.assert_error("history", anchors=[])

    def test_empty_sessions_is_history(self):
        self.assert_error("history", sessions=[], anchors=[])

    def test_anchor_outside_sessions_is_history(self):
        self.assert_error(
            "history",
            anchors=["2026-01-02", "2026-01-03", "2026-02-02"],
        )

    def test_final_date_not_last_session_is_history(self):
        self.assert_error("history", final_date="2026-01-05")

    def test_non_chronological_sessions_is_history(self):
        self.assert_error(
            "history",
            sessions=["2026-01-05", "2026-01-02", "2026-02-02"],
        )

    def test_supplied_sessions_are_authoritative_for_holidays(self):
        # 2026-01-05 is simply not a supplied session (for example, a valid
        # holiday in the caller's official calendar), so no price is
        # required -- or filled in -- for that calendar date.
        result = compare_window(**base_kwargs(
            prices={
                "2026-01-02": 100.0,
                "2026-01-06": 100.0,
                "2026-02-02": 50.0,
            },
            sessions=["2026-01-02", "2026-01-06", "2026-02-02"],
        ))
        self.assertAlmostEqual(result["lump"], -0.50, places=12)
        self.assertAlmostEqual(result["dca"], -0.25, places=12)
        self.assertAlmostEqual(result["drawdown"], -0.50, places=12)

    def test_prices_outside_sessions_are_ignored_entirely(self):
        prices = {
            "2025-12-31": 10000.0,
            "2026-01-02": 100.0,
            "2026-01-03": 1.0,
            "2026-01-04": 0.0,
            "2026-01-05": 75.0,
            "2026-02-02": 50.0,
            "2026-02-03": 10000.0,
        }
        result = compare_window(**base_kwargs(prices=prices))
        self.assertAlmostEqual(result["lump"], -0.50, places=12)
        self.assertAlmostEqual(result["dca"], -0.25, places=12)
        self.assertAlmostEqual(result["drawdown"], -0.50, places=12)

    def test_fx_uses_strictly_prior_close_not_same_day_or_future(self):
        # USD -> TWD multiplies by the latest strictly prior FX close,
        # matching convertQuotes in docs/assets/dca-core.js:
        #   2026-01-02: 10 * 30 = 300 (not same-day 32)
        #   2026-01-05: 20 * 32 = 640
        #   2026-02-02: 20 * 40 = 800 (not same-day 99)
        result = compare_window(**base_kwargs(
            prices={
                "2026-01-02": 10.0,
                "2026-01-05": 20.0,
                "2026-02-02": 20.0,
            },
            currency="TWD",
            market_currency="USD",
            fx=(
                ("2026-01-01", 30.0),
                ("2026-01-02", 32.0),
                ("2026-02-01", 40.0),
                ("2026-02-02", 99.0),
            ),
        ))
        self.assertAlmostEqual(result["lump"], 800.0 / 300.0 - 1.0, places=12)
        self.assertAlmostEqual(
            result["dca"],
            800.0 * (1.0 / 300.0 + 1.0 / 800.0) / 2.0 - 1.0,
            places=12,
        )
        self.assertAlmostEqual(result["drawdown"], 0.0, places=12)

    def test_fx_same_day_or_future_only_is_fx(self):
        self.assert_error(
            "fx",
            currency="TWD",
            market_currency="USD",
            fx=(("2026-01-02", 30.0), ("2026-01-10", 31.0)),
        )

    def test_fx_max_age_is_seven_calendar_days(self):
        ok = compare_window(**base_kwargs(
            prices={"2026-01-08": 100.0},
            sessions=["2026-01-08"],
            anchors=["2026-01-08"],
            final_date="2026-01-08",
            currency="TWD",
            market_currency="USD",
            fx=(("2026-01-01", 30.0),),
        ))
        self.assertAlmostEqual(ok["lump"], 0.0, places=12)
        self.assert_error(
            "fx",
            prices={"2026-01-09": 100.0},
            sessions=["2026-01-09"],
            anchors=["2026-01-09"],
            final_date="2026-01-09",
            currency="TWD",
            market_currency="USD",
            fx=(("2026-01-01", 30.0),),
        )

    def test_twd_to_usd_divides_by_prior_fx(self):
        result = compare_window(**base_kwargs(
            prices={
                "2026-01-02": 300.0,
                "2026-02-02": 600.0,
            },
            sessions=["2026-01-02", "2026-02-02"],
            currency="USD",
            market_currency="TWD",
            fx=(("2026-01-01", 30.0), ("2026-02-01", 20.0)),
        ))
        # Converted: 300 / 30 = 10 and 600 / 20 = 30.
        self.assertAlmostEqual(result["lump"], 2.0, places=12)
        self.assertAlmostEqual(result["dca"], 1.0, places=12)
        self.assertAlmostEqual(result["drawdown"], 0.0, places=12)

    def test_same_currency_bypasses_fx(self):
        result = compare_window(**base_kwargs(fx=()))
        self.assertAlmostEqual(result["lump"], -0.50, places=12)

    def test_invalid_selected_fx_rate_is_fx(self):
        for rate in (0.0, -1.0, math.inf, math.nan):
            with self.subTest(rate=rate):
                self.assert_error(
                    "fx",
                    currency="TWD",
                    market_currency="USD",
                    fx=(("2026-01-01", rate),),
                )

    def test_wrong_currency_is_fx(self):
        cases = [
            {"currency": "EUR", "market_currency": "USD"},
            {"currency": "USD", "market_currency": "EUR"},
            {"currency": "EUR", "market_currency": "EUR"},
        ]
        for overrides in cases:
            with self.subTest(**overrides):
                self.assert_error("fx", **overrides)

    def test_nonpositive_or_nonfinite_session_price_is_history(self):
        for value in (0.0, -1.0, math.inf, math.nan, True):
            with self.subTest(value=value):
                prices = {
                    "2026-01-02": 100.0,
                    "2026-01-05": value,
                    "2026-02-02": 50.0,
                }
                self.assert_error("history", prices=prices)


if __name__ == "__main__":
    unittest.main()
