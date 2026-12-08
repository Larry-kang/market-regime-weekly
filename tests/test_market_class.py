import re
import unittest

from scripts.report_layout import add_mobile_cards, market_of


def comparison(rows):
    headers = ["標的", "最新收盤", "日報狀態", "7 日報酬", "支撐 / 壓力", "信心", "資料日"]
    body = "".join(
        f"<tr><td>{n}</td><td>1（2026-12-03）</td><td>短線轉弱</td><td>{c}</td><td>1 / 2</td><td>中</td><td>當日</td></tr>"
        for n, c in rows
    )
    return "<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in headers) + f"</tr></thead><tbody>{body}</tbody></table>"


class MarketClassTests(unittest.TestCase):
    def test_market_of_classifies_report_assets(self):
        expected = {
            "TAIEX": "tw", "加權指數": "tw", "00670L": "tw", "2330": "tw", "台積電": "tw",
            "BTC": "crypto", "ETH": "crypto",
            "S&P 500": "us", "QQQ": "us", "Apple": "us",
            "黃金": "global", "美國 10Y": "global", "DXY": "global", "VIX": "global",
        }
        for label, market in expected.items():
            with self.subTest(label=label):
                self.assertEqual(market_of(label), market)

    def test_unknown_label_defaults_to_us_convention(self):
        self.assertEqual(market_of("Something New"), "us")

    def test_table_rows_and_cards_carry_data_market(self):
        result = add_mobile_cards(comparison([("TAIEX", "-1.07%"), ("BTC", "-28.25%"), ("S&amp;P 500", "+1.59%")]), "2026-12-04")
        self.assertEqual(re.findall(r'<tr data-market="(\w+)">', result), ["tw", "crypto", "us"])
        self.assertEqual(re.findall(r'<li class="daily-card" data-market="(\w+)">', result), ["tw", "crypto", "us"])

    def test_only_attributes_are_added_to_the_table(self):
        table = comparison([("TAIEX", "-1.07%"), ("BTC", "+2.00%")])
        result = add_mobile_cards(table, "2026-12-04")
        stripped = re.sub(r' data-market="\w+"', "", result)
        self.assertIn(table, stripped)

    def test_header_row_has_no_market(self):
        result = add_mobile_cards(comparison([("TAIEX", "-1.07%")]), "2026-12-04")
        self.assertIn("<thead><tr><th>", result)
