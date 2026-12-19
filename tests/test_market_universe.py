import unittest

from scripts.generate_site import ASSETS
from scripts.market_universe import DATA_ASSETS, RELATIONSHIPS


class MarketUniverseTests(unittest.TestCase):
    def test_keys_and_symbols_are_unique(self):
        keys = [asset["key"] for asset in DATA_ASSETS]
        symbols = [asset["symbol"] for asset in DATA_ASSETS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len(symbols), len(set(symbols)))
        self.assertGreaterEqual(len(DATA_ASSETS), 30)

    def test_public_report_universe_is_subset_of_data_hub(self):
        hub_symbols = {asset["symbol"] for asset in DATA_ASSETS}
        for asset in ASSETS:
            self.assertIn(asset["symbol"], hub_symbols)

    def test_relationship_keys_reference_known_assets(self):
        keys = {asset["key"] for asset in DATA_ASSETS}
        for relationship in RELATIONSHIPS:
            self.assertIn(relationship["left"], keys)
            self.assertIn(relationship["right"], keys)


class ExpandedDcaUniverseTests(unittest.TestCase):
    def test_otc_taiwan_etf_is_twd_and_visible(self):
        import tempfile
        from pathlib import Path
        from scripts.dca_universe_layout import catalog

        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp)
            (cache / "00679B.TWO.csv.gz").touch()
            row = {"symbol": "00679B.TWO", "category": "tw_etf", "label": "00679B"}
            self.assertEqual(catalog([row], cache)[0], ("00679B.TWO", "00679B", "TWD", "台股 ETF"))

    def test_added_crypto_does_not_publish_open_utc_bar(self):
        from datetime import datetime
        import pandas as pd
        from scripts.equity_close import completed_daily_history

        bars = pd.DataFrame({"Close": [1., 2.]}, index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
        self.assertEqual(list(completed_daily_history("SOL-USD", bars, datetime.fromisoformat("2026-12-11T15:00+08:00")).Close), [1.])

    def test_catalog_additions_are_distinct_exact_instruments(self):
        by_symbol = {row["symbol"]: row for row in DATA_ASSETS}
        for symbol in ("ASML", "ASML.AS", "GLD", "SLV", "GC=F", "SI=F", "SOL-USD", "00679B.TWO"):
            self.assertIn(symbol, by_symbol)
        self.assertNotEqual(by_symbol["ASML"]["key"], by_symbol["ASML.AS"]["key"])
        expanded = {row["symbol"]: row for row in DATA_ASSETS if "dca_expansion" in row["roles"]}
        self.assertGreaterEqual(len(expanded), 63)
        from scripts.market_universe import collection_group

        # This cohort must remain exact and optional as more assets are added.
        for market, symbols in {
            "tw": ("0051.TW", "0052.TW", "00692.TW"),
            "us": ("BAC", "CAT", "NEE", "PFE", "UNH", "UNP"),
        }.items():
            for symbol in symbols:
                with self.subTest(symbol=symbol):
                    row = expanded[symbol]
                    self.assertIn("dca", row["roles"])
                    self.assertFalse(row["required"])
                    self.assertEqual(collection_group(row), market)

    def test_market_groups_cover_and_partition_the_full_universe(self):
        from scripts.market_universe import collection_group

        groups = {row["symbol"]: collection_group(row) for row in DATA_ASSETS}
        self.assertEqual(set(groups.values()), {"us", "crypto", "tw"})
        for symbol, expected in {
            "00679B.TWO": "tw", "0050.TW": "tw", "^TWII": "tw",
            "SOL-USD": "crypto", "BTC-USD": "crypto", "GLD": "us",
            "GC=F": "us", "QQQ": "us", "TWD=X": "us",
        }.items():
            self.assertEqual(groups[symbol], expected)


if __name__ == "__main__":
    unittest.main()
