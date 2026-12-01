# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""OUTCOMEWATCH-1: managers judge live outcomes. A flat series is stalled, a moving one is not, a frozen or unreachable feed is a failure, escalation stays in the system."""
import json, sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from foundation import outcomewatch as O  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _repo import scratch  # noqa: E402

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
REG = {"defaults": {"stall_days": 3, "escalate_after_days": 2, "max_feed_age_hours": 36},
       "tenants": [{"id": "ps", "url": "https://x.test", "owner": "program-manager", "repo": "o/r"}]}


def feed(sols, seeking, at=None):
    return lambda url: {"tenant": "ps", "at": (at or T0).strftime("%Y-%m-%dT%H:%M:%SZ"), "metrics": [
        {"id": "solutions", "value": sols, "direction": "up"}, {"id": "seeking", "value": seeking, "direction": "down", "goal": 0}]}


def history(days, sols, seeking):
    rows = []
    for d in range(days, -1, -1):
        now = T0 - timedelta(days=d)
        rows += O.read(None, REG, now, feed(sols(d), seeking(d), now))
    return rows


class T(unittest.TestCase):
    def test_flat_series_is_stalled(self):
        j = O.judge(history(5, lambda d: 26, lambda d: 811), "ps", "solutions", T0, 3)
        self.assertEqual(j["verdict"], "stalled")

    def test_moving_series(self):
        j = O.judge(history(5, lambda d: 26 + (5 - d), lambda d: 811 - 3 * (5 - d)), "ps", "solutions", T0, 3)
        self.assertEqual(j["verdict"], "moving")
        self.assertEqual(O.judge(history(5, lambda d: 26, lambda d: 811 - 3 * (5 - d)), "ps", "seeking", T0, 3)["verdict"], "moving")

    def test_regressing_and_down_direction(self):
        self.assertEqual(O.judge(history(5, lambda d: 30 - (5 - d), lambda d: 5), "ps", "solutions", T0, 3)["verdict"], "regressing")
        self.assertEqual(O.judge(history(5, lambda d: 1, lambda d: 5 + (5 - d)), "ps", "seeking", T0, 3)["verdict"], "regressing")

    def test_young_series_is_warming_never_stalled(self):
        self.assertEqual(O.judge(history(1, lambda d: 26, lambda d: 811), "ps", "solutions", T0, 3)["verdict"], "warming")

    def test_goal_met(self):
        self.assertEqual(O.judge(history(5, lambda d: 26, lambda d: 0), "ps", "seeking", T0, 3)["verdict"], "met")

    def test_unreachable_and_frozen_feeds_fail(self):
        def boom(url): raise OSError("down")
        r = O.read(None, REG, T0, boom)
        self.assertEqual(O.judge(r, "ps", "*", T0, 3)["verdict"], "unreadable")
        r = O.read(None, REG, T0, feed(1, 1, T0 - timedelta(days=5)))
        self.assertIn("frozen", r[0]["error"])

    def test_run_files_item_escalates_and_allocates(self):
        root = scratch()
        (root / "doctrine").mkdir(exist_ok=True); (root / "doctrine/outcomes.json").write_text(json.dumps(REG))
        for d in range(6, -1, -1):
            O.run(root, apply=True, now=T0 - timedelta(days=d), fetcher=feed(26, 811, T0 - timedelta(days=d)))
        iid = O.item_id("ps", "solutions")
        item = json.loads((root / "docs/issues" / (iid + ".json")).read_text())
        self.assertIn("outcomewatch --probe ps solutions", item["body"])
        self.assertIn("p0", item["labels"])  # level 1 escalation relabelled it inside the system
        self.assertTrue((root / "docs/issues" / (iid + "-ROOT.json")).exists())  # level 2 filed the doer repair
        self.assertTrue(O.signal(root))
        pf = json.loads((root / O.PORTFOLIO).read_text())
        self.assertEqual(pf["tenants"]["ps"]["failing"], 2)

    def test_probe_closes_only_on_observed_movement(self):
        root = scratch()
        (root / "doctrine").mkdir(exist_ok=True); (root / "doctrine/outcomes.json").write_text(json.dumps(REG))
        for d in range(6, 0, -1):
            O.run(root, apply=True, now=T0 - timedelta(days=d), fetcher=feed(26, 811, T0 - timedelta(days=d)))
        self.assertFalse(O.probe("ps", "solutions", root, T0, feed(26, 811))[0])
        self.assertTrue(O.probe("ps", "solutions", root, T0, feed(40, 700))[0])

    def test_registry_checks(self):
        self.assertEqual(O.check(ROOT), [])


if __name__ == "__main__":
    unittest.main()
