# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Every file says whose it is, and parts by others keep their notices, also inside the pages."""
import hashlib
import importlib.util
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
LINE = "SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0"
NOTICE = "Required Notice: Copyright 2026 Decentralized Science Labs LLC"
TERMS = "https://polyformproject.org/licenses/noncommercial/1.0.0"
OTHERS = ["Copyright (c) 2024 0xa3k5", "Copyright 2024 The Geist Project Authors", "National Institute of Standards and Technology", "Arachnid"]


def maker():
    spec = importlib.util.spec_from_file_location("make_page", ROOT / "tools" / "make_page.py")
    make = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(make)
    return make


class License(unittest.TestCase):
    def test_the_license_is_the_official_text(self):
        text = (ROOT / "LICENSE.md").read_text()
        self.assertEqual(text.split("\n")[0], NOTICE)
        # The SHA-256 of text/PolyForm-Noncommercial-1.0.0.txt in https://github.com/spdx/license-list-data
        official = text[text.index("# PolyForm Noncommercial License 1.0.0\n"):]
        self.assertEqual(hashlib.sha256(official.encode()).hexdigest(), "ffcca38841adb694b6f380647e15f17c446a4d1656fed51a1e2041d064c94cc8")

    def test_every_source_file_names_it(self):
        files = [*(ROOT / "page").glob("*/*.js"), *(p for folder in (".", "pq0x", "tools", "tests", "paper/measurements") for p in (ROOT / folder).glob("*.py"))]
        self.assertGreater(len(files), 38)
        for p in files:
            self.assertIn(LINE, "\n".join(p.read_text(encoding="utf-8").split("\n")[:2]), p)
        head = [f"// {LINE}", f"// {NOTICE}", f"// License terms: {TERMS}"]
        sent = {name: s["content"] for name, s in json.loads((ROOT / "build" / "standard-input.json").read_text())["sources"].items()}   # what publishing sends
        self.assertEqual(sent, {f"src/{n}.sol": (ROOT / "src" / f"{n}.sol").read_text() for n in ("PQ0X", "SLHDSA128s")})
        for name, text in {**sent, "Helpers.sol": (ROOT / "tests" / "Helpers.sol").read_text()}.items():
            self.assertEqual(text.split("\n")[:3], head, name)
        self.assertEqual({n: s["license"] for n, s in json.loads((ROOT / "build" / "sources.json").read_text()).items()}, dict.fromkeys(("PQ0X", "SLHDSA128sVerifier"), "PolyForm-Noncommercial-1.0.0"))

    def test_parts_by_others_keep_their_notices(self):
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()
        for line in OTHERS:
            self.assertIn(line, notices)

    def says_whose_it_is(self, path, public=True):
        page = path.read_text(encoding="utf-8")
        head = page.split("-->")[0]
        self.assertEqual([head.count("\n" + line) for line in (LINE, NOTICE, "License terms: " + TERMS)], [1, 1, 1])
        self.assertIn("<span>© 2026 Decentralized Science Labs LLC</span>", page.split("<footer")[1])
        self.assertEqual("<span>The source code is public. Anyone can read, check and run it, free for noncommercial use.</span>" in page.split("<footer")[1], public)
        self.assertLess(page.encode().index(b'<meta charset="utf-8">'), 1024 - 22)            # a browser looks for it in the first 1024 bytes only

    def has_everything_on_board(self, make, name, path, whole, others):
        data = json.loads(path.read_text(encoding="utf-8").split('<script type="application/json" id="data">')[1].split("</script>")[0])
        docs = data["docs"]
        self.assertEqual(data["fontLicense"], (ROOT / "page" / "geist-LICENSE.txt").read_text(encoding="utf-8").strip())          # the fonts are in the page, so their license is too
        self.assertEqual(docs, {n: make.document(name, n) for n in make.DOCUMENTS if n not in make.WITHOUT.get(name, ())})
        for n in whole:
            self.assertEqual(docs[n], (ROOT / make.DOCUMENTS[n]).read_text(encoding="utf-8").strip())
        for line in others:
            self.assertIn(line, docs["notices"])
        return docs

    def test_the_page_says_whose_it_is(self):
        self.says_whose_it_is(maker().WALLET)

    def test_the_page_has_everything_on_board(self):
        """The license, the risks and the notices for parts by others, all in full. tests/test_page.py opens them."""
        make = maker()
        docs = self.has_everything_on_board(make, "wallet", make.WALLET, ("legal", "license", "privacy", "terms"), OTHERS[:3])   # the page has no code of Arachnid's in it
        mit = docs["notices"].split("## The MIT License\n")[1].split("\n## ")[0]
        self.assertTrue(mit.split()[0] == "Permission" and mit.split()[-1] == "SOFTWARE.")

        [page] = (p.read_text(encoding="utf-8") for p in ROOT.glob("PQ0X-v*-privacy.html"))        # the policy as a page of its own: only text, and whose it is
        self.assertEqual([page.count(x) for x in ("<script", "http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src", NOTICE, "does not track you at all.</strong>")], [0, 1, 1, 1])


if __name__ == "__main__":
    unittest.main()
