# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""SPEC-REPAIR-1: an open item that lacks a prediction, an out-of-scope line or a closing probe is completed from its own done check, with no model.
spec_quality read 0.241 on 2026-12-01 because items filed before each filer was fixed stayed weak and the only remedy waited on the executor."""
import json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from foundation import specgate


def item(d, iid, body):
    (d / "docs/issues").mkdir(parents=True, exist_ok=True)
    (d / "docs/issues" / f"{iid}.json").write_text(json.dumps({"id": iid, "title": iid, "body": body}))


class SpecRepair(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def test_a_weak_open_item_is_completed_from_its_done_check(self):
        item(self.d, "Q-AUDIT-1", "**Owner:** staff\n**Done check:** cmd:python3 -m foundation sampleaudit --probe 1\n**Status:** open\n\nAudit it.")
        item(self.d, "Q-OLD", "**Done check:** cmd:python3 -m foundation x --probe\n**Prediction:** spec_quality >= 0 within 72 h\n**Status:** open\n")
        item(self.d, "Q-NONE", "**Status:** open\n\nNo check at all.")
        item(self.d, "Q-DONE", "**Done check:** cmd:true\n**Status:** closed\n")
        self.assertEqual(specgate.quality(self.d), 0.0)
        self.assertEqual(specgate.repair(self.d), ["Q-AUDIT-1", "Q-OLD"])           # a dry run names them and writes nothing
        self.assertEqual(specgate.quality(self.d), 0.0)
        self.assertEqual(specgate.repair(self.d, apply=True), ["Q-AUDIT-1", "Q-OLD"])
        r = specgate.report(self.d)
        self.assertEqual(sorted(r["failing"]), ["Q-NONE"])                              # no done check: nothing to derive from
        b = json.loads((self.d / "docs/issues/Q-AUDIT-1.json").read_text())["body"]
        self.assertIn("**Closing probe:** `python3 -m foundation sampleaudit --probe 1`", b)
        self.assertIn("**Prediction:** done_check == 1 within 168 h", b)
        old = json.loads((self.d / "docs/issues/Q-OLD.json").read_text())["body"]
        self.assertNotIn("spec_quality >= 0", old)                                      # a prediction true on the day it was filed is replaced
        self.assertEqual(specgate.repair(self.d, apply=True), [])                       # idempotent

    def test_the_filers_write_all_four_parts(self):
        t = specgate.tail("cmd:python3 -m foundation issueloop --closed o/r#1", "other issues")
        self.assertEqual(specgate.missing("**Done check:** cmd:python3 -m foundation issueloop --closed o/r#1\n" + t), [])
        root = Path(__file__).resolve().parents[2]
        for f in ("foundation/issueloop.py", "foundation/failmine.py"):
            self.assertIn("tail(", (root / f).read_text(), f)
        self.assertNotIn("spec_quality >= 0 within", (root / "foundation/sampleaudit.py").read_text())
        self.assertIn("specgate.repair(root, apply=True)", (root / "foundation/ultrastability.py").read_text())


if __name__ == "__main__":
    unittest.main()
