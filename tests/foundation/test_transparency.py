# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

class LiveCount(unittest.TestCase):
    def test_probe_fails_when_live_shows_zero_but_github_merged(self):
        from datetime import datetime, timezone
        from foundation import transparency as t
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rest = [{"mergedAt": now}]
        self.assertEqual(t.probe_merged(live={"throughput": {"merged": {"total": 0}}}, rest=rest), 1)
        self.assertEqual(t.probe_merged(live={"throughput": {"merged": {"total": 5}}}, rest=rest), 0)


class LiveDeadline(unittest.TestCase):
    """LIVE-DEADLINE-1: one slow source cannot stop the snapshot from being built and published."""

    def test_a_source_that_never_answers_is_published_as_unmeasured_and_the_rest_are_kept(self):
        import threading, time
        from foundation import transparency as t
        never = threading.Event()
        t0 = time.monotonic()
        got, late = t.gather({
            "fast": (lambda: 7, lambda why: None),
            "hung": (lambda: never.wait(30), lambda why: {"status": "unmeasured", "why": why}),
            "broken": (lambda: 1 / 0, lambda why: {"error": why}),
        }, budget=0.3)
        never.set()
        self.assertLess(time.monotonic() - t0, 5, "the wait is the budget, not the slowest source")
        self.assertEqual(got["fast"], 7)
        self.assertEqual(got["hung"]["status"], "unmeasured")
        self.assertIn("0.3 s", got["hung"]["why"])
        self.assertIn("division by zero", got["broken"]["error"])
        self.assertEqual(sorted(late), ["broken", "hung"])

    def test_sources_run_side_by_side(self):
        import time
        from foundation import transparency as t
        t0 = time.monotonic()
        got, late = t.gather({n: ((lambda: time.sleep(0.4) or "ok"), (lambda why: why)) for n in "abcdef"}, budget=5)
        self.assertEqual(late, {})
        self.assertEqual(set(got.values()), {"ok"})
        self.assertLess(time.monotonic() - t0, 1.6, "six 0.4 s sources finish in about 0.4 s, not 2.4 s")

    def test_the_snapshot_is_built_when_the_slowest_source_hangs(self):
        import threading, time
        from unittest import mock
        from foundation import transparency as t
        never = threading.Event()
        with mock.patch.object(t, "throughput", lambda root, use_gh=True: never.wait(30)):
            t0 = time.monotonic()
            snap = t.snapshot(t.REPO, use_gh=False, budget=6)
        never.set()
        self.assertLess(time.monotonic() - t0, 15)
        self.assertEqual(snap["schema"], "ultrastable-transparency/v1")
        self.assertIn("LIVE-DEADLINE-1", snap["throughput"]["error"])
        self.assertIsNone(snap["scoreboard"]["prs_merged_total"])
        self.assertTrue(snap["managers"], "the sources that answered are published")


if __name__ == "__main__":
    unittest.main()
