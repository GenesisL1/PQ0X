# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The wallet page as a file: made of the files of this package and of nothing else."""
import base64
import hashlib
import re
import sys
import unittest

from lab import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import make_page as M  # noqa: E402


def loads_nothing(test, page):
    test.assertEqual(re.findall(r"""<(?:script|link|img|iframe)[^>]+(?:src|href)=["'](?!data:)""", page), [])
    test.assertNotIn("@import", page)
    rules = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page)[1]
    script, = re.findall(r"<script>(.*?)</script>", page, re.S)
    test.assertIn(f"default-src 'none'; script-src 'sha256-{base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()}';", rules)
    test.assertEqual(re.findall(r"\beval\(|new Function|document\.write|\bimport\(", script), [])


class WalletPage(unittest.TestCase):
    def setUp(self):
        self.page = M.WALLET.read_text(encoding="utf-8")

    def test_it_is_what_the_files_give(self):
        self.assertTrue(self.page == M.wallet(), "run tools/make_page.py")                  # byte for byte, with every version of Python
        self.assertNotIn("pragma solidity", self.page)

    def test_it_is_one_file_that_loads_nothing(self):
        """The browser runs the one script whose hash is in the head of the page, and nothing that could get in later."""
        loads_nothing(self, self.page)


if __name__ == "__main__":
    unittest.main()
