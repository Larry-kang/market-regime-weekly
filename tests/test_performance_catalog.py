import json
import unittest
from pathlib import Path

from scripts.performance_catalog import classify


def rows(*symbols):
    return [{"symbol": symbol, "label": symbol} for symbol in symbols]


def by_symbol(result):
    return {row["symbol"]: row for row in result}


class PerformanceCatalogTests(unittest.TestCase):
    def test_real_manifest_classification_counts_and_schema(self):
        manifest_path = Path(__file__).resolve().parent.parent / "docs" / "data" / "universe.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))["assets"]

        result = classify(manifest)

        self.assertEqual(len(result), 590)
        self.assertEqual(len({row["symbol"] for row in result}), len(result))
        for row in result:
            self.assertEqual(
                set(row),
                {"symbol", "label", "market", "currency", "group", "subtype", "leverage"},
            )
            self.assertIn(row["market"], {"tw", "us"})
            self.assertEqual(row["currency"], "TWD" if row["market"] == "tw" else "USD")
            self.assertIn(row["group"], {"stock", "etf", "leveraged"})
            self.assertIsInstance(row["subtype"], str)
            self.assertTrue(row["subtype"])
            self.assertIn(row["leverage"], {None, 2, 3})
            if row["group"] == "leveraged":
                self.assertIn(row["leverage"], {2, 3})
            else:
                self.assertIsNone(row["leverage"])

    def test_nonleveraged_stock_and_etf(self):
        result = by_symbol(classify(rows("2330.TW", "AAPL", "QQQ", "00679B.TWO")))

        self.assertEqual(result["2330.TW"]["market"], "tw")
        self.assertEqual(result["2330.TW"]["currency"], "TWD")
        self.assertEqual(result["2330.TW"]["group"], "stock")
        self.assertEqual(result["2330.TW"]["subtype"], "stock")
        self.assertIsNone(result["2330.TW"]["leverage"])

        self.assertEqual(result["AAPL"]["market"], "us")
        self.assertEqual(result["AAPL"]["currency"], "USD")
        self.assertEqual(result["AAPL"]["group"], "stock")
        self.assertIsNone(result["AAPL"]["leverage"])

        self.assertEqual(result["QQQ"]["group"], "etf")
        self.assertEqual(result["QQQ"]["subtype"], "broad")
        self.assertIsNone(result["QQQ"]["leverage"])

        self.assertEqual(result["00679B.TWO"]["group"], "etf")
        self.assertEqual(result["00679B.TWO"]["subtype"], "bonds")

    def test_daily_2x_and_3x_leveraged(self):
        result = by_symbol(
            classify(rows("00631L.TW", "00670L.TW", "00685L.TW", "QLD", "TQQQ"))
        )

        for symbol in ("00631L.TW", "00670L.TW", "00685L.TW", "QLD"):
            with self.subTest(symbol=symbol):
                self.assertEqual(result[symbol]["group"], "leveraged")
                self.assertEqual(result[symbol]["leverage"], 2)
                self.assertEqual(result[symbol]["subtype"], "daily_2x")
        self.assertEqual(result["00631L.TW"]["market"], "tw")
        self.assertEqual(result["00631L.TW"]["currency"], "TWD")
        self.assertEqual(result["QLD"]["market"], "us")
        self.assertEqual(result["QLD"]["currency"], "USD")

        self.assertEqual(result["TQQQ"]["group"], "leveraged")
        self.assertEqual(result["TQQQ"]["leverage"], 3)
        self.assertEqual(result["TQQQ"]["subtype"], "daily_3x")

    def test_excluded_mixed_commodity_and_crypto_products(self):
        result = classify(rows("NTSD", "IBIT", "FBTC", "ETHA", "GLD", "SLV", "BTCI", "BITU", "BITX", "GOOG"))

        self.assertEqual(result, [])

    def test_sp500_ndx_primary_us_stocks_included_and_secondary_classes_excluded(self):
        result = by_symbol(classify(rows("FOXA", "FOX", "NWSA", "NWS", "JPM", "LIN", "BKNG", "INTU", "PDD")))
        for primary in ("FOXA", "NWSA", "JPM", "LIN", "BKNG", "INTU", "PDD"):
            self.assertIn(primary, result)
            self.assertEqual(result[primary]["market"], "us")
            self.assertEqual(result[primary]["group"], "stock")
        self.assertEqual(result["PDD"]["subtype"], "adr")
        for secondary in ("FOX", "NWS"):
            self.assertNotIn(secondary, result)

    def test_googl_included_goog_excluded(self):
        result = by_symbol(classify(rows("GOOG", "GOOGL")))

        self.assertNotIn("GOOG", result)
        self.assertEqual(result["GOOGL"]["group"], "stock")
        self.assertEqual(result["GOOGL"]["subtype"], "stock")

    def test_no_suffix_based_classification_or_ticker_inference(self):
        result = classify(
            rows(
                "9999.TW",
                "XYZL.TW",
                "FAKE",
                "AAPL.TW",
                "2330.TWO",
                "00631L.TWO",
                "00679B.TW",
                "ASML.AS",
                "2222.SR",
                "005930.KS",
                "BTC-USD",
                "^TWII",
            )
        )

        self.assertEqual(result, [])

    def test_taiwan_two_and_listing_country_membership(self):
        result = by_symbol(
            classify(rows("00687B.TWO", "00937B.TWO", "00948B.TWO", "00662.TW", "00646.TW", "TSM", "ASML"))
        )

        for symbol in ("00687B.TWO", "00937B.TWO", "00948B.TWO"):
            with self.subTest(symbol=symbol):
                self.assertEqual(result[symbol]["market"], "tw")
                self.assertEqual(result[symbol]["currency"], "TWD")
                self.assertEqual(result[symbol]["group"], "etf")
                self.assertEqual(result[symbol]["subtype"], "bonds")

        # Foreign-underlying ETFs listed in Taiwan remain Taiwan listings.
        for symbol in ("00662.TW", "00646.TW"):
            with self.subTest(symbol=symbol):
                self.assertEqual(result[symbol]["market"], "tw")
                self.assertEqual(result[symbol]["currency"], "TWD")
                self.assertEqual(result[symbol]["subtype"], "foreign")

        # US-listed securities remain US listings regardless of ultimate domicile.
        self.assertEqual(result["TSM"]["market"], "us")
        self.assertEqual(result["TSM"]["currency"], "USD")
        self.assertEqual(result["ASML"]["market"], "us")
        self.assertEqual(result["ASML"]["currency"], "USD")

    def test_adr_and_registry_share_subtypes(self):
        result = by_symbol(classify(rows("TSM", "ARM", "ASML")))

        self.assertEqual(result["TSM"]["subtype"], "adr")
        self.assertEqual(result["ARM"]["subtype"], "adr")
        # ASML's US listing is a registry share, not a literal ADR.
        self.assertEqual(result["ASML"]["subtype"], "stock")
        self.assertEqual(result["ASML"]["group"], "stock")

    def test_taiwan_etf_subtype_groups(self):
        result = by_symbol(
            classify(
                rows(
                    "0050.TW", "006208.TW",
                    "00757.TW", "00909.TW",
                    "0056.TW", "00713.TW", "00878.TW", "00915.TW",
                    "00919.TW", "00929.TW", "00940.TW",
                )
            )
        )

        expected = {
            "0050.TW": "broad",
            "006208.TW": "broad",
            "00757.TW": "sector",
            "00909.TW": "sector",
            "0056.TW": "income",
            "00713.TW": "income",
            "00878.TW": "income",
            "00915.TW": "income",
            "00919.TW": "income",
            "00929.TW": "income",
            "00940.TW": "income",
        }
        for symbol, subtype in expected.items():
            with self.subTest(symbol=symbol):
                self.assertEqual(result[symbol]["group"], "etf")
                self.assertEqual(result[symbol]["subtype"], subtype)
                self.assertEqual(result[symbol]["market"], "tw")

    def test_us_etf_subtype_groups(self):
        result = by_symbol(
            classify(
                rows(
                    "VOO", "VTI", "SPY", "IVV",
                    "VXUS", "BND",
                    "SMH", "MAGS", "MOAT",
                    "ISPY", "JEPI", "JEPQ", "QQQI", "SPYI", "QYLD", "SCHD", "YMAG",
                    "PFF", "BOXX",
                )
            )
        )

        expected = {
            "VOO": "broad",
            "VTI": "broad",
            "SPY": "broad",
            "IVV": "broad",
            "VXUS": "foreign",
            "BND": "bonds",
            "SMH": "sector",
            "MAGS": "sector",
            "MOAT": "sector",
            "ISPY": "income",
            "JEPI": "income",
            "JEPQ": "income",
            "QQQI": "income",
            "SPYI": "income",
            "QYLD": "income",
            "SCHD": "income",
            "YMAG": "income",
            "PFF": "other",
            "BOXX": "other",
        }
        for symbol, subtype in expected.items():
            with self.subTest(symbol=symbol):
                self.assertEqual(result[symbol]["group"], "etf")
                self.assertEqual(result[symbol]["subtype"], subtype)
                self.assertEqual(result[symbol]["market"], "us")

    def test_label_preserved_and_symbol_fallback(self):
        result = classify([{"symbol": "2330.TW", "label": "台積電"}, {"symbol": "AAPL"}])

        self.assertEqual(result[0]["label"], "台積電")
        self.assertEqual(result[1]["label"], "AAPL")

    def test_manifest_order_is_stable_and_duplicates_removed(self):
        result = classify(rows("TQQQ", "2330.TW", "TQQQ", "0050.TW", "2330.TW"))

        self.assertEqual([row["symbol"] for row in result], ["TQQQ", "2330.TW", "0050.TW"])

    def test_empty_input(self):
        self.assertEqual(classify([]), [])


    def test_global_etf_expansion_non_crypto_etfs_classified(self):
        result = by_symbol(
            classify(
                rows("VT", "VEA", "VWO", "VUG", "VTV", "VIG", "AGG", "TLT", "SGOV", "SOXX", "XLK", "XLF")
            )
        )
        self.assertEqual(len(result), 12)
        for sym, subtype in {
            "VT": "broad", "VUG": "broad", "VTV": "broad", "VIG": "broad",
            "VEA": "foreign", "VWO": "foreign",
            "AGG": "bonds", "TLT": "bonds", "SGOV": "bonds",
            "SOXX": "sector", "XLK": "sector", "XLF": "sector",
        }.items():
            self.assertEqual(result[sym]["market"], "us")
            self.assertEqual(result[sym]["group"], "etf")
            self.assertEqual(result[sym]["subtype"], subtype)


if __name__ == "__main__":
    unittest.main()
