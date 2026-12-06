"""A bounded, optional read-only size snapshot for the public watchlist."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
from math import isfinite
import os
from pathlib import Path
from runpy import run_path
from urllib.error import URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from mkdocs.structure.files import File

HERE = Path(__file__).parent
model = run_path(str(HERE / "observatory.py"))
dates = run_path(str(HERE / "close_date_layout.py"))
SHARES = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
TRADES = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
CRYPTO = ("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
          "?assets=btc,eth&metrics=CapMrktCurUSD&frequency=1d&limit_per_asset=5&page_size=10")
WATCH = {"2330": "台積電", "2317": "鴻海", "2454": "聯發科", "2308": "台達電",
         "btc": "Bitcoin", "eth": "Ethereum"}
ACTIONS = {"2330": "2330.TW", "2317": "2317.TW", "2454": "2454.TW", "2308": "2308.TW", "btc": "BTC", "eth": "ETH"}


def get_data(url):
    try:
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "LarryKang Market Data Hub"})
        with urlopen(request, timeout=8) as response:
            buf = response.read(3_000_001)
        return json.loads(buf) if len(buf) <= 3_000_000 else None
    except (URLError, OSError, ValueError):
        return None


def number(value):
    try:
        n = float(str(value).replace(",", ""))
    except (ValueError, TypeError):
        return None
    return n if isfinite(n) and n > 0 else None


def roc(value):
    if not isinstance(value, str) or len(value) != 7 or not value.isdecimal():
        raise ValueError("Invalid ROC date")
    return date(int(value[:3]) + 1911, int(value[3:5]), int(value[5:]))


def indexed(payload, field, allowed):
    rows = {}
    duplicates = set()
    for row in payload if isinstance(payload, list) else []:
        key = row.get(field) if isinstance(row, dict) else None
        if not isinstance(key, str) or key not in allowed:
            continue
        if key in rows:
            duplicates.add(key)
        rows[key] = row
    return {k: v for k, v in rows.items() if k not in duplicates}


def calculate(now, shares, trades, crypto, fx):
    today_tw = now.astimezone(ZoneInfo("Asia/Taipei")).date()
    today_utc = now.astimezone(timezone.utc).date()
    morning_cutoff = dates["cutoff"]("BTC-USD", now)
    stock_cutoff = dates["cutoff"]("^TWII", now)
    s = indexed(shares, "公司代號", WATCH)
    p = indexed(trades, "Code", WATCH)
    rows = []
    for key in (s.keys() & p.keys()) - {"btc", "eth"}:
        try:
            share_day, close_day = roc(s[key]["出表日期"]), roc(p[key]["Date"])
            close, outstanding = number(p[key]["ClosingPrice"]), number(s[key]["已發行普通股數或TDR原股發行股數"])
        except (ValueError, KeyError):
            continue
        if not close or not outstanding or not (0 <= (today_tw-share_day).days <= 7 and
                0 <= (today_tw-close_day).days <= 5 and close_day < stock_cutoff):
            continue
        # Date-only FX is used strictly before the share price date.
        prior = [(d, v) for d, v in fx if 0 < (close_day-d).days <= 7 and number(v)]
        if not prior:
            continue
        fx_day, rate = max(prior)
        usd = close * outstanding / rate
        if not number(usd):
            continue
        rows.append({"key": key, "label": WATCH[key], "symbol": ACTIONS[key], "kind": "stock",
                     "size_usd": usd, "value_date": str(close_day), "shares_date": str(share_day), "fx_date": str(fx_day)})
    candidates = {}
    entries = crypto.get("data") if isinstance(crypto, dict) else None
    for row in entries if isinstance(entries, list) else []:
        if not isinstance(row, dict) or row.get("asset") not in ("btc", "eth"):
            continue
        try:
            point = date.fromisoformat(row["time"][:10])
        except (TypeError, KeyError, ValueError):
            continue
        cap = number(row.get("CapMrktCurUSD"))
        # Respect source UTC observation dates; do not treat the current day as final.
        if cap and point < morning_cutoff and (today_utc-point).days <= 2:
            key = row["asset"]
            if key not in candidates or point > candidates[key][0]:
                candidates[key] = point, cap
    for key, (point, cap) in candidates.items():
        rows.append({"key": key, "label": WATCH[key], "symbol": ACTIONS[key], "kind": "crypto",
                     "size_usd": cap, "value_date": str(point)})
    return sorted(rows, key=lambda row: (-row["size_usd"], row["key"]))


def prepare(now, fetch=get_data):
    with ThreadPoolExecutor(max_workers=1) as pool:
        crypto_future = pool.submit(fetch, CRYPTO)
        # Do not open simultaneous connections to the same exchange host.
        shares, trades = fetch(SHARES), fetch(TRADES)
        crypto = crypto_future.result()
    fx = model["prices"]("TWD_X", now.astimezone(ZoneInfo("Asia/Taipei")).date()+timedelta(days=1))
    return calculate(now, shares, trades, crypto, fx)


def on_files(files, config):
    global snapshot
    now = datetime.now(timezone.utc)
    rows = prepare(now) if os.environ.get("ASSET_RANKING_FETCH") == "1" else []
    present = {r["key"] for r in rows}
    snapshot = {"schema_version": 1, "generated_at": now.isoformat(), "currency": "USD", "rows": rows,
                "omitted": [key for key in WATCH if key not in present]}
    files.append(File.generated(config, "data/asset-size.json",
                 content=json.dumps(snapshot, ensure_ascii=False, allow_nan=False) + "\n"))
    return files


def size(usd):
    return f"{usd / 1e12:.2f} 兆美元" if usd >= 1e12 else f"{usd / 1e8:,.1f} 億美元"


def ranking(data):
    rows = data["rows"]
    omitted = data["omitted"]
    chunks = []
    if omitted:
        names = "、".join(WATCH[key] for key in omitted)
        chunks.append(f'<div class="note-card"><p>資料不足或待更新，未納入排名：{escape(names)}。</p></div>')
    if not rows:
        return '<p>目前沒有可核實的資料，暫不排名。</p>' + "".join(chunks)
    chunks.append('<p class="rank-meta">已核實 <strong>' + str(len(rows)) + '</strong> 個標的 · 美元規模由大到小</p>')
    chunks.append('<ol class="rank-list" aria-label="觀察名單規模排行">')
    for i, row in enumerate(rows, 1):
        stock = row["kind"] == "stock"
        note = (f'股數來源日 {row["shares_date"]} · 匯率 {row["fx_date"]}' if stock else "Coin Metrics 流通市值 UTC")
        label = escape(row["label"])
        chunks.append(f'<li><span class="rank-number">{i}</span><div><strong>{label}</strong>'
                      f'<small>{escape(row["symbol"])} · {"台股普通股" if stock else "加密資產"}</small></div>'
                      f'<div class="rank-value"><strong>{size(row["size_usd"])}</strong>'
                      f'<small><time datetime="{row["value_date"]}">{row["value_date"]}</time></small></div>'
                      f'<details><summary>資料口徑</summary><p>{note}</p></details></li>')
    chunks.append('</ol>')
    return "".join(chunks)


def on_page_content(html, page, config, files):
    if page.file.src_uri == "asset-ranking.md":
        return html.replace("<p>{{ asset-ranking }}</p>", ranking(snapshot))
    return html
