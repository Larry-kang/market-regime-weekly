"""Site-only display of latest completed daily bars and report dates."""
from datetime import datetime, time, timedelta, timezone
from html import escape
from pathlib import Path
import re
from runpy import run_path
from zoneinfo import ZoneInfo

from mkdocs.utils import get_relative_url

model = run_path(str(Path(__file__).with_name("observatory.py")))
ASSETS = (
    ("BTC", "BTC-USD", "btc"), ("台股加權", "_TWII", "taiex"),
    ("S&P 500", "_GSPC", "sp500"), ("QQQ", "QQQ", "qqq"),
    ("黃金", "GC_F", "gold"), ("美國 10Y", "_TNX", "us10y"),
    ("DXY", "DX-Y.NYB", "dxy"), ("VIX", "_VIX", "vix"),
)
REPORT_DATE = re.compile(r'(<span class="report-date">)更新：(\d{4}-\d{2}-\d{2})(</span>)')


def cutoff(symbol, now):
    """Exclusive local bar date; never publish BTC's in-progress UTC candle."""
    if symbol == "BTC-USD":
        return now.astimezone(timezone.utc).date()
    zone, after = ("Asia/Taipei", time(13, 35)) if symbol == "_TWII" else ("America/New_York", time(18))
    local = now.astimezone(ZoneInfo(zone))
    return local.date() + timedelta(days=local.time() >= after)


def close_as_of(symbol, now, read=None):
    read = model["prices"] if read is None else read
    rows = read(symbol, cutoff(symbol, now))
    if not rows:
        return None
    day, price = rows[-1]
    limit = 2 if symbol == "BTC-USD" else 5
    zone = "UTC" if symbol == "BTC-USD" else "Asia/Taipei" if symbol == "_TWII" else "America/New_York"
    return day, price, (now.astimezone(ZoneInfo(zone)).date() - day).days > limit


def time_tag(day):
    return f'<time datetime="{day}">{day}</time>'


def home_panel(page, files, now):
    items = []
    for label, symbol, slug in ASSETS:
        result = close_as_of(symbol, now)
        target = files.get_file_from_path(f"market/{slug}.md")
        url = escape(get_relative_url(target.url, page.url), quote=True)
        status = ("暫無資料" if not result else time_tag(result[0]) +
                  (' <small>待更新</small>' if result[2] else ''))
        items.append(f'<li><a href="{url}">{escape(label)}</a><span>{status}</span></li>')
    return ('<section class="close-date-panel" aria-labelledby="close-date-title">'
            '<h2 id="close-date-title">各標的最新完成收盤日</h2>'
            '<ul>' + ''.join(items) + '</ul>'
            '<p>行情日期依各市場交易日，與下方報表產出日分開。BTC 按 UTC 日線，台灣時間 08:00 完成前一日收盤；'
            '其他標的在休市日保留最近交易日。</p></section>')


def btc_panel(now, report_date=None):
    result = close_as_of("BTC-USD", now)
    if not result:
        price_html = '<p>暫無完成收盤資料。</p>'
    else:
        day, price, stale = result
        price_html = (f'<p><strong>US$ {price:,.2f}</strong> <span>{time_tag(day)} UTC</span></p>'
                      if not stale else
                      f'<p>資料待更新；上次完成收盤日為 {time_tag(day)} UTC。</p>')
    report = str(report_date) if report_date is not None else ""
    snapshot = f"（產出日：{time_tag(report)}）" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", report) else ""
    return ('<section class="close-date-panel" aria-labelledby="btc-close-title">'
            '<h2 id="btc-close-title">BTC 最新完成收盤</h2>' + price_html +
            '<p>來源：Yahoo Finance 日線。行情隨網站建置刷新，不必等日報；不含尚未收完的 UTC 當日。'
            f'下方階段與技術指標仍是報表快照{snapshot}。</p></section>')


def on_page_content(html, page, config, files):
    now = datetime.now(timezone.utc)
    if page.file.src_uri == "index.md":
        html = REPORT_DATE.sub(r'\1報表產出日：\2\3', html, count=1)
        html = html.replace('部分標的資料較早：', '該期報表使用的部分行情日期：', 1)
        html = html.replace('>最新標的狀態<', '>報表中的標的狀態<', 1)
        summary = re.search(r'<div\b[^>]*class="[^"]*\breport-summary\b[^"]*"[^>]*>', html)
        if summary:
            return html[:summary.start()] + home_panel(page, files, now) + html[summary.start():]
        return html.replace('</h1>', '</h1>' + home_panel(page, files, now), 1)
    if page.file.src_uri == "market/btc.md":
        html = re.sub(r">最新收盤</(th|td)>", r">報表採用收盤</\1>", html, count=1)
        panel = btc_panel(now, page.meta.get("date"))
        html = html.replace('>最新可用收盤價</td>', '>該期報表使用的收盤價</td>', 1)
        # Keep the existing asset switch immediately below the title.
        nav_end = html.find('</nav>', html.find('</h1>'))
        if nav_end != -1:
            offset = nav_end + len('</nav>')
            return html[:offset] + panel + html[offset:]
        return html.replace('</h1>', '</h1>' + panel, 1)
    return html
