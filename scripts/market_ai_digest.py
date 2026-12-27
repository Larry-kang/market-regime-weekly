"""Optional CI-only generation from the published daily/weekly Markdown."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .market_digest_data import (
    GROUPS,
    contract_path,
    load_matching_digest,
    read_report,
    sidecar_path,
    source_hash,
    validate_response,
)

ENDPOINT = "https://ai.larrykang.com/v1/market/digest"
TIMEOUT_SECONDS = 15
MAX_RESPONSE_BYTES = 32_768
DOCS = Path(__file__).resolve().parents[1] / "docs"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward the private Authorization header to another origin.
        return None


def ask_gateway(payload: dict, token: str) -> dict:
    req = Request(
        ENDPOINT, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "market-regime-weekly-ci/1.0",
        },
        method="POST",
    )
    with build_opener(_NoRedirect).open(req, timeout=TIMEOUT_SECONDS) as response:
        if response.status != 200:
            raise ValueError("unexpected status")
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("response too large")
        return json.loads(raw)


def _warn(reason: str) -> None:
    # Fixed messages only: never print request, token, model text, or error body.
    print(f"::warning::Market AI digest skipped ({reason}). Report publication continues.", file=sys.stderr)


def generate_digest(docs: Path, group: str, day: str, enabled: bool,
                    token: str, request=ask_gateway) -> bool:
    if not enabled:
        _warn("feature disabled")
        return False
    if not token.strip():
        _warn("secret unavailable")
        return False
    try:
        markdown = read_report(docs, group, day)
        # Gateway contract measures JS UTF-16 length; don't truncate a source.
        if not 1 <= len(markdown.encode("utf-16-le")) // 2 <= 12_000:
            _warn("source outside size contract")
            return False
        if load_matching_digest(docs, group, day, markdown) is not None:
            return True
        payload = {
            "date": day, "slug": f"{group}-{day}",
            "title": f"{day} 市場{GROUPS[group]}",
            "path": contract_path(group, day), "markdown": markdown,
        }
        response = validate_response(request(payload, token.strip()), group, day, markdown)
        output = sidecar_path(docs, group, day)
        if output.resolve() != docs.resolve() / "data" / "ai-digest" / group / f"{day}.json":
            raise ValueError("unexpected digest location")
        output.parent.mkdir(parents=True, exist_ok=True)
        data = {**response, "source_sha256": source_hash(markdown)}
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                            dir=output.parent, delete=False) as writer:
                tmp = Path(writer.name)
                json.dump(data, writer, ensure_ascii=False, indent=2)
                writer.write("\n")
            tmp.replace(output)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        print(f"Generated static AI digest for {group} {day}")
        return True
    except Exception:
        _warn("gateway, source, or response validation unavailable")
        return False


def main(argv=None, environ=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=GROUPS)
    parser.add_argument("date")
    parser.add_argument("--docs-dir", type=Path, default=DOCS)
    args = parser.parse_args(argv)
    env = os.environ if environ is None else environ
    generate_digest(args.docs_dir, args.group, args.date,
                    env.get("MARKET_AI_DIGEST_ENABLED", "").strip().lower() == "true",
                    env.get("MARKET_CI_TOKEN", ""))
    return 0  # This feature never blocks a valid report's publication.


if __name__ == "__main__":
    raise SystemExit(main())
