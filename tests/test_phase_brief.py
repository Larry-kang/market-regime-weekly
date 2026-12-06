from types import SimpleNamespace
from unittest import TestCase

from scripts.report_layout import phase_brief, weekly_phases


class PhaseBriefTests(TestCase):
    class Files(list):
        def get_file_from_path(self, src):
            return next((f for f in self if f.src_uri == src), None)

    def report(self, day, data):
        text = (
            "## 比較表\n| 標的 | 週期階段 | 風險重點 |\n|---|---|---|\n"
            "| QQQ | 過熱 | <風險> |\n\n"
            "## 階段映射\n| 標的 | 階段 |\n|---|---|\n"
            + "".join(f"| {label} | {stage} |\n" for label, stage in data.items())
            + "\n## 後續\n| VIX | 過熱 |\n"
        )
        return SimpleNamespace(src_uri=f"weekly/{day}.md", url=f"weekly/{day}/", content_string=text)

    def test_uses_latest_two_published_reports_only_and_excludes_missing_stages(self):
        previous = self.report("2026-11-23", {"QQQ":"復蘇", "BTC":"過渡", "VIX":"過熱"})
        current = self.report("2026-11-30", {"QQQ":"過熱", "BTC":"過渡"})
        stale = self.report("2026-11-16", {"BTC":"過熱", "QQQ":"熊底"})
        page = SimpleNamespace(url="")
        result = phase_brief(page, self.Files([previous, stale, current]))
        self.assertIn("weekly/2026-11-23/", result)
        self.assertIn("weekly/2026-11-30/", result)
        self.assertNotIn("2026-11-16", result)
        self.assertEqual(result.count("<details>"), 1)
        self.assertIn("<strong>QQQ</strong>", result)
        self.assertIn("phase-recovery", result)
        self.assertIn("phase-hot", result)
        self.assertIn("&lt;風險&gt;", result)
        self.assertIn("6 個標的缺少", result)
        self.assertNotIn("<strong>VIX</strong>", result)

    def test_unchanged_is_distinct_from_no_shared_evidence(self):
        page = SimpleNamespace(url="")
        previous = self.report("2026-11-23", {"BTC":"過渡"})
        same = self.report("2026-11-30", {"BTC":"過渡"})
        missing = self.report("2026-11-30", {"QQQ":"未知"})
        self.assertIn("1 個可比較標的的階段沒有改變", phase_brief(page, self.Files([same, previous])))
        self.assertIn("缺少可互相比對", phase_brief(page, self.Files([missing, previous])))
        self.assertIn("還沒有兩份週報", phase_brief(page, self.Files([previous])))

    def test_parse_does_not_use_comparison_rows_or_duplicate_stage(self):
        published = self.report("2026-11-30", {"BTC":"過渡"}).content_string
        self.assertEqual(weekly_phases(published), {"BTC":"過渡"})
        published = published.replace("| BTC | 過渡 |\n", "| BTC | 過渡 |\n| BTC | 牛初 |\n")
        self.assertEqual(weekly_phases(published), {})
