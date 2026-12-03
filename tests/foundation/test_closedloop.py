"""Unit tests for foundation.closedloop module."""
import unittest
from foundation import closedloop
from pathlib import Path

class TestClosedLoop(unittest.TestCase):

    def test_axiom_check_validity(self):
        root = Path(closedloop.__file__).parents[1]
        data = closedloop.load(root)
        result = closedloop.axiom_check(root, data)
        self.assertIsInstance(result, list)

    def test_lint_check_validity(self):
        root = Path(closedloop.__file__).parents[1]
        data = closedloop.load(root)
        result = closedloop.lint_check(root, data)
        self.assertIsInstance(result, list)

    def test_consumers_check_validity(self):
        root = Path(closedloop.__file__).parents[1]
        result = closedloop.consumers_check(root)
        self.assertIsInstance(result, list)

    def test_controls_check_validity(self):
        root = Path(closedloop.__file__).parents[1]
        result = closedloop.controls_check(root)
        self.assertIsInstance(result, list)

    def test_merge_policy_check_validity(self):
        root = Path(closedloop.__file__).parents[1]
        result = closedloop.merge_policy_check(root)
        self.assertIsInstance(result, list)

if __name__ == '__main__':
    unittest.main()
