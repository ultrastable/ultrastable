# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""SELF-COMPLY-1: every active app answers the /pilot questions in its own manifest."""
import json, shutil, tempfile, unittest
from pathlib import Path

from foundation import selfcomply

REPO = Path(__file__).resolve().parents[2]


def _tree(manifest: dict, state="own-repo", questions=None) -> Path:
    t = Path(tempfile.mkdtemp())
    (t / "doctrine").mkdir()
    for f in ("self-compliance.json", "pilot-offer.json"):
        shutil.copy(REPO / "doctrine" / f, t / "doctrine" / f)
    if questions is not None:
        o = json.loads((t / "doctrine/pilot-offer.json").read_text())
        o["who_for"]["questions"] = questions
        (t / "doctrine/pilot-offer.json").write_text(json.dumps(o))
    (t / "doctrine/tenant-repos.json").write_text(json.dumps({"tenants": {"app": {"state": state}}}))
    (t / "instances/app").mkdir(parents=True)
    (t / "instances/app/instance.json").write_text(json.dumps(manifest))
    return t


GOOD = {"goals": ["keep every entry checked within 7 days"], "budget": {"usd_per_month": 5},
        "system_test": {"loop": "an hourly cron re-reads every source and re-grades", "measure": "share checked within 7 days, target 1.0",
                        "upkeep": "new studies arrive every week and sources rot", "run_cost": "5 USD a month for the back end"}}


class SelfComply(unittest.TestCase):
    def test_the_repository_passes_its_own_check(self):
        self.assertEqual(selfcomply.main(["--check"]), 0)

    def test_a_complete_manifest_has_no_gaps(self):
        self.assertEqual(selfcomply.gaps("app", _tree(GOOD)), [])

    def test_a_missing_system_test_names_every_pilot_question(self):
        g = selfcomply.gaps("app", _tree({**GOOD, "system_test": None}))
        self.assertEqual(len(g), 4)

    def test_a_loop_without_an_interval_and_a_cost_without_a_figure_fail(self):
        st = {**GOOD["system_test"], "loop": "something is observed and acted on again", "run_cost": "whatever it costs us to run"}
        g = selfcomply.gaps("app", _tree({**GOOD, "system_test": st}))
        self.assertTrue(any("interval" in x for x in g) and any("run_cost" in x for x in g))

    def test_no_budget_fails(self):
        self.assertTrue(any("budget" in x for x in selfcomply.gaps("app", _tree({**GOOD, "budget": {"usd_per_month": 0}}))))

    def test_a_question_added_to_the_page_fails_until_mapped(self):
        qs = json.loads((REPO / "doctrine/pilot-offer.json").read_text())["who_for"]["questions"] + [{"id": "new", "ask": "?", "means": ""}]
        self.assertTrue(any("'new'" in x for x in selfcomply.gaps("app", _tree(GOOD, questions=qs))))

    def test_a_planned_app_is_measured_not_failed(self):
        t = _tree({**GOOD, "system_test": None}, state="planned")
        rows = selfcomply.report(t)
        self.assertEqual(rows[0]["state"], "planned")
        self.assertTrue(rows[0]["gaps"])

    def test_a_registered_tenant_with_no_manifest_fails(self):
        t = _tree(GOOD)
        (t / "doctrine/tenant-repos.json").write_text(json.dumps({"tenants": {"app": {"state": "own-repo"}, "ghost": {"state": "own-repo"}}}))
        row = [r for r in selfcomply.report(t) if r["app"] == "ghost"][0]
        self.assertTrue(row["gaps"] and "no manifest" in row["gaps"][0])

    def _tenant(self, manifest):
        t = Path(tempfile.mkdtemp())
        (t / "vendor/ultrastable").mkdir(parents=True)
        for f in ("self-compliance.json", "pilot-offer.json"):
            shutil.copy(REPO / "doctrine" / f, t / "vendor/ultrastable" / f)
        (t / "ultrastable.json").write_text(json.dumps({"identity": {"slug": "app"}}))
        if manifest is not None:
            (t / "instance.json").write_text(json.dumps(manifest))
        return t

    def test_an_app_reads_itself_from_its_own_repository(self):
        self.assertEqual(selfcomply.main(["--tenant", str(self._tenant(GOOD))]), 0)
        self.assertEqual(selfcomply.main(["--tenant", str(self._tenant({**GOOD, "system_test": None}))]), 1)

    def test_an_app_with_no_answers_anywhere_fails_and_never_passes_unread(self):
        self.assertEqual(selfcomply.main(["--tenant", str(self._tenant(None))]), 1)

    def test_tenantstd_runs_the_vendored_reading(self):
        from foundation import tenantstd
        t = self._tenant({**GOOD, "system_test": None})
        (t / "vendor/ultrastable/tools").mkdir()
        shutil.copy(REPO / "foundation/selfcomply.py", t / "vendor/ultrastable/tools/selfcomply.py")
        self.assertEqual(len(tenantstd.pilot_test(t)), 4)
        (t / "instance.json").write_text(json.dumps(GOOD))
        self.assertEqual(tenantstd.pilot_test(t), [])


if __name__ == "__main__":
    unittest.main()
