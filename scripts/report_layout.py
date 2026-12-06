"""Presentation-only navigation and responsive tables for market reports."""
from html import escape, unescape
import re

from mkdocs.utils import get_relative_url

_TABLE = re.compile(r"<table\b[^>]*>.*?</table>", re.S)
_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", re.S)
_CORE = ("標的", "最新收盤", "日報狀態", "7 日報酬", "支撐 / 壓力", "信心")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _cells(row: str) -> list[str]:
    return [unescape(re.sub(r"<[^>]*>", "", cell)).strip() for cell in _CELL.findall(row)]

_DATE_PAGE = re.compile(r"(daily|weekly)/(\d{4}-\d{2}-\d{2})\.md$")
_ASSETS = {
    "btc": "BTC", "taiex": "TAIEX", "sp500": "S&P 500", "qqq": "QQQ",
    "gold": "黃金", "us10y": "美國 10Y", "dxy": "DXY", "vix": "VIX",
}


def link(page, file, label, attrs=""):
    href = get_relative_url(file.url, page.url)
    return f'<a href="{escape(href, quote=True)}"{attrs}>{escape(label)}</a>'


def report_nav(page, files, group, date):
    index = files.get_file_from_path(f"{group}/index.md")
    label = "日報" if group == "daily" else "週報"
    archive = link(page, index, f"← {label}歸檔")
    collection = sorted((m[2], f) for f in files if (m := _DATE_PAGE.fullmatch(f.src_uri)) and m[1] == group)
    dates = [day for day, _ in collection]
    position = dates.index(date)
    links = []
    if position > 0:
        day, previous = collection[position - 1]
        links.append(link(page, previous, f"← {day}", ' rel="prev"'))
    if position + 1 < len(collection):
        day, following = collection[position + 1]
        links.append(link(page, following, f"{day} →", ' rel="next"'))
    bottom = '<nav class="report-pager" aria-label="相鄰報告">' + "".join(links) + "</nav>"
    return f'<nav class="page-trail" aria-label="返回歸檔">{archive}</nav>', bottom


def asset_nav(page, files):
    items = []
    for slug, label in _ASSETS.items():
        file = files.get_file_from_path(f"market/{slug}.md")
        if file is not None:
            current = ' aria-current="page"' if file.src_uri == page.file.src_uri else ""
            items.append(link(page, file, label, current))
    return '<nav class="asset-switch" aria-label="切換市場標的">' + "".join(items) + "</nav>"


def weekly_cards(headers, rows):
    if not rows or headers[:2] not in (["標的", "週期階段"], ["標的", "當前階段"]) or len(headers) < 6:
        return ""
    if any(len(row) != len(headers) for row in rows):
        return ""
    cards = []
    for name, stage, *values in rows:
        terms = "".join(f"<dt>{escape(label)}</dt><dd>{escape(value)}</dd>" for label, value in zip(headers[2:], values))
        cards.append(
            f'<li class="daily-card"><h3>{escape(name)}</h3>'
            f'<p class="daily-card-state">{escape(headers[1])}：{escape(stage)}</p>'
            f'<details><summary>查看 {escape(name)} 細節</summary><dl>{terms}</dl></details></li>'
        )
    return '<ul class="daily-cards weekly-cards">' + "".join(cards) + "</ul>"


def _table_layout(match, weekly):
    table = match[0]
    if not table.startswith("<table>"):
        return table
    rows = [_cells(row) for row in _ROW.findall(table)]
    if not rows:
        return table
    headers, *body = rows
    # Only supplement simple data tables, leaving any embedded links in the original.
    cards = weekly_cards(headers, body) if weekly and "<a " not in table else ""
    wide = len(headers) > 4
    if headers[0] in {"標的", "項目"}:
        table = re.sub(r"(<tr>\s*)<td>(.*?)</td>", r'\1<th scope="row">\2</th>', table, flags=re.S)
    table = table.replace("<table>", '<table class="market-table">', 1).replace("<th>", '<th scope="col">')
    attrs = ' role="region" aria-label="可橫向捲動的資料表" tabindex="0"' if wide else ""
    css = "data-scroll" + (" weekly-table-desktop" if cards else "")
    hint = '<p class="scroll-hint">表格可左右滑動</p>' if wide and not cards else ""
    return f'{hint}<div class="{css}"{attrs}>{table}</div>{cards}'


def on_page_content(html, page, config, files):
    source = page.file.src_uri
    dated = _DATE_PAGE.fullmatch(source)
    if dated:
        before, after = report_nav(page, files, *dated.groups())
        html = re.sub(
            r"(<h1\b[^>]*>)(\d{4}-\d{2}-\d{2} )?",
            lambda m: before + m[1] + (f'<time datetime="{date}">{date}</time> ' if m[2] and (date := m[2].strip()) else ""),
            html, count=1,
        ) + after
    if source.startswith("market/"):
        html = re.sub(r"(</h1>)", lambda m: m[1] + asset_nav(page, files), html, count=1)
    if source == "index.md":
        tool = files.get_file_from_path("dca.md")
        cta = link(page, tool, "開啟 DCA 試算 →", ' class="report-tool-link"')
        html = html.replace('<p class="report-archives">', '<p class="report-archives">' + cta + " ", 1)
        html = re.sub(r"(<h1\b)", r'<p class="page-kicker">市場觀察 · 日報與週報</p>\1', html, count=1)
    if source in {"daily/index.md", "weekly/index.md"}:
        html = re.sub(
            r'(<h2[^>]*>最新一則.*?</h2>)\s*(?:<p>)?<a href="(\d{4}-\d{2}-\d{2}/)">([^<]+)</a>(?:</p>)?',
            r'\1<a href="\2" class="report-entry report-feature"><strong>開啟報告 →</strong><span>\3</span></a>',
            html, count=1, flags=re.S,
        )
    # The daily comparison is augmented by daily_mobile's existing post-page hook.
    if not (dated and dated[1] == "daily"):
        html = _TABLE.sub(lambda m: _table_layout(m, bool(dated and dated[1] == "weekly")), html)
    return html


def add_mobile_cards(html: str, report_date: str) -> str:
    for table in _TABLE.finditer(html):
        rows = [_cells(row) for row in _ROW.findall(table[0])]
        if not rows or tuple(rows[0]) not in (_CORE, (*_CORE, "資料日")):
            continue
        if len(rows) < 2 or any(len(row) != len(rows[0]) for row in rows[1:]):
            return html  # Keep the original comparison usable if the format changes.
        cards = []
        for asset, close, state, change, levels, confidence, *freshness in rows[1:]:
            note = freshness[0] if freshness else ""
            match = _DATE.search(note) or _DATE.search(close)
            date = match[0] if match else report_date if note == "當日" else "未標示"
            details = (
                f"<dl><dt>最新收盤</dt><dd>{escape(close)}</dd>"
                f"<dt>支撐／壓力</dt><dd>{escape(levels)}</dd>"
                f"<dt>信心</dt><dd>{escape(confidence)}</dd>"
                + (f"<dt>資料備註</dt><dd>{escape(note)}</dd>" if note and note != "當日" else "")
                + "</dl>"
            )
            cards.append(
                '<li class="daily-card">'
                f'<h3>{escape(asset)}</h3><p class="daily-card-state">{escape(state)}</p>'
                f'<dl><dt>7 日報酬</dt><dd>{escape(change)}</dd>'
                f'<dt>資料日期</dt><dd>{escape(date)}</dd></dl>'
                f'<details><summary>查看 {escape(asset)} 細節</summary>{details}</details></li>'
            )
        return (
            html[:table.start()] + '<div class="daily-table-desktop" role="region" tabindex="0" aria-label="可橫向捲動的日報比較表">' + table[0] + "</div>"
            + '<ul class="daily-cards">' + "".join(cards) + "</ul>" + html[table.end():]
        )
    return html


def on_post_page(html, page, **kwargs):
    # Augment final HTML after the search plugin indexes the original article.
    match = re.fullmatch(r"daily/(\d{4}-\d{2}-\d{2})\.md", page.file.src_uri)
    # Keep the GitHub link, without requesting optional stars/releases from its
    # unauthenticated API on each visit (which can be rate-limited).
    html = html.replace('class="md-source" data-md-component="source"', 'class="md-source"')
    return add_mobile_cards(html, match[1]) if match else html
