#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
"""DOMAIN-SPLIT-1 (Rowan, 2026-11-29): tenant apps live at <slug>.ultrastable.app; ultrastable.org is for demonstrated public-good demos such as
Practical Solutions. This moves one tenant's hostname in every source file that names it. History (decision ledger, lessons, issues, ops state) keeps
the old name, generated files are rebuilt by scripts/regen_generated.sh, and the old host keeps serving until a redirect is added after the probes pass.
Usage: python3 scripts/move_tenant_domain.py SLUG [--apply] | --check"""
from __future__ import annotations
import re, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".github", "node_modules", "ops", "issues", "research", "docs"}
SKIP_FILES = {"decision-ledger.json", "LESSONS.md", "PROJECT-MEMORY.md", "move_tenant_domain.py"}
GENERATED = re.compile(r"^site/.*-data\.js$|^site/stakeholders\.js$")


def sources(slug: str) -> list[Path]:
    out = subprocess.run(["git", "grep", "-lI", f"{slug}.ultrastable.org"], cwd=REPO, capture_output=True, text=True).stdout.split()
    return [REPO / p for p in out if not (set(Path(p).parts) & SKIP_DIRS) and Path(p).name not in SKIP_FILES and not GENERATED.match(p)]


LEDGER = REPO / "doctrine" / "decision-ledger.json"
PROBE = re.compile(r'^(\s*"probe": ".*)$', re.M)


def ledger_probes(slug: str, apply: bool = False) -> int:
    """MOVE-PROBES-1 (2026-11-30, #2930): the ledger is history and keeps the old name, except a row's `probe`, which is code: it greps a source
    file for the hostname, so it has to follow the move or CLOSED-LOOP-1 fails the change. Only `"probe":` lines are rewritten."""
    old, new = f"{slug}.ultrastable.org", f"{slug}.ultrastable.app"
    text = LEDGER.read_text(encoding="utf-8") if LEDGER.exists() else ""
    n = sum(m.group(1).count(old) for m in PROBE.finditer(text))
    if n and apply:
        LEDGER.write_text(PROBE.sub(lambda m: m.group(1).replace(old, new), text), encoding="utf-8")
    return n


def held(slug: str) -> list[str]:
    """Tracked files under .github/ that still name the old host. They are protected, so the mover reports them and never edits them; until
    they move, the old host must keep serving (a `curl -f` caller does not follow a redirect)."""
    out = subprocess.run(["git", "grep", "-lI", f"{slug}.ultrastable.org", "--", ".github"], cwd=REPO, capture_output=True, text=True).stdout.split()
    return sorted(out)


def app_slugs() -> list[str]:
    """Every tenant the fleet map or an instance file places at a <slug>.ultrastable.app host."""
    found = set()
    for p in [REPO / "doctrine" / "fleet-map.json", *sorted((REPO / "instances").glob("*/*.json"))]:
        if p.exists():
            found.update(re.findall(r"([a-z0-9-]+)\.ultrastable\.app", p.read_text(encoding="utf-8")))
    return sorted(found)


def stragglers(slug: str) -> list[str]:
    """Source files (not history, not .github) that still name the old host, plus ledger probe lines that do. Empty after a complete move."""
    left = [str(p.relative_to(REPO)) for p in sources(slug)]
    return left + (["doctrine/decision-ledger.json (probe)"] if ledger_probes(slug) else [])


def org_verdict(slug: str, status: int, location: str, is_held: bool) -> tuple[bool, str]:
    """Pure. DOMAIN-SPLIT-1 on the live system: no tenant app serves on ultrastable.org. The old host answers nothing (no record, 404, 410) or
    redirects to the same slug on ultrastable.app. The one exception is a slug a protected file still calls: there the old host keeps serving
    until that file moves, because the caller does not follow a redirect."""
    if is_held:
        return (status == 200, f"{slug}: held by a .github caller, old host answers {status}")
    if 300 <= status < 400:
        return (location.startswith(f"https://{slug}.ultrastable.app"), f"{slug}: {status} -> {location[:60]}")
    return (status != 200, f"{slug}: old host answers {status}")


def move(slug: str, apply: bool = False) -> list[str]:
    old, new, done = f"{slug}.ultrastable.org", f"{slug}.ultrastable.app", []
    n = ledger_probes(slug, apply)
    if n:
        done.append(f"doctrine/decision-ledger.json (probe lines): {n}")
    done += [f"{h}: protected, not edited; change it with a Protected-change line before the old host redirects" for h in held(slug)]
    for p in sources(slug):
        text = p.read_text(encoding="utf-8")
        if apply:
            p.write_text(text.replace(old, new), encoding="utf-8")
        done.append(f"{p.relative_to(REPO)}: {text.count(old)}")
    return done


if __name__ == "__main__":
    if sys.argv[1:2] == ["--check"]:  # every tenant on ultrastable.app: nothing in source still names its old host
        bad = {s: stragglers(s) for s in app_slugs() if stragglers(s)}
        print("domain-split ok: " + ", ".join(app_slugs()) if not bad else "\n".join(f"{s}: still named at ultrastable.org in {', '.join(f)}" for s, f in bad.items()))
        sys.exit(1 if bad else 0)
    if len(sys.argv) < 2 or not re.fullmatch(r"[a-z0-9-]+", sys.argv[1]):
        sys.exit(__doc__)
    print("\n".join(move(sys.argv[1], "--apply" in sys.argv)))
