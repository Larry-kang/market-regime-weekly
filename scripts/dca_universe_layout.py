"""Keep the DCA choices aligned with the published market-data manifest."""
import json
from html import escape
from pathlib import Path

from runpy import run_path

TW_SPECIAL_CLOSURES = run_path(str(Path(__file__).with_name("performance_calendar.py")))["TW_SPECIAL_CLOSURES"]

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "data" / "universe.json"
HISTORY = ROOT / "data" / "market_history"
GROUPS = ("加密資產", "金屬", "台股個股", "台股 ETF", "美股個股", "美股 ETF／其他")
REFERENCES = {"benchmark", "macro", "fx"}
METAL_FUTURE_SYMBOLS = {"GC=F", "SI=F", "PL=F", "PA=F", "HG=F"}
METAL_ETF_SYMBOLS = {"GLD", "SLV", "PPLT", "PALL", "CPER"}
NAMES_ZH = {
    "NVDA": "輝達 NVIDIA", "TSLA": "特斯拉 Tesla", "TSM": "台積電 ADR", "MSTR": "Strategy",
    "AAPL": "蘋果 Apple", "MSFT": "微軟 Microsoft", "GOOGL": "Alphabet A（Google）", "AMZN": "亞馬遜 Amazon",
    "GC=F": "黃金期貨（參考）", "SI=F": "白銀期貨（參考）",
    "PL=F": "鉑金期貨（參考）", "PA=F": "鈀金期貨（參考）", "HG=F": "銅期貨（參考）",
}


def _is_metal_asset(row):
    symbol = row["symbol"]
    category = row["category"]
    roles = set(row.get("roles", []))
    return (
        symbol in METAL_FUTURE_SYMBOLS
        or symbol in METAL_ETF_SYMBOLS
        or category in {"metal_future", "commodity_etf"}
        or "metals" in roles
        or "metal_future" in roles
    )


def catalog(assets, cache=HISTORY):
    result = []
    for row in assets:
        symbol, category = row["symbol"], row["category"]
        is_metal = _is_metal_asset(row)
        if not is_metal and (category in REFERENCES or category == "intl_equity"):
            continue
        basename = symbol.replace("^", "_").replace("=", "_")
        if not (cache / f"{basename}.csv.gz").is_file():
            continue
        tw = symbol.endswith((".TW", ".TWO"))
        if is_metal:
            group = "金屬"
        elif category == "crypto":
            group = "加密資產"
        elif category == "tw_equity":
            group = "台股個股"
        elif tw:
            group = "台股 ETF"
        elif category == "equity" or symbol == "MSTR":
            group = "美股個股"
        else:
            group = "美股 ETF／其他"
        pretty = symbol.rsplit(".", 1)[0] if tw else row["label"] if category == "crypto" else symbol
        name = row.get("dca_label") or NAMES_ZH.get(symbol, row["label"])
        title = pretty if pretty == name else f"{pretty} · {name}"
        result.append((symbol, title, "TWD" if tw else "USD", group))
    return result


def options(rows, default):
    body = []
    for group in GROUPS:
        items = []
        for symbol, title, currency, kind in rows:
            if kind == group:
                attrs = " selected" if symbol == default else ""
                items.append(f'<option value="{escape(symbol, quote=True)}" data-currency="{currency}"{attrs}>{escape(title)}</option>')
        if items:
            body.append(f'<optgroup label="{group}">{"".join(items)}</optgroup>')
    return "".join(body)


def on_page_content(html, page, config, files):
    if page.file.src_uri != "dca.md":
        return html
    assets = json.loads(MANIFEST.read_text(encoding="utf-8"))["assets"]
    rows = catalog(assets)
    for key, default in (("A", "BTC-USD"), ("B", "QQQ")):
        html = html.replace(f"{{{{ DCA_OPTIONS_{key} }}}}", options(rows, default))
    return html.replace("{{ DCA_REFERENCE_OPTIONS }}", references(assets)).replace("{{ DCA_TW_CLOSURES }}", ",".join(sorted(TW_SPECIAL_CLOSURES)))


def references(assets):
    names = {"taiex": "台灣加權指數", "sp500": "S&P 500 指數", "nasdaq100": "Nasdaq-100 指數",
             "gold": "黃金期貨", "silver": "白銀期貨", "us10y": "美國 10 年期殖利率",
             "usd_twd": "美元／台幣", "dxy": "美元指數 DXY", "vix": "VIX 波動率"}
    return "".join(f'<option value="{escape(row["symbol"], quote=True)}">{escape(names.get(row["key"], row["label"]))}</option>'
                   for row in assets if row["category"] in REFERENCES)


def on_files(files, config):
    import re

    from mkdocs.structure.files import File

    for path in sorted(HISTORY.glob("*.csv.gz")):
        if re.fullmatch(r"[A-Za-z0-9_.-]+\.csv\.gz", path.name):
            files.append(File.generated(config, f"assets/dca-history/{path.name}", content=path.read_bytes()))
    return files
