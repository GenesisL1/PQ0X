# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Both pages in a real browser, in front of the test chain, next to the wallet program.

These tests need Playwright (pip install playwright) and Chrome, or the browser of: playwright install chromium
Without them they are skipped.
"""
import base64
import builtins
import contextlib
import getpass
import hashlib
import html
import io
import itertools
import json
import os
import pathlib
import re
import tempfile
import unittest

from lab import A, COIN, HOME, ROOT, C, W, Lab, Node, backup, daily, hx, keccak256, keys, lab, set_fee, to_bytes
from pq0x import __version__, cli, slh
from pq0x.abi import checksum, encode

try:
    from playwright.sync_api import Error, sync_playwright
except ImportError:
    sync_playwright = None

FILES = {"wallet": ROOT / f"PQ0X-v{__version__}-wallet.html"}         # a program of tests for another page adds that
SITE = "https://pq0x.test/"
SCREEN = "#content :is(.home, .intro, .narrow)"
NODES = {n["node"].rstrip("/"): n["id"] for n in json.loads((ROOT / "page" / "networks.json").read_text(encoding="utf-8"))}
PASSPHRASE = "violet harbour ladder 73 quartz"
TO = checksum("0x" + "77" * 20)
BROWSER = {}


class Screen(io.StringIO):
    def isatty(self):
        return True


def hash_of(script):
    """What the rules of a page call this script."""
    return "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()


def plain(markup):
    """The words of a piece of HTML."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def mixed_up(words):
    """The same words in an order that their checksum refuses. It would accept one order in 256."""
    for n in range(1, len(words)):
        order = words[n:] + words[:n]
        try:
            keys.from_phrase(" ".join(order))
        except ValueError:
            return order


def setUpModule():
    if not sync_playwright:
        raise unittest.SkipTest("Playwright is not installed")
    BROWSER["driver"] = driver = sync_playwright().start()
    args = ["--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"] + ["--no-sandbox"] * (hasattr(os, "geteuid") and os.geteuid() == 0)     # it reaches nothing outside
    for options in ({}, {"channel": "chrome"}, {"executable_path": os.environ.get("PQ0X_CHROME", "/usr/bin/google-chrome")}):
        with contextlib.suppress(Error):
            BROWSER["browser"] = driver.chromium.launch(args=args, **options)
            return
    driver.stop()
    raise unittest.SkipTest("Playwright found no browser")


def tearDownModule():
    if "browser" in BROWSER:
        BROWSER["browser"].close()
        BROWSER["driver"].stop()


class Device:
    """A browser of its own with one of the pages in it. Only the nodes of the networks that a test gives answer."""

    def __init__(self, test, nodes=None, offline=False, page="wallet", start=None):
        self.nodes, self.files, self.asked, self.errors = nodes or {}, pathlib.Path(tempfile.mkdtemp(dir=test.dir)), [], []
        self.context = BROWSER["browser"].new_context(offline=offline, accept_downloads=True)
        if offline:                                          # nothing gets out in any browser. Some, such as Chromium 149 on Linux, do not tell the page so, and the page goes by what the browser says
            self.context.add_init_script("Object.defineProperty(Navigator.prototype, 'onLine', {get: () => false, configurable: true})")
        test.addCleanup(self.context.close)
        self.context.route("**/*", self.answer)
        self.page = self.context.new_page()
        self.page.set_default_timeout(60_000)
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(FILES[page].as_uri() if offline else SITE + FILES[page].name + (f"#creator={HOME.creator}" if start is None else start))
        self.page.wait_for_selector(SCREEN)

    def answer(self, route):
        url, request = route.request.url, route.request
        if url.startswith("file:"):
            return route.continue_()
        for file in FILES.values():
            if re.split("[?#]", url)[0] == SITE + file.name:
                return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=file.read_text(encoding="utf-8"))
        self.asked.append(url)
        node = self.nodes.get(url.rstrip("/")) or self.nodes.get(NODES.get(url.rstrip("/")))     # by its address, or by its network
        if not node:
            return route.abort()
        call = json.loads(request.post_data)
        got = node(call["method"], call["params"])
        if got is None:                                                                          # it is there, and says nothing
            return route.abort()
        return route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps({"jsonrpc": "2.0", "id": call["id"], **got}))

    # ---- what a person does

    def js(self, code, value=None):
        return self.page.evaluate(code, value)

    @property
    def sheet(self):
        return self.page.locator("dialog[open]").last

    def wait(self, text):
        try:
            self.sheet.get_by_text(text).first.wait_for(timeout=60_000)
        except Error:
            raise AssertionError(f"{text!r} did not come. The sheet says: {self.page.locator('dialog[open]').all_inner_texts()}") from None
        return self.sheet.inner_text()

    def press(self, *names, where=None):
        for name in names:
            (where or self.sheet).get_by_role("button", name=name, exact=True).first.click()

    def press_link(self, name):
        """A button in the page, not in a sheet."""
        self.page.locator("#content").get_by_role("button", name=name, exact=True).click()

    def choose(self, name):
        self.sheet.get_by_role("button", name=name).first.click()

    def finish(self, name="Done"):
        self.press(name)
        self.page.locator("dialog[open]").first.wait_for(state="detached")

    def fill(self, label, text):
        self.sheet.get_by_label(label, exact=True).first.fill(text)

    def give(self, label, *files):
        self.sheet.get_by_label(label, exact=True).set_input_files([str(f) for f in files])

    def type_words(self, words):
        """Into a field without words yet. While one phrase is being signed, its field stays open, and the next phrase gets a field of its own."""
        self.sheet.locator(".typed:not(:has(.ok)) + .field input.mono").fill(" ".join(words) + " ")

    def passphrase(self):
        self.fill("Passphrase", PASSPHRASE)
        self.fill("Again", PASSPHRASE)
        self.press("Continue")

    def unlock(self):
        self.wait("Unlock ")
        self.fill("Passphrase", PASSPHRASE)
        self.press("Unlock")

    def saves(self, do):
        """Do something that saves a file, and give the file."""
        with self.page.expect_download() as got:
            do()
        path = self.files / got.value.suggested_filename
        got.value.save_as(path)
        return path

    def accept(self):
        self.wait("Subject to security audit. Use test amounts only.")
        self.sheet.locator("input[type=checkbox]").check()
        self.press("Continue")

    # ---- the wallet page

    def create(self, guarded=False):
        """The three phrases on paper."""
        self.page.locator("#create").click()
        self.accept()
        self.sheet.locator(f"input[name=policy][value={'yes' if guarded else 'no'}]").check()
        self.press("Continue", "I have three sheets")
        paper = []
        for n in range(1, 4):
            self.wait(f"Backup key {n} of 3")
            words = self.sheet.locator(".words li").all_inner_texts()
            self.press("I have written them down")
            self.type_words([words[int(t) - 1] for t in self.sheet.locator(".typed span").all_inner_texts()])
            self.press("Check")
            paper.append(words)
        self.passphrase()
        self.wait("This is your PQ0X account, with the same address on every network.")
        shown = self.sheet.locator(".offer").inner_text().split("\n", 1)                                # the name of the account, and then its address
        assert shown[0] == "PQ0X account", shown
        self.address = shown[1].replace("\n", "")
        self.backup = self.saves(lambda: self.press("Download backup"))
        self.wait("Your wallet is ready")
        self.finish("Later")
        return paper

    def restore(self, *files):
        self.page.locator("#restore").click()
        if not self.js("Boolean(store.data.accepted)"):
            self.accept()
        self.choose("Backup file")
        self.give("Backup file", *files)
        self.press("Restore")
        self.wait("is back")
        self.finish()

    def standing(self, word):
        self.page.locator("#standing").get_by_text(word, exact=True).wait_for()

    def still(self):
        """Wait until the page shows what has changed. It draws a moment after a button is let go, and never under a finger."""
        self.js("() => new Promise(done => setTimeout(() => requestAnimationFrame(() => requestAnimationFrame(done)), 250))")

    def prompt(self):
        """What the home screen asks for now."""
        self.still()
        return self.page.locator("#content .under").inner_text()

    def gas_account(self):
        """The address that the sheet asks to send coins to."""
        self.wait("Send about")
        return checksum(re.search(r"0x[0-9a-fA-F]{40}", re.sub(r"\s", "", self.sheet.inner_text()))[0])

    def send(self, word="Send"):
        """Say yes to what the review shows. Gives what it has shown."""
        shown = self.wait("Network fee")
        self.press(word)
        self.wait("Transaction")
        self.finish()
        return shown

    def activate(self, l, coins=COIN):
        """The wallet pays for it itself, from its own gas account."""
        self.page.locator("#open").click()
        self.gas = self.gas_account()
        l.pay(self.gas, coins)
        self.wait("goes live")
        self.send("Activate")
        self.standing("Active")

    def pay(self, much):
        self.press("Send", where=self.page.locator(".acts"))
        self.page.locator("#to").fill(TO)
        self.page.locator("#amount").fill(much)
        self.page.locator("#review").click()

    def offline_signing(self, what):
        self.page.locator("#more").click()
        self.press("Offline signing")
        self.choose(what)

    # ---- a list of networks

    def row(self, net):
        return self.page.locator(f'[data-row="{net}"]')

    def stands(self, net, word):
        self.row(net).locator(".tag").get_by_text(word, exact=True).wait_for()


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name

    def device(self, *a, **k):
        d = Device(self, *a, **k)
        self.addCleanup(lambda: self.assertEqual(d.errors, []))
        return d


class SameAsTheProgram(Case):
    def test_a_node_gets_eight_questions_at_once(self):
        """The others wait for their turn. When the node has said nothing for half a minute, they end with the one that did not wait, and nobody waits for hundreds of half minutes. A transaction never waits."""
        d = self.device()
        said = d.js("""async () => {
            const load = window.fetch, later = window.setTimeout, go = []; let open = 0, most = 0, sent = 0;
            window.setTimeout = (f, ms, ...a) => later(f, ms === 30000 ? 700 : ms, ...a);
            window.fetch = (url, o) => new Promise((done, no) => { open++; most = Math.max(most, open); const {method} = JSON.parse(o.body); if (method === "eth_sendRawTransaction") sent = open;
                const end = f => { open--; f(); }; o.signal.addEventListener("abort", () => end(() => no(new Error("late")))); go.push(() => end(() => done(new Response(JSON.stringify({jsonrpc: "2.0", id: 1, result: method})))) ); });
            const ask = n => Array.from({length: n}, (_, i) => post("https://one.example", "eth_call", [i]).then(() => "answer", e => e.message)), first = ask(20), out = [];
            await wait(50); out.push(open);
            const tx = post("https://one.example", "eth_sendRawTransaction", ["0x"]); await wait(20); out.push(sent);
            const other = post("https://two.example", "eth_call", []); await wait(20); out.push(open);
            while (go.length) { go.shift()(); await wait(5); }
            out.push([...new Set(await Promise.all(first))].join(), await tx, await other, most);
            const start = Date.now(), late = await Promise.all(ask(40)); out.push([...new Set(late)].join(), Date.now() - start < 1500, open, lineAt("https://one.example").open);
            window.fetch = load; window.setTimeout = later; return out; }""")
        self.assertEqual(said, [8, 9, 10, "answer", "eth_sendRawTransaction", "eth_call", 10, "one.example did not answer.", True, 0, 0])

    def test_the_gas_account(self):
        """It comes from the seed of the daily key, one way only, so a backup file brings it back. Here and there it is the same."""
        d, digest = self.device(), hashlib.sha256(b"anything").digest()
        for n in range(8):
            seed = hashlib.sha256(b"public test seed %d" % n).digest()
            theirs = C.Payer(keys.gas_secret(seed))
            secret, address, signed = d.js("""([s, d]) => {
                const k = X.gasSecret(bytes(s));
                return [hex(k), checksum(X.keccak(X.payerPoint(k)).slice(12)), X.payerSign(k, bytes(d)).map(String)]; }""", [seed.hex(), digest.hex()])
            self.assertEqual((secret, address), (keys.gas_secret(seed).hex(), theirs.address))
            self.assertEqual(tuple(int(n) for n in signed), theirs._sign(digest))

    def test_the_service_fee_of_an_amount(self):
        """The page counts like the program, and tests/test_fee.py compares the program with the contract."""
        d = self.device()
        amounts = [0, 1, 199, 200, 10_000, 10_399, 123_456_789_012_345_678_901, (1 << 256) - 1]
        for rate in (1, 3, 25, 50):
            self.assertEqual(d.js("([v, r]) => v.map(n => String(shareOf(n, r)))", [[str(n) for n in amounts], rate]), [str(W.share(n, rate)) for n in amounts])
            for have in amounts[:-1]:
                most = int(d.js("([h, r]) => String(mostOf(BigInt(h), r))", [str(have), rate]))
                self.assertLessEqual(most + W.share(most, rate), have)
                self.assertGreater(most + 1 + W.share(most + 1, rate), have)

    def test_the_gas_of_a_payment_that_is_not_signed_yet(self):
        """What the review names before the daily key signs, and what the transaction then offers. The tests of the contract compare the program's figures with what payments take."""
        d, a = self.device(), lab().account(tag=b"figures")[0]
        terms = {"submitter": A.ZERO, "maxGasPrice": "0", "maxRefund": "0", "feeRate": 0, "feeToken": A.ZERO, "feePrice": "0"}
        back, seen = {"submitter": TO, "maxGasPrice": str(10 ** 10), "maxRefund": str(10 ** 16)}, set()
        for chain, guarded, fee, paid, calls in itertools.product((29, 1, 137, 143), (False, True), ({}, {"feeRate": 50}, {"feeToken": TO, "feePrice": str(10 ** 18)}), ({}, back), ([50_000], [50_000, 123_457, 80_001])):
            r = {"kind": "spend", "chain": chain, "guarded": guarded, "calls": [{"target": TO, "value": "0", "data": "0x", "minGas": g} for g in calls], "terms": {**terms, **fee, **paid}}
            there = d.js("async t => { const r = fromJSON(t), g = await new Account(netOf(r.chain), {address: ZERO}).gas(r); return [g.gas, g.limit]; }", json.dumps(r))
            self.assertEqual(there, list(a.gas(r)), (chain, guarded, fee, paid, calls))
            seen.add(tuple(there))
        self.assertEqual(len(seen), 8 + 3 * 20)                                                  # each of these things counts: GenesisL1 has no fee, and one call pays a share like a price

    def test_nists_examples(self):
        """The page makes the keys and signatures that NIST publishes, byte for byte, and takes and refuses the right ones."""
        d, v = self.device(), json.loads((ROOT / "tests" / "vectors.json").read_text())

        def message(t):
            m, c = bytes.fromhex(t["message"]), bytes.fromhex(t.get("context", ""))
            return (bytes([0, len(c)]) + c + m if t["external"] else m).hex()
        self.assertEqual(d.js("l => l.map(x => X.hex(X.keygen(bytes(x)).pk))", [t["skSeed"] + t["skPrf"] + t["pkSeed"] for t in v["keygen"]]), [t["pk"].lower() for t in v["keygen"]])
        for t in v["sign"]:
            self.assertEqual(d.js("([m, sk, r]) => X.hex(X.signInternal(bytes(m), bytes(sk), bytes(r)))", [message(t), t["sk"], t["random"] or t["sk"][64:96]]), t["signature"].lower())
        self.assertEqual(d.js("l => l.map(([m, s, k]) => X.verifyInternal(bytes(m), bytes(s), bytes(k)))", [[message(t), t["signature"], t["pk"]] for t in v["verify"]]), [t["testPassed"] for t in v["verify"]])

    def test_keys_signatures_and_locked_files(self):
        d, digest = self.device(), hashlib.sha256(b"anything").digest()
        for n in (1, 2):
            secret = hashlib.sha256(b"public test backup %d" % n).digest()
            public, signature = d.js("([s, d]) => { const k = X.backupKey(bytes(s)); return [hx(k.pk), hx(X.sign(bytes(d), k.sk))]; }", [secret.hex(), digest.hex()])
            self.assertEqual(public, hx(backup(n).public))
            self.assertTrue(slh.verify(digest, to_bytes(signature), backup(n).public))
            check = "([m, s, k]) => X.verify(bytes(m), bytes(s), bytes(k))"
            own = backup(n).sign(digest)
            bad = own[:5000] + bytes([own[5000] ^ 1]) + own[5001:]
            self.assertEqual([d.js(check, [digest.hex(), s.hex(), hx(backup(n).public)]) for s in (own, bad)], [True, False])
            self.assertEqual(d.js("s => toPhrase(bytes(s)).join(' ')", secret.hex()), keys.to_phrase(secret))
            self.assertEqual(d.js("w => hex(fromPhrase(w.split(' ')))", keys.to_phrase(secret)), secret.hex())
        seed = hashlib.sha256(b"public test seed").digest()
        theirs = d.js("([s, p]) => X.lock(bytes(s), p, 'daily key')", [seed.hex(), PASSPHRASE])
        self.assertEqual(keys.unlock(theirs, PASSPHRASE, "daily key"), seed)
        self.assertEqual(d.js("([b, p]) => hex(X.unlock(b, p, 'daily key'))", [keys.lock(seed, PASSPHRASE, "daily key", n=1 << 14), PASSPHRASE]), seed.hex())
        whole, split = "\u00a0Мой сейф: ёлка, йод, Zoë ", "Мой сейф: е\u0308лка, и\u0306од, Zoe\u0308"                # the same for a person, not for a computer
        self.assertNotEqual(whole.strip(), split)
        self.assertEqual(d.js("([b, p]) => hex(X.unlock(b, p, 'daily key'))", [keys.lock(seed, whole, "daily key", n=1 << 14), split]), seed.hex())
        self.assertEqual(keys.unlock(d.js("([s, p]) => X.lock(bytes(s), p, 'daily key', 1 << 14)", [seed.hex(), split]), whole, "daily key"), seed)
        self.assertEqual(d.js("s => hx(X.dailyKey(bytes(s), 8453).pk)", seed.hex()), hx(keys.Daily(seed, 8453).public))
        for p in ("short", "aaaaaaaaaaaaaaaaaaaa", "abcabcabcabcabcabc", "abcdefghijklmnopq", "my password 1234567", PASSPHRASE):
            self.assertEqual(d.js("weakness", p), keys.weakness(p))

    def test_a_wallet_out_of_its_first_transaction(self):
        """The list of chains says whose PQ0X it was. A list that is cut off or left out never gives a wrong wallet."""
        l, b, other = lab(), [backup(n).public for n in (1, 2, 3)], checksum("0x" + "0c" * 20)
        d = self.device({29: l.node})
        read = """async ([hash, address, creator]) => { try { const {identity: i} = await rebuild(netOf(29), hash, address, creator); return [i.address, i.home.creator, Object.keys(i.chains)]; }
            catch (e) { return e.message; } }"""
        list_, end = "The list of chains in this transaction does not fit the address.", W.MANIFEST
        for tag, more, cut, creator, answer in ((71, {}, lambda x: x, other, None), (72, {1: (bytes([7]) * 32, True)}, lambda x: x, None, None), (73, {}, lambda x: x[:-40], None, list_),
                                                (74, {}, lambda x: x[:x.index(end)], HOME.creator, None), (75, {}, lambda x: x[:x.index(end)], other, "If yours has another creator"),
                                                (76, {}, lambda x: x[:x.index(end)], None, "does not say whose PQ0X it used"), (77, {1: (bytes([7]) * 32, True)}, lambda x: x[:x.index(end)], HOME.creator, "left out the list of chains")):
            i = A.Identity(b, {29: (daily(29, tag).public, False), **more})
            tx = C.send(l.chain, l.payer, HOME.kernel, cut(W.Account(l.chain, i).open_data()))["transactionHash"]
            said = d.js(read, [tx, None, creator])
            if answer:
                self.assertIn(answer, said, tag)
            else:
                self.assertEqual(said, [i.address, HOME.creator, [str(c) for c in sorted(i.chains)]], tag)

    def test_requests_and_what_they_say(self):
        """A request that is made here reads the same there, and the other way round, and has the same digest."""
        d, l = self.device(), lab()
        a, key = l.account(chains={8453: (daily(8453).public, True), 1: (daily(1).public, False)}, tag=b" page")
        token, data = checksum("0x" + "12" * 20), lambda name, *v: keccak256(name.encode())[:4] + encode(name[name.index("(") + 1:-1].split(","), v)
        calls = [W.call(TO, 125 * 10 ** 16), W.token_call(token, TO, 1_000_001, 6), W.token_call(token, TO, 5), W.nft_call(token, a.address, TO, 7),
                 W.call(token, 0, data("approve(address,uint256)", TO, (1 << 256) - 1)), W.call(token, 3, data("setApprovalForAll(address,bool)", TO, True)),
                 W.call(token, 0, data("transferFrom(address,address,uint256)", a.address, TO, 9)), W.call(token, 0, data("safeTransferFrom(address,address,uint256,uint256,bytes)", a.address, TO, 4, 20, b"")),
                 W.call(token, 0, data("safeTransferFrom(address,address,uint256,uint256,bytes)", a.address, TO, 4, 20, b"more")), W.call(token, 1, b"\x01\x02\x03\x04\x05"),
                 {**W.call(HOME.kernel, 0, A.PQ0X.call("setServiceFee", 25, token, 5 * 10 ** 17)), "decimals": 18}, W.call(HOME.kernel, 0, A.PQ0X.call("setServiceFee", 0, token, 7)), W.call(HOME.kernel, 0, A.PQ0X.call("setServiceFee", 0, A.ZERO, 0)),
                 W.call(HOME.kernel, 0, A.PQ0X.call("setServiceFee", 10, A.ZERO, 0) + b"\0"), W.call(HOME.kernel, 0, A.PQ0X.call("setFeeReceiver", TO)), W.call(HOME.kernel, 0, A.PQ0X.call("setFeeReceiver", TO) + b"\0")]
        now, text = l.chain.now(), "example.org wants you to sign in\n\nNonce: 12\u202e \u2713"
        spend = {**a._request("spend", epoch=1, nonce=0, guarded=False, calls=[{**c, "minGas": 50_000} for c in calls], terms={"submitter": A.ZERO, "maxGasPrice": "0", "maxRefund": "0", "feeRate": 0, "feeToken": A.ZERO, "feePrice": "0"}, deadline=now + 3600)}
        requests = [spend, {**spend, "terms": {"submitter": TO, "maxGasPrice": str(10 ** 10), "maxRefund": str(10 ** 16), "feeRate": 50, "feeToken": A.ZERO, "feePrice": "0"}}, a.freeze_request(), a.freeze_request(forever=True), a.reset_request(guarded=True),
                    a.reset_request(new_daily=daily(29, 5)), a.reset_request(backups=[a.backups[0], backup(9).public, a.backups[2]]), a.message(A.message_hash(text), text=text), a.message(bytes(32), caller=TO)]
        for r in requests:
            digest, said, again, at = d.js("t => { const r = fromJSON(t), i = r.identity && identityOf(r.identity.backups, r.identity.chains, r.identity.creator); return [hx(digestOf(r)), asText(describe(r)), toJSON(r), i?.address ?? null]; }", json.dumps(r))
            self.assertEqual(digest, hx(A.digest(r)), r["kind"])
            self.assertEqual(said, A.describe(r), r["kind"])
            self.assertEqual(json.loads(again), r)
            self.assertIn(at, (None, a.address))
            for act, lines in d.js("t => { const r = fromJSON(t), said = describe(r).calls; return [...reviewOf(r).querySelectorAll('.act')].map((x, i) => [x.textContent, said[i]]); }", json.dumps(r)):
                if lines[0] in act:                                                         # the review has all of it, and once
                    self.assertEqual([act.count(x) for x in lines], [1] * len(lines), act)
                else:
                    self.assertEqual((act, lines[0]), (f"1You send 1.25 L1{TO}", f"Send 1.25 L1 to {TO}"))
        changed = json.dumps({**requests[4], "identity": {**requests[4]["identity"], "creator": TO}})
        self.assertIn("Somebody changed the request", d.js("t => { try { describe(fromJSON(t)); return ''; } catch (e) { return e.message; } }", changed))

    def test_codes_and_payment_links(self):
        d = self.device()
        scan = "([t, s]) => { const c = drawCode(document.createElement('canvas'), t, s); return QR.scan(c.getContext('2d').getImageData(0, 0, c.width, c.height)); }"
        for text, shield in ((TO, True), (TO, False), (f"ethereum:{TO}@29?value=1250000000000000000", False), (f"https://example.org/wallet.html#pay={'x' * 90}", False)):
            self.assertEqual(d.js(scan, [text, shield]), text)
        link = "t => { try { const r = readRequest(t); return [r.chain, r.to, r.token, r.n === null ? null : String(r.n)]; } catch (e) { return e.message; } }"
        self.assertEqual(d.js(link, f"ethereum:{TO}@8453?value=1.5e18"), [8453, TO, None, "1500000000000000000"])
        self.assertEqual(d.js(link, f"ethereum:{TO}@29/transfer?address={TO}&uint256=5"), [29, TO, TO, "5"])
        self.assertEqual(d.js(link, f"https://example.org/#pay=ethereum%3A{TO}%4029"), [29, TO, None, None])
        for bad in ("hello", f"ethereum:{TO}@29?value=1&data=0x12", f"ethereum:{TO}@987654", f"ethereum:{TO}@29?value=1.5", f"ethereum:{TO}@29?value=1&value=2", f"ethereum:{TO}@29/approve?address={TO}&uint256=1"):
            self.assertIsInstance(d.js(link, bad), str, bad)

    def test_calls_of_other_contracts(self):
        """The functions that an ABI describes, and a call that is read back out of its own bytes."""
        d = self.device()
        functions = "t => { try { return parseAbi(t).functions.map(f => [signatureText(f), f.view, f.payable]); } catch (e) { return e.message; } }"
        pairs = {"name": "list", "type": "tuple[]", "components": [{"name": "who", "type": "address"}, {"name": "n", "type": "uint256"}]}
        for text, found in (("function stake(uint amount)\nfunction free() external view returns (uint256);\nevent Done();\nreceive() external payable;", [["stake(uint256)", False, False], ["free()", True, False]]),
                            (json.dumps([{"type": "function", "name": "many", "stateMutability": "payable", "inputs": [pairs]}, {"type": "fallback"}]), [["many((address,uint256)[])", False, True]]),
                            (json.dumps([{"type": "function", "name": "old", "constant": True, "inputs": []}]), [["old()", True, False]]),
                            (json.dumps([{"type": "function", "name": "burn() // transfer", "inputs": []}]), "A function in this ABI has no proper name."), ("hello", "This line is not a function: hello")):
            self.assertEqual(d.js(functions, text), found)
        types = ["(address,uint256)[]", "string", "bool", "uint64", "bytes4[2]"]
        data = keccak256(f"many({','.join(types)})".encode())[:4] + encode(types, [[(TO, 7), (A.ZERO, 8)], "hi \u2713", True, 5, [b"\1\2\3\4", bytes(4)]])
        made = d.js("([types, values]) => hx(join(selector(`many(${types.join(',')})`), encode(types, values)))", [types, [[[TO, "7"], [A.ZERO, "8"]], "hi \u2713", True, "5", ["0x01020304", "0x00000000"]]])
        self.assertEqual(made, hx(data))
        self.assertEqual(d.js("([types, data]) => exactly(types, bytes(data).slice(4)).map(shown)", [types, hx(data)]), [f"[[{TO}, 7], [{A.ZERO}, 8]]", "hi \u2713", "true", "5", "[0x01020304, 0x00000000]"])
        self.assertEqual(d.js("v => hx(encode(['int8'], [v]))", "-5"), "0x" + "ff" * 31 + "fb")
        self.assertEqual(d.js("v => { try { return hx(encode(['int8'], [v])); } catch (e) { return e.message; } }", "128"), "128 does not fit into int8.")


class Documents(Case):
    def opens_them(self, page):
        d = self.device(page=page, start="")
        for button, words in (("Risks", "PQ0X 0.15.2 alpha is experimental scientific software, made with care and in good faith"), ("License", "Required Notice: Copyright 2026 Decentralized Science Labs LLC"), ("Privacy", "PQ0X does not track you at all."), ("Parts by others", "The Geist Project Authors")):
            if page == "wallet" and button == "Parts by others":
                d.page.locator("#more").click()
                d.press(button)
            else:
                d.press(button, where=d.page.locator("footer"))
            d.wait(words)
            self.assertNotRegex(d.sheet.locator(".doc").inner_text(), r"\]\(|\*\*|^\|")          # nothing of the Markdown is left
            d.press("Close")
        self.assertEqual([u for u in d.asked if NODES.get(u.rstrip("/")) is None], [])          # and the page asks nobody but the nodes of its networks
        self.assertEqual(d.js("document.cookie"), "")
        d.page.goto(SITE + FILES[page].name + "?again#privacy")                                 # a link that opens the policy
        d.wait("It runs anywhere")

    def test_the_page_opens_them(self):
        self.opens_them("wallet")


class Wallet(Case):
    def test_from_a_new_wallet_to_a_payment(self):
        """A wallet that the page makes, activates and uses without any other wallet, and that the wallet program can take over with its backup file."""
        l = lab()
        d = self.device({29: l.node})
        paper = d.create()
        d.standing("Not active yet")
        l.pay(d.address, 5 * COIN)
        d.activate(l)
        before, gas = l.balance(TO), l.balance(d.gas)
        d.pay("1.25")
        shown = d.send()
        self.assertIn("1.25 L1", shown)
        self.assertIn(TO, re.sub(r"\s", "", shown))
        self.assertNotIn("Service fee", shown)
        self.assertEqual(l.balance(TO) - before, 125 * COIN // 100)
        self.assertGreater(l.balance(d.gas), gas * 99 // 100)                                # the wallet has paid the gas account back
        self.assertEqual(d.js("Object.values(store.data.wallets)[0].gas"), {"1": d.gas})
        kept = d.js("JSON.stringify({...localStorage})")
        for words in paper:
            entropy = keys.from_phrase(" ".join(words))
            self.assertNotIn(entropy.hex(), kept)
            self.assertNotIn(" ".join(words[:3]), kept)
        d.page.locator("#lock").click()
        d.pay("0.5")
        d.wait("Unlock ")
        d.fill("Passphrase", "not this one at all")
        d.press("Unlock")
        d.wait("Wrong passphrase")
        d.unlock()
        d.send()
        self.assertEqual(l.balance(TO) - before, 175 * COIN // 100)
        self.assertEqual({NODES.get(u.rstrip("/"), u) for u in d.asked}, {29})               # it talks to this node and to nobody else

        home, shown = pathlib.Path(self.dir) / "home", Screen()
        saved = builtins.input, getpass.getpass, cli.open_chain, os.environ.get("PQ0X_HOME")
        builtins.input, getpass.getpass, cli.open_chain = lambda p="": "yes", lambda p="": PASSPHRASE, lambda a: l.chain
        os.environ["PQ0X_HOME"] = str(home)
        try:
            with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown):
                for args in (["restore", "mine", "--from", str(d.backup)], ["payer", "--rpc", "29"]):
                    self.assertEqual(cli.main(args), 0, shown.getvalue())
                l.pay(re.findall(r"0x[0-9a-fA-F]{40}\b", shown.getvalue())[-1], COIN)
                self.assertEqual(cli.main(["send", "mine", TO, "0.25", "--rpc", "29"]), 0, shown.getvalue())
        finally:
            builtins.input, getpass.getpass, cli.open_chain = saved[:3]
            os.environ.pop("PQ0X_HOME") if saved[3] is None else os.environ.__setitem__("PQ0X_HOME", saved[3])
        self.assertEqual(l.balance(TO) - before, 2 * COIN)

    def test_a_service_fee(self):
        """The review names it, and whoever gets it has exactly that afterwards."""
        l, shop = Lab(8453), checksum("0x" + "5b" * 20)
        set_fee(l, shop, 25)
        l.later(86_405)
        d = self.device({8453: l.node})
        d.page.locator("#net").click()
        d.choose("Base")
        d.create()
        d.standing("Not active yet")
        l.pay(d.address, 5 * COIN)
        d.activate(l)
        self.assertEqual(l.balance(shop), 0)                                                 # nothing for activating
        d.pay("2")
        shown = d.send()
        self.assertIn("0.005 ETH (0.25%)", shown)
        self.assertEqual((l.balance(TO), l.balance(shop)), (2 * COIN, COIN // 200))

    def test_with_a_device_that_is_offline(self):
        """Every payment takes a backup key, and the words are typed on a device that never asks anybody anything."""
        l = lab()
        d, off = self.device({29: l.node}), self.device(offline=True)
        paper = d.create(guarded=True)
        d.standing("Not active yet")
        l.pay(d.address, 5 * COIN)
        d.activate(l)
        d.page.locator("nav [data-view=keys]").click()
        off.restore(d.saves(lambda: d.page.locator("[data-row=public]").click()))
        off.standing("Offline")
        d.page.locator("nav [data-view=wallet]").click()
        d.pay("2")
        d.wait("Needs 1 backup signature")
        request = d.saves(lambda: d.press("Save for offline signing"))
        d.wait("The request is saved")
        d.finish()
        good = json.loads(request.read_text(encoding="utf-8"))
        self.assertNotIn("daily signature", good)

        off.offline_signing("Sign a request")
        for change, answer in (({"backups": [hx(backup(9).public), *good["backups"][1:]]}, "DO NOT SIGN THIS"), ({"account": TO}, "no wallet file for"), ({"kind": "burn"}, "is damaged")):
            bad = off.files / "bad.json"
            bad.write_text(json.dumps({**good, **change}))
            off.give("Files from the other device", bad)
            off.press("Continue")
            off.wait(answer)
        off.give("Files from the other device", request)
        off.press("Continue")
        shown = off.wait("Compare this with what you intend")
        self.assertIn("You send\n2 L1\n", shown)
        self.assertRegex(shown, r"Gas paid back\n+at most 0\.\d+ L1")                        # what the online device could have set to anything
        self.assertIn(TO, re.sub(r"\s", "", shown))
        off.press("It is right. Type the words")
        off.type_words(mixed_up(paper[0]))
        off.press("Sign")
        off.wait("The words do not fit together")
        off.type_words(paper[1])
        off.press("Sign")
        signed = off.saves(lambda: off.press("Save the file"))
        self.assertEqual(off.asked, [])

        before = l.balance(TO)
        d.offline_signing("Use a signed file")
        d.give("Signed file", request)
        d.press("Continue")
        d.wait("It still needs 1 backup signature")
        d.give("Signed file", signed)
        d.press("Continue")
        d.send()
        self.assertEqual(l.balance(TO) - before, 2 * COIN)
        d.offline_signing("Use a signed file")
        d.give("Signed file", signed)
        d.press("Continue")
        d.wait("Another payment or a change of keys came first")

    def test_where_nothing_should_be_sent(self):
        """A network without PQ0X, with other code in its place, and nodes that are silent or belong elsewhere."""
        l = lab()
        d = self.device({29: l.node})
        d.create()
        d.standing("Not active yet")
        for node, word, text in ((Node(29), "Not installed", "This PQ0X is not installed on GenesisL1"), (Node(29, {HOME.kernel: b"\x00"}), "Do not use", "There is other code where PQ0X should be"),
                                 (Node(1), "No answer", "is a node of Ethereum (1), not of GenesisL1"), (None, "No answer", "did not answer")):
            d.nodes = {29: node}
            d.page.reload()
            d.standing(word)
            d.page.locator("#content").get_by_text(text).first.wait_for()
            d.press("Receive", where=d.page.locator(".acts"))
            d.wait("Nobody knows whether your wallet works there" if word == "No answer" else "DO NOT SEND ANYTHING HERE")
            d.finish("Close")
        self.assertEqual(d.js("networks().filter(n => !n.test).length"), 11)
        d.page.locator("#net").click()                                                        # three networks where PQ0X does not work are in no list, and nobody can add them by accident
        d.wait("Base")
        listed = d.sheet.inner_text()
        d.press("Add a network")
        for name, number, why in (("Linea", 59144, "400 SHA-256 blocks"), ("HyperEVM", 999, "big blocks"), ("Filecoin", 314, "far too small")):
            self.assertNotIn(name, listed)
            for label, text in (("Name", name), ("Chain ID", str(number)), ("Coin", "COIN"), ("Node (RPC URL)", "https://node.test/")):
                d.fill(label, text)
            d.press("Add")
            self.assertIn("PQ0X does not work there.", d.wait(why))
        d.fill("Chain ID", "123456")
        for name in ("bas\u212f ", "Base (fast)"):                                             # and none that looks like one of the others
            d.fill("Name", name)
            d.press("Add")
            d.wait("Chain 8453 has the name Base already.")
            d.fill("Name", "")
            d.press("Add")
            d.wait("Enter a name and the coin.")
        self.assertEqual(d.js("networks().length"), 12)

    def test_words_typed_one_key_at_a_time(self):
        """As a person types them from paper: a typo, the numbers of the paper, a keyboard of another alphabet, five letters, a wrong word,
        the key that deletes and Enter. A word that is not taken never stays behind the dots, where it swallowed every space that followed."""
        d = self.device()
        d.page.locator("#create").click()
        d.accept()
        d.press("Continue", "I have three sheets")
        d.wait("Backup key 1 of 3")
        words = d.sheet.locator(".words li").all_inner_texts()
        d.press("I have written them down")
        asked = [int(t) for t in d.sheet.locator(".typed span").all_inner_texts()]
        want, box = [words[n - 1] for n in asked], d.sheet.locator(".typed + .field input.mono")
        other = next(w for w in words if w != want[2])
        self.assertIsNone(box.get_attribute("enterkeyhint"))                     # a "next" key sends nothing on Android

        def types(text, said, taken):
            box.press_sequentially(text)
            self.assertEqual((box.input_value(), d.sheet.locator(".typed .ok").count()), ("", taken))
            self.assertEqual(d.sheet.locator(".field small").inner_text(), said)
        hint, done = "Space after each word. Four letters are enough.", "To change the last word, delete in the empty field."
        types(want[0] + "zz ", f"Word {asked[0]} is not in the word list. Type it again.", 0)
        types(f"{asked[0]}. {want[0]} ", hint, 1)                                 # the field is empty again, and the number is left out
        types(want[1].translate(str.maketrans("abcdefghijklmnopqrstuvwxyz", "фисвуапршолдьтщзйкыегмцчня")) + " ", f"Word {asked[1]} has letters other than a to z. Switch the keyboard to English and type it again.", 1)
        types(want[1][:5] + ",", hint, 2)
        types(other + " ", f"That is not word {asked[2]}. Compare your paper with the screen: Show the words again.", 2)
        types(want[2] + " " + want[3] + " ", done, 4)
        types("zoo ", "Only 4 words are asked for.", 4)
        box.press("Backspace")
        self.assertEqual(d.sheet.locator(".typed .ok").count(), 3)
        box.press_sequentially(want[3])
        box.press("Enter")                                                         # after the last word, Enter goes on
        d.wait("Backup key 2 of 3")

    def test_inside_another_page(self):
        """Something to look at, without secrets."""
        d = self.device()
        d.page.goto("about:blank")
        d.page.set_content(f'<iframe sandbox="allow-scripts" style="width:1200px;height:900px" srcdoc="{FILES["wallet"].read_text(encoding="utf-8").replace("&", "&amp;").replace(chr(34), "&quot;")}"></iframe>')
        inside = d.page.frame_locator("iframe")
        inside.get_by_text("This is a preview inside another page.").wait_for()
        inside.locator("#create").click()
        inside.get_by_text("Open the file itself to use it.").wait_for()


if __name__ == "__main__":
    unittest.main()
