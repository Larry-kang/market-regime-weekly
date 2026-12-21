from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNIVERSE_DIR = ROOT / "data" / "universe"

# Load order keeps core anchors first and allows Phase 2+ registries
# (e.g. sp500.json, nasdaq100.json) to plug in cleanly without giant Python dicts.
REGISTRY_FILES = (
    "core.json",
    "metals.json",
    "crypto_top20.json",
    "tw_top100.json",
    "dca_expansion.json",
    "us_sp500_ndx.json",
    "global_etfs.json",
)


def _read_registry(filename: str) -> list[dict]:
    path = UNIVERSE_DIR / filename
    if not path.is_file():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    assets = payload.get("assets", []) if isinstance(payload, dict) else payload
    return [dict(item) for item in assets]


def load_universe_registry() -> list[dict]:
    """Load and merge all structured universe registry files deterministically."""
    merged: list[dict] = []
    seen_keys: set[str] = set()
    seen_symbols: set[str] = set()

    ordered_files = list(REGISTRY_FILES)
    if UNIVERSE_DIR.is_dir():
        for extra in sorted(p.name for p in UNIVERSE_DIR.glob("*.json")):
            if extra not in ordered_files:
                ordered_files.append(extra)

    for filename in ordered_files:
        for spec in _read_registry(filename):
            key = spec["key"]
            symbol = spec["symbol"]
            if key in seen_keys:
                raise ValueError(f"Duplicate universe key in {filename}: {key}")
            if symbol in seen_symbols:
                raise ValueError(f"Duplicate universe symbol in {filename}: {symbol}")
            seen_keys.add(key)
            seen_symbols.add(symbol)
            merged.append(spec)
    return merged


def metals_registry() -> list[dict]:
    return _read_registry("metals.json")


def crypto_top20_registry() -> list[dict]:
    return _read_registry("crypto_top20.json")


def tw_top100_registry() -> list[dict]:
    return _read_registry("tw_top100.json")


def us_sp500_ndx_registry() -> list[dict]:
    return _read_registry("us_sp500_ndx.json")


def global_etfs_registry() -> list[dict]:
    return _read_registry("global_etfs.json")


# Shared end-of-day market-data universe.
#
# Keep this broader than the public report universe. Consumers should use the
# stable `key` values and never depend on Yahoo Finance symbols directly.
DATA_ASSETS: list[dict] = load_universe_registry()

COLLECTION_GROUPS = ("us", "tw", "crypto")


def collection_group(spec: dict) -> str:
    """One scheduled refresh per market; US slot also refreshes context series."""
    symbol = spec["symbol"]
    if spec.get("category") == "crypto":
        return "crypto"
    if symbol == "^TWII" or symbol.endswith((".TW", ".TWO")):
        return "tw"
    return "us"


# Generic relationships useful across reports. These are descriptive market
# statistics only; strategy authorization remains in downstream projects.
RELATIONSHIPS = [
    {"key": "mstr_vs_ibit", "left": "mstr", "right": "ibit", "note": "US-session BTC equity beta proxy"},
    {"key": "mstr_vs_btc", "left": "mstr", "right": "btc", "note": "Calendar-date comparison; BTC trades 24/7"},
    {"key": "bitu_vs_ibit", "left": "bitu", "right": "ibit", "note": "Daily leveraged BTC ETF versus spot ETF proxy"},
    {"key": "bitx_vs_ibit", "left": "bitx", "right": "ibit", "note": "Daily leveraged BTC ETF versus spot ETF proxy"},
    {"key": "tw00670l_vs_tw00662", "left": "tw00670l", "right": "tw00662", "note": "Taiwan-listed leveraged Nasdaq ETF versus 1x Nasdaq ETF"},
    {"key": "tw00685l_vs_tw0050", "left": "tw00685l", "right": "tw0050", "note": "Taiwan-listed leveraged market ETF versus broad-market ETF"},
]


def asset_by_key(key: str) -> dict:
    for asset in DATA_ASSETS:
        if asset["key"] == key:
            return asset
    raise KeyError(key)
