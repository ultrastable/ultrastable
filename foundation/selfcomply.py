#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""SELF-COMPLY-1 (Rowan, 2026-12-01: "All ultra-stable apps must be fully self-compliant"): every app answers, in its own manifest, the
four questions /pilot asks a customer's system (doctrine/pilot-offer.json), and carries what the pilot says it includes: objectives, a loop
with a stated interval, a monthly budget the system keeps inside, and a registered tenant. The platform sells nothing it does not run itself.

  python3 -m foundation selfcomply --check     exit 1 with one line per gap in an active app (in checks.yml)
  python3 -m foundation selfcomply --table     one row per app, every part, never fails
Data: doctrine/self-compliance.json. Tests: tests/foundation/test_selfcomply.py."""
from __future__ import annotations
import json, re, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INACTIVE = {"planned", "retired", "unregistered"}  # unregistered: a manifest with no tenant entry runs nowhere, so it is measured


def _j(root: Path, rel: str):
    return json.loads((root / rel).read_text(encoding="utf-8"))


def apps(root=REPO) -> list[str]:
    return sorted(p.parent.name for p in (Path(root) / "instances").glob("*/instance.json"))


def state(slug: str, reg: dict) -> str:
    if slug == "ultrastable":
        return "self"
    t = reg.get("tenants", {}).get(slug)
    return t.get("state", "unregistered") if t else "unregistered"


def gaps(slug: str, root=REPO) -> list[str]:
    root = Path(root)
    std, offer, reg = _j(root, "doctrine/self-compliance.json"), _j(root, "doctrine/pilot-offer.json"), _j(root, "doctrine/tenant-repos.json")
    m = _j(root, f"instances/{slug}/instance.json")
    out, st = [], m.get("system_test") or {}
    for q in offer["who_for"]["questions"]:
        key = std["answer_keys"].get(q["id"])
        if not key:
            out.append(f"pilot question '{q['id']}' has no answer key in doctrine/self-compliance.json")
            continue
        a = st.get(key)
        if not isinstance(a, str) or len(a.strip()) < std["min_answer_chars"] or (q["id"] == "cost" and not re.search(r"\d", a)):
            out.append(f"system_test.{key} does not answer the pilot question: {q['ask']}")
    loop = (st.get("loop") or "").lower()
    if loop and not any(re.search(r"\b" + w + r"\b", loop) for w in std["interval_words"]):
        out.append("system_test.loop states no interval (the pilot promises loops each with a stated interval)")
    if not [g for g in m.get("goals") or [] if str(g).strip()]:
        out.append("goals is empty (the pilot promises objectives probed from the first day)")
    b = (m.get("budget") or {}).get("usd_per_month")
    if not isinstance(b, (int, float)) or b <= 0:
        out.append("budget.usd_per_month is not a positive number (the pilot promises a monthly budget the system keeps inside)")
    return out


def report(root=REPO) -> list[dict]:
    root = Path(root)
    std, reg = _j(root, "doctrine/self-compliance.json"), _j(root, "doctrine/tenant-repos.json")
    rows = []
    for s in apps(root):
        if s in std["exempt"]:
            rows.append({"app": s, "state": "exempt", "gaps": [], "why": std["exempt"][s]})
            continue
        rows.append({"app": s, "state": state(s, reg), "gaps": gaps(s, root)})
    return rows


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    rows = report()
    if "--table" in argv:
        for r in rows:
            print(f"{r['app']:<20} {r['state']:<12} {'ok' if not r['gaps'] else '; '.join(r['gaps'])}")
        return 0
    if "--check" in argv:
        bad = [(r["app"], g) for r in rows if r["state"] not in INACTIVE | {"exempt"} for g in r["gaps"]]
        for a, g in bad:
            print(f"selfcomply: {a}: {g}")
        print(f"selfcomply: {sum(1 for r in rows if r['state'] not in INACTIVE | {'exempt'})} active apps, {len(bad)} gaps")
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
