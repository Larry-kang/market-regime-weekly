"""Verify local routes, anchors and static assets in the built MkDocs site."""
from html.parser import HTMLParser
import json
import re
import struct
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
import sys

SITE = "https://market.larrykang.com"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = set()
        self.duplicates = set()
        self.home_links = []
        self.manifests = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "a" and "market-site-home" in attributes.get("class", "").split():
            self.home_links.append(attributes.get("href"))
        if tag == "link" and attributes.get("rel") == "manifest":
            self.manifests.append(attributes.get("href"))
        identifier = attributes.get("id")
        if identifier:
            if identifier in self.ids:
                self.duplicates.add(identifier)
            self.ids.add(identifier)
        attribute = {"a": "href", "link": "href", "script": "src", "img": "src"}.get(tag)
        if attribute and attributes.get(attribute):
            self.links.add(attributes[attribute])


def audit_manifest(root):
    path = root / "manifest.webmanifest"
    if not path.is_file():
        return ["missing web app manifest"]
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["display"] != "standalone" or not manifest["name"] or not manifest["short_name"]:
            return ["invalid web app name or display mode"]
        for host in (SITE + "/", "https://larry-kang.github.io/market-regime-weekly/"):
            for key in ("start_url", "scope"):
                if urljoin(host + path.name, manifest[key]) != host:
                    return [f"web app {key} must resolve to the deployment root on {host}"]
        # Without an explicit id the standard uses start_url, including a project subpath.
        if "id" in manifest:
            return ["web app identity must default to the deployment-specific start URL"]
        purposes = set()
        for icon in manifest["icons"]:
            width, height = map(int, icon["sizes"].split("x"))
            source = icon["src"]
            if not source.startswith("assets/pwa/"):
                return [f"web app icon must use a deploy-relative URL: {source}"]
            with (root / source).open("rb") as file:
                header = file.read(24)
            if (header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                or struct.unpack(">II", header[16:24]) != (width, height)):
                return [f"web app icon dimensions or PNG format mismatch: {source}"]
            purposes.add((icon["purpose"], width, height))
        if not {("any", 192, 192), ("any", 512, 512), ("maskable", 512, 512)} <= purposes:
            return ["web app requires 192px/512px icons and a 512px maskable icon"]
    except (ValueError, KeyError, TypeError, OSError, struct.error) as error:
        return [f"invalid web app manifest or icon: {error}"]
    return []


def audit_hidden_ui(root):
    """Heading pilcrow anchors (.headerlink) and edit/view page buttons must not render on any page."""
    problems = []
    for filename in sorted(root.rglob("*.html")):
        text = filename.read_text(encoding="utf-8")
        name = filename.relative_to(root).as_posix()
        if re.search(r'class="[^"]*\bheaderlink\b', text):
            problems.append(f"{name}: heading anchor (.headerlink) is rendered")
        if re.search(r'class="[^"]*\bmd-content__button\b', text):
            problems.append(f"{name}: edit/view page button (.md-content__button) is rendered")
    return problems


def audit(root):
    pages = {}
    for filename in sorted(root.rglob("*.html")):
        parsed = Page()
        parsed.feed(filename.read_text(encoding="utf-8"))
        pages[filename.relative_to(root).as_posix()] = parsed
    errors = audit_manifest(root) + audit_hidden_ui(root)
    for name, page in pages.items():
        route = ("/" + name).removesuffix("index.html")
        if name != "404.html" and (
            len(page.home_links) != 1
            or not page.home_links[0]
            or urljoin(SITE + route, page.home_links[0]) != SITE + "/"
        ):
            errors.append(f"{name}: missing or invalid site-title home link")
        for host in (SITE, "https://larry-kang.github.io/market-regime-weekly"):
            if name == "404.html":
                continue
            if (len(page.manifests) != 1 or not page.manifests[0]
                or urljoin(host + route, page.manifests[0]) != host + "/manifest.webmanifest"):
                errors.append(f"{name}: missing or invalid web app manifest link on {host}")
        for href in sorted(page.links):
            link = urlsplit(urljoin(SITE + route, href))
            if link.netloc != urlsplit(SITE).netloc or link.scheme not in {"https", "http"}:
                continue
            path = unquote(link.path.lstrip("/"))
            if not path or path.endswith("/"):
                path += "index.html"
            if not (root / path).exists():
                errors.append(f"{name}: unresolved route {href}")
            elif link.fragment and path in pages and unquote(link.fragment) not in pages[path].ids:
                errors.append(f"{name}: unresolved anchor {href}")
        for duplicate in sorted(page.duplicates):
            errors.append(f"{name}: duplicate id {duplicate}")
    return len(pages), errors


if __name__ == "__main__":
    count, problems = audit(Path(sys.argv[1] if len(sys.argv) > 1 else "site"))
    print(f"Checked {count} HTML pages, {len(problems)} findings")
    for error in problems:
        print(error)
    sys.exit(0 if count and not problems else 1)
