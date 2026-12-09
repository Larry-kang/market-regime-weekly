import shutil
import subprocess
import unittest

from theme_helpers import ROOT


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ThemeGlueNodeTests(unittest.TestCase):
    def test_theme_glue_tests_pass(self):
        result = subprocess.run(["node", "--test", "--test-reporter=tap", "tests/theme_glue.test.mjs"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
