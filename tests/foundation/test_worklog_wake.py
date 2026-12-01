# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""WORKLOG-WAKE-1: the worklog reap is woken only by a lane run that did its pass, and a newer wake never kills a running reap."""
import pathlib
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]


class WorklogWake(unittest.TestCase):
    def setUp(self):
        self.wf = yaml.safe_load((ROOT / ".github/workflows/worklog.yml").read_text(encoding="utf-8"))

    def test_only_a_lane_run_that_passed_wakes_the_reap(self):
        cond = self.wf["jobs"]["reap"]["if"]
        self.assertIn("github.event_name != 'workflow_run' || github.event.workflow_run.conclusion == 'success'", cond)
        self.assertIn("vars.HALT != '1'", cond)

    def test_a_newer_wake_does_not_cancel_a_running_reap(self):
        self.assertIs(self.wf["concurrency"]["cancel-in-progress"], False)


if __name__ == "__main__":
    unittest.main()
