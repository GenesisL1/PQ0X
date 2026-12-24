# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The page Stats: how many wallets there are on each network, and what they hold together. The website has it as stats.html, and the wallet under More. Needs the same browser as test_page.py."""
import csv
import hashlib
import json
import pathlib
import re
import shutil
import tempfile
import unittest

import test_page as T
import test_site as S
from lab import A, C, COIN, CREATOR, HOME, W, Node, backup, checksum, keccak256, lab, to_bytes
from test_page import setUpModule, tearDownModule  # noqa: F401, the browser of that module

BASE, TOPIC = 8453, "0x" + keccak256(b"Activated(address,bytes32,bytes32,bytes32[3],bool)").hex()
LOOK = to_bytes(json.loads((T.ROOT / "build" / "Look.json").read_text())["bytecode"])
ROWS = {r["id"]: r for r in json.loads((T.ROOT / "page" / "networks.json").read_text(encoding="utf-8")) if "stop" not in r}
PRICES, UNKNOWN = {"genesisl1": .14, "ethereum": 1500, "usd-coin": 1}, 2 ** 256 - 1
someone = lambda n: checksum("0x" + hashlib.sha256(b"wallet %d" % n).hexdigest()[:40])


def freeze(l, account):
    r = account.freeze_request()
    A.sign_with_backup(r, backup(1))
    account.submit(l.payer, r)


class Far:
    """A long chain as a node shows it, without an EVM. `wallets` are {address: (block, coins, {token: amount})}, and instead of one amount of coins there can be {block: amount from then on}. `past` says what the node answers about old blocks: True for the truth, False for an error,
    "now" for the state of today whatever the block, and "zero" for nothing at all. It gives the logs of `most` blocks at once, and `keeps` them for so many blocks. `mute` are questions that it does not
    know. Public nodes do every one of these things. `dumb` are tokens that do not answer, `runs` says how many blocks come with every question for balances, and `late` how many of these questions go to a machine
    that has not seen the newest blocks yet."""

    def __init__(self, chain, top, wallets=None, past=True, most=10_000, mute=(), pace=2, there=True, keeps=None, dumb=(), runs=0, late=0):
        self.chain, self.top, self.wallets, self.past, self.most, self.mute, self.pace, self.there, self.keeps, self.asked = chain, top, wallets or {}, past, most, mute, pace, there, keeps, []
        self.dumb, self.runs, self.late, self.blocks = dumb, runs, late, []

    def __call__(self, method, params):
        self.asked.append(method)
        if method in self.mute or not hasattr(self, method):
            return {"error": {"code": -32601, "message": f"{method} is not available"}}
        try:
            return {"result": getattr(self, method)(*params)}
        except C.RpcError as e:
            return {"error": e.error}

    def eth_chainId(self):
        return hex(self.chain)

    def eth_blockNumber(self):
        return hex(self.top)

    def eth_getBlockByNumber(self, n, _):
        n = self.top if n == "latest" else int(n, 16)
        return {"number": hex(n), "timestamp": hex(1_800_000_000 - int((self.top - n) * self.pace))}

    def eth_getTransactionCount(self, a, block):
        n = self.top if block == "latest" or self.past == "now" else int(block, 16)
        if n < self.top - 128 and not self.past:
            raise C.RpcError({"code": -32000, "message": "missing trie node"})
        if n < self.top - 128 and self.past == "zero":
            return "0x0"
        return hex(2 + sum(b <= n for b, *_ in self.wallets.values()) if self.there and a == self.kernel else 0)

    kernel = HOME.kernel

    def eth_getLogs(self, want):
        first, last = int(want["fromBlock"], 16), int(want["toBlock"], 16)
        assert (want["address"], want["topics"]) == (self.kernel, [TOPIC]) and first <= last <= self.top, want
        if last - first >= self.most:
            raise C.RpcError({"code": -32005, "message": f"this node gives {self.most} blocks at once"})
        if self.keeps is not None and first < self.top - self.keeps:
            raise C.RpcError({"code": -32602, "message": "Archive requests require a personal token"})
        return [{"address": self.kernel, "topics": [TOPIC, "0x" + a[2:].lower().rjust(64, "0"), "0x" + "11" * 32], "data": "0x", "blockNumber": hex(b), "transactionHash": "0x" + "22" * 32, "logIndex": "0x0"}
                for a, (b, *_) in self.wallets.items() if first <= b <= last]

    def eth_call(self, tx, block="latest"):
        if not tx.get("data", "").startswith("0x" + LOOK.hex()):
            raise C.RpcError({"code": 3, "message": "execution reverted"})
        at = self.top if block == "latest" else int(block, 16)
        self.blocks.append(block)
        if self.late and at > self.top - 5:
            self.late -= 1
            raise C.RpcError({"code": -32000, "message": "header not found"})
        assert self.top - 128 <= at <= self.top, block
        self.top += self.runs
        words = [to_bytes(tx["data"])[len(LOOK):][i:i + 32] for i in range(0, 1 << 16, 32)]
        n, out = int.from_bytes(words[0], "big"), []
        accounts, tokens = words[1:n + 1], [w for w in words[n + 1:] if w]
        for w in accounts:
            since, coins, held = self.wallets[checksum("0x" + w[12:].hex())]
            coins = coins[max(b for b in coins if b <= at)] if isinstance(coins, dict) else coins
            out += [coins, 0, 0, 1, 0] if since <= at else [0] * 5                                # nobody is there before the block in which it came
            out += [UNKNOWN if checksum("0x" + t[12:].hex()) in self.dumb else held.get(checksum("0x" + t[12:].hex()), 0) if since <= at else 0 for t in tokens]
        if len(out) > 768:
            raise C.RpcError({"code": -32000, "message": "max code size exceeded"})               # the question counts as a new contract, see test_many_wallets_with_one_question
        return "0x" + b"".join(x.to_bytes(32, "big") for x in out).hex()


class Count(unittest.TestCase):
    """What the page relies on, on a chain with the real contracts."""

    def test_a_network_counts_the_wallets(self):
        """Every contract has a counter of what it has created. PQ0X's is 2 after its installation, for itself and its checker, and only a new wallet moves it."""
        node = Node(29)
        chain = C.Chain(request=node)
        payer = C.Payer(node.rich.to_bytes())
        count = lambda: int(node.eth_getTransactionCount(HOME.kernel, "latest"), 16)
        self.assertEqual(count(), 0)
        C.send(chain, payer, HOME.kernel, value=COIN, gas=100_000)                               # coins at its address are no installation
        self.assertEqual(count(), 0)
        C.send(chain, payer, CREATOR.address, value=COIN, gas=100_000)
        HOME.create_deployer(chain, CREATOR)
        HOME.install(chain, payer)
        self.assertEqual(count(), 2)
        for n in range(3):
            i = A.Identity([backup(k).public for k in (1, 2, 3)], {29: (keccak256(b"daily %d" % n), n == 1)})
            W.Account(chain, i).open(payer)
            self.assertEqual(count(), 3 + n)
        again = W.Account(chain, i).open_data()
        for data in (again, again[:300] + bytes([again[300] ^ 1]) + again[301:]):                # a wallet that is there already, and one whose keys do not fit
            with self.assertRaises(C.RpcError):
                chain.rpc("eth_call", {"from": payer.address, "to": HOME.kernel, "data": "0x" + data.hex()}, "latest")
            with self.assertRaises(C.RpcError):
                C.send(chain, payer, HOME.kernel, data, gas=3_000_000)
            self.assertEqual(count(), 5)

    def test_many_wallets_with_one_question(self):
        """The small program in page/stats/look.yul gives what single questions give, also where a token or an address does not answer."""
        l = lab()
        (one, _), (two, key), (three, _) = l.account(tag=b"stats 1"), l.account(True, fund=2, tag=b"stats 2"), l.account(fund=0, tag=b"stats 3")
        l.pay(someone(1), 7)                                                                     # an address that was never activated
        freeze(l, two)
        r = one.spend_request(l.account(tag=b"stats 1")[1], [W.call(someone(2), 5)])
        one.submit(l.payer, r)
        good, mute, short, reverts, slow = l.deploy("Token", 0), l.deploy("Mute", 2, 0), l.deploy("Mute", 3, 0), l.deploy("Mute", 1, 0), l.deploy("Slow", 30_000, False)
        good.send("mint", one.address, 1234)
        good.send("mint", three.address, (1 << 200) + 5)
        slow.send("mint", two.address, 77)
        accounts, tokens = [one.address, two.address, three.address, someone(1), someone(3)], [good.address, mute.address, someone(4), short.address, slow.address, reverts.address]

        def word(a):
            return bytes(12) + to_bytes(a)
        raw = l.chain.rpc("eth_call", {"data": "0x" + (LOOK + len(accounts).to_bytes(32, "big") + b"".join(map(word, accounts + tokens))).hex()}, "latest")
        got = [int.from_bytes(to_bytes(raw)[i:i + 32], "big") for i in range(0, len(to_bytes(raw)), 32)]
        self.assertEqual(len(got), len(accounts) * (5 + len(tokens)))
        held = {(one.address, 0): 1234, (three.address, 0): (1 << 200) + 5, (two.address, 4): 77, **{(a, t): UNKNOWN for a in accounts for t in (1, 2, 3, 5)}}       # nothing is not the same as no answer
        for n, a in enumerate(accounts):
            status = A.PQ0X.result("status", l.chain.call(a, A.PQ0X.call("status")))[:4] if n < 3 else (0, 0, 0, 0)
            self.assertEqual(got[n * 11:n * 11 + 11], [l.balance(a), *map(int, status), *(held.get((a, t), 0) for t in range(6))], a)
        self.assertEqual([got[n * 11 + 1:n * 11 + 5] for n in range(3)], [[0, 0, 1, 1], [1, 1, 1, 0], [0, 0, 1, 0]])
        full = [someone(100 + n) for n in range(153)]                                            # the largest answer that a network gives has 24,576 bytes
        ask = lambda list_: l.chain.rpc("eth_call", {"data": "0x" + (LOOK + len(list_).to_bytes(32, "big") + b"".join(map(word, list_))).hex()}, "latest")
        self.assertEqual(len(to_bytes(ask(full))), 153 * 160)
        with self.assertRaises(C.RpcError):
            ask([*full, someone(99)])
        for few in (accounts[:1], accounts[3:]):                                                 # without a token, and without a wallet
            raw = l.chain.rpc("eth_call", {"data": "0x" + (LOOK + len(few).to_bytes(32, "big") + b"".join(map(word, few))).hex()}, "latest")
            self.assertEqual(int(raw[:66], 16), l.balance(few[0]))
        self.assertEqual(l.chain.rpc("eth_call", {"data": "0x" + (LOOK + bytes(32)).hex()}, "latest"), "0x")


class Search(T.Case):
    """The page finds every wallet, on nodes of every kind, without reading a whole chain."""

    def seek(self, d, node, more=300, start=None, others=None):
        """`start` is a list of wallets that is there, and the first block after it. `others` are more nodes, by their addresses."""
        d.nodes = {node.chain: node, **(others or {})}
        for n in d.nodes.values():
            n.asked.clear()
        found, left, why = d.js("""async ([id, at, more, start]) => { tallies.clear(); const net = netOf(id), t = tallyOf(net, at); if (start) afterList(t, new Map(start[0]), start[1]);
            await tally(net, at, t, {more}); return [[...t.found].sort(), t.todo.length, t.why]; }""", [node.chain, HOME.kernel, more, start])
        return dict(found), left, why, len(node.asked)

    def test_every_kind_of_node(self):
        d, top = self.device(), 60_000_000
        at = [59_999_999, 59_999_990, 59_987_654, 59_400_000, 59_399_999, 58_900_001, 58_900_001]
        wallets = {someone(n): (b, COIN, {}) for n, b in enumerate(at)}
        blocks = {a: b for a, (b, *_) in wallets.items()}
        for past, most, pace, less in ((True, 50_000, 2, 120), (True, 10_000, 2, 170), (True, 100, .4, 240), (False, 50_000, 2, 90), ("now", 50_000, 2, 90), ("zero", 50_000, 2, 110)):
            with self.subTest(past=past, most=most):
                found, left, why, asked = self.seek(d, Far(BASE, top, wallets, past, most, pace=pace))
                self.assertEqual((found, left, why), (blocks, 0, None))
                self.assertLess(asked, less)
        found, _, _, asked = self.seek(d, Far(BASE, top, {a: w for a, w in list(wallets.items())[:1]}, most=100, pace=.4))       # one wallet of the last day on a fast network
        self.assertEqual((len(found), asked < 45), (1, True))
        found, _, _, asked = self.seek(d, Far(BASE, 900, {someone(1): (1, 0, {}), someone(2): (899, 0, {})}))                       # a young network, looked at as a whole
        self.assertEqual((len(found), asked < 8), (2, True))

    def test_it_stops_and_goes_on(self):
        """A node with small pieces and without a memory needs many questions. The page says how far it is, and goes on where it has stopped."""
        d, wallets = self.device(), {someone(n): (b, COIN, {}) for n, b in enumerate((59_999_000, 59_990_000, 59_300_000))}
        node = Far(BASE, 60_000_000, wallets, False, 1000)
        found, left, why, asked = self.seek(d, node, more=60)
        self.assertEqual((len(found), left, why), (2, 1, None))
        self.assertLess(asked, 80)
        before, node.asked = asked, []
        found, left = d.js("async ([id, at]) => { const net = netOf(id), t = tallyOf(net, at); await tally(net, at, t, {more: 1500}); return [t.found.size, t.todo.length]; }", [BASE, HOME.kernel])
        self.assertEqual((found, left), (3, 0))
        self.assertLess(len(node.asked), 700)                                                    # the first part was not read again

    def test_later_only_what_is_new(self):
        d, wallets = self.device(), {someone(n): (b, COIN, {}) for n, b in enumerate((59_000_000, 59_500_000))}
        for past in (True, False):
            node = Far(BASE, 60_000_000, dict(wallets), past)
            self.seek(d, node)
            for step in range(3):                                                                # one that came in the last block before, one in the first after, and nothing
                top, node.asked = node.top, []
                node.wallets = {**node.wallets, **({someone(10 + step): (top + step, 5, {})} if step < 2 else {})}
                node.top += 40
                again = d.js("async ([id, at]) => { const net = netOf(id), t = tallyOf(net, at); await tally(net, at, t, {}); return [t.count, t.found.size, t.held.size]; }", [BASE, HOME.kernel])
                self.assertEqual(again, [min(3 + step, 4)] * 3)
                self.assertLess(len(node.asked), 6)

    def test_a_list_to_begin_with(self):
        d, wallets = self.device(), {someone(n): (50_000_000 + 1000 * n, COIN, {}) for n in range(40)}
        node = Far(BASE, 60_000_000, {**wallets, someone(99): (59_000_000, 1, {})}, False)
        start = [[[a, b] for a, (b, *_) in wallets.items()], 50_100_001]
        found, left, why, asked = self.seek(d, node, start=start)
        self.assertEqual((len(found), left, why), (41, 0, None))
        self.assertLess(asked, 130)
        node.wallets = {someone(5): (59_999_000, 1, {})}                                         # a list of something else is worth nothing
        found, _, why, _ = self.seek(d, node, start=start)
        self.assertEqual((found, why), ({someone(5): 59_999_000}, None))

    def test_one_node_after_the_other(self):
        """The nodes of some networks forget what is older than a day or an hour. Then the page asks the others in its list, which remember. It does that only with the node of the list: whoever has entered a
        node of his own asks nobody else."""
        d, top, others = self.device(), 24_000_000, ROWS[1]["past"]
        wallets = {someone(n): (b, COIN, {}) for n, b in enumerate((23_999_990, 23_999_000, 23_950_000, 23_949_999, 23_900_123))}
        blocks = {a: b for a, (b, *_) in wallets.items()}
        newest = {someone(0): 23_999_990, someone(1): 23_999_000}
        short = Far(1, top, wallets, False, 10_000, pace=12, keeps=10_000)
        mute = Far(1, top, wallets, False, mute=("eth_getLogs",), pace=12)
        good, small, forgets = Far(1, top, wallets, True, 10_000, pace=12), Far(1, top, wallets, True, 500, pace=12), Far(1, top, wallets, "zero", 1500, pace=12)
        for first, second, third, want, less in ((short, good, None, blocks, 120), (short, small, None, blocks, 170), (mute, None, small, blocks, 170), (mute, forgets, None, blocks, 150), (short, None, None, newest, 0),
                                                 (short, mute, forgets, blocks, 150)):
            with self.subTest(first=first is mute, second=[good, small, forgets, None].index(second) if second is not mute else "mute", third=third is not None):
                there = {url: n for url, n in zip(others, (second, third)) if n}
                found, left, why, asked = self.seek(d, first, others=there)
                self.assertEqual((found, left, why), (want, 0, None if want is blocks else "No node of Ethereum shows where the other wallets are."))
                self.assertLess(asked, 45)
                self.assertLess(sum(len(n.asked) for n in there.values()), less or 1)
        found, _, why, _ = self.seek(d, short, others={others[0]: good}, more=12)                 # it stops in the middle of the second node, and goes on there
        self.assertEqual((len(found) < 5, why), (True, None))
        n = len(short.asked)
        self.assertEqual(d.js("async ([id, at]) => { const net = netOf(id), t = tallyOf(net, at); await tally(net, at, t, {}); return [t.found.size, t.held.size, t.why]; }", [1, HOME.kernel]), [5, 5, None])
        self.assertLess(len(short.asked) - n, 4)

        d.js("() => store.save(d => { d.nodes = {1: 'https://node.example/eth'}; })")
        good.asked.clear()
        found, _, why, _ = self.seek(d, Far(1, 5, there=False), others={"https://node.example/eth": short, others[0]: good})
        self.assertEqual((found, why, good.asked), (newest, "No node of Ethereum shows where the other wallets are.", []))


class View(T.Case):
    def rows(self, page):
        """[network, wallets, everything about its funds] as they stand there."""
        return [[" ".join(x.split()) for x in row.locator("th, td").all_inner_texts()] for row in page.locator(".tally tbody tr").all()]

    def tiles(self, page):
        return [" ".join(x.split()) for x in page.locator(".tiles > div").all_inner_texts()]

    def ready(self, page):
        page.wait_for_function("() => document.querySelector('[aria-label=\"Ask the networks again\"]')?.disabled === false && ![...document.querySelectorAll('.tally td')].some(x => /Asking|Reading/.test(x.textContent))")
        page.wait_for_timeout(120)                                                               # it draws with the next picture of the screen

    def prices(self, context, seen, now=PRICES):
        """CoinGecko, with the prices that are in `now` at that moment. Without any it says that it is busy."""
        def answer(route):
            seen.append(route.request.url)
            body = {k: {"usd": v, "last_updated_at": 1_766_400_000 + 60 * n} for n, (k, v) in enumerate(now.items())}
            route.fulfill(status=200 if body else 429, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(body or {"status": {"error_code": 429}}))
        context.route("https://api.coingecko.com/**", answer)

    def stats(self, nodes, now=PRICES, dollars=True):
        """The page in the wallet, with these nodes and prices and nothing else."""
        d, asked = self.device(nodes), []
        self.prices(d.context, asked, now)
        d.page.locator("#more").click()
        d.choose("Stats")
        self.ready(d.page)
        if dollars:
            d.press("In dollars", where=d.page.locator(".tiles"))
            self.ready(d.page)
            d.still()
        return d, asked

    def again(self, d):
        d.press("Ask the networks again", where=d.page)
        d.page.wait_for_timeout(200)
        self.ready(d.page)
        d.still()

    def sheet_of(self, d, name):
        """What the sheet of a network says, as {name: value}."""
        d.press(name, where=d.page.locator(".tally"))
        d.wait("PQ0X contract")
        got = dict(zip(*[[" ".join(x.split()) for x in d.sheet.locator(what).all_inner_texts()] for what in ("dt", "dd")]))
        d.press("Close")
        return got

    def table(self, d):
        """The CSV file."""
        return list(csv.DictReader(d.saves(lambda: d.press("CSV", where=d.page.locator("#content"))).read_text().splitlines()))

    def test_in_the_wallet(self):
        """Under More, with the single wallets of each network. Nobody needs a wallet of his own for it, and nothing is kept."""
        l = lab(BASE)
        (one, _), (two, _) = l.account(fund=3, tag=b"view 1"), l.account(True, fund=1, tag=b"view 2")
        l.pay(two.address, COIN // 2)
        freeze(l, two)
        d, asked = self.device({BASE: l.node, 29: Far(29, 14_000_000, {someone(1): (13_990_000, 25 * COIN // 10, {})}, False), 10: Far(10, 5000), 1: Far(1, 5000, there=False),
                                137: Far(137, 5000, {someone(2): (77, COIN, {})}, mute=("eth_getLogs",)), 11155111: Far(11155111, 5000, {someone(3): (78, COIN, {})})}), []
        self.prices(d.context, asked)
        d.page.locator("#more").click()
        d.choose("Stats")
        self.ready(d.page)
        count = int(l.node.eth_getTransactionCount(HOME.kernel, "latest"), 16) - 2               # other tests have wallets on this chain too
        table = {name: rest for name, *rest in self.rows(d.page)}
        self.assertEqual(table["GenesisL1"], ["1", "2.5 L1"])
        self.assertEqual(table["OP Mainnet"], ["0", "Nothing yet"])
        self.assertEqual(table["Polygon PoS"], ["1", "Not known found 0 of 1 wallet. Go on"])                # no node of it names the wallet
        self.assertEqual(table["Sepolia Test network"], ["1", "1 SepoliaETH"])
        self.assertEqual((table["Monad"], "Ethereum" in table, table["Base"][0]), (["–", "No answer"], False, str(count)))
        self.assertEqual(self.tiles(d.page), [f"Wallets At least {count + 2} Without 6 networks", "Funds In dollars", "Networks 4 of 11 have PQ0X"])
        words = d.page.locator("#content").inner_text()
        self.assertIn("PQ0X is not on Ethereum yet.", words)
        self.assertRegex(words, r"BNB Smart Chain, .* and Arc gave no answer and are not in the sums\.\s+The page has not found every wallet on Polygon PoS yet, so the funds are not complete\.")
        self.assertEqual(asked, [])                                                              # CoinGecko only after the button

        d.press("Base", where=d.page.locator(".tally"))
        self.assertIn("Security level High", d.wait("With funds"))
        lines = {x["account"]: x for x in json.loads(d.saves(lambda: d.press("JSON")).read_text())}
        self.assertEqual(len(lines), count)
        self.assertEqual([[lines[a.address][k] for k in ("security level", "frozen", "changes of keys", "payments since the last change", "ETH")] for a in (one, two)], [["Standard", False, 0, 0, "3"], ["High", True, 0, 0, "1.5"]])
        self.assertEqual({"USDC", "wL1", "WETH"} & set(lines[one.address]), {"USDC", "wL1", "WETH"})
        self.assertEqual({x["read in block"] for x in lines.values()}, {int(l.node.eth_blockNumber(), 16)})
        head, *body = csv.reader(d.saves(lambda: d.press("CSV")).read_text().splitlines())
        self.assertEqual((head, len(body)), (list(lines[one.address]), count))
        self.assertIn(d.js("n => amount(n)", str(sum(l.balance(a) for a in lines))), d.sheet.inner_text())
        d.press("Close")
        d.press("Polygon PoS", where=d.page.locator(".tally"))
        d.wait("No node of Polygon PoS shows where the other wallets are.")
        d.press("Close")

        d.press("In dollars", where=d.page.locator(".tiles"))
        d.page.locator(".tiles", has_text="$").wait_for()
        self.assertEqual(len(asked), 1)
        self.assertEqual(set(re.search(r"ids=([^&]+)", asked[0])[1].split(",")) & {"genesisl1", "ethereum", "usd-coin", "monad", "aerodrome-finance"}, {"genesisl1", "ethereum", "usd-coin", "monad", "aerodrome-finance"})
        self.assertEqual({name: rest for name, *rest in self.rows(d.page)}["GenesisL1"], ["1", "2.5 L1 $0.35"])
        self.assertEqual(d.js("store.load() ?? [store.data.prices ?? null, Object.keys(store.data.assets).length, Object.keys(store.data.wallets).length]"), [None, 0, 0])

    def test_on_the_website(self):
        """stats.html, as GitHub Pages shows it: totals only, and no wallet of anybody. It asks the nodes of the networks and nobody else."""
        folder = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        site, usdc = folder / "site", ROWS[BASE]["usdc"]
        self.assertEqual(S.make(site, "--creator", HOME.creator).returncode, 0)
        wallets = {someone(n): (40_000_000 + 1000 * n, COIN // 100 * n, {usdc: 10 ** 6 * n} if n % 2 else {}) for n in range(1, 31)}
        nodes = {BASE: Far(BASE, 41_000_000, wallets), 29: Far(29, 14_000_000, {someone(50): (13_999_000, 1200 * COIN, {})}, False), **{c: Far(c, 9000, there=False) for c in ROWS if c not in (BASE, 29)}}
        context, asked, errors, others = T.BROWSER["browser"].new_context(accept_downloads=True, viewport={"width": 390, "height": 800}), [], [], []
        self.addCleanup(context.close)

        def answer(route):
            url = re.split("[?#]", route.request.url)[0]
            if url.startswith("file:"):
                return route.continue_()
            if url.startswith("https://pq0x.com/"):
                name = url.removeprefix("https://pq0x.com/") or "index.html"
                file = next((site / n for n in (name, name + ".html") if (site / n).is_file()), None)
                return route.fulfill(status=200, path=file) if file else route.fulfill(status=404)
            node = nodes.get(T.NODES.get(url.rstrip("/")))
            others.extend([] if node else [url])
            if not node:
                return route.abort()
            call = json.loads(route.request.post_data)
            return route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps({"jsonrpc": "2.0", "id": 1, **node(call["method"], call["params"])}))
        context.route("**/*", answer)
        self.prices(context, asked)
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("https://pq0x.com/")
        page.wait_for_selector("#create")
        with context.expect_page() as new:
            page.locator("footer").get_by_role("link", name="Stats").click()
        page = new.value
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.wait_for_url("https://pq0x.com/stats.html")
        self.ready(page)
        coins, dollars = sum(c for _, c, _ in wallets.values()), sum(h.get(usdc, 0) for *_, h in wallets.values())
        self.assertEqual(self.rows(page), [["Base", "30", f"{coins / COIN:g} ETH {dollars // 10 ** 6} USDC"], ["GenesisL1", "1", "1,200 L1"]])
        self.assertEqual(self.tiles(page), ["Wallets 31", "Funds In dollars", "Networks 2 of 11 have PQ0X"])
        page.get_by_role("button", name="In dollars").click()
        page.locator(".tiles", has_text="$").wait_for()
        worth = coins / COIN * 1500 + dollars / 10 ** 6
        self.assertEqual(self.tiles(page)[1], f"Funds ${worth + 168:,.0f}")
        page.get_by_role("button", name="Base").click()
        sheet = page.locator("dialog[open]")
        sheet.get_by_text("With funds").wait_for()
        self.assertEqual([a for a in wallets if a[:6] in page.content()], [])                    # nobody gets a list of who has how much
        self.assertIn(HOME.kernel, re.sub(r"\s", "", sheet.inner_text()))
        page.keyboard.press("Escape")
        with page.expect_download() as got:
            page.get_by_role("button", name="CSV").click()
        got.value.save_as(folder / "stats.csv")
        lines = list(csv.DictReader((folder / "stats.csv").read_text().splitlines()))
        self.assertEqual([(x["network"], x["wallets"], x["asset"], x["amount"]) for x in lines], [("GenesisL1", "1", "L1", "1200"), ("Base", "30", "ETH", f"{coins / COIN:g}"), ("Base", "30", "USDC", str(dollars // 10 ** 6))])
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
        self.assertEqual(page.evaluate("Object.keys(localStorage).length"), 0)
        self.assertEqual((errors, others, len(asked)), ([], [], 1))

        page.goto("https://pq0x.com/stats#list")                                                 # the owner of the website can put the list of what was found next to the page
        page.reload()
        self.ready(page)
        with page.expect_download() as got:
            page.get_by_role("button", name="List for the website").click()
        got.value.save_as(site / "stats.json")
        kept = json.loads((site / "stats.json").read_text())
        self.assertEqual((kept["at"], {k: len(v["wallets"]) for k, v in kept["networks"].items()}), (HOME.kernel, {"29": 1, str(BASE): 30}))
        for node in nodes.values():
            node.asked.clear()
        page.reload()
        self.ready(page)
        self.assertEqual(self.tiles(page)[0], "Wallets 31")
        self.assertNotIn("eth_getLogs", nodes[BASE].asked + nodes[29].asked)                     # and nobody has to look for them again
        self.assertEqual(S.make(site, "--check").returncode, 0)
        S.make(site)
        self.assertEqual(json.loads((site / "stats.json").read_text()), kept)                    # a new version of the website keeps it

        page.goto((site / "stats.html").as_uri())                                                # from the disk it asks the networks alone
        self.ready(page)
        self.assertEqual((self.tiles(page)[0], errors, others), ("Wallets 31", [], []))

        for node in nodes.values():                                                              # as long as PQ0X is nowhere, there is nothing to ask for
            node.there, node.wallets = False, {}
        (site / "stats.json").write_text("{}\n")
        page.goto("https://pq0x.com/stats.html")
        self.ready(page)
        self.assertEqual((self.rows(page), self.tiles(page), page.locator(".tally").is_visible(), page.get_by_role("button", name="CSV").is_visible()), ([], ["Wallets 0", "Funds $0", "Networks 0 of 11 have PQ0X"], False, False))
        page.get_by_text("PQ0X is not on GenesisL1, Base, Ethereum, ").wait_for()
        self.assertEqual(len(asked), 1)
        nodes.clear()                                                                          # and nobody says 0 when nobody has answered
        page.reload()
        self.ready(page)
        self.assertEqual((self.tiles(page), len(self.rows(page))), (["Wallets –", "Funds –", "Networks –"], 12))
        self.assertEqual(page.evaluate("[...document.querySelectorAll('.tally th span')].filter(s => s.scrollWidth > s.clientWidth || getComputedStyle(s).overflowWrap !== 'normal').length"), 0)   # names break between words

    def test_a_transfer_between_two_questions(self):
        """Many wallets are one question, and 101 are two. Between the first and the second one, one wallet sends its ETH to another. It is still one ETH, because both questions are about the same block, also where some
        of the machines behind an address do not know the newest blocks yet."""
        people = [someone(n) for n in range(101)]
        wallets = {a: (10 + n, {0: COIN, 901: 0} if n == 0 else {0: 0, 901: COIN} if n == 100 else 0, {}) for n, a in enumerate(people)}
        for late in (0, 4):
            node = Far(BASE, 900, wallets, runs=1, late=late)
            d, _ = self.stats({BASE: node}, dollars=False)
            self.assertEqual({n: r for n, *r in self.rows(d.page)}["Base"], ["101", "1 ETH"], late)
            self.assertEqual((len(set(node.blocks[-2:])), "latest" in node.blocks, len(node.blocks) if not late else 2), (1, False, 2))
            self.assertEqual(self.sheet_of(d, "Base")["Read in block"].split()[0], f"{int(node.blocks[-1], 16):,}")
            self.again(d)
            self.assertEqual({n: r for n, *r in self.rows(d.page)}["Base"], ["101", "1 ETH"])

    def test_a_wallet_of_the_newest_blocks(self):
        """It came in one of the last two blocks, with its ETH, and some machines behind the address of the node are not there yet. Then the page may ask for an earlier block, but never for one from before that wallet, where
        it had nothing. If no machine knows such a block, the page says that it does not know what the wallet has, and not that it has nothing."""
        old, usdc = (10, COIN, {}), ROWS[BASE]["usdc"]
        for since, late, reads in ((899, 2, 899), (900, 2, 900), (900, 4, 900), (890, 2, 897)):         # two questions about a block, for all wallets and for one, until the page takes another one
            node = Far(BASE, 900, {someone(1): old, someone(2): (since, 2 * COIN, {usdc: 5 * 10 ** 6})}, late=late)
            d, _ = self.stats({BASE: node})
            self.assertEqual({n: r for n, *r in self.rows(d.page)}["Base"], ["2", "3 ETH $4,505 5 USDC"], (since, late))
            said = self.sheet_of(d, "Base")
            self.assertEqual((said["Read in block"].split()[0], said.get("Counted in block")), (str(reads), None if reads == 900 else "900"))
            self.assertEqual({(x["counted in block"], x["block"], x["wallets in the amounts"], x["remarks"]) for x in self.table(d) if x["network"] == "Base"}, {("900", str(reads), "2", "")})
            self.assertTrue(all(int(b, 16) >= since for b in node.blocks), node.blocks)
        node = Far(BASE, 900, {someone(1): old, someone(2): (899, 2 * COIN, {})}, late=99)
        d, _ = self.stats({BASE: node, **{c: Far(c, 9000, there=False) for c in ROWS if c != BASE}})
        self.assertEqual(self.rows(d.page), [["Base", "2", "Not known The node did not say. Go on"]])
        self.assertEqual(self.tiles(d.page)[:2], ["Wallets 2", "Funds Not known Not every balance is known"])
        self.assertEqual([(x["wallets"], x["wallets in the amounts"], x["amount"], x["dollars"], x["counted in block"], x["block"], x["remarks"]) for x in self.table(d)], [("2", "0", "", "", "900", "", "not every balance known")])
        self.assertEqual({int(b, 16) for b in node.blocks}, {899, 900})
        node.late = 0                                                                              # a moment later
        self.again(d)
        self.assertEqual(self.rows(d.page), [["Base", "2", "3 ETH $4,500"]])

    def test_a_machine_that_is_behind(self):
        """It has not seen the last wallet yet. The number of wallets never goes down, so the page keeps the one that another machine has given before."""
        node = Far(BASE, 900, {someone(1): (10, COIN, {}), someone(2): (899, COIN, {})})
        d, _ = self.stats({BASE: node}, dollars=False)
        self.assertEqual({n: r for n, *r in self.rows(d.page)}["Base"], ["2", "2 ETH"])
        count, node.eth_getTransactionCount = node.eth_getTransactionCount, lambda a, block: count(a, hex(898))
        self.again(d)
        self.assertEqual({n: r for n, *r in self.rows(d.page)}["Base"], ["2", "2 ETH"])

    def test_what_has_no_price(self):
        """It is worth something, but nobody knows how much. So a sum is "at least" that much, or not known at all, and never 0."""
        usdc, wl1, now = ROWS[BASE]["usdc"], ROWS[BASE]["wl1"], {k: v for k, v in PRICES.items() if k != "genesisl1"}
        l1, base = Far(29, 5000, {someone(1): (10, 200 * COIN, {})}), Far(BASE, 5000, {someone(2): (11, 2 * COIN, {usdc: 60 * 10 ** 6, wl1: 50 * COIN})})
        rest = {c: Far(c, 9000, there=False) for c in ROWS if c not in (29, BASE)}
        d, _ = self.stats({29: l1, BASE: base, **rest}, now)
        self.assertEqual({n: r for n, *r in self.rows(d.page)}, {"GenesisL1": ["1", "200 L1 Not known"], "Base": ["1", "2 ETH At least $3,060 60 USDC, 50 wL1"]})
        self.assertEqual(self.tiles(d.page), ["Wallets 2", "Funds At least $3,060 Without L1 and wL1", "Networks 2 of 11 have PQ0X"])
        self.assertRegex(d.page.locator("#content").inner_text(), r"CoinGecko has no price for L1 and wL1 now\. The sum in dollars is without them\.\s+Prices from CoinGecko, the oldest one from Dec 22, 2025, ")
        self.assertEqual((self.sheet_of(d, "GenesisL1")["L1"], self.sheet_of(d, "Base")["wL1"], self.sheet_of(d, "Base")["ETH"]), ("200 No price", "50 No price", "2 $3,000"))
        self.assertEqual([(x["network"], x["asset"], x["amount"], x["dollars"], x["remarks"]) for x in self.table(d)],
                         [("GenesisL1", "L1", "200", "", "no price"), ("Base", "ETH", "2", "3000.00", ""), ("Base", "USDC", "60", "60.00", ""), ("Base", "wL1", "50", "", "no price")])
        d, _ = self.stats({29: l1, **rest, BASE: Far(BASE, 9000, there=False)}, now)               # nothing at all has a price
        self.assertEqual(self.tiles(d.page), ["Wallets 1", "Funds Not known Without L1", "Networks 1 of 11 have PQ0X"])

    def test_a_token_that_does_not_answer(self):
        usdc, eurc = ROWS[BASE]["usdc"], next(a for s, a, _ in ROWS[BASE]["swap"]["tokens"] if s == "EURC")
        node = Far(BASE, 5000, {someone(1): (10, 2 * COIN, {usdc: 5 * 10 ** 6})}, dumb=(usdc, eurc))
        d, _ = self.stats({BASE: node, **{c: Far(c, 9000, there=False) for c in ROWS if c != BASE}})
        self.assertEqual(self.rows(d.page), [["Base", "1", "2 ETH At least $3,000 USDC and EURC: no answer"]])
        self.assertEqual(self.tiles(d.page), ["Wallets 1", "Funds At least $3,000 Some tokens gave no answer", "Networks 1 of 11 have PQ0X"])
        said = self.sheet_of(d, "Base")
        self.assertEqual((said["USDC"], said["With funds"]), ("No answer", "1"))
        silent = ("", "", "0", "the token did not answer for every wallet")                      # nobody knows how much, so there is no 0 that a sum would take
        self.assertEqual({x["asset"]: (x["amount"], x["dollars"], x["wallets in the amounts"], x["remarks"]) for x in self.table(d)}, {"ETH": ("2", "3000.00", "1", ""), "USDC": silent, "EURC": silent})
        node.top, node.wallets[someone(2)] = 5100, (5050, 0, {usdc: 10 ** 6})                    # what this one has is only in the token that says nothing
        self.again(d)
        self.assertEqual(self.sheet_of(d, "Base")["With funds"], "At least 1")

    def test_asked_again(self):
        """New amounts come with new prices. What did not come stays from before, and says so in its row, in the sum, below the table and in the file."""
        usdc, now, one = ROWS[BASE]["usdc"], dict(PRICES), someone(1)
        node, rest = Far(BASE, 5000, {one: (10, 2 * COIN, {usdc: 60 * 10 ** 6})}), {c: Far(c, 9000, there=False) for c in ROWS if c != BASE}
        d, asked = self.stats({BASE: node, **rest}, now)
        self.assertEqual(self.tiles(d.page)[1], "Funds $3,060")
        now["ethereum"] = 2500
        self.again(d)
        self.assertEqual((self.tiles(d.page)[1], len(asked)), ("Funds $5,060", 2))
        now.clear()                                                                              # CoinGecko is busy. The old prices are gone, so nobody takes them for new ones
        d.press("Ask the networks again", where=d.page)
        d.page.get_by_text("CoinGecko gave no prices. Try again in a minute.").first.wait_for()
        self.ready(d.page)
        self.assertEqual((self.tiles(d.page)[1], "$" in d.page.locator(".tally").inner_text()), ("Funds In dollars", False))
        now.update(PRICES)
        self.again(d)
        d.press("In dollars", where=d.page.locator(".tiles"))
        d.page.locator(".tiles", has_text="$").wait_for()

        first, node.top, node.wallets, node.mute = node.blocks[-1], 5100, {one: (10, 7 * COIN, {}), someone(2): (5050, COIN, {})}, ("eth_call",)
        self.again(d)                                                                            # the node still counts the wallets, but does not say what they have
        when = r"[A-Z][a-z]{2} \d+, \d{4}, \d+:\d\d [AP]M"
        self.assertRegex(self.rows(d.page)[0][2], rf"^2 ETH \$3,060 60 USDC in 1 of 2 wallets\. Go on As of {when}$")
        self.assertRegex(self.tiles(d.page)[1], r"^Funds At least \$3,060 Not complete, see below$")
        self.assertEqual(self.tiles(d.page)[0], "Wallets 2")
        self.assertRegex(d.page.locator("#content").inner_text(), rf"Base gave no new answer\. The numbers from there are older, {when}\.")
        got = self.table(d)
        self.assertEqual({(x["wallets"], x["wallets in the amounts"], x["block"], x["remarks"]) for x in got}, {("2", "1", str(int(first, 16)), "no new answer, older numbers; not every balance known")})
        self.assertIn("The page does not know what every wallet on Base holds, so the funds are not complete.", d.page.locator("#content").inner_text())
        self.assertRegex(self.sheet_of(d, "Base")["Read in block"], rf"^{int(first, 16):,} {when}$")

        node.mute = dir(node)                                                                    # and now it says nothing any more
        self.again(d)
        self.assertRegex(self.tiles(d.page)[0], rf"^Wallets 2 Base: as of {when}$")
        self.assertRegex(self.rows(d.page)[0][2], rf"As of {when}$")
        d.press("Base", where=d.page.locator(".tally"))
        self.assertRegex(d.wait("No new answer."), rf"The numbers here are from {when}\.")
        d.press("Close")
        node.mute = ()
        self.again(d)
        self.assertEqual((self.rows(d.page), self.tiles(d.page)[:2]), ([["Base", "2", "8 ETH $12,000"]], ["Wallets 2", "Funds $12,000"]))

    def test_wallets_that_nobody_can_read(self):
        """The page has found them all, and the node says nothing about what they hold. That is not the same as not to find them."""
        node, rest = Far(BASE, 5000, {someone(1): (10, 2 * COIN, {})}, mute=("eth_call",)), {c: Far(c, 9000, there=False) for c in ROWS if c != BASE}
        d, _ = self.stats({BASE: node, **rest})
        self.assertEqual((self.rows(d.page), self.tiles(d.page)[:2]), ([["Base", "1", "Not known The node did not say. Go on"]], ["Wallets 1", "Funds Not known Not every balance is known"]))
        self.assertIn("The page does not know what every wallet on Base holds, so the funds are not complete.", d.page.locator("#content").inner_text())
        self.assertEqual([(x["wallets"], x["wallets in the amounts"], x["amount"], x["dollars"], x["remarks"]) for x in self.table(d)], [("1", "0", "", "", "not every balance known")])
        node.mute = ()
        d.press("Go on", where=d.page.locator(".tally"))
        d.page.locator(".tally").get_by_text("2 ETH").wait_for()
        self.ready(d.page)
        self.assertEqual(self.rows(d.page), [["Base", "1", "2 ETH $3,000"]])

    def test_on_the_smallest_phones(self):
        """Nothing is wider than a screen of 320 pixels, with long numbers and with every remark that there is."""
        usdc = ROWS[BASE]["usdc"]
        nodes = {BASE: Far(BASE, 5000, {someone(n): (n, 1_234_567 * COIN + 890_123_456_789_012_345, {usdc: 12_345_678_901_234}) for n in range(1, 9)}), 29: Far(29, 9000, {someone(1): (10, 98_765_432 * COIN, {})}),
                 137: Far(137, 5000, {someone(2): (77, COIN, {})}, mute=("eth_getLogs",)), 4663: Far(4663, 5000, there=False), 11155111: Far(11155111, 5000, {someone(3): (78, 12_345 * COIN, {})}, dumb=(ROWS[11155111]["usdc"],))}
        d, _ = self.stats(nodes)
        for width in (320, 360, 390):
            d.page.set_viewport_size({"width": width, "height": 700})
            d.still()
            self.assertEqual(d.js("[document.documentElement.scrollWidth, Math.round(document.querySelector('.tally').getBoundingClientRect().right) <= innerWidth - 16]"), [width, True])
            self.assertEqual(d.js("[...document.querySelectorAll('.tiles div, .tiles strong, .tally td, .tally th')].filter(x => x.scrollWidth > x.clientWidth + 1).map(x => x.textContent)"), [], width)

    def test_before_pq0x_is_installed(self):
        folder = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        S.make(folder)
        text = (folder / "stats.html").read_text(encoding="utf-8")
        self.assertIn("PQ0X is not installed on any network yet.", text)
        self.assertNotRegex(text.replace('<script type="application/ld+json">', ""), "<script")


if __name__ == "__main__":
    unittest.main()
