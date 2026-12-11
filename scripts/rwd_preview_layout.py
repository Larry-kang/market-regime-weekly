"""Two-page layout pilot; data, reports and other pages are untouched."""
from html import escape, unescape
import re

from mkdocs.utils import get_relative_url

PILOT = {"asset-ranking.md": "wide", "weekly/2026-12-07.md": "reading"}
MAIN_LINKS = (
    ("index.md", "首頁"),
    ("dca.md", "DCA 歷史試算"),
    ("observatory.md", "市場觀察室"),
    ("asset-ranking.md", "資產規模排行"),
    ("weekly/index.md", "市場週報"),
)


def on_page_markdown(markdown, page, config, files):
    if page.file.src_uri in PILOT:
        page.meta["hide"] = list(dict.fromkeys([*page.meta.get("hide", []), "navigation", "toc"]))
    return markdown


def quick_links(page, files):
    links = []
    for source, label in MAIN_LINKS:
        target = files.get_file_from_path(source)
        if target:
            url = escape(get_relative_url(target.url, page.url), quote=True)
            current = ' aria-current="page"' if source == page.file.src_uri else ""
            links.append(f'<a href="{url}"{current}>{label}</a>')
    return '<nav class="rwd-preview-nav" aria-label="市場觀測站快速導覽">' + "".join(links) + "</nav>"


def section_outline(page):
    anchors = []
    def visit(item):
        if item.children:
            for child in item.children:
                visit(child)
        elif item.url.startswith("#"):
            anchors.append(item)
    for item in page.toc.items:
        # MkDocs often nests article sections under the H1; retain each immediate
        # subsection (including those that have subheadings of their own).
        if item.children:
            anchors.extend(child for child in item.children if child.url.startswith("#"))
        else:
            visit(item)
    if not anchors:
        return ""
    links = "".join(
        f'<li><a href="{escape(item.url, quote=True)}">{escape(unescape(item.title))}</a></li>'
        for item in anchors
    )
    return ('<details class="rwd-preview-outline"><summary>本頁目錄</summary>'
            f'<nav aria-label="本頁目錄"><ul>{links}</ul></nav></details>')


def apply_layout(html, page, nav):
    variant = PILOT.get(page.file.src_uri)
    if not variant:
        return html
    if variant == "reading":
        outline = section_outline(page)
        date_line = re.compile(r'(<p class="market-report-dateline">.*?</p>)', re.S)
        if date_line.search(html):
            html = date_line.sub(lambda m: m[0] + outline, html, count=1)
        else:
            html = html.replace("</h1>", "</h1>" + outline, 1)
    return f'<div class="rwd-preview rwd-preview--{variant}">{nav}{html}</div>'


def on_page_content(html, page, config, files):
    if page.file.src_uri not in PILOT:
        return html
    return apply_layout(html, page, quick_links(page, files))
