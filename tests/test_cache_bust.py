"""Cache-busting of custom CSS/JS references in the built site (scripts/cache_bust.py)."""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

V = r"\?v=[0-9a-f]{8}"


def sha8(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:8]


class Fixture:
    def __init__(self, tmp: Path):
        self.site = tmp / "site"
        (self.site / "stylesheets").mkdir(parents=True)
        (self.site / "assets" / "stylesheets").mkdir(parents=True)
        (self.site / "dca").mkdir()
        (self.site / "stylesheets" / "dca.css").write_bytes(b".a{}")
        (self.site / "assets" / "stylesheets" / "main.484c7ddc.min.css").write_bytes(b"m")
        (self.site / "assets" / "dca-core.js").write_bytes(b"export const x = 1;")
        (self.site / "assets" / "dca-ui.js").write_bytes(b'import {x} from "./dca-core.js";\nconsole.log(x);')
        (self.site / "assets" / "plain.js").write_bytes(b"console.log(1);")
        html = (
            '<link rel="stylesheet" href="../assets/stylesheets/main.484c7ddc.min.css">\n'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Roboto">\n'
            '<link rel="stylesheet" href="../stylesheets/dca.css">\n'
            '<link rel="stylesheet" href="../stylesheets/missing.css">\n'
            '<script src="../assets/dca-ui.js" type="module"></script>\n'
            '<script src="../assets/plain.js"></script>\n'
            '<script src="https://cdn.example.com/lib.js"></script>\n'
        )
        (self.site / "dca" / "index.html").write_text(html, encoding="utf-8")
        (self.site / "index.html").write_text(html.replace("../", ""), encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.site / rel).read_text(encoding="utf-8")


class CacheBustUnitTests(unittest.TestCase):
    def setUp(self):
        from scripts import cache_bust  # noqa: F401  (fails in RED)
        self.cb = cache_bust
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fx = Fixture(self.tmp)

    def test_custom_css_and_js_get_content_hash(self):
        self.cb.bust_site(self.fx.site)
        for page, prefix in (("dca/index.html", "../"), ("index.html", "")):
            html = self.fx.read(page)
            self.assertIn(f'href="{prefix}stylesheets/dca.css?v={sha8(b".a{}")}"', html)
            self.assertRegex(html, rf'src="{re.escape(prefix)}assets/plain\.js{V}"')
            self.assertIn(f'src="{prefix}assets/plain.js?v={sha8(b"console.log(1);")}"', html)

    def test_external_material_and_missing_targets_untouched(self):
        self.cb.bust_site(self.fx.site)
        html = self.fx.read("dca/index.html")
        self.assertIn('href="https://fonts.googleapis.com/css?family=Roboto"', html)
        self.assertIn('src="https://cdn.example.com/lib.js"', html)
        self.assertIn('href="../assets/stylesheets/main.484c7ddc.min.css"', html)
        self.assertIn('href="../stylesheets/missing.css"', html)

    def test_content_change_changes_hash_deterministically(self):
        self.cb.bust_site(self.fx.site)
        before = re.search(rf"dca\.css{V}", self.fx.read("index.html")).group(0)
        again = Fixture(Path(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, again.site.parent, True)
        self.cb.bust_site(again.site)
        self.assertIn(before, again.read("index.html"))
        (again.site / "stylesheets" / "dca.css").write_bytes(b".a{color:red}")
        (again.site / "index.html").write_text(again.read("index.html").replace(before, "dca.css"), encoding="utf-8")
        self.cb.bust_site(again.site)
        after = re.search(rf"dca\.css{V}", again.read("index.html")).group(0)
        self.assertNotEqual(before, after)
        self.assertIn(sha8(b".a{color:red}"), after)

    def test_existing_query_and_repeated_runs_are_idempotent(self):
        page = self.fx.site / "index.html"
        page.write_text(page.read_text(encoding="utf-8").replace(
            'href="stylesheets/dca.css"', 'href="stylesheets/dca.css?x=1"'), encoding="utf-8")
        self.cb.bust_site(self.fx.site)
        once = {p: p.read_bytes() for p in self.fx.site.rglob("*") if p.is_file()}
        self.cb.bust_site(self.fx.site)
        twice = {p: p.read_bytes() for p in self.fx.site.rglob("*") if p.is_file()}
        self.assertEqual(once, twice)
        self.assertIn('href="stylesheets/dca.css?x=1"', self.fx.read("index.html"))
        self.assertEqual(len(re.findall(r"plain\.js\?v=", self.fx.read("index.html"))), 1)

    def test_module_imports_are_versioned_and_dependency_changes_bubble_up(self):
        self.cb.bust_site(self.fx.site)
        core_v = sha8(b"export const x = 1;")
        self.assertIn(f'from "./dca-core.js?v={core_v}"', self.fx.read("assets/dca-ui.js"))
        entry_before = re.search(rf"dca-ui\.js{V}", self.fx.read("index.html")).group(0)
        other = Fixture(Path(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, other.site.parent, True)
        (other.site / "assets" / "dca-core.js").write_bytes(b"export const x = 2;")
        self.cb.bust_site(other.site)
        entry_after = re.search(rf"dca-ui\.js{V}", other.read("index.html")).group(0)
        self.assertNotEqual(entry_before, entry_after)
        self.assertIn(f'from "./dca-core.js?v={sha8(b"export const x = 2;")}"', other.read("assets/dca-ui.js"))


class CacheBustBuiltSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.site = cls.tmp / "site"
        cls.proc = subprocess.run(
            [sys.executable, "-m", "mkdocs", "build", "--strict", "-d", str(cls.site)],
            cwd=ROOT, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def test_build_succeeds(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)

    def test_built_pages_version_custom_assets(self):
        for page in ("index.html", "dca/index.html", "dca/ranking/index.html", "404.html"):
            html = (self.site / page).read_text(encoding="utf-8")
            refs = re.findall(r'<(?:link|script)\b[^>]*?(?:href|src)="([^"]+\.(?:css|js)(?:\?[^"]*)?)"', html)
            custom = [r for r in refs if re.search(r"(^|/)(stylesheets/(?!.*\.min\.css)|assets/)[^/]+\.(css|js)", r)
                      and not r.startswith(("http:", "https:", "//")) and "assets/stylesheets/" not in r
                      and "assets/javascripts/" not in r]
            self.assertTrue(custom, page)
            for ref in custom:
                self.assertRegex(ref, rf"\.(css|js){V}$", f"{page}: {ref}")
            for ref in refs:
                if "assets/stylesheets/" in ref or "assets/javascripts/" in ref or ref.startswith("http"):
                    self.assertNotIn("?v=", ref, f"{page}: {ref}")
            for css in (self.site / "stylesheets").glob("*.css"):
                if f"stylesheets/{css.name}" in html:
                    self.assertIn(f"stylesheets/{css.name}?v={sha8(css.read_bytes())}", html)

    def test_built_module_imports_versioned(self):
        for entry, dep in (("dca-ui.js", "dca-core.js"), ("theme.js", "theme-core.js"), ("updown.js", "updown-core.js")):
            text = (self.site / "assets" / entry).read_text(encoding="utf-8")
            dep_v = sha8((self.site / "assets" / dep).read_bytes())
            self.assertIn(f'"./{dep}?v={dep_v}"', text, entry)


if __name__ == "__main__":
    unittest.main()
