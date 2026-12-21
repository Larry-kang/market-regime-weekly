from datetime import date
import unittest

CIK = '0000320193'
APPLE = dict(end='2026-10-23', filed='2026-11-03', form='10-K',
             val=14532182000, accn='0000320193-26-000026')

def concept(*points, cik=320193):
    return dict(cik=cik, taxonomy='dei', tag='EntityCommonStockSharesOutstanding',
                units={'shares': list(points)})

class CompanySharesTests(unittest.TestCase):
    def test_sec_snapshot_exact_point_and_source(self):
        from scripts.company_shares import sec_facts
        data = sec_facts(concept(APPLE), CIK, date(2026, 12, 11))
        self.assertEqual(data[0]['shares'], 14532182000)
        self.assertEqual(data[0]['as_of'], '2026-10-23')
        self.assertEqual(data[0]['filed'], '2026-11-03')
        self.assertIn('/320193/000032019326000026/', data[0]['source'])

    def test_wrong_issuer_ambiguous_or_future_are_not_reused(self):
        from scripts.company_shares import sec_facts
        now = date(2026, 12, 11)
        self.assertEqual(sec_facts(concept(APPLE, cik=1), CIK, now), [])
        self.assertEqual(sec_facts(concept(APPLE, dict(APPLE, val=43)), CIK, now), [])
        self.assertEqual(sec_facts(concept(dict(APPLE, filed='2026-12-12')), CIK, now), [])
        self.assertEqual(sec_facts(concept(dict(APPLE, start='2026-07-01')), CIK, now), [])

    def test_estimate_disallows_unreleased_old_and_split_mismatched_shares(self):
        from scripts.company_shares import estimate, sec_facts
        now = date(2026, 12, 11)
        facts = sec_facts(concept(APPLE, dict(APPLE, val=14600000000, end='2026-12-01',
            filed='2026-12-10', accn='0000320193-26-000031')), CIK, now)
        close = date(2026, 12, 10)
        self.assertEqual(estimate(facts, [(close, 350, 0)], now, '2026-12-09')['size_usd'],
                         14532182000 * 350)
        self.assertIsNone(estimate(facts, [(close, 350, 2)], now, '2026-12-09'))
        self.assertIsNone(estimate(facts, [(close, 350, None)], now, '2026-12-09'))
        self.assertIsNone(estimate(facts, [(date(2027,4,10),350,0)], date(2027,4,10), '2027-04-10'))

    def test_transient_failure_does_not_replace_old_snapshot(self):
        from scripts.company_shares import merge_snapshot, sec_facts
        old = sec_facts(concept(APPLE), CIK, date(2026, 12, 11))
        self.assertEqual(merge_snapshot({'AAPL': old}, {'AAPL': []}), {'AAPL': old})
        self.assertEqual(merge_snapshot({'AAPL': old}, {'AAPL': old}), {'AAPL': old})

    def test_seed_produces_five_companies_from_cached_close(self):
        from datetime import datetime, timezone
        from scripts.asset_ranking_layout import company, issuer_stocks
        from unittest.mock import patch
        # The commit history evolves and may be rebased for splits. A fixed close
        # fixture keeps this pinned test independent from the daily state.
        fixture = {s: [dict(shares=14532182000, as_of="2026-10-23", filed="2026-11-03",
                            source="https://www.sec.gov/")] for s in ("AAPL","NVDA","AMZN","AVGO","MSFT")}
        with patch.dict(company, {"price_basis": lambda *_: [(date(2026,12,9), 352.27, 0)],
                                  "load_json": lambda *_: {"schema_version": 1, "issuers": fixture}}):
            rows = issuer_stocks(datetime(2026,12,11,8,tzinfo=timezone.utc))
        self.assertEqual({r['symbol'] for r in rows}, {'AAPL','NVDA','AMZN','AVGO','MSFT'})
        apple = next(r for r in rows if r['symbol'] == 'AAPL')
        self.assertEqual(apple['shares_date'], '2026-10-23')
        self.assertEqual(apple['filed'], '2026-11-03')
        self.assertAlmostEqual(apple['size_usd'] / 14532182000, 352.27, places=2)

    def test_default_sec_user_agent_is_sec_compliant(self):
        import re
        from unittest.mock import patch
        from scripts.company_shares import sec_user_agent
        with patch.dict("os.environ", {}, clear=True):
            ua = sec_user_agent()
        # SEC EDGAR requires a real contact email in User-Agent (and rejects GitHub URLs / noreply)
        self.assertRegex(ua, r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        self.assertNotIn("users.noreply.github.com", ua)
        self.assertNotIn("http://", ua)
        self.assertNotIn("https://", ua)
