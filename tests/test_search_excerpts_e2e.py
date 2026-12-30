"""Browser checks for search result excerpts. Skipped when Playwright or a browser is missing."""
import unittest

from theme_helpers import ROOT, built_site, chrome_executable, serve

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "playwright is not installed")
class SearchExcerptsE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = built_site()
        cls.server, cls.base = serve(cls.site)
        cls.pw = sync_playwright().start()
        try:
            exe = chrome_executable()
            cls.browser = cls.pw.chromium.launch(**({"executable_path": exe} if exe else {}), args=["--no-sandbox"])
        except Exception as error:  # no browser available
            cls.pw.stop()
            cls.server.shutdown()
            raise unittest.SkipTest(f"no browser: {error}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()

    def open(self, path="/"):
        ctx = self.browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.set_default_timeout(10000)
        def route_request(route):
            url = route.request.url
            if not url.startswith(self.base):
                route.abort()
            elif url.endswith("/sitemap.xml"):
                response = route.fetch()
                body = response.text().replace("https://market.larrykang.com", self.base)
                route.fulfill(response=response, body=body)
            else:
                route.continue_()
        ctx.route("**/*", route_request)
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.goto(self.base + path, wait_until="networkidle")
        return page

    def search(self, page, query):
        box = page.locator('input[data-md-component="search-query"]').first
        box.click()
        box.fill(query)
        page.wait_for_selector(".md-search-result__article")
        page.wait_for_function(
            "() => [...document.querySelectorAll('.md-search-result__article')]"
            ".every(a => a.textContent.replace(/\\s+/g, ' ').trim().length <= 220)")

    def test_real_search_excerpts_are_truncated_and_keep_links_titles_and_marks(self):
        page = self.open("/")
        self.search(page, "比特幣")
        data = page.evaluate("""() => [...document.querySelectorAll('.md-search-result__article')].map(a => ({
          href: a.closest('a')?.getAttribute('href') || '',
          title: (a.querySelector('h1,h2') || {}).textContent || '',
          length: a.textContent.length,
          marks: [...a.querySelectorAll('mark')].map(m => m.textContent),
        }))""")
        self.assertTrue(data)
        self.assertTrue(any("/dca/" in row["href"] for row in data), data)
        self.assertTrue(any("/asset-ranking/" in row["href"] for row in data), data)
        for row in data:
            self.assertLessEqual(row["length"], 220, row["title"])
        # The long DCA / asset-ranking result bodies keep their highlighted term and sensible excerpt length.
        long_rows = [row for row in data if row["length"] > 120]
        self.assertTrue(long_rows, data)
        for row in long_rows:
            self.assertTrue(row["marks"], row["title"])
            self.assertLessEqual(row["length"], 190, row["title"])
        self.assertTrue(any("DCA 歷史試算" in row["title"] or "資產規模排行" in row["title"] for row in data), data)

    def test_synthetic_result_is_sanitised_idempotent_and_instant_navigation_survives(self):
        page = self.open("/")
        page.evaluate("""() => {
          const link = document.createElement('a');
          link.className = 'md-search-result__link';
          link.href = '/keep-link/';
          const article = document.createElement('article');
          article.className = 'md-search-result__article md-typeset';
          article.dataset.mdScore = '9.99';
          const icon = document.createElement('div'); icon.className = 'md-search-result__icon md-icon';
          const title = document.createElement('h1'); title.textContent = '保留標題';
          const summary = document.createTextNode('長'.repeat(200) + '<b>&');
          const mark = document.createElement('mark'); mark.textContent = 'BTC';
          const tail = document.createTextNode('尾'.repeat(120));
          const tags = document.createElement('nav'); tags.className = 'md-tags';
          const tag = document.createElement('span'); tag.className = 'md-tag'; tag.textContent = '標籤';
          tags.append(tag);
          const terms = document.createElement('p'); terms.className = 'md-search-result__terms';
          terms.textContent = '缺少: 其他';
          article.append(icon, title, summary, mark, tail, tags, terms);
          link.append(article);
          const holder = document.createElement('div'); holder.id = '__excerpt_test';
          holder.append(link); document.body.append(holder);
          window.__excerptTest = {article, link, title, tags, terms, tag};
        }""")
        page.wait_for_function("""() => {
          const a = window.__excerptTest.article;
          const p = a.children[2];
          return p && p.tagName === 'P' && p.querySelector('mark') && a.textContent.length <= 190;
        }""")
        snap = page.evaluate("""() => {
          const t = window.__excerptTest;
          const summary = t.article.children[2];
          return {
            href: t.link.getAttribute('href'),
            title: t.title.textContent,
            titleSame: t.article.children[1] === t.title,
            tags: t.tags.textContent,
            tagsSame: t.article.children[3] === t.tags,
            terms: t.terms.textContent,
            termsSame: t.article.children[4] === t.terms,
            summaryText: summary.textContent,
            summaryHtml: summary.innerHTML,
            marks: [...summary.querySelectorAll('mark')].map(m => m.textContent),
            hasScript: summary.querySelector('script') !== null,
          };
        }""")
        self.assertEqual(snap["href"], "/keep-link/")
        self.assertEqual(snap["title"], "保留標題")
        self.assertTrue(snap["titleSame"])
        self.assertEqual(snap["tags"], "標籤")
        self.assertTrue(snap["tagsSame"])
        self.assertEqual(snap["terms"], "缺少: 其他")
        self.assertTrue(snap["termsSame"])
        self.assertEqual(snap["marks"], ["BTC"])
        self.assertIn("<b>&", snap["summaryText"])
        self.assertNotIn("<b>", snap["summaryHtml"])
        self.assertFalse(snap["hasScript"])
        self.assertLessEqual(len(snap["summaryText"]), 190)
        self.assertIn("…", snap["summaryText"])

        # A later mutation wakes the observer, but the already-short excerpt must not change or loop.
        page.evaluate("""() => {
          const summary = window.__excerptTest.article.children[2];
          window.__summaryNode = summary;
          window.__summaryText = summary.textContent;
          const extra = document.createElement('div'); extra.id = 'unrelated'; document.body.append(extra);
        }""")
        page.wait_for_timeout(200)
        again = page.evaluate("""() => {
          const summary = window.__excerptTest.article.children[2];
          return {same: summary === window.__summaryNode, text: summary.textContent,
                  unchanged: summary.textContent === window.__summaryText};
        }""")
        self.assertTrue(again["same"])
        self.assertEqual(again["text"], snap["summaryText"])
        self.assertTrue(again["unchanged"])

        # Instant navigation swaps the body: the explorer still observes results on the next document.
        page.evaluate("window.__marker = 1")
        header_link = page.locator(".market-header-nav a", has_text="DCA 歷史試算").first
        self.assertTrue(header_link.is_visible())
        header_link.click()
        page.wait_for_url("**/dca/")
        self.assertEqual(page.evaluate("window.__marker"), 1)
        self.search(page, "比特幣")
        results = page.evaluate("""() => [...document.querySelectorAll('.md-search-result__article')].map(a => ({
          href: a.closest('a')?.getAttribute('href') || '',
          length: a.textContent.replace(/\\s+/g, ' ').trim().length,
          marks: [...a.querySelectorAll('mark')].map(m => m.textContent),
        }))""")
        dca_rows = [row for row in results if "/dca/" in row["href"]]
        self.assertTrue(dca_rows, results)
        self.assertTrue(any(row["marks"] for row in dca_rows), dca_rows)
        for row in results:
            self.assertLessEqual(row["length"], 220, row["href"])


if __name__ == "__main__":
    unittest.main()
