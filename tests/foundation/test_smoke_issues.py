# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""SMOKE-DONE-LIVE-1: a smoke repair item closes only when the live check passed, never on a grep of the check's own source."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class DoneCheckReadsLiveResult(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "scripts").mkdir()
        shutil.copy(ROOT / "scripts/smoke_issues.py", self.d / "scripts/smoke_issues.py")
        (self.d / "ops").mkdir()

    def tearDown(self):
        shutil.rmtree(self.d)

    def passed(self, cid):
        return subprocess.run([sys.executable, "scripts/smoke_issues.py", "--passed", cid], cwd=self.d, capture_output=True).returncode == 0

    def test_red_or_unmeasured_check_does_not_pass(self):
        self.assertFalse(self.passed("buffer-registration"))
        (self.d / "ops/smoke-results.json").write_text(json.dumps({"results": {"buffer-registration": "FAIL"}}))
        self.assertFalse(self.passed("buffer-registration"))

    def test_green_check_passes(self):
        (self.d / "ops/smoke-results.json").write_text(json.dumps({"results": {"buffer-registration": "PASS"}}))
        self.assertTrue(self.passed("buffer-registration"))

    def test_filed_item_uses_the_live_done_check(self):
        src = (ROOT / "scripts/smoke_issues.py").read_text(encoding="utf-8")
        self.assertIn("**Done check:** cmd:python3 scripts/smoke_issues.py --passed", src)
        self.assertNotIn("**Done check:** grep:", src)


if __name__ == "__main__":
    unittest.main()
