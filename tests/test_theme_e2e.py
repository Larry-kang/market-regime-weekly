"""Browser checks for the theme switch, run for both themes. Skipped when Playwright or a browser is missing
(CI only runs python unittest and node), so run it locally: `python -m unittest tests.test_theme_e2e`
or `cd tests && python -m unittest test_theme_e2e`."""
import json
import unittest

from theme_helpers import ROOT, built_site, chrome_executable, pages, serve

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

AUDIT = (ROOT / "tests" / "theme_audit.js").read_text(encoding="utf-8")
THEMES = ("classic", "pixel")
SCHEMES = ("light", "dark")
VIEWPORTS = {"desktop": (1440, 900, False), "mobile": (390, 844, True)}
PIXEL_FONT_FILE = "mrw-pixel-heading.woff2"
SEED = "(() => { for (const [k, v] of Object.entries(%s)) if (localStorage.getItem(k) === null) localStorage.setItem(k, v); })();"


@unittest.skipUnless(sync_playwright, "playwright is not installed")
class ThemeE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = built_site()
        cls.server, cls.base = serve(cls.site)
        cls.pages = pages(cls.site)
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

    def context(self, theme=None, scheme="light", device="desktop", seed=None, **kw):
        w, h, mobile = VIEWPORTS[device]
        ctx = self.browser.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile,
                                       color_scheme=scheme, **kw)
        keys = dict(seed or {})
        if theme:
            keys["mrw-theme"] = theme
        if keys:
            ctx.add_init_script(SEED % json.dumps(keys))
        ctx.set_default_timeout(8000)
        # Material only does instant navigation for URLs listed in sitemap.xml, which names the production origin.
        sitemap = (self.site / "sitemap.xml").read_text(encoding="utf-8").replace("https://market.larrykang.com", self.base)
        ctx.route("**/sitemap.xml", lambda route: route.fulfill(status=200, content_type="application/xml", body=sitemap))
        self.addCleanup(ctx.close)
        return ctx

    def open(self, ctx, path):
        page = ctx.new_page()
        page.goto(self.base + path, wait_until="networkidle")
        return page

    def style(self, page, selector, prop):
        return page.eval_on_selector(selector, "(e, p) => getComputedStyle(e)[p]", prop)

    # ---- default, no-JS, no flash ---------------------------------------------------------------------------
    def test_default_is_classic_with_a_pressed_classic_button(self):
        page = self.open(self.context(), "/")
        self.assertEqual(page.get_attribute("html", "data-theme"), "classic")
        pressed = page.eval_on_selector_all(".theme-switch button", "els => els.map(e => [e.textContent.trim(), e.getAttribute('aria-pressed')])")
        self.assertEqual(pressed, [["經典", "true"], ["像素", "false"]])
        self.assertNotIn("MRW Pixel Heading", self.style(page, ".md-typeset h1", "fontFamily"))

    def test_without_javascript_the_page_is_classic(self):
        page = self.open(self.context(java_script_enabled=False), "/")
        self.assertIsNone(page.get_attribute("html", "data-theme"))
        self.assertEqual(page.locator(".theme-switch").count(), 0)
        self.assertNotIn("MRW Pixel Heading", self.style(page, ".md-typeset h1", "fontFamily"))
        self.assertNotEqual(self.style(page, ".report-summary", "borderRadius"), "0px")
        self.assertEqual(self.style(page, ".report-summary", "boxShadow"), "none")

    def test_theme_attribute_is_set_before_the_body_exists(self):
        ctx = self.context(theme="pixel")
        ctx.add_init_script("""(() => { window.__first = null;
          const look = () => { if (window.__first === null && document.body) window.__first = document.documentElement.getAttribute('data-theme'); };
          new MutationObserver(look).observe(document, {childList: true, subtree: true}); look(); })();""")
        page = self.open(ctx, "/")
        self.assertEqual(page.evaluate("window.__first"), "pixel")

    # ---- toggle behaviour -------------------------------------------------------------------------------------
    def test_choice_persists_across_reload_and_instant_navigation(self):
        page = self.open(self.context(), "/")
        page.click(".theme-switch button:has-text('像素')")
        self.assertEqual(page.get_attribute("html", "data-theme"), "pixel")
        self.assertEqual(page.evaluate("localStorage.getItem('mrw-theme')"), "pixel")
        page.reload(wait_until="networkidle")
        self.assertEqual(page.get_attribute("html", "data-theme"), "pixel")
        self.assertEqual(page.get_attribute(".theme-switch button:has-text('像素')", "aria-pressed"), "true")
        page.evaluate("window.__marker = 1")
        page.locator("nav.md-nav--primary a.md-nav__link", has_text="DCA 歷史試算").first.click()
        page.wait_for_url("**/dca/")
        self.assertEqual(page.evaluate("window.__marker"), 1, "navigation must stay instant (no full reload)")
        self.assertEqual(page.get_attribute("html", "data-theme"), "pixel")
        self.assertEqual(page.locator(".theme-switch").count(), 1)
        self.assertEqual(page.get_attribute(".theme-switch button:has-text('像素')", "aria-pressed"), "true")

    def test_toggle_is_independent_of_updown_colours_and_light_dark(self):
        daily = self.pages[1]
        for theme in THEMES:
            for scheme in SCHEMES:
                for mode in ("market", "red-up", "green-up"):
                    with self.subTest(theme=theme, scheme=scheme, mode=mode):
                        ctx = self.context(theme=theme, scheme=scheme, seed={"mrw-updown": mode})
                        page = self.open(ctx, daily)
                        snap = lambda: page.evaluate("""() => ({
                          scheme: document.body.getAttribute('data-md-color-scheme'),
                          updown: localStorage.getItem('mrw-updown'),
                          pressed: [...document.querySelectorAll('.updown-toggle button[aria-pressed=true]')].map(b => b.dataset.mode),
                          tones: [...document.querySelectorAll('.chg')].map(e => e.dataset.tone).join(),
                          theme: localStorage.getItem('mrw-theme'), attr: document.documentElement.dataset.theme})""")
                        before = snap()
                        self.assertEqual(before["updown"], mode)
                        self.assertTrue(before["tones"])
                        other = "pixel" if theme == "classic" else "classic"
                        label = {"classic": "經典", "pixel": "像素"}[other]
                        page.click(f".theme-switch button:has-text('{label}')")
                        after = snap()
                        self.assertEqual((after["theme"], after["attr"]), (other, other))
                        for key in ("scheme", "updown", "pressed", "tones"):
                            self.assertEqual(after[key], before[key], f"theme switch changed {key}")
                        nxt = "green-up" if mode != "green-up" else "red-up"
                        page.click(f".updown-toggle button[data-mode='{nxt}']")
                        moved = snap()
                        self.assertEqual((moved["theme"], moved["attr"], moved["scheme"]), (other, other, before["scheme"]))
                        # Material palettes: 0 = follow system, 1 = light, 2 = dark. Pick the explicit opposite of the current one.
                        page.evaluate("(n) => document.querySelector('#__palette_' + n).click()", 2 if before["scheme"] == "default" else 1)
                        flipped = snap()
                        self.assertNotEqual(flipped["scheme"], before["scheme"], "palette toggle should flip light/dark")
                        self.assertEqual((flipped["theme"], flipped["attr"], flipped["updown"]), (other, other, nxt))

    # ---- the pixel font -----------------------------------------------------------------------------------------
    def test_pixel_font_is_requested_only_in_the_pixel_theme(self):
        for theme, expected in (("classic", False), ("pixel", True)):
            with self.subTest(theme=theme):
                ctx = self.context(theme=theme)
                page = ctx.new_page()
                seen = []
                page.on("request", lambda r: seen.append(r.url))
                for path in self.pages:
                    page.goto(self.base + path, wait_until="networkidle")
                self.assertEqual(any(PIXEL_FONT_FILE in url for url in seen), expected, [u for u in seen if "font" in u])

    def test_switching_to_pixel_loads_the_font_and_back_to_classic_restores_system_text(self):
        page = self.open(self.context(), "/")
        page.click(".theme-switch button:has-text('像素')")
        page.wait_for_function("document.fonts.check('24px \"MRW Pixel Heading\"', '市場')")
        self.assertIn("MRW Pixel Heading", self.style(page, ".md-typeset h1", "fontFamily"))
        page.click(".theme-switch button:has-text('經典')")
        self.assertNotIn("MRW Pixel Heading", self.style(page, ".md-typeset h1", "fontFamily"))

    # ---- the two looks -------------------------------------------------------------------------------------------
    def test_each_theme_has_its_own_card_shape(self):
        for theme, radius_zero, shadow_none in (("classic", False, True), ("pixel", True, False)):
            with self.subTest(theme=theme):
                page = self.open(self.context(theme=theme), "/")
                self.assertEqual(self.style(page, ".report-summary", "borderRadius") == "0px", radius_zero)
                self.assertEqual(self.style(page, ".report-summary", "boxShadow") == "none", shadow_none)
                self.assertEqual("MRW Pixel Heading" in self.style(page, ".md-typeset h1", "fontFamily"), theme == "pixel")

    def test_observatory_table_and_chart_work_in_both_themes(self):
        for theme in THEMES:
            for device in VIEWPORTS:
                with self.subTest(theme=theme, device=device):
                    page = self.open(self.context(theme=theme, device=device), "/observatory/")
                    self.assertTrue(page.locator(".obs-table").first.is_visible())
                    self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))
                    self.assertEqual(self.style(page, ".obs-table", "borderTopStyle"), "solid")
                    self.assertGreater(float(self.style(page, ".obs-table", "borderTopWidth").removesuffix("px")), 0)
                    if theme == "classic":
                        self.assertEqual(self.style(page, ".obs-table", "boxShadow"), "none")
                    else:
                        self.assertNotEqual(self.style(page, ".obs-table", "boxShadow"), "none")

    def test_dca_search_selects_the_match_in_both_themes(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                page = self.open(self.context(theme=theme), "/dca/")
                page.fill("input[data-filter='assetA']", "2330")
                page.wait_for_function("document.querySelector(\"select[name='assetA']\").value === '2330.TW'")
                self.assertIn("筆符合", page.inner_text(".dca-search-hint"))

    def test_report_cards_keep_the_body_text_colour_in_dark_mode(self):
        # Regression found by comparing classic with the pre-pixel build: the dark link-colour rule must not recolour
        # the whole-card links on the home page (they use the body text colour, see project/site-architecture.md).
        for theme in THEMES:
            with self.subTest(theme=theme):
                page = self.open(self.context(theme=theme, scheme="dark"), "/")
                card = page.eval_on_selector(".report-entry", "e => getComputedStyle(e).color")
                body = page.eval_on_selector(".md-typeset", "e => getComputedStyle(e).color")
                self.assertEqual(card, body)

    def test_site_title_is_not_truncated_beside_the_switch_at_390px(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                page = self.open(self.context(theme=theme, device="mobile"), "/")
                fits = page.eval_on_selector(".md-header .market-site-home", "e => e.scrollWidth <= e.clientWidth + 1")
                self.assertTrue(fits, "header title is cut off by the theme switch")

    # ---- accessibility in both themes ----------------------------------------------------------------------------
    def test_contrast_touch_targets_and_overflow_in_both_themes(self):
        for theme in THEMES:
            for scheme in SCHEMES:
                for device in VIEWPORTS:
                    ctx = self.context(theme=theme, scheme=scheme, device=device)
                    for path in self.pages:
                        with self.subTest(theme=theme, scheme=scheme, device=device, path=path):
                            page = self.open(ctx, path)
                            result = page.evaluate(AUDIT)
                            self.assertEqual(result["switchButtons"], 2)
                            self.assertEqual(result["low"], [], "low-contrast text")
                            self.assertEqual(result["small"], [], "touch targets under 44px")
                            self.assertFalse(result["overflowX"], "horizontal overflow")
                            page.close()

    def test_skip_link_and_focus_rings_work_in_both_themes(self):
        for theme in THEMES:
            for scheme in SCHEMES:
                with self.subTest(theme=theme, scheme=scheme):
                    page = self.open(self.context(theme=theme, scheme=scheme), "/")
                    page.keyboard.press("Tab")
                    self.assertTrue(page.evaluate("document.activeElement.classList.contains('md-skip')"))
                    box = page.eval_on_selector(".md-skip", "e => { const r = e.getBoundingClientRect(); return [r.top, r.bottom, r.height]; }")
                    self.assertTrue(box[0] >= 0 and box[1] > 0 and box[2] >= 24, f"skip link not visible on focus: {box}")
                    page.focus(".theme-switch button")
                    page.keyboard.press("Tab")
                    page.keyboard.press("Shift+Tab")
                    ring = page.evaluate("(() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, s.outlineWidth]; })()")
                    self.assertNotEqual(ring[0], "none", "theme button needs a visible focus ring")
                    self.assertGreaterEqual(float(ring[1].removesuffix("px")), 2)


if __name__ == "__main__":
    unittest.main()
