from datetime import date
import unittest

from scripts.live_market_layout import ASSETS, home
from scripts.report_layout import daily_close_range, report_dateline


class MarketUxTests(unittest.TestCase):
    def test_home_puts_observed_dates_above_tools_and_archives(self):
        doc = '# Test\n\n<nav class="report-entries">latest</nav>\n<p class="report-archives">archive</p>\n'
        states = {key: (None, date(2026, 12, 10), "資料待更新") for key in ASSETS}
        text = home(doc, states)
        self.assertLess(text.index("市場摘要"), text.index('aria-label="市場工具"'))
        self.assertLess(text.index('aria-label="市場工具"'), text.index('class="report-entries"'))
        self.assertEqual(text.count('行情截至 <time'), len(ASSETS))

    def test_daily_dates_use_closes_not_publish_date_or_freshness_notes(self):
        cells = lambda *values: '<tr>' + ''.join(f'<td>{value}</td>' for value in values) + '</tr>'
        table = '<table>' + cells("標的", "最新收盤", "日報狀態", "7 日報酬", "支撐 / 壓力", "信心", "資料日")
        table += cells("BTC", "98（2026-12-09）", "x", "0", "1", "中", "當日")
        table += cells("TAIEX", "100（2026-12-10）", "x", "0", "1", "中", "當日") + '</table>'
        self.assertEqual(daily_close_range(table), ("2026-12-09", "2026-12-10"))
        line = report_dateline("daily", "2026-12-11", table)
        self.assertIn('發布日</strong> <time datetime="2026-12-11">', line)
        self.assertIn('行情截至', line)
        self.assertIn('2026-12-09', line)
        self.assertIn('2026-12-10', line)

    def test_archived_weekly_without_preserved_close_dates_says_so(self):
        line = report_dateline("weekly", "2026-12-07", "")
        self.assertIn("原週報未記錄各標的收盤日", line)
        self.assertEqual(line.count("<time"), 1)
