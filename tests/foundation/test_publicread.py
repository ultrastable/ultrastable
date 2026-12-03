# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
import unittest
from foundation import publicread as pr
from unittest.mock import patch

class TestPublicRead(unittest.TestCase):
    def test_file_text(self):
        # Mock the internal _get function to avoid network calls
        with patch.object(pr, "_get", return_value="fake content"):
            self.assertEqual(pr.file_text("repo", "path"), "fake content")

    def test_is_reach_error(self):
        # Mock the cfg function to provide a predictable regex pattern
        with patch.object(pr, "cfg", return_value={"reach_error": r"not found|404"}):
            self.assertTrue(pr.is_reach_error("Not Found"))
            self.assertFalse(pr.is_reach_error("something else"))

if __name__ == "__main__":
    unittest.main()
