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

    def test_expanded_issuers_deduplicates_multiclass_and_cross_listed_adr(self):
        from scripts.company_shares import (
            CROSS_LISTED_EXCLUDED,
            DUPLICATE_SHARE_CLASSES,
            ISSUERS,
        )
        # Expanded universe covers ~500+ unique US companies
        self.assertGreaterEqual(len(ISSUERS), 500)
        # Multi-class secondary tickers excluded to prevent double counting
        for dup, primary in (("GOOG", "GOOGL"), ("FOX", "FOXA"), ("NWS", "NWSA")):
            self.assertEqual(DUPLICATE_SHARE_CLASSES.get(dup), primary)
            self.assertNotIn(dup, ISSUERS)
            self.assertIn(primary, ISSUERS)
        # Cross-listed TSM ADR excluded because 2330.TW represents TSMC
        self.assertEqual(CROSS_LISTED_EXCLUDED.get("TSM"), "2330.TW")
        self.assertNotIn("TSM", ISSUERS)
        # Every issuer CIK must be unique (0 duplicate CIKs)
        ciks = [cik for _, cik in ISSUERS.values()]
        self.assertEqual(len(ciks), len(set(ciks)))

    def test_fetch_concept_retries_on_429_and_returns_none_on_404(self):
        import io
        from urllib.error import HTTPError
        from unittest.mock import patch
        from scripts.company_shares import fetch_concept

        class FakeResp:
            def __init__(self, body):
                self._body = body.encode("utf-8")
            def read(self, _n=None):
                return self._body
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        calls = {"n": 0}
        def fake_urlopen(req, timeout=20):
            calls["n"] += 1
            if calls["n"] == 1:
                raise HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "0"}, io.BytesIO(b""))
            return FakeResp('{"cik": 320193, "taxonomy": "dei"}')

        with patch("scripts.company_shares.urlopen", side_effect=fake_urlopen):
            res = fetch_concept("0000320193", retries=3, sleep=lambda _s: None)
        self.assertEqual(res["cik"], 320193)
        self.assertEqual(calls["n"], 2)

        def fake_404(req, timeout=20):
            raise HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))

        with patch("scripts.company_shares.urlopen", side_effect=fake_404):
            self.assertIsNone(fetch_concept("0000937966", retries=3, sleep=lambda _s: None))

    def test_us_gaap_and_wavg_basic_fallbacks_and_brk_b_guard(self):
        from scripts.company_shares import WAVG_EXCLUDED, sec_facts, wavg_basic_facts

        now = date(2026, 12, 21)
        self.assertIn("BRK-B", WAVG_EXCLUDED)
        # Fallback 1: us-gaap CommonStockSharesOutstanding
        gaap_payload = {
            "cik": 1652044,
            "taxonomy": "us-gaap",
            "tag": "CommonStockSharesOutstanding",
            "units": {"shares": [
                {"end": "2026-09-30", "filed": "2026-10-29", "form": "10-Q",
                 "val": 12294000000, "accn": "0001652044-26-000090"}
            ]},
        }
        f1 = sec_facts(gaap_payload, "0001652044", now, taxonomy="us-gaap", tag="CommonStockSharesOutstanding")
        self.assertEqual(len(f1), 1)
        self.assertEqual(f1[0]["shares"], 12294000000)

        # Fallback 2: us-gaap WeightedAverageNumberOfSharesOutstandingBasic (prefers 3-month quarter)
        wavg_payload = {
            "cik": 1326801,
            "taxonomy": "us-gaap",
            "tag": "WeightedAverageNumberOfSharesOutstandingBasic",
            "units": {"shares": [
                {"start": "2026-01-01", "end": "2026-09-30", "filed": "2026-10-22", "form": "10-Q",
                 "val": 2543000000, "accn": "0001326801-26-000070"},
                {"start": "2026-07-01", "end": "2026-09-30", "filed": "2026-10-22", "form": "10-Q",
                 "val": 2552000000, "accn": "0001326801-26-000070"},
            ]},
        }
        f2 = wavg_basic_facts(wavg_payload, "0001326801", now)
        self.assertEqual(len(f2), 1)
        self.assertEqual(f2[0]["shares"], 2552000000)
        self.assertEqual(f2[0]["as_of"], "2026-09-30")
