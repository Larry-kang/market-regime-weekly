"""Mobile rank/badge nowrap, local crypto logos, and hidden heading anchors / edit button."""
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CSS = (ROOT / "docs" / "stylesheets" / "extra.css").read_text(encoding="utf-8")
FLAT = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S).replace(" ", "").replace("\n", "")


def rules_for(selector_part, css=FLAT):
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        if selector_part in m.group(1):
            out.append(m.group(2))
    return out


class RankColumnCssTests(unittest.TestCase):
    def test_rank_number_never_wraps_and_uses_tabular_digits(self):
        bodies = rules_for(".rank-number")
        joined = "".join(bodies)
        self.assertIn("white-space:nowrap", joined)
        self.assertIn("font-variant-numeric:tabular-nums", joined)

    def test_rank_track_fits_three_digits_at_every_width(self):
        tracks = re.findall(r"\.rank-list>li\{[^}]*?grid-template-columns:([^;]+?)minmax", FLAT)
        self.assertTrue(tracks)
        for track in tracks:
            self.assertNotRegex(track, r"^(1\.5|2)ch", f"rank track too narrow: {track}")
            self.assertRegex(track, r"3ch|max-content")


class BadgeCssTests(unittest.TestCase):
    def test_badges_never_wrap(self):
        joined = "".join(b for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", FLAT)
                         if re.search(r"\.rank-icon(?![\w-])", m.group(1)) for b in [m.group(2)])
        self.assertIn("white-space:nowrap", joined)

    def test_badge_font_scales_with_text_length(self):
        for n in ("3", "4", "5"):
            self.assertIn(f'.rank-icon[data-chars="{n}"]', FLAT)


class LogoTests(unittest.TestCase):
    def setUp(self):
        from scripts import asset_ranking_layout as layout
        self.layout = layout

    def test_crypto_with_local_logo_uses_lazy_sized_img(self):
        html = self.layout.icon({"key": "bnb", "symbol": "BNB-USD", "kind": "crypto"})
        self.assertIn("<img", html)
        self.assertIn("../assets/logos/crypto/bnb.svg", html)
        for attr in ('loading="lazy"', 'decoding="async"', 'width="32"', 'height="32"'):
            self.assertIn(attr, html)
        self.assertNotIn("http", html)

    def test_crypto_without_logo_falls_back_to_text_badge_with_length(self):
        html = self.layout.icon({"key": "hype", "symbol": "HYPE32196-USD", "kind": "crypto"})
        if (ROOT / "docs/assets/logos/crypto/hype.svg").exists():
            self.skipTest("hype logo added")
        self.assertNotIn("<img", html)
        self.assertIn('data-chars="4"', html)
        self.assertIn(">HYPE<", html)

    def test_missing_file_never_emits_img(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = self.layout.icon({"key": "btc", "symbol": "BTC-USD", "kind": "crypto"}, logo_root=Path(tmp))
        self.assertNotIn("<img", html)
        self.assertIn('data-chars="1"', html)

    def test_non_crypto_keeps_text_badge(self):
        html = self.layout.icon({"key": "gold", "symbol": "GC=F", "kind": "metal"})
        self.assertNotIn("<img", html)
        self.assertIn('data-chars="2"', html)

    def test_every_bundled_logo_is_small_svg(self):
        logos = sorted((ROOT / "docs/assets/logos").rglob("*.svg"))
        self.assertGreaterEqual(len(logos), 17)
        for p in logos:
            text = p.read_text(encoding="utf-8")
            self.assertLess(p.stat().st_size, 6000, p.name)
            self.assertNotRegex(text, r"<script|<image|href=\"https?://(?!www\.w3\.org)")


class HiddenUiConfigTests(unittest.TestCase):
    def test_mkdocs_disables_permalink_and_edit_action(self):
        cfg = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
        self.assertNotRegex(cfg, r"permalink:\s*true")
        self.assertNotIn("content.action.edit", cfg)
        self.assertNotIn("content.action.view", cfg)

    def test_site_audit_flags_headerlink_and_edit_button(self):
        from scripts import check_built_site
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "index.html").write_text(
                '<a class="headerlink" href="#x">&para;</a>'
                '<a href="e" title="Edit this page" class="md-content__button md-icon"></a>', encoding="utf-8")
            found = check_built_site.audit_hidden_ui(site)
        self.assertEqual(len(found), 2)


if __name__ == "__main__":
    unittest.main()
