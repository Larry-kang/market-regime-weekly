"""Explicit performance-ranking catalog for equities listings.

Classification is based solely on exact, manually reviewed symbols in this
module.  No asset is classified from a ticker suffix, a manifest category,
or any other inferred pattern, so listings that are not explicitly listed
here (including other share classes and non-Taiwan/US listings of otherwise
tracked companies) are excluded.
"""

import json
from pathlib import Path

__all__ = ["CATALOG", "classify"]


_TW_STOCK_CODES = (
    "2330", "2317", "2454", "2308", "2345", "2382", "2383", "2412",
    "2474", "2881", "2882", "2891", "3711", "5871", "5876", "6285",
)

# Taiwan-listed ETFs.  Bond ETFs use their reviewed ``.TWO`` listing; every
# other Taiwan listing below uses ``.TW``.
_TW_BROAD_ETF_CODES = ("0050", "0051", "006208", "00692")
_TW_FOREIGN_ETF_CODES = ("00662", "00646")
_TW_SECTOR_ETF_CODES = ("0052", "00757", "00909")
_TW_INCOME_ETF_CODES = (
    "0056", "00713", "00878", "00915", "00919", "00929", "00940",
)
_TW_BOND_ETF_CODES = ("00679B", "00687B", "00937B", "00948B")

_TW_DAILY_2X_CODES = ("00631L", "00670L", "00685L")

_US_STOCK_SYMBOLS = (
    "SPCX", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSM",
    "TSLA", "AVGO", "LLY", "BRK-B", "WMT", "JPM", "MU", "V", "AMD",
    "XOM", "JNJ", "MA", "ABBV", "COST", "CSCO", "PLTR", "CVX", "KO",
    "PG", "PANW", "MRK", "HD", "ADBE", "AMAT", "ANET", "ARM", "ASML",
    "CRM", "CRWD", "KLAC", "LRCX", "MRVL", "NFLX", "NOW", "ORCL",
    "SHOP", "SMCI", "SNOW", "MSTR", "NEE", "CAT", "UNH", "BAC", "UNP", "PFE",
)

# TSM and ARM are US-listed depositary receipts.  ASML's US listing is a
# registry share rather than a literal ADR, so it remains a plain stock.
_US_ADR_SYMBOLS = frozenset({"TSM", "ARM", "PDD"})
_US_SECONDARY_SHARE_CLASSES = frozenset({"GOOG", "FOX", "NWS"})

_US_BROAD_ETF_SYMBOLS = ("QQQ", "VTI", "VOO", "SPY", "IVV", "VT", "VUG", "VTV", "VIG")
_US_FOREIGN_ETF_SYMBOLS = ("VXUS", "VEA", "VWO")
_US_BOND_ETF_SYMBOLS = ("BND", "AGG", "TLT", "SGOV")
_US_SECTOR_ETF_SYMBOLS = ("SMH", "MAGS", "MOAT", "SOXX", "XLK", "XLF")
_US_INCOME_ETF_SYMBOLS = (
    "ISPY", "JEPI", "JEPQ", "QQQI", "SPYI", "QYLD", "SCHD", "YMAG",
)
_US_OTHER_ETF_SYMBOLS = ("PFF", "BOXX")

_US_LEVERAGED = (("QLD", 2), ("TQQQ", 3))


def _add(catalog, symbol, market, group, subtype, leverage=None):
    if symbol in catalog:
        raise ValueError(f"duplicate catalog symbol: {symbol}")
    if market == "tw":
        currency = "TWD"
    elif market == "us":
        currency = "USD"
    else:
        raise ValueError(f"unsupported market: {market}")
    if group == "leveraged":
        if leverage not in (2, 3):
            raise ValueError(f"leveraged catalog entry needs leverage 2 or 3: {symbol}")
    elif leverage is not None:
        raise ValueError(f"non-leveraged catalog entry must not carry leverage: {symbol}")
    catalog[symbol] = {
        "market": market,
        "currency": currency,
        "group": group,
        "subtype": subtype,
        "leverage": leverage,
    }


def _build_catalog():
    catalog = {}

    for code in _TW_STOCK_CODES:
        _add(catalog, f"{code}.TW", "tw", "stock", "stock")

    for subtype, codes in (
        ("broad", _TW_BROAD_ETF_CODES),
        ("foreign", _TW_FOREIGN_ETF_CODES),
        ("sector", _TW_SECTOR_ETF_CODES),
        ("income", _TW_INCOME_ETF_CODES),
    ):
        for code in codes:
            _add(catalog, f"{code}.TW", "tw", "etf", subtype)

    for code in _TW_BOND_ETF_CODES:
        _add(catalog, f"{code}.TWO", "tw", "etf", "bonds")

    for code in _TW_DAILY_2X_CODES:
        _add(catalog, f"{code}.TW", "tw", "leveraged", "daily_2x", leverage=2)

    for symbol in _US_STOCK_SYMBOLS:
        subtype = "adr" if symbol in _US_ADR_SYMBOLS else "stock"
        _add(catalog, symbol, "us", "stock", subtype)

    sp_ndx_path = Path(__file__).resolve().parents[1] / "data" / "universe" / "us_sp500_ndx.json"
    if sp_ndx_path.is_file():
        payload = json.loads(sp_ndx_path.read_text(encoding="utf-8"))
        for row in payload.get("assets", []):
            symbol = row.get("symbol")
            if (
                isinstance(symbol, str)
                and symbol not in catalog
                and symbol not in _US_SECONDARY_SHARE_CLASSES
            ):
                subtype = "adr" if symbol in _US_ADR_SYMBOLS else "stock"
                _add(catalog, symbol, "us", "stock", subtype)

    for subtype, symbols in (
        ("broad", _US_BROAD_ETF_SYMBOLS),
        ("foreign", _US_FOREIGN_ETF_SYMBOLS),
        ("bonds", _US_BOND_ETF_SYMBOLS),
        ("sector", _US_SECTOR_ETF_SYMBOLS),
        ("income", _US_INCOME_ETF_SYMBOLS),
        ("other", _US_OTHER_ETF_SYMBOLS),
    ):
        for symbol in symbols:
            _add(catalog, symbol, "us", "etf", subtype)

    for symbol, leverage in _US_LEVERAGED:
        _add(
            catalog,
            symbol,
            "us",
            "leveraged",
            f"daily_{leverage}x",
            leverage=leverage,
        )

    return catalog


CATALOG = _build_catalog()


def classify(manifest_assets):
    """Return catalog entries for whitelisted rows of ``manifest_assets``.

    ``manifest_assets`` is the array of asset rows from
    ``docs/data/universe.json``.  Rows whose exact ``symbol`` is not in the
    explicit catalog are omitted.  Results preserve manifest order and
    contain each symbol at most once (first occurrence wins).
    """
    result = []
    seen = set()
    for row in manifest_assets:
        if not isinstance(row, dict):
            continue
        symbol = row.get("symbol")
        if not isinstance(symbol, str) or symbol in seen:
            continue
        metadata = CATALOG.get(symbol)
        if metadata is None:
            continue
        seen.add(symbol)

        label = row.get("label")
        if not isinstance(label, str) or not label.strip():
            label = symbol

        result.append(
            {
                "symbol": symbol,
                "label": label,
                "market": metadata["market"],
                "currency": metadata["currency"],
                "group": metadata["group"],
                "subtype": metadata["subtype"],
                "leverage": metadata["leverage"],
            }
        )
    return result
