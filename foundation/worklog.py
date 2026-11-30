# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""WORK-RECORD-1: one canonical, server-side record of every piece of work. Ultrastable is the foundation for any autonomous system.

A chat thread or code-agent session can vanish at any time. Every request from the owner, and every task a session or loop starts, is a
GitHub issue in ultrastable/ultrastable with the label `work`. The issue body carries one JSON record between markers, so code reads it:
goal, owner, state, done (a done check), prs, next (the next step), heartbeat (UTC). Issues are the store because they are server-side,
reviewable, survive any session, and the lane, executor and planner (/api/plans) already read GitHub.

  python3 -m foundation worklog start --goal G --owner O --done D [--next N] [--pr URL] [--ref ID]   open a record; prints its number
  python3 -m foundation worklog beat N [--next N] [--pr URL] [--state S]                             heartbeat / progress
  python3 -m foundation worklog finish N --evidence E                                               close with evidence
  python3 -m foundation worklog list [--json] [--plans]                                             open work, from the store alone; --plans joins /api/plans
  python3 -m foundation worklog reap [--apply] [--hours H] [--file]                                 finish or re-dispatch silent records; --file escalates overdue `resume` ones
  python3 -m foundation worklog backfill [--apply]                                                  file doctrine/work-backfill.json once
  python3 -m foundation worklog --check                                                             instructions and loop are wired

reap: a record whose heartbeat is older than `stale_hours` (doctrine/worklog.json) is first read against its done check: a machine probe that passes, or
every named pull request merged, finishes it with that evidence. Otherwise it gets the label `resume` and `queue`, its owner becomes `server-lane`, and a
comment carries the next step, so the executor picks it up where it stopped instead of starting over. `resume` is a hand-over, not a place to stay: past
`resume_hours` a record whose check still fails becomes a docs/issues item (Q-WORK-N) that DISPOSE-1 owns, and the issue loop reads the record's
`Closing probe:` line like any other issue (ISSUE-LOOP-1).
"""
from __future__ import annotations
import datetime as dt, json, os, re, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CFG = "doctrine/worklog.json"
GH_REPO = "ultrastable/ultrastable"
BEGIN, END = "<!-- work-record", "work-record -->"
STATES = ("open", "active", "waiting", "resume", "done")


def cfg(root=REPO) -> dict:
    return json.loads((Path(root) / CFG).read_text(encoding="utf-8"))


def now_iso(now=None) -> str:
    return (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def render(rec: dict) -> str:
    # WORKLOG-PARTIAL-1 (measured 2026-11-30): a record with no goal raised KeyError here, inside reap, on every run: 20 of 20 worklog runs in
    # an hour failed and no stalled work was resumed. A field a record lacks is shown as "-"; the record itself is written back unchanged.
    g = lambda k: rec.get(k) or "-"
    human = (f"**Goal:** {g('goal')}\n\n**Done when:** {g('done')}\n\n**Next step:** {g('next')}\n\n"
             f"**Owner:** {g('owner')} · **State:** {g('state')} · **Heartbeat:** {g('heartbeat')}\n")
    if rec.get("prs"):
        human += "\n**PRs:** " + ", ".join(rec["prs"]) + "\n"
    if probe_of(rec.get("done")):
        human += f"\n**Closing probe:** {rec['done']}\n"  # ISSUE-LOOP-1 reads this line, so a record whose done check passes is closed by a loop, not left for a session
    return human + f"\n{BEGIN}\n{json.dumps(rec, indent=1, sort_keys=True)}\n{END}\n"


def probe_of(done):
    """The machine probe in a record's `done` text (file:, grep:, cmd: or GET url expect "text"), or None while it is prose."""
    from . import issueloop
    return issueloop.parse_probe("Done check: " + (done or ""))


def parse(body: str) -> dict | None:
    m = re.search(re.escape(BEGIN) + r"\s*(\{.*?\})\s*" + re.escape(END), body or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def _gh(*a, inp=None) -> tuple[int, str]:
    r = subprocess.run(["gh", *a], capture_output=True, text=True, encoding="utf-8", timeout=60, input=inp)
    return r.returncode, r.stdout if r.returncode == 0 else r.stdout + r.stderr


def new_record(goal, owner, done, nxt="", prs=None, ref="", now=None, plan="") -> dict:
    return {"v": 1, "goal": goal, "owner": owner, "state": "active", "done": done, "next": nxt, "prs": list(prs or []),
            "ref": ref, "plan": plan, "started": now_iso(now), "heartbeat": now_iso(now)}


def fetch_plans(url, fetch=None) -> list[dict] | None:
    """The planner's /api/plans (PLAN-1). None means unreachable: unmeasured, never an empty list."""
    import urllib.request
    try:
        if fetch:
            body = fetch(url)
        else:
            req = urllib.request.Request(url, headers={"user-agent": "ultrastable-worklog"})
            with urllib.request.urlopen(req, timeout=20) as r:
                body = r.read().decode("utf-8")
        j = json.loads(body)
    except Exception as e:  # noqa: BLE001 - recorded, reported as unmeasured
        print(f"plans unmeasured: {url}: {e}", file=sys.stderr)
        return None
    return j.get("plans", j) if isinstance(j, dict) else j


def link_plans(rows: list[dict], plans: list[dict] | None) -> list[dict]:
    """Attach each record to its plan: by the record's `plan` id, or by a plan task whose item_id is the record's ref or #number."""
    if plans is None:
        for r in rows:
            r["plan_status"] = "unmeasured"
        return rows
    by_id, by_item = {}, {}
    for p in plans:
        by_id[str(p.get("id"))] = p
        for t in p.get("tasks", []) or []:
            by_item[str(t.get("item_id"))] = p
    for r in rows:
        p = by_id.get(str(r.get("plan") or "")) or by_item.get(str(r.get("ref") or "")) or by_item.get(f"#{r['number']}") \
            or by_item.get(str(r["number"]))
        r["plan"], r["plan_status"] = (p.get("id"), p.get("status")) if p else (r.get("plan") or "", "none")
    return rows


def open_records(gh=_gh) -> list[dict]:
    rc, out = gh("api", f"repos/{GH_REPO}/issues?labels=work&state=open&per_page=100", "--paginate", "--jq", ".[]")
    if rc:
        raise RuntimeError("store unreadable: " + out.strip()[:300])
    rows = []
    for line in (out or "").splitlines():
        if not line.strip():
            continue
        i = json.loads(line)
        if "pull_request" in i:
            continue
        i["url"] = i.get("html_url", i.get("url"))
        rec = parse(i.get("body", "")) or {}
        rows.append({"number": i["number"], "title": i["title"], "url": i["url"], **rec,
                     "malformed": not rec})
    return rows


def stale(rows: list[dict], hours: float, now=None) -> list[dict]:
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for r in rows:
        if r.get("state") in ("done", "resume", "waiting"):
            continue
        try:
            hb = dt.datetime.strptime(r.get("heartbeat", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            out.append(r); continue
        if (now - hb).total_seconds() > hours * 3600:
            out.append(r)
    return out


def resume_overdue(rows: list[dict], hours: float, now=None) -> list[dict]:
    """Records handed back to the server lane (state `resume`) that nobody finished inside `hours`: `resume` is a hand-over, never a place to stay."""
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for r in rows:
        if r.get("state") != "resume":
            continue
        try:
            hb = dt.datetime.strptime(r.get("heartbeat", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            out.append(r); continue
        if (now - hb).total_seconds() > hours * 3600:
            out.append(r)
    return out


PR_REF = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)|(?<![\w/.-])([\w.-]+/[\w.-]+)#(\d+)\b")


def pr_refs(rec: dict) -> list[tuple[str, int]]:
    """Pull requests a record names, in its `prs` list or its done text: full URLs or OWNER/REPO#N."""
    text = " ".join(str(x) for x in rec.get("prs") or []) + " " + str(rec.get("done") or "")
    seen, out = set(), []
    for m in PR_REF.finditer(text):
        ref = (m.group(1) or m.group(3), int(m.group(2) or m.group(4)))
        if ref not in seen:
            seen.add(ref); out.append(ref)
    return out


def pr_merged(repo: str, n: int, gh=_gh) -> bool | None:
    """True when the pull request is merged, False when open or closed unmerged, None when unreadable (unmeasured, never a pass)."""
    rc, out = gh("api", f"repos/{repo}/pulls/{n}", "--jq", '.merged_at // ""')
    return None if rc else bool(out.strip())


def satisfied(rec: dict, gh=_gh, root=REPO, evaluate=None) -> tuple[bool, str]:
    """Is the record's done check already true? A machine probe in `done` is authoritative (the issue loop's grammar, ISSUE-LOOP-1); with a prose `done`,
    the work is done when every pull request the record names is merged. An unreadable reading is not a pass."""
    from . import issueloop
    if probe_of(rec.get("done")):
        v, e = (evaluate or issueloop.evaluate)(GH_REPO, {"body": "Done check: " + str(rec["done"])}, root)
        return v == "pass", f"done check {v}: {e}"
    refs = pr_refs(rec)
    if not refs:
        return False, "no machine probe and no pull request to read"
    states = [(r, n, pr_merged(r, n, gh)) for r, n in refs]
    if all(m is True for _, _, m in states):
        return True, "every pull request the record names is merged: " + ", ".join(f"{r}#{n}" for r, n, _ in states)
    return False, "pull requests not all merged: " + ", ".join(f"{r}#{n}={'merged' if m else 'unread' if m is None else 'open'}" for r, n, m in states)


def file_item(root, rec: dict, why: str) -> str | None:
    """A record that stayed in `resume` past `resume_hours` with a failing check becomes a docs/issues item, so DISPOSE-1 owns its disposition. Idempotent."""
    n = rec["number"]
    p = Path(root) / "docs/issues" / f"Q-WORK-{n}.json"
    if p.exists():
        return None
    probe = rec.get("done") if probe_of(rec.get("done")) else f"cmd:python3 -m foundation issueloop --closed {GH_REPO}#{n}"
    body = (f"**Owner:** executor\n**Trigger:** worklog reap: #{n} stayed in `resume` past resume_hours\n**Done check:** {probe}\n**Status:** open\n\n"
            f"WORK-RECORD-1: work record #{n} ({rec.get('goal') or rec.get('title') or ''}) was handed to the server lane and nobody finished it. {why}. "
            f"Next step it recorded: {rec.get('next') or '-'}.\n\nsize: S\n")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"id": f"Q-WORK-{n}", "title": f"Q-WORK-{n}: {rec.get('goal') or rec.get('title') or 'work record'}"[:200], "body": body,
                             "labels": ["p2", "agent-ready"], "milestone": "Now", "workstream": "Issues"}, indent=2) + "\n", encoding="utf-8")
    return f"Q-WORK-{n}"


def _api(gh, method, path, payload):
    return gh("api", "-X", method, f"repos/{GH_REPO}/{path}", "--input", "-", inp=json.dumps(payload))


def _edit(n, rec, gh, add=()):
    rc, out = _api(gh, "PATCH", f"issues/{n}", {"body": render(rec)})
    if not rc and add:
        rc, out = _api(gh, "POST", f"issues/{n}/labels", {"labels": list(add)})
    return rc, out


def start(goal, owner, done, nxt="", prs=None, ref="", gh=_gh, plan="") -> str:
    rec = new_record(goal, owner, done, nxt, prs, ref, plan=plan)
    rc, out = _api(gh, "POST", "issues", {"title": goal[:120], "labels": ["work"], "body": render(rec)})
    if rc:
        raise RuntimeError(out)
    return json.loads(out).get("html_url", out.strip())


def _get(n, gh):
    rc, out = gh("api", f"repos/{GH_REPO}/issues/{n}")
    if rc:
        raise RuntimeError(out)
    rec = parse(json.loads(out)["body"])
    if not rec:
        raise RuntimeError(f"#{n} has no work record")
    return rec


def beat(n, nxt=None, pr=None, state=None, gh=_gh, plan=None) -> None:
    rec = _get(n, gh)
    if plan:
        rec["plan"] = plan
    rec["heartbeat"] = now_iso()
    if nxt:
        rec["next"] = nxt
    if pr and pr not in rec["prs"]:
        rec["prs"].append(pr)
    if state:
        assert state in STATES, state
        rec["state"] = state
    rc, out = _edit(n, rec, gh)
    if rc:
        raise RuntimeError(out)


def finish(n, evidence, gh=_gh) -> None:
    rec = _get(n, gh)
    rec.update(state="done", heartbeat=now_iso(), evidence=evidence)
    _edit(n, rec, gh)
    _api(gh, "POST", f"issues/{n}/comments", {"body": "Done. Evidence: " + evidence})
    rc, out = _api(gh, "PATCH", f"issues/{n}", {"state": "closed", "state_reason": "completed"})
    if rc:
        raise RuntimeError(out)


def reap(apply=False, hours=None, gh=_gh, root=REPO, out=None, now=None, file=False) -> list[int]:
    """Hand silent records back to the server lane, but first read their done check: a record whose check already passes (or whose pull requests are all merged)
    is finished with that evidence, not re-dispatched. `resume` is not terminal: past `resume_hours` a record whose check still fails is escalated to a docs/issues
    item (`file`), which DISPOSE-1 owns. `out` collects {finished, resumed, escalated}. Returns the numbers of the silent records, as before."""
    c = cfg(root)
    hours = hours or c["stale_hours"]
    rows = open_records(gh)
    hit, over = stale(rows, hours, now), resume_overdue(rows, c.get("resume_hours", 24), now)
    out = out if out is not None else {}
    for k in ("finished", "resumed", "escalated"):
        out.setdefault(k, [])
    for r in hit + over:
        n = r["number"]
        ok, ev = satisfied(r, gh, root)
        if ok:
            out["finished"].append(n)
            if apply:
                finish(n, ev, gh)
            continue
        if r in over:
            out["escalated"].append(n)
            if apply and file:
                file_item(root, r, ev)
            continue
        out["resumed"].append(n)
        if not apply:
            continue
        rec = {k: r[k] for k in ("v", "goal", "owner", "state", "done", "next", "prs", "ref", "plan", "started", "heartbeat") if k in r}
        prev = rec.get("owner", "?")
        rec.update(state="resume", owner="server-lane", heartbeat=now_iso())
        try:  # WORKLOG-PARTIAL-1: one record that cannot be written back is named and skipped; the records after it are still resumed
            _edit(n, rec, gh, add=("resume", "queue"))
            _api(gh, "POST", f"issues/{n}/comments", {"body":
               f"Owner `{prev}` went silent for over {hours} h. Re-dispatched to the server lane to resume from: {rec.get('next') or 'the done check'}."})
        except Exception as e:  # recorded in the result, never swallowed
            out["resumed"].remove(n)
            out.setdefault("errors", []).append(f"#{n}: {type(e).__name__}: {e}"[:200])
    return [r["number"] for r in hit]


def backfill(apply=False, gh=_gh, root=REPO) -> list[str]:
    items = json.loads((Path(root) / "doctrine/work-backfill.json").read_text(encoding="utf-8"))["items"]
    have = {r.get("ref") for r in open_records(gh)} if apply else set()
    made = []
    for it in items:
        if it["ref"] in have:
            continue
        made.append(start(it["goal"], it.get("owner", "server-lane"), it["done"], it.get("next", ""), it.get("prs"), it["ref"], gh)
                    if apply else it["ref"])
    return made


def check(root=REPO) -> list[str]:
    bad = []
    c = cfg(root)
    for f in c["instruction_files"]:
        p = Path(root) / f
        if not p.is_file() or "WORK-RECORD-1" not in p.read_text(encoding="utf-8"):
            bad.append(f"{f}: missing WORK-RECORD-1 (sessions must write start/finish to the work store)")
    wf = Path(root) / ".github/workflows/worklog.yml"
    if not wf.is_file() or "worklog reap --apply" not in wf.read_text(encoding="utf-8"):
        bad.append("worklog.yml does not run the reap loop")
    return bad


def main(argv=None) -> int:
    a = list(argv if argv is not None else sys.argv[1:])

    def opt(k, d=None):
        return a[a.index(k) + 1] if k in a else d
    if "--check" in a:
        bad = check(); print("worklog ok" if not bad else "\n".join(bad)); return 1 if bad else 0
    cmd = a[0] if a else "list"
    if cmd == "start":
        print(start(opt("--goal"), opt("--owner", os.environ.get("CLAUDE_SESSION", "agent")), opt("--done"), opt("--next", ""),
                    [opt("--pr")] if "--pr" in a else [], opt("--ref", ""), plan=opt("--plan", ""))); return 0
    if cmd == "beat":
        beat(a[1], opt("--next"), opt("--pr"), opt("--state"), plan=opt("--plan")); return 0
    if cmd == "finish":
        finish(a[1], opt("--evidence", "")); return 0
    if cmd == "reap":
        out: dict = {}
        stale_n = reap("--apply" in a, float(opt("--hours")) if "--hours" in a else None, out=out, file="--file" in a)
        print(json.dumps({"stale": stale_n, **out})); return 0
    if cmd == "backfill":
        print(json.dumps({"filed": backfill("--apply" in a)})); return 0
    rows = open_records()
    if "--plans" in a:
        rows = link_plans(rows, fetch_plans(cfg()["plans_url"]))
    if "--json" in a:
        print(json.dumps(rows, indent=1)); return 0
    for r in rows:
        print(f"#{r['number']:<5} {r.get('state','?'):<7} {r.get('owner','?')[:18]:<18} {r.get('heartbeat','?')}  {r['title']}"
              + (f"  [plan {r.get('plan') or '-'}: {r['plan_status']}]" if "plan_status" in r else "") + "\n"
              f"       next: {r.get('next') or '-'}")
    print(f"{len(rows)} open work records")
    return 0


if __name__ == "__main__":
    sys.exit(main())
