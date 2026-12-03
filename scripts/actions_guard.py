#!/usr/bin/env python3
"""Kill switch for non-essential workflows. Usage: actions_guard.py <workflow-name>.
Reads actions-budget.json; when paused (globally or for this workflow) and the workflow is not essential,
cancels the current run so it costs almost nothing. Needs GH_TOKEN and `actions: write`."""
import json, os, subprocess, sys, time

def event_private():
    """GUARD-PAYLOAD-1 (measured 2026-11-30): whether this repository is private, read from the run's own event payload. The guard used to ask the
    code host on every run of 30 workflows; when the installation's API rate limit was spent the answer was an error, the guard took the repository
    for private, applied the pause to a public repository and failed the run (transparency run 46349558350). The payload is on the runner's disk,
    so reading it costs no request and cannot be rate limited. None when there is no payload or it does not say."""
    try:
        v = json.load(open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8"))["repository"]["private"]
    except (KeyError, OSError, ValueError, TypeError):
        return None
    return v if isinstance(v, bool) else None


def main(name):
    cfg = json.load(open("actions-budget.json"))
    if name in cfg.get("essential", []):
        return 0
    if not (cfg.get("paused") or name in cfg.get("paused_workflows", [])):
        return 0
    repo, run = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
    private = event_private()
    if private is None:  # the payload does not say: ask the code host
        v = subprocess.run(["gh", "api", f"repos/{repo}", "--jq", ".private"], capture_output=True, text=True)
        private = None if v.returncode else {"false": False, "true": True}.get(v.stdout.strip())
    if private is False:
        print(f"::notice::{repo} is public: Actions minutes are free, so the budget pause does not apply to '{name}'")
        return 0  # the budget exists for private-repo minutes; a public repo never pauses (a red X here was the whole failure)
    print(f"::notice::actions-budget.json pauses '{name}'; cancelling this run")
    r = subprocess.run(["gh", "api", "-X", "POST", f"repos/{repo}/actions/runs/{run}/cancel"], capture_output=True, text=True)
    if r.returncode:
        print(f"::warning::cancel failed ({r.stderr.strip()}); stopping with failure so no work runs")
        return 1
    time.sleep(60)
    return 0

def meter(name, run=None):
    """QUOTA-METER-2 (2026-12-02): the hourly API quota was spent by 00:41 UTC and one lane pass accounted for 142 of the calls (run 46779029687);
    the other loops printed nothing. Every guarded workflow now prints what was left when it started, so the drop between two lines names the
    spender. Reading the quota is not counted against it. An unreadable quota prints as unread and never fails the run."""
    r = (run or subprocess.run)(["gh", "api", "rate_limit", "--jq", ".resources.core.remaining"], capture_output=True, text=True)
    left = r.stdout.strip() if not r.returncode and r.stdout.strip().isdigit() else "unread"
    print(f"{name}: QUOTA-METER-2: {left} API calls left at the start of the run")
    return left


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") and os.environ.get("GH_TOKEN"):
        meter(sys.argv[1])
    sys.exit(main(sys.argv[1]))
