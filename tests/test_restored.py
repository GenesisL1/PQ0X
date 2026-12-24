# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A wallet that comes back brings its tokens, activity can be loaded from any block, every network says what its service fee is, a cost that is not complete is called so, and every kind
of permission has words. Needs the same browser as test_page.py."""
import json
import unittest

from lab import A, COIN, HELPERS, ROOT, C, Helper, Interface, W, backup, checksum, encode, hx, keccak256, lab, set_fee, to_bytes
from pq0x.abi import decode
from swaplab import MULTICALL, multicall3
from test_page import TO, setUpModule, tearDownModule  # noqa: F401, the browser of that module
from test_wallet import DAY, OTHER, SHOP, WL1, Given, Owner

BASE = 8453
ROWS = {r["id"]: r for r in json.loads((ROOT / "page" / "networks.json").read_text(encoding="utf-8"))}


class Far:
    """The same chain as a node of a busy network shows it: a million blocks came before what happened here, 300,000 after it, and nobody gets the logs of more than 10,000 blocks at once. Many public nodes
    are not as good as that: they can have no logs at all (`mute`), or only those of contracts that the question names (`named`), and forget the state of old blocks (`forgets`)."""
    BEFORE, AFTER, MOST = 1_000_000, 300_000, 10_000

    def __init__(self, node, most=MOST, mute=False, named=False, forgets=False):
        self.node, self.asked, self.calls, self.most, self.mute, self.named, self.forgets = node, [], [], most, mute, named, forgets
        self.last, self.now = int(node.eth_blockNumber(), 16), int(node.eth_getBlockByNumber()["timestamp"], 16)

    def __call__(self, method, params):
        self.calls.append(method)
        tip = self.BEFORE + self.last + self.AFTER
        if method == "eth_blockNumber":
            return {"result": hex(tip)}
        if method == "eth_getBlockByNumber":
            n = tip if params[0] in ("latest", "pending") else int(params[0], 16)
            if self.BEFORE <= n <= self.BEFORE + self.last:
                return {"result": {**self.node.eth_getBlockByNumber(hex(n - self.BEFORE)), "number": hex(n)}}
            return {"result": {**self.node.eth_getBlockByNumber(), "number": hex(n), "timestamp": hex(self.now + 2 * (n - self.BEFORE - self.last))}}
        if method == "eth_getLogs":
            first, last = (int(params[0][k], 16) for k in ("fromBlock", "toBlock"))
            self.asked.append((first, last))
            if self.mute or self.named and "address" not in params[0]:
                return {"error": {"code": -32005, "message": "limit exceeded"} if self.mute else {"code": -32602, "message": "Please specify an address in your request"}}
            if last - first >= self.most:
                return {"error": {"code": -32600, "message": f"eth_getLogs is limited to a {self.most:,} range"}}
            a, b = max(0, first - self.BEFORE), last - self.BEFORE
            return {"result": [self.moved(x) for x in self.node.eth_getLogs({**params[0], "fromBlock": hex(a), "toBlock": hex(b)})] if b >= 0 else []}
        if method in ("eth_getTransactionReceipt", "eth_getTransactionByHash"):
            got = self.node(method, params)
            if got.get("result"):
                got["result"] = self.moved(got["result"])
                got["result"]["logs"] = [self.moved(x) for x in got["result"].get("logs", [])]
            return got
        old = [i for i, p in enumerate(params) if i and isinstance(p, str) and p.startswith("0x") and len(p) < 12]
        if self.forgets and any(int(params[i], 16) < tip - 128 for i in old):
            return {"error": {"code": -32000, "message": "missing trie node"}}
        return self.node(method, [hex(min(self.last, max(0, int(p, 16) - self.BEFORE))) if i in old else p for i, p in enumerate(params)])

    def moved(self, x):
        return {**x, "blockNumber": hex(int(x["blockNumber"], 16) + self.BEFORE)}


class Shelf:
    """The lab's chain with any number of tokens and NFTs on it, which are only there for whoever asks. `things` are {address: ("erc20", name, symbol, decimals, how much there is), ("erc721", name, the numbers
    that `owner` has) or ("erc1155", name, {number: how many})}. `many` says whether Multicall3 is there. A `mute` node takes a question and gives no answer."""
    KINDS = {"80ac58cd": "erc721", "d9b67a26": "erc1155"}

    def __init__(self, node, owner, things, many=True):
        self.node, self.owner, self.things, self.many, self.mute, self.asked, self.looks = node, owner, things, many, False, [], []

    def __call__(self, method, params):
        self.asked.append(method)
        if self.mute:
            return None
        to = checksum(params[0]) if method == "eth_getCode" else checksum(params[0]["to"]) if method == "eth_call" and params[0].get("to") else None
        if method == "eth_getCode" and (to in self.things or to == MULTICALL):
            return {"result": hx(b"\x60\x01" if to in self.things else multicall3() if self.many else b"")}
        if method == "eth_call" and to == MULTICALL and self.many:
            got = [self.one(checksum(a), data) for a, _, data in decode(["(address,bool,bytes)[]"], to_bytes(params[0]["data"])[4:])[0]]
            return {"result": hx(encode(["(bool,bytes)[]"], [[(x is not None, x or b"") for x in got]]))}
        if method == "eth_call" and to in self.things:
            got = self.one(to, to_bytes(params[0]["data"]))
            return {"error": {"code": 3, "message": "execution reverted"}} if got is None else {"result": hx(got)}
        return self.node(method, params)

    def one(self, to, data):
        """What a contract answers, or None if it refuses."""
        if to not in self.things:
            got = self.node("eth_call", [{"to": to, "data": hx(data)}, "latest"])
            return to_bytes(got["result"]) if "result" in got else None
        kind, name, *rest = self.things[to]
        asked = next(q for q in ("supportsInterface(bytes4)", "name()", "symbol()", "decimals()", "balanceOf(address)", "ownerOf(uint256)", "balanceOf(address,uint256)") if keccak256(q.encode())[:4] == data[:4])
        self.looks.append((to, asked))
        if asked == "supportsInterface(bytes4)":
            return encode(["bool"], [self.KINDS.get(data[4:8].hex()) == kind]) if kind != "erc20" else None
        if asked == "name()":
            return encode(["string"], [name])
        if asked == "ownerOf(uint256)" and kind == "erc721":
            return encode(["address"], [self.owner if int.from_bytes(data[4:], "big") in rest[0] else TO])
        if asked == "balanceOf(address,uint256)" and kind == "erc1155":
            return encode(["uint256"], [rest[0].get(int.from_bytes(data[36:], "big"), 0)])
        if kind == "erc20" and asked in ("symbol()", "decimals()", "balanceOf(address)"):
            return encode(["string" if asked == "symbol()" else "uint256"], [rest[("symbol()", "decimals()", "balanceOf(address)").index(asked)]])
        return None


def some_tokens(n, word="token"):
    return {checksum("0x" + keccak256(f"{word} {i}".encode()).hex()[-40:]): ("erc20", f"Token {i}", f"T{i}", 6, 10 ** 6 * (i + 1)) for i in range(n)}


places = lambda tokens: [{"kind": "erc20", "address": a} for a in tokens]


class Restored(Owner):
    def assets(self, d):
        """What stands in the list of assets, as [name and small print, amount]."""
        d.still()
        d.page.locator("[data-tab=assets]").click()
        return [[" ".join(x.locator(".what").inner_text().split()), " ".join((x.locator(".much").inner_text() if x.locator(".much").count() else "").split())] for x in d.page.locator("[role=tabpanel] .rows > li").all()]

    # ------------------------------------------------------------------------ the form for sending

    def test_max_says_its_fee(self):
        """Max changes the amount and the fee next to it together. A payment link that brings its amount along shows the fee of that at once."""
        (l, wl1), given = self.shop(10, COIN), Given(70, (BASE,))
        given.on(l, fund=5 * COIN)
        wl1.send("mint", given.address, 2001 * COIN)
        d = self.start(given, {BASE: l.node}, BASE)
        d.standing("Active")
        d.page.locator("[role=tabpanel]").get_by_text("wL1", exact=True).first.wait_for()
        for asset, one, fee, most, fee_of_most in ((WL1, "1", "0.001 wL1 (0.1%)", "2000", "1 wL1"), ("coin", "1", "0.001 ETH (0.1%)", "4.995004995004995005", "0.004995 ETH (0.1%)")):
            with self.subTest(asset):
                self.form(d, one, asset=asset, options=None)
                self.assertEqual(d.sheet.locator(".fee").inner_text(), f"Service fee: {fee}")
                d.press("Max")
                d.page.wait_for_function("m => [...document.querySelectorAll('dialog[open] #amount')].pop().value === m", arg=most)
                self.assertEqual(d.sheet.locator(".fee").inner_text(), f"Service fee: {fee_of_most}")
                d.press("Close")
        d.js("a => { fillIn({chain: 8453, to: a, token: null, n: 2000000000000000000n}); }", TO)
        d.wait("Service fee: 0.002 ETH (0.1%)")

    # ------------------------------------------------------------------- a wallet that comes back

    def test_the_tokens_come_back_with_the_file(self):
        """The backup file says where the assets of the wallet are, and the network says what they are. Names and decimals are not in the file, so nobody who changes it can give a token another
        name."""
        (l, wl1), given = self.shop(10), Given(71, (BASE,))
        given.on(l)
        points, art = l.deploy("Coin", "Shop points", "PTS", 3), l.deploy("Art")
        points.send("mint", given.address, 1_234_500)
        art.send("mint", given.address, 7)
        wl1.send("mint", given.address, 3 * COIN)
        d = self.start(given, {BASE: l.node}, BASE)
        d.standing("Active")
        for address, number in ((points.address, None), (art.address, "7")):                                  # as a person adds them
            d.press("Add an asset", where=d.page.locator(".tabs"))
            d.fill("Contract", address)
            d.press("Continue")
            d.wait("Anybody can copy a name.")
            if number:
                d.fill("Number of the NFT", number)
            d.press("Add")
            d.page.locator("dialog[open]").first.wait_for(state="detached")
        before = self.assets(d)
        self.assertEqual([x[0] for x in before], ["ETH Base", "wL1 wL1", "PTS Shop points", "Art #7 NFT"])     # wL1 is in the page's own list, so it is there without being added
        self.assertEqual([x[1] for x in before[1:]], ["3", "1,234.5", "Owned"])
        file = d.saves(lambda: d.js("() => downloadBackup(me().address)"))
        data = json.loads(file.read_text())
        self.assertEqual(data["assets"], {str(BASE): [{"kind": "erc20", "address": WL1}, {"kind": "erc20", "address": points.address}, {"kind": "erc721", "address": art.address, "id": "7"}]})
        public = json.loads(d.saves(lambda: d.js("() => downloadBackup(me().address, {publicOnly: true})")).read_text())
        self.assertEqual({"assets", "find", "daily keys"} & set(public), set())

        fresh = self.device({BASE: l.node})
        fresh.js("id => switchTo(id)", BASE)
        fresh.page.locator("#restore").click()
        fresh.accept()
        fresh.choose("Backup file")
        fresh.give("Backup file", file)
        fresh.press("Restore")
        said = " ".join(fresh.wait("is back").split())
        for words in ("Networks. It was active on Base. Look at each one.", "Tokens and NFTs. The file names 3 on Base. They and the well-known tokens come back by themselves, network by network. Add any other by its contract address.",
                      "Activity. It is not in the file. Load it from each network.", "Compare the balances before you send anything."):
            self.assertIn(words, said)
        fresh.finish()
        fresh.page.locator("[role=tabpanel]").get_by_text("Art #7").wait_for()
        self.assertEqual(sorted(self.assets(fresh)), sorted(before))
        self.assertIsNone(fresh.js("() => me().data.find?.[8453] ?? null"))

        # Without a network the file cannot say more than where they are. That is kept until there is one, also in a new backup file.
        away = self.device({}, offline=True)
        away.page.locator("#restore").click()
        away.accept()
        away.choose("Backup file")
        away.give("Backup file", file)
        away.press("Restore")
        away.wait("is back")
        away.finish()
        again = json.loads(away.saves(lambda: away.js("() => downloadBackup(me().address)")).read_text())
        self.assertEqual(again["assets"], data["assets"])

        # What nobody can read in a changed file is counted and left out, and an address without a contract does no harm.
        odd = {**data, "assets": {str(BASE): [{"kind": "erc20", "address": "0x" + "12" * 20, "symbol": "USDC"}, {"kind": "coin", "address": WL1}, {"kind": "erc721", "address": art.address, "id": "<b>"}, 5, None,
                                              {"kind": "erc20", "address": "javascript:"}, {"kind": "erc20", "address": points.address, "symbol": "USDC", "decimals": 0}], "x": [], "1": "?"}}
        path = fresh.files / "odd.json"
        path.write_text(json.dumps(odd))
        third = self.device({BASE: l.node})
        third.js("id => switchTo(id)", BASE)
        third.page.locator("#restore").click()
        third.accept()
        third.choose("Backup file")
        third.give("Backup file", path)
        third.press("Restore")
        self.assertIn("7 entries in the list of assets can't be read. Your keys are not affected.", " ".join(third.wait("is back").split()))
        third.finish()
        third.page.locator("[role=tabpanel]").get_by_text("PTS", exact=True).wait_for()
        third.page.get_by_text("Base does not know 1 entry of your backup.").wait_for()
        self.assertEqual(sorted(x[0] for x in self.assets(third)), ["ETH Base", "PTS Shop points", "wL1 wL1"])
        self.assertEqual((third.errors, fresh.errors, away.errors), ([], [], []))

    def back(self, given, nodes, assets, net=BASE):
        """The wallet on a new device, out of a backup file with these assets."""
        d = self.device(nodes)
        d.js("id => switchTo(id)", net)
        path = d.files / "long.json"
        path.write_text(json.dumps({**given.data, "assets": assets}))
        d.js("() => { const real = fetch; let n = 0; window.atOnce = 0; window.fetch = (...a) => { atOnce = Math.max(atOnce, ++n); return real(...a).finally(() => n--); }; }")
        d.restore(path)
        return d

    MINE = "() => assetsOf(here(), me().address).filter(a => !listedOn(here()).some(x => same(x.address, a.address))).map(({kind, address, id}) => ({kind, address, ...(id === undefined ? {} : {id})}))"

    def test_every_entry_comes_back(self):
        """A list has no limit that nobody hears of. 499, 500 and 501 tokens on one network, 501 on a second one and a collection of NFTs on a third come back whole, each with its amount, and the next backup file
        names all of them again. Many questions go as one, and a node never gets more than eight at once."""
        (l, _), given = self.shop(), Given(74, (BASE, 1, 29))
        for chain in (l, lab(1), lab(29)):
            given.on(chain)
        a = given.address
        others = some_tokens(501, "other")
        art, cards = checksum("0x" + "a7" * 20), checksum("0x" + "ca" * 20)
        for n in (499, 500, 501):
            tokens = some_tokens(n)
            nodes = {BASE: Shelf(l.node, a, tokens), 1: Shelf(lab(1).node, a, others, many=False), 29: Shelf(lab(29).node, a, {art: ("erc721", "Art", set(range(299))), cards: ("erc1155", "Cards", {7: 12})}, many=False)}
            nfts = [{"kind": "erc721", "address": art, "id": str(i)} for i in range(300)] + [{"kind": "erc1155", "address": cards, "id": "7"}]
            file = {str(BASE): places(tokens), "29": nfts, **({"1": places(others)} if n == 501 else {})}
            d = self.back(given, nodes, file)
            d.page.wait_for_function("() => !me().data.find?.[8453] && !factsOf(here(), me().address).seeking")
            self.assertEqual(d.js(self.MINE), file[str(BASE)], n)                                        # in the order of the file
            self.assertEqual(d.js("() => assetsOf(here(), me().address).filter(a => heldOf(here(), me().address, a) !== BigInt(a.name.split(' ')[1]) * 1000000n + 1000000n).length"), 0)
            self.assertLess(nodes[BASE].asked.count("eth_call"), 130)
            pane = d.page.locator("[role=tabpanel]")
            for left in range(n - 50, 0, -100):
                d.press_link(f"Show more, {left} are left")
            d.still()
            self.assertEqual(pane.locator(".rows > li").count(), n + 1)
            d.js("id => switchTo(id)", 29)
            d.page.wait_for_function("() => !me().data.find?.[29] && !factsOf(here(), me().address).seeking")
            self.assertEqual(d.js(self.MINE), nfts)
            self.assertEqual(sum(q == "name()" for _, q in nodes[29].looks), 2)                     # one look at a collection, not one for each NFT
            self.assertEqual(d.js("() => { const n = here(), a = me().address, l = assetsOf(n, a); return [l.filter(x => x.kind === 'erc721' && heldOf(n, a, x) === 1n).length, muchOf(n, l.at(-1), heldOf(n, a, l.at(-1)))]; }"), [299, "12"])
            again = json.loads(d.saves(lambda: d.js("() => downloadBackup(me().address)")).read_text())["assets"]
            self.assertEqual(again, file)
        d.js("id => switchTo(id)", 1)                                                                 # without Multicall3 every question goes by itself
        d.page.wait_for_function("() => !me().data.find?.[1] && !factsOf(here(), me().address).seeking")
        self.assertEqual(len(d.js(self.MINE)), 501)
        self.assertLessEqual(d.js("() => atOnce"), 3 * 8)                                             # three networks

    def test_several_files_at_once(self):
        """What the files of one wallet name counts together, each token and NFT once, and what the file of another wallet names counts for that one alone. The order of the files makes no difference. The page calls the list
        in the last file older only if none of these files has all of it."""
        nft = lambda *ids: [{"kind": "erc721", "address": checksum("0x" + "33" * 20), "id": str(i)} for i in ids]
        one, two = Given(301, (BASE, 1)), Given(302, (29,))
        two.data["name"] = "Second"
        files = {"three": (one, {str(BASE): nft(1, 2, 3)}), "two": (one, {str(BASE): nft(1, 2)}), "more": (one, {str(BASE): nft(4, 5), "1": nft(1)}), "other": (two, {"29": nft(7)}), "nothing": (one, {}),
                 "bad": (two, {"29": nft(7) + [{"kind": "erc721", "address": "0x12", "id": "1"}, {"kind": "shares"}]})}

        def back(*names):
            d, paths = self.device(offline=True), []
            for n in names:
                given, assets = files[n]
                paths.append(d.files / f"{n}.json")
                paths[-1].write_text(json.dumps({**given.data, "assets": assets}))
            d.page.locator("#restore").click()
            d.accept()
            d.choose("Backup file")
            d.give("Backup file", *paths)
            d.press("Restore")
            said = " ".join(d.wait("is back").split())
            d.finish()
            again = json.loads(d.saves(lambda: (d.js("() => go('keys')"), setattr(self, "row", " ".join(d.page.locator("[data-row=backup]").inner_text().split())), d.js("() => downloadBackup(me().address)"))).read_text())
            return said, "older list" in self.row, {c: sorted(int(x["id"]) for x in l) for c, l in again.get("assets", {}).items()}
        for names in (("three", "two"), ("two", "three")):
            said, older, again = back(*names)
            self.assertIn("The files name 3 on Base. They and the well-known tokens", said)
            self.assertEqual((older, again), (False, {str(BASE): [1, 2, 3]}), names)
        said, older, again = back("three", "more", "nothing")
        self.assertIn("The files name 6 on Base and Ethereum. ", said)
        self.assertEqual((older, again), (True, {str(BASE): [1, 2, 3, 4, 5], "1": [1]}))
        said, older, again = back("three", "other")
        self.assertIn("Second is back PQ0X account 0x", said)
        self.assertIn(" Savings is back too. This is about Second. ", said)
        self.assertIn("The file names 1 on GenesisL1. It and the well-known tokens", said)
        self.assertEqual((older, again), (False, {"29": [7]}))
        said, older, again = back("bad", "two", "more")
        self.assertIn("The files name 5 on Base and Ethereum. ", said)
        self.assertNotIn("can't be read", said)                                                       # that is about the other wallet
        self.assertEqual(again, {str(BASE): [1, 2, 4, 5], "1": [1]})
        said, older, again = back("two", "bad")
        self.assertIn("2 entries in the list of assets can't be read.", said)
        said, older, again = back("nothing")
        self.assertIn("Tokens and NFTs. The well-known tokens come back by themselves", said)
        self.assertEqual((older, again), (False, {}))

    def test_a_daily_key_brings_no_list(self):
        """The file of a daily key names no token. So once the wallet has one of its own, the page says that the last file has an older list."""
        given = Given(303, (BASE,))
        key, d = given.data.pop("daily keys")["1"], self.device(offline=True)
        for name, data in (("wallet", {**given.data, "assets": {}}), ("daily-1", key)):
            (d.files / f"{name}.json").write_text(json.dumps(data))
        d.restore(d.files / "wallet.json", d.files / "daily-1.json")
        row = lambda: (d.js("() => go('keys')"), " ".join(d.page.locator("[data-row=backup]").inner_text().split()), d.js("() => go('wallet')"))[1]
        self.assertRegex(row(), r"^Backup file Last one \d{4}-\d\d-\d\d$")
        self.list_assets(d, BASE, given.address, {"kind": "erc721", "address": TO, "id": "1", "name": "Art", "symbol": "NFT"})
        self.assertRegex(row(), r", with an older list of assets$")

    def test_a_list_that_stops_in_the_middle(self):
        """A node that does not answer any more loses nothing. The page says how many are open, and goes on when somebody asks it to, or with its next look."""
        (l, _), given = self.shop(), Given(75, (BASE,))
        given.on(l)
        tokens = some_tokens(200)
        node = Shelf(l.node, given.address, tokens)
        real = node.one

        def one(to, data):                                                                              # after the first forty tokens it has had enough
            node.mute = node.mute or len({a for a, q in node.looks if q == "decimals()"}) >= 40
            return real(to, data)
        node.one = one
        d = self.back(given, {BASE: node}, {str(BASE): places(tokens)})
        d.page.wait_for_function("() => me().data.find?.[8453]?.length < 200 && !factsOf(here(), me().address).seeking")
        left = d.js("() => me().data.find[8453].length")
        self.assertTrue(0 < left < 200, left)
        d.page.get_by_text(f"{left} more from your backup are not looked up yet.").wait_for()
        self.assertEqual(len(json.loads(d.saves(lambda: d.js("() => downloadBackup(me().address)")).read_text())["assets"][str(BASE)]), 200)       # a new file still has all of them
        node.mute, node.one = False, real
        d.press_link("Look now")
        d.page.wait_for_function("() => !me().data.find?.[8453]")
        self.assertEqual(len(d.js(self.MINE)), 200)

    def test_what_a_network_does_not_know(self):
        """An entry without a contract at its address, or with something else there, stays on a list of its own and in every new backup file, until somebody forgets it."""
        (l, _), given = self.shop(), Given(76, (BASE,))
        given.on(l)
        tokens, (late, never) = some_tokens(3), some_tokens(2, "late")
        node = Shelf(l.node, given.address, dict(tokens))
        file = places(tokens) + places([late]) + [{"kind": "erc721", "address": never, "id": "5"}]
        d = self.back(given, {BASE: node}, {str(BASE): file})
        d.page.get_by_text("Base does not know 2 entries of your backup.").wait_for()
        asked = len(node.asked)
        d.js("() => lookAssets()")
        self.assertLess(len(node.asked) - asked, 12)                                                    # nobody asks for them again and again
        self.assertEqual(len(json.loads(d.saves(lambda: d.js("() => downloadBackup(me().address)")).read_text())["assets"][str(BASE)]), 5)
        node.things[late] = ("erc20", "Late", "LATE", 2, 500)                                           # the node was behind
        d.press_link("Look at them")
        said = d.wait("The node may also have given a wrong answer.")
        self.assertIn("NFT #5", said)
        self.assertIn(late, "".join(said.split()))
        d.press("Look again")
        d.page.locator("[role=tabpanel]").get_by_text("LATE", exact=True).wait_for()
        d.page.get_by_text("Base does not know 1 entry of your backup.").wait_for()
        d.press_link("Look at it")
        d.press("Forget it")
        d.page.get_by_text("Base does not know").wait_for(state="detached")
        self.assertEqual(len(json.loads(d.saves(lambda: d.js("() => downloadBackup(me().address)")).read_text())["assets"][str(BASE)]), 4)

    def test_a_backup_with_an_older_list(self):
        """The page says so next to the backup file, and does not call the file itself out of date: the keys in it are the right ones. The tokens of the page's own list do not count, because they come back anyway."""
        (l, wl1), given = self.shop(), Given(77, (BASE,))
        given.on(l)
        (token, thing), = some_tokens(1).items()
        d = self.start(given, {BASE: Shelf(l.node, given.address, {token: thing})}, BASE)
        d.standing("Active")
        d.saves(lambda: d.js("() => downloadBackup(me().address)"))

        def says():
            d.js("() => go('keys')")
            text = " ".join(d.page.locator("[data-row=backup]").inner_text().split())
            d.js("() => go('wallet')")
            return text
        self.assertRegex(says(), r"^Backup file Last one \d{4}-\d\d-\d\d$")
        wl1.send("mint", given.address, COIN)
        d.js("async () => { facts().sought = 0; await lookAssets(); }")
        self.assertEqual(d.js("() => assetsOf(here(), me().address).length"), 1)
        self.assertRegex(says(), r"\d\d$")
        d.press("Add an asset", where=d.page.locator(".tabs"))
        d.fill("Contract", token)
        d.press("Continue", "Add")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        self.assertRegex(says(), r"Last one \d{4}-\d\d-\d\d, with an older list of assets$")
        d.saves(lambda: d.js("() => downloadBackup(me().address)"))
        self.assertRegex(says(), r"\d\d$")
        older = d.files / "older.json"                                                                  # and a file from before says so too, once it has come back
        older.write_text(json.dumps(given.data))
        d.js("() => { restoreWallet(); }")
        d.choose("Backup file")
        d.give("Backup file", older)
        d.press("Restore")
        d.wait("is back")
        d.finish()
        self.assertRegex(says(), r", with an older list of assets$")

    def test_known_tokens_show_by_themselves(self):
        """A token of the page's own list shows as soon as the wallet holds some of it, with the address that the page has for it. A stranger's token of the same name does not, and what somebody
        has taken off the list stays off it."""
        (l, wl1), given = self.shop(), Given(72, (BASE,))
        given.on(l)
        fake = l.deploy("Coin", "wL1", "wL1", 18)
        fake.send("mint", given.address, 1000 * COIN)
        d = self.start(given, {BASE: l.node}, BASE)
        d.standing("Active")
        self.assertEqual([x[0] for x in self.assets(d)], ["ETH Base"])
        wl1.send("mint", given.address, 2 * COIN)
        look = "async () => { facts().sought = 0; await lookAssets(); }"
        d.js(look)
        self.assertEqual([x for x in self.assets(d)][1:], [["wL1 wL1", "2"]])
        self.assertEqual(d.js("() => assetsOf(here(), me().address).map(a => a.address)"), [WL1])
        d.page.locator("[role=tabpanel] .rows button").nth(1).click()
        d.choose("Remove from the list")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        d.js(look)
        self.assertEqual([x[0] for x in self.assets(d)], ["ETH Base"])
        d.press("Add an asset", where=d.page.locator(".tabs"))                                                   # and whoever wants it back adds it
        d.press("wL1", "Continue", "Add")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        self.assertEqual([x[0] for x in self.assets(d)], ["ETH Base", "wL1 Token"])                                # this one does not say its name
        d.js("a => { store.save(x => { x.assets = {}; }); forget(a); }", given.address)
        self.assertEqual(d.js("() => Object.keys(store.data.gone ?? {}).length"), 0)

    def test_activity_from_an_earlier_block(self):
        """The round arrow loads some thousand blocks at a time, which is some hours on a fast network. After a restore somebody needs the months before. So one can name a block, and where the page knows
        in which one the wallet was activated, it stands there already. It asks for as many blocks as the node gives at once, the newest first, and somebody can stop."""
        (l, wl1), given = self.shop(10), Given(73, (BASE,))
        a = given.on(l)
        wl1.send("mint", given.address, 5 * COIN)                                                              # Picky logs nothing, so this leaves no trace
        points = l.deploy("Coin", "Shop points", "PTS", 3)
        points.send("mint", given.address, 5000)
        from lab import keys
        daily = keys.Daily(given.seed, BASE)
        a.submit(l.payer, a.spend_request(daily, [W.token_call(points.address, OTHER, 2000, 3)]))
        opened = next(r for r in l.node.receipts.values() if any(x["topics"][0] == "0x" + keccak256(b"Activated(address,bytes32,bytes32,bytes32[3],bool)").hex() for x in r["logs"]))
        far = Far(l.node)
        d = self.device({BASE: far})
        d.js("id => switchTo(id)", BASE)
        d.page.locator("#restore").click()
        d.accept()
        d.choose("From the network")
        d.fill("Address", given.address)
        d.sheet.locator("summary", has_text="I know the transaction").click()
        d.fill("Transaction that activated it", opened["transactionHash"])
        d.press("Look up")
        self.assertIn("The well-known tokens come back by themselves", " ".join(d.wait("is back").split()))
        d.finish()
        d.page.locator("[data-tab=activity]").click()
        pane = d.page.locator("[role=tabpanel]")
        self.assertIn("What happened before this device knew the wallet is only on the network.", pane.inner_text())
        d.press("Load from the network", where=d.page.locator(".tabs"))
        pane.get_by_text("Older ones are not loaded.").wait_for()
        self.assertEqual(pane.locator("details").count(), 0)                                                    # nothing in the last 5,000 blocks
        d.press("Load from an earlier block", where=pane)
        d.wait("Your wallet was activated in this block.")
        block = int(opened["blockNumber"], 16) + Far.BEFORE
        self.assertEqual(d.sheet.get_by_label("From block").input_value(), str(block))
        for wrong in ("", "x", str(Far.BEFORE + far.last + Far.AFTER + 1)):
            d.fill("From block", wrong)
            d.press("Load")
            d.wait("Enter the number of a block, at most")
        d.fill("From block", str(block))
        far.asked.clear()
        d.press("Load")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        d.still()
        self.assertEqual(pane.locator("details summary b").all_inner_texts(), ["Sent", "Received"])
        self.assertIn(f"Blocks {block:,} to ", pane.inner_text())
        sizes = [b - a + 1 for a, b in far.asked]
        self.assertLessEqual(len(far.asked), 4 * (Far.AFTER // 5_000 + 12))                                     # four kinds of question for each piece
        self.assertEqual((max(s for s in sizes if s <= Far.MOST), min(a for a, _ in far.asked)), (10_000, block))
        self.assertLess(sum(s > Far.MOST for s in sizes), 9)                                                    # it learns what the node takes, and does not try again and again
        pane.locator("details").nth(1).locator("summary").click()
        self.assertIn("Not in your list. Anybody can copy a name. Look at it", " ".join(pane.locator("details").nth(1).inner_text().split()))
        d.press("Look at it", where=pane)
        self.assertIn("Shop points", d.wait("Compare the contract with a source that you trust."))
        d.press("Add")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        self.assertEqual([x[0] for x in self.assets(d)], ["ETH Base", "wL1 wL1", "PTS Shop points"])

        # Somebody stops. What is there stays, and the list says how far it goes.
        d.js("() => { const f = facts(); f.scanned = null; f.events = null; }")
        d.page.locator("[data-tab=activity]").click()
        slow = "() => { const real = rpc; let n = 0; window.stopAt = 0; rpc = async (net, m, ...p) => { if (m === 'eth_getLogs') await wait(150); return real(net, m, ...p); }; }"
        d.js(slow)
        d.press("Load from an earlier block", where=pane)
        d.wait("Your wallet was activated in this block.")
        d.press("Load")
        d.wait("events found.")
        d.press("Stop here")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        d.still()
        scanned = d.js("() => facts().scanned")
        self.assertGreater(scanned["from"], block)
        self.assertEqual(scanned["to"], Far.BEFORE + far.last + Far.AFTER)
        self.assertIn(f"Blocks {scanned['from']:,} to {scanned['to']:,}", pane.inner_text())
        self.assertEqual(d.errors, [])

    def test_nodes_that_forget(self):
        """The public nodes of some networks have no old logs and no old states. Then the page asks the others in its list for what is old, and for nothing else. Where none of them helps, it names an explorer."""
        some, usdc = lab(), next(t[1] for t in ROWS[BASE]["swap"]["tokens"] if t[0] == "USDC")
        l, _ = self.shop(0, 0, codes={usdc: some.chain.code(some.deploy("Coin", "USD Coin", "USDC", 6).address)})
        given, other = Given(75, (BASE,)), Given(76, (BASE,))
        a, _ = given.on(l), other.on(l)
        r = a.reset_request(backups=[a.backups[0], backup(9).public, a.backups[2]])
        for n in (1, 3, 9):
            A.sign_with_backup(r, backup(n))
        a.submit(l.payer, r)
        points = l.deploy("Coin", "Shop points", "PTS", 3)
        points.send("mint", given.address, 5000)
        Helper(l, usdc, Interface(HELPERS["Coin"]["abi"])).send("mint", given.address, 7 * 10 ** 6)
        opened = {given.address: None, other.address: None}
        for receipt in l.node.receipts.values():
            for x in receipt["logs"]:
                if x["topics"][0] == "0x" + keccak256(b"Activated(address,bytes32,bytes32,bytes32[3],bool)").hex() and checksum("0x" + x["topics"][1][-40:]) in opened:
                    opened[checksum("0x" + x["topics"][1][-40:])] = receipt["transactionHash"]
        past = "() => { D.networks.find(n => n.id === 8453).past = ['https://no.example', 'https://old.example']; switchTo(8453); }"

        def back(nodes, who, tx=None):
            """Restore, From the network, on a new device."""
            d = self.device(nodes)
            d.js(past)
            d.page.locator("#restore").click()
            d.accept()
            d.choose("From the network")
            d.fill("Address", who.address)
            if tx:
                d.sheet.locator("summary", has_text="I know the transaction").click()
                d.fill("Transaction that activated it", tx)
            d.press("Look up")
            return d
        changed = [hx(b) for b in (backup(1).public, backup(9).public, backup(3).public)]
        # A node without logs, as the one of BNB Smart Chain, and behind it one that does not answer and one that remembers.
        first, old = Far(l.node, mute=True, forgets=True), Far(l.node, most=500)
        d = back({BASE: first, "https://old.example": old}, given)
        d.wait("is back")
        d.finish()
        self.assertEqual(d.js("() => me().data.live[8453].backups"), changed)
        self.assertLess(len(old.calls), 100)
        self.assertLessEqual(set(old.calls), {"eth_chainId", "eth_getCode", "eth_call", "eth_getLogs"})
        d.page.locator("[data-tab=activity]").click()
        pane = d.page.locator("[role=tabpanel]")
        d.press("Load from an earlier block", where=pane)
        d.wait("Your wallet was activated in this block.")
        d.press("Load")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        d.still()
        self.assertEqual(sorted(pane.locator("details summary b").all_inner_texts()), ["New keys", "Received", "Received"])
        self.assertIn(f"Blocks {Far.BEFORE + int(l.node.eth_getTransactionReceipt(opened[given.address])['blockNumber'], 16):,} to ", pane.inner_text())
        self.assertNotIn("Only tokens that this wallet knows", pane.inner_text())
        self.assertEqual(d.errors, [])

        # A node that tells only about contracts with a name. The list says that it is about the tokens of this wallet.
        d = back({BASE: Far(l.node, named=True, forgets=True)}, given)
        d.wait("is back")
        d.finish()
        self.assertEqual(d.js("() => me().data.live[8453].backups"), changed)
        d.page.locator("[data-tab=activity]").click()
        pane = d.page.locator("[role=tabpanel]")
        d.press("Load from an earlier block", where=pane)
        d.wait("Your wallet was activated in this block.")
        d.press("Load")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        pane.get_by_text("Only tokens that this wallet knows, as the node tells no more.").wait_for()
        self.assertEqual(sorted(pane.locator("details summary b").all_inner_texts()), ["New keys", "Received"])

        # Nobody remembers. An explorer knows the transaction, and with it the wallet comes back, unless its backup keys were changed.
        d = back({BASE: first}, other)
        d.wait("No node shows the transaction that activated the wallet on Base.")
        link = d.sheet.get_by_role("link", name="Open the explorer")
        self.assertEqual((link.get_attribute("href"), link.is_visible()), (f"https://basescan.org/address/{other.address}", True))
        d.fill("Transaction that activated it", opened[other.address])
        d.press("Look up")
        d.wait("is back")
        d.finish()
        d.page.locator("[data-tab=activity]").click()
        d.press("Load from the network", where=d.page.locator(".tabs"))
        d.page.get_by_text("and before. What is loaded stays. A node of your own may have them: More, Network settings.").wait_for()
        d = back({BASE: first}, given, opened[given.address])
        d.wait("mainnet.base.org does not show the account's backup keys. Try another node: More, Network settings.")

        # With a node of one's own nobody else is asked, whatever it says.
        old.calls.clear()
        d = self.device({"https://node.example/base": first, "https://old.example": old})
        d.js(past)
        d.page.locator("#more").click()
        d.choose("Network settings")
        d.wait("For old blocks the wallet also asks no.example and old.example. With a node of your own it asks nobody else.")
        d.fill("Node (RPC URL)", "https://node.example/base")
        d.press("Save")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        d.page.locator("#restore").click()
        d.accept()
        d.choose("From the network")
        d.fill("Address", given.address)
        d.press("Look up")
        d.wait("No node shows the transaction that activated the wallet on Base.")
        self.assertEqual(old.calls, [])
        d.fill("Address", OTHER)
        d.press("Look up")
        d.wait(f"Nobody has activated {OTHER} on Base, as far as this node knows.")
        link = d.sheet.get_by_role("link", name="Open the explorer")
        self.assertEqual((link.is_visible(), link.get_attribute("href")), (True, f"https://basescan.org/address/{OTHER}"))
        d.sheet.get_by_label("A network where the wallet is active").select_option("29")          # its explorer does not say which transaction created an address
        self.assertFalse(link.is_visible())

    # --------------------------------------------------------------------- what the service fee is here

    def test_every_network_says_its_fee(self):
        """The bottom of the page says what the service fee is meant to be. What is in force, an installation says itself, and a new one has none until its creator names who gets one. So the page shows that too, and
        an announced change with the address of its token, who gets it and when it starts."""
        l, wl1 = self.shop(0, 0)
        usd = l.deploy("Coin", "US Dollar", "USD", 6)
        given = Given(74, (BASE, 29))
        given.on(l)
        g = lab()
        given.on(g)
        d = self.start(given, {BASE: l.node, 29: g.node}, BASE)
        d.standing("Active")
        foot = lambda: (d.still(), d.page.locator("footer .fees").all_inner_texts())[1]
        meant = "Service fee: none on GenesisL1. On every other network, 0.1% of the amount or 1 wL1 per transaction."
        why = "The PQ0X protocol uses wL1 coins across EVM networks to lower service fees."
        self.assertEqual(d.page.locator("footer .fees a").get_attribute("href"), "https://www.coingecko.com/en/coins/genesisl1")
        self.assertEqual(foot(), [meant, "In force on Base: none.", why])
        announce = lambda rate, price, token: set_fee(l, SHOP, rate, token, price)
        announce(10, COIN, WL1)
        l.later(DAY + 5)
        d.js("async () => { await look(); }")
        self.assertEqual(foot(), [meant, "In force on Base: 0.1% or 1 wL1.", why])
        announce(20, 2 * 10 ** 6, usd.address)
        d.js("async () => { await look(); }")
        when = d.js("() => timeOf(facts().fee.start * 1000)")
        self.assertEqual(foot(), [meant, f"In force on Base: 0.1% or 1 wL1, from {when} 0.2% or 2 USD. The fee token changes then, from {WL1} to {usd.address}.", why])
        rows = [["Until then", WL1], ["From then on", usd.address], ["Service fee", "0.1% or 1 wL1"], ["Fee goes to", SHOP], [f"From {when}", "0.2% or 2 USD"], ["It goes to", SHOP]]
        shown = lambda: [[r.locator("dt").inner_text(), r.locator("dd").inner_text().replace("\n", "")] for r in d.sheet.locator(".facts > div").all()]
        d.page.locator("#standing").click()
        d.wait("Security level")
        self.assertEqual([r for r in shown() if r in rows], rows)
        note = lambda: " ".join(d.sheet.locator(".note", has_text="The fee token changes.").inner_text().split())
        said = lambda same, new: f"The fee token changes. From {when} a price is paid in another contract{same}. Compare it with the one that was announced for PQ0X. Until then {WL1[:21]} {WL1[21:]} From then on {new[:21]} {new[21:]}"
        self.assertEqual(note(), said("", usd.address))
        d.press("Close")
        d.js("() => { aboutNetwork(here()); }")
        d.wait("Chain ID")
        self.assertEqual([r for r in shown() if r in rows], rows)
        self.assertEqual(note(), said("", usd.address))
        d.press("Close")
        twin = l.deploy("Coin", "Wrapped L1", "wL1", 18)                                         # another contract with the same name, for the same price. Only its address tells them apart
        announce(10, COIN, twin.address)
        d.js("async () => { await look(); }")
        when = d.js("() => timeOf(facts().fee.start * 1000)")
        self.assertEqual(foot(), [meant, f"In force on Base: 0.1% or 1 wL1, from {when} 0.1% or 1 wL1. The fee token changes then, from {WL1} to {twin.address}.", why])
        d.page.locator("#standing").click()
        d.wait("Security level")
        self.assertEqual(note(), said(", which has the same name", twin.address))
        d.press("Close")
        d.js("() => go('fees')")
        self.assertIn(f"The fee token changes. From {when} a price is paid in another contract, which has the same name.", " ".join(d.page.locator(".bill").inner_text().split()))
        d.page.set_viewport_size({"width": 320, "height": 700})
        d.still()
        self.assertEqual(d.js("() => document.documentElement.scrollWidth"), 320)                # whole addresses fit on the smallest screens too
        d.page.set_viewport_size({"width": 1280, "height": 720})
        d.js("() => go('wallet')")
        d.js("() => switchTo(29)")
        d.standing("Active")
        self.assertEqual(foot(), [meant, "", why])
        d.page.locator("#standing").click()
        d.wait("Security level")
        self.assertIn(["Service fee", "None, for good"], shown())

    # -------------------------------------------------------------------------- what a payment has cost

    def test_a_cost_that_is_not_complete(self):
        """A rollup of the OP kind takes a fee for data, and its receipts say how much. Some nodes leave that out. Then the page and the program say that the amount is not all of it."""
        (l, _), given = self.shop(), Given(75, (BASE,))
        given.on(l)
        d = self.start(given, {BASE: l.node}, BASE)
        d.standing("Active")
        self.unlocked(d)
        lacks = "without the fee for data, which the node does not name"
        for more, words in (({}, lacks), ({"l1Fee": "0x0"}, None), ({"l1Fee": hex(10 ** 14), "operatorFeeScalar": "0x2", "operatorFeeConstant": hex(10 ** 12)}, "0.0001 of it for data")):
            with self.subTest(str(more)):
                l.node.more = more
                self.form(d, "0.01")
                d.page.locator("#review").click()
                self.review(d)
                d.press("Send")
                shown = " ".join(d.wait("Sent on Base").split())
                d.finish()
                r = l.node.eth_getTransactionReceipt("0x" + l.node.sent[-1].hex().removeprefix("0x"))
                gas, price = int(r["gasUsed"], 16), int(r["effectiveGasPrice"], 16)
                data, operator = int(more.get("l1Fee", "0x0"), 16), gas * 200 + 10 ** 12 if "operatorFeeScalar" in more else 0
                self.assertEqual(C.cost(r, {"dataFee": "l1Fee"}), (gas * price + data + operator, data, operator, not more))
                self.assertEqual(C.cost(r, {"dataFee": True})[3], False)                                    # on a rollup that counts it as gas nothing is missing
                self.assertEqual(lacks in shown, not more)
                self.assertIn(f"{C.coins(gas * price + data + operator)} ETH", shown)
                if words:
                    self.assertIn(words, shown)
                if operator:
                    self.assertIn(f"{C.coins(operator)} of it for the operator", shown)
                line = next(x for x in self.exported(d)[1] if x["network fee"])
                self.assertEqual(line["network fee lacks"], "" if more else "the fee for data, which the node does not name")
                self.assertEqual(bool(line["of it for the operator"]), bool(operator))
                d.js("() => go('wallet')")

    # ------------------------------------------------------------------------------- words for permissions

    def test_every_kind_of_permission_has_words(self):
        """The same in the page and in the program. An entry of the activity that begins with Let is called Permission there."""
        token, who, nine = checksum("0x" + "ab" * 20), checksum("0x" + "cd" * 20), checksum("0x" + "99" * 20)
        call = lambda signature, types, *values: {**W.call(token, 0, keccak256(signature.encode())[:4] + encode(types, values)), "value": "0", "minGas": 50_000}
        every = "EVERY unit you own or will ever own"
        cases = [(call("increaseAllowance(address,uint256)", ["address", "uint256"], who, 1500), [f"Let {who} take 1,500 base units more of token {token} than before"]),
                 (call("increaseApproval(address,uint256)", ["address", "uint256"], who, 7), [f"Let {who} take 7 base units more of token {token} than before"]),
                 (call("approveAndCall(address,uint256)", ["address", "uint256"], who, 5), [f"Let {who} take 5 base units of token {token}, and call it"]),
                 (call("approveAndCall(address,uint256,bytes)", ["address", "uint256", "bytes"], who, (1 << 256) - 1, bytes(1200)), [f"Let {who} take {every} of token {token}, and call it with 1,200 bytes of data"]),
                 (call("approve(address)", ["address"], who), [f"Let {who} take {every} of token {token}"]),
                 (call("authorizeOperator(address)", ["address"], who), [f"Let {who} take {every} of token {token}"]),
                 (call("setOperator(address,bool)", ["address", "bool"], who, True), [f"Let {who} move EVERYTHING that you have at {token}"]),
                 (call("setOperator(address,bool)", ["address", "bool"], who, False), [f"Stop letting {who} move EVERYTHING that you have at {token}"]),
                 (call("allow(address,bool)", ["address", "bool"], who, True), [f"Let {who} move EVERYTHING that you have at {token}"]),
                 (call("setAuthorization(address,bool)", ["address", "bool"], who, True), [f"Let {who} move EVERYTHING that you have at {token}"]),
                 (call("setRelayerApproval(address,address,bool)", ["address", "address", "bool"], nine, who, True), [f"Let {who} move EVERYTHING that {nine} has at {token}"]),
                 (call("approveDelegation(address,uint256)", ["address", "uint256"], who, 2500), [f"Let {who} borrow 2,500 base units in your name through {token}"]),
                 (call("approveDelegation(address,uint256)", ["address", "uint256"], who, (1 << 256) - 1), [f"Let {who} borrow ANY amount in your name through {token}"]),
                 (call("temporaryApprove(address,uint256)", ["address", "uint256"], who, 40), [f"Let {who} take 40 base units of token {token} until this payment ends"]),
                 (call("approve(address,uint256,uint256)", ["address", "uint256", "uint256"], who, 12, 3000), [f"Let {who} take 3,000 base units of item number 12 of {token}"]),
                 (call("approve(address,address,uint160,uint48)", ["address", "address", "uint160", "uint48"], nine, who, (1 << 160) - 1, (1 << 48) - 1), [f"Let {who} take {every} of token {nine} through {token}", "That has no end"]),
                 (call("approve(address,address,uint160,uint48)", ["address", "address", "uint160", "uint48"], nine, who, 88, 1_800_000_000), [f"Let {who} take 88 base units of token {nine} through {token}", f"That ends on {A.date(1_800_000_000)}"]),
                 (call("approve(address,address,uint160,uint48)", ["address", "address", "uint160", "uint48"], nine, who, 88, 0), [f"Let {who} take 88 base units of token {nine} through {token}", "That ends with the same block"])]
        long = call("approve(address)", ["address"], who)
        long["data"] += "00"
        cases.append((long, [f"Call {token}", f"function 0xdaea85c5, 37 bytes of data, keccak256 0x{keccak256(bytes.fromhex(long['data'][2:])).hex()}"]))          # one byte more than it has parts is no approval that anybody can read
        r = {"kind": "spend", "chain": BASE, "account": who, "backups": ["0x" + "11" * 32, "0x" + "22" * 32, "0x" + "33" * 32], "deadline": 1_900_000_000, "epoch": 1, "nonce": 0,
             "terms": {"submitter": A.ZERO, "maxGasPrice": "0", "maxRefund": "0", "feeRate": 0, "feeToken": A.ZERO, "feePrice": "0"}}
        d = self.device({})
        for c, words in cases:
            with self.subTest(words[0]):
                said = A.describe({**r, "calls": [c]})
                at = said.index(f"1. {words[0]}")
                self.assertEqual([x.strip() for x in said[at + 1:at + len(words)]], words[1:])
                self.assertEqual(d.js("t => asText(describe(JSON.parse(t)))", json.dumps({**r, "calls": [c]})), said)

    def test_a_permission_for_everything_is_refused_with_a_reason(self):
        """On the Contracts page somebody can call anything. At a token a permission for everything does not work, and the page says why before anybody signs."""
        (l, _), given = self.shop(), Given(76, (BASE,))
        given.on(l)
        eager = l.deploy("Eager", 18)
        eager.send("mint", given.address, 10 ** 6)
        d = self.start(given, {BASE: l.node}, BASE)
        d.standing("Active")
        self.unlocked(d)
        why = d.js("""async ([t, s]) => { const acc = accountOn(me(), here()), out = []; for (const [f, ...more] of [["approve(address)"], ["authorizeOperator(address)"], ["setOperator(address,bool)", true], ["setApprovalForAll(address,bool)", true], ["setOperator(address,bool)", false]])
            out.push(await acc.payment([call(t, 0n, callData(f, s, ...more))]).then(() => "fine", e => e.message)); return out; }""", [eager.address, OTHER])
        reason = "This would fail, so nothing was signed. It would let somebody take all of a token, now and later. PQ0X allows an approval of what the wallet holds at most, so choose an amount."
        self.assertEqual(why, [reason] * 4 + ["fine"])

    # --------------------------------------------------------------------------------------- the rest

    def test_a_network_where_nfts_get_stuck(self):
        """Collections on some networks let only ordinary accounts and the wallets on a list hold items. An address without code counts as an ordinary account, so an item could come in before the activation and
        never leave. The list of networks can say so about a network (`nfts`), and the page shows it wherever somebody shows the address there. No network of this release needs it, so the test gives it to one."""
        l, given = lab(BASE), Given(77, (BASE,))
        given.on(l)
        d = self.start(given, {BASE: l.node}, BASE)
        d.standing("Active")
        self.assertEqual(d.js("() => D.networks.filter(n => n.nfts).length"), 0)
        about = "() => { const n = D.networks.find(n => n.id === 8453); factsOf(n, subject()).time = Date.now(); aboutNetwork(n); }"
        for says in ("", "Receive no NFTs here."):
            d.js("words => { D.networks.find(n => n.id === 8453).nfts = words || undefined; }", says)
            d.js(about)
            d.wait("Chain ID")
            self.assertEqual("Receive no NFTs here." in d.sheet.inner_text(), bool(says))
            d.press("Close")
            d.press("Receive", where=d.page.locator(".acts"))
            d.wait("Copy")
            self.assertEqual("Receive no NFTs here." in d.sheet.inner_text(), bool(says))
            d.press("Close")


if __name__ == "__main__":
    unittest.main()
