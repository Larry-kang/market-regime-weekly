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
    def test_sitewide_layout_and_future_generated_reports(self):
        layouts = {
            "index.md": "wide", "dca.md": "wide", "observatory.md": "wide",
            "asset-ranking.md": "wide", "daily/index.md": "reading",
            "weekly/index.md": "wide", "daily/2028-01-04.md": "reading",
            "weekly/2028-01-03.md": "reading", "market/btc.md": "reading",
        }
        for path, variant in layouts.items():
            with self.subTest(path=path):
                obj = page(path)
                self.assertEqual(on_page_markdown("body", obj, {}, []), "body")
                self.assertEqual(set(obj.meta["hide"]), {"navigation", "toc", "footer"})
                self.assertIn(f"rwd-preview--{variant}", apply_layout("<h1>內容</h1>", obj))

    def test_weekly_index_keeps_an_outline_in_the_wide_layout(self):
        obj = page("weekly/index.md", ("最新一則", "本週結論", "歷史歸檔"))
        html = apply_layout("<h1>最新週報</h1><table></table>", obj)
        self.assertIn('rwd-preview--wide', html)
        self.assertLess(html.index("本頁目錄"), html.index("<table>"))
        self.assertIn('href="#part-2"', html)

    def test_reading_outline_preserves_nested_anchors_without_self_link(self):
        obj = page("market/btc.md")
        item = lambda title, name, children=(): SimpleNamespace(
            title=title, url="#" + name, children=list(children))
        obj.toc.items = [item("報告", "report-title", [
            item("區段", "section", [item("細節", "detail")]),
            item("資料", "data"),
        ])]
        html = apply_layout('<h1 id="report-title">報告</h1><p>內容</p>', obj)
        self.assertNotIn('href="#report-title"', html)
        for anchor in ("section", "detail", "data"):
            self.assertEqual(html.count(f'href="#{anchor}"'), 1)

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
