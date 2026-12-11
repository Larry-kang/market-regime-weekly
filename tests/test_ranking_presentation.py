import unittest


class RankingPresentationTests(unittest.TestCase):
    def test_sources_are_separate_from_ranking_rows(self):
        from scripts.asset_ranking_layout import ranking, ranking_sources
        rows = [{"key": "aapl", "label": "Apple", "symbol": "AAPL", "kind": "stock",
                 "size_usd": 5.12e12, "value_date": "2026-12-09",
                 "shares_date": "2026-10-23", "filed": "2026-11-03",
                 "source": "https://www.sec.gov/Archives/example.htm"}]
        data = {"rows": rows, "pending": [], "omitted": []}
        page, sources = ranking(data), ranking_sources(data)
        self.assertIn('<time datetime="2026-12-09">', page)
        self.assertIn("5.12 兆美元", page)
        self.assertNotIn("資料口徑", page)
        self.assertNotIn("www.sec.gov", page)
        self.assertIn("目前沒有可排名的規模資料", page)
        self.assertIn("2026-10-23", sources)
        self.assertIn("2026-11-03", sources)
        self.assertIn("www.sec.gov/Archives/example.htm", sources)
        self.assertEqual(sources.count("<details"), 1)
        self.assertEqual(ranking_sources({"rows": []}), "")
