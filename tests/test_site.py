# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The public website that tools/make_site.py writes: what is in it, what is not, and its pages in a real browser."""
import functools
import hashlib
import http.server
import json
import os
import pathlib
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

import test_page as T
from lab import HOME, N, ROOT

sys.path.insert(0, str(ROOT / "tools"))
import ipfs  # noqa: E402

TOOL = ROOT / "tools" / "make_site.py"
MARK = '<script type="application/json" id="data">'
GUIDE = [f'docs/{p["file"]}.html' for p in json.loads((ROOT / "page" / "site" / "docs.json").read_text(encoding="utf-8"))]       # its first page is docs/index.html
PAGES = ("index.html", *GUIDE, "stats.html", "contracts.html", "terms.html", "privacy.html")
PICTURES = sorted(f"docs/pictures/{f.name}" for f in (ROOT / "docs" / "guide" / "pictures").iterdir())
NODE = {"https://rpc.genesisl1.org/"}        # with a known installation the wallet looks at the network on the screen, and at nothing else


def make(to, *options):
    return subprocess.run([sys.executable, str(TOOL), "--to", str(to), *options], capture_output=True, text=True, env={**os.environ, "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})


def serve(test, folder):
    """This folder on a web server of this computer. Gives its address."""
    quiet = functools.partial(type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None}), directory=str(folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}/"


PRICE = "https://www.coingecko.com/en/coins/genesisl1"          # the only link at the bottom that leaves the website


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def files(self):
        return {p.relative_to(self.dir).as_posix(): p.read_bytes() for p in self.dir.rglob("*") if p.is_file()}

    def page(self, name):
        return (self.dir / name).read_text(encoding="utf-8")

    def test_only_this_goes_public(self):
        self.assertEqual(make(self.dir, "--creator", HOME.creator).returncode, 0)
        there = self.files()
        self.assertEqual(set(there), {*PAGES, "404.html", "contracts/PQ0X.sol", "contracts/SLHDSA128s.sol", "contracts/standard-input.json", "contracts/PQ0X.abi.json", *PICTURES, "CNAME", ".nojekyll", "robots.txt", "sitemap.xml", "README.md", "LICENSE.md", "THIRD_PARTY_NOTICES.md", "geist-LICENSE.txt",
                                      "SHA256SUMS", "stats.json", "favicon.ico", "apple-touch-icon.png", "icon-512.png", "preview.png", "whitepaper.pdf"})
        self.assertEqual(there["whitepaper.pdf"], (ROOT / "paper" / "PQ0X-whitepaper.pdf").read_bytes())
        for name in PAGES:                                                                  # every page leads to it and to the documentation, and says at the bottom what the fee is and that the source code is public
            foot, up = there[name].decode().split("<footer")[1], "../" * name.count("/")
            self.assertIn(f'href="{up}whitepaper.pdf"', foot)
            self.assertRegex(foot, rf'href="{re.escape(up)}docs/index\.html"[^>]*>Documentation</a><a href="{re.escape(up)}stats\.html"[^>]*>Stats</a>')
            self.assertIn("Service fee: none on GenesisL1. On every other network, 0.1% of the amount or 1 wL1 per transaction.", foot)
            self.assertIn('The PQ0X protocol uses <a href="' + PRICE + '" target="_blank" rel="noopener noreferrer">wL1 coins</a> across EVM networks to lower service fees.', foot)
            self.assertIn("The source code is public. Anyone can read, check and run it, free for noncommercial use.", foot)
        for name, body in there.items():
            if name.endswith((".png", ".ico", ".webp", ".pdf")):                           # pictures, and the whitepaper, which is about the protocol
                continue
            text = body.decode()
            # Nothing says how PQ0X is installed, and nothing leads to what stays private.
            self.assertEqual([w for w in ("Install PQ0X", "make_site", "make_page", "wallet program", "{{") if w in text], [], name)
            self.assertNotRegex(text, r"/home/|\bTODO\b")
            if name.endswith(".html"):                                                     # no mark of the documents that these pages are made of is left in them
                self.assertNotRegex(re.sub(r"<(script|pre|style)\b.*?</\1>", "", text, flags=re.S), r"\]\(|\*\*|\n#+ ", name)
            if name.endswith(".html") and name not in ("index.html", "stats.html"):        # only the wallet and the stats have a script
                self.assertNotRegex(text.replace('<script type="application/ld+json">', ""), r"<script|\son\w+=|javascript:", name)
        text = there["stats.html"].decode()                                                 # that one has exactly one, and none of the parts that open a wallet
        script, = re.findall(r"<script>(.*?)</script>", text, re.S)
        self.assertIn(f"script-src '{T.hash_of(script)}'; connect-src ", text)
        self.assertEqual([w for w in ("class Account", "takeWallet", "restoreWallet", "walletsIn") if w in script], [])
        self.assertEqual(there.pop("stats.json"), b"{}\n")                                  # it belongs to the website's owner, so it has no fixed sum
        self.assertEqual(json.loads(there["contracts/PQ0X.abi.json"]), json.loads((ROOT / "build" / "PQ0X.json").read_text())["abi"])
        self.assertEqual((there["contracts/PQ0X.sol"], there["contracts/standard-input.json"]), ((ROOT / "src" / "PQ0X.sol").read_bytes(), (ROOT / "build" / "standard-input.json").read_bytes()))
        self.assertEqual(dict(line.split("  ")[::-1] for line in there.pop("SHA256SUMS").decode().splitlines()), {name: hashlib.sha256(body).hexdigest() for name, body in there.items()})
        self.assertIn("is exactly what these files give", make(self.dir, "--check").stdout)
        (self.dir / "other.html").write_text("no")
        self.assertIn("other.html does not belong to the website", make(self.dir, "--check").stderr)
        again = make(self.dir)                                                              # nothing goes online by accident
        self.assertEqual((again.returncode, "other.html: does not belong to the website. Take it out" in again.stderr), (1, True))

    def test_the_wallet_is_the_one_of_the_package(self):
        make(self.dir, "--creator", HOME.creator)
        theirs, ours = self.page("index.html"), T.FILES["wallet"].read_text(encoding="utf-8")
        data = [json.loads(page.split(MARK)[1].split("</script>")[0]) for page in (theirs, ours)]
        self.assertEqual(data[0].pop("site"), "https://pq0x.com/")
        self.assertEqual(*data)
        early, script = re.findall(r"<script>(.*?)</script>", theirs, re.S)
        self.assertEqual([script], re.findall(r"<script>(.*?)</script>", ours, re.S))
        rules = re.search(r"script-src ([^;]+);", theirs)[1].split()
        self.assertEqual(rules, [f"'{T.hash_of(s)}'" for s in (early, script)])

    def test_the_choices(self):
        creator = lambda: re.search(r'name="pq0x-creator" content="([^"]*)"', self.page("index.html"))[1]
        self.assertIn("No creator is set", make(self.dir).stdout)
        self.assertEqual((creator(), HOME.kernel in self.page("contracts.html")), ("", False))
        make(self.dir, "--creator", HOME.creator.lower(), "--domain", "Wallet.Example.org")
        self.assertEqual((creator(), (self.dir / "CNAME").read_text()), (HOME.creator, "wallet.example.org\n"))
        self.assertIn('<link rel="canonical" href="https://wallet.example.org/">', self.page("index.html"))
        self.assertEqual([x in self.page("contracts.html") for x in (HOME.kernel, HOME.checker)], [True, True])
        make(self.dir)                                          # what was chosen stays
        self.assertEqual((creator(), (self.dir / "CNAME").read_text()), (HOME.creator, "wallet.example.org\n"))
        self.assertEqual(make(self.dir, "--check").returncode, 0)
        make(self.dir, "--creator", "")
        self.assertEqual(creator(), "")
        wrong = HOME.creator[:-1] + ("a" if HOME.creator[-1] != "a" else "b")
        for options in (("--creator", "0x12"), ("--creator", wrong), ("--creator", '0x"><script>'), ("--domain", "https://pq0x.com"), ("--domain", "pq0x.com/wallet"), ("--domain", "localhost"), ("--domain", '"><b>.com')):
            refused = make(self.dir, *options)
            self.assertEqual((refused.returncode, bool(refused.stderr), "Traceback" in refused.stderr), (1, True, False), options)

    def test_who_runs_the_server(self):
        """The privacy policy of the website says who that is, and the choice stays. The policy in the wallet, which is also in every copy of it, leads there."""
        for host, name in ((None, "website that is GitHub"), ("cloudflare", "website that is Cloudflare"), ("own", "website that is Decentralized Science Labs LLC. Its server keeps no log"), ("ipfs", "copy in IPFS that is the gateway")):
            for again in (["--host", host] if host else [], []):
                self.assertIn(host or "github", make(self.dir, *again).stdout)
                said = re.search(r"see that visit in the log of the server, as with every website\. (.*?) A copy on your own device", self.page("privacy.html"))[1]
                self.assertTrue(said.startswith(f"For this {name}"), said)
                self.assertEqual((self.dir / "_redirects").exists() and self.page("_redirects"), "/* /404.html 404\n" if host == "ipfs" else False)
                self.assertEqual((self.dir / "_headers").exists() and "frame-ancestors 'none'" in self.page("_headers"), host == "cloudflare")      # only there it does something
            self.assertIn("The policy at pq0x.com names the one who runs its server.", self.page("index.html"))
            self.assertEqual(make(self.dir, "--check").returncode, 0)
        self.assertEqual(make(self.dir, "--host", "nobody").returncode, 2)

    def test_what_visitors_get(self):
        """--live loads the website like a visitor and names every file that is not the one in the folder."""
        (self.dir / "0.12").mkdir()
        (self.dir / "0.12" / "index.html").write_text("the page of an earlier contract")
        make(self.dir, "--creator", HOME.creator, "--host", "cloudflare")
        theirs = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, theirs)
        shutil.copytree(self.dir, theirs, dirs_exist_ok=True)
        (theirs / "_headers").unlink()                                                       # Cloudflare reads it, and shows it to nobody
        at = serve(self, theirs)
        good = make(self.dir, "--live", at)
        self.assertEqual((good.returncode, good.stdout.strip()), (0, f"{at} gives exactly the files of {self.dir.name}/"))
        page = (theirs / "index.html").read_text(encoding="utf-8")
        (theirs / "index.html").write_text(page.replace("</body>", '<script src="https://static.example/beacon.js"></script></body>'), encoding="utf-8")      # a host that counts visitors
        (theirs / "docs" / "keys.html").unlink()
        (theirs / "0.12" / "index.html").unlink()
        (theirs / "stats.json").write_text('{"at": 1}')                                      # belongs to the owner and has no fixed sum
        bad = make(self.dir, "--live", at.rstrip("/"))
        self.assertEqual((bad.returncode, bad.stderr.splitlines()), (1, [f"{at} is not what this folder has.", "0.12/index.html: HTTP Error 404: File not found", "docs/keys.html: HTTP Error 404: File not found", "index.html: the website gives something else"]))
        self.assertIn("index.html: ", make(self.dir, "--live", "http://127.0.0.1:9/").stderr)

    def test_the_page_of_another_contract(self):
        """It can stay in a folder with the number of its contract, for the wallets that belong to it. The new page says where it is, and only then. Nothing else can be in there."""
        make(self.dir)
        self.assertNotIn('"kept"', self.page("index.html"))
        (self.dir / "0.15").mkdir()
        (self.dir / "0.15" / "index.html").write_text("a page")
        self.assertIn(" is not what these files give", make(self.dir, "--check").stderr)
        self.assertEqual((make(self.dir).returncode, make(self.dir, "--check").returncode, self.page("0.15/index.html")), (0, 0, "a page"))
        self.assertIn('"kept":["0.15"]', self.page("index.html"))
        self.assertIn(f"{hashlib.sha256(b'a page').hexdigest()}  0.15/index.html\n", self.page("SHA256SUMS"))
        (self.dir / "0.15" / "other.html").write_text("no")
        self.assertIn("0.15/other.html does not belong to the website", make(self.dir, "--check").stderr)

    def test_the_public_repository(self):
        """As long as nobody has named the repository, nothing leads to one. After that every page does at its bottom, and so do the page about the contracts and the README, and it stays that way."""
        code = "https://github.com/example/pq0x"
        self.assertEqual(make(self.dir, "--creator", HOME.creator).returncode, 0)
        self.assertNotIn("The whole source code", self.page("contracts.html") + self.page("README.md"))
        self.assertIn("free for noncommercial use.\n\n| | |\n", self.page("README.md"))
        before = self.files()
        for wrong in ("github.com/example/pq0x", "http://github.com/example/pq0x", "https://github.com", 'https://github.com/example/"pq0x'):
            self.assertIn("is not the address of a repository", make(self.dir, "--code", wrong).stderr)
        self.assertEqual(make(self.dir, "--code", code).returncode, 0)
        self.assertEqual({n for n, body in self.files().items() if body != before[n]}, {*PAGES, "404.html", "README.md", "SHA256SUMS"})
        for name in (*PAGES, "404.html"):
            self.assertIn(f'>Smart contracts</a><a href="{code}" target="_blank" rel="noopener noreferrer">GitHub</a><a href=', self.page(name).split("<footer")[1], name)
        self.assertIn(f'The whole source code is at <a href="{code}" rel="noopener noreferrer">github.com/example/pq0x</a>: the contracts,', self.page("contracts.html"))
        self.assertIn(code, json.dumps(json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', self.page("contracts.html"), re.S)[1])))
        self.assertIn(f"The whole source code is at [github.com/example/pq0x]({code}): the contracts,", self.page("README.md"))
        self.assertEqual((make(self.dir, "--check").returncode, make(self.dir).returncode, make(self.dir, "--check").returncode), (0, 0, 0))
        self.assertIn(code, self.page("contracts.html"))
        self.assertEqual(make(self.dir, "--code", "").returncode, 0)
        self.assertEqual(self.files(), before)

    def test_where_it_is_installed(self):
        """page/installations.json has the creator of the public website, with the block and the transaction of each network. The page about the contracts leads to PQ0X on every one of these, and says nothing of it for another creator."""
        said = json.loads((ROOT / "page" / "installations.json").read_text(encoding="utf-8"))
        nets = {n["id"]: n for n in json.loads((ROOT / "page" / "networks.json").read_text(encoding="utf-8"))}
        self.assertEqual([x["id"] for x in said["networks"]], [n for n, net in nets.items() if "stop" not in net])
        for x in said["networks"]:
            self.assertEqual((set(x), x["block"] > 0, bool(re.fullmatch("0x[0-9a-f]{64}", x["transaction"]))), ({"id", "block", "transaction"}, True, True))
        kernel = N.Installation(said["creator"]).kernel
        make(self.dir, "--creator", said["creator"])
        self.assertEqual(re.findall(r'<a href="([^"]+)/address/(0x\w{40})"', self.page("contracts.html")), [(nets[x["id"]]["explorer"], kernel) for x in said["networks"]])
        make(self.dir, "--creator", HOME.creator)
        self.assertNotIn("Where it is installed", self.page("contracts.html"))

    def test_the_address_in_ipfs(self):
        """tools/ipfs.py works it out alone. What has to come out here was worked out by the importer of the IPFS project (ipfs-unixfs-importer 17.1.2 with the values of the profile unixfs-v1-2025): an empty file, one of exactly one piece,
        one of three pieces, and a hidden one, which does not count."""
        tool = lambda *a: subprocess.run([sys.executable, str(ROOT / "tools" / "ipfs.py"), *map(str, a)], capture_output=True, text=True)
        folder, car = self.dir / "folder", self.dir / "folder.car"
        (folder / "docs").mkdir(parents=True)
        for name, body in (("index.html", b"hello"), ("docs/empty.txt", b""), ("docs/exact.bin", bytes(1 << 20)), ("docs/large.bin", b"".join(hashlib.sha256(b"%d" % n).digest() for n in range(70_000))), (".nojekyll", b"")):
            (folder / name).write_bytes(body)
        want = "bafybeic3mi7lu2trvkwbyfqjaewvwg22tspkrvrs4ls2blkakgu3njqe3m"
        self.assertEqual(tool(folder, "--car", car).stdout.strip(), want)
        self.assertEqual(tool("--check", car).stdout, f"{want}\n9 blocks and 4 files, all of them right\n")
        good = car.read_bytes()
        self.assertEqual(ipfs.check(good)[2], {n: (folder / n).read_bytes() for n in ("index.html", "docs/empty.txt", "docs/exact.bin", "docs/large.bin")})          # what comes out is what went in, also in pieces
        for bad, why in ((good.replace(b"hello", b"hallo"), "is not the one that this number stands for"), (good[:good.index(b"hello") - 37] + good[good.index(b"hello") + 5:], "is missing"), (good[60:], "This is not a CAR file")):
            car.write_bytes(bad)
            self.assertIn(why, tool("--check", car).stderr)
        site, sums = self.dir / "site", lambda: (self.dir / "site" / "SHA256SUMS").read_text()
        make(site, "--creator", HOME.creator)                                                    # for GitHub first, with its own mark, which is hidden
        self.assertIn("  .nojekyll\n", sums())
        said = make(site, "--host", "ipfs").stdout
        self.assertIn(f"Its address in IPFS: {tool(site, '--car', car).stdout.strip()}\n", said)
        there = {f.relative_to(site).as_posix(): f.read_bytes() for f in site.rglob("*") if f.is_file()}
        self.assertEqual(ipfs.check(car.read_bytes())[2], there)                                 # nothing is lost on the way, so whoever takes the folder out of IPFS can check all of it
        self.assertNotIn("nojekyll", sums())
        self.assertIn(f" blocks and {len(there)} files, all of them right\n", tool("--check", car).stdout)
        for change, why in ((lambda: (site / ".hidden").write_text("x"), "SHA256SUMS lists .hidden, and there is no such file in there."), (lambda: (site / "robots.txt").write_text("x"), "SHA256SUMS lists robots.txt, and the file in there is another one.")):
            change()
            if (site / ".hidden").exists():
                (site / "SHA256SUMS").write_text(sums() + f"{hashlib.sha256(b'x').hexdigest()}  .hidden\n")
            tool(site, "--car", car)
            self.assertEqual(tool("--check", car).stderr.strip(), why)
            (site / ".hidden").unlink(missing_ok=True)
            (site / "SHA256SUMS").write_text(re.sub(r"\w+  \.hidden\n", "", sums()))

    def test_for_search_engines_and_previews(self):
        make(self.dir, "--creator", HOME.creator)
        there, titles, texts = self.files(), [], []
        names = set(there)
        for name in PAGES:
            page, at = self.page(name), "https://pq0x.com/" + ("" if name == "index.html" else name.replace("docs/index.html", "docs/"))
            one = lambda pattern: self.only(re.findall(pattern, page))
            titles.append(one(r"<title>([^<]+)</title>"))
            texts.append(one(r'<meta name="description" content="([^"]+)">'))
            self.assertLessEqual((len(titles[-1]), len(texts[-1])), (60, 155), name)
            self.assertEqual((one(r'<link rel="canonical" href="([^"]+)">'), one(r'<meta property="og:url" content="([^"]+)">')), (at, at))
            self.assertEqual(one(r'<meta property="og:image" content="([^"]+)">'), "https://pq0x.com/preview.png")
            self.assertEqual(len(re.findall(r"<h1[ >]", page)), 1, name)
            self.assertEqual(page.count('<html lang="en"'), 1)
            graph = json.loads(one(r'<script type="application/ld\+json">(.*?)</script>'))["@graph"]
            kinds = [x["@type"] for x in graph]
            self.assertIn("Organization", kinds)
            for address in re.findall(r'"https://pq0x\.com/([\w./-]*)', page):
                self.assertIn(address + "index.html" if address in ("", "docs/") else address, names, name)
            for target, part in re.findall(r'<a [^>]*href="([^"#:]*)(#[^"]*)?"', page):       # no link leads nowhere
                to = posixpath.normpath(posixpath.join(posixpath.dirname(name), target)) if target else name
                self.assertIn(to, names, name)
                if part and to in GUIDE:
                    self.assertIn(f'id="{part[1:]}"', self.page(to), f"{name} leads to {to}{part}")
            for picture in re.findall(r'<img [^>]*src="([^":]+)"', page):
                self.assertIn(posixpath.normpath(posixpath.join(posixpath.dirname(name), picture)), names, name)
            if name in GUIDE:
                trail = [(x["name"], x["item"]) for x in graph[-1]["itemListElement"]]
                self.assertEqual(trail[:2], [("PQ0X", "https://pq0x.com/"), ("Documentation", "https://pq0x.com/docs/")])
                self.assertEqual((trail[-1][1], len(trail)), (at, 2 if name == GUIDE[0] else 3))
            if name == "index.html":
                self.assertEqual(kinds, ["Organization", "WebSite", "WebApplication", "FAQPage"])
                # What a machine is told about the questions is what a person can read below the start page.
                said = [(q["name"], q["acceptedAnswer"]["text"]) for q in graph[-1]["mainEntity"]]
                self.assertEqual([(T.plain(q), T.plain(a)) for q, a in re.findall(r"<summary>(.*?)<svg.*?</summary><p>(.*?)</p>", page)], said)
                self.assertGreaterEqual(len(said), 8)
                shown = T.plain(page.split('<main ')[1].split("<footer")[0])
                for words in ("Post quantum", "Non-custodial web3 wallet", "Your keys – your coins.", "Make any asset on any EVM quantum secure right now, without waiting for a network update.", "GenesisL1", "Ethereum", "SLH-DSA"):
                    self.assertIn(words, shown)                                             # all of it without JavaScript
        self.assertEqual((len(set(titles)), len(set(texts))), (len(PAGES), len(PAGES)))
        self.assertEqual(re.findall(r"<loc>https://pq0x\.com/(.*?)</loc>", there["sitemap.xml"].decode()), ["", "docs/", *PAGES[2:], "whitepaper.pdf"])
        self.assertIn("Sitemap: https://pq0x.com/sitemap.xml", there["robots.txt"].decode())
        self.assertEqual((there["preview.png"][:8], int.from_bytes(there["preview.png"][16:20], "big"), int.from_bytes(there["preview.png"][20:24], "big")), (b"\x89PNG\r\n\x1a\n", 1200, 630))
        self.assertLess(len(there["preview.png"]), 300_000)                                # messengers leave bigger ones out
        self.assertIn("noindex", self.page("404.html"))

    def only(self, found):
        self.assertEqual(len(found), 1, found)
        return found[0]


class Browser(unittest.TestCase):
    setUpClass = classmethod(lambda cls: T.setUpModule())
    tearDownClass = classmethod(lambda cls: T.tearDownModule())

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.site = self.dir / "site"
        self.creator = HOME.creator
        self.assertEqual(make(self.site, "--creator", HOME.creator).returncode, 0)
        self.context = T.BROWSER["browser"].new_context(accept_downloads=True)
        self.addCleanup(self.context.close)
        self.asked, self.errors = [], []

    def open(self, address):
        page = self.context.new_page()
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("request", lambda r: None if r.url.startswith(("data:", "blob:")) else self.asked.append(r.url))
        page.goto(address)
        return page

    def others(self, *own):
        """Whom the pages asked besides the website itself."""
        return {u for u in self.asked if not u.startswith(own)}

    def like_github(self, route):
        """https://pq0x.com as GitHub Pages serves it: /x finds x.html, and 404.html stands for everything that is missing."""
        url = re.split("[?#]", route.request.url)[0]
        if not url.startswith("https://pq0x.com/"):
            return route.abort()
        name = url.removeprefix("https://pq0x.com/") or "index.html"
        name += "index.html" if name.endswith("/") else ""
        for n, status in ((name, 200), (name + ".html", 200), ("404.html", 404)):
            if (self.site / n).is_file():
                return route.fulfill(status=status, path=self.site / n)

    def test_at_its_address(self):
        self.context.route("**/*", self.like_github)
        page = self.open("https://pq0x.com/")
        page.wait_for_selector("#create")
        self.assertEqual(page.evaluate("creatorHere()"), HOME.creator)
        # What the website brings along is exactly what the script would draw, and the buttons work.
        self.assertTrue(page.evaluate("document.querySelector('.intro').outerHTML === startView().el.outerHTML"))
        for button, title in (("Create wallet", "Create wallet"), ("Restore", "Restore"), ("Watch an address", "Watch an address"), ("How it works", "How it works")):
            page.get_by_role("button", name=button, exact=True).first.click()
            page.locator("dialog[open]").get_by_role("heading", name=title).wait_for()
            page.keyboard.press("Escape")
            page.locator("dialog[open]").wait_for(state="detached")
        self.assertTrue(page.locator("#about").is_visible())
        page.locator(".strip").click()
        self.assertFalse(page.locator("#about").is_visible())                                # only below the start page
        page.locator("a.brand").click()
        self.assertTrue(page.locator("#about").is_visible())
        for link, words in (("terms", "Decentralized Science Labs LLC, a limited liability company"), ("privacy", "does not track you at all")):
            page.locator(f"#{link}").click()                                                 # in the wallet, so that nobody has to leave it
            page.locator("dialog[open]").get_by_text(words).first.wait_for()
            page.keyboard.press("Escape")
            page.locator("dialog[open]").wait_for(state="detached")
        page.locator("#more").click()
        self.assertEqual(page.locator("dialog[open]").get_by_text("PQ0X installation").count(), 0)
        page.keyboard.press("Escape")

        page.goto("https://pq0x.com/#creator=0x" + "77" * 20)                                # a link cannot change whose PQ0X this is
        page.wait_for_selector("#create")
        self.assertEqual((page.evaluate("creatorHere()"), page.locator("dialog[open]").count(), page.url), (HOME.creator, 0, "https://pq0x.com/"))

        page.locator("#local").click()
        with page.expect_download() as saved:
            page.get_by_role("button", name="Download this page").click()
        self.assertEqual(saved.value.suggested_filename, T.FILES["wallet"].name)
        copy = self.dir / saved.value.suggested_filename
        saved.value.save_as(copy)
        self.assertEqual(copy.read_bytes(), (self.site / "index.html").read_bytes())         # so its SHA-256 is the published one

        for name in ("contracts", "terms", "privacy.html", "docs/", "docs/keys"):
            page = self.open("https://pq0x.com/" + name)
            page.locator("a.brand").click()
            page.wait_for_url("https://pq0x.com/index.html")
        page = self.open("https://pq0x.com/some/old/page.html")
        page.get_by_role("main").get_by_role("link", name="Open the wallet").click()
        page.wait_for_url("https://pq0x.com/")
        self.assertEqual((self.errors, self.others("https://pq0x.com/")), ([], NODE))

        self.context.unroute("**/*")
        page = self.open(copy.as_uri())                          # the saved copy alone on the disk
        page.wait_for_selector("#create")
        self.assertEqual((page.evaluate("creatorHere()"), self.errors), (HOME.creator, []))
        lead = "[...document.querySelectorAll('footer a, .guide .more a')].map(a => a.href)"         # it has no pages next to it, so its links go to the website
        page.evaluate("go('guide')")
        page.locator(".guide .more").wait_for()
        self.assertEqual(set(page.evaluate(lead)), {"https://pq0x.com/" + x for x in ("docs/index.html", "stats.html", "whitepaper.pdf", "contracts.html", "terms.html", "privacy.html")} | {PRICE})
        page = self.open((self.site / "index.html").as_uri())     # the whole folder has them
        page.wait_for_selector("#create")
        self.assertEqual({(self.site / x).as_uri() for x in ("docs/index.html", "stats.html", "whitepaper.pdf", "contracts.html", "terms.html", "privacy.html")} | {PRICE}, set(page.evaluate(lead)))

    def test_saving_the_page_after_the_website_has_changed(self):
        """A tab can stay open for days. The name of what Run locally saves comes from the file itself, never from the page that is open. If the website has another version meanwhile, the sheet says so and what that means, and offers
        the page of this tab where the website still has it. A file that is not on the website's own list is not saved."""
        self.context.route("**/*", self.like_github)
        page = self.open("https://pq0x.com/")
        page.wait_for_selector("#create")
        index, old = self.site / "index.html", (self.site / "index.html").read_text(encoding="utf-8")
        data = json.loads(old.split(MARK)[1].split("</script>")[0])
        called = lambda version: f"PQ0X {version.replace('-', ' ')}"
        mine, sheet = data["version"], page.locator("dialog[open]")

        def becomes(version, contract, creator=HOME.creator):
            text = old.replace(f'"version":"{mine}","contract":"{data["contract"]}"', f'"version":"{version}","contract":"{contract}"').replace(f'name="pq0x-creator" content="{HOME.creator}"', f'name="pq0x-creator" content="{creator}"')
            index.write_text(text, encoding="utf-8")
            sums = [f"{hashlib.sha256((self.site / n).read_bytes()).hexdigest()}  {n}" for n in sorted(p.relative_to(self.site).as_posix() for p in self.site.rglob("index.html"))]
            (self.site / "SHA256SUMS").write_text("\n".join(sums) + "\n")
            return text

        def saves(button):
            with page.expect_download() as got:
                sheet.get_by_role("button", name=button).click()
            path = self.dir / "saved.html"
            got.value.save_as(path)
            return got.value.suggested_filename, path.read_text(encoding="utf-8")

        page.locator("#local").click()
        self.assertEqual(saves("Download this page"), (f"PQ0X-v{mine}-wallet.html", old))
        sheet.get_by_text("SHA256SUMS of this website has the same number.").wait_for()
        for version, contract, words in (("9.1-alpha", "9.1", "The new one does not open the wallets of this page."), ("0.15.99-alpha", data["contract"], "Both open the same wallets."), ("0.1-alpha", "0.1", "The new one does not open the wallets of this page.")):
            new = becomes(version, contract)
            sheet.get_by_role("button", name="Download this page").click()
            sheet.get_by_text(f"This website has {called(version)} now.").wait_for()
            self.assertIn(words, sheet.inner_text())
            self.assertEqual(sheet.get_by_role("button", name=f"Save {called(mine)}").count(), 0)
            self.assertEqual(saves(f"Save {called(version)}"), (f"PQ0X-v{version}-wallet.html", new))
        (self.site / data["contract"]).mkdir()                                                # the owner keeps the page of this contract
        (self.site / data["contract"] / "index.html").write_text(old, encoding="utf-8")
        becomes("9.1-alpha", "9.1")
        sheet.get_by_role("button", name="Download this page").click()
        self.assertEqual(saves(f"Save {called(mine)}"), (f"PQ0X-v{mine}-wallet.html", old))
        becomes(mine, data["contract"], "0x" + "77" * 20)                                     # the same version, and another PQ0X
        sheet.get_by_role("button", name="Download this page").click()
        sheet.get_by_text("This website belongs to another PQ0X now.").wait_for()

        index.write_text(old + "\n", encoding="utf-8")                                        # not the file that the list has: the website is being changed, or somebody has got into the server
        downloads = []
        page.on("download", downloads.append)
        sheet.get_by_role("button", name="Download this page").click()
        page.locator("#toast").get_by_text("This file is not the one that SHA256SUMS of this website lists.").wait_for()
        self.assertEqual(downloads, [])
        for way in (lambda: (self.site / "SHA256SUMS").write_text(f"{'0' * 64}  another.html\n"), (self.site / "SHA256SUMS").unlink):        # without an entry or without a list there is only the number, and the sheet says so
            way()
            page.keyboard.press("Escape")
            page.locator("#local").click()
            sheet.get_by_role("button", name="Download this page").click()
            sheet.get_by_text("Nothing was compared.").wait_for()
            shown = " ".join(sheet.inner_text().split())
            for said in (hashlib.sha256((old + "\n").encode()).hexdigest(), "SHA256SUMS of this website did not come, or does not have this file. Compare the number above with the one of the release yourself."):
                self.assertIn(said, shown.replace(" ", "") if len(said) == 64 else shown)
            self.assertNotIn("has the same number", shown)
        index.write_text("something else", encoding="utf-8")
        sheet.get_by_role("button", name="Download this page").click()
        page.locator("#toast").get_by_text("The browser did not give the file.").wait_for()
        self.assertEqual(self.errors, [])

    def test_from_ipfs(self):
        """The folder works under any address, because its pages lead to each other without the name of the website. Where a gateway shows many websites under one address, each of them could read what the wallet keeps. There the
        wallet takes no secrets, and leads to the place where this website has an address of its own."""
        cid = "b" + "afybeig" + "a2" * 25 + "q"
        self.assertEqual(len(cid), 59)

        def serves(route):
            url = re.split("[?#]", route.request.url)[0]
            for start in (f"https://gateway.example/ipfs/{cid}/", f"https://{cid}.ipfs.inbrowser.link/"):
                if url.startswith(start):
                    name = url.removeprefix(start) or "index.html"
                    return route.fulfill(path=self.site / (name + "index.html" * name.endswith("/"))) if (self.site / (name + "index.html" * name.endswith("/"))).is_file() else route.fulfill(status=404, body="")
            return route.abort()
        self.context.route("**/*", serves)
        page = self.open(f"https://gateway.example/ipfs/{cid}/")
        page.get_by_text("Other websites share this address.").wait_for()
        for button in ("Create wallet", "Restore"):
            page.get_by_role("button", name=button, exact=True).click()
            page.locator("dialog[open]").get_by_text("Open it where it has an address of its own.").wait_for()
            self.assertEqual(page.locator("dialog[open] input").count(), 0)
            page.keyboard.press("Escape")
            page.locator("dialog[open]").wait_for(state="detached")
        page.get_by_role("link", name=re.compile(r"^bafybeiga2a2.*\.ipfs\.inbrowser\.link$")).evaluate("a => { a.removeAttribute('target'); a.click(); }")
        page.wait_for_url(f"https://{cid}.ipfs.inbrowser.link/")
        page.wait_for_selector("#create")
        self.assertEqual(page.get_by_text("Other websites share this address.").count(), 0)
        page.locator("#create").click()
        page.locator("dialog[open]").get_by_text("I accept the").wait_for()
        page.keyboard.press("Escape")
        for link in page.eval_on_selector_all("footer a[href], #about a[href]", "all => all.map(a => a.href)"):       # nothing leads back to the website, which may be the reason why somebody is here
            if link != PRICE:
                self.assertTrue(link.startswith(f"https://{cid}.ipfs.inbrowser.link/") and (self.site / link.removeprefix(f"https://{cid}.ipfs.inbrowser.link/").split("#")[0]).is_file(), link)
        page.goto(f"https://{cid}.ipfs.inbrowser.link/docs/index.html")
        page.locator("a.brand").click()
        page.wait_for_url(f"https://{cid}.ipfs.inbrowser.link/index.html")
        self.assertEqual(self.errors, [])

    def test_the_documentation(self):
        """From the wallet to it, through all of its pages and back, at the address of the website and from the disk, on a desktop and on a small phone."""
        self.context.route("**/*", self.like_github)
        page = self.open("https://pq0x.com/")
        page.wait_for_selector("#create")
        with self.context.expect_page() as new:                                               # in a tab of its own, so that the wallet stays open
            page.locator("footer").get_by_role("link", name="Documentation").click()
        page = new.value
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.wait_for_url("https://pq0x.com/docs/index.html")
        for name in GUIDE[1:]:
            page.locator(".turn a[rel=next]").click()
            page.wait_for_url("https://pq0x.com/" + name)
            self.assertEqual(page.locator(".toc a[aria-current=page]").get_attribute("href"), name.removeprefix("docs/"))
        self.assertEqual(page.locator(".turn a[rel=next]").count(), 0)
        page.locator(".toc").get_by_role("link", name="Loss and theft").click()
        page.locator(".toc").get_by_role("link", name="The passphrase is forgotten").click()
        page.wait_for_url("https://pq0x.com/docs/recovery.html#the-passphrase-is-forgotten")
        self.assertTrue(70 < page.locator("#the-passphrase-is-forgotten").evaluate("e => e.getBoundingClientRect().top") < 130)      # below the bar, not under it
        page.locator("a.brand").click()
        page.wait_for_url("https://pq0x.com/index.html")
        self.context.unroute("**/*")
        for name in GUIDE:
            page = self.open((self.site / name).as_uri())
            for width in (1280, 960, 640, 340):
                page.set_viewport_size({"width": width, "height": 800})
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width, name)
                self.assertEqual((page.locator(".toc").is_visible(), page.locator(".pages").is_visible()), (width > 960, width <= 960))
            page.locator(".pages summary").click()
            self.assertEqual(page.locator(".pages a").first.inner_text(), "Get started")
            self.assertEqual(page.evaluate("Promise.all([...document.images].map(i => { i.loading = 'eager'; return i.decode().then(() => i.naturalWidth === 2 * i.getAttribute('width')); })).then(x => x.every(Boolean))"), True)
            page.close()
        self.assertEqual((self.errors, self.others("https://pq0x.com/", "file:")), ([], NODE))

    def test_a_wallet_of_another_contract(self):
        """Its page can stay on the website in a folder of its own. It finds its wallets there without a file, because the pages of one website share their storage, and who opens a file of it here is told where it is. For any
        other contract the page names no address."""
        page = (self.site / "index.html").read_text(encoding="utf-8")
        (self.site / "0.99").mkdir()
        (self.site / "0.99" / "index.html").write_text(page.replace('"contract":"0.15"', '"contract":"0.99"'), encoding="utf-8")
        make(self.site)
        self.context.route("**/*", self.like_github)
        old = self.open("https://pq0x.com/0.99/")
        old.wait_for_selector("#create")
        links = old.eval_on_selector_all("footer a[href], #about a[href]", "all => all.map(a => a.href)")
        self.assertGreater(len(links), 6)
        self.assertEqual(links.count(PRICE), 1)
        for link in links:                                                                       # everything else is one level up, and it is there
            if link == PRICE:
                continue
            self.assertTrue((self.site / link.removeprefix("https://pq0x.com/").split("#")[0]).is_file(), link)
        old.evaluate("store.save(d => { d.watch.push({address: '0x7777777777777777777777777777777777777777', name: 'One'}); })")
        file = self.dir / "old.json"
        file.write_text(json.dumps({"pq0x": "0.99", "name": "Old", "address": "0x" + "77" * 20}))
        page = self.open("https://pq0x.com/")
        page.wait_for_selector("#create")
        page.locator("#restore").click()
        page.locator("dialog[open] input[type=checkbox]").check()
        page.locator("dialog[open]").get_by_role("button", name="Continue").click()
        page.locator("dialog[open]").get_by_role("button", name="Backup file").click()
        page.locator("dialog[open] input[type=file]").set_input_files(str(file))
        page.locator("dialog[open]").get_by_role("button", name="Restore", exact=True).click()
        page.get_by_text("This file was made for PQ0X 0.99, not for 0.15. It opens with the wallet page of that version. This website still has it, at https://pq0x.com/0.99/").wait_for()
        self.assertEqual(page.evaluate("(() => { try { identityIn({pq0x: '0.98'}); } catch (e) { return e.message; } })()"), "This file was made for PQ0X 0.98, not for 0.15. It opens with the wallet page of that version.")
        again = self.open("https://pq0x.com/0.99/")
        again.wait_for_selector("#content")
        self.assertEqual(again.evaluate("store.data.watch.map(x => x.name)"), ["One"])
        self.assertEqual(page.evaluate("store.data.watch.length"), 0)
        self.assertEqual(make(self.site, "--check").returncode, 0)

    def test_who_has_a_wallet_does_not_see_the_start_page(self):
        self.context.route("**/*", self.like_github)
        page = self.open("https://pq0x.com/")
        page.wait_for_selector("#create")
        page.evaluate("store.save(d => { d.watch.push({address: '0x7777777777777777777777777777777777777777', name: 'One'}); d.current = {net: 29, wallet: null, watch: '0x7777777777777777777777777777777777777777'}; d.theme = 'dark'; })")
        self.context.add_init_script("""new MutationObserver((_, o) => { const i = document.querySelector('.intro'); if (i) { window.first = [document.documentElement.className, document.documentElement.dataset.theme, getComputedStyle(i).visibility]; o.disconnect(); } }).observe(document, {childList: true, subtree: true})""")
        page.reload()
        page.wait_for_selector(".home")
        self.assertEqual(page.evaluate("window.first"), ["own", "dark", "hidden"])
        self.assertEqual((page.locator("#about").is_visible(), page.evaluate("document.documentElement.className"), page.locator(".intro").count()), (False, "", 0))

    def test_before_pq0x_is_installed(self):
        self.assertEqual(make(self.site, "--creator", "").returncode, 0)
        self.context.route("**/*", self.like_github)
        page = self.open("https://pq0x.com/")
        self.assertIn("PQ0X is not installed on any network yet. Look around.", page.locator(".intro").inner_text())
        page.get_by_role("button", name="Create wallet").click()                     # it says so at once, and asks for nothing before
        page.get_by_text("You can make a wallet as soon as it is.").first.wait_for()
        self.assertEqual(page.locator("dialog[open] input").count(), 0)
        self.assertEqual((self.errors, self.others("https://pq0x.com/")), ([], set()))

    def test_on_this_computer(self):
        at = serve(self, self.site)
        for start in (at, (self.site / "index.html").as_uri()):
            page = self.open(start)
            page.wait_for_selector("#create")
            self.assertEqual(page.evaluate("creatorHere()"), HOME.creator)
            page.goto(start.removesuffix("index.html") + "contracts.html")
            page.get_by_text("SLHDSA128s.sol").first.wait_for()
            page.locator("a.brand").click()
            page.wait_for_selector("#create")
        self.assertEqual((self.errors, self.others("file:", at)), ([], NODE))


if __name__ == "__main__":
    unittest.main()
