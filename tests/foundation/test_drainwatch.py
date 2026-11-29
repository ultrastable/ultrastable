"""DRAIN-FLEET-1 and CHECKS-SESSION-1: fleet counts are exact and unreadable repos are never 0; the session checks route reads every step."""
import json, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _repo  # noqa: E402
from foundation import drainwatch as D, checksrun as C  # noqa: E402


class Drain(unittest.TestCase):
    def test_counts_exclude_prs_from_issues_and_flag_unmeasured(self):
        s = D.summarize({"o/a": {"issues": [{"n": 1}, {"pull_request": {}}], "pulls": [{"n": 2}]}, "o/b": {"issues": None, "pulls": []}})
        self.assertEqual(s["repos"]["o/a"], {"open_issues": 1, "open_prs": 1})
        self.assertEqual(s["unmeasured"], ["o/b"])
        self.assertFalse(s["drained"])
        self.assertTrue(D.summarize({"o/a": {"issues": [], "pulls": []}})["drained"])

    def test_a_registered_tenant_is_measured_and_a_retired_one_is_not(self):
        """The Base Rates miss: a tenant in doctrine/tenant-repos.json but not in org-settings sat outside the fleet count."""
        d = Path(_repo.scratch()); (d / "github").mkdir(); (d / "doctrine").mkdir()
        (d / "github/org-settings.json").write_text(json.dumps({"repos": {"o/core": {}}}))
        (d / "doctrine/tenant-repos.json").write_text(json.dumps({"tenants": {"a": {"repo": "o/a", "state": "planned"}, "b": {"repo": "o/b", "state": "retired"}}}))
        self.assertEqual(D.repos(d), ["o/a", "o/core"])

    def test_fleet_is_every_declared_repo(self):
        self.assertIn("ultrastable/ultrastable", D.repos())
        self.assertGreaterEqual(len(D.repos()), 6)


def _iso(t):
    import datetime
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SelfResolve(unittest.TestCase):
    """SELF-RESOLVE-1: every open issue and PR is read against its bound; a breach is filed once, and an unreadable repo is unmeasured, never within."""
    NOW = 1_800_000_000

    def raw(self, issues=(), pulls=()):
        return {"o/a": {"issues": list(issues), "pulls": list(pulls)}}

    def issue(self, n, hours, labels=()):
        return {"number": n, "title": f"i{n}", "created_at": _iso(self.NOW - hours * 3600), "labels": [{"name": x} for x in labels]}

    def test_breach_is_detected_with_its_cause(self):
        r = D.classify(self.raw([self.issue(1, 15 * 24), self.issue(2, 3 * 24, ["queue"])], [{"number": 9, "title": "p", "created_at": _iso(self.NOW - 5 * 3600), "draft": True, "labels": []}]), self.NOW)
        v = {(i["kind"], i["number"]): i for i in r["items"]}
        self.assertEqual(v[("issue", 1)]["verdict"], "breached")
        self.assertEqual(v[("issue", 1)]["cause"], "no loop owns it")
        self.assertEqual(v[("issue", 2)]["verdict"], "within")
        self.assertEqual((v[("pr", 9)]["verdict"], v[("pr", 9)]["cause"]), ("breached", "draft"))
        self.assertEqual(r["breached"], 2)

    def test_priority_label_sets_the_bound(self):
        r = D.classify(self.raw([self.issue(1, 3 * 24, ["p0"]), self.issue(2, 3 * 24, ["p1"])]), self.NOW)
        self.assertEqual([i["verdict"] for i in r["items"]], ["breached", "within"])

    def test_within_sla_passes_and_unreadable_repo_is_unmeasured(self):
        ok = D.classify(self.raw([self.issue(1, 2)]), self.NOW)
        self.assertEqual((ok["breached"], ok["unmeasured"]), (0, []))
        bad = D.classify({"o/b": {"issues": None, "pulls": []}}, self.NOW)
        self.assertEqual(bad["unmeasured"], ["o/b"])

    def test_remediate_files_one_item_per_breach_and_is_idempotent(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            res = D.classify(self.raw([self.issue(1, 15 * 24), self.issue(2, 2)]), self.NOW)
            os.makedirs(os.path.join(d, "docs/issues"))
            self.assertEqual(D.remediate(res, d), ["OL-SLA-a-1"])
            self.assertEqual(D.remediate(res, d), [])
            item = json.loads(Path(d, "docs/issues/OL-SLA-a-1.json").read_text(encoding="utf-8"))
            self.assertIn("drainwatch --within o/a#1", item["body"])
            self.assertIn("**Closing probe:**", item["body"])
            self.assertEqual(len(os.listdir(os.path.join(d, "docs/issues"))), 1)

    def test_within_is_true_once_the_item_is_gone_or_inside_its_bound(self):
        def fetch(path):
            return [self.issue(1, 15 * 24)] if "/issues?" in path else []
        self.assertFalse(self._within("o/a#1", fetch))
        self.assertTrue(self._within("o/a#7", fetch))

    def _within(self, ref, fetch):
        old = D.repos
        D.repos = lambda root=D.REPO: ["o/a"]
        try:
            return D.within(ref, fetch=fetch, now=self.NOW)
        finally:
            D.repos = old


class ChecksRun(unittest.TestCase):
    def test_every_run_step_is_read_and_expressions_resolve(self):
        st = C.steps()
        self.assertGreater(len(st), 10)
        self.assertNotIn("${{", C.resolve("git diff origin/${{ github.base_ref || 'main' }}"))

    def test_failed_step_is_reported(self):
        class P:
            def __init__(s, rc): s.returncode, s.stdout, s.stderr = rc, "", "boom"
        r = C.run(runner=lambda sc, cwd, env: P(1 if "lint_workflows" in sc else 0))
        self.assertEqual(len(r["failed"]), 1)

    def test_a_step_that_times_out_is_a_failed_step_not_a_crash(self):
        import subprocess

        class P:
            returncode, stdout, stderr = 0, "", ""

        def runner(sc, cwd, env):
            if "lint_workflows" in sc:
                raise subprocess.TimeoutExpired(["bash"], 600, output=b"half done")
            return P()
        r = C.run(runner=runner)
        self.assertEqual(len(r["failed"]), 1)
        bad = [x for x in r["results"] if not x["ok"]][0]
        self.assertIn("timed out after 600 s", bad["tail"])


if __name__ == "__main__":
    unittest.main()
