# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""PROSE-1: no placeholder or template text reaches a published paper or the page data. Ultrastable is the foundation for any autonomous system.

  python3 -m foundation prose [--check]

The LESSONS-1 lesson `no-template-leaks` ("No placeholder or template text reaches a live page", red team, 2026-11-25). A leak is an unfilled
{field}, TODO, FIXME, lorem ipsum, undefined, NaN, [object Object], a %s or %d, or a <placeholder>, outside a code span or a link. `--check`
reads research/papers/*.md and the page data module and fails on any. Repeated boilerplate across papers is a different failure and is checked
where the papers are generated (research.sameness).
"""
from __future__ import annotations
import re, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PAPERS = "research/papers"
PAGE = "site/research-data.js"
LEAK = re.compile(r"\{[a-z_][a-z0-9_]*\}|\{\{|\}\}|\bTODO\b|\bFIXME\b|\blorem ipsum\b|\bundefined\b|\bNaN\b|\[object Object\]|%[sd]\b|<placeholder>", re.I)


def _body(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return re.sub(r"https?://\S+|`[^`]*`", "", text)


def leaks(text: str) -> list[str]:
    return sorted({m.group(0) for m in LEAK.finditer(_body(text))})


def check(root=REPO) -> list[str]:
    root = Path(root)
    files = sorted((root / PAPERS).glob("*.md")) + [root / PAGE]
    errs = []
    for f in files:
        if f.is_file() and (bad := leaks(f.read_text(encoding="utf-8"))):
            errs.append(f"{f.relative_to(root)}: template or placeholder text: {', '.join(bad)}")
    return errs


def main(argv=None) -> int:
    errs = check()
    for e in errs:
        print("prose: " + e, file=sys.stderr)
    print("prose ok: no template or placeholder text in the papers or the page data" if not errs else f"prose: {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
