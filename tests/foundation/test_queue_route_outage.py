# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""ROUTE-OUTAGE-1: a run that failed because no code-agent route answered does not park the item."""
import json, sys, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from foundation import queue as qmod  # noqa: E402

OUTAGE = "RuntimeError: checks failed after 3 attempts: every code agent rung failed: workers-ai-glm: HTTPError: HTTP Error 502: Bad Gateway"


def row(issue, result, detail="", n=0):
    return {"at": f"2026-11-29T10:{n:02d}:00Z", "issue": issue, "result": result, "detail": detail}


class RouteOutage(unittest.TestCase):
    def counts(self, rows):
        with mock.patch.object(qmod, "executor_rows", return_value=rows):
            return qmod.fail_counts(ROOT)

    def test_outage_rows_do_not_count(self):
        self.assertEqual(self.counts([row("Q-A", "failed", OUTAGE, n) for n in range(5)]).get("Q-A", 0), 0)

    def test_real_failures_still_park(self):
        self.assertEqual(self.counts([row("Q-B", "failed", "the checks failed: test_x", n) for n in range(3)])["Q-B"], 3)

    def test_outage_neither_counts_nor_resets(self):
        rows = [row("Q-C", "failed", "bad diff", 0), row("Q-C", "failed", OUTAGE, 1), row("Q-C", "failed", "bad diff", 2)]
        self.assertEqual(self.counts(rows)["Q-C"], 2)

    def test_route_outage_detects_attempts_text(self):
        r = {"result": "failed", "detail": "x", "attempts": [[OUTAGE]]}
        self.assertTrue(qmod.route_outage(r))
        self.assertFalse(qmod.route_outage({"result": "pr-opened", "detail": OUTAGE}))
        self.assertFalse(qmod.route_outage({"result": "failed", "detail": "bad diff"}))


if __name__ == "__main__":
    unittest.main()
