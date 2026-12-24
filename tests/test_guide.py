# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The documentation in docs/guide says what the wallet, the networks and the contract say. tests/test_recovery.py goes through its chapter on loss and theft step by step."""
import json
import re
import sys
import unittest

from lab import ROOT, checksum

sys.path.insert(0, str(ROOT / "tools"))
import guide as G  # noqa: E402
import make_page as M  # noqa: E402

NETWORKS = json.loads((ROOT / "page" / "networks.json").read_text(encoding="utf-8"))
TEXT = {p["file"]: (G.FOLDER / f'{p["file"]}.md').read_text(encoding="utf-8") for p in G.PAGES}
# In bold, short and with a capital letter, but no name of something on the screen.
NO_LABEL = {"PQ0X 0.15", "The daily key", "Three backup keys", "One", "Two", "You", "The makers of PQ0X", "Whoever sends a payment for you", "Apps and tokens", "Everybody else", "Uniswap", "PancakeSwap", "Aerodrome",
            "Make the wallet there", "The PQ0X account pays it back", "It comes on top", "A swap pays it once", "Look at what he has done", "No WalletConnect", "An approval", "A number without its text",
            "Activate the wallet", "Save the backup file", "Load the activity"}


def rows(page, first, last=None):
    """The cells of the table whose first line begins like this, without its two head lines."""
    lines = TEXT[page][TEXT[page].index(first):].split("\n\n")[0].split("\n")[2:]
    return [[c.strip() for c in x.strip().strip("|").split("|")] for x in lines]


def gas(text):
    return int(text.replace(",", ""))


class Guide(unittest.TestCase):
    def test_its_pages(self):
        self.assertEqual({f.stem for f in G.FOLDER.glob("*.md")}, set(TEXT))
        for name, text in TEXT.items():
            self.assertEqual(len(re.findall("^# ", text, re.M)), 1, name)
            self.assertNotRegex(text, r"\bTODO\b|\{\{|—", name)
        listed = re.findall(r"\(guide/([a-z]+)\.md\)", (ROOT / "docs" / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(listed, [p["file"] for p in G.PAGES])

    def test_its_links_and_pictures(self):
        heads = {name: {G.anchor(h) for h in re.findall("^##+ (.+)$", text, re.M)} for name, text in TEXT.items()}
        used = set()
        for name, text in TEXT.items():
            for target in re.findall(r"(?<!!)\[[^\]]+\]\(([^)\s]+)\)", text):
                file, _, part = target.partition("#")
                if target.startswith("https://"):
                    continue
                page = file.removesuffix(".md") or name
                if page in heads:
                    self.assertTrue(not part or part in heads[page], f"{name}: {target}")
                else:
                    self.assertTrue((G.FOLDER / file).resolve().is_file() and file in G.BESIDE, f"{name}: {target}")
            used |= set(re.findall(r"^!\[[^\]]+\]\(pictures/(.+)\)$", text, re.M))
        self.assertEqual(used, {f.name for f in (G.FOLDER / "pictures").iterdir()})

    def test_what_it_calls_things(self):
        """Whatever it tells somebody to press, choose or look for has this name on the screen."""
        code = "".join(p.read_text(encoding="utf-8") for folder in ("wallet", "shared", "stats") for p in sorted((ROOT / "page" / folder).glob("*.js")))
        code = code.replace(code[code.index("const GUIDE = ["):code.index("function guideView()")], "")
        shown = {" ".join(x.split()) for x in re.findall(r">([^<>]+)<", (ROOT / "page" / "wallet" / "template.html").read_text(encoding="utf-8"))}
        seen = set()
        for name, text in TEXT.items():
            if name == "developers":
                continue
            for bold in re.findall(r"\*\*([^*]+)\*\*", text):
                if not re.match("[A-Z]", bold) or bold[-1] in ".:" or len(bold.split()) > 6 or bold in NO_LABEL:
                    continue
                self.assertTrue(f'"{bold}"' in code or f'"{bold}."' in code or bold in shown, f"{name}: nothing on the screen is called {bold!r}")
                seen.add(bold)
        self.assertGreaterEqual(seen, {"Create wallet", "Download backup", "Activate", "Active", "Ready", "Old key", "Receive", "Request", "Send", "Continue", "Swap", "Review swap", "At least", "Permissions", "Look up", "Allow nothing", "Networks", "Network settings",
                                       "Run locally", "Offline signing", "Use a signed file", "Public wallet file", "Prepare a freeze", "Check the phrases", "Let a browser wallet pay instead", "Move it to the PQ0X account", "I have forgotten it"})

    def test_what_the_wallet_says(self):
        """The messages that the chapter on problems explains are the wallet's own."""
        code = "".join(p.read_text(encoding="utf-8") for folder in ("wallet", "shared", "stats") for p in sorted((ROOT / "page" / folder).glob("*.js")))
        said = [first.strip('"') for first, *_ in rows("help", "| It says | What it means | What to do |")]
        self.assertGreater(len(said), 12)
        self.assertEqual([x for x in said if x not in code], [])

    def test_its_costs(self):
        self.assertEqual([gas(n) for _, n in rows("fees", "| What | Gas on average |")], [M.COSTS[k] for k in ("open", "coins", "token", "guarded", "freeze", "unfreeze", "daily", "unlisted")])
        self.assertEqual([gas(n) for _, n, _ in rows("recovery", "| | Gas | On GenesisL1")], [M.COSTS[k] for k in ("freeze", "daily", "unfreeze", "open")])
        for _, n, l1 in rows("recovery", "| | Gas | On GenesisL1"):
            self.assertEqual(f"{gas(n) * 56.25e-9:.2f} L1", l1)
        table = (ROOT / "docs" / "PROTOCOL.md").read_text(encoding="utf-8").split("## Costs in gas\n\n")[1].split("\n\n")[0].split("\n")[2:]
        costs = [gas(line.split("|")[2].strip()) for line in table]
        self.assertEqual([costs[i] for i in (2, 4, 6, 8, 9, 10, 11, 12, 13)], [M.COSTS[k] for k in ("open", "coins", "token", "guarded", "freeze", "unfreeze", "daily", "unlisted", "checker")])
        self.assertIn(f'About {M.LEFT["coins"]:,} gas of each payment stay with the gas account, {M.LEFT["guarded"]:,} with the level High', TEXT["fees"])

    def test_its_networks(self):
        nets = [n for n in NETWORKS if "stop" not in n]
        table = rows("networks", "| Network | Chain ID | Coin | Swap in the wallet |")
        self.assertEqual([(a, int(b), c) for a, b, c, _, _ in table], [(n["name"], n["id"], n["coin"]) for n in nets])
        venues = {n["id"]: ", ".join(v["name"] for v in (n.get("swap") or {}).get("venues", [])) or "no" for n in nets}
        self.assertEqual({int(b): s for _, b, _, s, _ in table}, venues)
        self.assertEqual({int(b) for _, b, _, _, more in table if "fee for data" in more}, {n["id"] for n in nets if n.get("dataFee")})
        self.assertEqual({int(b) for _, b, *_ in rows("networks", "| Network | Chain ID | Why |")}, {n["id"] for n in NETWORKS if "stop" in n})
        host = lambda url: f"`{url.removeprefix('https://')}`"
        self.assertEqual(rows("networks", "| Network | Node | For old blocks |"), [[n["name"], host(n["node"]), ", ".join(map(host, n.get("past", []))) or "the same"] for n in nets])
        usdc = {n: a.strip("`") for n, a in rows("networks", TEXT["networks"][TEXT["networks"].index("### USDC"):].split("\n\n")[1].split("\n")[0])}
        self.assertEqual(usdc, {n["name"]: checksum(n["usdc"]) for n in nets if n.get("usdc")})
        part = TEXT["networks"].split("### wL1")[1]
        wl1 = {n: a for names, a in re.findall(r"^\| (.+) \| `(0x\w{40})` \|$", part, re.M) for n in names.split(", ")}
        self.assertEqual(wl1, {n["name"]: checksum(n["wl1"]) for n in nets if n.get("wl1")})
        names = [n["name"] for n in nets if n.get("dataFee")]
        self.assertIn(f'On {", ".join(names[:-1])} and {names[-1]} a small fee for data comes on top', TEXT["fees"])
        for venue in ("Uniswap", "PancakeSwap", "Aerodrome"):
            line = re.search(rf"^- \*\*{venue}\*\*.*$", TEXT["networks"], re.M)[0]
            self.assertEqual({n["name"] for n in nets if n["name"].removesuffix(" (test network)") in line.replace("Ethereum's", "")}, {n["name"] for n in nets if venue in venues[n["id"]]}, venue)

    def test_its_reference_of_the_contract(self):
        """Every function, event and error of the contract is there with its arguments, and nothing else."""
        text, abi = TEXT["developers"], json.loads((ROOT / "build" / "PQ0X.json").read_text())["abi"]
        part = lambda a, b: text.split(f"## {a}\n")[1].split(f"\n## {b}\n")[0]
        named = lambda t: set(re.findall(r"`(\w+)(?=[(`])", t))
        kinds = {k: {x["name"]: [i["name"] for i in x["inputs"]] for x in abi if x["type"] == k} for k in ("function", "event", "error")}
        self.assertEqual({w for w in named(part("Functions", "Events")) if w != "eth_call"}, set(kinds["function"]))
        for a, b, kind in (("Events", "Errors", "event"), ("Errors", "What your app should not expect", "error")):
            table = {n: [x for x in inside.split(", ") if x] for n, inside in re.findall(r"^\| `(\w+)(?:\(([^)]*)\))?`", part(a, b), re.M)}
            self.assertEqual(table, kinds[kind])
        status = next(x for x in abi if x.get("name") == "status")
        self.assertEqual(re.findall(r"^\| `(\w+_)` \| (\w+) \|", text, re.M), [(o["name"], o["type"]) for o in status["outputs"]])
        # the three structs that a payment is made of, field by field
        execute = next(x for x in abi if x.get("name") == "execute")
        for name, given in zip(("Call", "Terms", "Auth"), execute["inputs"]):
            fields = re.search(rf"struct {name}\s*\{{([^}}]*)\}}", text)[1]
            self.assertEqual([tuple(x.split()) for x in fields.split(";") if x.strip()], [(c["type"], c["name"]) for c in given["components"]], name)
        self.assertIn("36600557005b363d3d373d3d3d363d73 <PQ0X, 20 bytes> 5af43d82803e903d91603157fd5bf3", text)

    def test_the_converter(self):
        html, sections = G.blocks("# One `x`\n\nSome **bold** [link](keys.md#the-keys) and `a < b [c](d)`.\n\n## Two, \"three\"\n\n1. first\n   - inside\n   - more\n2. second\n\n| A | N |\n|---|---:|\n| x | 1 |\n\n> note\n>\n> more\n\n```js\na < b\n\n  c\n```")
        self.assertEqual(sections, [("two-three", 'Two, "three"')])
        for part in ("<h1>One <code>x</code></h1>", '<p>Some <strong>bold</strong> <a href="keys.html#the-keys">link</a> and <code>a &lt; b [c](d)</code>.</p>', '<h2 id="two-three">Two, "three"</h2>',
                     '<ol class="numbers"><li>first<ul class="dots"><li>inside</li><li>more</li></ul></li><li>second</li></ol>', '<tr><td>x</td><td class="n">1</td></tr>',
                     '<div class="note warn"><p>note</p>\n<p>more</p></div>', '<pre tabindex="0"><code>a &lt; b\n\n  c</code></pre>'):
            self.assertIn(part, html)
        for wrong in ("[x](../PROTOCOL.md)", "[x](other.md)", "[x](../../pq0x/cli.py)"):            # nothing leads out of the documentation
            with self.assertRaises(SystemExit):
                G.blocks(wrong)


if __name__ == "__main__":
    unittest.main()
