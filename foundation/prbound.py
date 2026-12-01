# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""PR-BOUND-1 (2026-11-26): no pull request stays open for hours. Rowan: "Why are PRs open for 10 hours? (or even 1 hour!?)".
Root cause: the lane labelled a conflicted or failed session PR and waited for the executor, whose model calls were all failing, and nothing
bounded the wait. This runs model-free from the lane after its merge pass:
  --apply  closes a PR whose `conflict` label is older than conflict_min or whose `ci-failed` label is older than failed_min,
           with a comment that names the reason; the branch is kept, so nothing is lost, and the row goes to ops/prbound.jsonl.
  --check  exits 1 while any open PR is older than max_open_h (detector `pr-age-bound`, failure mode fm-pr-stale).
PR-BOUND-4 (2026-12-01): a ci-failed or conflict label also closes on its FIRST application age (episode_cap_min), because the lane clears the label on a momentarily green head and every re-application restarted the clock. A PR labelled `hold` is never closed. Read failures are unmeasured, never passed.
PR-NEVER-LOSE-1 (2026-11-27): #2615 was closed on a `conflict` label that was already stale (the branch merged cleanly). The label is only a candidate: the close goes through
foundation/prsafe.safe_close, which re-reads the pull request live, refuses to close anything mergeable, tries update-branch, and pins the head under refs/archive first.
PR-BOUND-3 (2026-11-27): the clock is the condition's, not the pull request's. PR-BOUND-2 counted minutes since the pull request opened, so one open for 31 minutes was
closed on the first pass that saw a conflict: #2686 was closed 17 seconds after main moved under it, with the reason "unresolved for 90 min". The age is now minutes since
the label was last put on (the lane adds it once per episode and removes it when the condition clears, so its own comments cannot refresh it). A label whose time cannot
be read is unmeasured and never closes anything."""
import json, os, sys, time
from . import prsafe
from datetime import datetime, timezone
CONF = {"conflict_min": 30, "failed_min": 60, "max_open_h": 2, "episode_cap_min": 240}
def _age_min(ts, now): return (now - datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()) / 60
BOUNDS = (("conflict", "conflict_min", "merge conflict with main unresolved for {} min"), ("ci-failed", "failed_min", "a failing check unrepaired for {} min"))
def since(repo, n, api=None, pages=5, first=False):
    """When each bounded label was last put on this pull request: {label: time}. Issue events come oldest first, so the last one read wins."""
    api, out = api or prsafe.gh_api, {}
    for page in range(1, pages + 1):
        ev = api(f"repos/{repo}/issues/{n}/events?per_page=100&page={page}")
        for e in ev:
            if e.get("event") == "labeled" and (e.get("label") or {}).get("name") in ("conflict", "ci-failed"):
                out[e["label"]["name"]] = e["created_at"]
                if first: out.setdefault("first:" + e["label"]["name"], e["created_at"])  # PR-BOUND-4: the first time, which a lane unlabel/relabel cycle cannot reset
        if len(ev) < 100: break
    return out
def read(prs, now=None, conf=CONF):
    """prs: [{number, createdAt, updatedAt, labels:[{name}], since:{label: time}}] -> (to_close [(n, reason)], stale [(n, hours)])."""
    now = now or time.time(); close, stale = [], []
    for p in prs:
        labels = {l["name"] for l in p.get("labels", [])}
        if "hold" in labels: continue
        for lab, key, why in BOUNDS:  # PR-BOUND-3: the first bounded label it carries decides, on that label's own clock
            if lab in labels:
                at = (p.get("since") or {}).get(lab)
                first = (p.get("since") or {}).get("first:" + lab)
                if at and _age_min(at, now) >= conf[key]: close.append((p["number"], why.format(int(_age_min(at, now)))))
                elif first and _age_min(first, now) >= conf["episode_cap_min"]:  # PR-BOUND-4: the lane clears the label when a head looks green and the next check puts it back, so the per-label clock restarts forever (#2895, #2922, #2924, #3054 sat 1-3 days)
                    close.append((p["number"], f"a failing check first seen {int(_age_min(first, now))} min ago, never repaired (label cleared and re-applied {lab})"))
                break
        h = _age_min(p["createdAt"], now) / 60
        if h >= conf["max_open_h"]: stale.append((p["number"], round(h, 1)))
    return close, stale
def base_guard(close, n_open):
    """RED-CLOSE-2: when at least 3 pull requests and half of all open ones are past the failing-check bound together, the cause is main
    (2026-12-01: a ledger row on main failed `foundation` on every open pull request). Those closes are held; conflict closes still go."""
    red = [c for c in close if "failing check" in c[1]]
    if len(red) >= 3 and len(red) * 2 >= n_open: return [c for c in close if c not in red], red
    return close, []
def main(argv):
    repo = os.environ.get("GITHUB_REPOSITORY", "ultrastable/ultrastable")
    try:
        raw = prsafe.gh_api(f"repos/{repo}/pulls?state=open&per_page=100")  # REST: `gh pr list` needs GraphQL, which cloud sessions refuse
        prs = [{"number": p["number"], "createdAt": p["created_at"], "updatedAt": p["updated_at"], "labels": p.get("labels", [])} for p in raw]
    except Exception as e:
        print(json.dumps({"state": "unmeasured", "error": str(e)})); return 1
    unread = []
    for p in prs:  # one events read per labelled pull request; an unreadable one is unmeasured, so it is not closed on a guess
        if {l["name"] for l in p["labels"]} & {"conflict", "ci-failed"}:
            try: p["since"] = since(repo, p["number"], first=True)
            except Exception as e: unread.append(p["number"]); print(f"#{p['number']} label time unmeasured: {e}")
    close, stale = read(prs)
    close, held = base_guard(close, len(prs))
    if held: print(f"RED-CLOSE-2: {len(held)} of {len(prs)} open pull requests are red at once, which points at main, not at them; none closed for a failing check this pass")
    if "--apply" in argv:
        for n, why in close:
            try:
                r = prsafe.safe_close(repo, n, why)
                if r["closed"]:
                    with open("ops/prbound.jsonl", "a") as fh:
                        fh.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "pr": n, "reason": why, "ref": r.get("ref")}) + "\n")
                    print(f"#{n} closed: {why} (head pinned at {r.get('ref')})")
                else:
                    print(f"#{n} kept open: {r['reason']}")
            except Exception as e:
                print(f"#{n} close failed: {e}")
    print(json.dumps({"open": len(prs), "closable": [n for n, _ in close], "stale": stale, "unmeasured": unread}))
    return 1 if "--check" in argv and stale else 0
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
