"""DRAIN-FLEET-1: open issues and open PRs, per repository, across the whole fleet. The target is 0 and 0.

  python3 -m foundation drainwatch            counts per repo in github/org-settings.json; exit 1 while any count is above 0
  python3 -m foundation drainwatch --json     the same as JSON (consumed by the lane and the criticality tick)
SELF-RESOLVE-1 (Rowan, 2026-11-28: "An Ultrastable system shall always resolve it's own issues and merge its own PRs automatically and timely."):
  python3 -m foundation drainwatch --sla      every open issue and PR with its age, the bound that applies and a verdict (within, breached, unmeasured) with the cause
  python3 -m foundation drainwatch --check    exit 1 while any item is past its bound or any repository is unmeasured
  python3 -m foundation drainwatch --remediate  files ONE tracked docs/issues item (OL-SLA-<repo>-<n>) per breach; idempotent, closes nothing
  python3 -m foundation drainwatch --within OWNER/REPO#N   the filed item's closing probe: exit 0 once that issue or PR is closed, merged or back inside its bound
The bound is doctrine/balance.json sla_days for an issue (p0 2, p1 7, otherwise 14 days) and foundation/prbound.py max_open_h for a pull request.
A repository that cannot be read is reported as unmeasured, never as 0. Pure logic: summarize(), classify().
"""
from __future__ import annotations
import json, re, subprocess, sys, time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def repos(root=REPO) -> list[str]:
    """The repositories in github/org-settings.json plus every registered tenant (doctrine/tenant-repos.json). Measured 2026-11-28: base-rates,
    open-questions and did-it-work were in the registry but not in org-settings, so 14 Base Rates issues sat open for days inside a fleet
    that read as drained; the registry is the source of what exists, so a tenant is measured the day it is registered."""
    root = Path(root)
    out = set(json.loads((root / "github/org-settings.json").read_text(encoding="utf-8"))["repos"])
    p = root / "doctrine/tenant-repos.json"
    if p.is_file():
        out |= {t["repo"] for t in json.loads(p.read_text(encoding="utf-8")).get("tenants", {}).values() if t.get("repo") and t.get("state") != "retired"}
    return sorted(out)


def gh_list(path: str):
    p = subprocess.run(["gh", "api", "--paginate", path], capture_output=True, text=True, timeout=120)
    if p.returncode:
        return None
    out = []
    for chunk in p.stdout.replace("][", "]\n[").splitlines():
        if chunk.strip():
            out += json.loads(chunk)
    return out


def summarize(raw: dict) -> dict:
    """raw: {repo: {"issues": list|None, "pulls": list|None}} -> per-repo counts and fleet totals."""
    rows, tot, unmeasured = {}, {"open_issues": 0, "open_prs": 0}, []
    for r, d in raw.items():
        if d["issues"] is None or d["pulls"] is None:
            unmeasured.append(r); continue
        issues = [i for i in d["issues"] if "pull_request" not in i]
        rows[r] = {"open_issues": len(issues), "open_prs": len(d["pulls"])}
        for k in tot:
            tot[k] += rows[r][k]
    return {"repos": rows, "fleet": tot, "unmeasured": unmeasured, "drained": tot == {"open_issues": 0, "open_prs": 0} and not unmeasured}


def measure(root=REPO, fetch=gh_list) -> dict:
    return summarize({r: {"issues": fetch(f"repos/{r}/issues?state=open&per_page=100"), "pulls": fetch(f"repos/{r}/pulls?state=open&per_page=100")} for r in repos(root)})


def _age_h(ts, now) -> float:
    return (now - datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()) / 3600


def bound_h(item: dict, kind: str, root=REPO) -> float:
    """The time an item may stay open: a pull request is bounded by prbound's max_open_h; an issue by doctrine/balance.json sla_days for its priority label."""
    if kind == "pr":
        from . import prbound
        return float(prbound.CONF["max_open_h"])
    days = json.loads((Path(root) / "doctrine/balance.json").read_text(encoding="utf-8"))["sla_days"]
    names = {(lab.get("name") if isinstance(lab, dict) else lab) for lab in item.get("labels", [])}
    for p in ("p0", "p1"):
        if p in names:
            return days[p] * 24.0
    return days["default"] * 24.0


def cause(item: dict, kind: str) -> str:
    """Why an item is still open, read from what the list payload carries: the first reason that applies."""
    names = {(lab.get("name") if isinstance(lab, dict) else lab) for lab in item.get("labels", [])}
    if "hold" in names:
        return "held"
    if kind == "pr":
        if item.get("draft"):
            return "draft"
        if "conflict" in names or item.get("mergeable_state") == "dirty":
            return "conflict"
        if "ci-failed" in names or item.get("mergeable_state") in ("blocked", "unstable"):
            return "red check"
        return "waiting on the lane"
    if "queue" not in names and "work" not in names:
        return "no loop owns it"
    return "open work"


def classify(raw: dict, now=None, root=REPO) -> dict:
    """raw as summarize(): -> {"items": [{repo, kind, number, title, age_h, bound_h, verdict, cause}], "unmeasured": [...], "breached": int}."""
    now = time.time() if now is None else now
    items, unmeasured = [], []
    for repo, d in sorted(raw.items()):
        if d["issues"] is None or d["pulls"] is None:
            unmeasured.append(repo); continue
        rows = [(i, "issue") for i in d["issues"] if "pull_request" not in i] + [(p, "pr") for p in d["pulls"]]
        for it, kind in rows:
            try:
                age = _age_h(it["created_at"], now)
            except (KeyError, ValueError, TypeError):
                items.append({"repo": repo, "kind": kind, "number": it.get("number"), "title": it.get("title", ""), "verdict": "unmeasured", "cause": "created_at unreadable"})
                continue
            b = bound_h(it, kind, root)
            items.append({"repo": repo, "kind": kind, "number": it.get("number"), "title": it.get("title", ""), "age_h": round(age, 1), "bound_h": b,
                          "verdict": "breached" if age > b else "within", "cause": cause(it, kind)})
    return {"items": items, "unmeasured": unmeasured, "breached": sum(1 for i in items if i["verdict"] == "breached")}


def measure_sla(root=REPO, fetch=gh_list, now=None) -> dict:
    raw = {r: {"issues": fetch(f"repos/{r}/issues?state=open&per_page=100"), "pulls": fetch(f"repos/{r}/pulls?state=open&per_page=100")} for r in repos(root)}
    return classify(raw, now, root)


def remediate(res: dict, root=REPO) -> list[str]:
    """One tracked item per breach: owner, trigger, closing probe (the same reading). Idempotent; it files, it never closes anything.
    Prefix, owner, labels and workstream come from doctrine/self-resolve.json."""
    cfg = json.loads((Path(root if (Path(root) / "doctrine/self-resolve.json").exists() else REPO) / "doctrine/self-resolve.json").read_text(encoding="utf-8"))
    out = []
    for i in res["items"]:
        if i["verdict"] != "breached":
            continue
        ref = f"{i['repo']}#{i['number']}"
        iid = cfg["item_prefix"] + "-" + re.sub(r"[^A-Za-z0-9]+", "-", f"{i['repo'].split('/')[1]}-{i['number']}")
        p = Path(root) / "docs/issues" / f"{iid}.json"
        if p.exists():
            continue
        what = "pull request" if i["kind"] == "pr" else "issue"
        probe = f"cmd:python3 -m foundation drainwatch --within {ref}"
        body = (f"**Owner:** {cfg['owner']}\n**Trigger:** SELF-RESOLVE-1: {what} {ref} is past its bound ({i['age_h']} h open, bound {i['bound_h']} h)\n**Done check:** {probe}\n**Status:** open\n\n"
                f"SELF-RESOLVE-1: an Ultrastable system resolves its own issues and merges its own pull requests automatically and in time. {what.capitalize()} {ref} ({i['title']}) "
                f"is open for {i['age_h']} h against a bound of {i['bound_h']} h. Cause read from GitHub: {i['cause']}. Fix the cause in code so the loop that owns it closes it "
                "(merge it, carry it onto main, or close it as superseded with evidence); do not wait for a person.\n\n"
                f"**Prediction:** open_breaches <= 0 within 24 h\n**Out of scope:** closing it without evidence; changing what it does.\n\n"
                f"**Closing probe:** `python3 -m foundation drainwatch --within {ref}` exits 0 once the {what} is closed or merged, or is back inside its bound.\n\nsize: S\n")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"id": iid, "title": f"{iid}: {what} {ref} is past its bound ({i['cause']})"[:200], "body": body, "labels": cfg["labels"],
                                 "milestone": "Now", "workstream": cfg["workstream"]}, indent=2) + "\n", encoding="utf-8")
        out.append(iid)
    return out


def within(ref: str, root=REPO, fetch=gh_list, now=None) -> bool:
    """--within OWNER/REPO#N: true once the item is closed or merged (it is no longer in the open lists) or is inside its bound. Unreadable is false."""
    repo, _, n = ref.partition("#")
    res = measure_sla(root, fetch, now)
    if repo in res["unmeasured"]:
        return False
    for i in res["items"]:
        if i["repo"] == repo and str(i["number"]) == n:
            return i["verdict"] == "within"
    return True


def main(argv) -> int:
    if argv[:1] == ["--within"]:
        ok = within(argv[1]); print("within bound or closed" if ok else "breached or unreadable"); return 0 if ok else 1
    if {"--sla", "--check", "--remediate"} & set(argv):
        res = measure_sla()
        if "--remediate" in argv:
            print("filed: " + ", ".join(remediate(res) or ["none"]))
        if "--json" in argv:
            print(json.dumps(res, indent=1))
        else:
            for i in res["items"]:
                print(f"{i['repo']}#{i['number']} {i['kind']} {i['verdict']}: open {i.get('age_h', '?')} h, bound {i.get('bound_h', '?')} h, {i['cause']}")
            for r in res["unmeasured"]:
                print(f"{r}: unmeasured (read failed)")
            print(f"fleet: breached={res['breached']} unmeasured={len(res['unmeasured'])} open={len(res['items'])}")
        return 0 if not res["breached"] and not res["unmeasured"] else (1 if "--remediate" not in argv else 0)
    s = measure()
    if "--json" in argv:
        print(json.dumps(s, indent=1))
    else:
        for r, c in s["repos"].items():
            print(f"{r}: open_issues={c['open_issues']} open_prs={c['open_prs']}")
        for r in s["unmeasured"]:
            print(f"{r}: unmeasured (read failed)")
        print(f"fleet: open_issues={s['fleet']['open_issues']} open_prs={s['fleet']['open_prs']} drained={s['drained']}")
    return 0 if s["drained"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
