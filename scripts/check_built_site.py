"""Verify local routes, anchors and static assets in the built MkDocs site."""
from html.parser import HTMLParser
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

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "a" and "market-site-home" in attributes.get("class", "").split():
            self.home_links.append(attributes.get("href"))
        identifier = attributes.get("id")
        if identifier:
            if identifier in self.ids:
                self.duplicates.add(identifier)
            self.ids.add(identifier)
        attribute = {"a": "href", "link": "href", "script": "src", "img": "src"}.get(tag)
        if attribute and attributes.get(attribute):
            self.links.add(attributes[attribute])


def audit(root):
    pages = {}
    for filename in sorted(root.rglob("*.html")):
        parsed = Page()
        parsed.feed(filename.read_text(encoding="utf-8"))
        pages[filename.relative_to(root).as_posix()] = parsed
    errors = []
    for name, page in pages.items():
        route = ("/" + name).removesuffix("index.html")
        if name != "404.html" and (
            len(page.home_links) != 1
            or not page.home_links[0]
            or urljoin(SITE + route, page.home_links[0]) != SITE + "/"
        ):
            errors.append(f"{name}: missing or invalid site-title home link")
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
