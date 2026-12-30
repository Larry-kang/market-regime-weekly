import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class SearchExcerptsNodeTests(unittest.TestCase):
    def test_search_excerpts_tests_pass(self):
        result = subprocess.run(["node", "--test", "--test-reporter=tap", "tests/search-excerpts.test.mjs"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("# skipped 0", result.stdout)
