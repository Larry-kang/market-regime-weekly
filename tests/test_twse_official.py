"""Regression coverage for three official TWSE rows lost in vendor overlap."""
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from scripts import generate_site, update_market_data
from scripts.twse_official import REGISTRY


TARGET = pd.Timestamp("2026-12-18")
PREVIOUS = pd.Timestamp("2026-12-17")
AFTER = pd.Timestamp("2026-12-21")
FIELDS = ["Open", "High", "Low", "Close", "Volume"]
EXPECTED = {
    "0051.TW": [116.95, 116.95, 114.15, 114.60, 50898],
    "0052.TW": [53.85, 53.90, 52.10, 52.50, 20977694],
    "00692.TW": [78.75, 78.75, 76.40, 76.70, 603619],
}


def bars(*rows):
    return pd.DataFrame(
        [row[1:] for row in rows],
        columns=FIELDS + ["Adj Close"],
        index=pd.DatetimeIndex(row[0] for row in rows),
    )


class OfficialTWSETests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name)

    def run_refresh(self, symbol, fresh, *, regenerate=False, full=False, now=None, period="max"):
        module = generate_site if regenerate else update_market_data
        now = now or datetime(2026, 12, 22, 8, tzinfo=timezone.utc)
        with patch.object(module, "datetime", wraps=datetime) as clock, patch.object(
            module, "_download_market_history", return_value=fresh
        ):
            clock.now.side_effect = now.astimezone
            if regenerate:
                return module.fetch_market_history(symbol, cache_dir=self.cache)
            return module.refresh_market_history(symbol, cache_dir=self.cache, full_rebuild=full, period=period)

    def test_registry_and_committed_cache_match_confirmed_official_rows(self):
        source = json.loads(REGISTRY.read_text(encoding="utf-8"))
        self.assertEqual({r["symbol"] for r in source["records"]}, set(EXPECTED))
        for symbol, expected in EXPECTED.items():
            with self.subTest(symbol=symbol):
                actual = generate_site.load_cached_history(symbol, REGISTRY.parent)
                self.assertEqual(actual.loc[TARGET, FIELDS].tolist(), expected)

    def test_overlap_restores_each_raw_record_without_freezing_fresh_adjusted_close(self):
        for symbol, expected in EXPECTED.items():
            with self.subTest(symbol=symbol):
                generate_site.save_cached_history(
                    symbol, bars((PREVIOUS, 90, 95, 90, 94, 10, 94), (TARGET, *expected, 94)), self.cache
                )
                downloaded = bars(
                    (PREVIOUS, 94, 97, 94, 95, 20, 71),
                    (TARGET, 91, 94, 89, 92, 30, 70.25),
                    (AFTER, 95, 96, 92, 94, 50, 74),
                )
                for regenerate in (False, True):
                    with self.subTest(regenerate=regenerate):
                        output = self.run_refresh(symbol, downloaded, regenerate=regenerate)
                        self.assertEqual(output.loc[TARGET, FIELDS].tolist(), expected)
                        self.assertEqual(output.at[TARGET, "Adj Close"], 70.25)
                        self.assertEqual(output.loc[PREVIOUS].tolist(), downloaded.loc[PREVIOUS].tolist())
                        self.assertEqual(output.loc[AFTER].tolist(), downloaded.loc[AFTER].tolist())
                        self.assertEqual(
                            generate_site.load_cached_history(symbol, self.cache).loc[TARGET, FIELDS].tolist(),
                            expected,
                        )

    def test_apply_verified_prior_session_factor_when_vendor_omits_date(self):
        symbol = "0051.TW"
        generate_site.save_cached_history(
            symbol, bars((PREVIOUS, 114.3, 114.3, 114.3, 114.3, 10, 114.3),
                         (TARGET, *EXPECTED[symbol], 114.6)), self.cache
        )
        downloaded = bars((PREVIOUS, 57, 58, 57, 57.15, 100, 57.15), (AFTER, 59, 60, 59, 60, 50, 60))
        for full in (False, True):
            with self.subTest(full=full):
                output = self.run_refresh(symbol, downloaded, full=full)
                self.assertEqual(output.loc[TARGET, FIELDS].tolist(), EXPECTED[symbol])
                self.assertAlmostEqual(output.at[TARGET, "Adj Close"], 57.30)
                self.assertEqual(list(output.index), [PREVIOUS, TARGET, AFTER])

    def test_failed_rebuild_preserves_previous_cache_bytes(self):
        symbol = "0051.TW"
        generate_site.save_cached_history(symbol, bars((TARGET, *EXPECTED[symbol], 114.6)), self.cache)
        path = self.cache / f"{symbol}.csv.gz"
        before = path.read_bytes()
        downloaded = bars(("2026-12-16", 85, 90, 80, 90, 10, 80), (AFTER, 90, 95, 90, 94, 10, 94))
        with self.assertRaisesRegex(RuntimeError, "lacks vendor adjustment context"):
            self.run_refresh(symbol, downloaded, full=True)
        self.assertEqual(path.read_bytes(), before)

    def test_never_inserts_before_the_session_cutoff_or_outside_limited_history(self):
        symbol = "0051.TW"
        early = datetime(2026, 12, 18, 5, 30, tzinfo=timezone.utc)
        downloaded = bars((PREVIOUS, 114, 115, 113, 114.3, 10, 114.3))
        self.assertNotIn(TARGET, self.run_refresh(symbol, downloaded, full=True, now=early).index)
        downloaded = bars((AFTER, 90, 95, 90, 94, 10, 94))
        self.assertNotIn(TARGET, self.run_refresh(symbol, downloaded, full=True, period="1d").index)

    def test_max_rebuild_rejects_silent_truncation_past_official_date(self):
        symbol = "0051.TW"
        generate_site.save_cached_history(symbol, bars((TARGET, *EXPECTED[symbol], 114.6)), self.cache)
        path = self.cache / f"{symbol}.csv.gz"
        before = path.read_bytes()
        downloaded = bars((AFTER, 90, 95, 90, 94, 10, 94))
        with self.assertRaisesRegex(RuntimeError, "full history starts after TWSE"):
            self.run_refresh(symbol, downloaded, full=True)
        self.assertEqual(path.read_bytes(), before)
