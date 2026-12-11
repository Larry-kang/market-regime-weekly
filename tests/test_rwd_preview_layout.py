from types import SimpleNamespace
import unittest

from scripts.rwd_preview_layout import apply_layout, on_page_markdown


def page(path, titles=()):
    items = [SimpleNamespace(title=t, url=f"#part-{i}", children=[])
             for i, t in enumerate(titles)]
    return SimpleNamespace(file=SimpleNamespace(src_uri=path), meta={"hide": ["footer"]},
                           url=path.removesuffix(".md") + "/",
                           toc=SimpleNamespace(items=items))


class PreviewLayoutTests(unittest.TestCase):
    def test_hides_both_rails_only_for_pilot_pages(self):
        for path in ("asset-ranking.md", "weekly/2026-12-07.md"):
            obj = page(path)
            self.assertEqual(on_page_markdown("body", obj, {}, []), "body")
            self.assertEqual(set(obj.meta["hide"]), {"navigation", "toc", "footer"})
        obj = page("dca.md")
        on_page_markdown("body", obj, {}, [])
        self.assertEqual(obj.meta["hide"], ["footer"])

    def test_weekly_outline_is_after_the_date_and_preserves_the_table(self):
        obj = page("weekly/2026-12-07.md", ("比較表", "宏觀解讀"))
        html = '<h1>週報</h1><p class="market-report-dateline">發布日</p><table></table>'
        out = apply_layout(html, obj, "")
        self.assertIn('rwd-preview--reading', out)
        self.assertLess(out.index("發布日"), out.index("本頁目錄"))
        self.assertLess(out.index("本頁目錄"), out.index("<table>"))
        self.assertIn('href="#part-0"', out)
        self.assertIn("<table></table>", out)

