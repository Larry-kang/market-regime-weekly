from datetime import date, datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from scripts.etf_aum import (
    NON_ETF_EXCLUDED,
    TW_ETF_SYMBOLS,
    US_ETF_SYMBOLS,
    etf_registry,
    parse_tw_mis_etfs,
    parse_twse_t187ap47_fallback,
    parse_yahoo_us_etf,
    resolve_etf_rows,
)


class EtfAumRegistryTests(unittest.TestCase):
    def test_registry_has_exact_69_etfs_and_excludes_strategy_securities(self):
        self.assertEqual(len(US_ETF_SYMBOLS), 46)
        self.assertEqual(len(TW_ETF_SYMBOLS), 23)
        reg = etf_registry()
        self.assertEqual(len(reg), 69)
        syms = {r["symbol"] for r in reg}
        self.assertEqual(syms, set(US_ETF_SYMBOLS) | set(TW_ETF_SYMBOLS))
        for non_etf in ("MSTR", "STRC", "STRD", "STRF", "STRK"):
            self.assertIn(non_etf, NON_ETF_EXCLUDED)
            self.assertNotIn(non_etf, syms)


class EtfAumParserTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 21, 10, tzinfo=timezone.utc)
        self.fx = [(date(2026, 12, 18), 32.0), (date(2026, 12, 21), 31.5)]
        self.reg = etf_registry()

    def test_parse_tw_mis_etfs_handles_commas_otc_bond_etfs_and_prior_fx(self):
        payload = {
            "a1": [
                {
                    "msgArray": [
                        {"a": "0050", "b": "元大台灣50", "c": "27,080,000,000", "f": "92.95", "i": "20261221"},
                        {"a": "00679B", "b": "元大美債20年", "c": "5,634,692,000", "f": "26.39", "i": "20261221"},
                        {"a": "00999", "b": "NotTracked", "c": "1000", "f": "10.0", "i": "20261221"},
                    ]
                }
            ]
        }
        rows = parse_tw_mis_etfs(payload, self.reg, self.fx, self.now)
        self.assertIn("tw0050", rows)
        self.assertIn("tw00679b", rows)
        self.assertEqual(len(rows), 2)
        expected_0050 = 27_080_000_000 * 92.95 / 32.0
        self.assertAlmostEqual(rows["tw0050"]["size_usd"], expected_0050, places=2)
        self.assertEqual(rows["tw0050"]["fx_date"], "2026-12-18")
        self.assertEqual(rows["tw0050"]["kind"], "etf")
        self.assertEqual(rows["tw00679b"]["symbol"], "00679B.TWO")

    def test_parse_tw_mis_etfs_drops_stale_or_invalid_rows(self):
        payload = {
            "a1": [
                {
                    "msgArray": [
                        {"a": "0050", "c": "0", "f": "92.95", "i": "20261221"},
                        {"a": "0056", "c": "1000000", "f": "45.0", "i": "20261201"},
                    ]
                }
            ]
        }
        rows = parse_tw_mis_etfs(payload, self.reg, self.fx, self.now)
        self.assertEqual(rows, {})

    def test_parse_twse_t187ap47_fallback_computes_usd_size(self):
        t47 = [{"出表日期": "1151220", "基金代號": "0050", "發行單位數/轉換數": "27059000000"}]
        trades = [{"Date": "1151218", "Code": "0050", "ClosingPrice": "90.00"}]
        fx = [(date(2026, 12, 17), 32.0), (date(2026, 12, 18), 31.0)]
        rows = parse_twse_t187ap47_fallback(t47, trades, self.reg, fx, self.now)
        self.assertIn("tw0050", rows)
        self.assertAlmostEqual(rows["tw0050"]["size_usd"], 27_059_000_000 * 90.0 / 32.0, places=2)
        self.assertEqual(rows["tw0050"]["fx_date"], "2026-12-17")

    def test_parse_yahoo_us_etf_validates_currency_and_value(self):
        entry = next(r for r in self.reg if r["symbol"] == "VT")
        row = parse_yahoo_us_etf(entry, {"totalAssets": 100_843_872_256, "currency": "USD"}, self.now)
        self.assertIsNotNone(row)
        self.assertEqual(row["key"], "vt")
        self.assertEqual(row["kind"], "etf")
        self.assertEqual(row["size_usd"], 100_843_872_256.0)
        # Non-USD or missing value rejected
        self.assertIsNone(parse_yahoo_us_etf(entry, {"totalAssets": 100_000, "currency": "EUR"}, self.now))
        self.assertIsNone(parse_yahoo_us_etf(entry, {"totalAssets": None, "netAssets": None, "currency": "USD"}, self.now))

    def test_resolve_etf_rows_uses_snapshot_and_puts_missing_in_pending_without_fabrication(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap_path = Path(tmp) / "etf-aum.json"
            snap = {
                "schema_version": 1,
                "generated_at": "2026-12-21T08:00:00+00:00",
                "funds": {
                    "spy": {
                        "key": "spy",
                        "label": "SPDR S&P 500 ETF Trust",
                        "symbol": "SPY",
                        "kind": "etf",
                        "market": "us",
                        "size_usd": 783_604_776_960.0,
                        "value_date": "2026-12-18",
                        "source": "https://www.ssga.com/us/en/intermediary/etfs/spdr-sp-500-etf-trust-spy",
                    }
                },
                "pending": {"btci": "aum_source_unavailable"},
            }
            snap_path.write_text(json.dumps(snap), encoding="utf-8")
            ranked, pending = resolve_etf_rows(self.now, live_fetch=False, snapshot_path=snap_path)
            self.assertEqual([r["key"] for r in ranked], ["spy"])
            self.assertEqual(len(ranked) + len(pending), 69)
            pending_syms = {p["symbol"] for p in pending}
            self.assertIn("BTCI", pending_syms)
            for non_etf in NON_ETF_EXCLUDED:
                self.assertNotIn(non_etf, pending_syms)


if __name__ == "__main__":
    unittest.main()
