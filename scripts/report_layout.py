"""Presentation-only navigation and responsive tables for market reports."""
from datetime import date
from html import escape, unescape
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re

from mkdocs.utils import get_relative_url

# MkDocs loads hooks by path, not as a package (including its CLI entry point).
_digest_spec = spec_from_file_location("market_digest_data", Path(__file__).with_name("market_digest_data.py"))
_digest_module = module_from_spec(_digest_spec)
_digest_spec.loader.exec_module(_digest_module)
render_digest = _digest_module.render_digest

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


_MARKET_LABELS = {
    "taiex": "tw", "加權": "tw", "加權指數": "tw", "台股": "tw", "臺股": "tw",
    "btc": "crypto", "eth": "crypto",
    "黃金": "global", "gold": "global", "美國 10y": "global", "us 10y": "global", "dxy": "global", "vix": "global",
}
_TW_CODE = re.compile(r"\d{4,6}[A-Za-z]?(?:\.TW)?")
_TW_NAMES = ("台積電", "鴻海", "聯發科", "台達電")


def market_of(label):
    """Market class used only for the up/down colour convention: tw, us, crypto or global."""
    key = unescape(label).strip()
    if key.lower() in _MARKET_LABELS:
        return _MARKET_LABELS[key.lower()]
    if _TW_CODE.fullmatch(key) or key in _TW_NAMES:
        return "tw"
    return "us"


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
            f'<p class="daily-card-state">{escape(headers[1])}：{phase_chip(stage)}</p>'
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


_PHASES = {"熊底": "base", "過渡": "transition", "復甦": "recovery", "牛初": "early", "過熱": "hot"}
_PHASE_NAMES = "|".join(_PHASES)


def normalize_phase(value):
    return value.strip().replace("復蘇", "復甦")


def phase_chip(phase):
    phase = normalize_phase(phase)
    return f'<span class="phase-chip phase-{_PHASES[phase]}">{escape(phase)}</span>' if phase in _PHASES else escape(phase)


def section_rows(markdown, title):
    section = re.search(rf"^##[ \t]+{re.escape(title)}[ \t]*$\n(.*?)(?=^#{{1,2}}[ \t]|\Z)", markdown, re.S | re.M)
    return [
        [c.strip().strip("*").strip() for c in line.strip().strip("|").split("|")]
        for line in section[1].splitlines() if line.strip().startswith("|")
    ] if section else []


def weekly_phases(markdown):
    rows = section_rows(markdown, "階段映射")
    if not rows or rows[0] != ["標的", "階段"]:
        return {}
    phases = {}
    seen = set()
    for row in rows[1:]:
        if len(row) != 2 or row[0] not in _ASSETS.values():
            continue
        label, phase = row[0], normalize_phase(row[1])
        if label in seen:
            phases.pop(label, None)  # Duplicate evidence is ambiguous.
        elif phase in _PHASES:
            phases[label] = phase
        seen.add(label)
    return phases


def weekly_evidence(markdown):
    rows = section_rows(markdown, "比較表")
    if not rows or rows[0][0] != "標的":
        return {}
    headers = rows[0]
    keep = [i for i, header in enumerate(headers) if header in {"與200W MA距離", "週線狀態", "風險重點"}]
    return {
        row[0]: [(headers[i], row[i]) for i in keep if row[i]]
        for row in rows[1:] if len(row) == len(headers) and row[0] in _ASSETS.values()
    }


def phase_brief(page, files):
    archive = sorted(
        ((m[2], f) for f in files if (m := _DATE_PAGE.fullmatch(f.src_uri)) and m[1] == "weekly"),
        key=lambda item: item[0], reverse=True,
    )
    title = '<section class="phase-brief" aria-labelledby="phase-brief-title"><h2 id="phase-brief-title">週報快照比較</h2>'
    if len(archive) < 2:
        return title + '<p class="phase-empty">還沒有兩份週報，暫無法比較週期階段。</p></section>'
    (day, current), (older_day, previous) = archive[:2]
    before, after = weekly_phases(previous.content_string), weekly_phases(current.content_string)
    evidence = weekly_evidence(current.content_string)
    overlap = [label for label in _ASSETS.values() if label in before and label in after]
    changes = [(slug, label) for slug, label in _ASSETS.items() if label in overlap and before[label] != after[label]]
    dates = link(page, previous, older_day, ' aria-label="開啟前一期週報"') + " → " + link(page, current, day, ' aria-label="開啟本期週報"')
    html = title + f'<p class="phase-meta">週期階段 · 兩份已發布週報： {dates}</p>'
    if not overlap:
        html += '<p class="phase-empty">兩份週報缺少可互相比對的階段資料。</p>'
    elif not changes:
        html += f'<p class="phase-empty">兩期之間，{len(overlap)} 個可比較標的的階段沒有改變。</p>'
    else:
        html += '<ul class="phase-changes">'
        for slug, label in changes:
            asset = files.get_file_from_path(f"market/{slug}.md")
            asset_link = link(page, asset, "查看最新標的資料") if asset is not None else ""
            terms = "".join(f"<dt>{escape(heading)}</dt><dd>{escape(value)}</dd>" for heading, value in evidence.get(label, []))
            facts = f"<dl>{terms}</dl>" if terms else "<p>本期比較表未列出該標的的判讀資料。</p>"
            source = link(page, current, "閱讀本期週報")
            html += (
                f'<li><details><summary><strong>{escape(label)}</strong>'
                f'<span class="phase-transition">{phase_chip(before[label])}<span aria-label="轉為"> → </span>{phase_chip(after[label])}</span>'
                f'<span class="phase-show">看依據</span></summary>'
                f'<div class="phase-evidence"><p>依據：<time datetime="{day}">{day}</time> 週報，不代表個別報價日。</p>'
                f'{facts}<p>{source} {asset_link}</p></div></details></li>'
            )
        html += "</ul>"
    if len(overlap) < len(_ASSETS):
        html += f'<p class="phase-meta">{len(_ASSETS) - len(overlap)} 個標的缺少完整階段紀錄，未納入比較。</p>'
    return html + "</section>"


def decorate_phases(html):
    # Explicit stage labels only; never color a return, price or short-term signal.
    html = re.sub(rf"<span>週期：({_PHASE_NAMES})</span>", lambda m: "<span>週期："+phase_chip(m[1])+"</span>", html)
    return re.sub(rf"<strong>階段：({_PHASE_NAMES})</strong>", lambda m: "<strong>階段："+phase_chip(m[1])+"</strong>", html)


def daily_close_range(html):
    """Use dated price cells in the saved daily snapshot, not today's cache."""
    for table in _TABLE.finditer(html):
        rows = [_cells(row) for row in _ROW.findall(table[0])]
        if not rows or tuple(rows[0]) not in (_CORE, (*_CORE, "資料日")):
            continue
        if len(rows) < 2 or any(len(row) != len(rows[0]) for row in rows[1:]):
            return None
        found = [_DATE.search(row[1]) for row in rows[1:]]
        if not all(found) or not all(iso_day(match[0]) for match in found):
            return None
        days = sorted(match[0] for match in found)
        return days[0], days[-1]
    return None


def iso_day(value):
    try:
        raw = str(value)
        return raw if date.fromisoformat(raw).isoformat() == raw else None
    except ValueError:
        return None


def report_dateline(group, published, html, metadata=None):
    def time(day):
        return f'<time datetime="{day}">{day}</time>'
    publication = f'<strong>發布日</strong> {time(published)}'
    if group == "daily":
        span = daily_close_range(html)
        unknown = "原日報未完整記錄各標的收盤日"
    else:
        metadata = metadata or {}
        low, high = iso_day(metadata.get("close_from")), iso_day(metadata.get("close_to"))
        span = (low, high) if low and high and low <= high else None
        unknown = "原週報未記錄各標的收盤日"
    if span and span[1] <= published:
        start, end = span
        close = time(end) if start == end else f"{time(start)} 至 {time(end)}"
    else:
        close = unknown
    return f'<p class="market-report-dateline"><span>{publication}</span><span><strong>行情截至</strong> {close}</span></p>'


def asset_table_captions(html):
    labels = {"現況摘要": "現況摘要：日線與週線指標", "階段判讀": "市場週期階段對照",
              "日線觀察": "日線觀察", "週線觀察": "週線觀察"}
    parts = re.split(r'(<h2\b[^>]*>.*?</h2>)', html, flags=re.S)
    for idx in range(1, len(parts)-1, 2):
        heading = unescape(re.sub(r"<[^>]*>", "", parts[idx])).strip(" ¶")
        if heading in labels:
            parts[idx+1] = re.sub(r'(<table\b[^>]*>)(?!\s*<caption)',
                                  lambda match: f'{match[0]}<caption>{labels[heading]}</caption>',
                                  parts[idx+1], count=1)
    return "".join(parts)


def on_page_content(html, page, config, files):
    source = page.file.src_uri
    dated = _DATE_PAGE.fullmatch(source)
    if dated:
        before, after = report_nav(page, files, *dated.groups())
        dateline = report_dateline(*dated.groups(), html, getattr(page, "meta", {}))
        html = re.sub(
            r"(<h1\b[^>]*>)(\d{4}-\d{2}-\d{2} )?",
            lambda m: before + m[1] + (f'<time datetime="{date}">{date}</time> ' if m[2] and (date := m[2].strip()) else ""),
            html, count=1,
        ) + after
        docs_dir = getattr(config, "docs_dir", None)
        digest = render_digest(Path(docs_dir), *dated.groups()) if docs_dir else ""
        html = html.replace("</h1>", "</h1>" + dateline + digest, 1)
    if source.startswith("market/"):
        html = re.sub(r'(<div class="note-card market-basis">.*?</div>)',
                      lambda m: m[1] + asset_nav(page, files), html, count=1, flags=re.S)
        html = asset_table_captions(html)
    if source == "index.md":
        html = re.sub(r"(<h1\b)", r'<p class="page-kicker">市場觀察 · 日報與週報</p>\1', html, count=1)
        html += phase_brief(page, files)
    if source == "index.md" or source.startswith("market/"):
        html = decorate_phases(html)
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
                f'<li class="daily-card" data-market="{market_of(asset)}">'
                f'<h3>{escape(asset)}</h3><p class="daily-card-state">{escape(state)}</p>'
                f'<dl><dt>7 日報酬</dt><dd>{escape(change)}</dd>'
                f'<dt>資料日期</dt><dd>{escape(date)}</dd></dl>'
                f'<details><summary>查看 {escape(asset)} 細節</summary>{details}</details></li>'
            )
        marked = re.sub(
            r"<tr>(\s*<td>(.*?)</td>)",
            lambda row: f'<tr data-market="{market_of(re.sub(r"<[^>]*>", "", row[2]))}">{row[1]}',
            table[0], flags=re.S,
        )
        return (
            html[:table.start()] + '<div class="daily-table-desktop" role="region" tabindex="0" aria-label="可橫向捲動的日報比較表">' + marked + "</div>"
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
