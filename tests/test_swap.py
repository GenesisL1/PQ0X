# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Swaps in the wallet page: through Uniswap's, PancakeSwap's and Aerodrome's real routers and pools on a test chain, with the same service fee as every payment. The tokens
go to the router with a plain transfer, so the contract takes the share of them once, or the price is paid instead. Coins go with the call, into Uniswap v4's own pools as
they are. Needs the same browser as test_page.py."""
import json
import re
import sys
import unittest

from lab import A, COIN, ROOT, C, W, checksum, encode, keccak256, keys
from swaplab import BASE, MULTICALL, exchanges, multicall3
from test_page import setUpModule, tearDownModule  # noqa: F401, the browser of that module
from test_wallet import SHOP, Given, Owner

sys.path.insert(0, str(ROOT / "tools"))

NETWORKS = {r["id"]: r for r in json.loads((ROOT / "page" / "networks.json").read_text())}
VENUES = {v["kind"]: v for v in NETWORKS[BASE]["swap"]["venues"]}
UNI, AERO_ROUTER, PANCAKE = VENUES["uniswap"]["router"], VENUES["aerodrome"]["router"], VENUES["pancake"]["router"]
V4 = "(address,(address,uint24,int24,address,bytes)[],uint256[],uint128,uint128)"
ONE, TWO, ALL = "0x" + "00" * 19 + "01", "0x" + "00" * 19 + "02", 1 << 255


def execute(commands, inputs, deadline=1_900_000_000):
    return keccak256(b"execute(bytes,bytes[],uint256)")[:4] + encode(["bytes", "bytes[]", "uint256"], [bytes(commands), inputs, deadline])


def path(*parts):
    """Tokens with a fee, a tick spacing or a stable flag of `size` bytes between them."""
    *items, size = parts
    return b"".join(bytes.fromhex(p[2:]) if isinstance(p, str) else p.to_bytes(size, "big") for p in items)


def v4(into, much, hops, least, who, actions=b"\x0b\x07\x0e", payer=False, limits=(), hooks=A.ZERO, extra=b""):
    """A swap through pools of Uniswap v4 as the wallet makes it: pay in, swap from pool to pool, take out. `hops` are (currency, fee, tick spacing)."""
    return encode(["bytes", "bytes[]"], [actions, [encode(["address", "uint256", "bool"], [into, much, payer]), encode([V4], [(into, [(c, f, s, hooks, extra) for c, f, s in hops], list(limits), 0, least)]),
                                                  encode(["address", "address", "uint256"], [hops[-1][0], who, 0])]])


class Swaps(Owner):
    def setUp(self):
        super().setUp()
        self.x = exchanges()
        self.l = self.x.l
        self.addCleanup(self.l.node.b.revert_to_snapshot, self.l.node.b.take_snapshot())

    def wallet(self, number, config=None, **coins):
        """A wallet on the test chain with coins, USDC and AERO, in a browser that knows where the exchanges of this chain are."""
        given = Given(number, (BASE,))
        given.on(self.l, coins.get("eth", 5) * COIN)
        self.x.usdc.send("mint", given.address, coins.get("usdc", 10_000) * 10 ** 6)
        self.x.aero.send("mint", given.address, coins.get("aero", 0) * COIN)
        self.x.wl1.send("mint", given.address, coins.get("wl1", 0) * COIN)
        d = self.start(given, {BASE: self.l.node}, BASE)
        d.js("c => { D.networks.find(n => n.id === 8453).swap = c; }", {**(config or self.x.config()), "hubs": [self.x.weth.address, self.x.usdc.address]})
        self.list_assets(d, BASE, given.address, {"kind": "erc20", "address": self.x.usdc.address, "name": "USD Coin", "symbol": "USDC", "decimals": 6})
        d.standing("Active")
        self.unlocked(d)
        return given, d

    def swap(self, d, much, pay=None, get=None, options=()):
        """Fill the swap page in and wait for its price. `pay` and `get` are symbols, chosen in the list."""
        d.press("Swap", where=d.page.locator(".acts"))
        form = d.page.locator("#content")
        for label, symbol in (("Token to pay with", pay), ("Token to get", get)):
            if symbol:
                form.get_by_label(re.compile(f"^{label}: ")).click()
                d.sheet.locator(".rows button").filter(has=d.page.locator("b", has_text=re.compile(f"^{re.escape(symbol)}$"))).first.click()
                d.sheet.wait_for(state="detached")
        form.locator("#swap-amount").fill(much)
        if options:
            form.locator("summary", has_text="Options").click()
            for o in options:
                form.locator(".pick", has_text=o).click()
        form.locator(".rate .tag").wait_for()
        return form.locator(".rate").inner_text()

    def nothing_stays(self, *routers):
        """No token and no coin stays in a router or in Uniswap's pool manager beyond what its pools hold."""
        for r in routers:
            self.assertEqual([t.call("balanceOf", r) for t in (self.x.aero, self.x.usdc, self.x.weth, self.x.cake)] + [self.l.balance(r)], [0] * 5)

    def reviewed(self, d):
        d.page.locator("#review").click()
        self.get_to_the_review(d, self.l)
        card = " ".join(d.sheet.locator(".swapcard").inner_text().split())
        return card, self.review(d)

    def test_coins_for_tokens_through_uniswap_v4(self):
        """ETH for USDC: Uniswap v4's pool of the coin itself pays the most. The coins go with the call into the pool manager as they are, nothing is wrapped, and the
        fee is 0.1% of the coins."""
        given, d = self.wallet(56, self.x.config(v4=True))
        route = self.swap(d, "0.5", get="USDC")
        self.assertIn("Uniswap v4 · 0.05%", route)
        card, facts = self.reviewed(d)
        self.assertRegex(card, r"You pay 0\.5 ETH You get at least 1,4\d\d\.\d+ USDC")
        self.assertEqual((facts["Service fee"], facts["Exchange"]), ("0.0005 ETH (0.1%)", "Uniswap v4 · 0.05%"))
        shop, usdc = self.l.balance(SHOP), self.x.usdc.call("balanceOf", given.address)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(self.l.balance(SHOP) - shop, 5 * COIN // 10_000)
        self.assertGreater(self.x.usdc.call("balanceOf", given.address) - usdc, 1490 * 10 ** 6)
        self.assertEqual(self.x.weth.call("balanceOf", given.address), 0)
        self.nothing_stays(self.x.uni.address)

    def test_tokens_for_coins_through_uniswap_v4(self):
        """AERO for ETH: Uniswap v4's pool of AERO and the coin pays the most, and the coins come out of the pool manager straight to the wallet."""
        given, d = self.wallet(57, self.x.config(v4=True), aero=2000)
        self.list_assets(d, BASE, given.address, {"kind": "erc20", "address": self.x.aero.address, "name": "Aerodrome", "symbol": "AERO", "decimals": 18})
        route = self.swap(d, "1000", pay="AERO", get="ETH")
        self.assertIn("Uniswap v4 · 0.3%", route)
        card, facts = self.reviewed(d)
        self.assertEqual(facts["Service fee"], "1 AERO (0.1%)")
        eth = self.l.balance(given.address)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(self.x.aero.call("balanceOf", given.address), 999 * COIN)
        self.assertEqual(self.x.aero.call("balanceOf", SHOP), COIN)
        self.assertGreater(self.l.balance(given.address) - eth, 51 * COIN // 100)
        self.nothing_stays(self.x.uni.address)

    def test_two_pools_of_uniswap_v4_by_way_of_the_coin(self):
        """AERO for USDC: no pool has both, and the way through two pools of Uniswap v4 by way of the coin itself pays more than Aerodrome's own pools. One command
        of the router does both."""
        given, d = self.wallet(58, self.x.config(v4=True), aero=2000)
        self.list_assets(d, BASE, given.address, {"kind": "erc20", "address": self.x.aero.address, "name": "Aerodrome", "symbol": "AERO", "decimals": 18})
        route = self.swap(d, "1000", pay="AERO", get="USDC")
        self.assertIn("Uniswap · AERO → ETH → USDC", route)
        card, facts = self.reviewed(d)
        self.assertEqual((facts["Service fee"], facts["Exchange"]), ("1 AERO (0.1%)", "Uniswap · AERO → ETH → USDC"))
        details = d.sheet.locator("details", has_text="All details")
        details.locator("summary").click()
        said = details.inner_text()
        self.assertIn("through the Uniswap v4 pool with a fee of 0.3% and a tick spacing of 60, without hooks, then the Uniswap v4 pool with a fee of 0.05% and a tick spacing of 10, without hooks, by way of ETH", said)
        usdc = self.x.usdc.call("balanceOf", given.address)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertGreater(self.x.usdc.call("balanceOf", given.address) - usdc, 1530 * 10 ** 6)
        self.nothing_stays(self.x.uni.address)

    def test_pancakeswap(self):
        """ETH for CAKE: only PancakeSwap has CAKE, by way of USDC. Its router wraps the coins and swaps through its two v3 pools in one command, with its own five fields."""
        given, d = self.wallet(59, self.x.config(pancake=True))
        route = self.swap(d, "0.5", get="CAKE")
        self.assertIn("PancakeSwap · WETH → USDC → CAKE", route)
        card, facts = self.reviewed(d)
        self.assertEqual((facts["Service fee"], facts["Exchange"]), ("0.0005 ETH (0.1%)", "PancakeSwap · WETH → USDC → CAKE"))
        shop = self.l.balance(SHOP)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(self.l.balance(SHOP) - shop, 5 * COIN // 10_000)
        self.assertGreater(self.x.cake.call("balanceOf", given.address), 700 * COIN)
        self.nothing_stays(self.x.pancake.address)
        d.page.locator("#content .rate .tag").wait_for(state="detached")              # the page starts again, and CAKE is in the wallet's list now
        self.assertIn("CAKE", d.js("() => assetsOf(here(), me().address).map(a => a.symbol).join()"))

    def test_pancakeswap_v2_and_back_to_coins(self):
        """CAKE for ETH: PancakeSwap's v2 pair pays more than the way through its v3 pools. The router takes 0.25% for the pair, as the pair does, and unwraps."""
        given, d = self.wallet(61, self.x.config(pancake=True))
        self.x.cake.send("mint", given.address, 2000 * COIN)
        self.list_assets(d, BASE, given.address, {"kind": "erc20", "address": self.x.cake.address, "name": "PancakeSwap Token", "symbol": "CAKE", "decimals": 18})
        route = self.swap(d, "1000", pay="CAKE", get="ETH")
        self.assertIn("PancakeSwap v2", route)
        card, facts = self.reviewed(d)
        self.assertEqual(facts["Service fee"], "1 CAKE (0.1%)")
        details = d.sheet.locator("details", has_text="All details")
        details.locator("summary").click()
        self.assertIn("through a PancakeSwap v2 pool", details.inner_text())
        eth = self.l.balance(given.address)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((self.x.cake.call("balanceOf", given.address), self.x.cake.call("balanceOf", SHOP)), (999 * COIN, COIN))
        self.assertGreater(self.l.balance(given.address) - eth, 69 * COIN // 100)
        self.nothing_stays(self.x.pancake.address)

    def test_tokens_for_coins(self):
        """3,000 USDC for ETH: Uniswap's pool gives more than Aerodrome's here. The fee is 0.1% of the USDC, taken once, and the ETH arrives as coins."""
        given, d = self.wallet(51)
        route = self.swap(d, "3000", pay="USDC", get="ETH")
        self.assertIn("Uniswap v3 · 0.05%", route)
        card, facts = self.reviewed(d)
        self.assertRegex(card, r"You pay 3,000 USDC You get at least 0\.99\d+ ETH")
        self.assertEqual(facts["Service fee"], "3 USDC (0.1%)")
        self.assertEqual(facts["Exchange"], "Uniswap v3 · 0.05%")
        eth = self.l.balance(given.address)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(self.x.usdc.call("balanceOf", given.address), 7_000 * 10 ** 6 - 3 * 10 ** 6)
        self.assertEqual(self.x.usdc.call("balanceOf", SHOP), 3 * 10 ** 6)
        self.assertGreater(self.l.balance(given.address) - eth, 99 * COIN // 100)
        self.assertEqual(self.x.weth.call("balanceOf", given.address), 0)
        d.page.locator("nav[aria-label=Main] a", has_text="Home").click()
        d.page.get_by_role("tab", name="Activity").click()
        self.assertIn("Swap", d.page.locator(".log").inner_text())

    def test_coins_for_tokens_where_aerodrome_pays_more(self):
        """ETH for USDC: Aerodrome's concentrated pool pays more. The coins go with the call and the router wraps them. The fee is 0.1% of the coins."""
        given, d = self.wallet(52)
        route = self.swap(d, "0.5", get="USDC")
        self.assertIn("Aerodrome concentrated · 100", route)
        card, facts = self.reviewed(d)
        self.assertRegex(card, r"You pay 0\.5 ETH You get at least 1,4\d\d\.\d+ USDC")
        self.assertEqual(facts["Service fee"], "0.0005 ETH (0.1%)")
        shop = self.l.balance(SHOP)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(self.l.balance(SHOP) - shop, 5 * COIN // 10_000)
        self.assertGreater(self.x.usdc.call("balanceOf", given.address), 10_000 * 10 ** 6 + 1490 * 10 ** 6)

    def test_two_pools_of_aerodrome_and_back_to_coins(self):
        """Without Uniswap, AERO to ETH goes through Aerodrome's volatile pool to USDC and its concentrated pool to WETH, which the router unwraps. Two commands, then the unwrap."""
        given, d = self.wallet(53, self.x.config(uniswap=False), aero=2000)
        self.list_assets(d, BASE, given.address, {"kind": "erc20", "address": self.x.aero.address, "name": "Aerodrome", "symbol": "AERO", "decimals": 18})
        route = self.swap(d, "1000", pay="AERO", get="ETH")
        self.assertIn("Aerodrome · AERO → USDC → WETH", route)
        card, facts = self.reviewed(d)
        self.assertEqual(facts["Service fee"], "1 AERO (0.1%)")
        eth = self.l.balance(given.address)
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(self.x.aero.call("balanceOf", given.address), 999 * COIN)
        self.assertGreater(self.l.balance(given.address) - eth, 4 * COIN // 10)
        self.assertEqual([t.call("balanceOf", self.x.aerodrome.address) for t in (self.x.aero, self.x.usdc, self.x.weth)], [0, 0, 0])     # nothing stays in the router

    def test_the_price_instead_of_a_share(self):
        """The service fee as the price: 1 wL1 for the whole swap, and no share."""
        given, d = self.wallet(54, wl1=5)
        self.swap(d, "3000", pay="USDC", get="ETH", options=("As the price",))
        card, facts = self.reviewed(d)
        self.assertEqual(facts["Service fee"], "1 wL1")
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual((self.x.wl1.call("balanceOf", SHOP), self.x.usdc.call("balanceOf", SHOP)), (COIN, 0))
        self.assertEqual(self.x.usdc.call("balanceOf", given.address), 7_000 * 10 ** 6)

    def somebody_buys_ether(self):
        """Two million dollars go into the pool of USDC and WETH, so ether gets much dearer."""
        self.x.usdc.send("mint", self.x.uni.address, 2_000_000 * 10 ** 6)
        big = encode(["address", "uint256", "uint256", "bytes", "bool", "uint256[]"], [self.l.payer.address, 2_000_000 * 10 ** 6, 0, path(self.x.usdc.address, 500, self.x.weth.address, 3), False, []])
        C.send(self.l.chain, self.l.payer, self.x.uni.address, execute([0x00], [big], self.l.chain.now() + 3600))

    def test_many_questions_at_once(self):
        """Where the network has Multicall3 with the known code, one request asks many pools. Without it, and with other code at its address, the page asks them one by one, and the price is the same."""
        given, d = self.wallet(108)
        self.assertEqual(d.js("() => MULTICALL_CODE"), "0x" + keccak256(multicall3()).hex())
        node, asked, there = self.l.node, [], multicall3()

        def watch(method, params):
            to = params[0].get("to") if method == "eth_call" else params[0] if method == "eth_getCode" else None
            asked.append((method, to and checksum(to) == MULTICALL))
            return {"result": "0x" + there.hex()} if method == "eth_getCode" and checksum(to) == MULTICALL else node(method, params)
        d.nodes[BASE] = watch
        said, counts = [], []
        for there in (multicall3(), b"", multicall3()[:-1] + b"\0"):
            d.js("() => { multicalls.clear(); go('wallet'); }")
            asked.clear()
            said.append(self.swap(d, "1"))
            n = 0
            while n < len(asked):                                                                # until it has asked for everything
                n = len(asked)
                d.page.wait_for_timeout(600)
            calls = [many for method, many in asked if method == "eth_call"]
            self.assertEqual(any(calls), there == multicall3())
            counts.append(len(calls))
        self.assertTrue(counts[0] < counts[1] == counts[2], counts)
        self.assertEqual(len(set(said)), 1)

    def test_a_price_that_moved_since_it_was_shown(self):
        """Between the form and the review the price gets worse by more than the slippage. The page does not go on with a smaller number: it shows the new price first, says why, and
        goes on from there. A small move, within the slippage, asks nothing."""
        _, d = self.wallet(70)
        self.swap(d, "3000", pay="USDC", get="ETH")
        form, words = d.page.locator("#content"), "The price has moved by more than your slippage since it was shown. Look at the new one above, then review again."
        shown = float(form.locator(".got").inner_text())
        self.somebody_buys_ether()
        d.page.locator("#review").click()
        form.get_by_text(words).wait_for()
        form.locator(".rate .tag").wait_for()
        now = float(form.locator(".got").inner_text())
        self.assertLess(now, shown)                                          # through another pool, which gives more than the first one now
        self.assertEqual((form.get_by_text(words).count(), d.page.locator("dialog[open]").count()), (1, 0))
        card, facts = self.reviewed(d)
        self.assertEqual(form.get_by_text(words).count(), 0)
        least = float(re.search(r"at least ([\d.,]+) ETH", card)[1])
        self.assertLess(least, now)
        self.assertGreater(least, now * 0.994)
        d.press("Send")
        d.wait("Sent on Base")

    def test_when_the_price_moves_too_far_nothing_happens(self):
        """Somebody else moves the price after the review. The router refuses to give less than the least that was signed, and the wallet keeps everything."""
        given, d = self.wallet(55)
        self.swap(d, "3000", pay="USDC", get="ETH", options=())
        self.reviewed(d)
        self.somebody_buys_ether()
        usdc, eth = self.x.usdc.call("balanceOf", given.address), self.l.balance(given.address)
        d.press("Send")
        d.wait("Action 2 failed")
        self.assertEqual(self.x.usdc.call("balanceOf", given.address), usdc)
        self.assertLessEqual(eth - self.l.balance(given.address), COIN // 100)            # at most some gas, if anything was sent

    def test_what_a_swap_says_before_it_is_signed(self):
        """The words come from the bytes, in the page and in the program alike, for Base's real routers. A swap whose output goes elsewhere, or that lets the router take
        tokens itself, is not read as a swap."""
        usdc, weth, aero = (NETWORKS[BASE]["swap"]["tokens"][i][1] for i in (1, 0, 3))
        me = checksum("0x" + "ab" * 20)
        v3 = encode(["address", "uint256", "uint256", "bytes", "bool", "uint256[]"], [TWO, 3000 * 10 ** 6, 0, path(usdc, 500, weth, 3), False, []])
        unwrap = encode(["address", "uint256"], [ONE, 99 * 10 ** 16])
        cl = encode(["address", "uint256", "uint256", "bytes", "bool", "bool"], [ONE, ALL, 5, path(aero, 524288 | 200, usdc, 100, weth, 3), False, False])
        pool = encode(["address", "uint256", "uint256", "bytes", "bool", "bool"], [TWO, 7, 0, path(aero, 1, usdc, 1), False, False])
        calls = [W.token_call(usdc, UNI, 3000 * 10 ** 6, 6), W.call(UNI, 0, execute([0x00, 0x0C], [v3, unwrap])), W.call(AERO_ROUTER, 0, execute([0x08, 0x00], [pool, cl]))]
        r = {"kind": "spend", "chain": BASE, "account": me, "backups": ["0x" + "11" * 32, "0x" + "22" * 32, "0x" + "33" * 32], "deadline": 1_900_000_000, "epoch": 1, "nonce": 0,
             "calls": [dict(c, value=str(c["value"]), minGas=50_000) for c in calls], "terms": {"submitter": A.ZERO, "maxGasPrice": "0", "maxRefund": "0", "feeRate": 10, "feeToken": A.ZERO, "feePrice": "0"}}
        said = "\n".join(A.describe(r))
        self.assertIn(f"2. Swap through Uniswap's router {UNI}", said)
        self.assertIn(f"It swaps 3,000,000,000 base units of token {usdc} for at least 0 base units of token {weth} and sends them to the router, for the next step", said)
        self.assertIn("through the Uniswap v3 pool with a fee of 0.05%", said)
        self.assertIn(f"It unwraps the token {weth} that it holds and sends at least 0.99 ETH to this account", said)
        self.assertIn(f"3. Swap through Aerodrome's router {AERO_ROUTER}", said)
        self.assertIn("through an Aerodrome stable pool", said)
        self.assertIn(f"It swaps all that it holds of token {aero} for at least 5 base units of token {weth} and sends them to this account", said)
        self.assertIn(f"through an Aerodrome concentrated pool (factory 3, tick spacing 200), then an Aerodrome concentrated pool (factory 1, tick spacing 100), by way of token {usdc}", said)
        self.assertIn("The router refuses it after", said)
        nothing = A.ZERO                                                                                   # the coin itself, in Uniswap v4
        calls = [W.call(UNI, 5 * 10 ** 17, execute([0x10], [v4(nothing, 5 * 10 ** 17, [(usdc, 500, 10)], 1_400 * 10 ** 6, ONE)])), W.token_call(aero, UNI, 10 ** 21, 18),
                 W.call(UNI, 0, execute([0x10], [v4(aero, 10 ** 21, [(nothing, 3000, 60), (usdc, 500, 10)], 7, ONE)])),
                 W.call(PANCAKE, 0, execute([0x00, 0x0C], [encode(["address", "uint256", "uint256", "bytes", "bool"], [TWO, ALL, 0, path(usdc, 500, weth, 3), False]), unwrap]))]
        r["calls"] = [dict(c, value=str(c["value"]), minGas=50_000) for c in calls]
        said = "\n".join(A.describe(r))
        self.assertIn(f"It swaps 0.5 ETH for at least 1,400,000,000 base units of token {usdc} and sends them to this account", said)
        self.assertIn("through the Uniswap v4 pool with a fee of 0.05% and a tick spacing of 10, without hooks", said)
        self.assertIn(f"It swaps 1,000,000,000,000,000,000,000 base units of token {aero} for at least 7 base units of token {usdc} and sends them to this account", said)
        self.assertIn("then the Uniswap v4 pool with a fee of 0.05% and a tick spacing of 10, without hooks, by way of ETH", said)
        self.assertIn(f"4. Swap through PancakeSwap's router {PANCAKE}", said)
        self.assertIn(f"It swaps all that it holds of token {usdc} for at least 0 base units of token {weth} and sends them to the router, for the next step", said)
        self.assertIn("through the PancakeSwap v3 pool with a fee of 0.05%", said)
        d = self.device({})
        self.assertEqual(d.js("t => asText(describe(JSON.parse(t)))", json.dumps(r)), A.describe(r))
        odd_v4 = [v4(aero, 1, [(usdc, 500, 10)], 0, ONE, payer=True),                                  # the router would take it from the account
                  v4(aero, 1, [(usdc, 500, 10)], 0, ONE, limits=[1]),                                  # a limit per pool
                  v4(aero, 1, [(usdc, 500, 10)], 0, ONE, hooks=me),                                    # a pool with hooks
                  v4(aero, 1, [(usdc, 500, 10)], 0, ONE, extra=b"\x01"),                               # data for hooks
                  v4(aero, 1, [(usdc, 500, 10)], 0, ONE, actions=b"\x0b\x07\x0f")]                     # another action than the wallet makes
        for x in odd_v4:
            r["calls"] = [dict(W.call(UNI, 0, execute([0x10], [x])), value="0", minGas=50_000)]
            self.assertIn(f"1. Call {UNI}", A.describe(r))
            self.assertEqual(d.js("t => asText(describe(JSON.parse(t)))", json.dumps(r)), A.describe(r))
        r["calls"] = [dict(W.call(PANCAKE, 0, execute([0x00], [encode(["address", "uint256", "uint256", "bytes", "bool", "uint256[]"], [ONE, 1, 0, path(usdc, 500, weth, 3), False, []])])), value="0", minGas=50_000)]
        self.assertIn(f"1. Call {PANCAKE}", A.describe(r))                                              # Uniswap's sixth field at PancakeSwap
        self.assertEqual(d.js("t => asText(describe(JSON.parse(t)))", json.dumps(r)), A.describe(r))
        odd = [encode(["address", "uint256", "uint256", "bytes", "bool", "uint256[]"], [ONE, 1, 0, path(usdc, 500, weth, 3), True, []]),             # the router would take it from the account
               encode(["address", "uint256", "uint256", "bytes", "bool", "uint256[]"], [ONE, 1, 0, path(usdc, 500, weth, 3), False, [1]])]             # a limit per pool
        for x in odd:
            r["calls"] = [dict(W.call(UNI, 0, execute([0x00], [x])), value="0", minGas=50_000)]
            self.assertIn(f"1. Call {UNI}", A.describe(r))
            self.assertEqual(d.js("t => asText(describe(JSON.parse(t)))", json.dumps(r)), A.describe(r))
        r["calls"] = [dict(W.call(UNI, 0, execute([0x00, 0x04], [v3, encode(["address", "address", "uint256"], [weth, me, 0])])), value="0", minGas=50_000)]        # a command that the wallet does not make
        self.assertIn(f"1. Call {UNI}", A.describe(r))



    # ---- what the form says

    def fee_on_the_form(self, d):
        """What the swap page says about the service fee before the review."""
        d.still()
        return " ".join(d.page.locator("#content .facts > div", has_text="Service fee").locator("dd").inner_text().split())

    def test_the_share_of_what_fills_the_gas_account_up(self):
        """The wallet fills its gas account up when that runs low. This is a transfer of coins of its own, so the contract takes its share of it too. The review has to show both and the fee
        of both together, by asset, each rounded down as the contract does it."""
        given, d = self.wallet(64, usdc=5_000)
        gas, tank = C.Payer(keys.gas_secret(given.seed)), lambda: [int(x) for x in d.js("async () => { const t = await tankOf(here(), me()); return [String(t.low), String(t.full)]; }")]
        for much, pay, get, token in (("3000", "USDC", "ETH", 3 * 10 ** 6), ("0.5", "ETH", "USDC", 0)):
            with self.subTest(pay):
                C.send(self.l.chain, gas, self.l.payer.address, value=self.l.balance(gas.address) - tank()[0])                 # a little less than the wallet keeps in it
                d.js("async () => { go('wallet'); await look(here(), {all: true}); }")
                before = self.x.usdc.call("balanceOf", SHOP), self.l.balance(SHOP)
                self.swap(d, much, pay=pay, get=get)
                self.assertTrue(self.fee_on_the_form(d).endswith("(0.1%), and 0.1% of what goes to the gas account"), self.fee_on_the_form(d))
                _, facts = self.reviewed(d)
                filled = int(facts["To the gas account"].removesuffix(" ETH").replace(".", "").lstrip("0") or 0) * 10 ** (18 - len(facts["To the gas account"].removesuffix(" ETH").split(".")[1]))
                d.press("Send")
                d.wait("Sent on Base")
                d.finish()
                usdc, eth = self.x.usdc.call("balanceOf", SHOP) - before[0], self.l.balance(SHOP) - before[1]
                exact = lambda n: f"{n // COIN}.{n % COIN:018d}".rstrip("0").rstrip(".")
                self.assertEqual((usdc, eth), (token, filled // 1000 + (0 if token else COIN // 2000)))
                self.assertGreater(filled, 0)
                self.assertEqual(facts["Service fee"], f"{exact(eth)} ETH 3 USDC 0.1% of each" if token else f"{exact(eth)} ETH (0.1%)")                 # what the review said is what came

    def test_no_share_of_the_refill_where_the_price_is_paid(self):
        """With the price for the whole payment nothing else is taken, also not of what fills the gas account up, and the form says so."""
        given, d = self.wallet(65, wl1=5)
        gas = C.Payer(keys.gas_secret(given.seed))
        low = int(d.js("async () => String((await tankOf(here(), me())).low)"))
        C.send(self.l.chain, gas, self.l.payer.address, value=self.l.balance(gas.address) - low)
        d.js("async () => { await look(here(), {all: true}); }")
        coins = self.l.balance(SHOP)
        self.swap(d, "3000", pay="USDC", get="ETH", options=("As the price",))
        self.assertEqual(self.fee_on_the_form(d), "1 wL1")
        _, facts = self.reviewed(d)
        self.assertEqual(facts["Service fee"], "1 wL1")
        self.assertIn("To the gas account", facts)
        d.press("Send")
        d.wait("Sent on Base")
        self.assertEqual((self.x.wl1.call("balanceOf", SHOP), self.x.usdc.call("balanceOf", SHOP), self.l.balance(SHOP)), (COIN, 0, coins))

    def test_another_way_to_pay_the_fee_shows_at_once(self):
        """The form follows the choice at once."""
        _, d = self.wallet(66, wl1=5)
        self.swap(d, "3000", pay="USDC", get="ETH")
        self.assertEqual(self.fee_on_the_form(d), "3 USDC (0.1%)")
        form = d.page.locator("#content")
        form.locator("summary", has_text="Options").click()
        for way, fee in (("As the price", "1 wL1"), ("As a share", "3 USDC (0.1%)"), ("As the price", "1 wL1"), ("The lower maximum", "3 USDC (0.1%)")):
            form.locator(".pick", has_text=way).click()
            self.assertEqual(self.fee_on_the_form(d), fee, way)

    def test_too_much_is_said_and_stays(self):
        """All of a token leaves nothing for the fee. The page says so until something changes, and one press takes the most that goes."""
        given, d = self.wallet(67, usdc=3_000)
        self.swap(d, "3000", pay="USDC", get="ETH")
        form, words = d.page.locator("#content"), "The wallet has 3,000 USDC, and the service fee comes on top."
        form.locator("#review").click()
        form.get_by_text(words).wait_for()
        d.js("() => { redraw(); return look(); }")                                                           # neither a look at the network nor a new price wipes it off
        d.still()
        d.page.wait_for_timeout(1500)
        self.assertEqual(form.get_by_text(words).count(), 1)
        form.get_by_role("button", name="Swap the most that you can").click()
        form.get_by_text(words).wait_for(state="detached")
        self.assertEqual(form.locator("#swap-amount").input_value(), "2997.002998")                         # with 0.1% of it on top that is 3,000, to the last unit
        form.locator(".rate .tag").wait_for()
        _, facts = self.reviewed(d)
        self.assertEqual(facts["Service fee"], "2.997002 USDC (0.1%)")
        d.press("Send")
        d.wait("Sent on Base")
        self.assertEqual((self.x.usdc.call("balanceOf", given.address), self.x.usdc.call("balanceOf", SHOP)), (0, 2_997_002))

    # ---- the page

    def test_the_page_without_a_wallet(self):
        """Swap is in the menu right after Keys. Its page shows prices before there is a wallet, and offers to create one instead of the review."""
        d = self.device({BASE: self.l.node})
        d.js("id => switchTo(id)", BASE)
        d.js("c => { D.networks.find(n => n.id === 8453).swap = c; }", {**self.x.config(v4=True, pancake=True), "hubs": [self.x.weth.address, self.x.usdc.address]})
        self.assertEqual(d.page.locator("nav[aria-label=Main] a").all_inner_texts()[:3], ["Home", "Keys", "Swap"])
        d.page.locator("nav[aria-label=Main] a", has_text="Swap").click()
        form = d.page.locator("#content")
        form.locator("#swap-amount").fill("0.5")
        form.locator(".rate .tag").wait_for()
        self.assertIn("Uniswap v4 · 0.05%", form.locator(".rate").inner_text())
        self.assertEqual(form.locator("#review").count(), 0)
        form.get_by_role("button", name="Create wallet", exact=True).click()
        d.wait("Subject to security audit. Use test amounts only.")

    def test_a_network_without_an_exchange_hands_over_to_base(self):
        """On GenesisL1 the page goes to Base, says why, and offers wL1, which is L1 there."""
        d = self.device({BASE: self.l.node})
        d.page.locator("nav[aria-label=Main] a", has_text="Swap").click()
        d.page.get_by_text("GenesisL1 has no exchange, so this swap is on Base.").wait_for()
        self.assertEqual(d.js("() => here().id"), BASE)
        self.assertEqual(d.page.get_by_label(re.compile("^Token to get: ")).locator("b").inner_text(), "wL1")
        d.page.get_by_role("button", name="Back to GenesisL1").click()
        d.page.get_by_text("There is no exchange on GenesisL1 in this wallet.").wait_for()
        self.assertEqual(d.js("() => here().id"), 29)


class Pages(unittest.TestCase):
    def test_every_name_once(self):
        """All parts of a page are one script, so a second function of the same name replaces the first without a word. The first build of the swap had a pairOf of its own,
        and the activation of a new daily key used it instead of its own one."""
        import make_page
        for page, parts in make_page.PARTS.items():
            text = "\n".join((ROOT / "page" / folder / f"{part}.js").read_text() for folder, part in [*(("shared", s) for s in make_page.SHARED), *((page, s) for s in parts)])
            names = re.findall(r"^(?:async function|function|const|let|class) ([A-Za-z0-9_$]+)", text, re.M)
            self.assertEqual(sorted({n for n in names if names.count(n) > 1}), [], page)


if __name__ == "__main__":
    unittest.main()
