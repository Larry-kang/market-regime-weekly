from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from scripts.market_ai_digest import generate_digest, main, ask_gateway, ENDPOINT, MAX_RESPONSE_BYTES, _NoRedirect
from scripts.report_layout import on_page_content
from types import SimpleNamespace
from scripts.market_digest_data import render_digest, sidecar_path

DAY = "2026-12-24"
MD = "# 2026-12-24 市場日報\n\nBTC 收盤 44,772.54，7 日報酬 -4.60%。\n"
RESPONSE = {
    "date": DAY,
    "path": f"/reports/daily/{DAY}/",
    "summary3": ["BTC 收盤 44,772.54。", "7 日報酬 -4.60%。", "資料來自本期報告。"],
    "glossary": [{"term": "收盤", "plain": "本期市場資料的收盤數值。"}],
}


class MarketDigestTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.docs = Path(self.tmp.name) / "docs"
        self.report = self.docs / "daily" / f"{DAY}.md"
        self.report.parent.mkdir(parents=True)
        self.report.write_text(MD, encoding="utf-8")
        self.sidecar = sidecar_path(self.docs, "daily", DAY)

    def test_disabled_and_missing_secret_skip_without_network_or_file(self):
        request = Mock()
        for enabled, token in [(False, "test"), (True, ""), (True, "  ")]:
            self.assertFalse(generate_digest(self.docs, "daily", DAY, enabled, token, request))
        request.assert_not_called()
        self.assertFalse(self.sidecar.exists())

    def test_success_writes_static_payload_and_repeat_avoids_request(self):
        request = Mock(return_value=RESPONSE)
        self.assertTrue(generate_digest(self.docs, "daily", DAY, True, "test", request))
        payload, token = request.call_args.args
        self.assertEqual(token, "test")
        self.assertEqual(payload, {
            "date": DAY, "slug": f"daily-{DAY}", "title": f"{DAY} 市場日報",
            "path": f"/reports/daily/{DAY}/", "markdown": MD,
        })
        data = json.loads(self.sidecar.read_text(encoding="utf-8"))
        for key, value in RESPONSE.items():
            self.assertEqual(data[key], value)
        self.assertNotIn("test", self.sidecar.read_text(encoding="utf-8"))
        html = render_digest(self.docs, "daily", DAY)
        self.assertIn("30 秒重點", html)
        self.assertIn("<details>", html)
        self.assertIn("白話術語卡", html)
        self.assertIn("44,772.54", html)
        self.assertTrue(generate_digest(self.docs, "daily", DAY, True, "test", request))
        request.assert_called_once()

    def test_gateway_errors_and_timeout_are_nonblocking(self):
        exceptions = [HTTPError("https://example.invalid", code, "error", None, None)
                      for code in (400, 401, 429, 500, 502, 503)]
        exceptions += [TimeoutError(), URLError("network"), ValueError("malformed response")]
        for error in exceptions:
            with self.subTest(error=type(error).__name__):
                request = Mock(side_effect=error)
                self.assertFalse(generate_digest(self.docs, "daily", DAY, True, "test", request))
                self.assertFalse(self.sidecar.exists())

    def test_invalid_response_date_path_shapes_advice_and_numeric_claims_hidden(self):
        for update in [
            {"date": "2026-12-25"}, {"path": "/reports/weekly/2026-12-24/"},
            {"summary3": ["一", "二"]}, {"summary3": ["一", "二", "三" * 201]},
            {"glossary": [{"term": "甲", "plain": "乙"}] * 4},
            {"summary3": ["BTC收盤999.99。", "二", "三"]},
            {"summary3": ["BTC 收盤 999.99。", "二", "三"]},
            {"summary3": ["建議買入 BTC。", "二", "三"]},
            {"summary3": ["BTC 收盘資料。", "二", "三"]},
        ]:
            with self.subTest(update=update):
                self.assertFalse(generate_digest(self.docs, "daily", DAY, True, "test", Mock(return_value={**RESPONSE, **update})))
                self.assertEqual(render_digest(self.docs, "daily", DAY), "")

    def test_escape_model_output_and_hide_when_report_changed(self):
        response = {**RESPONSE, "summary3": ["<img src=x onerror=alert('x')>", "二", "三"],
                    "glossary": [{"term": "<script>", "plain": "<b>測試</b>"}]}
        self.assertTrue(generate_digest(self.docs, "daily", DAY, True, "test", Mock(return_value=response)))
        html = render_digest(self.docs, "daily", DAY)
        self.assertNotIn("<img", html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;img", html)
        self.assertIn("&lt;script&gt;", html)
        self.report.write_text(MD + "原文已更正。", encoding="utf-8")
        self.assertEqual(render_digest(self.docs, "daily", DAY), "")
        self.assertEqual(render_digest(self.docs, "weekly", DAY), "")

    def test_cli_defaults_off_and_exit_zero(self):
        self.assertEqual(main(["daily", DAY, "--docs-dir", str(self.docs)], environ={}), 0)
        self.assertFalse(self.sidecar.exists())

    def test_http_request_is_server_side_bounded_and_nonredirecting(self):
        response = Mock(status=200)
        response.read.return_value = json.dumps(RESPONSE).encode("utf8")
        opener = Mock()
        opener.open.return_value.__enter__ = Mock(return_value=response)
        opener.open.return_value.__exit__ = Mock(return_value=False)
        with patch("scripts.market_ai_digest.build_opener", return_value=opener) as build:
            self.assertEqual(ask_gateway({"markdown": MD}, "dummy-token"), RESPONSE)
            build.assert_called_once_with(_NoRedirect)
            req = opener.open.call_args.args[0]
            self.assertEqual(req.full_url, ENDPOINT)
            self.assertEqual(req.method, "POST")
            self.assertEqual(req.get_header("Authorization"), "Bearer dummy-token")
            self.assertEqual(json.loads(req.data), {"markdown": MD})
            self.assertEqual(opener.open.call_args.kwargs["timeout"], 15)
            response.read.assert_called_once_with(MAX_RESPONSE_BYTES + 1)
            response.read.return_value = b"x" * (MAX_RESPONSE_BYTES + 1)
            with self.assertRaises(ValueError):
                ask_gateway({"markdown": MD}, "dummy-token")
        self.assertIsNone(_NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.invalid"))

    def test_http_request_sends_custom_user_agent_and_keeps_auth_headers(self):
        response = Mock(status=200)
        response.read.return_value = json.dumps(RESPONSE).encode("utf8")
        opener = Mock()
        opener.open.return_value.__enter__ = Mock(return_value=response)
        opener.open.return_value.__exit__ = Mock(return_value=False)
        with patch("scripts.market_ai_digest.build_opener", return_value=opener):
            self.assertEqual(ask_gateway({"markdown": MD}, "dummy-token"), RESPONSE)
            req = opener.open.call_args.args[0]
            ua = req.get_header("User-agent")
            self.assertIsNotNone(ua)
            self.assertTrue(ua.strip())
            self.assertNotIn("python-urllib", ua.lower())
            self.assertEqual(req.get_header("Content-type"), "application/json")
            self.assertEqual(req.get_header("Authorization"), "Bearer dummy-token")

    def test_real_report_hook_inserts_only_valid_matching_sidecar(self):
        class Files(list):
            def get_file_from_path(self, src):
                return next((item for item in self if item.src_uri == src), None)
        current = SimpleNamespace(src_uri=f"daily/{DAY}.md", url=f"daily/{DAY}/")
        files = Files([current, SimpleNamespace(src_uri="daily/index.md", url="daily/")])
        page = SimpleNamespace(file=current, url=current.url, meta={})
        config = SimpleNamespace(docs_dir=str(self.docs))
        original = "<h1>2026-12-24 report</h1><p>report body</p>"
        self.assertNotIn('market-ai-digest', on_page_content(original, page, config, files))
        self.assertTrue(generate_digest(self.docs, "daily", DAY, True, "fake", Mock(return_value=RESPONSE)))
        result = on_page_content(original, page, config, files)
        self.assertIn('market-ai-digest', result)
        self.assertLess(result.index('market-ai-digest'), result.index('report body'))
        self.assertNotIn(ENDPOINT, result)
        self.assertNotIn("fake", result)
        self.sidecar.write_text("invalid", encoding="utf8")
        self.assertNotIn('market-ai-digest', on_page_content(original, page, config, files))

    def test_actual_report_input_fixtures(self):
        source = Path(__file__).resolve().parents[1] / "docs"
        for group, count in [("daily", 3), ("weekly", 2)]:
            reports = sorted((source/group).glob("2*.md"), reverse=True)[:count]
            self.assertEqual(len(reports), count)
            for report in reports:
                day = report.stem
                target = self.docs/group/report.name
                target.parent.mkdir(exist_ok=True)
                target.write_text(report.read_text(encoding="utf8"), encoding="utf8")
                fixture = {**RESPONSE, "date": day, "path": f"/reports/{group}/{day}/",
                           "summary3": ["市場報告整理。", "資料以原文為準。", "不同標的具有不同市場狀態。"],
                           "glossary": [{"term": "收盤", "plain": "市場停止當日交易時的數值。"}]}
                gateway = Mock(return_value=fixture)
                with self.subTest(group=group, day=day):
                    self.assertTrue(generate_digest(self.docs, group, day, True, "dummy", gateway))
                    self.assertEqual(gateway.call_args.args[0]["markdown"], target.read_text(encoding="utf8"))
                    self.assertIn("market-ai-digest", render_digest(self.docs, group, day))
