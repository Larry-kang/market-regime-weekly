"""Mobile rank/badge nowrap, all-asset local logos, and hidden heading anchors / edit button."""
from pathlib import Path
import re
import struct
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


def webp_dimensions(data: bytes):
    """Parse (width, height) from a WebP RIFF container without external deps."""
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8X":
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return (w, h)
    if chunk == b"VP8 ":
        if data[23:26] != b"\x9d\x01\x2a":
            return None
        w, h = struct.unpack("<HH", data[26:30])
        return (w & 0x3FFF, h & 0x3FFF)
    if chunk == b"VP8L":
        if data[20] != 0x2F:
            return None
        bits = struct.unpack("<I", data[21:25])[0]
        return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
    return None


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

    def test_logo_kinds_cover_all_asset_classes(self):
        for kind in ("crypto", "stock", "etf", "metal"):
            self.assertIn(kind, self.layout.LOGO_KINDS)

    def test_crypto_with_local_logo_uses_lazy_sized_img(self):
        html = self.layout.icon({"key": "bnb", "symbol": "BNB-USD", "kind": "crypto"})
        self.assertIn("<img", html)
        self.assertIn("../assets/logos/crypto/bnb.svg", html)
        for attr in ('loading="lazy"', 'decoding="async"', 'width="32"', 'height="32"'):
            self.assertIn(attr, html)
        self.assertNotIn("http", html)

    def test_logo_resolver_supports_webp_and_prefers_svg(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stock_dir = root / "assets" / "logos" / "stock"
            stock_dir.mkdir(parents=True)
            (stock_dir / "aapl.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
            rel = self.layout.logo_path({"key": "aapl", "symbol": "AAPL", "kind": "stock"}, logo_root=root)
            self.assertEqual(rel, "assets/logos/stock/aapl.webp")
            html = self.layout.icon({"key": "aapl", "symbol": "AAPL", "kind": "stock"}, logo_root=root)
            self.assertIn('src="../assets/logos/stock/aapl.webp"', html)
            for attr in ('loading="lazy"', 'decoding="async"', 'width="32"', 'height="32"'):
                self.assertIn(attr, html)
            (stock_dir / "aapl.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
            rel_svg = self.layout.logo_path({"key": "aapl", "symbol": "AAPL", "kind": "stock"}, logo_root=root)
            self.assertEqual(rel_svg, "assets/logos/stock/aapl.svg")

    def test_missing_file_never_emits_img_for_any_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            for row, expected_chars in (
                ({"key": "btc", "symbol": "BTC-USD", "kind": "crypto"}, "1"),
                ({"key": "zzzz", "symbol": "ZZZZ", "kind": "stock"}, "4"),
                ({"key": "spy", "symbol": "SPY", "kind": "etf"}, "3"),
                ({"key": "gold", "symbol": "GC=F", "kind": "metal"}, "2"),
            ):
                html = self.layout.icon(row, logo_root=Path(tmp))
                self.assertNotIn("<img", html)
                self.assertIn(f'data-chars="{expected_chars}"', html)

    def test_bundled_logos_cover_all_kinds_and_meet_size_and_format_limits(self):
        logos_dir = ROOT / "docs" / "assets" / "logos"
        svgs = sorted(logos_dir.rglob("*.svg"))
        webps = sorted(logos_dir.rglob("*.webp"))
        self.assertGreaterEqual(len(svgs) + len(webps), 350)
        self.assertGreaterEqual(len(list((logos_dir / "metal").glob("*"))), 1)
        self.assertGreaterEqual(len(list((logos_dir / "etf").glob("*"))), 1)
        self.assertGreaterEqual(len(list((logos_dir / "crypto").glob("*"))), 18)
        self.assertGreaterEqual(len(list((logos_dir / "stock").glob("*"))), 300)

        for p in svgs:
            text = p.read_text(encoding="utf-8")
            self.assertLessEqual(p.stat().st_size, 8192, f"SVG too large: {p}")
            self.assertNotRegex(text, r"<script|<image|href=\"https?://(?!www\.w3\.org)")

        for p in webps:
            data = p.read_bytes()
            self.assertLessEqual(len(data), 10240, f"WebP too large: {p} ({len(data)} bytes)")
            dims = webp_dimensions(data)
            self.assertIsNotNone(dims, f"Invalid WebP header: {p}")
            w, h = dims
            self.assertLessEqual(w, 64, f"WebP width > 64: {p} ({w}x{h})")
            self.assertLessEqual(h, 64, f"WebP height > 64: {p} ({w}x{h})")

        # Ensure no unoptimized raster formats (png/jpg/gif/ico) are committed under logos/
        bad = [p for p in logos_dir.rglob("*") if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".ico"}]
        self.assertEqual(bad, [], f"Unoptimized raster files found: {bad}")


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


    def test_etf_logos_bundled_optimized_and_valid(self):
        from pathlib import Path
        etf_dir = Path(__file__).resolve().parents[1] / "docs" / "assets" / "logos" / "etf"
        files = sorted(p for p in etf_dir.iterdir() if p.is_file() and p.suffix in {".webp", ".svg"})
        self.assertGreaterEqual(len(files), 45, f"Expected >=45 bundled ETF logos, found {len(files)}")
        keys = {p.stem for p in files}
        for required_key in ("spy", "voo", "ivv", "vti", "qqq", "vt", "ibit", "gld", "tw0050", "tw0056", "tw00878", "tw00679b"):
            self.assertIn(required_key, keys, f"Missing ETF logo for {required_key}")
        for p in files:
            data = p.read_bytes()
            if p.suffix == ".webp":
                self.assertEqual(data[:4], b"RIFF", f"Invalid WebP header: {p.name}")
                self.assertEqual(data[8:12], b"WEBP", f"Invalid WebP header: {p.name}")
                self.assertLessEqual(len(data), 10_240, f"WebP >10KB: {p.name}")
            else:
                text = data.decode("utf-8")
                self.assertIn("<svg", text)
                self.assertLessEqual(len(data), 8_192, f"SVG >8KB: {p.name}")


if __name__ == "__main__":
    unittest.main()
