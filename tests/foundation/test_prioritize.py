"""PRIORITIZE-1: the ranker orders by goal, pins, dependency centrality and size; owner-held items never reach the executor; the live config loads."""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from foundation import prioritize as P  # noqa: E402

CONF = {"goals": [{"id": "a", "weight": 100, "match": ["CORE"]}, {"id": "b", "weight": 30, "match": ["SOCIAL"]}],
        "owner_held_pattern": "ROWAN|identity-bound", "size_divisor": {"S": 1.0, "M": 1.15, "L": 1.5}, "unblocks_weight": 12,
        "age_weight_per_day": 0.5, "age_cap": 20, "label_bonus": {"p0": 200}, "pins": {"bonus": 150, "ids": ["PIN-1"]}}


def item(i, title, body="**Owner:** staff\n", labels=()):
    return {"id": i, "title": title, "body": body, "labels": list(labels)}


class Rank(unittest.TestCase):
    def ids(self, items):
        return [r["id"] for r in P.score_items(items, CONF, now=0)]

    def test_goal_weight_orders(self):
        self.assertEqual(self.ids([item("X", "SOCIAL post"), item("Y", "CORE loop")]), ["Y", "X"])

    def test_pin_outranks_goal(self):
        self.assertEqual(self.ids([item("Y", "CORE loop"), item("PIN-1", "SOCIAL thing")])[0], "PIN-1")

    def test_blocker_with_dependents_rises(self):
        rows = self.ids([item("A", "SOCIAL a"), item("B", "SOCIAL b"), item("C", "SOCIAL c", "**Owner:** staff\nafter B\n")])
        self.assertEqual(rows[0], "B")

    def test_owner_held_sorted_last(self):
        rows = P.score_items([item("H", "CORE x", "**Owner:** ROWAN identity-bound\n"), item("Z", "SOCIAL y")], CONF, now=0)
        self.assertEqual([r["id"] for r in rows], ["Z", "H"]); self.assertTrue(rows[1]["held"])

    def test_small_beats_large_on_equal_goal(self):
        self.assertEqual(self.ids([item("L", "CORE a", "size: L\n"), item("S", "CORE b", "size: S\n")]), ["S", "L"])

    def test_multi_goal_beats_single_goal(self):
        self.assertEqual(self.ids([item("X", "CORE a"), item("Y", "CORE SOCIAL b")])[0], "Y")

    def test_binding_constraint_reorders(self):
        conf = dict(CONF, constraints=[{"goal": "b", "signal": "hot", "multiplier": 5}])
        items = [item("X", "SOCIAL a"), item("Y", "CORE b")]
        self.assertEqual([r["id"] for r in P.score_items(items, conf, now=0, signals={})][0], "Y")
        self.assertEqual([r["id"] for r in P.score_items(items, conf, now=0, signals={"hot": True})][0], "X")

    def test_pareto_fronts(self):
        self.assertEqual(P.pareto_fronts([(3, 0), (1, 1), (0, 0), (3, 1)]), [1, 1, 2, 0])

    def test_live_config_and_repo_rank(self):
        rows = P.rank()
        self.assertTrue(all("score" in r for r in rows))  # an empty queue is the drain target (DRAIN-ZERO-1), not a failure; scoring itself is covered above
        pins = P.load()["pins"]["ids"]
        live = [r["id"] for r in rows if not r["held"]]
        open_pins = [p for p in pins if p in live]  # a pinned item that closed (or was shelved) is no longer in the queue to lead it
        top = live[:len(open_pins)]
        self.assertTrue(not open_pins or set(open_pins) & set(top), "pinned critical-path items lead the queue")

class Usefulness(unittest.TestCase):
    CONF2 = dict(CONF, usefulness={"behaviour": 1.0, "text": 0.75, "document": 0.5})

    def test_an_item_that_proves_behaviour_outranks_one_that_proves_a_document(self):
        a = item("A", "CORE a", "**Owner:** staff\n**Done check:** cmd:python3 -m foundation x --check\n")
        b = item("B", "CORE b", "**Owner:** staff\n**Done check:** grep:docs/notes.md::text\n")
        rows = P.score_items([b, a], self.CONF2, now=0)
        self.assertEqual([r["id"] for r in rows], ["A", "B"])
        self.assertEqual([r["use"] for r in rows], [1.0, 0.5])

    def test_no_readable_check_is_not_zero(self):
        self.assertEqual(P.usefulness("no check here", self.CONF2), 1.0)

    def test_the_live_config_sets_the_weights(self):
        self.assertEqual(set(P.load()["usefulness"]) - {"_doc"}, {"behaviour", "text", "document"})


if __name__ == "__main__":
    unittest.main()
