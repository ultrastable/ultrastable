# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
import unittest
class LedgerSegments(unittest.TestCase):
    def test_a_ledger_over_the_limit_seals_its_older_lines_and_drops_none(self):
        from foundation import ledger as L
        text = "".join(f'{{"n": {i}}}\n' for i in range(1000))
        sealed, kept = L.split_ledger(text, limit=2000)
        self.assertTrue(sealed and kept)
        self.assertEqual(sealed + kept, text)
        self.assertLessEqual(len(kept.encode()), 1000 + 20)
        self.assertEqual(L.split_ledger("a\\n", limit=10), ("", "a\\n"))
        self.assertEqual(L.segment_name("ops/c.jsonl", {"ops/c.part1.jsonl"}), "ops/c.part2.jsonl")


if __name__ == "__main__":
    unittest.main()
