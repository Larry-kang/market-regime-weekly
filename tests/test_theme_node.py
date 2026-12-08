import os
import shutil
import subprocess
import unittest

from theme_helpers import ROOT, built_site


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ThemeNodeTests(unittest.TestCase):
    def test_theme_core_and_inline_script_tests_pass(self):
        env = {**os.environ, "MRW_THEME_SITE": str(built_site())}
        result = subprocess.run(["node", "--test", "--test-reporter=tap", "tests/theme.test.mjs"],
                                cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("# skipped 0", result.stdout, "inline-script tests must run, not skip")
