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
