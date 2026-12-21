"""Theme switch (classic default + optional pixel): registry, token and scoping rules, and the built HTML contract.

CSS and HTML are checked statically so CI (python unittest only) enforces them; browser behaviour lives in
test_theme_e2e.py and the pure functions in theme.test.mjs.
"""
import re
import unittest

import yaml

from theme_helpers import ROOT, STYLES, built_site, css_rules

CFG = yaml.safe_load((ROOT / "mkdocs.yml").read_text(encoding="utf-8"))
REGISTRY = (CFG.get("extra") or {}).get("theme_switch") or {}
PIXEL_FONT = ("MRW Pixel Heading", "mrw-pixel-heading")

# Every theme must define all of these in one block of themes.css (the single place theme variables live).
REQUIRED_TOKENS = (
    "--th-line", "--th-control-line", "--th-border-w", "--th-radius", "--th-radius-sm", "--th-shadow",
    "--th-heading-font", "--th-heading-smoothing", "--th-bar-fill", "--th-press-shift",
)


def css(name):
    return (STYLES / name).read_text(encoding="utf-8")


def head_of(html):
    return html[html.index("<head"):html.index("</head>")]


class RegistryTests(unittest.TestCase):
    def test_registry_lists_classic_then_pixel_with_chinese_labels(self):
        self.assertEqual(REGISTRY.get("storage_key"), "mrw-theme")
        self.assertEqual(REGISTRY.get("default"), "classic")
        self.assertEqual([(t["id"], t["label"]) for t in REGISTRY.get("themes", [])],
                         [("classic", "經典"), ("pixel", "像素")])

    def test_theme_partial_override_is_configured(self):
        self.assertEqual((CFG.get("theme") or {}).get("custom_dir"), "overrides")
        self.assertTrue((ROOT / "overrides" / "main.html").is_file())

    def test_stylesheets_and_scripts_are_registered_in_order(self):
        extra = CFG["extra_css"]
        for name in ("themes.css", "common.css", "pixel.css", "observatory.css"):
            self.assertIn(f"stylesheets/{name}", extra)
            self.assertTrue((STYLES / name).is_file(), name)
        self.assertLess(extra.index("stylesheets/themes.css"), extra.index("stylesheets/common.css"))
        self.assertLess(extra.index("stylesheets/common.css"), extra.index("stylesheets/pixel.css"))
        scripts = [s["path"] if isinstance(s, dict) else s for s in CFG["extra_javascript"]]
        self.assertIn("assets/theme.js", scripts)
        self.assertTrue((ROOT / "docs/assets/theme-core.js").is_file())


class TokenTests(unittest.TestCase):
    def blocks_for(self, theme_id):
        # Tokens sit on <body>: that is where Material's light/dark scheme variables live, so var() indirection resolves per scheme.
        wanted = f'html[data-theme="{theme_id}"] body'
        return [body for sels, body in css_rules(css("themes.css")) if wanted in sels]

    def test_every_registered_theme_defines_all_tokens_in_one_block(self):
        for theme in REGISTRY.get("themes", []):
            with self.subTest(theme=theme["id"]):
                blocks = self.blocks_for(theme["id"])
                self.assertTrue(blocks, f"themes.css has no 'html[data-theme=\"{theme['id']}\"] body' block")
                self.assertTrue(any(all(re.search(rf"{t}\s*:", b) for t in REQUIRED_TOKENS) for b in blocks),
                                f"{theme['id']}: no single block declares {REQUIRED_TOKENS}")

    def test_classic_is_also_the_plain_body_fallback_for_no_js(self):
        body_blocks = [b for sels, b in css_rules(css("themes.css")) if "body" in sels]
        self.assertTrue(any(all(re.search(rf"{t}\s*:", b) for t in REQUIRED_TOKENS) for b in body_blocks),
                        "a bare `body` selector must carry the full classic token set so a page without JS is classic")

    def test_themes_css_holds_no_layout_rules(self):
        for sels, body in css_rules(css("themes.css")):
            for decl in re.findall(r"(?:^|;)\s*([\w-]+)\s*:", body):
                self.assertTrue(decl.startswith("--") or decl == "color-scheme", f"{sels}: {decl} is not a variable")


class ScopeTests(unittest.TestCase):
    def test_every_pixel_rule_is_scoped_to_the_pixel_theme(self):
        for sels, _ in css_rules(css("pixel.css")):
            for sel in sels:
                self.assertTrue(sel.startswith('html[data-theme="pixel"]'), f"unscoped pixel rule: {sel[:90]}")

    def test_pixel_font_is_only_declared_and_used_by_pixel_scoped_css(self):
        self.assertIn("@font-face", css("pixel.css"))
        for name in ("extra.css", "dca.css", "common.css", "observatory.css"):
            for needle in PIXEL_FONT:
                self.assertNotIn(needle, css(name), f"{name} must not mention the pixel font")
        for sels, body in css_rules(css("themes.css")):
            if any(n in body for n in PIXEL_FONT):
                self.assertTrue(all('data-theme="pixel"' in s for s in sels), f"pixel font outside the pixel block: {sels}")

    def test_shared_css_uses_theme_tokens_not_pixel_variables(self):
        for name in ("extra.css", "dca.css", "common.css", "observatory.css"):
            self.assertNotIn("--px", css(name), f"{name} still depends on pixel-only variables")

    def test_shared_css_has_no_theme_selectors(self):
        self.assertNotIn("data-theme", css("common.css"), "a11y and up/down rules must apply in every theme")
        self.assertNotIn("data-theme", css("observatory.css"))

    def test_a11y_fixes_live_in_common_css_and_apply_to_both_themes(self):
        text = css("common.css").replace(" ", "")
        for needle in ("min-width:44px", "min-height:44px", "width:44px", "height:44px"):
            self.assertIn(needle, text)
        self.assertRegex(text, r"\.md-typeset\.headerlink\{[^}]*color:var\(--report-secondary\)")
        self.assertRegex(text, r'\[data-md-color-scheme="slate"\]\.md-typeseta:not\(\.report-tool-link\)')
        self.assertRegex(text, r"@media\(hover:none\)\{[^@]*\.headerlink\{[^}]*opacity:1")
        self.assertRegex(text, r"\.theme-switchbutton\{[^}]*min-height:44px")
        self.assertRegex(text, r"\.theme-switchbutton\{[^}]*min-width:44px")
        self.assertRegex(text, r"\.theme-switchbutton:focus-visible\{[^}]*outline")


class BuiltHtmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = built_site()

    def pages(self):
        return [self.site / "index.html", self.site / "dca" / "index.html", self.site / "observatory" / "index.html"]

    def test_inline_script_runs_before_the_first_stylesheet(self):
        for page in self.pages():
            with self.subTest(page=page.name):
                head = head_of(page.read_text(encoding="utf-8"))
                inline = [m for m in re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", head, re.S) if "mrw-theme" in m.group(1)]
                self.assertEqual(len(inline), 1, "exactly one inline theme script in <head>")
                first_css = head.find('rel="stylesheet"')
                self.assertGreater(first_css, 0)
                self.assertLess(inline[0].start(), first_css, "theme must be set before any stylesheet is parsed")

    def test_html_tag_has_no_baked_in_theme_so_no_js_means_classic(self):
        for page in self.pages():
            html = page.read_text(encoding="utf-8")
            self.assertNotRegex(html[:html.index(">", html.index("<html")) + 1], r"data-theme")

    def test_toggle_is_not_server_rendered_and_font_is_not_preloaded(self):
        for page in self.pages():
            html = page.read_text(encoding="utf-8")
            self.assertNotIn("theme-switch", html, "toggle is mounted by theme.js so a no-JS page has no dead buttons")
            self.assertNotRegex(html, r'rel="preload"[^>]*woff2|woff2[^>]*rel="preload"')
            self.assertNotIn("mrw-pixel-heading", html)

    def test_theme_script_is_a_module_and_font_licence_still_ships(self):
        html = (self.site / "index.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<script[^>]*src="[^"]*assets/theme\.js(?:\?v=[0-9a-f]{8})?"[^>]*type="module"|<script[^>]*type="module"[^>]*src="[^"]*assets/theme\.js(?:\?v=[0-9a-f]{8})?"')
        self.assertTrue((self.site / "assets/fonts/OFL.txt").is_file())
        self.assertTrue((self.site / "assets/fonts/mrw-pixel-heading.woff2").is_file())

    def test_material_skip_link_survives(self):
        self.assertIn('class="md-skip"', (self.site / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
