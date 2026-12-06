from types import SimpleNamespace
from unittest import TestCase

from scripts.report_layout import _TABLE, _table_layout, report_nav, weekly_cards


class ReportLayoutTests(TestCase):
    def test_weekly_card_keeps_values_and_escapes_content(self):
        head = ["標的", "週期階段", "均線", "日線", "週線", "風險"]
        cards = weekly_cards(head, [["S&P 500", "過熱", "-6%", "短線", "週線", "<關鍵>"]])
        self.assertIn("S&amp;P 500", cards)
        self.assertIn('週期階段：<span class="phase-chip phase-hot">過熱</span>', cards)
        self.assertIn("<dt>風險</dt><dd>&lt;關鍵&gt;</dd>", cards)
        self.assertEqual(weekly_cards(head, [["BTC", "過熱"]]), "")

    def test_compact_table_keeps_data_and_adds_column_and_row_headers(self):
        table = "<table><tr><th>標的</th><th>階段</th></tr><tr><td>BTC</td><td>過渡</td></tr></table>"
        result = _table_layout(_TABLE.search(table), True)
        self.assertIn('<th scope="row">BTC</th>', result)
        self.assertIn('<th scope="col">階段</th>', result)
        self.assertIn("<td>過渡</td>", result)
        self.assertNotIn("weekly-cards", result)

    def test_previous_and_next_use_actual_available_dates(self):
        class Files(list):
            def get_file_from_path(self, src):
                return next((f for f in self if f.src_uri == src), None)
        current = SimpleNamespace(url="weekly/2026-12-01/",src_uri="weekly/2026-12-01.md")
        files = Files([current, SimpleNamespace(url="weekly/",src_uri="weekly/index.md"),
                       SimpleNamespace(url="weekly/2026-11-24/",src_uri="weekly/2026-11-24.md"),
                       SimpleNamespace(url="weekly/2026-12-12/",src_uri="weekly/2026-12-12.md")])
        top,bottom=report_nav(current,files,"weekly","2026-12-01")
        self.assertIn('href="../"',top)
        self.assertIn('href="../2026-11-24/" rel="prev"',bottom)
        self.assertIn('href="../2026-12-12/" rel="next"',bottom)
