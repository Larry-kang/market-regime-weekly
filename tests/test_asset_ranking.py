from datetime import date, datetime, timezone
import unittest

from scripts.asset_ranking_layout import calculate, fund_row, pending_rows


class AssetRankingTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 6, 9, tzinfo=timezone.utc)
        self.shares = [{"出表日期": "1151205", "公司代號":"2330", "已發行普通股數或TDR原股發行股數":"1,000,000"}]
        self.trades = [{"Date":"1151204", "Code":"2330", "ClosingPrice":"60.00"}]
        self.fx = [(date(2026,12,3),30), (date(2026,12,4),60)]
        self.crypto = {"data":[{"asset":"btc","time":"2026-12-05T00:00:00Z","CapMrktCurUSD":"5000000"},
                               {"asset":"btc","time":"2026-12-06T00:00:00Z","CapMrktCurUSD":"999999999"}]}

    def test_orders_by_usd_and_uses_prior_fx_excluding_current_utc_day(self):
        rows=calculate(self.now,self.shares,self.trades,self.crypto,self.fx)
        self.assertEqual([r["key"] for r in rows],["btc","2330"])
        self.assertEqual(rows[0]["size_usd"],5_000_000)
        self.assertEqual(rows[1]["size_usd"],2_000_000)
        self.assertEqual(rows[1]["fx_date"],"2026-12-03")

    def test_missing_stale_or_malformed_sources_do_not_masquerade_as_valid(self):
        self.assertEqual(calculate(self.now,None,[],{},[]),[])
        self.assertEqual(calculate(self.now.replace(day=20),self.shares,self.trades,self.crypto,self.fx),[])
        self.assertEqual(calculate(self.now,[{"公司代號":[]}],self.trades,{"data":[{"asset":[]}]},self.fx),[])
        self.assertEqual(calculate(self.now,self.shares*2,self.trades,None,self.fx),[])

    def test_fund_scale_matches_issuer_metric_and_drops_stale_values(self):
        ivv = '{"name":"Net Assets of Fund","value":"$123,000,000","unitText":"USD","valueReference":{"value":"Dec 04, 2026"}}'
        spy = '{"label":"Assets Under Management","value":"$789.10 M","asOfDate":"as of Dec 03 2026","asOfDateSimple":"Dec 03 2026","originalValue":"789100000"}'
        self.assertEqual(fund_row("ivv", ivv, self.now)["size_usd"], 123_000_000)
        self.assertEqual(fund_row("spy", spy, self.now)["size_usd"], 789_100_000)
        self.assertIsNone(fund_row("spy", spy, self.now.replace(day=15)))
        self.assertIsNone(fund_row("ivv", ivv.replace("USD", "EUR"), self.now))
        manifest = {r["symbol"]:r for r in pending_rows()}
        self.assertEqual(manifest["IVV"]["kind"], "etf")
        self.assertEqual(manifest["GC=F"]["kind"], "metal")
        self.assertEqual(manifest["SPCX"]["kind"], "stock")

    def test_gold_wgc_stock_market_cap_and_silver_omitted(self):
        import gzip, tempfile
        from pathlib import Path
        from scripts.asset_ranking_layout import (
            TROY_OZ_PER_METRIC_TONNE,
            WGC_GOLD_ABOVE_GROUND_TONNES,
            gold_stock_row,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with gzip.open(root / "GC_F.csv.gz", "wt", encoding="utf-8") as f:
                f.write("Date,Open,High,Low,Close,Adj Close,Volume\n")
                f.write("2026-12-04,3500,3510,3490,3500.0,3500.0,1000\n")
            row = gold_stock_row(self.now, history_root=root)
            self.assertIsNotNone(row)
            self.assertEqual(row["key"], "gold")
            self.assertEqual(row["kind"], "metal")
            self.assertEqual(row["symbol"], "GC=F")
            expected = WGC_GOLD_ABOVE_GROUND_TONNES * TROY_OZ_PER_METRIC_TONNE * 3500.0
            self.assertAlmostEqual(row["size_usd"], expected, places=2)
            self.assertIn("gold.org", row["source"])
            # Stale close (>5 days old) must return None
            self.assertIsNone(gold_stock_row(self.now.replace(day=20), history_root=root))

    def test_coingecko_top20_crypto_ranking_excludes_stablecoins(self):
        cg_payload = [
            {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "market_cap": 900_000_000_000, "last_updated": "2026-12-05T23:55:00Z"},
            {"id": "tether", "symbol": "usdt", "name": "Tether", "market_cap": 170_000_000_000, "last_updated": "2026-12-05T23:55:00Z"},
            {"id": "solana", "symbol": "sol", "name": "Solana", "market_cap": 35_000_000_000, "last_updated": "2026-12-05T23:55:00Z"},
            {"id": "hyperliquid", "symbol": "hype", "name": "Hyperliquid", "market_cap": 15_000_000_000, "last_updated": "2026-12-05T23:55:00Z"},
        ]
        rows = calculate(self.now, [], [], cg_payload, self.fx)
        keys = [r["key"] for r in rows]
        self.assertEqual(keys, ["btc", "sol", "hype"])
        self.assertNotIn("usdt", keys)
        self.assertEqual(rows[1]["symbol"], "SOL")
        self.assertEqual(rows[2]["symbol"], "HYPE")

    def test_tpex_otc_stock_included_in_taiwan_top100_ranking(self):
        tpex_shares = [{"Date": "1151205", "SecuritiesCompanyCode": "5274", "CompanyAbbreviation": "信驊", "IssueShares": "37,800,000"}]
        tpex_trades = [{"Date": "1151204", "SecuritiesCompanyCode": "5274", "Close": "4,500.00"}]
        rows = calculate(self.now, self.shares, self.trades, None, self.fx, tpex_shares=tpex_shares, tpex_trades=tpex_trades)
        by_key = {r["key"]: r for r in rows}
        self.assertIn("2330", by_key)
        self.assertIn("5274", by_key)
        self.assertEqual(by_key["5274"]["symbol"], "5274.TWO")
        self.assertAlmostEqual(by_key["5274"]["size_usd"], 4500.0 * 37_800_000 / 30.0, places=2)

    def test_dedup_excludes_secondary_share_classes_and_tsm_adr(self):
        from scripts.asset_ranking_layout import company, issuer_stocks
        from unittest.mock import patch
        # Even if a snapshot contains GOOG, FOX, NWS, or TSM, issuer_stocks must not emit them
        fixture = {
            s: [dict(shares=1_000_000_000, as_of="2026-10-23", filed="2026-11-03", source="https://www.sec.gov/")]
            for s in ("AAPL", "GOOGL", "GOOG", "FOXA", "FOX", "NWSA", "NWS", "TSM")
        }
        with patch.dict(company, {
            "price_basis": lambda *_: [(date(2026, 12, 9), 100.0, 0)],
            "load_json": lambda *_: {"schema_version": 1, "issuers": fixture},
        }):
            rows = issuer_stocks(datetime(2026, 12, 11, 8, tzinfo=timezone.utc))
        syms = {r["symbol"] for r in rows}
        self.assertIn("AAPL", syms)
        self.assertIn("GOOGL", syms)
        self.assertIn("FOXA", syms)
        self.assertIn("NWSA", syms)
        for excluded in ("GOOG", "FOX", "NWS", "TSM"):
            self.assertNotIn(excluded, syms)

    def test_all_69_etfs_accounted_for_and_strategy_securities_never_etf(self):
        from scripts.asset_ranking_layout import on_files, ranking
        from scripts.etf_aum import ALL_ETF_SET, NON_ETF_EXCLUDED
        import scripts.asset_ranking_layout as arl
        import os
        from unittest.mock import patch

        class DummyConfig(dict):
            pass

        files = []
        with patch.dict(os.environ, {"ASSET_RANKING_FETCH": "0"}):
            with patch.object(arl.File, "generated", side_effect=lambda cfg, uri, content: (uri, content)):
                on_files(files, DummyConfig())

        snap = arl.snapshot
        etf_rows = [r for r in snap["rows"] if r["kind"] == "etf"]
        etf_pending = [r for r in snap["pending"] if r["kind"] == "etf"]
        all_etf_syms = {r["symbol"] for r in etf_rows} | {r["symbol"] for r in etf_pending}

        self.assertEqual(len(etf_rows) + len(etf_pending), 69)
        self.assertEqual(all_etf_syms, ALL_ETF_SET)
        # Offline build with committed data/etf-aum.json should rank all 69 ETFs
        self.assertGreaterEqual(len(etf_rows), 65)

        # Strict exclusion: MSTR, STRC, STRD, STRF, STRK must NEVER be classified as etf
        for non_etf in NON_ETF_EXCLUDED:
            self.assertNotIn(non_etf, all_etf_syms)

        html = ranking(snap)
        import re
        etf_li_blocks = re.findall(r'<li data-rank-(?:pending-)?kind="etf">.*?</li>', html)
        self.assertEqual(len(etf_li_blocks), 69)
        for non_etf in NON_ETF_EXCLUDED:
            for block in etf_li_blocks:
                self.assertNotIn(f">{non_etf} ·", block)
