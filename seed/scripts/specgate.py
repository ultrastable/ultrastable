# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""SPEC-GATE-1: a work item an agent cannot misread. Ultrastable is the foundation for any autonomous system.

  python3 scripts/specgate.py [--check | --report]   (platform: python3 -m foundation specgate; every seeded system carries this file)

The unlearn.dev lessons (specs an agent can't misread, explicit out-of-scope lines, proof over plausibility, measure instead of
"seems fine") as an intake rule. An open item in docs/issues passes when its body carries all four:
  done       a machine-checkable done check   (**Done check:** cmd:... or GET https://...)
  predict    the metric it moves, as a prediction  (<metric> <op> <number> within <N> h)
  scope      an out-of-scope line              (**Out of scope:** ...)
  proof      a live proof step                 (**Closing probe:** naming a command or a live URL)
`--check` fails on an open item that misses any part, unless its id is in the shrink-only baseline in doctrine/specgate.json.
`quality()` is the share of open items that pass; the second loop reads it as essential variable spec_quality.
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

REPO = Path.cwd()
CONF = "doctrine/specgate.json"
PARTS = {
    "done": r"\*\*Done check:\*\*\s*(cmd:|GET https?://)\S",
    "predict": r"[a-z_.]+\s*(>=|<=|==|>|<)\s*-?\d+(\.\d+)?\s+within\s+\d+\s*h",
    "scope": r"\*\*Out of scope:\*\*\s*\S",
    "proof": r"\*\*Closing probe:\*\*\s*`?(python3 |node |GET https?://|cmd:)",
}


def missing(body: str) -> list[str]:
    return [k for k, p in PARTS.items() if not re.search(p, body or "")]


def _open(root):
    for f in sorted((Path(root) / "docs/issues").glob("*.json")):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(j, dict):
            continue
        b = j.get("body", "")
        st = re.search(r"\*\*Status:\*\*\s*([A-Za-z-]+)", b)
        if st and st.group(1).lower() != "open":
            continue
        yield j.get("id", f.stem), b


def report(root=REPO) -> dict:
    rows = {iid: missing(b) for iid, b in _open(root)}
    ok = [i for i, m in rows.items() if not m]
    return {"open": len(rows), "passing": len(ok), "quality": round(len(ok) / len(rows), 3) if rows else 1.0,
            "failing": {i: m for i, m in rows.items() if m}}


def quality(root=REPO):
    return report(root)["quality"]


def added(root, base="origin/main"):
    """Item ids this change adds, from git. None when git cannot say (no base ref): then every open item is judged."""
    import subprocess
    r = subprocess.run(["git", "-C", str(root), "diff", "--name-only", "--diff-filter=A", f"{base}...HEAD", "--", "docs/issues"], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return {Path(x).stem for x in r.stdout.split()}


def check(root=REPO) -> list[str]:
    """A change may not add an item an agent can misread. Items the running loops file on main are judged by the essential variable
    spec_quality instead, whose ladder fixes the filer; failing every pull request for them would stop the line on a measurement."""
    c = Path(root) / CONF  # a new system starts with no baseline: every item must pass from day one
    base = set(json.loads(c.read_text(encoding="utf-8"))["baseline"]) if c.is_file() else set()
    new = added(root)
    return [f"{i}: missing {', '.join(m)} (SPEC-GATE-1)" for i, m in report(root)["failing"].items()
            if i not in base and (new is None or i in new)] + filer_check(root)


# SPEC-FILERS-1 (2026-12-01): spec_quality fell to 0.241 because the gate judged only items a pull request adds. The loops' own filers were
# exempt, so most of their templates never carried a prediction, an out-of-scope line or a closing probe. Three repairs, all at the source:
#   lines()    one place that writes the three parts for an item, read by the filers themselves; nothing is invented: the closing probe is the
#              item's own done check, the prediction is that same check passing (item_open, 1 while it fails), and the scope comes from the
#              family's declared boundary in doctrine/specgate.json. A family with no declared boundary gets no scope line and still fails.
#   refresh()  the same lines added to open items filed before their filer was repaired (run by the lane with loopowner --adopt).
#   filers()   a count per source file of item templates that lack a part; check() fails when a file's count rises (shrink-only baseline).
def _conf(root):
    c = Path(root) / CONF
    return json.loads(c.read_text(encoding="utf-8")) if c.is_file() else {}


def family(iid: str, conf: dict) -> dict:
    return next((v for k, v in (conf.get("families") or {}).items() if re.match(k, iid)), {})


def lines(iid: str, done: str, root=REPO, hours: int = 336) -> str:
    """The parts an item needs beyond its done check, as body lines ending in a newline."""
    fam = family(iid, _conf(root))
    out = f"**Closing probe:** {done}\n**Prediction:** item_open <= 0 within {fam.get('hours', hours)} h\n"
    if fam.get("scope"):
        out += f"**Out of scope:** {fam['scope']}\n"
    return out


def refresh(root=REPO, apply=False) -> list[str]:
    """Open items whose done check is machine-checkable gain the parts lines() would have written. Returns the ids changed."""
    changed = []
    for f in sorted((Path(root) / "docs/issues").glob("*.json")):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        b = j.get("body", "") if isinstance(j, dict) else ""
        st = re.search(r"\*\*Status:\*\*\s*([A-Za-z-]+)", b)
        done = re.search(r"\*\*Done check:\*\*\s*((?:cmd:|GET https?://)[^\n]+)", b)
        miss = missing(b)
        if not b or (st and st.group(1).lower() != "open") or not done or not miss or "done" in miss:
            continue
        add = "".join(ln + "\n" for ln in lines(j.get("id", f.stem), done.group(1).strip(), root).splitlines()
                      if any(re.search(PARTS[k], ln) for k in miss))
        if not add:
            continue
        nb = b.replace("**Status:**", add + "**Status:**", 1) if "**Status:**" in b else b.rstrip("\n") + "\n" + add
        if apply:
            j["body"] = nb
            f.write_text(json.dumps(j, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        changed.append(j.get("id", f.stem))
    return changed


FILER_GLOBS = ("foundation/*.py", "seed/scripts/*.py", "scripts/*.py", "seed/worker/src/*.js")


def filers(root=REPO) -> dict:
    """{source file: item templates that write a done check without a prediction, an out-of-scope line and a closing probe nearby}."""
    out = {}
    for g in FILER_GLOBS:
        for f in sorted(Path(root).glob(g)):
            if f.name == "specgate.py":
                continue
            L = f.read_text(encoding="utf-8", errors="ignore").split("\n")
            n = 0
            for i, l in enumerate(L):
                if "**Done check:**" in l and "re." not in l and "PARTS" not in l and any(q in l for q in ('f"', "f'", "`", '"**', "'**")):
                    win = "\n".join(L[max(0, i - 3):i + 6])
                    if "specgate.lines(" in win or "spec_lines(" in win:
                        continue
                    if not all(k in win for k in ("**Prediction:**", "**Out of scope:**", "**Closing probe:**")):
                        n += 1
            if n:
                out[str(f.relative_to(root))] = n
    return out


def filer_check(root=REPO) -> list[str]:
    base = _conf(root).get("filer_baseline")
    if base is None:
        return []
    return [f"{p}: {n} item template(s) lack a prediction, an out-of-scope line or a closing probe (baseline {base.get(p, 0)}); write them with specgate.lines() (SPEC-FILERS-1)"
            for p, n in filers(root).items() if n > base.get(p, 0)]


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if "--refresh" in a:
        ids = refresh(REPO, "--apply" in a); print(json.dumps({"refreshed": len(ids), "ids": ids[:20]})); return 0
    if "--filers" in a:
        print(json.dumps(filers(), indent=1)); return 0
    if "--check" in a:
        e = check(); print("\n".join(e) or "specgate ok: every new open item has a done check, a prediction, an out-of-scope line and a live proof"); return 1 if e else 0
    print(json.dumps(report(), indent=1)); return 0


if __name__ == "__main__":
    sys.exit(main())
