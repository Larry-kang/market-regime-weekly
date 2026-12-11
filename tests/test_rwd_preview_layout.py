from types import SimpleNamespace
import unittest

from scripts.rwd_preview_layout import apply_layout, header_links, on_page_markdown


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
        out = apply_layout(html, obj)
        self.assertIn('rwd-preview--reading', out)
        self.assertLess(out.index("發布日"), out.index("本頁目錄"))
        self.assertLess(out.index("本頁目錄"), out.index("<table>"))
        self.assertIn('href="#part-0"', out)
        self.assertIn("<table></table>", out)


    def test_shared_links_have_five_destinations_and_mark_weekly_section(self):
        class Files:
            def get_file_from_path(self, path):
                url = path.removesuffix("index.md") if path.endswith("index.md") else path.removesuffix(".md") + "/"
                return SimpleNamespace(url=url or "./")

        weekly = header_links(page("weekly/2026-12-07.md"), Files())
        self.assertEqual(weekly.count("<a "), 5)
        self.assertIn('aria-current="location" data-nav-section="weekly">市場週報', weekly)
        ranking = header_links(page("asset-ranking.md"), Files())
        self.assertIn('aria-current="page">資產規模排行', ranking)
        self.assertNotIn("market-header-nav", apply_layout("<h1>排行</h1>", page("asset-ranking.md")))
