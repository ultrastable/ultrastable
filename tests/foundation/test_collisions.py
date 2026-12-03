# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""COLLISION-1: the knowledge-graph directive produced competing PRs that clashed on a migration number, /api/graph and a check command."""
import json, tempfile, unittest
from pathlib import Path
from foundation import collisions as c

GRAPH_A = [{"filename": "seed/worker/migrations/0031_datagraph.sql", "status": "added", "patch": ""},
           {"filename": "seed/worker/src/index.js", "status": "modified", "patch": "+    if (url.pathname === '/api/graph') return x;"},
           {"filename": "foundation/__main__.py", "status": "modified", "patch": '+    if _av[:1] == ["datagraph"]:'}]
GRAPH_B = [{"filename": "seed/worker/migrations/0031_kgraph.sql", "status": "added", "patch": ""},
           {"filename": "seed/worker/src/index.js", "status": "modified", "patch": "+    if (p === '/api/graph') return y;"},
           {"filename": "foundation/__main__.py", "status": "modified", "patch": '+    if _av[:1] == ["datagraph"]:'}]


class Collisions(unittest.TestCase):
    def test_the_repository_passes(self):
        self.assertEqual(c.check(), [])

    def test_a_new_duplicate_number_fails_and_a_gone_baseline_fails(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); d = root / "w/migrations"; d.mkdir(parents=True); (root / "doctrine").mkdir()
            (root / "doctrine/collisions.json").write_text(json.dumps({"baseline_duplicates": {"w/migrations": ["0001"]}}))
            for n in ("0001_a.sql", "0002_b.sql", "0002_c.sql"):
                (d / n).write_text("")
            (d / "index.json").write_text(json.dumps(["0001_a.sql", "0002_b.sql", "0002_c.sql"]))
            bad = c.check(root)
            self.assertTrue(any("0002" in b for b in bad), bad)
            self.assertTrue(any("baseline duplicate 0001 is gone" in b for b in bad), bad)

    def test_index_must_match_the_directory(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); d = root / "migrations"; d.mkdir()
            (d / "0001_a.sql").write_text(""); (d / "0002_b.sql").write_text("")
            (d / "index.json").write_text(json.dumps(["0001_a.sql"]))
            self.assertTrue(any("index.json differs" in b for b in c.check(root)))

    def test_competing_graph_prs_clash_on_number_route_and_command(self):
        got = c.clashes(c.added(GRAPH_B), c.added(GRAPH_A))
        self.assertIn("migration number seed/worker/migrations#0031", got)
        self.assertIn("route /api/graph", got)
        self.assertIn("foundation subcommand datagraph", got)

    def test_only_the_newer_pr_is_refused(self):
        pulls = {1: {"number": 1, "title": "A", "created_at": "2026-11-25T10:00:00Z", "draft": False},
                 2: {"number": 2, "title": "B", "created_at": "2026-11-25T11:00:00Z", "draft": False}}
        def api(path, token):
            if path.endswith("pulls?state=open&per_page=100"):
                return list(pulls.values())
            return pulls[int(path.rsplit("/", 1)[1])]
        files = lambda repo, n, token: GRAPH_A if n == 1 else GRAPH_B
        self.assertTrue(c.prs("o/r", 2, "", api=api, files=files))
        self.assertEqual(c.prs("o/r", 1, "", api=api, files=files), [])

    def test_claim_finds_the_holder(self):
        api = lambda path, token: [{"number": 7, "title": "DATAGRAPH-1: graph", "body": "", "head": {"ref": "claude/x"}}]
        self.assertEqual(len(c.claim("o/r", "DATAGRAPH-1", "", api=api)), 1)
        self.assertEqual(c.claim("o/r", "KGRAPH-1", "", api=api), [])

    def test_a_rate_limited_api_read_is_unmeasured_not_a_red_check(self):  # COLLISIONS-READ-1
        import io, contextlib, os, urllib.error
        from unittest import mock
        err = urllib.error.HTTPError("u", 403, "Forbidden", {}, None)
        out = io.StringIO()
        with mock.patch.object(c, "prs", side_effect=err), mock.patch.dict(os.environ, {"PR_NUMBER": "5"}), contextlib.redirect_stdout(out):
            self.assertEqual(c.main(["--prs"]), 0)
        self.assertIn("unmeasured", out.getvalue())



class ApiRetry(unittest.TestCase):
    """COLLISION-RETRY-1: a refused read is tried again after the wait the API asks for; one that keeps failing still fails the check."""
    def _run(self, replies):
        import io, urllib.error
        from foundation import collisions as C
        calls, waits = [], []
        class R:
            def __init__(self, b): self.b = b
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return self.b
        def opener(req, timeout=0):
            r = replies[len(calls)]; calls.append(req.full_url)
            if isinstance(r, int):
                raise urllib.error.HTTPError(req.full_url, r, "refused", {"Retry-After": "2"}, io.BytesIO(b""))
            return R(r)
        old = C._open, C._sleep
        C._open, C._sleep = opener, waits.append
        try:
            return C._api("/x", "t"), calls, waits
        except Exception as e:
            return e, calls, waits
        finally:
            C._open, C._sleep = old

    def test_a_refused_read_is_retried_after_the_asked_wait(self):
        got, calls, waits = self._run([403, 429, b'{"ok": 1}'])
        self.assertEqual(got, {"ok": 1}); self.assertEqual(len(calls), 3); self.assertEqual(waits, [2.0, 2.0])

    def test_a_read_that_keeps_failing_still_fails(self):
        import urllib.error
        got, calls, waits = self._run([403, 403, 403, 403])
        self.assertIsInstance(got, urllib.error.HTTPError); self.assertEqual(len(calls), 4); self.assertEqual(len(waits), 3)

    def test_a_missing_page_is_not_retried(self):
        import urllib.error
        got, calls, _ = self._run([404])
        self.assertIsInstance(got, urllib.error.HTTPError); self.assertEqual(len(calls), 1)

if __name__ == "__main__":
    unittest.main()

    def test_the_check_counts_its_calls_and_reads_what_is_left(self):  # QUOTA-METER-1
        import io, contextlib, os
        from unittest import mock
        from foundation import collisions as C
        class R:
            headers = {"x-ratelimit-remaining": "412", "x-ratelimit-limit": "1000"}
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b"[]"
        old, C.METER["calls"] = C._open, 0
        C._open = lambda req, timeout=0: R()
        try:
            C._api("/a", "t"); C._api("/b", "t")
            self.assertEqual((C.METER["calls"], C.METER["left"], C.METER["limit"]), (2, "412", "1000"))
            out = io.StringIO()
            with mock.patch.object(C, "prs", return_value=[]), mock.patch.dict(os.environ, {"PR_NUMBER": "5"}), contextlib.redirect_stdout(out):
                self.assertEqual(C.main(["--prs"]), 0)
            self.assertIn("QUOTA-METER-1: 2 API calls; 412 of 1000 left this hour", out.getvalue())
        finally:
            C._open = old
