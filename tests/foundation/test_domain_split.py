# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""DOMAIN-SPLIT-1: tenant apps live at <slug>.ultrastable.app. The mover moves a slug in source, in ledger probes, and reports protected callers;
no source names a moved tenant at ultrastable.org; the live verdict on the old host is pure and tested here."""
import json, subprocess, sys, tempfile, shutil, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import move_tenant_domain as mv


class DomainSplit(unittest.TestCase):
    def test_no_source_names_a_tenant_app_at_the_old_domain(self):
        self.assertTrue(mv.app_slugs())
        self.assertEqual({s: mv.stragglers(s) for s in mv.app_slugs() if mv.stragglers(s)}, {})

    def test_the_mover_follows_ledger_probes_and_reports_protected_callers(self):
        """MOVE-PROBES-1: #2930 failed CLOSED-LOOP-1 because a ledger probe still grepped the old host; a ledger body is history and stays."""
        d = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, d, True)
        (d / "doctrine").mkdir(); (d / ".github" / "workflows").mkdir(parents=True)
        (d / "doctrine" / "decision-ledger.json").write_text(json.dumps({"rows": [
            {"id": "r", "body": "judged on demo.ultrastable.org/feed.json", "probe": "grep:x.json::demo.ultrastable.org/feed.json"}]}, indent=1))
        (d / "x.json").write_text('{"feed": "https://demo.ultrastable.org/feed.json"}')
        (d / ".github" / "workflows" / "w.yml").write_text("run: curl -f https://demo.ultrastable.org/health\n")
        for c in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", *c], cwd=d, check=True)
        repo, ledger = mv.REPO, mv.LEDGER
        mv.REPO, mv.LEDGER = d, d / "doctrine" / "decision-ledger.json"
        self.addCleanup(lambda: (setattr(mv, "REPO", repo), setattr(mv, "LEDGER", ledger)))
        self.assertEqual(mv.stragglers("demo"), ["x.json", "doctrine/decision-ledger.json (probe)"])
        out = mv.move("demo", apply=True)
        row = json.loads((d / "doctrine" / "decision-ledger.json").read_text())["rows"][0]
        self.assertEqual(row["probe"], "grep:x.json::demo.ultrastable.app/feed.json")
        self.assertIn("demo.ultrastable.org", row["body"])                                   # history keeps the old name
        self.assertIn("demo.ultrastable.app", (d / "x.json").read_text())
        self.assertIn("demo.ultrastable.org", (d / ".github" / "workflows" / "w.yml").read_text())  # protected: reported, not edited
        self.assertTrue(any(l.startswith(".github/workflows/w.yml: protected") for l in out))
        self.assertEqual(mv.held("demo"), [".github/workflows/w.yml"])
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        self.assertEqual(mv.stragglers("demo"), [])

    def test_the_old_host_verdict(self):
        v = lambda *a: mv.org_verdict("demo", *a)[0]
        self.assertTrue(v(308, "https://demo.ultrastable.app/x", False))
        self.assertFalse(v(308, "https://other.example/x", False))
        self.assertFalse(v(200, "", False))                      # a tenant still serving on ultrastable.org
        self.assertTrue(v(404, "", False)); self.assertTrue(v(0, "", False))
        self.assertTrue(v(200, "", True))                        # a protected caller still reads it: it must keep serving
        self.assertFalse(v(308, "https://demo.ultrastable.app/", True))  # redirected under a caller that does not follow


if __name__ == "__main__":
    unittest.main()
