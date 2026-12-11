"""Independent, non-blocking presentation layer for the market observatory."""
from datetime import datetime, timedelta, timezone
import os
import re
from pathlib import Path
from runpy import run_path
from statistics import mean

from mkdocs.utils import get_relative_url

model = run_path(str(Path(__file__).with_name("observatory.py")))
dates = run_path(str(Path(__file__).with_name("close_date_layout.py")))
HORIZONS = (("short", "短期", "收盤距 20 日線", "5 日對 20 日線"),
            ("medium", "中期", "收盤距 50 日線", "50 日對 200 日線"),
            ("long", "長期", "收盤距 200 週線", None))
GLYPH = {"up": "▲", "down": "▼", "flat": "＝"}
BAR_CAP = 40  # distance bars: the full half-track is +/-40 %
LEGEND = "長條以中線為 0，滿格是 ±40%；回撤長條為 0 到 100%；方塊標記是歷史位置，不是機率。"
NA = "資料不足"

# Direction cells are `<span class="chg" data-dir>` inside a `data-market` cell, so assets/updown.js
# paints them green/red from the 漲跌配色 toggle. The arrow and a hidden word keep colour from being the only signal.


def direction(v):
    if v is None or round(v, 1) == 0:
        return "flat"
    return "up" if v > 0 else "down"


def signed_text(v):
    d = direction(v)
    if d == "flat":
        return "＝ 0.0%"
    return f"{GLYPH[d]} {'+' if v > 0 else '−'}{abs(v):.1f}%"


def sr(text):
    return f'<span class="obs-sr">{text}</span>'


def na(name=None):
    key = f'<span class="obs-k">{name}</span>' if name else ""
    return f'<span class="obs-ind">{key}<span class="obs-na">{NA}</span></span>'


def chg_bar(v, *, kind="diverge", say=("高於", "低於")):
    """Signed % with arrow. kind=diverge: centred bar (+/-BAR_CAP); kind=fill: 0-100 % bar."""
    d = direction(v)
    word = {"up": say[0], "down": say[1], "flat": "持平"}[d]
    if kind == "fill":
        track = f'<span class="fbar" aria-hidden="true"><i style="--w:{min(abs(v), 100):.1f}%"></i></span>'
    else:
        clip = ' data-clip="1"' if abs(v) > BAR_CAP else ""
        track = (f'<span class="dbar"{clip} aria-hidden="true">'
                 f'<i style="--w:{min(abs(v), BAR_CAP) / BAR_CAP * 50:.1f}%"></i></span>')
    return f'<span class="chg" data-dir="{d}">{sr(word + " ")}<span class="chg-n">{signed_text(v)}</span>{track}</span>'


def indicator(name, v, **kw):
    if v is None:
        return na(name)
    return f'<span class="obs-ind"><span class="obs-k">{name}</span>{chg_bar(v, **kw)}</span>'


def percentile(name, p):
    if p is None:
        return na(name)
    return (f'<span class="obs-ind obs-pct"><span class="obs-k">{name}</span><strong class="obs-v">{p:.0f}</strong>'
            f'{sr("，0 為歷史最低、100 為歷史最高")}'
            f'<span class="ptrack" aria-hidden="true" style="--p:{p:.0f}"><i></i></span>'
            '<span class="pt-ends" aria-hidden="true"><span>歷史低</span><span>歷史高</span></span></span>')


def verdict(pair):
    a, b = pair
    if b is None:
        return ("站上長週線", "up") if a > 0 else ("低於長週線", "down") if a < 0 else ("貼近長週線", "flat")
    return ("同向偏強", "up") if a > 0 and b > 0 else ("同向偏弱", "down") if a < 0 and b < 0 else ("訊號混合", "flat")


def state(label, d):
    return f'<strong class="chg obs-state" data-dir="{d}">{sr("方向：")}<span class="chg-n">{GLYPH[d]} {label}</span></strong>'


def horizon_cell(item, data):
    pair = data[item[0]] if data else None
    if not pair:
        return '<span class="obs-na">資料不足或未更新</span>'
    first, second = item[2], item[3]
    return state(*verdict(pair)) + indicator(first, pair[0]) + (indicator(second, pair[1]) if second else "")


def risk_cell(data):
    if not data:
        return '<span class="obs-na">資料不足或未更新</span>'
    return indicator("52 週回撤", data["drawdown"], kind="fill", say=("上漲", "下跌")) + percentile("波動百分位", data["vol_rank"])


def fng_chart(series, today):
    """30-day Fear & Greed chart (140 px tall), text alternative and a collapsible table of daily values."""
    source = f'<a href="{model["FNG_SOURCE"]}">Alternative.me</a>'
    if not series or (today - series[-1][0]).days > 2:
        return f'<p class="obs-sub">BTC 恐懼貪婪指數</p><p>暫無最新資料</p><p class="obs-src">來源：{source}</p>'
    last, score, label = series[-1]
    width, height, x0, x1, y0, y1 = 270, 140, 34, 264, 10, 112
    start = today.toordinal() - 29
    px = lambda d: x0 + (d.toordinal() - start) / 29 * (x1 - x0)
    py = lambda v: y1 - v / 100 * (y1 - y0)
    grid = "".join(f'<path class="g{"" if v in (0, 100) else " mid"}" d="M{x0} {py(v):.1f}H{x1}"/>' for v in (0, 25, 50, 75, 100))
    ticks = "".join(f'<text class="t" x="{x0 - 6}" y="{py(v) + 4.5:.1f}" text-anchor="end">{v}</text>' for v in (0, 25, 50, 75, 100))
    words = (f'<text class="t z" x="{x0 + 5}" y="{py(100) + 15:.1f}">貪婪</text>'
             f'<text class="t z" x="{x0 + 5}" y="{py(0) - 6:.1f}">恐懼</text>')
    runs, prior = [], None
    for d, v, _ in series:
        if prior is None or (d - prior).days != 1:
            runs.append([])
        runs[-1].append((px(d), py(v)))
        prior = d
    line = "".join('<polyline class="ln" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in r) + '"/>' for r in runs if len(r) > 1)
    dots = "".join(f'<rect class="pt" x="{px(d) - 2:.1f}" y="{py(v) - 2:.1f}" width="4" height="4"/>' for d, v, _ in series[:-1])
    lx, ly = px(last), py(score)
    end = (f'<rect class="pt-last" x="{lx - 4:.1f}" y="{ly - 4:.1f}" width="8" height="8"/>'
           f'<text class="v" x="{lx - 9:.1f}" y="{ly - 9 if score < 55 else ly + 21:.1f}" text-anchor="end">{score}</text>')
    first_day = last.fromordinal(start)
    mid_day = first_day + timedelta(days=15)
    axis = (f'<text class="t" x="{x0}" y="134">{first_day:%m-%d}</text>'
            f'<text class="t" x="{px(mid_day):.1f}" y="134" text-anchor="middle">{mid_day:%m-%d}</text>'
            f'<text class="t" x="{x1}" y="134" text-anchor="end">{last:%m-%d}</text>')
    scores = [v for _, v, _ in series]
    weekly = [v for d, v, _ in series if (last - d).days < 7]
    desc = (f"最新 {score}／100，{label}；近 {len(series)} 筆最低 {min(scores)}、最高 {max(scores)}；"
            f"最近 7 天均值 {mean(weekly):.0f}。0 為極度恐懼，100 為極度貪婪。")
    rows = "".join(f"<tr><td>{d:%m-%d}</td><td>{v}</td><td>{l}</td></tr>" for d, v, l in reversed(series))
    return ('<p class="obs-sub">BTC 恐懼貪婪指數</p>'
            f'<p class="obs-big"><strong class="obs-v">{score}</strong>／100 <span class="obs-label">{label}</span></p>'
            f'<figure class="obs-fig"><svg class="obs-chart" viewBox="0 0 {width} {height}" preserveAspectRatio="xMinYMid meet" role="img" aria-labelledby="fng-t fng-d">'
            f'<title id="fng-t">BTC 恐懼貪婪指數，近 30 天</title><desc id="fng-d">{desc}</desc>'
            f'{grid}{ticks}{words}{line}{dots}{end}{axis}</svg>'
            f'<figcaption>{last} UTC；近 {len(series)} 筆，最近 7 天均值 {mean(weekly):.0f}。來源：{source}。</figcaption></figure>'
            '<details class="obs-data"><summary>查看每日數值</summary>'
            '<div class="obs-scroll" tabindex="0" role="region" aria-label="恐懼貪婪每日數值">'
            '<table class="obs-mini"><caption class="obs-sr">BTC 恐懼貪婪指數每日數值，新到舊</caption>'
            '<thead><tr><th scope="col">日期（UTC）</th><th scope="col">指數</th><th scope="col">分類</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div></details>')


def vix_block(vix):
    if not vix:
        return '<p class="obs-sub">VIX：美股波動背景</p><p>暫無最新資料</p>'
    day, value, pct = vix
    return ('<p class="obs-sub">VIX：美股波動背景</p>'
            f'<p class="obs-big"><strong class="obs-v">{value:.2f}</strong> 收盤</p>'
            f'{percentile("歷史百分位", pct)}'
            f'<p class="obs-src">{day}，來源：Yahoo Finance。</p>'
            '<p class="obs-note">不是恐懼貪婪指數，也不代表 QQQ 的方向。</p>')


def render_table(cols):
    """Head-to-head table: rows are horizons / risk / context, columns are the assets (stacked per row on phones)."""
    head = "".join(f'<th scope="col"><h2 class="obs-title">{c["name"]}</h2><small>行情 <time>{c["day"]}</time></small></th>' for c in cols)
    dates = "；".join(f'{c["name"]} 行情 {c["day"]}' for c in cols)

    def cells(fn):
        return "".join(f'<td data-label="{c["name"]}" data-market="{c["market"]}">{fn(c)}</td>' for c in cols)

    rows = [(item[1], lambda c, item=item: horizon_cell(item, c["data"])) for item in HORIZONS]
    rows += [("風險", lambda c: risk_cell(c["data"])), ("背景", lambda c: c["context"])]
    body = "".join(f'<tbody><tr><th scope="row">{name}</th>{cells(fn)}</tr></tbody>' for name, fn in rows)
    return ('<div class="obs">'
            f'<p class="obs-dates">{dates}</p>'
            '<table class="obs-table"><caption class="obs-sr">BTC 與 QQQ 的短、中、長期趨勢、風險與市場背景對照</caption>'
            f'<thead><tr><td></td>{head}</tr></thead>{body}</table>'
            f'<p class="obs-legend">{LEGEND}</p></div>')


def on_page_content(html, page, config, files):
    src = page.file.src_uri
    target = files.get_file_from_path("observatory.md")
    if src in {"market/btc.md", "market/qqq.md"}:
        url = get_relative_url(target.url, page.url)
        link = f'<p class="observatory-entry"><a href="{url}">市場觀察室：比較 BTC／QQQ 的趨勢與情緒 →</a></p>'
        # Keep the live close date directly below the asset title.
        return re.sub(r'(<div class="note-card market-basis">.*?</div>)',
                      lambda match: match[0] + link, html, count=1, flags=re.S)
    if src != "observatory.md":
        return html
    now = datetime.now(timezone.utc)
    today = now.date()
    fng = model["fetch_fng"](today) if os.environ.get("OBSERVATORY_FETCH_SENTIMENT") == "1" else []
    vix = model["vix_context"](model["prices"]("_VIX", dates["cutoff"]("_VIX", now)), now.astimezone(dates["market_zone"]("_VIX")).date())
    cols = []
    for name, ticker, max_age, market, context in (
        ("BTC", "BTC-USD", 2, "crypto", lambda: fng_chart(fng, today)),
        ("QQQ", "QQQ", 5, "us", lambda: vix_block(vix)),
    ):
        last_completed = dates["cutoff"](ticker, now)
        market_day = now.astimezone(dates["market_zone"](ticker)).date()
        data = model["describe"](model["prices"](ticker, last_completed), market_day, max_age)
        cols.append({"name": name, "market": market, "data": data, "context": context(),
                     "day": data["date"] if data else "資料不足或未更新"})
    return html.replace("<p>{{ observatory }}</p>", render_table(cols))
