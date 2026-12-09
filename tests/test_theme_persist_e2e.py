"""Theme choice must survive Material instant navigation even when localStorage is blocked or full.

Browser storage is broken through an init script in three flavours. Run locally (Playwright + Chrome needed; skipped on CI):
`cd tests && python -m unittest test_theme_persist_e2e`.
"""
import unittest

from theme_helpers import built_site, chrome_executable, serve

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

# Runs before any page script. getItem/setItem on window.localStorage throw as in the named situation.
BLOCK = {
    "get_and_set_throw": """
        Storage.prototype.getItem = function () { throw new DOMException('blocked', 'SecurityError'); };
        Storage.prototype.setItem = function () { throw new DOMException('blocked', 'SecurityError'); };""",
    "quota_exceeded": """
        Storage.prototype.setItem = function () { throw new DOMException('quota', 'QuotaExceededError'); };""",
    "storage_unavailable": """
        Object.defineProperty(window, 'localStorage', {configurable: true,
          get() { throw new DOMException('blocked', 'SecurityError'); }});""",
}
NAV_LINKS = ["DCA 歷史試算", "市場觀察室", "首頁"]


@unittest.skipUnless(sync_playwright, "playwright is not installed")
class ThemePersistE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = built_site()
        cls.server, cls.base = serve(cls.site)
        cls.pw = sync_playwright().start()
        try:
            exe = chrome_executable()
            cls.browser = cls.pw.chromium.launch(**({"executable_path": exe} if exe else {}), args=["--no-sandbox"])
        except Exception as error:
            cls.pw.stop()
            cls.server.shutdown()
            raise unittest.SkipTest(f"no browser: {error}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()

    def context(self, block=None):
        ctx = self.browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.set_default_timeout(8000)
        sitemap = (self.site / "sitemap.xml").read_text(encoding="utf-8").replace("https://market.larrykang.com", self.base)
        ctx.route("**/sitemap.xml", lambda route: route.fulfill(status=200, content_type="application/xml", body=sitemap))
        if block:
            ctx.add_init_script("(() => {" + BLOCK[block] + "})();")
        self.addCleanup(ctx.close)
        return ctx

    def nav(self, page, label):
        """Click a primary-nav link and require that the navigation was instant (no document reload)."""
        page.locator("nav.md-nav--primary a.md-nav__link", has_text=label).first.click()
        page.wait_for_timeout(700)
        self.assertEqual(page.evaluate("window.__marker"), 1, "navigation must stay instant (no full reload)")

    def state(self, page):
        return page.evaluate("""() => ({
          theme: document.documentElement.getAttribute('data-theme'),
          pressed: [...document.querySelectorAll('.theme-switch button[aria-pressed=true]')].map(b => b.textContent.trim()),
          switches: document.querySelectorAll('.theme-switch').length})""")

    def check_blocked(self, flavour):
        page = self.context(block=flavour).new_page()
        page.goto(self.base + "/", wait_until="networkidle")
        self.assertEqual(self.state(page)["theme"], "classic")
        page.click(".theme-switch button:has-text('像素')")
        self.assertEqual(self.state(page)["theme"], "pixel")
        page.evaluate("window.__marker = 1")
        for label in NAV_LINKS:
            with self.subTest(after=label):
                self.nav(page, label)
                state = self.state(page)
                self.assertEqual(state["theme"], "pixel", f"theme snapped back after instant nav to {label}")
                self.assertEqual(state["pressed"], ["像素"])
                self.assertEqual(state["switches"], 1)
        page.reload(wait_until="networkidle")
        self.assertEqual(self.state(page)["theme"], "classic", "a reload with blocked storage is expected to fall back to classic")

    def test_pixel_survives_instant_navigation_when_get_and_set_throw(self):
        self.check_blocked("get_and_set_throw")

    def test_pixel_survives_instant_navigation_when_storage_is_full(self):
        self.check_blocked("quota_exceeded")

    def test_pixel_survives_instant_navigation_when_localstorage_is_unavailable(self):
        self.check_blocked("storage_unavailable")

    def test_working_storage_still_persists_across_instant_navigation_and_reload(self):
        page = self.context().new_page()
        page.goto(self.base + "/", wait_until="networkidle")
        page.click(".theme-switch button:has-text('像素')")
        page.evaluate("window.__marker = 1")
        for label in NAV_LINKS:
            self.nav(page, label)
            self.assertEqual(self.state(page)["theme"], "pixel")
        page.reload(wait_until="networkidle")
        self.assertEqual(self.state(page)["theme"], "pixel")
        self.assertEqual(page.evaluate("localStorage.getItem('mrw-theme')"), "pixel")

    def test_blocked_storage_theme_switch_does_not_touch_updown_or_light_dark(self):
        # With storage working, choosing a theme must leave the up/down colour mode and the light/dark scheme alone.
        ctx = self.context()
        ctx.add_init_script("if (localStorage.getItem('mrw-updown') === null) localStorage.setItem('mrw-updown', 'red-up');")
        page = ctx.new_page()
        page.goto(self.base + "/observatory/", wait_until="networkidle")
        snap = lambda: page.evaluate("""() => ({
          updown: localStorage.getItem('mrw-updown'),
          scheme: document.body.getAttribute('data-md-color-scheme'),
          pressed: [...document.querySelectorAll('.updown-toggle button[aria-pressed=true]')].map(b => b.dataset.mode)})""")
        before = snap()
        page.click(".theme-switch button:has-text('像素')")
        page.evaluate("window.__marker = 1")
        self.nav(page, "DCA 歷史試算")
        after = snap()
        self.assertEqual(after["updown"], "red-up")
        self.assertEqual(after["scheme"], before["scheme"])
        self.assertEqual(after["pressed"], before["pressed"])


if __name__ == "__main__":
    unittest.main()
