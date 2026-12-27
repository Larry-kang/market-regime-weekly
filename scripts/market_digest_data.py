"""Static report digest validation and presentation; no network or secrets."""
from __future__ import annotations

from datetime import date
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re


GROUPS = {"daily": "日報", "weekly": "週報"}
_RESPONSE_KEYS = {"date", "path", "summary3", "glossary"}
_MAX_JSON_BYTES = 32_768
# Conservative tripwires, not a substitute for the real-output editorial review.
_UNSAFE = re.compile(
    r"買入|買進|賣出|加碼|減碼|續投|分批|逢低|布局|佈局|追價|建議.{0,12}(買|賣|持有|配置)|"
    r"預測|將.{0,5}(上漲|下跌)|"
    r"市场|风险|收盘|数据|报酬|报告|价格|趋势|资产|投资|预测|涨跌|收益率|指数|波动|利率将|压力"
)
_NUMBERS = re.compile(r"(?<![0-9.])[-+−]?\d[\d,]*(?:\.\d+)?%?")


def validate_identity(group: str, day: str) -> None:
    if group not in GROUPS or date.fromisoformat(day).isoformat() != day:
        raise ValueError("invalid report identity")


def contract_path(group: str, day: str) -> str:
    validate_identity(group, day)
    # The API requires /reports/. This is a logical report identity, not
    # the public MkDocs URL (which is /daily/DATE/ or /weekly/DATE/).
    return f"/reports/{group}/{day}/"


def sidecar_path(docs: Path, group: str, day: str) -> Path:
    validate_identity(group, day)
    return docs / "data" / "ai-digest" / group / f"{day}.json"


def read_report(docs: Path, group: str, day: str) -> str:
    validate_identity(group, day)
    report = docs / group / f"{day}.md"
    if report.resolve() != docs.resolve() / group / f"{day}.md":
        raise ValueError("unexpected report location")
    return report.read_text(encoding="utf-8")


def source_hash(markdown: str) -> str:
    return sha256(markdown.encode("utf-8")).hexdigest()


def _numeric_tokens(text: str) -> set[str]:
    return {token.replace(",", "").replace("−", "-").removeprefix("+")
            for token in _NUMBERS.findall(text)}


def validate_response(value: object, group: str, day: str, markdown: str) -> dict:
    expected_path = contract_path(group, day)
    if not isinstance(value, dict) or set(value) != _RESPONSE_KEYS:
        raise ValueError("unexpected response shape")
    if value["date"] != day or value["path"] != expected_path:
        raise ValueError("report identity mismatch")
    summaries, glossary = value["summary3"], value["glossary"]
    if not isinstance(summaries, list) or len(summaries) != 3:
        raise ValueError("expected three summary points")
    if not isinstance(glossary, list) or len(glossary) > 3:
        raise ValueError("unexpected glossary length")
    numbers = _numeric_tokens(markdown)

    def check_text(text: object, max_length: int) -> None:
        if not isinstance(text, str) or not text.strip() or len(text.encode("utf-16-le")) // 2 > max_length:
            raise ValueError("invalid response text")
        if _UNSAFE.search(text) or not _numeric_tokens(text) <= numbers:
            raise ValueError("response requires editorial review")

    for point in summaries:
        check_text(point, 200)
    for item in glossary:
        if not isinstance(item, dict) or set(item) != {"term", "plain"}:
            raise ValueError("unexpected glossary entry")
        check_text(item["term"], 40)
        check_text(item["plain"], 160)
    return value


def load_matching_digest(docs: Path, group: str, day: str, markdown: str) -> dict | None:
    try:
        path = sidecar_path(docs, group, day)
        if path.resolve() != docs.resolve() / "data" / "ai-digest" / group / f"{day}.json":
            return None
        if path.stat().st_size > _MAX_JSON_BYTES:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("source_sha256") != source_hash(markdown):
            return None
        payload = {key: val for key, val in data.items() if key != "source_sha256"}
        return validate_response(payload, group, day, markdown)
    except (OSError, ValueError, TypeError):
        return None


def render_digest(docs: Path, group: str, day: str) -> str:
    """Build-only render. Missing, malformed or stale sidecars leave no markup."""
    try:
        if not sidecar_path(docs, group, day).is_file():
            return ""
        markdown = read_report(docs, group, day)
    except (OSError, ValueError):
        return ""
    payload = load_matching_digest(docs, group, day, markdown)
    if payload is None:
        return ""
    points = "".join(f"<li>{escape(point)}</li>" for point in payload["summary3"])
    # Native details/summary adds keyboard interaction without JS or new assets.
    glossary = ""
    if payload["glossary"]:
        terms = "".join(
            f'<dt>{escape(item["term"])}</dt><dd>{escape(item["plain"])}</dd>'
            for item in payload["glossary"]
        )
        glossary = f"<details><summary>白話術語卡</summary><dl>{terms}</dl></details>"
    return (
        '<section class="market-ai-digest" aria-labelledby="market-ai-digest-title">'
        '<h2 id="market-ai-digest-title">30 秒重點</h2>'
        '<p>AI 輔助摘要，以原文為準。</p>'
        f"<ul>{points}</ul>{glossary}</section>"
    )
