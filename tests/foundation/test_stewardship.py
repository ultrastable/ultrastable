# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
import json, shutil, tempfile, unittest
from pathlib import Path
from foundation import stewardship

REPO = Path(__file__).resolve().parents[2]


class Stewardship(unittest.TestCase):
    def test_repo_has_no_unmanaged_component(self):
        rows, problems = stewardship.evaluate(REPO)
        self.assertEqual(problems, [])
        kinds = {r["kind"] for r in rows}
        self.assertTrue({"repo", "worker", "front-end", "workflow", "storage", "kernel"} <= kinds, kinds)

    def test_unknown_kind_and_manager_fail(self):
        with tempfile.TemporaryDirectory() as d:
            for rel in ("doctrine/fleet-map.json", "seed/autonomy/managers.json", "instances/ultrastable/loop-registry.json", stewardship.POLICY):
                (Path(d) / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(REPO / rel, Path(d) / rel)
            pol = json.loads((Path(d) / stewardship.POLICY).read_text())
            del pol["kinds"]["worker"]
            pol["kinds"]["repo"]["improve"]["manager"] = "nobody"
            (Path(d) / stewardship.POLICY).write_text(json.dumps(pol))
            _, problems = stewardship.evaluate(d)
            self.assertTrue(any("kind worker has no" in p for p in problems))
            self.assertTrue(any("'nobody'" in p for p in problems))


if __name__ == "__main__":
    unittest.main()


class StewardshipLive(unittest.TestCase):
    def test_component_is_unstewarded_unless_both_managers_tick(self):
        rows, _ = stewardship.evaluate(REPO)
        mgrs = {r[s]["manager"] for r in rows for s in ("monitor", "improve")}
        self.assertEqual(stewardship.live(REPO, {m: "ticking" for m in mgrs}), [])
        states = {m: "ticking" for m in mgrs}
        states["uiux-manager"] = "unmeasured"
        gaps = stewardship.live(REPO, states)
        self.assertTrue(gaps and all("uiux-manager is unmeasured" in g for g in gaps))
