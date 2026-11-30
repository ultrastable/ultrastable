#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
"""DOMAIN-SPLIT-1 (Rowan, 2026-11-29): tenant apps live at <slug>.ultrastable.app; ultrastable.org is for demonstrated public-good demos such as
Practical Solutions. This moves one tenant's hostname in every source file that names it. History (decision ledger, lessons, issues, ops state) keeps
the old name, generated files are rebuilt by scripts/regen_generated.sh, and the old host keeps serving until a redirect is added after the probes pass.
Usage: python3 scripts/move_tenant_domain.py SLUG [--apply]"""
from __future__ import annotations
import re, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "node_modules", "ops", "issues", "research", "docs"}
SKIP_FILES = {"decision-ledger.json", "LESSONS.md", "PROJECT-MEMORY.md", "catalog-info.yaml", "move_tenant_domain.py"}
GENERATED = re.compile(r"^site/.*-data\.js$|^site/stakeholders\.js$|^catalog-info\.yaml$")


def sources(slug: str) -> list[Path]:
    out = subprocess.run(["git", "grep", "-lI", f"{slug}.ultrastable.org"], cwd=REPO, capture_output=True, text=True).stdout.split()
    return [REPO / p for p in out if not (set(Path(p).parts) & SKIP_DIRS) and Path(p).name not in SKIP_FILES and not GENERATED.match(p)]


def move(slug: str, apply: bool = False) -> list[str]:
    old, new, done = f"{slug}.ultrastable.org", f"{slug}.ultrastable.app", []
    for p in sources(slug):
        text = p.read_text(encoding="utf-8")
        if apply:
            p.write_text(text.replace(old, new), encoding="utf-8")
        done.append(f"{p.relative_to(REPO)}: {text.count(old)}")
    return done


if __name__ == "__main__":
    if len(sys.argv) < 2 or not re.fullmatch(r"[a-z0-9-]+", sys.argv[1]):
        sys.exit(__doc__)
    print("\n".join(move(sys.argv[1], "--apply" in sys.argv)))
