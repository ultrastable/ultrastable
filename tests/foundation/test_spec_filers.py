# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
"""SPEC-FILERS-1: the loops' own filers are held to the spec gate at the source, and items filed earlier are completed without inventing anything."""
import json, unittest
from pathlib import Path

from foundation import specgate as S
from _repo import scratch

ROOT = Path(__file__).resolve().parents[2]
CONF = {"baseline": [], "families": {"^Q-ISSUE-": {"scope": "other issues"}, "^Q-AUDIT-": {"hours": 168, "scope": "silencing the detector"}}}


def repo(items, conf=CONF):
    d = scratch()
    (d / "doctrine").mkdir(); (d / "docs/issues").mkdir(parents=True)
    (d / "doctrine/specgate.json").write_text(json.dumps(conf))
    for iid, body in items.items():
        (d / f"docs/issues/{iid}.json").write_text(json.dumps({"id": iid, "body": body}))
    return d


class Lines(unittest.TestCase):
    def test_a_declared_family_gets_all_three_parts(self):
        d = repo({})
        done = "cmd:python3 -m foundation issueloop --closed a#1"
        self.assertEqual(S.missing(f"**Done check:** {done}\n" + S.lines("Q-ISSUE-a-1", done, d)), [])
        self.assertIn("within 168 h", S.lines("Q-AUDIT-x", "cmd:python3 x", d))

    def test_an_undeclared_family_gets_no_invented_scope(self):
        d = repo({})
        body = "**Done check:** cmd:python3 x\n" + S.lines("Q-OTHER-1", "cmd:python3 x", d)
        self.assertEqual(S.missing(body), ["scope"])


class Refresh(unittest.TestCase):
    def test_open_items_gain_only_what_they_lack(self):
        d = repo({"Q-ISSUE-a-1": "**Owner:** x\n**Done check:** cmd:python3 -m foundation issueloop --closed a#1\n**Status:** open\n\ntext",
                  "Q-ISSUE-a-2": "**Done check:** cmd:python3 y\n**Out of scope:** mine\n**Status:** open\n",
                  "Q-ISSUE-a-3": "**Done check:** cmd:python3 y\n**Status:** closed\n",
                  "Q-NOPROBE-1": "no done check here\n**Status:** open\n"})
        self.assertEqual(S.refresh(d, apply=False), ["Q-ISSUE-a-1", "Q-ISSUE-a-2"])
        self.assertEqual(S._m.report(d)["passing"], 0, "a dry run writes nothing")
        S.refresh(d, apply=True)
        b1 = json.loads((d / "docs/issues/Q-ISSUE-a-1.json").read_text())["body"]
        self.assertEqual(S.missing(b1), [])
        self.assertLess(b1.index("**Closing probe:**"), b1.index("**Status:**"))
        b2 = json.loads((d / "docs/issues/Q-ISSUE-a-2.json").read_text())["body"]
        self.assertEqual(b2.count("**Out of scope:**"), 1, "an existing line is kept, never doubled")
        self.assertIn("mine", b2)
        self.assertNotIn("Closing probe", json.loads((d / "docs/issues/Q-ISSUE-a-3.json").read_text())["body"], "closed items are left alone")
        self.assertEqual(S.refresh(d, apply=True), [], "a second pass changes nothing")


class Filers(unittest.TestCase):
    def test_a_template_without_the_parts_is_counted_and_one_using_lines_is_not(self):
        d = repo({})
        (d / "foundation").mkdir()
        (d / "foundation/a.py").write_text('body = (f"**Owner:** x\\n**Done check:** cmd:python3 a\\n**Status:** open\\n")\n')
        (d / "foundation/b.py").write_text('body = (f"**Owner:** x\\n**Done check:** {p}\\n{specgate.lines(i, p)}**Status:** open\\n")\n')
        self.assertEqual(S._m.filers(d), {"foundation/a.py": 1})

    def test_the_count_may_not_rise_above_the_baseline(self):
        d = repo({}, dict(CONF, filer_baseline={}))
        (d / "foundation").mkdir()
        (d / "foundation/a.py").write_text('body = (f"**Done check:** cmd:python3 a\\n**Status:** open\\n")\n')
        self.assertTrue(any("foundation/a.py" in e for e in S._m.filer_check(d)))
        (d / "doctrine/specgate.json").write_text(json.dumps(dict(CONF, filer_baseline={"foundation/a.py": 1})))
        self.assertEqual(S._m.filer_check(d), [])

    def test_this_repository_is_inside_its_baseline_and_the_repaired_filers_pass(self):
        self.assertEqual(S._m.filer_check(ROOT), [])
        base = json.loads((ROOT / "doctrine/specgate.json").read_text())["filer_baseline"]
        for f in ("foundation/issueloop.py", "foundation/failure_audit.py", "foundation/failmine.py", "foundation/rescore.py", "foundation/ciwatch.py", "foundation/coverage.py"):
            self.assertNotIn(f, base, f)


if __name__ == "__main__":
    unittest.main()
