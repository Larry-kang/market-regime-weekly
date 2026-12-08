import re
import unittest
from types import SimpleNamespace

from scripts.report_layout import add_mobile_cards, on_post_page


def comparison(with_freshness=True):
    headers = ["標的", "最新收盤", "日報狀態", "7 日報酬", "支撐 / 壓力", "信心"]
    cells = ["S&amp;P 500", "100（2026-12-03）", "偏多震盪", "+2.5%", "90 / 110", "中"]
    if with_freshness:
        headers.append("資料日")
        cells.append("資料截至 2026-12-03（市場休市或尚未更新）")
    return (
        "<table><thead><tr>" + "".join(f"<th>{item}</th>" for item in headers)
        + "</tr></thead><tbody><tr>" + "".join(f"<td>{item}</td>" for item in cells)
        + "</tr></tbody></table>"
    )


class DailyMobileTests(unittest.TestCase):
    def test_daily_cards_preserve_the_table_and_report_values(self):
        table = comparison()
        result = add_mobile_cards(table, "2026-12-04")
        self.assertIn('class="daily-table-desktop" role="region" tabindex="0"', result)
        # The only change to the original table is the data-market attribute on rows.
        self.assertIn(f'>{table}</div>', re.sub(r' data-market="\w+"', "", result))
        self.assertIn("<h3>S&amp;P 500</h3>", result)
        self.assertIn("<dt>7 日報酬</dt><dd>+2.5%</dd>", result)
        self.assertIn("<dt>資料日期</dt><dd>2026-12-03</dd>", result)
        self.assertIn("<summary>查看 S&amp;P 500 細節</summary>", result)
        self.assertIn("<dt>資料備註</dt><dd>資料截至 2026-12-03", result)

    def test_legacy_report_uses_its_actual_quote_date(self):
        result = add_mobile_cards(comparison(False), "2026-12-04")
        self.assertIn("<dt>資料日期</dt><dd>2026-12-03</dd>", result)
        self.assertNotIn("<dd>2026-12-04</dd>", result)

    def test_unknown_columns_and_non_daily_pages_are_untouched(self):
        table = comparison()
        alien = table.replace("日報狀態", "週線狀態")
        self.assertEqual(add_mobile_cards(alien, "2026-12-04"), alien)
        for path in ("weekly/2026-12-04.md", "daily/index.md"):
            page = SimpleNamespace(file=SimpleNamespace(src_uri=path))
            self.assertEqual(on_post_page(table, page), table)
