"""USEFUL-1: score each open queue item on whether finishing it actually helps someone, not on keyword hits.

The ranker (foundation/prioritize.py) matched goal keywords in titles, so on 2026-12-02 its top five were tied at 104.35 with no goal
at all: audit noise outranked work a person would notice. This module gives every open item a usefulness factor the ranker multiplies in.

  1. screen (free, no model): an item with almost no text, or one that only moves metadata, gets 1 without a model call.
  2. judge (cheap model, Workers AI): 1-5 for "who is better off when this is done, and how much". JSON out, validated, else unscored.
  3. cache: ops/usefulness.json keyed by item id and a hash of its text; an unchanged item is never judged twice.
  4. budget: at most conf calls per run and per UTC day, so the soft daily spend holds.
factor = floor + (score - 1) / 4 * (ceiling - floor); unscored is 1.0, never zero.

  python3 -m foundation usefulness             print each open item's score and factor (cache only)
  python3 -m foundation usefulness --refresh   judge unscored or changed items (needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID)
  python3 -m foundation usefulness --check     probe: fails when under half the open items carry a fresh score
"""
from __future__ import annotations
import hashlib, json, os, re, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CACHE = "ops/usefulness.json"
CONF = {"model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast", "per_run": 8, "per_day": 40, "floor": 0.5, "ceiling": 1.5,
        "min_chars": 60, "coverage_floor": 0.5}
NOISE = re.compile(r"^(bump|regenerate|refresh|sync|update) (hash|hashes|metadata|version|timestamps?|generated)\b", re.I)

PROMPT = """Rate one work item for a software system that runs itself. Be strict: most items are a 2.
Who is better off when it is done, and how much?
1 = nobody outside the system notices (bookkeeping, a probe about another probe, renaming, coverage numbers)
2 = internal hygiene that may prevent a future problem
3 = fixes a loop that is broken now, so the system keeps shipping on its own
4 = people using a live app get something they can see (a fix, a real number, a new answer)
5 = many people get a clear, lasting benefit right away
Pick the lowest level that fits. Reply with JSON only: {{"score": <1-5>, "who": "<who, under 12 words>", "why": "<one sentence>"}}

Item {id}: {title}
{body}"""


def _today(now=None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")


def digest(item: dict) -> str:
    return hashlib.sha256(f'{item["title"]}\n{item.get("body", "")}'.encode()).hexdigest()[:16]


def load(root=REPO) -> dict:
    p = Path(root) / CACHE
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("items"), dict) else {"items": {}, "calls": {}}
    except (OSError, ValueError):
        return {"items": {}, "calls": {}}


def screen(item: dict, conf=CONF) -> dict | None:
    """A verdict without a model call, or None when the item needs judging."""
    text = f'{item["title"]} {item.get("body", "")}'.strip()
    if len(text) < conf["min_chars"]:
        return {"score": 1, "who": "unclear", "why": "too little text to act on", "by": "screen"}
    if NOISE.search(re.sub(r"^[\w-]+:\s*", "", item["title"])):
        return {"score": 1, "who": "nobody", "why": "metadata-only change", "by": "screen"}
    return None


def validate(out) -> dict | None:
    """X3: a reply counts only with an integer score 1-5 and a non-empty reason."""
    if not isinstance(out, dict):
        return None
    try:
        s = int(out.get("score"))
    except (TypeError, ValueError):
        return None
    why = str(out.get("why", "")).strip()
    if not 1 <= s <= 5 or not why:
        return None
    return {"score": s, "who": str(out.get("who", "")).strip()[:80], "why": why[:200]}


def call_cf(prompt: str, model: str) -> dict:
    acct, tok = os.environ["CLOUDFLARE_ACCOUNT_ID"], os.environ["CLOUDFLARE_API_TOKEN"]
    req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}", method="POST",
        data=json.dumps({"messages": [{"role": "user", "content": prompt}], "max_tokens": 200}).encode(),
        headers={"authorization": "Bearer " + tok, "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = json.loads(r.read())["result"]["response"]
    if isinstance(text, dict):
        return text
    s, e = text.find("{"), text.rfind("}")
    return json.loads(text[s:e + 1])


def factor(entry: dict | None, conf=CONF) -> float:
    if not entry:
        return 1.0
    return round(conf["floor"] + (entry["score"] - 1) / 4 * (conf["ceiling"] - conf["floor"]), 3)


def factors(items: list[dict], cache: dict, conf=CONF) -> dict:
    """id -> factor for items whose cached score matches their current text; everything else is neutral."""
    out = {}
    for it in items:
        e = cache["items"].get(str(it["id"]))
        out[str(it["id"])] = factor(e if e and e.get("hash") == digest(it) else None, conf)
    return out


def refresh(items: list[dict], cache: dict, judge=None, now=None, conf=CONF) -> dict:
    """Screen every stale item, judge as many as the budget allows, return the new cache and what happened."""
    day = _today(now)
    used = cache.setdefault("calls", {}).get(day, 0)
    judged = screened = failed = 0
    for it in items:
        k, h = str(it["id"]), digest(it)
        if cache["items"].get(k, {}).get("hash") == h:
            continue
        v = screen(it, conf)
        if v:
            screened += 1
        else:
            if judge is None or judged >= conf["per_run"] or used >= conf["per_day"]:
                continue
            used += 1; judged += 1
            try:
                v = validate(judge(PROMPT.format(id=k, title=it["title"], body=it.get("body", "")[:1500]), conf["model"]))
            except Exception as e:  # noqa: BLE001 - one failed call leaves the item unscored, counted below
                print(f"usefulness: {k}: {type(e).__name__}: {e}", file=sys.stderr)
                v = None
            if not v:
                failed += 1
                continue
            v["by"] = conf["model"]
        cache["items"][k] = {**v, "hash": h, "at": day}
    cache["calls"] = {day: used}
    return {"judged": judged, "screened": screened, "failed": failed, "calls_today": used}


def coverage(items: list[dict], cache: dict) -> float:
    if not items:
        return 1.0
    return sum(1 for it in items if cache["items"].get(str(it["id"]), {}).get("hash") == digest(it)) / len(items)


def check(root=REPO, items=None) -> list[str]:
    from . import prioritize
    items = prioritize.load_open(root) if items is None else items
    c = coverage(items, load(root))
    return [] if c >= CONF["coverage_floor"] else [f"usefulness: {c:.0%} of {len(items)} open items carry a fresh score (floor {CONF['coverage_floor']:.0%}); run usefulness --refresh"]


def run(root=REPO, apply=False) -> dict:
    from . import prioritize
    items, cache = prioritize.load_open(root), load(root)
    ready = bool(os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID"))
    res = refresh(items, cache, call_cf if ready else None)
    res["coverage"] = round(coverage(items, cache), 3)
    if apply:
        (Path(root) / CACHE).write_text(json.dumps(cache, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return res


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if "--check" in argv:
        bad = check(); print("\n".join(bad) or "usefulness ok"); return 1 if bad else 0
    if "--refresh" in argv:
        print(json.dumps(run(apply=True))); return 0
    from . import prioritize
    cache = load()
    for it in prioritize.load_open():
        e = cache["items"].get(str(it["id"]), {})
        print(f'{it["id"]}\t{e.get("score", "-")}\t{factor(e or None)}\t{e.get("who", "")}')
    return 0
