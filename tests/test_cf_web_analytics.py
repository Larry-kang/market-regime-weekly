"""Cloudflare Web Analytics beacon must ship in the shared MkDocs theme override."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
BEACON = """<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{"token": "4ef9ee0f7037406595017bfd10348fdd"}'></script>"""
META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
ATTR_RE = re.compile(
    r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))"""
)


def attrs_of(tag):
    attrs = {}
    for match in ATTR_RE.finditer(tag):
        value = next(group for group in match.groups()[1:] if group is not None)
        attrs[match.group(1).lower()] = value
    return attrs


class CloudflareWebAnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main_html = (ROOT / "overrides" / "main.html").read_text(encoding="utf-8")

    def test_old_auto_inject_token_absent(self):
        self.assertNotIn(
            "0ace16a0733842a2b26720897aad240c",
            self.main_html,
            "overrides/main.html must not contain the old auto-inject Cloudflare Web Analytics token",
        )

    def test_beacon_snippet_present_exactly_once(self):
        self.assertEqual(
            self.main_html.count(BEACON),
            1,
            "overrides/main.html must contain the Cloudflare Web Analytics beacon snippet exactly once",
        )

    def test_beacon_is_inside_site_meta_block(self):
        site_meta = "{% block site_meta %}"
        endblock = "{% endblock %}"
        start = self.main_html.find(site_meta)
        self.assertNotEqual(start, -1, "overrides/main.html must define {% block site_meta %}")
        end = self.main_html.find(endblock, start)
        self.assertNotEqual(end, -1, "site_meta block must be closed with {% endblock %}")
        beacon_at = self.main_html.find(BEACON)
        self.assertNotEqual(beacon_at, -1, "beacon snippet is missing from overrides/main.html")
        self.assertTrue(
            start < beacon_at < end,
            "beacon snippet must appear inside the site_meta block",
        )

    def test_no_csp_meta_blocks_beacon(self):
        for match in META_TAG_RE.finditer(self.main_html):
            attrs = attrs_of(match.group(0))
            if attrs.get("http-equiv", "").lower() != "content-security-policy":
                continue
            csp = attrs.get("content", "")
            script_src = None
            for directive in csp.split(";"):
                parts = directive.split()
                if parts and parts[0].lower() == "script-src":
                    script_src = parts[1:]
                    break
            self.assertIsNotNone(script_src, "CSP meta tag must define script-src for the beacon")
            self.assertIn(
                "https://static.cloudflareinsights.com",
                script_src,
                "CSP script-src must allow https://static.cloudflareinsights.com",
            )


if __name__ == "__main__":
    unittest.main()
