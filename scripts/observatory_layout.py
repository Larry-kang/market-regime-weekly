"""Independent, non-blocking presentation layer for the market observatory."""
from datetime import datetime, timezone
import os
from pathlib import Path
from runpy import run_path
from statistics import mean

from mkdocs.utils import get_relative_url

model = run_path(str(Path(__file__).with_name("observatory.py")))
dates = run_path(str(Path(__file__).with_name("close_date_layout.py")))
HORIZONS = (("short", "短期", "收盤距 20 日線", "5 日對 20 日線"),
            ("medium", "中期", "收盤距 50 日線", "50 日對 200 日線"),
            ("long", "長期", "收盤距 200 週線", None))


def percent(v):
    return "資料不足" if v is None else f"{v:+.1f}%"


def horizon(item, data):
    key, title, first, second = item
    pair = data[key] if data else None
    if not pair:
        return f'<li><span>{title}</span><strong>資料不足或未更新</strong></li>'
    a, b = pair
    if b is None:
        label = "站上長週線" if a > 0 else "低於長週線" if a < 0 else "貼近長週線"
    else:
        label = "同向偏強" if a > 0 and b > 0 else "同向偏弱" if a < 0 and b < 0 else "訊號混合"
    indicators = f"{first} {percent(a)}" + (f"；{second} {percent(b)}" if second else "")
    return f'<li><span>{title}</span><strong>{label}</strong><small>{indicators}</small></li>'


def sentiment(series, today):
    source = f'<a href="{model["FNG_SOURCE"]}">Alternative.me</a>'
    if not series or (today - series[-1][0]).days > 2:
        return f'<div class="observatory-context"><h3>BTC 恐懼貪婪指數</h3><p>暫無最新資料 · 來源：{source}</p></div>'
    last, score, label = series[-1]
    spark = ""
    if len(series) > 1:
        # Position by UTC day, not row number; missing days break the line.
        start = today.toordinal() - 29
        paths = []
        prior = None
        for d, v, _ in series:
            if prior is None or (d-prior).days != 1:
                paths.append([])
            paths[-1].append(f"{(d.toordinal()-start)*8+4},{104-v}")
            prior = d
        lines = "".join(f'<polyline points="{" ".join(p)}"/>' if len(p) > 1 else
                        f'<circle cx="{p[0].split(",")[0]}" cy="{p[0].split(",")[1]}" r="2"/>' for p in paths)
        weekly = [v for d, v, _ in series if (last-d).days < 7]
        spark = ('<svg class="observatory-spark" viewBox="0 0 240 108" role="img" '
                 'aria-label="最近 30 天 BTC 恐懼貪婪走勢，固定 0 到 100 分刻度">'
                 '<path d="M0 54H240" class="observatory-mid"/>' + lines +
                 f'</svg><small>近 30 天 {len(series)} 筆；最近 7 天內均值 {mean(weekly):.0f}（{len(weekly)} 筆）</small>')
    return (f'<div class="observatory-context"><h3>BTC 恐懼貪婪指數</h3>'
            f'<p><strong>{score}／100 · {label}</strong> <small>{last} UTC · 來源：{source}</small></p>{spark}</div>')


def on_page_content(html, page, config, files):
    src = page.file.src_uri
    target = files.get_file_from_path("observatory.md")
    if src in {"index.md", "market/btc.md", "market/qqq.md"}:
        url = get_relative_url(target.url, page.url)
        link = f'<p class="observatory-entry"><a href="{url}">市場觀察室：比較 BTC／QQQ 的趨勢與情緒 →</a></p>'
        if src == "index.md":
            return html.replace('<p class="report-archives">', link + '<p class="report-archives">', 1)
        return html.replace("</h1>", "</h1>" + link, 1)
    if src != "observatory.md":
        return html
    now = datetime.now(timezone.utc)
    today = now.date()
    fng = model["fetch_fng"](today) if os.environ.get("OBSERVATORY_FETCH_SENTIMENT") == "1" else []
    vix = model["vix_context"](model["prices"]("_VIX", dates["cutoff"]("_VIX", now)), now.astimezone(dates["market_zone"]("_VIX")).date())
    vix_copy = (f'<p><strong>{vix[1]:.2f} · 歷史百分位 {vix[2]:.0f}</strong> <small>{vix[0]} · 來源：Yahoo Finance</small></p>'
                if vix else '<p>暫無最新資料</p>')
    cards = []
    for name, ticker, max_age, context in (
        ("BTC", "BTC-USD", 2, sentiment(fng, today)),
        ("QQQ", "QQQ", 5, '<div class="observatory-context"><h3>VIX · 美股波動背景</h3>' +
         vix_copy + '<small>不是恐懼貪婪指數，也不代表 QQQ 的方向。</small></div>'),
    ):
        last_completed = dates["cutoff"](ticker, now)
        market_day = now.astimezone(dates["market_zone"](ticker)).date()
        data = model["describe"](model["prices"](ticker, last_completed), market_day, max_age)
        day = data["date"] if data else "資料不足或未更新"
        risk = ""
        if data:
            rank = data["vol_rank"]
            rank_text = "資料不足" if rank is None else f"{rank:.0f}"
            risk = f'<p class="observatory-risk">52 週回撤 <b>{percent(data["drawdown"])}</b> · 波動百分位 <b>{rank_text}</b></p>'
        cards.append(f'<section class="observatory-card"><header><h2>{name}</h2><small>行情：{day}</small></header>'
                     f'{risk}<ul>{"".join(horizon(item, data) for item in HORIZONS)}</ul>{context}</section>')
    return html.replace("<p>{{ observatory }}</p>", '<div class="observatory-grid">' + "".join(cards) + "</div>")
