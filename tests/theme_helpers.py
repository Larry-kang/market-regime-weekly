"""Shared helpers for the theme-switch tests: build the site once, serve it, find a browser."""
import atexit
import functools
import http.server
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES = ROOT / "docs" / "stylesheets"


@functools.lru_cache(maxsize=None)
def built_site() -> Path:
    """Directory of a fresh `mkdocs build` (or MRW_THEME_SITE when the caller already built one)."""
    prebuilt = os.environ.get("MRW_THEME_SITE")
    if prebuilt:
        return Path(prebuilt)
    out = Path(tempfile.mkdtemp(prefix="mrw-theme-site-"))
    atexit.register(shutil.rmtree, out, ignore_errors=True)
    result = subprocess.run([sys.executable, "-m", "mkdocs", "build", "-q", "-d", str(out)],
                            cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError("mkdocs build failed:\n" + result.stdout + result.stderr)
    return out


def latest_daily(site: Path) -> str:
    days = sorted(p.name for p in (site / "daily").iterdir() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name))
    return days[-1]


def pages(site: Path):
    """The four pages every theme must be checked on."""
    return ["/", f"/daily/{latest_daily(site)}/", "/observatory/", "/dca/"]


def serve(site: Path):
    """Serve `site` on a free localhost port; returns (server, base_url). Caller must server.shutdown()."""
    handler = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {
        "log_message": lambda *a, **k: None,
        "__init__": lambda self, *a, **k: http.server.SimpleHTTPRequestHandler.__init__(self, *a, directory=str(site), **k),
    })
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def chrome_executable():
    for candidate in (os.environ.get("MRW_CHROME"), "/opt/google/chrome/chrome",
                      shutil.which("google-chrome"), shutil.which("chromium")):
        if candidate and Path(candidate).exists():
            return candidate
    return None  # fall back to Playwright's own download


def strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def split_selectors(head: str):
    """Split a selector list on top-level commas only (commas inside :is(...) / [...] stay)."""
    parts, depth, current = [], 0, ""
    for ch in head:
        depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            parts.append(current.strip())
            current = ""
        else:
            current += ch
    parts.append(current.strip())
    return [p for p in parts if p]


def css_rules(css: str):
    """Yield (selector_list, body) for every style rule, descending into @media/@supports blocks. Skips @font-face."""
    css = strip_comments(css)
    pos = 0
    while pos < len(css):
        brace = css.find("{", pos)
        if brace < 0:
            return
        head = css[pos:brace].strip()
        depth, end = 1, brace + 1
        while depth and end < len(css):
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        body = css[brace + 1:end - 1]
        if head.startswith("@font-face"):
            pass
        elif head.startswith("@"):
            yield from css_rules(body)
        else:
            yield split_selectors(head), body
        pos = end
