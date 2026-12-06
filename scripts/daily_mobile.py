"""Build a narrow-screen view of the existing daily comparison table."""
from html import escape, unescape
import re

_TABLE = re.compile(r"<table\b[^>]*>.*?</table>", re.S)
_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", re.S)
_CORE = ("標的", "最新收盤", "日報狀態", "7 日報酬", "支撐 / 壓力", "信心")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _cells(row: str) -> list[str]:
    return [unescape(re.sub(r"<[^>]*>", "", cell)).strip() for cell in _CELL.findall(row)]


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
            html[:table.start()] + '<div class="daily-table-desktop">' + table[0] + "</div>"
            + '<ul class="daily-cards">' + "".join(cards) + "</ul>" + html[table.end():]
        )
    return html


def on_post_page(html, page, **kwargs):
    # Augment final HTML after the search plugin indexes the original article.
    match = re.fullmatch(r"daily/(\d{4}-\d{2}-\d{2})\.md", page.file.src_uri)
    return add_mobile_cards(html, match[1]) if match else html
