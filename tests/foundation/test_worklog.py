# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
import datetime as dt, json, unittest
from foundation import worklog as w


class Fake:
    def __init__(self, issues): self.issues, self.calls = issues, []
    def __call__(self, *a, inp=None):
        self.calls.append((a, inp))
        if a[0] == "api" and "--paginate" in a:
            return 0, "\n".join(json.dumps(i) for i in self.issues)
        return 0, json.dumps({"html_url": "https://github.com/x/y/issues/9"})


class WorkRecord(unittest.TestCase):
    def test_roundtrip(self):
        r = w.new_record("g", "s1", "d", "n")
        self.assertEqual(w.parse(w.render(r)), r)

    def test_reap_redispatches_silent(self):
        old = w.new_record("g", "s1", "d", "n", now=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc))
        fresh = w.new_record("h", "s2", "d")
        gh = Fake([{"number": 1, "title": "g", "url": "u", "body": w.render(old), "labels": []},
                   {"number": 2, "title": "h", "url": "u", "body": w.render(fresh), "labels": []}])
        self.assertEqual(w.reap(apply=True, hours=6, gh=gh), [1])
        bodies = [json.loads(c[1]) for c in gh.calls if c[1]]
        self.assertEqual(w.parse(bodies[0]["body"])["owner"], "server-lane")
        self.assertEqual(bodies[1]["labels"], ["resume", "queue"])

    def test_worklog_partial_1_a_record_with_no_goal_is_resumed_and_does_not_stop_the_rest(self):
        """Measured 2026-11-30: KeyError 'goal' in render failed 20 of 20 worklog runs in an hour, so no stalled work was resumed."""
        t = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        bare = {k: v for k, v in w.new_record("g", "s1", "d", "n", now=t).items() if k != "goal"}
        whole = w.new_record("h", "s2", "d", "n", now=t)
        body = lambda r: f"{w.BEGIN}\n{json.dumps(r)}\n{w.END}\n"
        self.assertIn("**Goal:** -", w.render(bare))
        self.assertEqual(w.parse(w.render(bare)), bare, "the record is written back as it was; only the shown line says '-'")
        gh = Fake([{"number": 1, "title": "g", "url": "u", "body": body(bare), "labels": []},
                   {"number": 2, "title": "h", "url": "u", "body": body(whole), "labels": []}])
        out = {}
        self.assertEqual(w.reap(apply=True, hours=6, gh=gh, out=out), [1, 2])
        self.assertEqual(out["resumed"], [1, 2])
        self.assertNotIn("errors", out)

        class Refuses(Fake):  # the code host refuses the first write: that record is named, the next is still resumed
            def __call__(self, *a, inp=None):
                if any("issues/1" in str(x) for x in a) and "PATCH" in a:
                    raise RuntimeError("write refused")
                return super().__call__(*a, inp=inp)
        gh2, out2 = Refuses(gh.issues), {}
        w.reap(apply=True, hours=6, gh=gh2, out=out2)
        self.assertEqual(out2["resumed"], [2])
        self.assertIn("#1: RuntimeError: write refused", out2["errors"][0])

    def test_link_plans(self):
        rows = [{"number": 5, "ref": "WR-a"}, {"number": 6, "ref": "", "plan": "P2"}, {"number": 7, "ref": "x"}]
        plans = [{"id": "P1", "status": "active", "tasks": [{"item_id": "WR-a"}]}, {"id": "P2", "status": "done", "tasks": []}]
        out = w.link_plans(rows, plans)
        self.assertEqual([(r["plan"], r["plan_status"]) for r in out], [("P1", "active"), ("P2", "done"), ("", "none")])
        self.assertEqual(w.link_plans([{"number": 1}], None)[0]["plan_status"], "unmeasured")

    def test_check_passes(self):
        self.assertEqual(w.check(), [])


if __name__ == "__main__":
    unittest.main()


class ReapReadsDoneCheck(unittest.TestCase):
    def test_satisfied_by_machine_probe_and_by_merged_prs(self):
        from foundation import worklog as W
        ok, _ = W.satisfied({"done": "file:LICENSE"}, evaluate=lambda repo, i, root: ("pass", "ok"))
        self.assertTrue(ok)
        ok, _ = W.satisfied({"done": "prose only", "prs": ["o/r#3"]}, gh=lambda *a: (0, "2026-11-01T00:00:00Z"))
        self.assertTrue(ok)
        ok, _ = W.satisfied({"done": "prose only", "prs": ["o/r#3"]}, gh=lambda *a: (1, ""))
        self.assertFalse(ok)  # unreadable is never a pass
        self.assertFalse(W.satisfied({"done": "prose only"})[0])

    def test_resume_overdue(self):
        from foundation import worklog as W
        import datetime as dt
        now = dt.datetime(2026, 11, 28, tzinfo=dt.timezone.utc)
        rows = [{"number": 1, "state": "resume", "heartbeat": "2026-11-20T00:00:00Z"}, {"number": 2, "state": "resume", "heartbeat": "2026-11-27T23:00:00Z"}]
        self.assertEqual([r["number"] for r in W.resume_overdue(rows, 24, now)], [1])
