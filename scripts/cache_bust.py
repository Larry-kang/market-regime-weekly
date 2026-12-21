"""MkDocs hook: append content-hash query strings to custom CSS/JS references.

Runs in ``on_post_build`` so local ``mkdocs build --strict`` and the deployment builds
behave the same. Custom assets are ``stylesheets/*``, ``javascripts/*`` and top-level
``assets/*.js|css`` in the built site. Material's own ``assets/stylesheets`` and
``assets/javascripts`` bundles already carry hashed file names and are left alone, as are
external URLs and references that already have a query string.

Relative ES module imports inside custom JS are versioned too, and a module's version is
derived from its own bytes plus the versions of the modules it imports, so a change in a
dependency also changes the URL of the entry module that loads it.
"""
from __future__ import annotations

import hashlib
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

HASH_LEN = 8
CUSTOM_RE = re.compile(r"^(?:stylesheets/.+\.css|javascripts/.+\.js|assets/[^/]+\.(?:js|css))$")
TAG_RE = re.compile(
    r"(<(?:link|script)\b[^>]*?\s(?:href|src)\s*=\s*)([\"'])([^\"']+)\2",
    re.IGNORECASE | re.DOTALL,
)
IMPORT_RE = re.compile(
    r"(\b(?:import|export)\b[^;\"']*?\bfrom\s*|\bimport\s*\(\s*|\bimport\s*)([\"'])(\.{1,2}/[^\"']+?\.js)\2"
)


def _sha8(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:HASH_LEN]


def _site_rel(url: str, base_dir: str, site: Path) -> str | None:
    """Map a reference to a site-relative POSIX path, or None if it is not a local file."""
    parts = urlsplit(url)
    if parts.scheme or parts.netloc or parts.query or parts.fragment or not parts.path:
        return None
    path = unquote(parts.path)
    if path.startswith("/"):
        rel = posixpath.normpath(path.lstrip("/"))
    else:
        rel = posixpath.normpath(posixpath.join(base_dir, path))
    if rel.startswith("..") or not CUSTOM_RE.match(rel):
        return None
    return rel if (site / rel).is_file() else None


class _Versions:
    def __init__(self, site: Path):
        self.site = site
        self.cache: dict[str, str] = {}

    def imports(self, rel: str) -> list[tuple[re.Match, str]]:
        if not rel.endswith(".js"):
            return []
        text = (self.site / rel).read_text(encoding="utf-8")
        found = []
        for m in IMPORT_RE.finditer(text):
            dep = _site_rel(m.group(3), posixpath.dirname(rel), self.site)
            if dep:
                found.append((m, dep))
        return found

    def version(self, rel: str, stack: tuple[str, ...] = ()) -> str:
        if rel in self.cache:
            return self.cache[rel]
        data = (self.site / rel).read_bytes()
        if rel in stack:  # circular import: fall back to own content
            return _sha8(data)
        deps = sorted({dep for _, dep in self.imports(rel)})
        if deps:
            extra = "".join(f"\0{dep}={self.version(dep, stack + (rel,))}" for dep in deps)
            data += extra.encode("utf-8")
        self.cache[rel] = _sha8(data)
        return self.cache[rel]


def _rewrite_modules(site: Path, versions: _Versions) -> None:
    candidates = sorted((site / "assets").glob("*.js")) + sorted((site / "javascripts").glob("*.js"))
    for js in candidates:
        rel = js.relative_to(site).as_posix()
        text = js.read_text(encoding="utf-8")
        edits = [
            (m.start(3), m.end(3), f"{m.group(3)}?v={versions.version(dep)}")
            for m, dep in versions.imports(rel)
        ]
        for start, end, new in reversed(edits):
            text = text[:start] + new + text[end:]
        if edits:
            js.write_text(text, encoding="utf-8")


def _rewrite_html(site: Path, versions: _Versions) -> None:
    for page in sorted(site.rglob("*.html")):
        base_dir = page.parent.relative_to(site).as_posix()
        base_dir = "" if base_dir == "." else base_dir
        html = page.read_text(encoding="utf-8")

        def repl(m: re.Match) -> str:
            rel = _site_rel(m.group(3), base_dir, site)
            if rel is None:
                return m.group(0)
            return f"{m.group(1)}{m.group(2)}{m.group(3)}?v={versions.version(rel)}{m.group(2)}"

        new = TAG_RE.sub(repl, html)
        if new != html:
            page.write_text(new, encoding="utf-8")


def bust_site(site_dir: str | Path) -> None:
    site = Path(site_dir)
    versions = _Versions(site)
    _rewrite_modules(site, versions)
    _rewrite_html(site, versions)


def on_post_build(config, **kwargs):
    bust_site(config["site_dir"])
