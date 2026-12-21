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




class Phase1UniverseRegistryTests(unittest.TestCase):
    def test_structured_registry_files_exist_and_load(self):
        from pathlib import Path
        from scripts.market_universe import UNIVERSE_DIR, load_universe_registry

        self.assertTrue(UNIVERSE_DIR.is_dir())
        for name in ("core.json", "metals.json", "crypto_top20.json", "tw_top100.json", "dca_expansion.json"):
            self.assertTrue((UNIVERSE_DIR / name).is_file(), f"missing {name}")
        loaded = load_universe_registry()
        self.assertEqual(len(loaded), len(DATA_ASSETS))

    def test_metals_registry_has_five_futures_and_five_etfs(self):
        from scripts.market_universe import metals_registry

        metals = metals_registry()
        symbols = {m["symbol"] for m in metals}
        expected_futures = {"GC=F", "SI=F", "PL=F", "PA=F", "HG=F"}
        expected_etfs = {"GLD", "SLV", "PPLT", "PALL", "CPER"}
        self.assertTrue(expected_futures <= symbols)
        self.assertTrue(expected_etfs <= symbols)
        hub = {a["symbol"] for a in DATA_ASSETS}
        self.assertTrue((expected_futures | expected_etfs) <= hub)

    def test_crypto_top20_registry_has_20_non_stablecoin_assets_with_coingecko_ids(self):
        from scripts.market_universe import crypto_top20_registry

        cryptos = crypto_top20_registry()
        self.assertEqual(len(cryptos), 20)
        ids = [c["coingecko_id"] for c in cryptos]
        symbols = [c["symbol"] for c in cryptos]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(symbols), len(set(symbols)))
        for stable in ("tether", "usd-coin", "dai", "usds", "ethena-usde", "paypal-usd", "tether-gold"):
            self.assertNotIn(stable, ids)
        for special in ("HYPE32196-USD", "UNI7083-USD", "CC37263-USD", "SOL-USD", "TRX-USD"):
            self.assertIn(special, symbols)
        hub = {a["symbol"] for a in DATA_ASSETS}
        for s in symbols:
            self.assertIn(s, hub)

    def test_tw_top100_registry_has_100_companies_including_tpex(self):
        from scripts.market_universe import collection_group, tw_top100_registry

        tw100 = tw_top100_registry()
        self.assertEqual(len(tw100), 100)
        tw_syms = [r["symbol"] for r in tw100]
        self.assertEqual(len(tw_syms), len(set(tw_syms)))
        tpex = [r for r in tw100 if r["symbol"].endswith(".TWO")]
        twse = [r for r in tw100 if r["symbol"].endswith(".TW")]
        self.assertGreaterEqual(len(tpex), 10)
        self.assertEqual(len(tpex) + len(twse), 100)
        hub = {a["symbol"]: a for a in DATA_ASSETS}
        for r in tw100:
            self.assertIn(r["symbol"], hub)
            self.assertEqual(collection_group(hub[r["symbol"]]), "tw")

    def test_dca_metals_category_includes_futures_and_etfs(self):
        import tempfile
        from pathlib import Path
        from scripts.dca_universe_layout import GROUPS, catalog, references

        self.assertIn("金屬", GROUPS)
        sample_assets = [
            {"key": "gold", "label": "Gold", "symbol": "GC=F", "category": "macro", "roles": ["public_report", "macro", "metal_future", "dca"]},
            {"key": "platinum", "label": "鉑金期貨", "symbol": "PL=F", "category": "metal_future", "roles": ["metals", "metal_future", "dca"]},
            {"key": "gld", "label": "SPDR 黃金信託", "symbol": "GLD", "category": "commodity_etf", "roles": ["dca", "metals"]},
            {"key": "cper", "label": "美國銅指數 ETF", "symbol": "CPER", "category": "commodity_etf", "roles": ["dca", "metals"]},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            for row in sample_assets:
                (cache / (row["symbol"].replace("=", "_") + ".csv.gz")).touch()
            rows = catalog(sample_assets, cache)
            by_sym = {sym: (title, cur, grp) for sym, title, cur, grp in rows}
            for sym in ("GC=F", "PL=F", "GLD", "CPER"):
                self.assertIn(sym, by_sym)
                self.assertEqual(by_sym[sym][2], "金屬")
                self.assertEqual(by_sym[sym][1], "USD")
            refs_html = references(sample_assets)
            self.assertIn("GC=F", refs_html)




class Phase2UniverseRegistryTests(unittest.TestCase):
    def test_us_sp500_ndx_registry_loads_and_expands_universe(self):
        from scripts.market_universe import UNIVERSE_DIR, us_sp500_ndx_registry, collection_group

        self.assertTrue((UNIVERSE_DIR / "us_sp500_ndx.json").is_file())
        added = us_sp500_ndx_registry()
        self.assertGreaterEqual(len(added), 450)
        self.assertGreaterEqual(len(DATA_ASSETS), 700)

        hub = {a["symbol"]: a for a in DATA_ASSETS}
        # Yahoo hyphen formatting for share classes
        for sym in ("BRK-B", "BF-B", "GOOG", "GOOGL", "FOX", "FOXA", "NWS", "NWSA"):
            self.assertIn(sym, hub)
            self.assertNotIn(".", sym)
        for item in added:
            self.assertIn(item["symbol"], hub)
            self.assertEqual(item["category"], "equity")
            self.assertFalse(item["required"])
            self.assertEqual(collection_group(item), "us")
            self.assertRegex(item.get("cik", ""), r"^\d{10}$")
            self.assertIn("dca", item.get("roles", []))



class GlobalEtfsRegistryTests(unittest.TestCase):
    def test_global_etfs_registry_adds_14_popular_etfs(self):
        from scripts.market_universe import UNIVERSE_DIR, collection_group, global_etfs_registry

        self.assertTrue((UNIVERSE_DIR / "global_etfs.json").is_file())
        added = global_etfs_registry()
        expected = {
            "VT", "VEA", "VWO", "VUG", "VTV", "VIG",
            "AGG", "TLT", "SGOV", "FBTC", "ETHA", "SOXX", "XLK", "XLF",
        }
        symbols = {item["symbol"] for item in added}
        self.assertEqual(symbols, expected)
        hub = {a["symbol"]: a for a in DATA_ASSETS}
        for sym in expected:
            self.assertIn(sym, hub)
            self.assertEqual(collection_group(hub[sym]), "us")
            self.assertIn("dca", hub[sym].get("roles", []))
            self.assertIn("size_watchlist", hub[sym].get("roles", []))
            self.assertFalse(hub[sym]["required"])


if __name__ == "__main__":
    unittest.main()
