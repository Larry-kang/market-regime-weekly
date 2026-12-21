"""A bounded, optional read-only size snapshot for the public watchlist."""
from calendar import month_abbr
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, timedelta, timezone
import gzip
from html import escape, unescape
import json
from math import isfinite
import os
import re
from pathlib import Path
from runpy import run_path
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from mkdocs.structure.files import File

HERE = Path(__file__).parent
HISTORY = HERE.parent / "data" / "market_history"
model = run_path(str(HERE / "observatory.py"))
dates = run_path(str(HERE / "close_date_layout.py"))
company = run_path(str(HERE / "company_shares.py"))
etf_aum = run_path(str(HERE / "etf_aum.py"))
universe = run_path(str(HERE / "market_universe.py"))

SHARES = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
TRADES = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
TPEX_SHARES = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"
TPEX_TRADES = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"
CRYPTO_FALLBACK = (
    "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
    "?assets=btc,eth&metrics=CapMrktCurUSD&frequency=1d&limit_per_asset=5&page_size=10"
)
COINGECKO_API = "https://api.coingecko.com/api/v3/coins/markets"

# World Gold Council quarterly above-ground stock baseline.
# Silver: no reliable current above-ground stock figure; intentionally omitted from ranking.
# Platinum (PL=F), Palladium (PA=F), Copper (HG=F): daily price history only, not ranked by market cap.
WGC_GOLD_ABOVE_GROUND_TONNES = 224_200
TROY_OZ_PER_METRIC_TONNE = 32_150.7465686
WGC_GOLD_QUARTER = "2026 Q3"
WGC_GOLD_SOURCE = "https://www.gold.org/goldhub/data/how-much-gold"

FUNDS = {
    "ivv": ("IVV", "iShares Core S&P 500 ETF", "https://www.ishares.com/us/products/239726/ishares-core-sp-500-etf-ivv"),
    "spy": ("SPY", "SPDR S&P 500 ETF Trust", "https://www.ssga.com/us/en/intermediary/etfs/spdr-sp-500-etf-trust-spy"),
}

_TW100 = universe["tw_top100_registry"]()
_CRYPTO20 = universe["crypto_top20_registry"]()

TWSE_WATCH = {r["code"]: r["label"] for r in _TW100 if r.get("exchange") == "TWSE"}
TPEX_WATCH = {r["code"]: r["label"] for r in _TW100 if r.get("exchange") == "TPEx"}
CRYPTO_BY_CG_ID = {r["coingecko_id"]: r for r in _CRYPTO20 if r.get("coingecko_id")}
CRYPTO_BY_KEY = {r["key"]: r for r in _CRYPTO20}

WATCH = {
    **TWSE_WATCH,
    **TPEX_WATCH,
    **{r["key"]: r.get("name", r["label"]) for r in _CRYPTO20},
}
CORE_WATCH = ("2330", "2317", "2454", "2308", "btc", "eth")
KINDS = {"stock": "公司", "etf": "ETF", "crypto": "加密資產", "metal": "貴金屬"}
MEASURES = {"stock": "普通股市值", "etf": "基金規模", "crypto": "流通市值", "metal": "存量估值"}
MARKS = {"btc": "₿", "eth": "Ξ", "gold": "Au", "silver": "Ag"}
BASE_WATCH = {"gold", "silver", "aapl", "nvda", "msft", "amzn", "spcx", "tsla", "meta"}
ACTIONS = {
    **{r["code"]: r["symbol"] for r in _TW100},
    **{r["key"]: r["label"] for r in _CRYPTO20},
}


def coingecko_url():
    ids = ",".join(r["coingecko_id"] for r in _CRYPTO20 if r.get("coingecko_id"))
    return f"{COINGECKO_API}?vs_currency=usd&ids={ids}&order=market_cap_desc&per_page=50&page=1&sparkline=false"


def fetch_bytes(url, max_bytes=15_000_000, retries=4):
    for attempt in range(retries):
        try:
            request = Request(url, headers={"User-Agent": "MarketRegimeWeekly contact@larrykang.com"})
            with urlopen(request, timeout=25) as response:
                buf = response.read(max_bytes + 1)
            return buf if len(buf) <= max_bytes else b""
        except (URLError, OSError, ValueError):
            if attempt + 1 < retries:
                time.sleep(0.8 * (attempt + 1))
    return b""


def get_data(url):
    try:
        raw = fetch_bytes(url)
        return json.loads(raw) if raw else None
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
    if not usd or not (0 <= (today - stamp).days <= 5) or stamp >= dates["cutoff"]("SPY", now):
        return None
    symbol, label, source = FUNDS[key]
    return {"key": key, "label": label, "symbol": symbol, "kind": "etf", "size_usd": usd,
            "value_date": str(stamp), "source": source}


def gold_stock_row(now, history_root=HISTORY):
    """Calculate Gold above-ground market cap using World Gold Council stock x GC=F close."""
    path = history_root / "GC_F.csv.gz"
    if not path.is_file():
        return None
    today = now.astimezone(dates["market_zone"]("GC=F")).date()
    cutoff = dates["cutoff"]("GC=F", now)
    points = {}
    try:
        with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                day = date.fromisoformat(row["Date"])
                if day >= cutoff:
                    continue
                close = number(row.get("Close"))
                if close:
                    points[day] = close
    except (OSError, ValueError, KeyError, EOFError):
        return None
    if not points:
        return None
    last_day = max(points)
    close = points[last_day]
    if not (0 <= (today - last_day).days <= 5):
        return None
    size_usd = WGC_GOLD_ABOVE_GROUND_TONNES * TROY_OZ_PER_METRIC_TONNE * close
    if not number(size_usd):
        return None
    return {
        "key": "gold",
        "label": "黃金（地上存量）",
        "symbol": "GC=F",
        "kind": "metal",
        "size_usd": size_usd,
        "value_date": last_day.isoformat(),
        "stock_baseline": f"WGC {WGC_GOLD_QUARTER} · {WGC_GOLD_ABOVE_GROUND_TONNES:,} 噸",
        "source": WGC_GOLD_SOURCE,
    }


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


def _tw_rows(shares, trades, allowed, share_code_field, share_date_field, share_val_field,
             trade_code_field, trade_date_field, trade_close_field, suffix, today_tw, stock_cutoff, fx):
    s = indexed(shares, share_code_field, allowed)
    p = indexed(trades, trade_code_field, allowed)
    rows = []
    for key in s.keys() & p.keys():
        try:
            share_day = roc(s[key][share_date_field])
            close_day = roc(p[key][trade_date_field])
            close = number(p[key][trade_close_field])
            outstanding = number(s[key][share_val_field])
        except (ValueError, KeyError, TypeError):
            continue
        if not close or not outstanding or not (
            0 <= (today_tw - share_day).days <= 7
            and 0 <= (today_tw - close_day).days <= 5
            and close_day < stock_cutoff
        ):
            continue
        # Date-only FX is used strictly before the share price date.
        prior = [(d, v) for d, v in fx if 0 < (close_day - d).days <= 7 and number(v)]
        if not prior:
            continue
        fx_day, rate = max(prior)
        usd = close * outstanding / rate
        if not number(usd):
            continue
        rows.append({
            "key": key,
            "label": allowed[key],
            "symbol": f"{key}{suffix}",
            "kind": "stock",
            "size_usd": usd,
            "value_date": str(close_day),
            "shares_date": str(share_day),
            "fx_date": str(fx_day),
        })
    return rows


def _crypto_rows(crypto, today_utc, morning_cutoff):
    rows = []
    # CoinGecko /coins/markets list format (Top 20 non-stablecoin)
    if isinstance(crypto, list):
        seen = set()
        for entry in crypto:
            if not isinstance(entry, dict):
                continue
            cg_id = entry.get("id")
            spec = CRYPTO_BY_CG_ID.get(cg_id)
            if not spec or spec["key"] in seen:
                continue
            cap = number(entry.get("market_cap"))
            raw_updated = entry.get("last_updated")
            try:
                point = date.fromisoformat(str(raw_updated)[:10])
            except (TypeError, ValueError):
                continue
            if cap and 0 <= (today_utc - point).days <= 2:
                seen.add(spec["key"])
                rows.append({
                    "key": spec["key"],
                    "label": spec.get("name", spec["label"]),
                    "symbol": spec["label"],
                    "kind": "crypto",
                    "size_usd": cap,
                    "value_date": str(point),
                    "source": "https://www.coingecko.com/",
                })
        return rows

    # Coin Metrics Community API dict format (fallback & legacy compatibility)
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
        if cap and point < morning_cutoff and (today_utc - point).days <= 2:
            key = row["asset"]
            if key not in candidates or point > candidates[key][0]:
                candidates[key] = point, cap
    for key, (point, cap) in candidates.items():
        spec = CRYPTO_BY_KEY.get(key, {"label": key.upper(), "name": WATCH.get(key, key.upper())})
        rows.append({
            "key": key,
            "label": spec.get("name", spec["label"]),
            "symbol": spec["label"],
            "kind": "crypto",
            "size_usd": cap,
            "value_date": str(point),
        })
    return rows


def calculate(now, shares, trades, crypto, fx, tpex_shares=None, tpex_trades=None):
    today_tw = now.astimezone(ZoneInfo("Asia/Taipei")).date()
    today_utc = now.astimezone(timezone.utc).date()
    morning_cutoff = dates["cutoff"]("BTC-USD", now)
    stock_cutoff = dates["cutoff"]("^TWII", now)
    rows = []
    rows.extend(_tw_rows(
        shares, trades, TWSE_WATCH,
        "公司代號", "出表日期", "已發行普通股數或TDR原股發行股數",
        "Code", "Date", "ClosingPrice",
        ".TW", today_tw, stock_cutoff, fx,
    ))
    if tpex_shares and tpex_trades:
        rows.extend(_tw_rows(
            tpex_shares, tpex_trades, TPEX_WATCH,
            "SecuritiesCompanyCode", "Date", "IssueShares",
            "SecuritiesCompanyCode", "Date", "Close",
            ".TWO", today_tw, stock_cutoff, fx,
        ))
    rows.extend(_crypto_rows(crypto, today_utc, morning_cutoff))
    return sorted(rows, key=lambda row: (-row["size_usd"], row["key"]))


def prepare(now, fetch=get_data):
    with ThreadPoolExecutor(max_workers=3) as pool:
        crypto_future = pool.submit(fetch, coingecko_url())
        # Do not open simultaneous connections to the same exchange host.
        twse_future = pool.submit(lambda: (fetch(SHARES), fetch(TRADES)))
        tpex_future = pool.submit(lambda: (fetch(TPEX_SHARES), fetch(TPEX_TRADES)))
        crypto = crypto_future.result()
        if not isinstance(crypto, list) or not crypto:
            crypto = fetch(CRYPTO_FALLBACK)
        shares, trades = twse_future.result()
        tpex_shares, tpex_trades = tpex_future.result()
    fx = model["prices"]("TWD_X", now.astimezone(ZoneInfo("Asia/Taipei")).date() + timedelta(days=1))
    return calculate(now, shares, trades, crypto, fx, tpex_shares=tpex_shares, tpex_trades=tpex_trades)


PENDING_REASON_ZH = {
    "sec_concept_unavailable": "SEC 20-F 外國發行人／無單一總股數申報",
    "sec_multiclass_or_ambiguous": "SEC 多股別／無單一合計總股數",
    "sec_multiclass_unequal_ratio": "SEC 多股別非 1:1 權益比例（待另驗證）",
    "sec_stale_or_no_recent_10k_10q": "SEC 近期無 10-K/10-Q 股數申報",
    "sec_fetch_error": "SEC 資料暫時無法取得",
}


def pending_rows():
    manifest = HERE.parent / "docs/data/universe.json"
    path = HERE.parent / "data/market_history"
    assets = json.loads(manifest.read_text(encoding="utf-8"))["assets"]
    snap = company["load_json"](company["SNAPSHOT"])
    sec_pending = snap.get("pending", {}) if isinstance(snap, dict) else {}
    out = []
    seen = set()
    etf_symbols = etf_aum["ALL_ETF_SET"]
    for item in assets:
        key, symbol, kind = item["key"], item["symbol"], item["category"]
        in_sec_pending = symbol in sec_pending
        is_etf = symbol in etf_symbols
        if key not in BASE_WATCH and "size_watchlist" not in item.get("roles", []) and not in_sec_pending and not is_etf:
            continue
        if key in seen:
            continue
        seen.add(key)
        filename = symbol.replace("^", "_").replace("=", "_") + ".csv.gz"
        entry = {"key": key, "symbol": symbol, "label": item["label"],
                 "kind": "metal" if key in {"gold", "silver"} else "etf" if is_etf else "stock",
                 "has_daily_history": (path / filename).is_file()}
        if in_sec_pending:
            entry["reason"] = PENDING_REASON_ZH.get(sec_pending[symbol], "SEC 股數待補")
        out.append(entry)
    return sorted(out, key=lambda r: (r["kind"], r["symbol"]))


def issuer_stocks(now):
    exchange_day = now.astimezone(dates["market_zone"]("MSFT")).date()
    cutoff = dates["cutoff"]("MSFT", now)
    snapshot = company["load_json"](company["SNAPSHOT"])
    if snapshot.get("schema_version") != 1:
        return []
    dup_classes = company.get("DUPLICATE_SHARE_CLASSES", {})
    cross_excluded = company.get("CROSS_LISTED_EXCLUDED", {})
    rows = []
    seen_ciks = set()
    for symbol, (label, cik) in company["ISSUERS"].items():
        if symbol in dup_classes or symbol in cross_excluded or cik in seen_ciks:
            continue
        facts = snapshot.get("issuers", {}).get(symbol, [])
        verified = snapshot.get("split_verified_through", {}).get(symbol, "")
        try:
            row = company["estimate"](facts, company["price_basis"](symbol, cutoff), exchange_day, verified)
        except (ValueError, TypeError, KeyError, OverflowError):
            continue
        if row:
            seen_ciks.add(cik)
            rows.append({"key": symbol.lower().replace("-", "_"), "label": label, "symbol": symbol, "kind": "stock", **row})
    return rows


def on_files(files, config):
    global snapshot
    now = datetime.now(timezone.utc)
    live = os.environ.get("ASSET_RANKING_FETCH") == "1"
    rows = issuer_stocks(now)
    gold = gold_stock_row(now)
    if gold:
        rows.append(gold)
    if live:
        with ThreadPoolExecutor(max_workers=2) as pool:
            etf_future = pool.submit(etf_aum["resolve_etf_rows"], now, live_fetch=True)
            rows += prepare(now)
            etf_rows, etf_pending = etf_future.result()
            rows += etf_rows
    else:
        etf_rows, etf_pending = etf_aum["resolve_etf_rows"](now, live_fetch=False)
        rows += etf_rows
    rows.sort(key=lambda row: (-row["size_usd"], row["key"]))
    present = {r["key"] for r in rows}
    etf_pending_by_key = {r["key"]: r for r in etf_pending}
    merged_pending = []
    for r in pending_rows():
        if r["key"] in present:
            continue
        merged_pending.append(etf_pending_by_key.get(r["key"], r))
    snapshot = {"schema_version": 1, "generated_at": now.isoformat(), "currency": "USD", "rows": rows,
                "pending": merged_pending,
                "omitted": [key for key in CORE_WATCH if key not in present]}
    files.append(File.generated(config, "data/asset-size.json",
                 content=json.dumps(snapshot, ensure_ascii=False, allow_nan=False) + "\n"))
    return files


def size(usd):
    return f"{usd / 1e12:.2f} 兆美元" if usd >= 1e12 else f"{usd / 1e8:,.1f} 億美元"


LOGO_ROOT = Path(__file__).resolve().parents[1] / "docs"
# Generic per-kind logo folders for all ranked and pending asset classes.
LOGO_KINDS = {"crypto": "crypto", "stock": "stock", "etf": "etf", "metal": "metal"}
LOGO_EXTS = ("svg", "webp")


def logo_path(row, logo_root=None):
    """Site-relative path of a bundled local logo, or None when no file is shipped (text badge fallback)."""
    folder = LOGO_KINDS.get(row["kind"])
    key = row["key"]
    if not folder or not re.fullmatch(r"[a-z0-9_-]+", key):
        return None
    root = logo_root or LOGO_ROOT
    for ext in LOGO_EXTS:
        rel = f"assets/logos/{folder}/{key}.{ext}"
        if (root / rel).is_file():
            return rel
    return None


def icon(row, logo_root=None):
    logo = logo_path(row, logo_root)
    if logo:
        # Same-origin static file; lazy + fixed size keeps the page lean and avoids layout shift.
        return (f'<span class="rank-icon rank-logo" data-kind="{row["kind"]}" aria-hidden="true">'
                f'<img src="../{logo}" alt="" loading="lazy" decoding="async" width="32" height="32"></span>')
    mark = MARKS.get(row["key"], row["symbol"].split(".")[0][:4])
    chars = min(len(mark), 5)
    return (f'<span class="rank-icon" data-kind="{row["kind"]}" data-chars="{chars}" aria-hidden="true">'
            f'{escape(mark)}</span>')


def ranking(data):
    rows = data["rows"]
    omitted = data["omitted"]
    pending = data["pending"]
    chunks = ['<section class="rank-board" data-rank-board aria-label="美元規模排行">']
    tabs = "".join(f'<button type="button" data-rank-filter="{key}" aria-pressed="{str(key == "all").lower()}">{label}</button>'
                   for key, label in {"all": "全部", **KINDS}.items())
    chunks.append(f'<div class="rank-filters" role="group" aria-label="篩選資產類別" hidden>{tabs}</div>')
    chunks.append('<p class="rank-meta" data-rank-meta role="status">已核實 <strong>' + str(len(rows)) +
                  '</strong> 個資產規模 · 美元由大到小</p>')
    if omitted:
        names = "、".join(WATCH[key] for key in omitted)
        chunks.append(f'<p class="rank-warning">暫無最新規模：{escape(names)}。</p>')
    chunks.append('<p data-rank-empty' + (' hidden' if rows else '') + '>目前沒有可排名的規模資料。</p>')
    chunks.append('<ol class="rank-list" aria-label="有可核實規模的標的">')
    for i, row in enumerate(rows, 1):
        kind = row["kind"]
        label = escape(row["label"])
        chunks.append(f'<li data-rank-kind="{kind}"><span class="rank-number">{i}</span>'
                      f'<div class="rank-ident">{icon(row)}<div><strong>{label}</strong>'
                      f'<small>{escape(row["symbol"])} · {KINDS[kind]}</small></div></div>'
                      f'<div class="rank-value"><strong>{size(row["size_usd"])}</strong>'
                      f'<small>{MEASURES[kind]} · <time datetime="{row["value_date"]}">{row["value_date"]}</time></small></div></li>')
    chunks.append('</ol>')
    chunks.append(f'<details class="rank-pending" data-rank-pending><summary>已列入觀察，規模待補 <span data-pending-number>{len(pending)}</span></summary>'
                  '<p>以下不是規模名次。日線用原市場幣別；ETF 與白銀須另外驗證規模資料。</p><ul>')
    for row in pending:
        base_msg = "已有日線" if row["has_daily_history"] else "日線待確認"
        message = f'{base_msg} · {row["reason"]}' if row.get("reason") else base_msg
        chunks.append(f'<li data-rank-pending-kind="{row["kind"]}">{icon(row)}<span><strong>{escape(row["label"])}</strong>'
                      f'<small>{escape(row["symbol"])} · {KINDS[row["kind"]]} · {message}</small></span></li>')
    chunks.append('</ul></details></section>')
    return "".join(chunks)


def ranking_sources(data):
    items = []
    for row in data["rows"]:
        facts = []
        if row.get("stock_baseline"):
            facts.append(escape(str(row["stock_baseline"])))
        for key, label in (("shares_date", "股數基準日"), ("filed", "申報日"), ("fx_date", "匯率日期")):
            if row.get(key):
                day = escape(str(row[key]))
                facts.append(f'{label} <time datetime="{day}">{day}</time>')
        if row.get("source"):
            url = escape(row["source"], quote=True)
            link = row.get("source_label") or (
                "世界黃金協會" if row["kind"] == "metal"
                else "CoinGecko" if row["kind"] == "crypto"
                else "發行商財報" if row["kind"] == "stock"
                else "基金發行商"
            )
            facts.append(f'<a href="{url}">{link}</a>')
        if facts:
            symbol = escape(row["symbol"])
            items.append(f'<li><strong>{symbol}</strong>：{" · ".join(facts)}</li>')
    if not items:
        return ""
    return ('<details class="rank-sources"><summary>查看股數日期與原始來源</summary>'
            '<ul>' + "".join(items) + '</ul></details>')


def on_page_content(html, page, config, files):
    if page.file.src_uri == "asset-ranking.md":
        return (html.replace("<p>{{ asset-ranking }}</p>", ranking(snapshot))
                .replace("<p>{{ asset-ranking-sources }}</p>", ranking_sources(snapshot)))
    return html
