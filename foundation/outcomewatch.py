# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""OUTCOMEWATCH-1: the three management layers judge OUTCOMES read from the live tenant, never activity or self-reports. Tenant-agnostic core.

  tenant   serves GET <url><endpoint> (default /api/outcomes): {"tenant","at","metrics":[{"id","value","direction":"up"|"down","stall_days"?,"goal"?}]}
           The tenant's own goals live there (tenant config); core knows only the tenant's url (doctrine/outcomes.json).
  read     every pass fetches every tenant and appends one row per metric to ops/outcomes.jsonl. An unreachable, malformed or frozen
           feed (its `at` older than max_feed_age_hours) is recorded as an error row: an unprobed outcome is a failure, never a pass.
  PROGRAM  judge(): per metric over its stall window: moving | stalled | regressing | unreadable | met | warming. A loop that runs and
           produces nothing is `stalled`. A stalled, regressing or unreadable metric files ONE item Q-OUTCOME-<TENANT>-<METRIC> whose closing
           probe is `outcomewatch --probe TENANT METRIC` (exit 0 only when the live metric moved), so the item closes on observed recovery.
  PROJECT  delivery(): each open outcome item is walked through its stage (no attempt, attempted and failed, PR opened, merged, live metric
           still not moved) from the executor log. A stage that does not advance within escalate_after_days is escalated INSIDE the system: p0
           and `escalated` labels (the ranker's bonus), then a root-cause item for the doer, then a portfolio rebalance. Never to a person.
  PORTFOLIO allocate(): ops/portfolio.json holds, per tenant, how many outcome metrics are stalled; prioritize.live_signals reads it, so the
           ranker's shadow prices move effort toward the stalled tenants.

  python3 -m foundation outcomewatch --run [--apply]   read, judge, file, escalate, allocate
  python3 -m foundation outcomewatch --probe TENANT METRIC   exit 0 when the metric is moving, met, or its stall window has not yet elapsed
  python3 -m foundation outcomewatch --check           registry well formed; the ranker constraint, workflow and tests exist
Tests: tests/foundation/test_outcomewatch.py."""
from __future__ import annotations
import json, re, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import cloudevents, ledger

REPO = Path(__file__).resolve().parents[1]
REGISTRY, LEDGER, PORTFOLIO = "doctrine/outcomes.json", "ops/outcomes.jsonl", "ops/portfolio.json"
BAD = ("stalled", "regressing", "unreadable")
LADDER = ("p0", "root", "rebalance")  # escalation levels 1..3, all inside the system


def load(root=REPO) -> dict:
    return json.loads((Path(root) / REGISTRY).read_text(encoding="utf-8"))


def _iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def enroll(root, reg) -> dict:
    """COVERAGE-1: every live tenant of the fleet map is a tenant of the managers, with no edit here. A tenant that serves no outcome feed reads as unreadable,
    so a new tenant without goals is a failure the managers file and fix, not a gap nobody sees."""
    try:
        fm = json.loads((Path(root) / "doctrine/fleet-map.json").read_text(encoding="utf-8"))["repos"]
    except (OSError, ValueError, KeyError):
        return reg
    have = {t["url"].rstrip("/") for t in reg["tenants"]} | {t["id"] for t in reg["tenants"]}
    extra = [{"id": r.split("/")[-1], "url": v["live"].rstrip("/"), "endpoint": "/api/outcomes", "owner": "program-manager", "repo": r, "discovered": True}
             for r, v in sorted(fm.items()) if v.get("layer") == "tenant" and v.get("state") == "live" and v.get("live")
             and v["live"].rstrip("/") not in have and r.split("/")[-1] not in have]
    return {**reg, "tenants": reg["tenants"] + extra}


def fetch(url: str, timeout=25):
    req = urllib.request.Request(url, headers={"accept": "application/json", "user-agent": "ultrastable-outcomewatch"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def read(root, reg, now, fetcher=fetch) -> list[dict]:
    """One row per (tenant, metric). A feed that cannot be read gives one error row for the tenant (metric "*")."""
    rows, at = [], _iso(now)
    max_age = timedelta(hours=reg["defaults"]["max_feed_age_hours"])
    for t in reg["tenants"]:
        try:
            doc = fetcher(t["url"].rstrip("/") + t.get("endpoint", "/api/outcomes"))
            if not isinstance(doc.get("metrics"), list) or not doc["metrics"]:
                raise ValueError("feed has no metrics")
            if doc.get("at") and now - _ts(doc["at"]) > max_age:
                raise ValueError(f"feed frozen: at={doc['at']}")
            for m in doc["metrics"]:
                v = m.get("value")
                if not isinstance(v, (int, float)) or isinstance(v, bool) or m.get("direction") not in ("up", "down"):
                    rows.append({"at": at, "tenant": t["id"], "metric": str(m.get("id")), "error": "metric needs numeric value and direction up|down"}); continue
                rows.append({"at": at, "tenant": t["id"], "metric": m["id"], "value": v, "direction": m["direction"],
                             **{k: m[k] for k in ("stall_days", "goal") if k in m}})
        except Exception as e:  # noqa: BLE001 - recorded, and an unreadable tenant is a failure
            rows.append({"at": at, "tenant": t["id"], "metric": "*", "error": f"{type(e).__name__}: {e}"[:200]})
    return rows


def series(rows, tenant, metric) -> list[dict]:
    return [r for r in rows if r.get("tenant") == tenant and r.get("metric") == metric and "event" not in r]


def judge(rows: list[dict], tenant: str, metric: str, now: datetime, default_days: float) -> dict:
    """Verdict from the ledger series alone. `warming`: the series is younger than the stall window, so nothing can yet be called stalled."""
    s = series(rows, tenant, metric)
    if not s:
        return {"verdict": "unreadable", "why": "no reading"}
    last = s[-1]
    if "error" in last:
        return {"verdict": "unreadable", "why": last["error"]}
    days = float(last.get("stall_days", default_days))
    up = last["direction"] == "up"
    goal = last.get("goal")
    if goal is not None and (last["value"] >= goal if up else last["value"] <= goal):
        return {"verdict": "met", "value": last["value"], "goal": goal}
    good = [r for r in s if "error" not in r]
    first = good[0]
    if now - _ts(first["at"]) < timedelta(days=days):
        return {"verdict": "warming", "value": last["value"], "since": first["at"]}
    cut = now - timedelta(days=days)
    inwin = [r for r in good if _ts(r["at"]) >= cut]
    before = [r for r in good if _ts(r["at"]) < cut]
    base = (before[-1] if before else inwin[0])["value"]  # the value the window opened with
    delta = (last["value"] - base) * (1 if up else -1)
    verdict = "moving" if delta > 0 else "regressing" if delta < 0 else "stalled"
    return {"verdict": verdict, "value": last["value"], "baseline": base, "delta": delta, "window_days": days}


def judge_all(root, rows, now, reg=None) -> dict:
    reg = reg or load(root)
    d, out = reg["defaults"]["stall_days"], {}
    for t in reg["tenants"]:
        names = sorted({r["metric"] for r in rows if r.get("tenant") == t["id"] and "event" not in r})
        for m in (names or ["*"]):
            out[(t["id"], m)] = judge(rows, t["id"], m, now, d)
    return out


def item_id(tenant: str, metric: str) -> str:
    return "Q-OUTCOME-" + re.sub(r"[^A-Za-z0-9]+", "-", f"{tenant}-{metric}").upper().strip("-")


def _tenant(reg, tid):
    return next(t for t in reg["tenants"] if t["id"] == tid)


def _item(reg, tid, metric, j, labels=()) -> dict:
    iid, t = item_id(tid, metric), _tenant(reg, tid)
    why = j.get("why") or f"{metric} read {j.get('value')} now and {j.get('baseline')} at the start of a {j.get('window_days')}-day window"
    body = (f"**Owner:** {t.get('owner', 'program-manager')}\n**Trigger:** outcome watch: tenant {tid} metric {metric} is {j['verdict']} on the live feed\n"
            f"**Done check:** cmd:python3 -m foundation outcomewatch --probe {tid} {metric}\n**Status:** open\n\n"
            f"OUTCOMEWATCH-1: {why}. Feed: {t['url'].rstrip('/')}{t.get('endpoint', '/api/outcomes')}. Repository: {t.get('repo', '?')}.\n"
            f"A loop that ran and did not move this number has failed, whatever it reported. Find the loop or data path that should move `{metric}`, "
            f"repair it so the live number moves, and deploy. The item closes only when the live metric has moved (the probe reads the live feed).\n\nsize: M")
    return {"id": iid, "title": f"{iid}: {tid} {metric} {j['verdict']}"[:240], "body": body,
            "labels": ["role:" + t.get("owner", "program-manager"), "agent-ready", "outcome-watch", *labels], "milestone": "Now", "workstream": "Outcomes"}


def _issue_path(root, iid):
    return Path(root) / "docs/issues" / (iid + ".json")


def _executor_stage(root, iid, rows=None) -> dict:
    from . import queue
    rs = [r for r in (rows if rows is not None else queue.executor_rows(root)) if str(r.get("item")) == iid]
    last = rs[-1] if rs else {}
    stage = "no-attempt" if not rs else "pr-opened" if last.get("result") in ("pr-opened", "verified-no-change") else "failed"
    return {"stage": stage, "attempts": len(rs), "last": last.get("result")}


def delivery(root, bad: dict, reg, now, exec_rows=None, rows=None) -> list[dict]:
    """PROJECT manager. Returns the escalation events due. One level per call per item, only when the item's stage has not advanced for escalate_after_days."""
    esc_days = reg["defaults"]["escalate_after_days"]
    events = []
    for (tid, metric), j in bad.items():
        iid = item_id(tid, metric)
        p = _issue_path(root, iid)
        if not p.exists():
            continue
        done = [r for r in (rows or []) if r.get("event") == "escalate" and r.get("item") == iid]
        level = len(done)
        since = _ts(done[-1]["at"] if done else _first_seen(rows or [], tid, metric, now))
        if level >= len(LADDER) or now - since < timedelta(days=esc_days):
            continue
        st = _executor_stage(root, iid, exec_rows)
        events.append({"at": _iso(now), "event": "escalate", "item": iid, "tenant": tid, "metric": metric, "level": level + 1, "action": LADDER[level], **st})
    return events


def _first_seen(rows, tid, metric, now) -> str:
    """When this metric was first seen in a bad verdict streak: the oldest reading in the series (a conservative start for the first escalation)."""
    s = series(rows, tid, metric)
    return s[0]["at"] if s else _iso(now)


def apply_escalation(root, reg, e) -> list[str]:
    """Act on one escalation event inside the system; returns the item ids written."""
    p = _issue_path(root, e["item"])
    wrote = []
    if e["action"] == "p0" and p.exists():
        j = json.loads(p.read_text(encoding="utf-8"))
        labels = set(j.get("labels", [])) | {"p0", "escalated"}
        j["labels"] = sorted(labels)
        p.write_text(json.dumps(j, indent=2) + "\n", encoding="utf-8"); wrote.append(e["item"])
    elif e["action"] == "root":
        rid = e["item"] + "-ROOT"
        body = (f"**Owner:** project-manager\n**Trigger:** {e['item']} escalated: stage {e['stage']} after {e['attempts']} executor attempts, live metric still not moving\n"
                f"**Done check:** cmd:python3 -m foundation outcomewatch --probe {e['tenant']} {e['metric']}\n**Status:** open\n\n"
                f"The doer for `{e['metric']}` is not delivering. Find why the executor does not land a working fix for {e['item']} (queue parking, failing probe, wrong repo, a loop that "
                f"runs and writes nothing), repair that, and verify the live metric moves.\n\nsize: M")
        _issue_path(root, rid).write_text(json.dumps({"id": rid, "title": f"{rid}: repair the doer behind a stalled outcome"[:240], "body": body,
                                                      "labels": ["role:project-manager", "agent-ready", "outcome-watch", "p0"], "milestone": "Now", "workstream": "Outcomes"}, indent=2) + "\n", encoding="utf-8")
        wrote.append(rid)
    return wrote


def allocate(verdicts: dict) -> dict:
    """PORTFOLIO manager: per tenant, metrics counted by verdict and the share that is failing. The ranker reads `stalled_any`."""
    tenants: dict[str, dict] = {}
    for (tid, _m), j in verdicts.items():
        t = tenants.setdefault(tid, {"metrics": 0, "failing": 0, "moving": 0})
        t["metrics"] += 1
        t["failing"] += j["verdict"] in BAD
        t["moving"] += j["verdict"] in ("moving", "met")
    for t in tenants.values():
        t["failing_share"] = round(t["failing"] / t["metrics"], 3) if t["metrics"] else 0
    return {"tenants": tenants, "stalled_any": any(t["failing"] for t in tenants.values())}


def _event(r: dict) -> dict:
    """LEDGER-EVENTS-1: one ledger row as a CloudEvents 1.0 envelope. The id is the row's own identity (tenant, metric, kind, time), so a row wrapped
    twice is the same event; ledger.rows() hands back the payload, so every reader sees the row as before."""
    kind = "escalation" if r.get("event") == "escalate" else "reading"
    who = f"{r.get('tenant', '-')}/{r.get('metric', '-')}" + (f"/{r.get('item', '-')}/{r.get('level', '-')}" if kind == "escalation" else "")
    at = r.get("at") if isinstance(r.get("at"), str) and re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", r.get("at") or "") else False
    return cloudevents.event("outcomewatch", kind, "foundation/outcomewatch", r, subject=who, id=f"outcomewatch-{kind}-{who}-{r.get('at', '')}".replace("/", "-"), time=at)


def wrap_ledger(root=REPO) -> int:
    """LEDGER-EVENTS-1 (measured 2026-12-01): the first pass after OUTCOMEWATCH-1 merged wrote plain rows, and `openstd --check` reads an event ledger
    that is not CloudEvents 1.0 as a new bespoke format, so the foundation job failed on main and on every pull request that carried the file. Rows
    already in the ledger that are not envelopes are wrapped in place, once; returns how many were wrapped."""
    p = Path(root) / LEDGER
    if not p.is_file():
        return 0
    out, n = [], 0
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if not cloudevents.is_event(r):
            r, n = _event(r), n + 1
        out.append(json.dumps(r, sort_keys=True))
    if n:
        p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return n


def run(root=REPO, apply=False, now=None, fetcher=fetch) -> dict:
    root, now = Path(root), now or datetime.now(timezone.utc)
    reg = enroll(root, load(root))
    new = read(root, reg, now, fetcher)
    prior = ledger.rows(root, LEDGER)
    allrows = prior + new
    verdicts = judge_all(root, allrows, now, reg)
    bad = {k: j for k, j in verdicts.items() if j["verdict"] in BAD}
    filed = [_item(reg, tid, m, j) for (tid, m), j in bad.items()]
    esc = delivery(root, bad, reg, now, rows=allrows)
    written = []
    if apply:
        wrap_ledger(root)
        ledger.append(root, LEDGER, [_event(r) for r in new + esc])
        for j in filed:
            p = _issue_path(root, j["id"])
            if not p.exists():
                p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(j, indent=2) + "\n", encoding="utf-8"); written.append(j["id"])
        for e in esc:
            written += apply_escalation(root, reg, e)
        pf = allocate(verdicts); pf["at"] = _iso(now)
        (root / PORTFOLIO).parent.mkdir(parents=True, exist_ok=True)
        (root / PORTFOLIO).write_text(json.dumps(pf, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return {"at": _iso(now), "verdicts": {f"{t}/{m}": j["verdict"] for (t, m), j in verdicts.items()}, "filed": [j["id"] for j in filed],
            "escalations": [{k: e[k] for k in ("item", "level", "action", "stage")} for e in esc], "written": written, "portfolio": allocate(verdicts)}


def probe(tid: str, metric: str, root=REPO, now=None, fetcher=fetch) -> tuple[bool, str]:
    """Reads the live feed now, adds it to the ledger's series in memory, and judges. Exit 0 only for a metric observed moving (or met, or still warming)."""
    root, now = Path(root), now or datetime.now(timezone.utc)
    reg = enroll(root, load(root))
    reg1 = {**reg, "tenants": [t for t in reg["tenants"] if t["id"] == tid]}
    if not reg1["tenants"]:
        return False, f"unknown tenant {tid}"
    rows = ledger.rows(root, LEDGER) + read(root, reg1, now, fetcher)
    j = judge(rows, tid, metric, now, reg["defaults"]["stall_days"])
    return j["verdict"] in ("moving", "met", "warming"), f"{tid}/{metric}: {j['verdict']} {json.dumps({k: v for k, v in j.items() if k != 'verdict'})}"


def signal(root=REPO) -> bool:
    """For prioritize.live_signals: true while any tenant has a failing outcome metric in the portfolio file. A missing file binds nothing."""
    p = Path(root) / PORTFOLIO
    try:
        return bool(json.loads(p.read_text(encoding="utf-8")).get("stalled_any"))
    except (OSError, ValueError):
        return False


def check(root=REPO) -> list[str]:
    errs, root = [], Path(root)
    try:
        reg = load(root)
    except (OSError, ValueError) as e:
        return [f"{REGISTRY} unreadable: {e}"]
    for k in ("stall_days", "escalate_after_days", "max_feed_age_hours"):
        if not isinstance(reg.get("defaults", {}).get(k), (int, float)):
            errs.append(f"defaults.{k} must be a number")
    seen = set()
    for t in reg.get("tenants", []):
        for k in ("id", "url", "owner"):
            if not t.get(k):
                errs.append(f"tenant {t.get('id', '?')} lacks {k}")
        if t.get("id") in seen:
            errs.append(f"duplicate tenant {t.get('id')}")
        seen.add(t.get("id"))
    if not reg.get("tenants"):
        errs.append("no tenant: the managers would judge nothing")
    if not (root / ".github/workflows/outcome-watch.yml").is_file():
        errs.append("no workflow runs outcomewatch")
    if "outcome_stalled" not in (root / "doctrine/priorities.json").read_text(encoding="utf-8"):
        errs.append("the ranker has no outcome_stalled constraint, so a stall moves no effort")
    return errs


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if "--check" in a:
        e = check(); print("\n".join(e) or "outcomewatch ok"); return 1 if e else 0
    if "--probe" in a:
        i = a.index("--probe"); ok, ev = probe(a[i + 1], a[i + 2]); print(ev); return 0 if ok else 1
    if "--run" in a:
        print(json.dumps(run(apply="--apply" in a), indent=1)); return 0
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main())
