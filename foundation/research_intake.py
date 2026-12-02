# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""RESEARCH-1 intake: reads public paper feeds and the canon list, files candidate studies, and re-reads closed pull requests.
Split from foundation/research.py (RESEARCH-SPLIT-1) so each file stays under the model-edit limit. `foundation.research` re-exports these names."""
from __future__ import annotations
import json, os, re, subprocess, urllib, xml.etree.ElementTree as ET
from pathlib import Path
from foundation.research import ISO, NOW, REPO, _issue, _t, load, studies


def _fetch(url, timeout=20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ultrastable-research/1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def intake(root=REPO, apply=False, fetch=_fetch) -> dict:
    """Read each perspective's feed, score entries by the perspective's keywords, file the best candidates; uncovered perspectives first."""
    pol = load(root)
    st = Path(root) / pol["state_dir"]
    path = st / "intake.json"
    prev = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"candidates": [], "errors": []}
    seen = {c["id"] for c in prev["candidates"]} | {s.get("source_id") for s in studies(root, pol)}
    covered = {f["perspective"] for s in studies(root, pol) for f in s["findings"]}
    order = sorted(pol["perspectives"], key=lambda k: (k in covered, k))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    cands, errors = [], []
    for persp in order:
        q = pol["intake"]["queries"].get(persp)
        if not q:
            continue
        try:
            feed = ET.fromstring(fetch(pol["intake"]["feed"].format(query=q)))
        except Exception as e:  # a feed outage is recorded and the other perspectives still run
            errors.append({"perspective": persp, "error": f"{type(e).__name__}: {e}"[:200]})
            continue
        for ent in feed.findall("a:entry", ns):
            eid = (ent.findtext("a:id", "", ns) or "").rsplit("/", 1)[-1]
            title = " ".join((ent.findtext("a:title", "", ns) or "").split())
            text = (title + " " + (ent.findtext("a:summary", "", ns) or "")).lower()
            score = sum(1 for kw in pol["perspectives"][persp] if kw in text) + (1 if persp not in covered else 0)
            if eid and eid not in seen and score >= pol["intake"]["min_score"]:
                cands.append({"id": eid, "title": title, "perspective": persp, "url": f"https://arxiv.org/abs/{eid}", "score": score, "found_at": ISO(NOW())})
                seen.add(eid)
    cands.sort(key=lambda c: (-c["score"], c["perspective"] in covered))
    filed = []
    for c in cands[: pol["intake"]["max_intake_items"]]:
        iid = "Q-RES-INTAKE-" + re.sub(r"[^A-Za-z0-9]+", "-", c["id"])
        body = (f"**Owner:** product-manager\n**Trigger:** research intake, perspective {c['perspective']}, score {c['score']}\n"
                f"**Done check:** cmd:python3 -m foundation research --probe intake:{c['id']}\n**Prediction:** research_studies >= {len(studies(root, pol)) + 1} within 336 h\n**Status:** open\n\n"
                f"Candidate study: {c['title']} ({c['url']}). Read it; if it has findings about AI systems that this system can test, add research/studies/<id>.json "
                f"with \"source_id\": \"{c['id']}\", one entry per finding (concern, claim, mechanisms with paths, metric from foundation/research.py METRICS, target, prediction). "
                f"If it has none, add its id to ops/research/intake.json \"declined\" with the reason. Either closes this item.")
        if apply and _issue(root, iid, f"ingest candidate study: {c['title'][:90]}", body, ["role:product-manager", "research"]):
            filed.append(iid)
    state = {"candidates": (cands + prev["candidates"])[:60], "declined": prev.get("declined", {}), "errors": errors, "at": ISO(NOW())}
    if apply:
        st.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
    return {"candidates": len(cands), "filed": filed, "errors": errors}


def canon(root=REPO, apply=False) -> dict:
    """CANON-1: file the next primary source of the cybernetics program that no study ingests yet (source_id canon:<id>)."""
    pol = load(root)
    cn = pol.get("canon") or {}
    have = {s.get("source_id") for s in studies(root, pol)}
    todo = [c for c in cn.get("sources", []) if f"canon:{c['id']}" not in have]
    filed = []
    for c in todo[: cn.get("per_pass", 1)]:
        iid = "Q-RES-CANON-" + c["id"]
        where = c.get("url") or "the original edition (cite publisher, year and pages)"
        body = (f"**Owner:** product-manager\n**Trigger:** research canon, next source not yet ingested\n"
                f"**Done check:** cmd:python3 -m foundation research --probe intake:canon:{c['id']}\n"
                f"**Prediction:** research_findings_met_share >= 0 within 336 h\n**Out of scope:** paraphrase from secondary sources; numbers not in the original\n**Status:** open\n\n"
                f"Read {c['title']} by {c['authors']} ({c['year']}) from {where}. Add research/studies/{c['id']}.json with \"source_id\": \"canon:{c['id']}\", "
                f"a misperception it answers for AI systems, an `essay` (a title of its own, a one-line `dek`, sections whose headings no other paper uses, written in a voice that fits this source, never the shape of an earlier paper) and findings bound to metrics in foundation/research.py METRICS, each with a mechanism path in this repository. "
                f"State the ideas in our own words with page or chapter; `research --check` refuses an essay that reuses another paper's headings or wording. Then run research --run --apply; the thought loop posts it.")
        if apply and _issue(root, iid, f"research canon: {c['title'][:80]} ({c['authors']}, {c['year']})", body, ["role:product-manager", "research"]):
            filed.append(iid)
    return {"remaining": len(todo), "filed": filed}


def _first_commit(root, rel):
    r = subprocess.run(["git", "-C", str(root), "log", "--diff-filter=A", "--format=%cI", "--", rel], capture_output=True, text=True)
    ts = r.stdout.split()
    return _t(ts[-1]) if r.returncode == 0 and ts else None


def canon_probe(root=REPO, apply=False, fetch=_fetch, now=None) -> dict:
    """CANON-2: three server-side readings so the program's health never rests on a session watching. Each late or missing step files its own Q-AUDIT-canon item.
    (1) a filed Q-RES-CANON item with no study after sla.study_h; (2) a study whose paper is not on the live /research page after sla.live_h;
    (3) a paper not in social/calendar.json after sla.social_h. A page that cannot be read is unmeasured and fails the run; it never passes."""
    pol = load(root)
    sla = (pol.get("canon") or {}).get("sla") or {"study_h": 168, "live_h": 48, "social_h": 240}
    now = now or NOW()
    root = Path(root)
    late, unmeasured = [], []
    have = {s.get("source_id") for s in studies(root, pol)}
    for c in (pol.get("canon") or {}).get("sources", []):
        rel = f"docs/issues/Q-RES-CANON-{c['id']}.json"
        if f"canon:{c['id']}" in have or not (root / rel).is_file():
            continue
        t0 = _first_commit(root, rel)
        if t0 and (now - t0).total_seconds() / 3600 > sla["study_h"]:
            late.append(("study", c["id"], f"{rel} has no study after {sla['study_h']} h"))
    cal = root / "social/calendar.json"
    posted = {p.get("paper") for p in (json.loads(cal.read_text(encoding="utf-8")).get("posts", []) if cal.is_file() else [])}
    try:
        page = fetch("https://ultrastable.io/research")
    except Exception as e:
        page = None
        unmeasured.append(f"/research unreadable: {type(e).__name__}: {e}"[:200])
    for st in studies(root, pol):
        t0 = _first_commit(root, f"research/studies/{st['id']}.json")
        if not t0:
            unmeasured.append(f"{st['id']}: no commit date")
            continue
        age = (now - t0).total_seconds() / 3600
        if page is not None and age > sla["live_h"] and f"/research/{st['id']}" not in page:
            late.append(("live", st["id"], f"paper {st['id']} not on /research after {sla['live_h']} h"))
        if age > sla["social_h"] and st["id"] not in posted:
            late.append(("social", st["id"], f"paper {st['id']} not in social/calendar.json after {sla['social_h']} h"))
    filed = []
    for kind, sid, why in late:
        iid = f"Q-AUDIT-canon-{kind}-{sid}"
        body = (f"**Owner:** product-manager\n**Trigger:** research --probe-canon, {why}\n**Done check:** cmd:python3 -m foundation research --probe-canon\n"
                f"**Prediction:** canon_late_steps <= 0 within 24 h\n**Out of scope:** hand-writing the paper or the post outside the loops\n**Status:** open\n\n"
                f"{why}. Find which loop stalled (research pass, merge lane, deploy, social run), fix that loop's cause, and re-run the probe.")
        if apply and _issue(root, iid, why, body, ["role:product-manager", "research"]):
            filed.append(iid)
    return {"late": [w for _, _, w in late], "unmeasured": unmeasured, "filed": filed}


def _gh(url) -> str:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "ultrastable-research/1", **({"Authorization": f"Bearer {tok}"} if tok else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def refresh_prs(root=REPO, repo="ultrastable/ultrastable", fetch=_gh, pages=5) -> int:
    """The last pages*100 closed pull requests, from the REST API (CI's own token when present). Author class from the opener's account."""
    raw = []
    for page in range(1, pages + 1):
        got = json.loads(fetch(f"https://api.github.com/repos/{repo}/pulls?state=closed&per_page=100&sort=created&direction=desc&page={page}"))
        raw += got
        if len(got) < 100:
            break
    def cls(u):
        login = u.get("login", "")
        if u.get("type") != "Bot" and not login.endswith("[bot]"):
            return "session"
        return "system-actions" if login.startswith("github-actions") else "system-app"
    prs = [{"repo": repo, "number": p["number"], "created_at": p["created_at"], "merged_at": p.get("merged_at"), "author": cls(p.get("user") or {})} for p in raw]
    st = Path(root) / load(root)["state_dir"]
    st.mkdir(parents=True, exist_ok=True)
    (st / "prs.json").write_text(json.dumps({"schema": "research-prs/1", "source": f"GitHub REST pulls?state=closed, last {len(prs)} closed pull requests", "fetched_at": ISO(NOW()),
                                              "note": "author: session = a code agent session under the owner's account (outside input); system-actions / system-app = opened by the system's own workflows or GitHub App",
                                              "prs": prs}, indent=0) + "\n", encoding="utf-8")
    return len(prs)
