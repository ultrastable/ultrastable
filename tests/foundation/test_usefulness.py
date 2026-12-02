"""USEFUL-1: screen, validate, cache, budget, and the ranker multiplying the factor in."""
import unittest
from datetime import datetime, timezone
from foundation import usefulness as u, prioritize

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
A = {"id": "Q-A", "title": "Q-A: air quality page shows stale numbers to readers in every city", "body": "Readers see yesterday's data. Fix the fetch."}
B = {"id": "Q-B", "title": "Q-B: fm-pr-lost probe failing", "body": "The probe that watches the probe reports fail; rename the field it reads."}


class T(unittest.TestCase):
    def test_screen_short_and_noise(self):
        self.assertEqual(u.screen({"id": "x", "title": "x", "body": ""})["score"], 1)
        self.assertEqual(u.screen({"id": "x", "title": "Q-X: bump hashes in generated data for every file in the tree", "body": ""})["by"], "screen")
        self.assertIsNone(u.screen(A))

    def test_validate_rejects_empty_or_out_of_range(self):
        self.assertIsNone(u.validate({"score": 9, "why": "x"}))
        self.assertIsNone(u.validate({"score": 3, "why": ""}))
        self.assertIsNone(u.validate("ok"))
        self.assertEqual(u.validate({"score": "4", "why": "readers", "who": "readers"})["score"], 4)

    def test_refresh_caches_and_respects_budget(self):
        calls = []
        def judge(p, m):
            calls.append(p); return {"score": 5 if "air quality" in p else 2, "who": "x", "why": "y"}
        cache = {"items": {}, "calls": {}}
        r = u.refresh([A, B], cache, judge, NOW, {**u.CONF, "per_run": 1})
        self.assertEqual(r["judged"], 1)
        u.refresh([A, B], cache, judge, NOW)
        self.assertEqual(len(calls), 2)
        u.refresh([A, B], cache, judge, NOW)  # unchanged text: no new calls
        self.assertEqual(len(calls), 2)
        self.assertEqual(u.coverage([A, B], cache), 1.0)
        changed = {**B, "body": B["body"] + " more"}
        self.assertEqual(u.factors([changed], cache)["Q-B"], 1.0)  # stale score is ignored

    def test_bad_reply_leaves_item_unscored(self):
        cache = {"items": {}, "calls": {}}
        r = u.refresh([A], cache, lambda p, m: {"status": "ok"}, NOW)
        self.assertEqual((r["failed"], u.factors([A], cache)["Q-A"]), (1, 1.0))

    def test_factor_bounds(self):
        self.assertEqual((u.factor({"score": 1}), u.factor({"score": 5}), u.factor(None)), (0.5, 1.5, 1.0))

    def test_ranker_puts_useful_item_first(self):
        conf = {"owner_held_pattern": "ROWAN", "goals": [], "label_bonus": {}, "age_cap": 0, "age_weight_per_day": 0,
                "unblocks_weight": 0, "pins": {"bonus": 0, "ids": []}, "size_divisor": {"M": 1}, "pareto_bonus": 0}
        items = [{**B, "body": B["body"] + "\nsize: M", "labels": ["p1"]}, {**A, "labels": ["p1"]}]
        conf["label_bonus"] = {"p1": 10}
        rows = prioritize.score_items(items, conf, NOW.timestamp(), {}, {"Q-A": 1.5, "Q-B": 0.75})
        self.assertEqual([r["id"] for r in rows], ["Q-A", "Q-B"])
        self.assertEqual(rows[0]["useful"], 1.5)


if __name__ == "__main__":
    unittest.main()
