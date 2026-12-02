"""CLOCKWORK-1: a clock's status is measured from its beats; chaining is bounded and backs off; the declaration is complete."""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from foundation import clock as C  # noqa: E402


class Clock(unittest.TestCase):
    def test_declaration_is_complete(self):
        self.assertEqual(C.check(), [])

    def test_status_thresholds(self):
        self.assertEqual(C.status(100, 600), "ticking")
        self.assertEqual(C.status(900, 600), "ticking")
        self.assertEqual(C.status(901, 600), "late")
        self.assertEqual(C.status(1801, 600), "stopped")
        self.assertEqual(C.status(None, 600), "stopped")
        self.assertEqual(C.status(99999, 600, idle=True), "idle")

    def test_jitter_and_measure(self):
        beats = [0, 600, 1200, 1805, 2400]
        self.assertEqual(C.jitter(beats, 600), 2.5)
        m = C.measure(beats, 600, now=2500)
        self.assertEqual(m["status"], "ticking"); self.assertEqual(m["beats_24h"], 5)
        self.assertIsNone(C.measure(beats, 600, now=2500, periodic=False)["median_jitter_s"])
        self.assertEqual(C.measure([], 600, now=1)["status"], "stopped")

    def test_chain_is_bounded_and_backs_off(self):
        self.assertEqual(C.should_chain(1, 4, 5, ["success"], 3), (True, "5 takeable item(s), 1 of 4 runs used today"))
        self.assertFalse(C.should_chain(4, 4, 5, [], 3)[0])          # daily cap, last attempt just now
        self.assertTrue(C.should_chain(90, 48, 5, [], 3, since_last_s=3700)[0])   # CAP-THROTTLE-1: past the cap, one an hour
        self.assertFalse(C.should_chain(90, 48, 5, [], 3, since_last_s=600)[0])
        self.assertFalse(C.should_chain(0, 4, 0, [], 3)[0])          # nothing to do
        self.assertFalse(C.should_chain(0, 4, -1, [], 3)[0])         # queue unreadable
        self.assertFalse(C.should_chain(1, 4, 5, ["failure"] * 3, 3)[0])   # three failures in a row
        self.assertTrue(C.should_chain(1, 4, 5, ["failure", "failure", "success"], 3)[0])
        self.assertFalse(C.should_chain(0, 4, 5, [], 3, budget_ok=False)[0])

    def test_an_older_unfinished_run_holds_the_spark(self):  # SPARK-BUSY-1
        rows = [{"databaseId": 3, "status": "in_progress", "createdAt": "2026-11-19T10:10:00Z"},
                {"databaseId": 2, "status": "queued", "createdAt": "2026-11-19T10:05:00Z"},
                {"databaseId": 1, "status": "completed", "createdAt": "2026-11-19T10:00:00Z"},
                {"databaseId": 0, "status": "queued", "createdAt": "2026-11-19T08:00:00Z"}]  # wedged two hours: not busy
        self.assertEqual([r["databaseId"] for r in C.older_unfinished(rows, "3")], [2])
        self.assertEqual(C.older_unfinished(rows, "2"), [])  # the oldest live run goes ahead, so two sparks never both stand down
        now = C._ts("2026-11-19T10:20:00Z")
        self.assertEqual([r["databaseId"] for r in C.older_unfinished(rows, None, now)], [3, 2])

    def test_cap_counts_attempts_not_wakeups(self):
        now = C._ts("2026-11-13T12:00:00Z")
        rows = [{"at": "2026-11-13T08:40:59Z", "host": "github-actions:workflow_run", "issue": "Q-1", "result": "pr-opened"},
                {"at": "2026-11-13T09:00:00Z", "host": "github-actions:workflow_run", "issue": "Q-2", "result": "failed"},
                {"at": "2026-11-13T09:10:00Z", "host": "github-actions:workflow_run", "result": "idle"},            # a wake-up with nothing to take
                {"at": "2026-11-13T09:20:00Z", "host": "claude-session", "issue": 34, "result": "verified-no-change"},  # another host's work
                {"at": "2026-11-11T09:00:00Z", "host": "github-actions:schedule", "issue": "Q-0", "result": "failed"},  # older than a day
                {"at": "not a time", "host": "github-actions:schedule", "issue": "Q-9", "result": "failed"}]
        self.assertEqual(C.attempts_last_24h(rows, now), 2)
        self.assertTrue(C.should_chain(C.attempts_last_24h(rows, now), 4, 5, ["success"] * 20, 3)[0])  # 20 gated wake-ups no longer fill the cap

    def test_dead_transport_does_not_fill_the_cap(self):  # CAP-THROTTLE-1
        now = C._ts("2026-12-02T05:00:00Z")
        dead = {"at": "2026-12-02T04:00:00Z", "host": "github-actions:x", "issue": "Q-1", "result": "failed",
                "detail": "RuntimeError: every code agent rung failed: workers-ai-glm: HTTPError: HTTP Error 502: Bad Gateway"}
        real = {**dead, "detail": "ValueError: the FIND text is not in the file", "at": "2026-12-02T04:30:00Z"}
        self.assertEqual(C.attempts_last_24h([dead, real], now), 1)
        self.assertEqual(C.last_attempt_age_s([dead, real], now), 1800)
        self.assertEqual(C.last_attempt_age_s([], now), float("inf"))

    def test_wake_ups_are_counted_per_hour_whatever_they_did(self):
        from datetime import datetime, timezone
        now = datetime(2026, 11, 20, 13, 0, tzinfo=timezone.utc).timestamp()
        rows = [{"createdAt": f"2026-11-20T12:{m:02d}:00Z", "status": "completed"} for m in range(10, 30)] + [{"createdAt": "2026-11-20T09:00:00Z"}]
        self.assertEqual(C.wakes_last_hour(rows, now), 20)   # SPARK-IDLE-1: gated wake-ups make no attempt, so they are bounded here
        self.assertEqual(C.load()["chain"]["max_wakes_per_hour"], 8)

    def test_d1_window_covers_a_full_day_of_beats(self):
        import unittest.mock as m
        seen = {}
        def fake(path, body, token, acct):
            seen["sql"] = body["sql"]; return {"result": [{"results": []}]}
        c = C.load()["clocks"][0]
        with m.patch.object(C, "_cf", fake):
            C.d1_beats(c, "t", "a")
        self.assertIn("LIMIT 156", seen["sql"])   # 144 beats a day plus a margin, not a truncated 60

    def test_executor_workflow_runs_the_chain_step(self):
        t = (C.REPO / ".github/workflows/executor.yml").read_text(encoding="utf-8")
        self.assertIn("foundation clock --chain --apply", t)
        self.assertIn("github.token", t)

    def test_a_spark_follows_only_a_run_that_succeeded(self):  # SPARK-REAL-RUN-1: 83 sparks in 90 minutes followed lane runs that had done nothing
        import yaml
        w = yaml.safe_load((C.REPO / ".github/workflows/executor.yml").read_text(encoding="utf-8"))
        cond = w["jobs"]["spark"]["if"]
        self.assertIn("github.event.workflow_run.conclusion == 'success'", cond)
        self.assertIn("github.event_name != 'workflow_run'", cond)  # a dispatch or the daily clock still sparks
        self.assertIn("vars.HALT != '1'", cond)


class PublicMinutes(unittest.TestCase):
    def test_public_repo_lifts_the_cap(self):
        from foundation import clock as c
        cfg = {"max_runs_per_day": 4, "max_runs_per_day_public": 48}
        self.assertEqual(c.daily_cap(cfg, private=False), (48, "public"))
        self.assertEqual(c.daily_cap(cfg, private=True), (4, "private"))
        self.assertEqual(c.daily_cap({"max_runs_per_day": 4}, private=False)[0], 4)

class OneCall(unittest.TestCase):
    def test_clock_one_call_1_a_workflow_with_a_file_here_is_read_in_one_api_call(self):
        """24 workflow clocks at two calls or more each spent 102 API calls in one heal pass (executor run 46801968016)."""
        from unittest import mock
        calls = []
        def run(cmd, **k):
            calls.append(cmd)
            return mock.Mock(returncode=0, stdout='[{"createdAt":"2026-12-02T03:00:00Z","event":"schedule"},{"createdAt":"2026-12-02T02:00:00Z","event":"push"}]')
        beats = C.gh_run_beats("executor", C.REPO, ["schedule"], run)
        self.assertEqual(len(beats), 1)
        self.assertEqual(calls[0][:2], ["gh", "api"]); self.assertIn("actions/workflows/executor.yml/runs?per_page=60", calls[0][2])
        C.gh_run_beats("no-such-workflow-file", C.REPO, None, run)
        self.assertEqual(calls[1][:3], ["gh", "run", "list"])
        self.assertEqual(C.gh_run_beats("executor", C.REPO, None, lambda cmd, **k: mock.Mock(returncode=1, stdout='{"message":"API rate limit exceeded"}')), [])


if __name__ == "__main__":
    unittest.main()
