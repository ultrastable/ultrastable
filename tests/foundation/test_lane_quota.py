# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""LANE-QUOTA-1: a lane pass that starts with the hourly API quota nearly spent does nothing and says so."""
import os, stat, subprocess, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FAKE = """#!/usr/bin/env bash
echo "$*" >> "$GH_LOG"
case "$*" in
  *"rate_limit --jq .resources.core.remaining"*) echo "$GH_LEFT";;
  *rate_limit*) echo 2026-12-01T22:42:20Z;;
  *"pr list"*) ;;
  *) echo '{}';;
esac
"""


def run(left, out=None):
    with tempfile.TemporaryDirectory() as d:
        gh = Path(d) / "gh"; gh.write_text(FAKE); gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        log = Path(d) / "log"; log.write_text("")
        env = {**os.environ, "PATH": d + os.pathsep + os.environ["PATH"], "GITHUB_REPOSITORY": "o/r", "GH_LOG": str(log), "GH_LEFT": left, "GH_TOKEN": "x"}
        env.pop("GITHUB_OUTPUT", None)
        if out: env["GITHUB_OUTPUT"] = out
        for k in ("LANE_PAT", "LANE_APP_ID", "LANE_APP_PRIVATE_KEY"): env.pop(k, None)
        r = subprocess.run(["bash", str(REPO / "scripts/lane.sh")], cwd=REPO, env=env, capture_output=True, text=True, timeout=60)
        return r, log.read_text()


class Quota(unittest.TestCase):
    def test_a_spent_quota_skips_the_pass_before_any_pull_request_read(self):
        r, calls = run("3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("LANE-QUOTA-1: 3 API calls left", r.stdout)
        self.assertNotIn("pr list", calls)
    def test_a_healthy_quota_lets_the_pass_run(self):
        r, calls = run("4000")
        self.assertNotIn("LANE-QUOTA-1", r.stdout)
        self.assertIn("pr list", calls)
    def test_an_error_body_is_never_approved_as_a_run(self):
        self.assertIn('[[ "$rid" =~ ^[0-9]+$ ]] || continue', (REPO / "scripts/lane.sh").read_text())

    def test_a_stood_down_pass_tells_the_later_steps_and_they_stand_down(self):
        """LANE-QUOTA-2: the steps after the pass call the same API; each reads the pass's output."""
        import yaml
        with tempfile.NamedTemporaryFile("r", suffix=".out") as f:
            run("3", f.name); low = f.read()
        with tempfile.NamedTemporaryFile("r", suffix=".out") as f:
            run("4000", f.name); ok = f.read()
        self.assertIn("quota=low", low)
        self.assertNotIn("quota=low", ok)
        steps = yaml.safe_load((REPO / ".github/workflows/lane.yml").read_text())["jobs"]["lane"]["steps"]
        self.assertEqual([s.get("id") for s in steps if s.get("run") == "bash scripts/lane.sh"], ["pass"])
        for cmd in ("postmerge_dispatch.py", "lanewatch --check", "clock --heal"):
            step = next(s for s in steps if cmd in str(s.get("run", "")))
            self.assertIn("steps.pass.outputs.quota != 'low'", str(step.get("if", "")), cmd)
    def test_a_pass_prints_what_it_started_and_ended_with(self):  # QUOTA-METER-1
        r, _ = run("4000")
        self.assertIn("QUOTA-METER-1: 4000 API calls left at the start of the pass", r.stdout)
        self.assertIn("QUOTA-METER-1: pass ended with 4000 API calls left (started with 4000)", r.stdout)


class SweepDaily(unittest.TestCase):
    def test_sweep_daily_1_the_sweep_and_the_drift_probe_run_on_the_daily_clock_or_by_hand_only(self):
        """A PR event starts a lane pass (LANE-DRAFT-1); it must not also list every branch and clean nine repositories."""
        import re
        root = Path(__file__).resolve().parents[2]
        w = (root / ".github/workflows/lane.yml").read_text(encoding="utf-8")
        for name in ("Completion sweep", "Drift probe"):
            cond = re.search(r"- name: " + name + r"[^\n]*\n\s+if: ([^\n]+)", w).group(1)
            self.assertIn("github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'", cond, name)
            self.assertIn("steps.pass.outputs.quota != 'low'", cond, name)
        sh = (root / "scripts/completion_sweep.sh").read_text(encoding="utf-8")
        self.assertIn("branch list unreadable; nothing swept", sh)
        self.assertNotIn("for b in $(gh api", sh)

