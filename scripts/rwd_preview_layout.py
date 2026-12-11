"""Shared responsive layout for all market site content; no data changes."""
from html import escape, unescape
import re

from mkdocs.utils import get_relative_url

READING_SECTIONS = ("daily/", "weekly/", "market/")
MAIN_LINKS = (
    ("index.md", "首頁"),
    ("dca.md", "DCA 歷史試算"),
    ("observatory.md", "市場觀察室"),
    ("asset-ranking.md", "資產規模排行"),
    ("weekly/index.md", "市場週報"),
)
MAIN_ENTRY_PAGES = frozenset(source for source, _ in MAIN_LINKS)


def on_page_markdown(markdown, page, config, files):
    if hasattr(files, "get_file_from_path"):
        page.market_header_links = header_links(page, files)
    page.meta["hide"] = list(dict.fromkeys([*page.meta.get("hide", []), "navigation", "toc"]))
    return markdown


def header_links(page, files):
    links = []
    for source, label in MAIN_LINKS:
        target = files.get_file_from_path(source)
        if target:
            url = escape(get_relative_url(target.url, page.url), quote=True)
            is_weekly = source == "weekly/index.md"
            active = source == page.file.src_uri or (is_weekly and page.file.src_uri.startswith("weekly/"))
            current = ' aria-current="location"' if active and is_weekly and source != page.file.src_uri else (
                ' aria-current="page"' if active else ""
            )
            section = ' data-nav-section="weekly"' if is_weekly else ""
            links.append(f'<a href="{url}"{current}{section}>{label}</a>')
    return '<div class="market-header-nav" role="group" aria-label="主要導覽">' + "".join(links) + "</div>"


def section_outline(page, html):
    heading = re.search(r'<h1\b[^>]*\bid="([^"]+)"', html)
    title_href = "#" + unescape(heading[1]) if heading else None

    def section_links(items):
        links = []
        for item in items:
            children = section_links(item.children)
            # Promote children of the page title; never drop nested subheadings
            # or create a second copy of the original heading anchor.
            if item.url == title_href or not item.url.startswith("#"):
                links.append(children)
                continue
            href, title = escape(item.url, quote=True), escape(unescape(item.title))
            nested = f"<ul>{children}</ul>" if children else ""
            links.append(f'<li><a href="{href}">{title}</a>{nested}</li>')
        return "".join(links)

    links = section_links(page.toc.items)
    if not links:
        return ""
    return ('<details class="rwd-preview-outline"><summary>本頁目錄</summary>'
            f'<nav aria-label="本頁目錄"><ul>{links}</ul></nav></details>')


def apply_layout(html, page):
    source = page.file.src_uri
    has_report_outline = source.startswith(READING_SECTIONS)
    variant = "reading" if has_report_outline and source not in MAIN_ENTRY_PAGES else "wide"
    if has_report_outline:
        outline = section_outline(page, html)
        date_line = re.compile(r'(<p class="market-report-dateline">.*?</p>)', re.S)
        if date_line.search(html):
            html = date_line.sub(lambda m: m[0] + outline, html, count=1)
        else:
            html = html.replace("</h1>", "</h1>" + outline, 1)
    return f'<div class="rwd-preview rwd-preview--{variant}">{html}</div>'


def on_page_content(html, page, config, files):
    return apply_layout(html, page)


def on_page_context(context, page, config, nav):
    # The MkDocs template exposes the build's files via the page-markdown hook.
    if hasattr(page, "market_header_links"):
        context["market_header_links"] = page.market_header_links
    return context
