"""Recalculate current pages from the collected cache; never rewrite archives."""
from collections import Counter
from datetime import datetime, timezone
from functools import cache
from html import escape
from pathlib import Path
import re
from runpy import run_path

HERE = Path(__file__).parent
model = run_path(str(HERE / "generate_site.py"))
dates = run_path(str(HERE / "close_date_layout.py"))
ASSETS = {spec["key"]: spec for spec in model["ASSETS"]}
REQUIRED = ("close", "weekly_ma20", "weekly_ma50", "weekly_ma200", "weekly_rsi",
            "weekly_hist", "dist_200w_pct", "daily_ma20", "daily_ma50", "daily_ma200",
            "daily_rsi", "daily_hist")


def current_snapshot(spec, now, read=None):
    read = model["load_cached_history"] if read is None else read
    symbol = spec["symbol"]
    try:
        history = read(symbol)
        if history.empty:
            return None, None, "暫無行情"
        history = history[history.index.date < dates["cutoff"](symbol, now)]
        if history.empty:
            return None, None, "暫無完成收盤"
        day = history.index[-1].date()
        if dates["is_stale"](symbol, now, day):
            return None, day, "資料待更新"
        snap = model["snapshot_from_history"](spec, history)
        if not all(model["is_number"](snap[key]) for key in REQUIRED) or snap["weekly_ma200"] <= 0:
            return None, day, "歷史資料不足"
        return snap, day, None
    except (OSError, TypeError, ValueError, KeyError, EOFError, RuntimeError):
        return None, None, "行情無法讀取"


@cache
def market_state(now):
    return {key: current_snapshot(spec, now) for key, spec in ASSETS.items()}


def market_summary(states):
    # Describe the observed stage distribution, not an aggregate buy/sell call.
    counts = Counter(snap["stage"] for snap, _, _ in states.values() if snap is not None)
    total = sum(counts.values())
    expected = len(ASSETS)
    if not total:
        return "目前沒有足夠的已完成收盤資料，暫不判斷。"
    parts = "、".join(f"{count} 個{stage}" for stage in model["STAGE_ORDER"] if (count := counts[stage]))
    lead = f"{expected} 個核心標的中，{total} 個可判讀：{parts}。"
    if total < expected:
        lead += "未更新或不足的標的不列入。"
    return lead


def basis(day):
    return f'行情截至 <time datetime="{day}">{day}</time>' if day else "尚無可用行情日期"


def home(markdown, states):
    # Keep the published report links, but replace the archived summary/cards.
    prefix, count = re.subn(r'<div class="note-card report-summary">.*\Z', "", markdown, count=1, flags=re.S)
    if not count:
        prefix = markdown.split("## 最新標的狀態", 1)[0]
    reports = re.search(r'<nav class="report-entries"[^>]*>.*?</nav>.*?<p class="report-archives">.*?</p>', prefix, re.S)
    archive = reports[0] if reports else ""
    intro = (prefix[:reports.start()] + prefix[reports.end():]) if reports else prefix
    cards = []
    for key, spec in ASSETS.items():
        snap, day, reason = states[key]
        label = escape(spec["label"])
        stage = f"週期：{escape(snap['stage'])}" if snap is not None else escape(reason)
        detail = f" · 短線：{escape(snap['daily_overlay']['state'])}" if snap is not None else " · 暫不判斷"
        cards.append(f'''<li class="market-status-row">
  <a href="market/{key}/">{label}</a><span>{stage}{detail}</span><small>{basis(day)}{" UTC" if day and key == "btc" else ""}</small>
</li>''')
    return intro.rstrip() + f'''

<div class="note-card report-summary">
  <p><strong>市場摘要</strong> <span class="report-date">依最新完成收盤</span></p>
  <p>{market_summary(states)}</p>
  <p class="report-freshness">行情採集後，隨網站發布重算。各市場日期可能不同；BTC 日線於台灣時間 08:00 完成，休市則沿用最近交易日。日報、週報仍保留原快照。</p>
</div>

## 最新標的狀態

<ul class="market-status-list">
{chr(10).join(cards)}
</ul>

## 市場工具

<nav class="market-tools" aria-label="市場工具">
  <a href="observatory/">市場觀察室</a>
  <a href="asset-ranking/">資產規模排行</a>
  <a href="dca/">DCA 歷史試算</a>
  <a href="https://lab.larrykang.com/tools/">Larry Lab 工具 ↗</a>
</nav>

## 市場報告

{archive}
'''


def asset_page(spec, state, fallback):
    snap, day, reason = state
    if snap is None:
        title = next((line for line in fallback.splitlines() if line.startswith("# ")), f"# {spec['label']}")
        return (f'{title}\n\n<div class="note-card market-basis"><p><strong>{basis(day)}。</strong></p>'
                f'<p>{escape(reason)}，暫不顯示市場判斷。</p></div>\n')
    body = model["render_asset_page"](spec, snap, day.isoformat()).split("---", 2)[2].lstrip()
    source = "Coinbase Exchange（備援）" if snap.get("close_source") == "Coinbase Exchange" else "Yahoo Finance"
    note = (f'<div class="note-card market-basis"><p><strong>{basis(day)}</strong>'
            f'{" UTC" if spec["key"] == "btc" else ""} · {source} 已完成日線。</p>'
            '<p>週期、短線與技術指標均使用截至上方日期的已收盤日線重算；規則判讀不等於買賣指令。</p></div>')
    title, rest = body.split("\n", 1)
    return f"{title}\n\n{note}\n{rest}"


def on_config(config):
    global build_time
    build_time = datetime.now(timezone.utc)
    market_state.cache_clear()


def on_page_markdown(markdown, page, config, files):
    src = page.file.src_uri
    if src == "index.md":
        return home(markdown, market_state(build_time))
    match = re.fullmatch(r"market/([a-z0-9]+)\.md", src)
    if match and (key := match[1]) in ASSETS:
        return asset_page(ASSETS[key], market_state(build_time)[key], markdown)
    return markdown
