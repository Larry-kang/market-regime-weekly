"""A bounded, optional read-only size snapshot for the public watchlist."""
from calendar import month_abbr
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import escape, unescape
import json
from math import isfinite
import os
import re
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
FUNDS = {
    "ivv": ("IVV", "iShares Core S&P 500 ETF", "https://www.ishares.com/us/products/239726/ishares-core-sp-500-etf-ivv"),
    "spy": ("SPY", "SPDR S&P 500 ETF Trust", "https://www.ssga.com/us/en/intermediary/etfs/spdr-sp-500-etf-trust-spy"),
}
# Issuer balance-sheet facts, not weighted-average EPS shares.
STOCK_FACTS = {
    "msft": ("MSFT", "Microsoft", 7_427_000_000, date(2026, 9, 30), date(2026, 10, 28),
             "https://www.microsoft.com/en-us/investor/earnings/fy-2027-q1/press-release-webcast"),
}
WATCH = {"2330": "台積電", "2317": "鴻海", "2454": "聯發科", "2308": "台達電",
         "btc": "Bitcoin", "eth": "Ethereum"}
KINDS = {"stock": "公司", "etf": "ETF", "crypto": "加密資產", "metal": "貴金屬"}
MEASURES = {"stock": "普通股市值", "etf": "基金規模", "crypto": "流通市值", "metal": "存量估值"}
MARKS = {"btc": "₿", "eth": "Ξ", "gold": "Au", "silver": "Ag"}
BASE_WATCH = {"gold", "silver", "aapl", "nvda", "msft", "amzn", "spcx", "tsla", "meta"}
ACTIONS = {"2330": "2330.TW", "2317": "2317.TW", "2454": "2454.TW", "2308": "2308.TW", "btc": "BTC", "eth": "ETH"}


def fetch_bytes(url, max_bytes=3_000_000):
    try:
        request = Request(url, headers={"User-Agent": "LarryKang Market Data Hub"})
        with urlopen(request, timeout=8) as response:
            buf = response.read(max_bytes + 1)
        return buf if len(buf) <= max_bytes else b""
    except (URLError, OSError, ValueError):
        return b""


def get_data(url):
    try:
        return json.loads(fetch_bytes(url))
    except (ValueError, UnicodeError):
        return None


def fund_row(key, html, now):
    # Exact published metric and associated observation date. No price-based AUM proxy.
    page = unescape(html)
    if key == "ivv":
        match = re.search(r'"name":"Net Assets of Fund","value":"\$([0-9,.]+)","unitText":"USD","valueReference":\{[^{}]*"value":"([A-Z][a-z]{2} [0-9]{1,2}, [0-9]{4})"', page)
        if not match:
            return None
        amount, date_text = match.groups()
    elif key == "spy":
        match = re.search(r'"label":"Assets Under Management","value":"\$[0-9,.]+ M","asOfDate":"[^"]+","asOfDateSimple":"([A-Z][a-z]{2} [0-9]{1,2} [0-9]{4})","originalValue":"([0-9.]+)"', page)
        if not match:
            return None
        date_text, amount = match.groups()
    else:
        return None
    try:
        month, day, year = date_text.replace(",", "").split()
        stamp = date(int(year), list(month_abbr).index(month), int(day))
    except ValueError:
        return None
    usd = number(amount)
    today = now.astimezone(dates["market_zone"]("SPY")).date()
    if not usd or not (0 <= (today-stamp).days <= 5) or stamp >= dates["cutoff"]("SPY", now):
        return None
    symbol, label, source = FUNDS[key]
    return {"key":key, "label":label, "symbol":symbol, "kind":"etf", "size_usd":usd,
            "value_date":str(stamp), "source":source}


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


def pending_rows():
    manifest = HERE.parent / "docs/data/universe.json"
    path = HERE.parent / "data/market_history"
    assets = json.loads(manifest.read_text(encoding="utf-8"))["assets"]
    out = []
    for item in assets:
        key, symbol, kind = item["key"], item["symbol"], item["category"]
        if key not in BASE_WATCH and "size_watchlist" not in item.get("roles", []):
            continue
        filename = symbol.replace("^", "_").replace("=", "_") + ".csv.gz"
        out.append({"key":key, "symbol":symbol, "label":item["label"],
                    "kind":"metal" if key in {"gold", "silver"} else "etf" if kind == "broad_etf" else "stock",
                    "has_daily_history":(path / filename).is_file()})
    return sorted(out, key=lambda r:(r["kind"], r["symbol"]))


def issuer_stocks(now):
    exchange_day = now.astimezone(dates["market_zone"]("MSFT")).date()
    cutoff = dates["cutoff"]("MSFT", now)
    rows = []
    for key, (symbol, label, shares, shares_day, filed, source) in STOCK_FACTS.items():
        if filed >= cutoff or not (0 <= (exchange_day-shares_day).days <= 120):
            continue
        history = model["prices"](symbol, cutoff, field="Close")
        if not history or (exchange_day-history[-1][0]).days > 5 or history[-1][0] < filed:
            continue
        day, close = history[-1]
        usd = number(close*shares)
        if usd:
            rows.append({"key":key,"label":label,"symbol":symbol,"kind":"stock","size_usd":usd,
                         "value_date":str(day),"shares_date":str(shares_day),"source":source})
    return rows


def on_files(files, config):
    global snapshot
    now = datetime.now(timezone.utc)
    rows = []
    if os.environ.get("ASSET_RANKING_FETCH") == "1":
        with ThreadPoolExecutor(max_workers=2) as pool:
            fund_jobs = {key:pool.submit(fetch_bytes, item[2], 5_000_000) for key, item in FUNDS.items()}
            rows = prepare(now) + issuer_stocks(now)
            for key, job in fund_jobs.items():
                row = fund_row(key, job.result().decode("utf-8", errors="replace"), now)
                if row:
                    rows.append(row)
        rows.sort(key=lambda row: (-row["size_usd"], row["key"]))
    present = {r["key"] for r in rows}
    snapshot = {"schema_version": 1, "generated_at": now.isoformat(), "currency": "USD", "rows": rows,
                "pending": [r for r in pending_rows() if r["key"] not in present],
                "omitted": [key for key in WATCH if key not in present]}
    files.append(File.generated(config, "data/asset-size.json",
                 content=json.dumps(snapshot, ensure_ascii=False, allow_nan=False) + "\n"))
    return files


def size(usd):
    return f"{usd / 1e12:.2f} 兆美元" if usd >= 1e12 else f"{usd / 1e8:,.1f} 億美元"


def icon(row):
    mark = MARKS.get(row["key"], row["symbol"].split(".")[0][:4])
    return f'<span class="rank-icon" data-kind="{row["kind"]}" aria-hidden="true">{escape(mark)}</span>'


def ranking(data):
    rows = data["rows"]
    omitted = data["omitted"]
    pending = data["pending"]
    chunks = ['<section class="rank-board" data-rank-board aria-label="美元規模排行">']
    tabs = "".join(f'<button type="button" data-rank-filter="{key}" aria-pressed="{str(key == "all").lower()}">{label}</button>'
                   for key, label in {"all":"全部", **KINDS}.items())
    chunks.append(f'<div class="rank-filters" role="group" aria-label="篩選資產類別" hidden>{tabs}</div>')
    chunks.append('<p class="rank-meta" data-rank-meta role="status">已核實 <strong>' + str(len(rows)) +
                  '</strong> 個資產規模 · 美元由大到小</p>')
    if omitted:
        names = "、".join(WATCH[key] for key in omitted)
        chunks.append(f'<p class="rank-warning">暫無最新規模：{escape(names)}。</p>')
    chunks.append('<p data-rank-empty' + (' hidden' if rows else '') + '>此分類暫無已驗證的規模資料。已追蹤行情請見下方。</p>')
    chunks.append('<ol class="rank-list" aria-label="有可核實規模的標的">')
    for i, row in enumerate(rows, 1):
        kind = row["kind"]
        if kind == "stock":
            note = f'股數資料日 {row["shares_date"]}'
            if row.get("fx_date"):
                note += f' · 匯率 {row["fx_date"]}'
            if row.get("source"):
                note += f' · <a href="{escape(row["source"], quote=True)}">發行商財報</a>估算'
        elif kind == "etf":
            note = f'<a href="{escape(row["source"], quote=True)}">發行商公布的基金資產規模</a>，不是成交價乘上股數'
        else:
            note = "Coin Metrics 流通市值 UTC"
        label = escape(row["label"])
        chunks.append(f'<li data-rank-kind="{kind}"><span class="rank-number">{i}</span>'
                      f'<div class="rank-ident">{icon(row)}<div><strong>{label}</strong>'
                      f'<small>{escape(row["symbol"])} · {KINDS[kind]}</small></div></div>'
                      f'<div class="rank-value"><strong>{size(row["size_usd"])}</strong>'
                      f'<small>{MEASURES[kind]} · <time datetime="{row["value_date"]}">{row["value_date"]}</time></small></div>'
                      f'<details><summary>資料口徑</summary><p>{note}</p></details></li>')
    chunks.append('</ol>')
    chunks.append(f'<details class="rank-pending" data-rank-pending><summary>已列入觀察，規模待補 <span data-pending-number>{len(pending)}</span></summary>'
                  '<p>以下不是規模名次。日線用原市場幣別；ETF 與貴金屬須另外驗證規模資料。</p><ul>')
    for row in pending:
        message = "已有日線" if row["has_daily_history"] else "日線待確認"
        chunks.append(f'<li data-rank-pending-kind="{row["kind"]}">{icon(row)}<span><strong>{escape(row["label"])}</strong>'
                      f'<small>{escape(row["symbol"])} · {KINDS[row["kind"]]} · {message}</small></span></li>')
    chunks.append('</ul></details></section>')
    return "".join(chunks)


def on_page_content(html, page, config, files):
    if page.file.src_uri == "asset-ranking.md":
        return html.replace("<p>{{ asset-ranking }}</p>", ranking(snapshot))
    return html
