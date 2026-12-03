# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""COVERAGE-1 (Rowan, 2026-12-01): every app and every component of it has a live outcome probe, and a component with no probe is a failure the managers fix.
Tenant-agnostic core.

  inventory  derived on every run, never listed by hand, so a new tenant, repository, workflow or worker is enrolled the moment it exists:
             repo (doctrine/fleet-map.json, retired and planned ones left out), workflow (every workflow of every repo with Actions, read from GitHub),
             site (a repo's live address), worker (each name a repo deploys), tenant feed (every tenant repo), loop (instances/ultrastable/loop-registry.json),
             manager (every role of doctrine/managers.json), and the managers' own ledgers.
  probe      each kind has one probe that reads the live system, not a self-report:
               workflow  last completed run on GitHub is not a failure and is younger than 3 x its cron interval (an event-only workflow only must not be failing)
               site      GET answers 200 within the timeout
               worker    the repo's site when it deploys exactly one worker; else its health URL in doctrine/clocks.json; else no probe
               tenant    the tenant answers /api/outcomes with numeric metrics (foundation/outcomewatch.py judges their movement)
               loop      every workflow it names is healthy; a loop the tick runs is proven by the tick's own /health; otherwise no probe
               manager   every loop it owns is healthy
             No probe means `unprobed`. A reading that could not be taken means `unmeasured`. Neither counts as monitored.
  coverage   monitored = components whose probe was read live this run; the figure is monitored / total, with healthy, failing, unprobed and unmeasured beside it.
  act        a failing or unprobed component files Q-COVERAGE-<kind>-<id> (at most `max_items_per_run` new items a run, worst kinds first) whose closing probe is
             `coverage --probe <kind> <id>`, so it closes only when the live reading is healthy. Unprobed items ask for a probe to be built.

  python3 -m foundation coverage --run [--apply]       read everything live, write ops/coverage.json and ops/coverage.jsonl, file items
  python3 -m foundation coverage --probe KIND ID        exit 0 when that one component is healthy now
  python3 -m foundation coverage --check                the registry, workflow and tests exist
Needs GH_TOKEN for GitHub reads. Tests: tests/foundation/test_coverage.py."""
from __future__ import annotations
import base64, json, re, subprocess, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import ledger, specgate  # SPEC-FILERS-1: item spec parts come from the one writer

REPO = Path(__file__).resolve().parents[1]
CONF, SNAP, LEDGER = "doctrine/coverage.json", "ops/coverage.json", "ops/coverage.jsonl"
KIND_ORDER = ("tenant", "site", "worker", "workflow", "loop", "manager")


# COVERAGE-LEDGER-1 (2026-12-01): the first run wrote a plain row to ops/coverage.jsonl in a [skip ci] commit. The open-standards gate requires
# every event ledger to be CloudEvents 1.0, so main failed its own check and every pull request with it. Rows are now events, and a row an older
# run left behind is rewritten as one before the next append.
def _event(row: dict) -> dict:
    from . import cloudevents
    return cloudevents.event("coverage", "reading", "foundation/coverage.py", row, id="coverage-" + str(row.get("at")), time=row.get("at") or False)


def _conform(root) -> int:
    from . import cloudevents
    p = Path(root) / LEDGER
    if not p.is_file():
        return 0
    out, n = [], 0
    for l in p.read_text(encoding="utf-8").splitlines():
        if not l.strip():
            continue
        try:
            r = json.loads(l)
        except ValueError:
            n += 1
            continue  # a line that is not JSON carries nothing a reader could use
        if not cloudevents.is_event(r):
            r, n = _event(r), n + 1
        out.append(json.dumps(r, sort_keys=True))
    if n:
        p.write_text("\n".join(out) + ("\n" if out else ""), encoding="utf-8")
    return n


def load(root=REPO) -> dict:
    return json.loads((Path(root) / CONF).read_text(encoding="utf-8"))


def _iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def _ts(s: str) -> datetime:
    """A timestamp read as UTC. COVERAGE-TZ-1: the tick's /health gives `2026-12-01 20:50:00` with no zone; subtracting it from an aware `now` raised TypeError,
    which was reported as a failing loop for all 59 tick-run loops and the managers that own them."""
    t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# I/O, injectable so tests never touch the network.
def gh(path: str):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise OSError(r.stderr.strip()[:160] or f"gh api {path} failed")
    return json.loads(r.stdout)


def http(url: str, timeout=20) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"user-agent": "ultrastable-coverage", "accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(200000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def interval_hours(cron: str) -> float:
    """Rough spacing of a five-field cron, enough to size a freshness window: the window is 3 x this."""
    m, h, dom, mon, dow = (cron.split() + ["*"] * 5)[:5]
    if dom != "*" or mon != "*":
        return 24 * 31
    if dow != "*":
        return 24 * 7 / max(1, len(re.split(r"[,]", dow)))
    if h.startswith("*/"):
        return float(h[2:] or 1)
    if h == "*":
        return float(m[2:] or 1) / 60 if m.startswith("*/") else 1.0
    return 24.0 / max(1, len(h.split(",")))


def inventory(root, wf_lister=None) -> list[dict]:
    root, comps = Path(root), []
    fm = json.loads((root / "doctrine/fleet-map.json").read_text(encoding="utf-8"))
    for repo, r in sorted(fm["repos"].items()):
        if r.get("state") in ("retired", "planned"):
            continue
        comps.append({"kind": "repo", "id": repo})
        if r.get("live"):
            comps.append({"kind": "site", "id": r["live"].rstrip("/"), "repo": repo})
        for w in r.get("deploys", []):
            comps.append({"kind": "worker", "id": w, "repo": repo, "n_deploys": len(r["deploys"]), "live": (r.get("live") or "").rstrip("/")})
        if r.get("layer") == "tenant" and r.get("live"):
            comps.append({"kind": "tenant", "id": repo, "url": r["live"].rstrip("/")})
        if r.get("actions") and wf_lister:
            for f in wf_lister(repo):
                comps.append({"kind": "workflow", "id": f"{repo}/{f}", "repo": repo, "file": f})
    loops = json.loads((root / "instances/ultrastable/loop-registry.json").read_text(encoding="utf-8"))["loops"]
    for l in loops:
        comps.append({"kind": "loop", "id": l["id"], "workflows": l.get("workflows", []), "owner": l.get("owner"), "server_owner": l.get("server_owner")})
    for rid in json.loads((root / "doctrine/managers.json").read_text(encoding="utf-8"))["roles"]:
        comps.append({"kind": "manager", "id": rid})
    return comps


class Reader:
    """Takes the live readings. `h` is the verdict map keyed (kind, id) so a composite probe reuses what it already read."""

    def __init__(self, root, now, ghf=gh, httpf=http):
        self.root, self.now, self.ghf, self.httpf, self.h = Path(root), now, ghf, httpf, {}
        self.clock_health = {c["id"]: c.get("health_urls") or ([c["health"]["url"]] if c.get("health") else []) for c in json.loads((self.root / "doctrine/clocks.json").read_text(encoding="utf-8"))["clocks"]}
        self.conf = load(root)

    def workflow(self, c) -> dict:
        repo, f = c["repo"], c["file"]
        try:
            runs = self.ghf(f"repos/{repo}/actions/workflows/{f}/runs?per_page=5&status=completed")["workflow_runs"]
            cron = None
            try:
                txt = base64.b64decode(self.ghf(f"repos/{repo}/contents/.github/workflows/{f}")["content"]).decode("utf-8", "replace")
                mm = re.search(r"cron:\s*['\"]([^'\"]+)['\"]", txt)
                cron = mm.group(1) if mm else None
            except OSError:
                pass
        except (OSError, KeyError, ValueError) as e:
            return {"state": "unmeasured", "why": str(e)[:120]}
        runs = [r for r in runs if r.get("conclusion") != "cancelled"]
        if not runs:
            return {"state": "healthy" if not cron else "failing", "why": "no completed run" + (" yet for a scheduled workflow" if cron else " (event-driven)")}
        last = runs[0]
        if last["conclusion"] == "failure" or last["conclusion"] == "timed_out":
            return {"state": "failing", "why": f"last run {last['conclusion']} at {last['created_at']}"}
        if cron:
            age_h = (self.now - _ts(last["created_at"])).total_seconds() / 3600
            lim = max(self.conf["min_window_hours"], 3 * interval_hours(cron))
            if age_h > lim:
                return {"state": "failing", "why": f"stale: last run {age_h:.0f} h ago, window {lim:.0f} h (cron {cron})"}
        return {"state": "healthy", "why": f"last run {last['conclusion']} at {last['created_at']}"}

    def site(self, c) -> dict:
        try:
            code, _ = self.httpf(c["id"])
        except Exception as e:  # noqa: BLE001
            return {"state": "failing", "why": f"{type(e).__name__}: {e}"[:120]}
        return {"state": "healthy" if code == 200 else "failing", "why": f"GET {c['id']} -> {code}"}

    def worker(self, c) -> dict:
        if c.get("n_deploys") == 1 and c.get("live"):
            return self.site({"id": c["live"]})
        urls = [u for cid, us in self.clock_health.items() for u in us if c["id"].replace("ultrastable-", "") in u or c["id"] in u]
        if not urls:
            return {"state": "unprobed", "why": "no live address or health URL for this worker"}
        try:
            code, _ = self.httpf(urls[0])
        except Exception as e:  # noqa: BLE001
            return {"state": "failing", "why": f"{type(e).__name__}: {e}"[:120]}
        return {"state": "healthy" if code == 200 else "failing", "why": f"GET {urls[0]} -> {code}"}

    def tenant(self, c) -> dict:
        try:
            code, body = self.httpf(c["url"] + "/api/outcomes")
            doc = json.loads(body) if code == 200 else {}
        except Exception as e:  # noqa: BLE001
            return {"state": "failing", "why": f"{type(e).__name__}: {e}"[:120]}
        ms = doc.get("metrics") if isinstance(doc, dict) else None
        ok = bool(ms) and all(isinstance(m.get("value"), (int, float)) and m.get("direction") in ("up", "down") for m in ms)
        return {"state": "healthy" if ok else "failing", "why": f"{c['url']}/api/outcomes -> {code}, {len(ms or [])} metrics" if ok else f"{c['url']}/api/outcomes -> {code}: no valid outcome feed (the tenant must serve its goals there)"}

    def tick(self) -> dict:
        """Loops the Cloudflare tick runs are proven by the tick itself: its public /health must show a tick younger than 3 x its interval."""
        if "tick" in self.h:
            return self.h["tick"]
        v = {"state": "unprobed", "why": "no tick health URL in doctrine/clocks.json"}
        c = next((x for x in json.loads((self.root / "doctrine/clocks.json").read_text(encoding="utf-8"))["clocks"] if x["id"] == "tick-heartbeat"), None)
        urls = (c or {}).get("health_urls") or []
        if urls:
            try:
                code, body = self.httpf(urls[0])
                at = (json.loads(body).get("last_tick") or {}).get("started_at") if code == 200 else None
                age = (self.now - _ts(at.replace(" ", "T") if " " in at and "T" not in at else at)).total_seconds() if at else None
                if age is None:
                    v = {"state": "failing", "why": f"GET {urls[0]} -> {code}, no last_tick"}
                else:
                    lim = 3 * c["expected_interval_s"]
                    v = {"state": "healthy" if age <= lim else "failing", "why": f"last tick {age:.0f} s ago (limit {lim} s)"}
            except Exception as e:  # noqa: BLE001
                v = {"state": "failing", "why": f"{type(e).__name__}: {e}"[:120]}
        self.h["tick"] = v
        return v

    def loop(self, c) -> dict:
        if not c["workflows"]:
            if c.get("server_owner") == "ultrastable-tick":
                return self.tick()
            return {"state": "unprobed", "why": "the loop names no workflow and is not run by the tick, so no live reading proves it"}
        sub = [self.h.get(("workflow", f"ultrastable/ultrastable/{w}")) for w in c["workflows"]]
        if any(s is None or s["state"] == "unmeasured" for s in sub):
            return {"state": "unmeasured", "why": "a workflow of this loop was not read"}
        bad = [w for w, s in zip(c["workflows"], sub) if s["state"] != "healthy"]
        return {"state": "failing" if bad else "healthy", "why": ("failing workflows: " + ", ".join(bad)) if bad else f"{len(sub)} workflow(s) healthy"}

    def manager(self, c, loops_by_owner) -> dict:
        ls = loops_by_owner.get(c["id"], [])
        if not ls:
            return {"state": "unprobed", "why": "the role owns no loop"}
        sub = [self.h.get(("loop", l)) for l in ls]
        if any(s is None for s in sub):
            return {"state": "unmeasured", "why": "an owned loop was not read"}
        states = [s["state"] for s in sub]
        st = "failing" if "failing" in states else "unmeasured" if all(s == "unmeasured" for s in states) else "healthy"
        return {"state": st, "why": f"{states.count('healthy')} of {len(states)} owned loops healthy"}


def measure(root, comps, now, ghf=gh, httpf=http) -> list[dict]:
    rd = Reader(root, now, ghf, httpf)
    by_owner: dict[str, list] = {}
    for c in comps:
        if c["kind"] == "loop":
            by_owner.setdefault(c.get("owner") or "", []).append(c["id"])
    out = []
    for kind in ("workflow", "site", "worker", "tenant", "loop", "manager", "repo"):
        for c in [x for x in comps if x["kind"] == kind]:
            if kind == "repo":
                # a repository is monitored when something under it is: its workflows, site or feed
                sub = [rd.h[(k, x["id"])]["state"] for x in comps for k in (x["kind"],) if x.get("repo", x["id"]) == c["id"] and x["kind"] != "repo" and (k, x["id"]) in rd.h]
                v = ({"state": "unprobed", "why": "nothing under this repository is probed"} if not sub else
                     {"state": "failing" if "failing" in sub else "unmeasured" if set(sub) == {"unmeasured"} else "healthy", "why": f"{sub.count('healthy')} of {len(sub)} components healthy"})
            elif kind == "manager":
                v = rd.manager(c, by_owner)
            else:
                v = getattr(rd, kind)(c)
            rd.h[(kind, c["id"])] = v
            out.append({**{k: c[k] for k in ("kind", "id")}, **v})
    return out


def summary(rows: list[dict]) -> dict:
    n = len(rows)
    cnt = {s: sum(r["state"] == s for r in rows) for s in ("healthy", "failing", "unprobed", "unmeasured")}
    mon = cnt["healthy"] + cnt["failing"]
    kinds = {k: {"total": sum(r["kind"] == k for r in rows), "monitored": sum(r["kind"] == k and r["state"] in ("healthy", "failing") for r in rows),
                 "healthy": sum(r["kind"] == k and r["state"] == "healthy" for r in rows)} for k in sorted({r["kind"] for r in rows})}
    return {"total": n, "monitored": mon, "coverage": round(mon / n, 4) if n else 0.0, **cnt, "kinds": kinds}


def item_id(kind: str, cid: str) -> str:
    return "Q-COVERAGE-" + re.sub(r"[^A-Za-z0-9]+", "-", f"{kind}-{cid}").upper().strip("-")[:90]


def _item(r: dict) -> dict:
    iid, un = item_id(r["kind"], r["id"]), r["state"] == "unprobed"
    ask = ("Build a live outcome probe for this component in foundation/coverage.py (Reader) so it is read every run; a component nothing watches is a failure."
           if un else "Find why the live reading fails, repair the component or its loop, deploy, and verify the reading is healthy.")
    body = (f"**Owner:** operations\n**Trigger:** coverage pass: {r['kind']} {r['id']} is {r['state']}: {r['why']}\n"
            f"**Done check:** cmd:python3 -m foundation coverage --probe {r['kind']} {r['id']}\n" + specgate.lines(iid, f"cmd:python3 -m foundation coverage --probe {r['kind']} {r['id']}") + f"**Status:** open\n\nCOVERAGE-1: {ask} The item closes only when the probe reads the component healthy live.\n\nsize: M")
    return {"id": iid, "title": f"{iid}: {r['kind']} {r['id']} {r['state']}"[:240], "body": body,
            "labels": ["role:operations", "agent-ready", "coverage", "ignition"], "milestone": "Now", "workstream": "Coverage"}


def live_workflows(repo: str, ghf=gh) -> list[str]:
    """Active workflows whose file is still on the default branch. GitHub keeps a deleted workflow 'active' with its old runs, so the
    first reading counted smoke-explore.yml and smoke-run-once.yml, deleted weeks ago, as failing."""
    try:
        files = {f["name"] for f in ghf(f"repos/{repo}/contents/.github/workflows")}
    except (OSError, KeyError, TypeError, ValueError):
        files = None
    ws, page = [], 1
    while page <= 10:  # COVERAGE-PAGE-1: one page of 100 hid every workflow past the hundredth, so 62 loops read "a workflow of this loop was not read"
        got = ghf(f"repos/{repo}/actions/workflows?per_page=100&page={page}")["workflows"]
        ws += got
        if len(got) < 100:
            break
        page += 1
    names = sorted(w["path"].rsplit("/", 1)[-1] for w in ws if w.get("state") == "active")
    return [n for n in names if files is None or n in files]


def run(root=REPO, apply=False, now=None, ghf=gh, httpf=http, wf_lister=None) -> dict:
    root, now = Path(root), now or datetime.now(timezone.utc)
    lister = wf_lister or (lambda repo: live_workflows(repo, ghf))

    def safe_lister(repo):
        try:
            return lister(repo)
        except OSError:
            return []
    comps = inventory(root, safe_lister)
    rows = measure(root, comps, now, ghf, httpf)
    s = summary(rows)
    bad = [r for r in rows if r["state"] in ("failing", "unprobed") and r["kind"] != "repo"]
    bad.sort(key=lambda r: (KIND_ORDER.index(r["kind"]) if r["kind"] in KIND_ORDER else 9, r["state"] != "failing"))
    cap, filed = load(root)["max_items_per_run"], []
    for r in bad:
        p = root / "docs/issues" / (item_id(r["kind"], r["id"]) + ".json")
        if not p.exists() and len(filed) < cap:
            filed.append(_item(r))
    if apply:
        (root / SNAP).write_text(json.dumps({"at": _iso(now), **s, "components": rows}, indent=1) + "\n", encoding="utf-8")
        _conform(root)
        ledger.append(root, LEDGER, [_event({"at": _iso(now), **s})])
        for j in filed:
            (root / "docs/issues" / (j["id"] + ".json")).write_text(json.dumps(j, indent=2) + "\n", encoding="utf-8")
    return {"at": _iso(now), **s, "filed": [j["id"] for j in filed], "failing": [f"{r['kind']}:{r['id']}" for r in rows if r["state"] == "failing"][:30],
            "unprobed": [f"{r['kind']}:{r['id']}" for r in rows if r["state"] == "unprobed"][:30]}


def probe(kind: str, cid: str, root=REPO, now=None, ghf=gh, httpf=http, wf_lister=None) -> tuple[bool, str]:
    root, now = Path(root), now or datetime.now(timezone.utc)
    lister = wf_lister or (lambda repo: sorted(w["path"].rsplit("/", 1)[-1] for w in ghf(f"repos/{repo}/actions/workflows?per_page=100")["workflows"]))
    rows = measure(root, inventory(root, lister), now, ghf, httpf)
    r = next((x for x in rows if x["kind"] == kind and x["id"] == cid), None)
    if not r:
        return False, f"{kind} {cid} is not in the inventory"
    return r["state"] == "healthy", f"{kind} {cid}: {r['state']}: {r['why']}"


def check(root=REPO) -> list[str]:
    root, errs = Path(root), []
    try:
        c = load(root)
    except (OSError, ValueError) as e:
        return [f"{CONF} unreadable: {e}"]
    for k in ("max_items_per_run", "min_window_hours"):
        if not isinstance(c.get(k), (int, float)):
            errs.append(f"{k} must be a number")
    if not (root / ".github/workflows/coverage.yml").is_file():
        errs.append("no workflow runs coverage")
    return errs


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if "--check" in a:
        e = check(); print("\n".join(e) or "coverage ok"); return 1 if e else 0
    if "--probe" in a:
        i = a.index("--probe"); ok, ev = probe(a[i + 1], a[i + 2]); print(ev); return 0 if ok else 1
    if "--run" in a:
        print(json.dumps(run(apply="--apply" in a), indent=1)); return 0
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main())
