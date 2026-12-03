# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""SELF-COMPLIANCE-1: one figure, compliant out of audited; a failing check or a drifted tenant is a failure, never a pass."""
import sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from foundation import selfcompliance as S  # noqa: E402


class T(unittest.TestCase):
    def test_registry_is_well_formed(self):
        self.assertEqual(S.check(ROOT), [])

    def test_figure_counts_platform_and_tenants(self):
        m = S.measure(ROOT, probe=lambda a: (a[0] != "claims", "drift"), tenant_live=lambda: {"a": [], "b": ["live: wrong url"]})
        n = len(S.load(ROOT)["components"])
        self.assertEqual(m["audited"], n + 2)
        self.assertEqual(m["compliant"], n - 1 + 1)
        self.assertEqual({r["id"] for r in m["components"] if not r["ok"]}, {"claims", "tenant-b"})

    def test_a_failure_files_one_item_with_its_own_probe(self):
        import json
        from _repo import scratch
        d = scratch()
        rows = [{"id": "tenant-x", "kind": "tenant", "ok": False, "detail": "live: wrong url"}, {"id": "claims", "kind": "platform", "ok": True, "detail": ""}]
        self.assertEqual(S.file_items(d, rows), ["Q-COMPLY-tenant-x"])
        item = json.loads((d / "docs/issues/Q-COMPLY-tenant-x.json").read_text())
        self.assertIn("selfcompliance --probe tenant-x", item["body"])
        self.assertEqual(S.file_items(d, rows), [])  # already on file

    def test_timeout_is_a_failure(self):
        import subprocess
        orig = S.subprocess.run
        S.subprocess.run = lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("x", 1))
        try:
            self.assertFalse(S._probe(ROOT, ["claims", "--check"])[0])
        finally:
            S.subprocess.run = orig


if __name__ == "__main__":
    unittest.main()
