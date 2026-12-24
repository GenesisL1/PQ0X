# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What an owner does with the wallet page, from the first backup to the last payment: papers and files, freezing, permissions, batches, the ways to pay the service fee, and records
that say what has moved. Needs the same browser as test_page.py."""
import csv
import hashlib
import io
import json
import re
import unittest

from lab import A, COIN, CREATOR, HELPERS, HOME, SHOP, C, Helper, Interface, Lab, W, backup, checksum, encode, hx, keccak256, keys, lab, set_fee
from pq0x import PROTOCOL
from test_page import FILES, PASSPHRASE, TO, Case, setUpModule, tearDownModule  # noqa: F401, the browser of that module

WL1, ORACLE = "0xE6522A891702Cd2E8CC2A5182638c9DA1DD44B22", "0x420000000000000000000000000000000000000F"
OTHER, DAY = checksum("0x" + "99" * 20), 86400
SCAN = "() => { const c = document.querySelector('dialog[open] canvas'); return c && QR.scan(c.getContext('2d').getImageData(0, 0, c.width, c.height)); }"


def words(n):
    return keys.to_phrase(backup(n).entropy).split()


def brief(a):
    return f"{a[:6]}…{a[-4:]}"


def oracle(data, operator=0):
    """The contract of a rollup that says what it takes for data and for its operator."""
    push = lambda n: "66" + n.to_bytes(7, "big").hex() + "5f5260205ff3"
    return {ORACLE: bytes.fromhex("5f3560e01c63" + keccak256(b"getOperatorFee(uint256)")[:4].hex() + "14601c57" + push(data) + "5b" + push(operator))}


class Rates:
    """The node of a rollup that says only what gas costs there, in gwei, and what it takes for data and for its operator. Each of them can change, and it can fall silent."""

    def __init__(self, chain, gwei=1, data=None, operator=0):
        self.chain, self.gwei, self.data, self.operator, self.silent = chain, gwei, data, operator, False

    def __call__(self, method, params):
        said = {"eth_chainId": hex(self.chain), "eth_blockNumber": "0x10", "eth_getBlockByNumber": {"number": "0x10", "timestamp": "0x60000000", "baseFeePerGas": "0x0"}, "eth_gasPrice": hex(int(self.gwei * 10 ** 9)),
                "eth_maxPriorityFeePerGas": hex(int(self.gwei * 10 ** 9)), "eth_getCode": "0x", "eth_getTransactionCount": "0x0", "eth_getBalance": "0x0", "eth_call": "0x0"}
        if method == "eth_call" and params[0]["to" if "to" in params[0] else "data"].lower() == ORACLE.lower():
            if self.data is None:
                return {"error": {"code": 3, "message": "execution reverted"}}
            said["eth_call"] = "0x" + (self.operator if params[0]["data"].startswith("0x" + keccak256(b"getOperatorFee(uint256)")[:4].hex()) else self.data).to_bytes(32, "big").hex()
        return {"error": {"code": -32005, "message": "too many questions"}} if self.silent or method not in said else {"result": said[method]}


def call(name, *values):
    return keccak256(name.encode())[:4] + encode(name[name.index("(") + 1:-1].split(","), values)


class Given:
    """A wallet that is made here and comes into the page as a file. That is quicker than making it there."""

    def __init__(self, number, chains=(29,), guarded=False):
        self.seed = hashlib.sha256(b"public test wallet %d" % number).digest()
        self.identity = A.Identity([backup(n).public for n in (1, 2, 3)], {c: (keys.Daily(self.seed, c).public, guarded) for c in chains})
        self.address, self.gas, public = self.identity.address, C.Payer(keys.gas_secret(self.seed)).address, [hx(b) for b in self.identity.backups]
        self.data = {"pq0x": PROTOCOL, "name": "Savings", "creator": HOME.creator, "address": self.address, "backups": public,
                     "chains": {str(c): {"daily": hx(g[0]), "guarded": g[1]} for c, g in self.identity.chains.items()}, "live": {str(c): {"backups": public, "file": 1} for c in chains},
                     "daily keys": {"1": keys.lock(self.seed, PASSPHRASE, "daily key", n=1 << 14)}}

    def on(self, l, fund=5 * COIN, gas=COIN):
        """Open and filled on a chain."""
        a = W.Account(l.chain, self.identity)
        if not a.status():
            a.open(l.payer)
        for to, n in ((self.address, fund), (self.gas, gas)):
            if n:
                l.pay(to, n)
        return a


class Owner(Case):
    """What somebody does with a wallet in a browser."""

    def start(self, given, nodes, net=None):
        """A browser that has this wallet."""
        d = self.device(nodes)
        path = d.files / "given.json"
        path.write_text(json.dumps(given.data))
        if net:
            d.js("id => switchTo(id)", net)
        d.restore(path)
        return d

    def list_assets(self, d, net, who, *assets):
        d.js("([k, l]) => { store.save(d => { d.assets[k] = l; }); redraw(); }", [f"{net}:{who.lower()}", list(assets)])

    def form(self, d, much, to=TO, asset=None, options=()):
        """Fill the form for sending in. `options` are ticks to change, or how the service fee is paid."""
        d.press("Send", where=d.page.locator(".acts"))
        if asset:
            d.sheet.get_by_label("Asset", exact=True).select_option(asset)
        d.sheet.locator("#to").fill(to)
        if much:
            d.sheet.locator("#amount").fill(much)
        if options is not None:
            d.sheet.locator("summary", has_text="Options").click()
        for o in options or ():
            if o in ("The lower maximum", "As a share", "As the price"):
                d.sheet.locator(".pick", has_text=o).click()
            else:
                d.sheet.locator(".tick", has_text=o).locator("input").click()

    def review(self, d):
        """What stands in the review, as {label: text}."""
        d.wait("Network fee")
        return {r.locator("dt").inner_text(): " ".join(r.locator("dd").inner_text().split()) for r in d.sheet.locator(".review .facts > div").all()}

    def get_to_the_review(self, d, l):
        """Every daily key asks for its passphrase once, and every gas account for coins."""
        ask = """() => { const s = [...document.querySelectorAll('dialog[open]')].pop(), b = s && [...s.querySelectorAll('button')].find(b => b.textContent === 'Unlock');
            return !s ? '' : s.innerText.includes('Network fee') ? 'review' : b && !b.disabled ? 'unlock' : s.innerText.includes('Send about') ? s.querySelector('code').textContent : ''; }"""
        for _ in range(9):
            at = d.page.wait_for_function(ask).json_value()
            if at == "review":
                return
            if at == "unlock":
                d.unlock()
            elif l.balance(checksum(at)) == 0:
                l.pay(checksum(at), COIN)
            d.page.wait_for_function(f"() => ({ask})() !== {json.dumps(at)}")
        self.fail("no review came")

    def unlocked(self, d):
        """Open the daily key first, so that no test has to think of it."""
        d.page.locator("#lock").click()
        d.unlock()
        d.page.locator("dialog[open]").first.wait_for(state="detached")

    def shop(self, rate=0, price=0, *more, wait=True, codes=None):
        """A chain like Base with a service fee, and wL1 where it is there."""
        some = lab()
        l = Lab(8453, {WL1: some.chain.code(some.deploy("Picky").address), **(codes or {})})
        for fee in ((rate, price), *more):
            set_fee(l, SHOP, fee[0], WL1 if fee[1] else A.ZERO, fee[1])
            if wait:
                l.later(DAY + 5)
        return l, Helper(l, WL1, Interface(HELPERS["Picky"]["abi"]))

    def exported(self, d, net="Base"):
        """The activity as both files have it, which have to agree: (what the JSON says about itself, the lines)."""
        out = []
        for kind in ("JSON", "CSV"):
            d.page.locator("[data-tab=activity]").click()
            d.press("Export", where=d.page.locator(".tabs"))
            self.assertIn("This is no complete record.", d.wait(f"entries on {net}"))
            out.append(d.saves(lambda: d.choose(kind)).read_text(encoding="utf-8"))
        lines = list(csv.DictReader(io.StringIO(out[1])))
        self.assertEqual([{k: str(v) for k, v in x.items()} for x in json.loads(out[0])["lines"]], lines)
        return json.loads(out[0]), lines


class Wallet(Owner):
    # ------------------------------------------------------------- what brings a wallet back

    def test_nobody_receives_before_papers_are_enough(self):
        """Papers do not know the first daily keys, so before the first activation it also takes the file. After it they are enough."""
        l = lab()
        d = self.device({29: l.node})
        paper = d.create()
        d.standing("Not active yet")
        self.assertIn("Until then your papers alone cannot bring it back.", d.prompt())
        for way in (lambda: d.press("Receive", where=d.page.locator(".acts")), lambda: d.page.locator(".card .addr").click()):
            way()
            shown = d.wait("Activate your wallet first.")
            self.assertNotIn(d.address[2:21], shown.replace("\n", ""))
            self.assertEqual(d.sheet.locator("canvas").count(), 0)
            d.press("Close")
        self.assertEqual(d.js("() => document.body.innerText.includes(me().address.slice(2, 21))"), False)
        clean = self.device({29: l.node})                                                   # somebody who has the papers only
        clean.page.locator("#restore").click()
        clean.accept()
        clean.choose("From the network")
        clean.fill("Address", d.address)
        clean.press("Look up")
        clean.wait("Nobody has activated")
        clean.press("Close")

        d.press("Receive", where=d.page.locator(".acts"))
        d.press("I have saved the backup file")
        other = d.files / "other.json"
        other.write_text(json.dumps(Given(1).data))
        data = json.loads(d.backup.read_text())
        old = d.files / "old.json"
        old.write_text(json.dumps({**data, "daily keys": {}}))
        for wrong, why in ((other, "This is not a backup file of this wallet."), (old, "This file does not have the daily key of this wallet.")):
            d.give("Backup file", wrong)
            d.press("Check the file")
            d.wait(why)
        d.give("Backup file", d.backup)
        d.press("Check the file")
        self.assertIn("only the backup file brings this wallet back", d.wait("Not active yet."))
        self.assertEqual(d.js(SCAN), d.address)
        d.press("Close")
        clean.restore(d.backup)                                                             # and the file does bring it back on a clean device
        self.assertEqual(clean.js("() => [me().address, numbersOf(me()).length]"), [d.address, 1])

        d.activate(l)
        self.assertIn("transaction", json.dumps(d.js("() => me().data.live[29]")).replace('"tx"', "transaction"))
        papers = self.device({29: l.node})
        papers.page.locator("#restore").click()
        papers.accept()
        papers.choose("From the network")
        papers.fill("Address", d.address)
        papers.press("Look up")
        shown = papers.wait("is back")
        self.assertIn("No daily key is on this device.", shown)
        papers.finish()
        self.assertEqual(papers.js("() => me().data.live[29].tx"), d.js("() => me().data.live[29].tx"))
        papers.page.locator("#missing").click()
        papers.choose("Set a new daily key")
        papers.passphrase()
        papers.wait("Needs 2 backup signatures")
        papers.press("Type the words here", "Type them here all the same")
        for p in paper[:2]:
            papers.type_words(p)
            papers.press("Sign")
        papers.gas = papers.gas_account()
        l.pay(papers.gas, COIN)
        papers.wait("Network fee")
        papers.press("Set these keys")
        papers.wait("New keys are set")
        papers.finish("Later")
        l.pay(d.address, COIN)
        papers.pay("0.25")
        before = l.balance(TO)
        papers.send()
        self.assertEqual(l.balance(TO) - before, COIN // 4)

    def test_a_backup_is_old_after_a_new_daily_key(self):
        """The page asks for a new file. With it both networks can pay on a clean device, and the old one says plainly what is missing."""
        given, one, two = Given(2, (29, 8453)), lab(), lab(8453)
        for l in (one, two):
            given.on(l)
        d = self.start(given, {29: one.node, 8453: two.node})
        d.standing("Active")
        self.assertNotIn("backup", d.prompt())                                              # it came out of a file, so that one is good
        d.page.locator("nav [data-view=keys]").click()
        d.page.locator("[data-row=daily]").click()
        d.passphrase()
        d.wait("Needs 2 backup signatures")
        d.press("Type the words here", "Type them here all the same")
        for n in (1, 3):
            d.type_words(words(n))
            d.press("Sign")
        one.pay(d.gas_account(), COIN)                                                      # the new key has a gas account of its own
        d.wait("Network fee")
        d.press("Set these keys")
        d.wait("Save a new backup file.")
        d.finish("Later")
        d.still()
        self.assertIn("Out of date", d.page.locator("[data-row=backup]").inner_text())
        d.page.locator("nav [data-view=wallet]").click()
        d.standing("Active")
        self.assertIn("Save a new backup", d.prompt())
        new = d.saves(lambda: d.page.locator("#save").click())
        d.page.wait_for_function("() => !document.querySelector('#save')")
        self.assertEqual(sorted(json.loads(new.read_text())["daily keys"]), ["1", "2"])

        stale = self.device({29: one.node, 8453: two.node})
        old = stale.files / "old.json"
        old.write_text(json.dumps(given.data))
        stale.page.locator("#restore").click()
        stale.accept()
        stale.choose("Backup file")
        stale.give("Backup file", old)
        stale.press("Restore")
        shown = stale.wait("is back")
        self.assertIn("Active", shown)                                                      # two facts, and both of them
        self.assertIn("Current daily key missing.", shown)
        stale.finish()
        stale.standing("Active")
        self.assertIn("The current daily key is missing", stale.prompt())
        stale.js("id => switchTo(id)", 8453)
        stale.page.wait_for_function("() => facts().status")
        self.assertNotIn("missing", stale.prompt())                                         # the old key still works there
        stale.js("id => switchTo(id)", 29)
        stale.page.locator("#missing").click()
        stale.choose("Restore a newer backup file")
        stale.choose("Backup file")
        stale.give("Backup file", new)
        stale.press("Restore")
        self.assertNotIn("missing", stale.wait("is back"))
        stale.finish()
        for net, l, word in ((29, one, "Active"), (8453, two, "Old key")):
            stale.js("id => switchTo(id)", net)
            stale.standing(word)
            before = l.balance(OTHER)
            stale.press("Send", where=stale.page.locator(".acts"))
            stale.page.locator("#to").fill(OTHER)
            stale.page.locator("#amount").fill("0.5")
            stale.page.locator("#review").click()
            self.get_to_the_review(stale, l)
            stale.send()
            self.assertEqual(l.balance(OTHER) - before, COIN // 2)

    def test_the_files_of_the_program(self):
        """After a new daily key there are several. All of them together bring the wallet into the page."""
        l, given = lab(), Given(16)
        a = given.on(l)
        seed = hashlib.sha256(b"public test seed 2").digest()
        r = a.reset_request(new_daily=keys.Daily(seed, 29))
        for n in (1, 2):
            A.sign_with_backup(r, backup(n))
        a.submit(l.payer, r)
        public = {k: v for k, v in given.data.items() if k != "daily keys"}
        public["live"] = {"29": {**public["live"]["29"], "file": 2, "daily": hx(keys.Daily(seed, 29).public)}}
        d = self.device({29: l.node})
        files = {"savings.json": public, "savings.daily-1.json": given.data["daily keys"]["1"], "savings.daily-2.json": keys.lock(seed, PASSPHRASE, "daily key", n=1 << 14)}
        for name, data in files.items():
            (d.files / name).write_text(json.dumps(data))
        d.page.locator("#restore").click()
        d.accept()
        d.choose("Backup file")
        d.give("Backup file", d.files / "savings.json", d.files / "savings.daily-1.json")                     # the file of the page and the one of the program together
        d.press("Restore")
        self.assertIn("Current daily key missing.", d.wait("is back"))
        d.finish()
        d.page.locator("#missing").click()
        d.choose("Restore a newer backup file")
        d.choose("Backup file")
        d.give("Backup file", d.files / "savings.daily-2.json")                             # the one that was left out, alone
        d.press("Restore")
        self.assertNotIn("missing", d.wait("is back"))
        d.finish()
        d.standing("Active")
        asks = d.prompt()
        self.assertEqual(("missing" in asks, "backup" in asks), (False, False))
        self.form(d, "0.5")
        before = l.balance(TO)
        d.page.locator("#review").click()
        self.get_to_the_review(d, l)
        d.send()
        self.assertEqual(l.balance(TO) - before, COIN // 2)

    def test_a_file_of_another_version(self):
        """Every wallet belongs to one version of the contract. The page says so, and does not take the file for one of its own."""
        given, d = Given(17), self.device({29: lab().node})
        path = d.files / "other.json"
        path.write_text(json.dumps({**given.data, "pq0x": "0.99"}))
        d.page.locator("#restore").click()
        d.accept()
        d.choose("Backup file")
        d.give("Backup file", path)
        d.press("Restore")
        d.wait("This file was made for PQ0X 0.99, not for 0.15. It opens with the wallet page of that version.")

    def test_a_saved_page_shows_its_numbers(self):
        """The file with the creator in it, and the release that it came from."""
        d = self.device()
        d.page.locator("#more").click()
        d.choose("Run locally")
        file = d.saves(lambda: d.press("Download this page"))
        shown = re.sub(r"\s", "", d.wait("Before your installation was written into it"))
        mine, release = file.read_bytes(), FILES["wallet"].read_bytes()
        self.assertNotEqual(mine, release)
        self.assertEqual(mine.replace(HOME.creator.encode(), b""), release)
        for raw in (mine, release):
            self.assertIn(hashlib.sha256(raw).hexdigest(), shown)

    # ---------------------------------------------------------------- what freezing does

    def test_freezing_does_not_take_permissions_back(self):
        """It is true, and the page says it wherever somebody freezes, is frozen or starts again."""
        l, given = lab(), Given(3)
        a, token = given.on(l), l.deploy("Token", 0)
        token.send("mint", given.address, 1000)
        seed = keys.Daily(given.seed, 29)
        a.submit(l.payer, a.spend_request(seed, [W.call(token.address, 0, call("approve(address,uint256)", l.payer.address, 500))]))
        d = self.start(given, {29: l.node})
        d.standing("Active")
        d.page.locator("nav [data-view=keys]").click()
        d.page.locator("[data-row=freeze]").click()
        shown = d.wait("New wallet payments and signatures are paused.")
        self.assertIn("Existing token permissions may still apply.", shown)
        d.choose("Freeze now")
        self.assertIn("Existing token permissions may still apply.", d.wait("Freezes the account"))
        d.press("Type the words here", "Type them here all the same")
        d.type_words(words(2))
        d.press("Sign")
        d.unlock()
        d.wait("Network fee")
        d.press("Freeze")
        d.wait("Frozen on GenesisL1")
        d.finish()
        token.send("transferFrom", given.address, l.payer.address, 500)                     # what was allowed before still works
        self.assertEqual(token.call("balanceOf", given.address), 500)
        d.page.locator("nav [data-view=wallet]").click()
        d.standing("Frozen")
        self.assertIn("New wallet payments and signatures are paused. Existing token permissions may still apply.", d.prompt())
        d.press("Start again", where=d.page.locator("#content .under"))
        self.assertIn("Existing token permissions may still apply.", d.wait("Takes two backup keys."))
        self.assertNotIn("Nothing can leave", d.page.content())

    def test_permissions_say_what_they_look_at(self):
        """One address at a time, and the permission for a single NFT on its own, which can be taken back."""
        l, given = lab(), Given(4)
        a, art = given.on(l), l.deploy("Art")
        art.send("mint", given.address, 7)
        a.submit(l.payer, a.spend_request(keys.Daily(given.seed, 29), [W.call(art.address, 0, call("approve(address,uint256)", OTHER, 7))]))
        d = self.start(given, {29: l.node})
        self.list_assets(d, 29, given.address, {"kind": "erc721", "address": art.address, "name": "Art", "symbol": "NFT", "id": "7"})
        self.unlocked(d)
        d.page.locator(".rows button", has_text="Art #7").click()
        d.choose("Permissions")
        shown = d.wait("Somebody may take this NFT:")
        self.assertIn(OTHER, shown.replace("\n", ""))
        self.assertIn("This looks one address up.", shown)
        d.press("Take that permission back", "Take it back")
        d.wait("Network fee")
        d.press("Send")
        d.wait("Sent on GenesisL1")
        d.finish()
        self.assertEqual(checksum(art.call("getApproved", 7)), A.ZERO)

    # ------------------------------------------------- the review fits the payment

    def test_a_batch_keeps_what_was_chosen(self):
        """The service fee as its price in wL1 and the gas that is not paid back, in a direct payment and in a batch. Where two actions differ, the page asks."""
        (l, wl1), given = self.shop(25, COIN // 2), Given(5, (8453,))
        given.on(l, 20 * COIN)
        wl1.send("mint", given.address, 10 * COIN)
        d = self.start(given, {8453: l.node}, 8453)
        d.standing("Active")
        self.unlocked(d)
        mine = ("As the price", "Repay the gas from this wallet")
        self.form(d, "2", options=mine)
        d.page.locator("#review").click()
        direct = self.review(d)
        self.assertEqual((direct["Service fee"], "Gas paid back" in direct), ("0.5 wL1", False))
        d.press("Close")
        self.form(d, "2", options=mine)
        d.press("Add to batch")
        d.press("Review", where=d.page.locator("#content .under"))
        self.assertEqual((d.sheet.locator("input[name=fee][value=price]").is_checked(), d.sheet.locator(".tick input").first.is_checked()), (True, False))
        d.press("Continue")
        batched = self.review(d)
        self.assertEqual({k: direct[k] for k in ("Service fee", "Paid by", "Network")}, {k: batched[k] for k in ("Service fee", "Paid by", "Network")})
        self.assertNotIn("Gas paid back", batched)
        d.press("Close")

        self.form(d, "1")                                                                    # the same batch gets one with the usual settings
        d.press("Add to batch")
        d.press("Review", where=d.page.locator("#content .under"))
        d.wait("You added these with different settings.")
        d.press("Continue")
        d.wait("Choose the settings for the whole batch first.")
        d.sheet.locator(".pick", has_text="As the price").click()
        d.press("Continue")
        d.wait("Choose the settings for the whole batch first.")
        d.sheet.locator(".pick", has_text="Do not repay it").click()
        d.press("Continue")
        shown = self.review(d)
        self.assertEqual((shown["Service fee"], "Gas paid back" in shown), ("0.5 wL1", False))
        before, gas = l.balance(given.address), l.balance(given.gas)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((before - l.balance(given.address), wl1.call("balanceOf", SHOP), l.balance(SHOP)), (3 * COIN, COIN // 2, 0))          # the receipt agrees with the review
        self.assertLess(l.balance(given.gas), gas)
        self.assertEqual(d.js("() => state.batch.length"), 0)

    def test_the_lower_maximum_by_itself(self):
        """The page compares the share with the price where both are of the same token, and takes the lower maximum. Otherwise it takes the share, unless somebody chooses the price.
        The review says what is paid before anything is signed."""
        (l, wl1), given = self.shop(25, COIN // 2), Given(12, (8453,))
        given.on(l, 20 * COIN)
        wl1.send("mint", given.address, 1000 * COIN)
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, {"kind": "erc20", "address": WL1, "name": "Wrapped L1", "symbol": "wL1", "decimals": 18})
        d.standing("Active")
        self.unlocked(d)
        for much, asset, fee in (("400", WL1, "0.5 wL1"), ("100", WL1, "0.25 wL1 (0.25%)"), ("2", None, "0.005 ETH (0.25%)")):
            with self.subTest(much):
                self.form(d, much, asset=asset)
                d.page.locator("#review").click()
                self.assertEqual(self.review(d)["Service fee"], fee)                     # 0.25% of 400 wL1 would be 1 wL1, of 100 wL1 it is less than the price
                d.press("Close")
        self.form(d, "2", options=("As the price",))
        d.page.locator("#review").click()
        self.assertEqual(self.review(d)["Service fee"], "0.5 wL1")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((wl1.call("balanceOf", SHOP), l.balance(SHOP)), (COIN // 2, 0))

    def test_max_the_check_and_the_review_agree(self):
        """With 400.5 wL1, 400 can go with the price of 0.5 on top, which is less than the share of 1. Max, the check of the form and the review make the same choice,
        just below, at and above that sum."""
        (l, wl1), given = self.shop(25, COIN // 2), Given(12, (8453,))
        given.on(l, 20 * COIN)
        exact = 400 * COIN + COIN // 2
        wl1.send("mint", given.address, exact - 1)
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, {"kind": "erc20", "address": WL1, "name": "Wrapped L1", "symbol": "wL1", "decimals": 18})
        d.standing("Active")
        self.unlocked(d)
        maximum = lambda: (d.sheet.get_by_role("button", name="Max", exact=True).click(), d.page.wait_for_timeout(600), d.sheet.locator("#amount").input_value())[-1]
        for options, below in ((("The lower maximum",), "399.999999999999999999"), (("As the price",), "399.999999999999999999"), (("As a share",), "399.501246882793017456")):
            self.form(d, "", asset=WL1, options=options)
            self.assertEqual(maximum(), below, options)
            d.press("Close")
        self.form(d, "400", asset=WL1)
        d.page.locator("#review").click()
        self.assertIn("and the service fee comes on top", d.wait("The wallet has"))               # one base unit too little for 400 and the price
        d.press("Close")
        wl1.send("mint", given.address, 1)                                                         # now it is exactly enough
        self.form(d, "", asset=WL1)
        self.assertEqual(maximum(), "400")
        d.page.locator("#review").click()
        self.assertEqual(self.review(d)["Service fee"], "0.5 wL1")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((wl1.call("balanceOf", TO), wl1.call("balanceOf", SHOP), wl1.call("balanceOf", given.address)), (400 * COIN, COIN // 2, 0))
        wl1.send("mint", given.address, exact + 1)                                                  # and once more with one base unit left over
        self.form(d, "400", asset=WL1)
        d.page.locator("#review").click()
        self.assertEqual(self.review(d)["Service fee"], "0.5 wL1")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((wl1.call("balanceOf", TO), wl1.call("balanceOf", SHOP), wl1.call("balanceOf", given.address)), (800 * COIN, COIN, 1))

    def test_the_token_of_the_fee_on_the_review(self):
        """Two tokens can have the same name. The review shows the address of the fee's token and who gets the fee, and says so the first time that a wallet
        pays the fee in a token, also when the creator names another one later."""
        some = lab()
        dollar = some.chain.code(some.deploy("Dollar", 18).address)
        B = checksum("0x" + "b0" * 20)
        (l, _), given = self.shop(25, COIN // 2, codes={WL1: dollar, B: dollar}), Given(12, (8453,))
        given.on(l, 20 * COIN)
        for token in (WL1, B):
            Helper(l, token, Interface(HELPERS["Dollar"]["abi"])).send("mint", given.address, 10 * COIN)
        d = self.start(given, {8453: l.node}, 8453)
        d.standing("Active")
        self.unlocked(d)
        warning = "No payment of the service fee in this token is known on this device."

        def pay(token, warned):
            self.form(d, "1", TO, options=["As the price"])
            d.page.locator("#review").click()
            seen = self.review(d)
            self.assertEqual((seen["Service fee"], seen["Fee token"].replace(" ", ""), seen["Fee goes to"].replace(" ", "")), ("0.5 USD", token, SHOP))
            self.assertEqual(d.sheet.get_by_text(warning).count(), int(warned))
            d.press("Send")
            d.wait("Sent on Base")
            d.finish()

        pay(WL1, True)
        pay(WL1, False)
        set_fee(l, SHOP, 25, B, COIN // 2)                                                         # another token with the same name
        d.page.reload()
        self.unlocked(d)
        self.form(d, "1", TO, options=["As the price"])                                            # the old one counts until then, and the new one is named beside it
        d.page.locator("#review").click()
        seen = self.review(d)
        self.assertEqual(seen["Fee token"].replace(" ", ""), WL1)
        self.assertRegex(seen["Fee token changes to"], rf"^{B[:21]} {B[21:]} from .+$")
        d.press("Close")
        l.later(DAY + 5)
        d.page.reload()
        self.unlocked(d)
        pay(B, True)
        self.assertEqual([Helper(l, t, Interface(HELPERS["Dollar"]["abi"])).call("balanceOf", SHOP) for t in (WL1, B)], [COIN, COIN // 2])

    def test_a_batch_that_somebody_else_sends(self):
        """Who sends a payment stays with it as well."""
        l, given = lab(), Given(6)
        given.on(l)
        d = self.start(given, {29: l.node})
        self.unlocked(d)
        for much, other in (("0.1", OTHER), ("0.2", "")):
            self.form(d, much)
            d.fill("Somebody else sends it", other)
            d.press("Add to batch")
        d.press("Review", where=d.page.locator("#content .under"))
        d.wait("You added these with different settings.")
        d.sheet.locator(".pick", has_text=f"{brief(OTHER)} sends it").click()
        d.press("Continue")
        d.wait("can make this payment.")
        file = json.loads(d.saves(lambda: d.press("Sign")).read_text())
        self.assertEqual((file["terms"]["submitter"], len(file["calls"]), "daily signature" in file), (OTHER, 2, True))

    def test_two_tokens_with_the_same_name(self):
        """Each contract has its own amount, in any order, and the chain takes exactly these. A token without decimals pays nothing."""
        (l, _), given = self.shop(25), Given(7, (8453,))
        given.on(l)
        six, eighteen, none = (l.deploy("Dollar", n) for n in (6, 18, 0))
        assets = [{"kind": "erc20", "address": t.address, "name": "US Dollar", "symbol": "USD", "decimals": n} for t, n in ((six, 6), (eighteen, 18), (none, 0))]
        for t, n in ((six, 6), (eighteen, 18), (none, 0)):
            t.send("mint", given.address, 1000 * 10 ** n)
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, *assets)
        self.unlocked(d)
        seen = []
        for order in ((six, eighteen), (eighteen, six)):
            for t in order:
                self.form(d, "100", asset=t.address)
                d.press("Add to batch")
            d.press("Review", where=d.page.locator("#content .under"))
            d.press("Continue")
            seen.append(self.review(d)["Service fee"])
            for t in order:
                self.assertIn(brief(t.address), d.sheet.inner_text())
            d.press("Send")
            d.wait("Sent on Base")
            d.finish()
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(seen[0], " ".join(f"0.25 USD {brief(t.address)}" for t in sorted((six, eighteen), key=lambda t: t.address)) + " 0.25% of each")
        self.assertEqual([t.call("balanceOf", SHOP) for t in (six, eighteen)], [2 * 25 * 10 ** 4, 2 * 25 * 10 ** 16])
        self.assertEqual([t.call("balanceOf", given.address) for t in (six, eighteen)], [7995 * 10 ** 5, 7995 * 10 ** 17])

        self.form(d, "", asset=none.address)                                                 # the fee leaves it out, so all of it can go
        d.press("Max")
        d.page.wait_for_function("() => document.querySelector('#amount').value === '1000'")
        d.page.locator("#review").click()
        self.assertEqual(self.review(d)["Service fee"], "None on this")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((none.call("balanceOf", TO), none.call("balanceOf", SHOP)), (1000, 0))

    def test_a_fee_that_starts_later(self):
        """It counts for a payment that can still be used then, and for no other: for the form, for Max, for the review and for the signature."""
        l, _ = self.shop()
        set_fee(l, SHOP, 50)
        l.later(4 * 3600)                                                                    # in 20 hours from now
        for number, guarded, most in ((8, False, "10"), (9, True, "9.950248756218905473")):
            given = Given(number, (8453,), guarded)
            given.on(l, 10 * COIN)
            d = self.start(given, {8453: l.node}, 8453)
            d.standing("Active")
            self.unlocked(d)
            self.form(d, "")
            d.press("Max")
            d.page.wait_for_function("() => document.querySelector('#amount').value")
            self.assertEqual(d.page.locator("#amount").input_value(), most)
            d.sheet.locator(".tick", has_text="Repay the gas").locator("input").uncheck()
            d.sheet.locator("#amount").fill("10")
            d.page.locator("#review").click()
            if guarded:
                d.wait("and the service fee comes on top")
                d.sheet.locator("#amount").fill(most)
                d.page.locator("#review").click()
                self.assertIn("0.5%", d.wait("Needs 1 backup signature"))
                continue
            self.assertNotIn("Service fee", self.review(d))
            d.press("Send")
            d.wait("Sent on Base")
            d.finish()
            self.assertEqual((l.balance(given.address), l.balance(SHOP)), (0, 0))

    def test_an_nft_pays_no_price(self):
        """Nobody pays 0.5 wL1 for something that the fee takes no share of. What goes to the gas account is named apart from the NFT."""
        (l, wl1), given = self.shop(25, COIN // 2), Given(10, (8453,))
        given.on(l, 5 * COIN, COIN // 100)
        wl1.send("mint", given.address, 10 * COIN)
        art = l.deploy("Art")
        art.send("mint", given.address, 3)
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, {"kind": "erc721", "address": art.address, "name": "Art", "symbol": "NFT", "id": "3"})
        d.standing("Active")
        self.unlocked(d)
        self.form(d, "", asset=f"{art.address}3", options=("As the price",))
        d.page.locator("#review").click()
        shown = self.review(d)
        if "To the gas account" in shown:
            self.assertIn("of what goes to the gas account", shown["Service fee"])
        else:
            self.assertEqual(shown["Service fee"], "None on this")
        self.assertIn("Art #3", d.sheet.inner_text())
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((checksum(art.call("ownerOf", 3)), wl1.call("balanceOf", SHOP)), (TO, 0))

    def test_the_network_fee_in_parts(self):
        """A rollup also takes something for the data, and for the one who runs it. The review names both, and the gas account has to have them too. The sum on the page Fees has everything in it."""
        fee, more = 10 ** 15, 2 * 10 ** 15
        (l, _), given = self.shop(codes=oracle(fee, more)), Given(11, (8453,))
        given.on(l, COIN, 0)
        d = self.start(given, {8453: l.node}, 8453)
        d.standing("Active")
        d.pay("0.1")
        d.unlock()
        self.assertEqual(d.gas_account(), given.gas)
        l.pay(given.gas, COIN // 10)
        shown = self.review(d)
        self.assertEqual((shown["Data fee"], shown["Operator fee"], shown["Paid by"]), ("about 0.001 ETH", "about 0.002 ETH", f"Gas account {brief(given.gas)}"))
        self.assertRegex(shown["Network fee"], r"^about 0\.\d+ ETH at most 0\.\d+ ETH$")
        self.assertRegex(shown["Gas paid back"], r"^at most 0\.\d+ ETH by the PQ0X account to your gas account$")
        self.assertGreaterEqual(int(d.js("async () => String((await tankOf(here(), me())).one)")), 2 * (fee + more))
        d.press("Close")
        d.page.locator("#more").click()
        d.choose("Fees")
        box = d.page.locator(".bill")
        box.get_by_text("about 0.001 ETH").wait_for()
        d.page.locator("summary", has_text="Prices").click()
        d.page.get_by_label("Gas price in gwei").fill("1")
        self.assertRegex(" ".join(box.inner_text().split()), r"^Network fee, for example 0\.003989 ETH Gas, on average 989,000 0\.000989 ETH Data fee about 0\.001 ETH Operator fee about 0\.002 ETH Paid by Gas account Paid back by the wallet "
                         r"All but about [\d,]+ gas, the data fee and the operator fee Service fee None ")
        d.page.get_by_label("Action").select_option("open")
        box.get_by_text("212,000").wait_for()

    def test_the_sum_of_a_network_fee(self):
        """Gas, the fee for data and the fee for the operator, in the coin and in dollars. The dollars go away with a price that does not come any more, and a price that somebody has typed is not called CoinGecko's.
        Where the network does not say everything, the sum says that it is more than that."""
        (l, _), given = self.shop(codes=oracle(10 ** 14, 2 * 10 ** 14)), Given(14, (8453,))
        given.on(l, COIN, 0)
        d, now, asked = self.start(given, {8453: l.node, 29: lab(29).node, 42161: lab(42161).node}, 8453), {"ethereum": 2500, "genesisl1": .1}, []

        def prices(route):
            asked.append(route.request.url)
            route.fulfill(status=200 if now else 429, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps({k: {"usd": v, "last_updated_at": 1_766_400_000} for k, v in now.items()}))
        d.context.route("https://api.coingecko.com/**", prices)
        d.standing("Active")
        d.page.locator("#more").click()
        d.choose("Fees")
        box, page, said = d.page.locator(".bill"), d.page.locator("#content"), lambda: " ".join(d.page.locator("#content").inner_text().split())
        there = lambda: d.page.wait_for_timeout(100) or page.get_by_role("button", name="Live prices", disabled=False).wait_for()       # both answers have come, the one of the network too
        d.page.locator("summary", has_text="Prices").click()
        gwei, price = d.page.get_by_label("Gas price in gwei"), d.page.get_by_label("Coin price in USD")
        box.get_by_text("Operator fee", exact=True).wait_for()
        gwei.fill("1")
        self.assertIn("Network fee, for example 0.001289 ETH Gas, on average", said())
        self.assertNotIn("$", box.inner_text())
        self.assertEqual(asked, [])
        d.press("Live prices", where=page)
        there()
        page.get_by_text("Price of ETH from CoinGecko, as of Dec 22, 2025, ").wait_for()
        gwei.fill("1")
        self.assertIn("0.001289 ETH $3.22 Gas, on average", said())
        now.clear()                                                                          # CoinGecko is busy
        d.press("Live prices", where=page)
        there()
        page.get_by_text("CoinGecko gave no price.").wait_for()
        self.assertEqual((price.input_value(), "$" in box.inner_text(), "from CoinGecko" in said()), ("", False, False))
        gwei.fill("1")
        price.fill("3000")
        self.assertIn("0.001289 ETH $3.87 Gas, on average", said())
        self.assertNotIn("CoinGecko", page.locator(".quiet").last.inner_text())
        d.press("Live prices", where=page)
        there()
        page.get_by_text("CoinGecko gave no price.").wait_for()
        self.assertEqual(price.input_value(), "3000")

        now.update({"ethereum": 2500, "genesisl1": .1})
        d.press("Compare", where=page)
        page.get_by_text("Price of ETH from CoinGecko").wait_for()
        rows = {r.locator("b").inner_text(): " ".join(r.inner_text().split()) for r in page.locator(".rows > li").all()}
        rate = float(re.search(r"([\d.e-]+) gwei", rows["Base"])[1])
        coins, dollars = re.search(r"([\d.]+) ETH \$([\d.]+)$", rows["Base"]).groups()
        self.assertAlmostEqual(float(coins), 989_000 * rate / 1e9 + .0003, places=5)
        self.assertAlmostEqual(float(dollars), float(coins) * 2500, places=1)
        self.assertRegex(rows["Arbitrum One"], r"gwei, and a fee for data more than [\d.]+ ETH more than \$[\d.]+$")
        self.assertRegex(rows["GenesisL1"], r"gwei [\d.]+ L1 (\$[\d.]+|less than 1 cent)$")
        self.assertRegex(rows["Ethereum"], r"No answer$")
        d.page.get_by_label("Network").select_option("42161")
        box.get_by_text("extra, set by the network").wait_for()
        self.assertRegex(" ".join(box.inner_text().split()), r"^Network fee, for example more than [\d.]+ ETH \$[\d.]+ Gas")
        self.assertEqual(d.js("() => store.load() ?? store.data.prices ?? null"), None)

    def test_the_example_and_the_comparison_agree(self):
        """The page Fees has one network at length and all of them below. Whatever changes, the price of the coin or of gas, the fees for data and for the operator, the action, what somebody types, or a node that falls
        silent: both have the same numbers for the chosen network, and nothing old stays."""
        base, arbitrum, now = Rates(8453, 1, 10 ** 14, 2 * 10 ** 14), Rates(42161, .1), {"ethereum": 1500, "genesisl1": .1}
        d = self.device({8453: base, 42161: arbitrum})
        d.context.route("https://api.coingecko.com/**", lambda r: r.fulfill(status=200 if now else 429, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
                                                                           body=json.dumps({k: {"usd": v, "last_updated_at": 1_766_400_000} for k, v in now.items()})))
        d.page.locator("#more").click()
        d.choose("Fees")
        page, box = d.page.locator("#content"), d.page.locator(".bill")
        network, action, gwei, price = (d.page.get_by_label(x, exact=True) for x in ("Network", "Action", "Gas price in gwei", "Coin price in USD"))
        network.select_option("8453")
        d.page.locator("summary", has_text="Prices").click()
        self.assertEqual(page.locator(".rows > li").count(), 0)                             # nobody has asked for a comparison yet

        def settled():
            d.page.wait_for_function("() => !document.querySelector('#content').innerText.includes('Asking') && ![...document.querySelectorAll('#content button')].some(b => b.disabled)")

        def both(name="Base"):
            """The sum and its dollars at the top, and the same in the line of the network."""
            settled()
            top = re.match(r"Network fee, for example (.*?) ?Gas, on average", " ".join(box.inner_text().split()))[1]
            line = " ".join(page.locator(".rows > li").filter(has=d.page.get_by_text(name, exact=True)).inner_text().split())
            return [re.findall(r"more than|[\d.]+ ETH|\$[\d.]+|…|No answer", x) for x in (top, line)]

        def press(name):
            d.press(name, where=page)
            d.page.wait_for_timeout(50)

        def same(*wanted, name="Base"):
            top, line = both(name)
            self.assertEqual((top, line), (list(wanted), list(wanted)))
        press("Compare")
        same("0.001289 ETH", "$1.93")
        now["ethereum"] = 2500
        press("Live prices")
        same("0.001289 ETH", "$3.22")
        self.assertEqual(both("Arbitrum One")[1], ["more than", "0.0000989 ETH", "more than", "$0.25"])     # the other lines are from the same moment, so the same coin has one price in all of them
        now.clear()                                                                          # CoinGecko is busy
        press("Live prices")
        same("0.001289 ETH")
        self.assertEqual((page.locator(".rows").inner_text().count("$"), price.input_value()), (0, ""))
        now["ethereum"], base.gwei, base.data, base.operator = 2500, 2, 4 * 10 ** 14, 6 * 10 ** 14
        press("Compare")
        same("0.002978 ETH", "$7.45")
        self.assertEqual((gwei.input_value(), price.input_value()), ("2", "2500"))
        gwei.fill("10")
        price.fill("3000")
        same("0.01089 ETH", "$32.67")
        action.select_option("token")
        same("0.01098 ETH", "$32.94")                                                        # what somebody has typed stays
        self.assertNotIn("Gas price from", page.inner_text())
        press("Live prices")
        same("0.002996 ETH", "$7.49")
        self.assertEqual((gwei.input_value(), price.input_value()), ("2", "2500"))

        network.select_option("42161")
        self.assertEqual(both("Arbitrum One"), [["more than", "0.0000998 ETH", "$0.25"], ["more than", "0.0000998 ETH", "more than", "$0.25"]])
        network.select_option("8453")
        same("0.002996 ETH", "$7.49")
        base.silent = True
        press("Live prices")
        self.assertEqual((both(), gwei.input_value()), ([["…"], ["No answer"]], ""))
        self.assertIn("too many questions", page.inner_text())
        gwei.fill("10")                                                                      # without an answer nobody knows what comes on top
        self.assertEqual(both(), [["more than", "0.00998 ETH", "$24.95"], ["more than", "0.00998 ETH", "more than", "$24.95"]])
        base.silent = False
        press("Compare")
        same("0.002996 ETH", "$7.49")

        # Somebody changes the action twice, and the answer to the first question comes after the one to the second.
        d.js("() => { const load = window.fetch; let n = 0; window.fetch = (...a) => { const late = n++ < 3; return load(...a).then(r => late ? wait(900).then(() => r) : r); }; }")
        network.select_option("8453")
        d.js("() => { const s = document.querySelectorAll('#content select')[1]; for (const v of ['open', 'coins']) { s.value = v; s.dispatchEvent(new Event('change')); } }")
        same("0.002978 ETH", "$7.45")
        d.page.wait_for_timeout(1200)
        same("0.002978 ETH", "$7.45")

    def test_where_the_token_of_the_price_has_to_be(self):
        """In the wallet itself, on the network of the payment. The gas account does not count, and neither does another network. Without it the share is taken, and nobody has to do anything for that. Whoever chooses the
        price all the same hears why it does not work before he signs, and can take the share in the same form."""
        (l, wl1), given = self.shop(10, COIN), Given(24, (8453, 1))
        for chain in (l, lab(1)):
            given.on(chain)
        wl1.send("mint", given.gas, 50 * COIN)                                               # it has some, but it is not the wallet
        d = self.start(given, {8453: l.node, 1: lab(1).node}, 8453)
        self.unlocked(d)
        price = lambda: " ".join(d.sheet.locator(".pick", has_text="As the price").inner_text().split())
        self.form(d, "0.5", options=())
        d.sheet.get_by_text("It has 0 wL1 on Base.").wait_for()
        self.assertEqual(price(), "As the price 1 wL1 for all of it, out of this wallet. It has 0 wL1 on Base.")
        self.assertIn("The share. Where you send wL1 alone, 1 wL1 if that is less", " ".join(d.sheet.locator(".pick", has_text="The lower maximum").inner_text().split()))
        d.press("Continue")
        self.assertEqual(self.review(d)["Service fee"], "0.0005 ETH (0.1%)")                 # nothing had to be chosen
        d.press("Close")

        self.form(d, "0.5", options=("As the price",))
        d.press("Continue")
        d.wait("The service fee is 1 wL1, and this wallet has 0 wL1 on Base. Under Options you can pay it as a share of what you send instead.")
        self.assertEqual(given.on(l, 0, 0).status()["nonce"], 0)
        d.sheet.locator(".pick", has_text="As a share").click()
        d.press("Continue")
        self.assertEqual(self.review(d)["Service fee"], "0.0005 ETH (0.1%)")
        d.press("Close")

        wl1.send("mint", given.address, 3 * COIN // 2)                                       # now it is where it has to be
        self.form(d, "0.5", options=("As the price",))
        d.sheet.get_by_text("It has 1.5 wL1 on Base.").wait_for()
        had = wl1.call("balanceOf", SHOP)
        d.press("Continue")
        self.assertEqual(self.review(d)["Service fee"], "1 wL1")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((wl1.call("balanceOf", SHOP) - had, wl1.call("balanceOf", given.address), wl1.call("balanceOf", given.gas)), (COIN, COIN // 2, 50 * COIN))

    # ------------------------------------------------------------------------- records

    def test_every_movement_is_there_once(self):
        """Two equal transfers in one batch, a fee, gas that was paid back, and several NFTs in one log. Here and in another browser that reads the network, on the screen and in both files."""
        (l, _), given = self.shop(25), Given(12, (8453,))
        given.on(l)
        six, items = l.deploy("Dollar", 6), l.deploy("Items")
        six.send("mint", given.address, 1000 * 10 ** 6)
        for n in (1, 2):
            items.send("mint", l.payer.address, n, 50)
        items.send("safeBatchTransferFrom", l.payer.address, given.address, [1, 2], [5, 5], b"")
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, {"kind": "erc20", "address": six.address, "name": "US Dollar", "symbol": "USD", "decimals": 6})
        self.unlocked(d)
        for to in (TO, OTHER):
            self.form(d, "100", to, six.address)
            d.press("Add to batch")
        d.press("Review", where=d.page.locator("#content .under"))
        d.press("Continue")
        d.wait("Network fee")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        tx = hx(l.node.sent[-1])
        logs = [x for s in l.node.sent for x in l.node.eth_getTransactionReceipt(hx(s))["logs"]]
        transfer, many = (hx(keccak256(t)) for t in (b"Transfer(address,address,uint256)", b"TransferBatch(address,address,address,uint256[],uint256[])"))
        me = given.address.lower()[2:]
        real = sorted((x["transactionHash"], int(x["logIndex"], 16), "", str(int(x["data"], 16))) for x in logs if x["topics"][0] == transfer and any(t.endswith(me) for t in x["topics"][1:]))
        real += [(x["transactionHash"], int(x["logIndex"], 16), n, "5") for x in logs if x["topics"][0] == many and any(t.endswith(me) for t in x["topics"][2:]) for n in (0, 1)]
        self.assertEqual(len(real), 7)                                                       # 1 minted, 2 sent, 2 shares, 2 items

        d.page.wait_for_function("() => activityOf(here(), me().address)[0].moves?.length === 4")
        about, lines = self.exported(d)                                                              # before anything was read from the network
        self.assertIsNone(about["from block"])
        back = next(A.PQ0X.event(x)[1]["refund"] for x in logs if x["transactionHash"] == tx and A.PQ0X.event(x) and A.PQ0X.event(x)[0] == "Executed")
        sent = [(x["what"], x["base units"], x["to"]) for x in lines if x["transaction"] == tx]
        self.assertEqual(sorted(x for x in sent if x[1]), sorted([("sent", str(10 ** 8), TO), ("sent", str(10 ** 8), OTHER), ("service fee", str(25 * 10 ** 4), SHOP), ("service fee", str(25 * 10 ** 4), SHOP), ("gas paid back", str(back), given.gas)]
                                                                 + [x for x in sent if x[0] in ("to the gas account",) or x[0] == "service fee" and x[2] == SHOP and x[1] != str(25 * 10 ** 4)]))

        fresh = self.start(given, {8453: l.node}, 8453)                                     # a browser that has not seen any of it
        fresh.page.locator("[data-tab=activity]").click()
        fresh.press("Load from the network", where=fresh.page.locator(".tabs"))
        fresh.page.locator(".log .quiet", has_text="Blocks 0 to").wait_for()
        rows = fresh.page.locator(".log details")
        rows.filter(has_text=re.compile(r"[23] actions")).first.wait_for()                  # the contents of a payment come after the list
        self.assertEqual(rows.filter(has_text="2 actions").count() + rows.filter(has_text="3 actions").count(), 1)
        for browser in (d, fresh):
            if browser is d:
                d.press("Load from the network", where=d.page.locator(".tabs"))
                d.page.locator(".log .quiet", has_text="Blocks 0 to").wait_for()
            about, lines = self.exported(browser)
            self.assertEqual((about["from block"], about["to block"]), (0, l.node.b.chain.get_canonical_head().block_number))
            got = sorted((x["transaction"], int(x["log"]), x["item"], x["base units"]) for x in lines if x["log"])
            self.assertEqual(sorted((a, b, str(c), v) for a, b, c, v in real), got)
            self.assertEqual({x["time is"] for x in lines}, {"exact"})
            self.assertIn(("gas paid back", str(back)), [(x["what"], x["base units"]) for x in lines if x["transaction"] == tx])
        fresh.press("Load from the network", where=fresh.page.locator(".tabs"))              # again changes nothing
        fresh.page.locator("#toast", has_text="No other events").wait_for()
        self.assertEqual(self.exported(fresh)[1], lines)

    def test_a_payment_that_paid_the_price_read_back(self):
        """Coins with the service fee paid as the price in a token: the device that sent it and a fresh one that reads the network keep the same record,
        with the amount, the price as a fee and the network fee."""
        some = lab()
        (l, _), given = self.shop(25, COIN // 2, codes={WL1: some.chain.code(some.deploy("Dollar", 18).address)}), Given(12, (8453,))
        usd = Helper(l, WL1, Interface(HELPERS["Dollar"]["abi"]))                               # a token that logs its transfers stands in for the fee's token
        given.on(l, 20 * COIN)
        usd.send("mint", given.address, 10 * COIN)
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, {"kind": "erc20", "address": WL1, "name": "US Dollar", "symbol": "USD", "decimals": 18})
        d.standing("Active")
        self.unlocked(d)
        self.form(d, "1", TO, options=["As the price"])
        d.page.locator("#review").click()
        self.assertEqual(self.review(d)["Service fee"], "0.5 USD")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        tx = hx(l.node.sent[-1])
        mine = lambda lines: sorted((x["what"], x["base units"], x["token"], x["to"]) for x in lines if x["transaction"] == tx and x["base units"] and x["what"] != "gas paid back")     # not by name: the fresh device finds this token by itself, and names it as the page's list of networks does
        cost = lambda lines: [(x["gas"], x["network fee"]) for x in lines if x["transaction"] == tx and x["network fee"]]
        d.page.wait_for_function("() => activityOf(here(), me().address)[0].moves?.length === 1")
        _, before = self.exported(d)
        self.assertEqual(mine(before), [("sent", str(COIN), "", TO), ("service fee", str(COIN // 2), WL1, SHOP)])
        self.assertEqual(len(cost(before)), 1)
        fresh = self.start(given, {8453: l.node}, 8453)                                             # a device that restored the wallet, and knows nothing of it
        for browser in (d, fresh):
            browser.page.locator("[data-tab=activity]").click()
            for _ in range(2):                                                                       # a second look changes nothing
                browser.press("Load from the network", where=browser.page.locator(".tabs"))
                browser.page.locator(".log .quiet", has_text="Blocks 0 to").wait_for()
            browser.page.wait_for_function("() => !activityOf(here(), me().address).some(x => x.unread)")
            _, after = self.exported(browser)
            self.assertEqual((mine(after), cost(after)), (mine(before), cost(before)))

    def test_a_share_of_coins_that_its_receiver_refuses(self):
        """The contract goes on without a share of coins that its receiver does not take, and coins leave no log. So the page compares the wallet's balance before and
        after the block, and says so where nothing can tell. The files keep what moved apart from the fee that was worked out: on the device that sent it, on one that
        restored the wallet, and on one whose node keeps no older balances."""
        some = lab()
        refusing, share = some.chain.code(some.deploy("Taker").address), str(COIN * 25 // 10000)                 # a contract that cannot take coins
        for codes, delivered in (({}, True), ({SHOP: refusing}, False)):
            with self.subTest(refused=not delivered):
                (l, _), given = self.shop(25, 0, codes=codes), Given(12, (8453,))
                given.on(l, 20 * COIN)
                d = self.start(given, {8453: l.node}, 8453)
                d.standing("Active")
                self.unlocked(d)
                self.form(d, "1", TO)
                d.page.locator("#review").click()
                self.review(d)
                d.press("Send")
                d.wait("Sent on Base")
                d.finish()
                self.assertEqual((l.balance(TO), l.balance(SHOP)), (COIN, int(share) if delivered else 0))
                tx = hx(l.node.sent[-1])
                fee = lambda lines: [(x["what"], x["base units"], x["fee signed at most"], x["fee worked out"], x["fee delivered"]) for x in lines if x["transaction"] == tx and x["what"] == "service fee"]
                seen = [("service fee", share, "0.0025", "0.0025", "yes, the wallet's balance shows it") if delivered else ("service fee", "0", "0.0025", "0.0025", "no, its receiver did not take it")]
                d.page.wait_for_function("() => activityOf(here(), me().address)[0].coins?.some(c => c.title === 'Service fee' && c.delivered !== undefined)")
                self.assertEqual(fee(self.exported(d)[1]), seen)
                keeps_nothing = lambda method, params: {"error": {"code": -32000, "message": "missing trie node"}} if method == "eth_getBalance" and params[1] not in ("latest", "pending") else l.node(method, params)
                for nodes, want in (({8453: l.node}, seen), ({8453: keeps_nothing}, [("service fee", "", "0.0025", "0.0025", "not confirmed")])):
                    fresh = self.start(given, nodes, 8453)                                                       # a device that restored the wallet
                    fresh.page.locator("[data-tab=activity]").click()
                    for _ in range(2):
                        fresh.press("Load from the network", where=fresh.page.locator(".tabs"))
                        fresh.page.locator(".log .quiet", has_text="Blocks 0 to").wait_for()
                    fresh.page.wait_for_function("() => !activityOf(here(), me().address).some(x => x.unread)")
                    self.assertEqual(fee(self.exported(fresh)[1]), want)
                    fresh.page.locator(".log details").first.click()
                    fresh.page.locator(".log details[open]").get_by_text("Service fee").first.wait_for()
                    if not want[0][1]:
                        fresh.page.locator(".log details[open]").get_by_text("Nothing confirms that it arrived.").wait_for()

    def test_the_lower_maximum_before_a_rise(self):
        """When a higher share is announced and can start before a payment ends, the share can come to more than the price. The page compares the most that each can take,
        and says what the share takes now and at most."""
        (l, wl1), given = self.shop(10, COIN // 2), Given(12, (8453,))
        set_fee(l, SHOP, 25, WL1, COIN // 2)
        l.later(DAY - 1800)                                                                                    # 0.25% in half an hour
        given.on(l, 20 * COIN)
        wl1.send("mint", given.address, 1000 * COIN)
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, {"kind": "erc20", "address": WL1, "name": "Wrapped L1", "symbol": "wL1", "decimals": 18})
        d.standing("Active")
        self.unlocked(d)
        self.form(d, "400", asset=WL1, options=())
        picks = d.sheet.locator(".pick").all_inner_texts()
        self.assertEqual([x.split("\n")[0] for x in picks], ["The lower maximum", "As a share", "As the price"])
        self.assertRegex(picks[1].replace("\n", " "), r"^As a share 0\.1% now, 0\.25% from .+$")
        d.page.locator("#review").click()
        self.assertEqual(self.review(d)["Service fee"], "0.5 wL1")                                           # the most that the share can take is 1 wL1
        d.press("Close")
        self.form(d, "400", asset=WL1, options=("As a share",))
        d.page.locator("#review").click()
        self.assertRegex(self.review(d)["Service fee"], r"^0\.4 wL1 \(0\.1%\) now up to 1 wL1 \(0\.25%\) from .+$")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(wl1.call("balanceOf", SHOP), 4 * COIN // 10)

    def test_a_price_whose_token_changes_before_the_payment_ends(self):
        """A payment signs the token of the price. If whoever gets the fee has named another token that starts before the payment would end, no price is offered for it, and
        the options say why. A payment of the level High is valid for a day, one of Standard for an hour."""
        some, B = lab(), checksum("0x" + "b0" * 20)
        l, _ = self.shop(10, COIN // 2, codes={B: some.chain.code(some.deploy("Picky").address)})
        set_fee(l, SHOP, 10, B, COIN // 2)                                                                 # another token from tomorrow
        l.later(12 * 3600)
        for n, guarded, offered in ((12, False, True), (15, True, False)):
            with self.subTest(guarded=guarded):
                given = Given(n, (8453,), guarded=guarded)
                given.on(l, 20 * COIN)
                d = self.start(given, {8453: l.node}, 8453)
                d.standing("Active")
                self.unlocked(d)
                self.form(d, "1", TO, options=())
                picks = [x.split("\n")[0] for x in d.sheet.locator(".pick").all_inner_texts()]
                self.assertEqual(picks, ["The lower maximum", "As a share", "As the price"] if offered else [])
                if not offered:
                    d.sheet.get_by_text("The service fee cannot be paid as the price here: it changes").wait_for()
                    self.assertRegex(d.sheet.inner_text().replace("\n", " "), r"cannot be paid as the price here: it changes .+, before this payment would end\. A share is taken\.")
                d.press("Close")

    def test_max_with_somebody_else_sending(self):
        """A sender that is named gets the gas back in any case, so Max keeps what the wallet may have to pay back. The wallet's own gas account bears the gas where the
        wallet cannot pay it back."""
        l, given, other = lab(), Given(17), checksum("0x" + "0e" * 20)
        given.on(l, 5 * COIN)
        d = self.start(given, {29: l.node})
        d.standing("Active")
        self.unlocked(d)
        maximum = lambda: (d.sheet.get_by_role("button", name="Max", exact=True).click(), d.page.wait_for_timeout(800), d.sheet.locator("#amount").input_value())[-1]
        self.form(d, "", TO, options=())
        self.assertEqual(maximum(), "5")
        d.page.locator("#review").click()
        shown = self.review(d)
        self.assertEqual((shown["From"], shown["Paid by"]), (f"PQ0X account {brief(given.address)}", f"Gas account {brief(given.gas)}"))      # both accounts, each with its name and its address
        d.press("Close")
        self.form(d, "", TO, options=())
        d.sheet.get_by_label("Somebody else sends it").fill(other)
        most = maximum()
        d.page.locator("#review").click()
        back = re.search(r"Gas paid back\nat most ([0-9.]+) L1", d.wait("Gas paid back"))[1]                   # its review has no network fee: the sender pays it
        n, b = (int(round(float(x) * 10 ** 6)) for x in (most, back))
        self.assertTrue(0 < 5 * 10 ** 6 - n <= b + 1, (most, back))                                          # everything but what it may pay back
        d.press("Close")
        self.form(d, "5", TO, options=())
        d.sheet.get_by_label("Somebody else sends it").fill(other)
        d.page.locator("#review").click()
        self.assertRegex(d.wait("The wallet has"), r"5 L1 that it sends, and up to [0-9.]+ L1 of gas that the wallet pays back to")

    def test_what_other_contracts_pretend(self):
        """Anybody can log a transfer from this wallet to an address that looks like a known one, and an event that looks like the account's own."""
        l, given = lab(), Given(18)
        given.on(l)
        liar = l.deploy("Liar")
        liar.send("transfer_", given.address, OTHER, 0)
        d = self.start(given, {29: l.node})
        self.unlocked(d)
        d.page.locator("nav [data-view=contracts]").click()
        d.page.get_by_label("Interface").select_option("custom")
        d.page.get_by_label("ABI").fill("function payment(uint256 refund)")
        d.press("Write", where=d.page.locator("#content"))
        d.page.get_by_label("Contract", exact=True).fill(liar.address)
        d.page.get_by_label("refund (uint256)").fill(str(10 ** 24))
        d.press("Review", where=d.page.locator("#content"))
        d.send()
        real = next(A.PQ0X.event(x)[1]["refund"] for x in l.node.eth_getTransactionReceipt(hx(l.node.sent[-1]))["logs"] if checksum(x["address"]) == given.address)
        d.page.locator("nav [data-view=wallet]").click()
        d.page.locator("[data-tab=activity]").click()
        self.assertEqual(d.js("() => activityOf(here(), me().address)[0].back"), str(real))
        d.press("Load from the network", where=d.page.locator(".tabs"))
        row = d.page.locator(".log details", has_text="Not sent by you")
        row.locator("summary").click()
        self.assertIn("This wallet has not sent it.", row.inner_text())
        self.assertIn("Not in your list. Anybody can copy a name.", row.inner_text())
        d.press("Export", where=d.page.locator(".tabs"))
        lines = json.loads(d.saves(lambda: d.choose("JSON")).read_text())["lines"]
        self.assertEqual([x["what"] for x in lines if x["to"] == OTHER], ["not sent by you"])

    def test_a_node_that_has_the_transaction_already(self):
        """It took the payment and then says that it knows it, because it was asked twice. The page goes on and finds the receipt."""
        l, given, words = lab(), Given(90), ["tx already in mempool"]
        given.on(l)

        def twice(method, params):
            answer = l.node(method, params)
            return {"error": {"code": -32000, "message": words[0]}} if method == "eth_sendRawTransaction" else answer
        d = self.start(given, {29: twice})
        d.standing("Active")
        before = l.balance(TO)
        for words[0], end in (("tx already in mempool", "Sent on GenesisL1"), ("unknown transaction type", "unknown transaction type")):
            self.form(d, "0.5")
            d.press("Continue")
            self.get_to_the_review(d, l)
            d.press("Send")
            d.wait(end)
            d.page.keyboard.press("Escape")
            d.page.locator("dialog[open]").first.wait_for(state="detached")
        self.assertEqual(l.balance(TO) - before, COIN)                                                       # the second one arrived too. The page did not know that, and said what the node said

    def test_an_activation_whose_answer_gets_lost(self):
        """The receipt says that the account is open. That the node says nothing right after it makes no failed activation out of it, neither on the screen nor in the activity."""
        l, given, silent = lab(), Given(94), []

        def node(method, params):
            if silent:
                return None
            got = l.node(method, params)
            if method == "eth_getTransactionReceipt" and got.get("result"):
                silent.append(method)
            return got
        l.pay(given.gas, COIN)
        d = self.start(given, {29: node})
        d.standing("Not active yet")
        d.page.locator("#open").click()
        d.unlock()
        d.wait("goes live")
        d.press("Activate")
        d.wait("Active on GenesisL1")
        silent.clear()
        d.finish()
        d.js("async () => { await look(); }")
        d.standing("Active")
        self.assertEqual(d.js("Object.values(store.data.log).flat().map(x => [x.title, x.status])"), [["Activated", "done"]])

    def test_a_browser_without_space(self):
        """Old activity goes before anything else does. Keys must not get lost because a list is long."""
        l, given = lab(), Given(19)
        given.on(l)
        d = self.start(given, {29: l.node})
        kept = d.js("""() => {
            store.save(d => { d.log.x = Array.from({length: 500}, (_, n) => ({id: String(n), title: "x".repeat(900)})); });
            const real = Storage.prototype.setItem;
            Storage.prototype.setItem = function (k, v) { if (v.length > 300000) throw new DOMException("full", "QuotaExceededError"); return real.call(this, k, v); };
            changeWallet(me().address, w => { w.mark = "still here"; });
            const now = JSON.parse(localStorage.getItem(store.key));
            return [store.lasting, now.log.x.length, Object.values(now.wallets)[0].mark]; }""")
        self.assertEqual(kept, [True, 40, "still here"])

    # ---------------------------------------------------------- asking and being asked

    def test_an_address_and_a_request_are_two_things(self):
        """The request always names network and asset. While its amount is not valid there is no code, nothing to copy and nothing to share."""
        l, given = lab(), Given(13)
        given.on(l, COIN, 0)
        token = l.deploy("Dollar", 6)
        d = self.start(given, {29: l.node})
        self.list_assets(d, 29, given.address, {"kind": "erc20", "address": token.address, "name": "US Dollar", "symbol": "USD", "decimals": 6})
        d.standing("Active")
        d.press("Receive", where=d.page.locator(".acts"))
        d.press("Copy address")
        self.assertEqual(d.js(SCAN), given.address)
        self.assertEqual(d.sheet.get_by_label("Amount").is_visible(), False)
        d.press("Request")
        copy = d.sheet.get_by_role("button", name="Copy request")
        self.assertEqual(d.js(SCAN), f"ethereum:{given.address}@29")
        for text in ("1,25", "1.", "0", "-1", "1e3"):
            d.fill("Amount", text)
            self.assertEqual((d.js(SCAN), copy.is_disabled()), (None, True), text)
            self.assertIn("No code without a valid amount", d.sheet.inner_text())
        d.fill("Amount", "1.25")
        self.assertEqual((d.js(SCAN), copy.is_disabled()), (f"ethereum:{given.address}@29?value={125 * COIN // 100}", False))
        self.assertIn("1.25 L1", d.sheet.inner_text())
        d.sheet.get_by_label("Asset").select_option(token.address)
        self.assertEqual(d.js(SCAN), f"ethereum:{token.address}@29/transfer?address={given.address}&uint256=1250000")
        d.fill("Amount", "")
        self.assertEqual(d.js(SCAN), f"ethereum:{token.address}@29/transfer?address={given.address}")
        self.assertEqual(d.js("t => { const r = readRequest(t); return [r.chain, r.to, r.token, r.n]; }", d.js(SCAN)), [29, given.address, token.address, None])

    def test_a_payment_link_waits_for_the_wallet(self):
        """It survives the setup, stands on the home screen until it is paid or thrown away, and still needs a review."""
        l, given = lab(8453), Given(14, (29, 8453))
        given.on(l)
        link = f"#pay=ethereum%3A{TO}%408453%3Fvalue%3D{25 * COIN // 10}"
        d = self.device({29: lab().node, 8453: l.node}, start=link)
        d.js("a => { store.save(d => { d.creator = a; }); }", HOME.creator)
        self.assertIn("2.5 ETH", d.wait("The payment waits here until you have a wallet."))
        d.choose("Restore a wallet")
        d.accept()
        d.choose("Backup file")
        path = d.files / "given.json"
        path.write_text(json.dumps(given.data))
        d.give("Backup file", path)
        d.press("Restore")
        d.wait("is back")
        d.press("Close")
        waiting = d.page.locator("#waiting")
        self.assertIn(f"2.5 ETH to {brief(TO)} on Base", waiting.inner_text())
        d.press("Continue", where=waiting)
        d.page.locator("#to").wait_for()
        self.assertEqual((d.js("() => state.net"), d.page.locator("#to").input_value(), d.page.locator("#amount").input_value()), (8453, TO, "2.5"))
        self.assertTrue(waiting.is_visible())
        before = l.balance(TO)
        d.page.locator("#review").click()
        d.unlock()
        d.send()
        self.assertEqual(l.balance(TO) - before, 25 * COIN // 10)
        self.assertEqual(waiting.count(), 0)
        d.page.goto(d.page.url.split("#")[0] + link)
        d.page.locator("#to").wait_for()
        d.press("Close")
        d.press("Forget this payment", where=waiting)
        waiting.wait_for(state="detached")

    # ------------------------------------------------------------------- offline, for somebody else

    def test_offline_for_somebody_who_sends_it(self):
        """With the High level the words stay on the offline device here too. The file says when it is complete, and who can use it then."""
        l, given = lab(), Given(15, guarded=True)
        given.on(l)
        d, off = self.start(given, {29: l.node}), self.device(offline=True)
        d.standing("Active")
        self.unlocked(d)
        sender = l.stranger.address
        self.form(d, "0.5")
        d.fill("Somebody else sends it", sender)
        d.page.locator("#review").click()
        self.assertIn("Sign on a device that is offline.", d.wait("can make this payment."))
        file = d.saves(lambda: d.press("Save for offline signing"))
        shown = d.wait("The file is saved")
        self.assertIn("It still needs 1 backup signature. With that it is complete: only " + sender, shown)
        self.assertIn("Take it to the offline device", shown)
        d.finish()
        r = json.loads(file.read_text())
        self.assertIn("daily signature", r)
        self.assertEqual(l.refused(W.Account(l.chain, given.identity), {**r, "guarded": False}, l.stranger), "InvalidKey")            # worth nothing yet
        public = off.files / "public.json"
        public.write_text(json.dumps({k: v for k, v in given.data.items() if k != "daily keys"}))
        off.restore(public)
        off.offline_signing("Sign a request")
        off.give("Files from the other device", file)
        off.press("Continue")
        self.assertIn("nobody asks you again", off.wait("Your signature completes this payment."))
        off.press("It is right. Type the words")
        off.type_words(words(3))
        off.press("Sign")
        signed = json.loads(off.saves(lambda: off.press("Save the file")).read_text())
        before = l.balance(TO)
        W.Account(l.chain, given.identity).submit(l.stranger, signed)
        self.assertEqual(l.balance(TO) - before, COIN // 2)


class ServiceFee(Owner):
    """From the account that installs PQ0X to the wallet that gets the service fee, and what that wallet does with it."""

    def in_force(self, l):
        """What the contract says: the fee now, the one that comes, and the hours until then."""
        now, coming, start = A.PQ0X.result("serviceFee", l.chain.call(HOME.kernel, A.PQ0X.call("serviceFee")))
        plain = lambda f: (checksum(f[0]), f[1], checksum(f[2]), f[3])
        return plain(now), plain(coming), max(0, round((start - l.chain.now()) / 3600))

    def test_a_wallet_that_is_not_active_there_yet(self):
        """It gets the fee all the same. To change it, the page asks to activate the wallet first."""
        l, g, given = Lab(8453), lab(), Given(83, (8453, 29))
        given.on(g)
        set_fee(l, given.address, 10)
        l.later(DAY + 5)
        d = self.start(given, {8453: l.node, 29: g.node}, 8453)
        d.standing("Not active yet")
        l.pay(OTHER, 1)
        payer = Given(84, (8453,))
        a = payer.on(l)
        a.submit(l.payer, a.spend_request(keys.Daily(payer.seed, 8453), [W.call(OTHER, COIN)]))
        self.assertEqual(l.balance(given.address), COIN // 1000)
        d.js("async () => { await look(); }")
        d.page.locator("#more").click()
        d.sheet.locator(".rows button", has_text="Service fee").click()
        d.wait("Activate this wallet on Base first.")
        d.press("Activate")
        d.unlock()
        l.pay(d.gas_account(), COIN)
        d.wait("goes live")

    def test_the_wallet_that_gets_the_fee_changes_it(self):
        """Its daily key announces the next fee, like any other payment, and passes the fee on, which is done at once. Nobody else finds an entry for it."""
        code, g, given, next_ = lab().chain.code(lab().deploy("Picky").address), lab(), Given(82, (8453, 29)), Given(86, (8453, 29))
        l = Lab(8453, {WL1: code}, own=True)
        for x in (l, g):
            given.on(x)
        next_.on(l)
        entry, more = lambda d: d.sheet.locator(".rows button", has_text="Service fee"), lambda d: (d.still(), d.page.locator("#more").click(), d.wait("Run locally"))
        d = self.start(given, {8453: l.node, 29: g.node}, 8453)
        d.standing("Active")
        more(d)
        self.assertEqual(entry(d).count(), 0)
        d.press("Close")
        C.send(l.chain, CREATOR, HOME.kernel, A.PQ0X.call("setFeeReceiver", given.address))
        d.js("async () => { await look(); }")
        d.js("id => switchTo(id)", 29)                                                                       # GenesisL1 has no fee, so the page asks for the network
        d.standing("Active")
        more(d)
        entry(d).click()
        d.choose("Base")
        d.wait("Choose who gets it")
        d.choose("Change the fee")
        d.wait("A change starts 24 hours after you send it.")
        form = lambda: [d.sheet.get_by_label(x, exact=True).input_value() for x in ("Share in %", "Or a price", "Price paid in")]
        self.assertEqual(form(), ["0.1", "1", "wl1"])
        d.fill("Share in %", "0.51")
        d.press("Review")
        d.wait("The share is 0.5% at most.")
        d.fill("Share in %", "0.2")
        d.press("Review")
        d.unlock()
        shown = self.review(d)
        self.assertEqual(shown["Service fee"], "0.1% of what is sent")                                        # which is nothing
        said = [f"Set the service fee of PQ0X at {HOME.kernel}: 0.2% of what a payment sends, or 1,000,000,000,000,000,000 base units of token {WL1} for a whole payment", "That is 1 if the token has 18 decimals",
                "It starts a day later"]
        self.assertEqual([x for x in d.sheet.locator(".act").all_inner_texts()[0].split("\n") if x][1:], said)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(self.in_force(l), ((given.address, 10, WL1, COIN), (given.address, 20, WL1, COIN), 24))
        d.page.locator("[data-tab=activity]").click()
        d.page.locator(".log").get_by_text("Service fee set").wait_for()

        more(d)                                                                                              # and away with it, in the middle of the change
        entry(d).click()
        d.wait("A change is on its way.")
        d.choose("Choose who gets it")
        d.wait("You give the fee away.")
        name = lambda to: (d.fill("PQ0X account that gets the fee", to), d.press("Continue"))
        for nobody, why in ((HOME.kernel, "nobody could change the fee again"), (WL1, "is the address of a token on Base"), (given.address, "This wallet gets the fee already.")):
            name(nobody)
            d.wait(why)
        name(next_.address)
        shown = " ".join(d.wait("After that").split())
        for x in ("Base 0.1% or 1 wL1 now, 0.2% or 1 wL1 from ", "Active, Standard", "Security level Standard on Base.", "This wallet has no say any more"):
            self.assertIn(x, shown)
        self.assertEqual(d.sheet.locator(".rows li").count(), 1)                                             # this one network is all that it is about
        self.assertTrue(d.sheet.get_by_role("button", name="Give it the fee").is_disabled())
        d.sheet.locator(".tick input").check()
        d.press("Give it the fee")
        self.review(d)
        said = [f"Give the service fee of PQ0X at {HOME.kernel} to {next_.address}", "That happens at once and cannot be undone: from then on only this address gets the fee, and only it can change the fee or pass it on"]
        self.assertEqual([x for x in d.sheet.locator(".act").all_inner_texts()[0].split("\n") if x][1:], said)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(self.in_force(l), ((next_.address, 10, WL1, COIN), (next_.address, 20, WL1, COIN), 24))
        d.page.locator(".log").get_by_text("Service fee passed on").wait_for()
        d.js("async () => { await look(); }")
        more(d)
        self.assertEqual(entry(d).count(), 0)
        d.press("Close")

    def test_the_form_begins_with_the_fee_of_its_network(self):
        """What somebody has typed for one network is never in the form of another one, and never in that of another wallet. The same wallet can take it over with a press."""
        base, eth, given = Lab(8453), Lab(1), Given(88, (8453, 1, 29))
        for l, rate in ((base, 10), (eth, 40)):
            given.on(l)
            set_fee(l, given.address, rate)
            l.later(DAY + 5)
        d = self.start(given, {8453: base.node, 1: eth.node, 29: lab().node}, 8453)
        form = lambda: [d.sheet.get_by_label(x, exact=True).input_value() for x in ("Share in %", "Or a price")]

        def open_form(net):
            d.js("id => switchTo(id)", net)
            d.standing("Active")
            d.js("async () => { await look(); }")
            d.still()
            d.page.locator("#more").click()
            d.sheet.locator(".rows button", has_text="Service fee").click()
            d.wait("Choose who gets it")
            d.choose("Change the fee")
            d.wait("A change starts 24 hours after you send it.")
        open_form(8453)
        self.assertEqual((form(), d.sheet.get_by_text("Fill in what you have sent").count()), (["0.1", "0"], 0))
        d.fill("Share in %", "0.15")
        d.press("Review")
        d.unlock()
        self.review(d)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        open_form(1)
        self.assertEqual(form(), ["0.4", "0"])
        d.press("Fill in what you have sent to Base")
        self.assertEqual(form(), ["0.15", "0"])
        d.press("Close")
        self.assertEqual(self.in_force(eth)[1][1], 40)                                                       # nothing was sent
        open_form(1)
        self.assertEqual(form(), ["0.4", "0"])
        d.press("Close")
        d.js("a => { lastFee.address = a; }", OTHER)                                                         # as if another wallet had done it
        open_form(1)
        self.assertEqual((form(), d.sheet.get_by_text("Fill in what you have").count()), (["0.4", "0"], 0))
        d.press("Close")

    def test_a_change_of_the_fee_that_was_only_saved(self):
        """With the level High a change goes into a file first. The page never calls that sent, because nobody but its owner knows what becomes of the file."""
        base, eth, given = Lab(8453), Lab(1), Given(95, (8453, 1, 29), guarded=True)
        for l, rate in ((base, 10), (eth, 40)):
            given.on(l)
            set_fee(l, given.address, rate)
            l.later(DAY + 5)
        was = [self.in_force(l) for l in (base, eth)]
        d = self.start(given, {8453: base.node, 1: eth.node, 29: lab().node}, 8453)
        for net, last in ((8453, 0), (1, 1)):
            d.js("id => switchTo(id)", net)
            d.standing("Active")
            d.js("async () => { await look(); }")
            d.still()
            d.page.locator("#more").click()
            d.sheet.locator(".rows button", has_text="Service fee").click()
            d.wait("Choose who gets it")
            d.choose("Change the fee")
            d.wait("A change starts 24 hours after you send it.")
            self.assertEqual((d.sheet.get_by_role("button", name="Fill in what you have saved for Base", exact=True).count(), d.sheet.get_by_text("you have sent").count()), (last, 0))
            if not last:
                d.fill("Share in %", "0.15")
                d.press("Review")
                d.unlock()
                d.wait("Needs 1 backup signature.")
                d.saves(lambda: d.press("Save for offline signing"))
                d.wait("The request is saved")
                d.finish()
        d.press("Fill in what you have saved for Base")
        self.assertEqual(d.sheet.get_by_label("Share in %", exact=True).input_value(), "0.15")
        d.press("Close")
        self.assertEqual([self.in_force(l) for l in (base, eth)], was)                                       # nothing was sent anywhere


if __name__ == "__main__":
    unittest.main()
