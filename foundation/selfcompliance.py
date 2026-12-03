# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""SELF-COMPLIANCE-1 (Rowan, 2026-12-01): every Ultrastable component audits itself with its own check, the result is one figure (compliant out of
audited), and a component that fails is repaired or filed by the same loop. Words match code for platform and tenants alike.

  python3 -m foundation selfcompliance --run [--apply]   audit every component and every tenant repository; write ops/compliance.json;
                                                          --apply also files Q-COMPLY-<id> per failure and repairs drifted tenants (scaffold, branch, PR)
  python3 -m foundation selfcompliance --probe ID         exit 0 when that component passes now (the closing probe of its item)
  python3 -m foundation selfcompliance --check            registry well formed, every probe is a foundation command, tests and clock exist
Data: doctrine/compliance-audit.json (platform components), doctrine/tenant-repos.json (tenants). Output: ops/compliance.json, read by
foundation/selfcompliance.py itself (the trend) and rendered by the dashboard. Tests: tests/foundation/test_selfcompliance.py."""
from __future__ import annotations
import datetime as dt, json, os, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REG, OUT = "doctrine/compliance-audit.json", "ops/compliance.json"


def load(root=REPO) -> dict:
    return json.loads((Path(root) / REG).read_text(encoding="utf-8"))


def _probe(root, argv, timeout=300) -> tuple[bool, str]:
    try:
        p = subprocess.run([sys.executable, "-m", "foundation", *argv], cwd=root, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "timed out"  # an unprobed component is a failure, never a pass
    return p.returncode == 0, (p.stdout + p.stderr).strip()[-300:]


def measure(root=REPO, probe=None, tenant_live=None) -> dict:
    """One row per component and per tenant repository. `probe(argv) -> (ok, tail)` and `tenant_live() -> {slug: [problems]}` are injectable."""
    root = Path(root)
    probe = probe or (lambda a: _probe(root, a))
    rows = []
    for c in load(root)["components"]:
        ok, tail = probe(c["probe"])
        rows.append({"id": c["id"], "kind": "platform", "ok": ok, "detail": "" if ok else tail})
    if tenant_live is None:
        from . import tenantstd
        std, r = tenantstd.locate()
        tenant_live = lambda: tenantstd.live(r or root, std)  # noqa: E731
    for slug, bad in sorted(tenant_live().items()):
        rows.append({"id": "tenant-" + slug, "kind": "tenant", "ok": not bad, "detail": "; ".join(bad)[:300]})
    return {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "audited": len(rows),
            "compliant": sum(1 for r in rows if r["ok"]), "components": rows}


def repair_tenants(root, rows, apply=False, run=subprocess.run) -> list[dict]:
    """Drifted tenant repository: clone it, write the standard with the scaffold, push a branch, open a PR (the lane merges it). Never a person."""
    from . import tenantsync, tenantstd
    root, out = Path(root), []
    tok = os.environ.get("LANE_PAT") or os.environ.get("GH_TOKEN", "")
    reg = json.loads((root / "doctrine/tenant-repos.json").read_text(encoding="utf-8"))["tenants"]
    for r in rows:
        if r["kind"] != "tenant" or r["ok"]:
            continue
        slug = r["id"][len("tenant-"):]
        repo = reg[slug]["repo"]
        d = Path(tempfile.mkdtemp()) / slug
        rc, o = tenantsync._run(["git", "clone", "-q", "--depth", "1", f"https://x-access-token:{tok}@github.com/{repo}.git", str(d)])
        if rc:
            out.append({"tenant": slug, "action": "unreachable", "detail": o[-150:]}); continue
        changed = tenantstd.scaffold(d, slug)
        if not changed or not apply:
            out.append({"tenant": slug, "action": "would-repair" if changed else "scaffold-no-change", "files": changed[:12]}); continue
        br = "agent/self-compliance-" + dt.date.today().isoformat()
        g = ["git", "-c", "user.name=self-compliance", "-c", "user.email=self-compliance@users.noreply.github.com"]
        tenantsync._run(["git", "checkout", "-B", br], cwd=d)
        tenantsync._run(["git", "add", "-A"], cwd=d)
        tenantsync._run([*g, "commit", "-qm", "Meet the tenant standard (SELF-COMPLIANCE-1)"], cwd=d)
        rc, o = tenantsync._run(["git", "push", "-u", "origin", br, "--force-with-lease"], cwd=d)
        pr = tenantsync._pr(repo, "Meet the tenant standard (SELF-COMPLIANCE-1)",
                            "Item: Q-COMPLY-tenant-" + slug + "\nPrediction: tenant_standard_problems <= 0 within 24 h\nAuthor: self-compliance loop\nReviewer: automated checks (lane merge)",
                            br, {**os.environ, "GH_TOKEN": tok}) if rc == 0 else (rc, o)
        out.append({"tenant": slug, "action": "pr" if pr[0] == 0 else "push-failed", "result": pr[1][-150:], "files": changed[:12]})
    return out


def file_items(root, rows) -> list[str]:
    """One queue item per failing component, closed by its own probe (SELF-COMPLIANCE-1). An item already on file is left alone."""
    root, wrote = Path(root), []
    for r in rows:
        if r["ok"]:
            continue
        iid = "Q-COMPLY-" + r["id"]
        p = root / "docs/issues" / (iid + ".json")
        if p.exists():
            continue
        body = (f"**Owner:** program-manager\n**Trigger:** selfcompliance audit: `{r['id']}` ({r['kind']}) fails its own check\n"
                f"**Done check:** cmd:python3 -m foundation selfcompliance --probe {r['id']}\n**Status:** open\n\n"
                f"SELF-COMPLIANCE-1: {r['detail'][:400]}\nMake the component pass the check it names, in the repository where the defect lives; never weaken the check.\n\n"
                f"size: M\n\n**Closing probe:** cmd:python3 -m foundation selfcompliance --probe {r['id']}\n\n"
                f"**Prediction:** component_failures <= 0 within 48 h (read from ops/compliance.json by `python3 -m foundation selfcompliance --probe ID`)\n\n"
                f"**Out of scope:** loosening, skipping or excusing the check, or removing the component from doctrine/compliance-audit.json.")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"id": iid, "title": f"{iid}: {r['id']} fails its compliance check"[:240], "body": body,
                                 "labels": ["role:program-manager", "agent-ready", "self-compliance"], "milestone": "Now", "workstream": "Compliance"}, indent=2) + "\n", encoding="utf-8")
        wrote.append(iid)
    return wrote


def probe_one(root, cid) -> bool:
    c = {x["id"]: x for x in load(root)["components"]}.get(cid)
    if c:
        return _probe(root, c["probe"])[0]
    if cid.startswith("tenant-"):
        from . import tenantstd
        std, r = tenantstd.locate()
        return not tenantstd.live(r or Path(root), std).get(cid[7:], ["unreadable"])
    return False


def check(root=REPO) -> list[str]:
    root, bad = Path(root), []
    try:
        reg = load(root)
    except (OSError, ValueError) as e:
        return [f"{REG}: {e}"]
    ids = [c.get("id") for c in reg.get("components", [])]
    if len(ids) != len(set(ids)) or not ids:
        bad.append("component ids are missing or repeated")
    for c in reg.get("components", []):
        if not (isinstance(c.get("probe"), list) and c["probe"]):
            bad.append(f"{c.get('id')}: no probe")
            continue
        mod = c["probe"][0].replace("-", "")
        if not (root / "foundation" / (mod + ".py")).is_file():
            bad.append(f"{c['id']}: foundation/{mod}.py does not exist")
    for f in ("tests/foundation/test_selfcompliance.py", ".github/workflows/tenant-sync.yml"):
        if not (root / f).is_file():
            bad.append(f"{f} is missing")
    wf = root / ".github/workflows/tenant-sync.yml"
    if wf.is_file() and "selfcompliance --run" not in wf.read_text(encoding="utf-8"):
        bad.append("tenant-sync.yml does not run selfcompliance --run --apply")
    return bad


def main(argv) -> int:
    if "--check" in argv:
        bad = check()
        for b in bad:
            print("selfcompliance:", b)
        print("selfcompliance ok" if not bad else f"selfcompliance: {len(bad)} problem(s)")
        return 1 if bad else 0
    if "--probe" in argv:
        return 0 if probe_one(REPO, argv[argv.index("--probe") + 1]) else 1
    if "--run" in argv:
        m = measure(REPO)
        apply = "--apply" in argv
        m["repairs"] = repair_tenants(REPO, m["components"], apply) if apply else []
        m["filed"] = file_items(REPO, m["components"]) if apply else []
        (REPO / OUT).write_text(json.dumps(m, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        for r in m["components"]:
            print(("ok   " if r["ok"] else "FAIL ") + r["id"] + ("" if r["ok"] else ": " + r["detail"][:160]))
        print(f"selfcompliance: {m['compliant']} compliant of {m['audited']} audited")
        return 0 if m["compliant"] == m["audited"] else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
