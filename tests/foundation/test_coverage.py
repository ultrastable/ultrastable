# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""COVERAGE-1: the inventory is derived, every kind has a live probe, a component with no probe is a failure item, and the figure counts only what was read."""
import base64, json, sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from foundation import coverage as C  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _repo import scratch  # noqa: E402

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")


def fake_gh(failing=(), stale=(), cron="17 6 * * *"):
    def gh(path):
        if "/contents/" in path:
            return {"content": base64.b64encode(f"on:\n  schedule:\n    - cron: '{cron}'\n".encode()).decode()}
        f = path.split("/workflows/")[1].split("/")[0]
        t = NOW - (timedelta(days=9) if f in stale else timedelta(hours=3))
        return {"workflow_runs": [{"conclusion": "failure" if f in failing else "success", "created_at": iso(t)}]}
    return gh


def web(code=200, outcomes=True):
    def h(url, timeout=20):
        if url.endswith("/api/outcomes"):
            return (200, json.dumps({"metrics": [{"id": "a", "value": 1, "direction": "up"}]})) if outcomes else (404, "")
        return code, ""
    return h


def lister(repo):
    return ["a.yml", "b.yml"]


class T(unittest.TestCase):
    def test_a_zoneless_timestamp_is_read_as_utc(self):  # COVERAGE-TZ-1
        self.assertEqual(C._ts("2026-12-01 20:50:00".replace(" ", "T")).utcoffset(), timedelta(0))
        self.assertEqual((datetime(2026, 12, 1, 21, 0, tzinfo=timezone.utc) - C._ts("2026-12-01T20:50:00")).total_seconds(), 600)

    def test_live_workflows_read_every_page(self):  # COVERAGE-PAGE-1
        pages = {1: [{"path": f".github/workflows/w{i}.yml", "state": "active"} for i in range(100)], 2: [{"path": ".github/workflows/w100.yml", "state": "active"}]}
        def ghf(path):
            if "/contents/" in path: raise OSError("skip")
            return {"workflows": pages.get(int(path.split("&page=")[1]), [])}
        self.assertEqual(len(C.live_workflows("o/r", ghf)), 101)

    def test_interval(self):
        self.assertEqual(C.interval_hours("17 */6 * * *"), 6.0)
        self.assertEqual(C.interval_hours("17 6 * * *"), 24.0)
        self.assertEqual(C.interval_hours("17 6 * * 3"), 168.0)
        self.assertEqual(C.interval_hours("17 6 1 * *"), 24 * 31)

    def test_inventory_is_derived_and_covers_every_kind(self):
        kinds = {c["kind"] for c in C.inventory(ROOT, lister)}
        self.assertTrue({"repo", "site", "worker", "tenant", "workflow", "loop", "manager"} <= kinds)

    def test_failing_stale_and_healthy_workflows(self):
        rows = C.measure(ROOT, C.inventory(ROOT, lister), NOW, fake_gh(failing={"a.yml"}, stale={"b.yml"}), web())
        w = {r["id"]: r for r in rows if r["kind"] == "workflow"}
        ok = next(r for r in rows if r["kind"] == "workflow")
        self.assertEqual(w["ultrastable/ultrastable/a.yml"]["state"], "failing")
        self.assertIn("stale", w["ultrastable/ultrastable/b.yml"]["why"])
        self.assertTrue(ok)

    def test_tenant_without_a_feed_fails_and_a_down_site_fails(self):
        rows = C.measure(ROOT, C.inventory(ROOT, lister), NOW, fake_gh(), web(outcomes=False))
        self.assertTrue(all(r["state"] == "failing" for r in rows if r["kind"] == "tenant"))
        rows = C.measure(ROOT, C.inventory(ROOT, lister), NOW, fake_gh(), web(code=503))
        self.assertTrue(all(r["state"] == "failing" for r in rows if r["kind"] == "site"))

    def test_unprobed_and_unmeasured_are_not_monitored(self):
        def broken(path):
            raise OSError("api down")
        rows = C.measure(ROOT, C.inventory(ROOT, lister), NOW, broken, web())
        s = C.summary(rows)
        self.assertGreater(s["unmeasured"], 0)
        self.assertGreater(s["unprobed"], 0)  # loops that name no workflow have no probe
        self.assertEqual(s["monitored"], s["healthy"] + s["failing"])
        self.assertLess(s["coverage"], 1.0)

    def test_run_files_capped_items_with_a_closing_probe_and_a_snapshot(self):
        root = scratch()
        for rel in ("doctrine/fleet-map.json", "doctrine/clocks.json", "doctrine/managers.json", "instances/ultrastable/loop-registry.json", "doctrine/coverage.json"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True); (root / rel).write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
        (root / "docs/issues").mkdir(parents=True, exist_ok=True); (root / "ops").mkdir(exist_ok=True)
        out = C.run(root, apply=True, now=NOW, ghf=fake_gh(failing={"a.yml", "b.yml"}), httpf=web(), wf_lister=lister)
        self.assertLessEqual(len(out["filed"]), C.load(root)["max_items_per_run"])
        self.assertTrue(out["filed"])
        j = json.loads((root / "docs/issues" / (out["filed"][0] + ".json")).read_text())
        self.assertIn("coverage --probe", j["body"])
        snap = json.loads((root / C.SNAP).read_text())
        self.assertEqual(snap["total"], len(snap["components"]))
        again = C.run(root, apply=True, now=NOW, ghf=fake_gh(failing={"a.yml", "b.yml"}), httpf=web(), wf_lister=lister)
        self.assertFalse(set(again["filed"]) & set(out["filed"]))  # an item is filed once

    def test_the_ledger_is_cloudevents_and_an_older_plain_row_is_rewritten(self):
        from foundation import cloudevents, openstd
        root = scratch()
        for rel in ("doctrine/fleet-map.json", "doctrine/clocks.json", "doctrine/managers.json", "instances/ultrastable/loop-registry.json", "doctrine/coverage.json"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True); (root / rel).write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
        (root / "docs/issues").mkdir(parents=True, exist_ok=True); (root / "ops").mkdir(exist_ok=True)
        (root / C.LEDGER).write_text(json.dumps({"at": "2026-12-01T20:52:17Z", "coverage": 0.9}) + "\n")  # what the first run left on main
        C.run(root, apply=True, now=NOW, ghf=fake_gh(failing=set()), httpf=web(), wf_lister=lister)
        rows = [json.loads(l) for l in (root / C.LEDGER).read_text().splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(cloudevents.is_event(r) and r["type"].endswith("coverage.reading") for r in rows))
        self.assertEqual(rows[0]["data"]["coverage"], 0.9, "the older reading is kept, inside the envelope")
        self.assertTrue(openstd.ledger_ok(root, C.LEDGER))
        self.assertTrue(openstd.ledger_ok(ROOT, C.LEDGER), "the ledger on main conforms")

    def test_probe_closes_only_on_a_healthy_reading(self):
        self.assertTrue(C.probe("workflow", "ultrastable/ultrastable/a.yml", ROOT, NOW, fake_gh(), web(), lister)[0])
        self.assertFalse(C.probe("workflow", "ultrastable/ultrastable/a.yml", ROOT, NOW, fake_gh(failing={"a.yml"}), web(), lister)[0])

    def test_check(self):
        self.assertEqual(C.check(ROOT), [])


if __name__ == "__main__":
    unittest.main()


class NaiveTimestamps(unittest.TestCase):
    def test_d1_time_without_zone_is_utc(self):
        from datetime import datetime, timezone
        from foundation import coverage
        now = datetime(2026, 12, 1, 21, 0, tzinfo=timezone.utc)
        self.assertEqual((now - coverage._ts("2026-12-01 20:50:00")).total_seconds(), 600)
        self.assertEqual((now - coverage._ts("2026-12-01T20:50:00Z")).total_seconds(), 600)


class DeletedWorkflows(unittest.TestCase):
    def test_a_workflow_file_gone_from_main_is_not_listed(self):
        from foundation import coverage
        def ghf(path):
            if path.endswith("/contents/.github/workflows"):
                return [{"name": "checks.yml"}]
            return {"workflows": [{"path": ".github/workflows/checks.yml", "state": "active"}, {"path": ".github/workflows/smoke-explore.yml", "state": "active"}]}
        self.assertEqual(coverage.live_workflows("o/r", ghf), ["checks.yml"])
