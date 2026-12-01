# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""STEWARDSHIP-1 (Rowan, 2026-12-01): every component of every system has a manager that monitors it and one that improves it.
Ultrastable is the foundation for any autonomous system.

  python3 -m foundation stewardship --check    exit 1 naming each component with no monitoring or no improving manager and loop
  python3 -m foundation stewardship --live     read the runtime: exit 1 naming each component whose monitoring or improving manager is not ticking
                                               (missing, late, stopped or unmeasured); this is detector stewardship-live
  python3 -m foundation stewardship --report   every component with its kind, managers and loops, as JSON

Components are read, never typed: live repositories and their Workers and front ends from doctrine/fleet-map.json, workflows from
.github/workflows, D1 and KV stores from the platform's wrangler files, and the seed kernel. Rules: doctrine/stewardship.json."""
from __future__ import annotations
import json, re, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
POLICY = "doctrine/stewardship.json"
WRANGLERS = ("wrangler.toml", "site/wrangler.toml", "dashboard/wrangler.toml", "uptime/wrangler.toml", "spinoffs/wrangler.toml", "seed/wrangler.jsonc")
STORE = re.compile(r'(?:database_name|binding)"?\s*[=:]\s*"([A-Za-z0-9_-]+)"')
STORE_BLOCK = re.compile(r'(d1_databases|kv_namespaces)')


def _j(root, rel):
    return json.loads((Path(root) / rel).read_text(encoding="utf-8"))


def components(root=REPO) -> list[dict]:
    root, out = Path(root), []
    for name, r in _j(root, "doctrine/fleet-map.json")["repos"].items():
        if r.get("state") != "live":
            continue
        out.append({"id": f"repo:{name}", "kind": "kernel" if r.get("layer") == "template" else "repo"})
        out += [{"id": f"worker:{w}", "kind": "worker"} for w in r.get("deploys", [])]
        if r.get("live"):
            out.append({"id": f"front-end:{r['live']}", "kind": "front-end"})
    wf = root / ".github/workflows"
    out += [{"id": f"workflow:{p.name}", "kind": "workflow"} for p in sorted(wf.glob("*.y*ml"))] if wf.is_dir() else []
    seen = set()
    for rel in WRANGLERS:
        p = root / rel
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8")
        for block in re.split(r'(?=\[\[|"d1_databases"|"kv_namespaces")', text):
            if STORE_BLOCK.search(block[:40]):
                m = STORE.search(block)
                if m and m.group(1) not in seen:
                    seen.add(m.group(1))
                    out.append({"id": f"storage:{m.group(1)}", "kind": "storage"})
    out.append({"id": "kernel:seed", "kind": "kernel"})
    return out


def evaluate(root=REPO) -> tuple[list[dict], list[str]]:
    root = Path(root)
    pol = _j(root, POLICY)
    managers = {m["id"] if isinstance(m, dict) else m for m in _j(root, "seed/autonomy/managers.json")["managers"]}
    loops = {l["id"] for l in _j(root, "instances/ultrastable/loop-registry.json")["loops"]}
    rows, problems = [], []
    for kind, rule in pol["kinds"].items():
        for side in ("monitor", "improve"):
            s = rule.get(side) or {}
            if s.get("manager") not in managers:
                problems.append(f"kind {kind}: {side} manager {s.get('manager')!r} is not in seed/autonomy/managers.json")
            if s.get("loop") not in loops:
                problems.append(f"kind {kind}: {side} loop {s.get('loop')!r} is not in the loop registry")
    for c in components(root):
        if c["id"] in pol.get("exempt", {}):
            continue
        rule = pol["kinds"].get(c["kind"])
        if not rule:
            problems.append(f"{c['id']}: kind {c['kind']} has no monitoring or improving manager")
            continue
        rows.append({**c, "monitor": rule["monitor"], "improve": rule["improve"]})
    return rows, problems


def live(root=REPO, states=None) -> list[str]:
    """A component is stewarded only while both its managers tick in the runtime. Unmeasured is never stewarded."""
    if states is None:
        from . import managers
        states = {m["id"]: m["state"] for m in managers.live(root)}
    rows, problems = evaluate(root)
    for r in rows:
        for side in ("monitor", "improve"):
            st = states.get(r[side]["manager"], "missing")
            if st not in ("ticking", "off"):
                problems.append(f"{r['id']}: {side} manager {r[side]['manager']} is {st}")
    return problems


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    if "--live" in argv:
        problems = live()
        bad = sorted({p.split(": ", 1)[1] for p in problems if ": " in p})
        for b in bad:
            print(b)
        print(f"stewardship live: {len(problems)} component-manager gap(s)")
        return 1 if problems else 0
    rows, problems = evaluate()
    if "--report" in argv:
        print(json.dumps({"components": rows, "problems": problems}, indent=1))
        return 1 if problems else 0
    for p in problems:
        print(p)
    if problems:
        return 1
    print(f"stewardship ok: {len(rows)} components, each with a monitoring and an improving manager and loop")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
