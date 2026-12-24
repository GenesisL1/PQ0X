# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The service fee, who may set it, and what else they can do: nothing. Everything here tries to take more, to surprise a signer, to make one pay in another token,
or to stop a payment."""
import functools
import json
import random
import unittest

from gas import usual
from lab import A, C, COIN, CREATOR, HOME, Helper, Interface, Lab, HELPERS, N, Node, ROOT, SHOP, W, backup, checksum, encode, fee_receiver, keccak256, lab, set_fee, to_bytes

BASE, DAY = 8453, 86400
WL1 = "0xE6522A891702Cd2E8CC2A5182638c9DA1DD44B22"
NETWORKS = json.loads((ROOT / "page" / "networks.json").read_text())
# The tokens that the pages offer for a price, as the GenesisL1 bridge (genesisl1.com/bridge.html, "View network contracts") and Circle
# (developers.circle.com/stablecoins/usdc-contract-addresses) listed them on 21 December 2026. The contract knows wL1 for the fee that it begins with.
BRIDGE = {8453: WL1, 4663: "0x48b14dC92A5EedC83270046FAfE4Ab0044e33F4E", 5042: "0x48b14dC92A5EedC83270046FAfE4Ab0044e33F4E"}
EVERYWHERE_ELSE = "0xb7eD2A9fcEeB07eA8a933a9227bA3d7D0C534b85"
CIRCLE = {1: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", 8453: "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", 137: "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359",
          42161: "0xaf88d065e77c8cC2239327C5EDb3A432268e5831", 10: "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", 43114: "0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E",
          143: "0x754704Bc059F8C67012fEd69BC8A327a5aafb603", 5042: "0x3600000000000000000000000000000000000000", 11155111: "0x1c7D4B196Cb0C7B01d743Fbc6116a902379C7238"}


@functools.lru_cache(None)
def base():
    """A chain with the number of Base and a token where wL1 is."""
    some = lab()
    return Lab(BASE, {WL1: some.chain.code(some.deploy("Picky").address)})


def fresh(n):
    return checksum(keccak256(b"public fee recipient %d" % n)[12:])


def fee_call(rate=0, price=0, token=None):
    """A fee with a price is in wL1, unless another token is named."""
    return A.PQ0X.call("setServiceFee", rate, (WL1 if price else A.ZERO) if token is None else token, price)


def name_call(to):
    return A.PQ0X.call("setFeeReceiver", to)


def events(receipt):
    """What PQ0X itself has said in a transaction."""
    return [A.PQ0X.event(x) for x in receipt["logs"] if checksum(x["address"]) == HOME.kernel]


class Fee(unittest.TestCase):
    """A chain where somebody else has installed PQ0X and the creator has named itself, so it begins without a fee."""

    def setUp(self):
        self.l = base()
        self.addCleanup(self.l.node.b.revert_to_snapshot, self.l.node.b.take_snapshot())
        self.wl1 = Helper(self.l, WL1, Interface(HELPERS["Picky"]["abi"]))
        self.creator(name_call(CREATOR.address))

    def creator(self, data):
        return C.send(self.l.chain, CREATOR, HOME.kernel, data)

    def announce(self, to=SHOP, rate=0, price=0, wait=True, token=None):
        said = next(x for x in events(set_fee(self.l, to, rate, (WL1 if price else A.ZERO) if token is None else token, price)) if x[0] == "FeeChanged")
        start = A.PQ0X.result("serviceFee", self.l.chain.call(HOME.kernel, A.PQ0X.call("serviceFee")))[2]
        token = (WL1 if price else A.ZERO) if token is None else token
        self.assertEqual(said, ("FeeChanged", {"rate": rate, "token": token, "price": price, "start": start}))      # everybody can follow it
        self.assertEqual(self.gets(), to)
        if wait:
            self.l.later(DAY + 5)

    def refusal(self, *fee, by=None, l=None, to=None, token=None):
        """The contract's reason for refusing this fee, or None. Without `by` the one who may set it now asks. One address stands for the wish to give the fee to it."""
        l = l or self.l
        try:
            l.chain.call(to or HOME.kernel, name_call(*fee) if isinstance(fee[0], str) else fee_call(*fee, token=token), by or fee_receiver(l.chain))
        except C.RpcError as e:
            return (A.PQ0X.error(e.data) or ["reverted"])[0]
        return None

    def now(self):
        """(the fee now, the announced one, how many hours until that one starts), each fee as (share, price)"""
        a, b, start = A.PQ0X.result("serviceFee", self.l.chain.call(HOME.kernel, A.PQ0X.call("serviceFee")))
        self.assertEqual(a[0], b[0])                                                    # one address gets both
        return (a[1], a[3]), (b[1], b[3]), max(0, round((start - self.l.chain.now()) / 3600))

    def gets(self):
        return fee_receiver(self.l.chain)

    def at_second(self, at):
        """Set the clock of the chain so that a call sees exactly this time. It is a second behind the block."""
        self.l.later(at - self.l.chain.now())
        self.assertEqual(int(self.l.node.eth_call({"data": "0x4260005260206000f3"}, "latest"), 16), at)

    # ------------------------------------------------------------- the fee that it begins with

    def fresh_chain(self, chain_id, token=None, code=None):
        """A chain where the creator has reserved its place and nobody has installed PQ0X yet."""
        node = Node(chain_id, {token: code or lab().chain.code(lab().deploy("Picky").address)} if token else None)
        chain, rich = C.Chain(request=node), C.Payer(node.rich.to_bytes())
        chain.node = node
        C.send(chain, rich, CREATOR.address, value=COIN)
        HOME.create_deployer(chain, CREATOR)
        return chain, rich

    def test_the_fee_from_the_beginning(self):
        """If the creator installs PQ0X, the fee is there with it: 0.1%, or 1 wL1 where the bridge of GenesisL1 has it, for the creator. No second transaction, no waiting. The list of networks and the contract
        have the same addresses, and GenesisL1 has no fee."""
        for n in [*NETWORKS, {"id": 10143, "name": "a chain that is not in the list"}]:
            if n.get("stop"):
                continue
            with self.subTest(n["name"]):
                chain, _ = self.fresh_chain(n["id"], n.get("wl1"))
                receipt = HOME.install(chain, CREATOR)["PQ0X"]
                fee, start = (A.ZERO, 0, A.ZERO, 0) if n["id"] == 29 else (CREATOR.address, 10, n.get("wl1", A.ZERO), COIN if n.get("wl1") else 0), int(chain.rpc("eth_getBlockByNumber", receipt["blockNumber"], False)["timestamp"], 16)
                now, coming, begins = A.PQ0X.result("serviceFee", chain.call(HOME.kernel, A.PQ0X.call("serviceFee")))
                self.assertEqual([[checksum(x[0]), x[1], checksum(x[2]), x[3]] for x in (now, coming)], [list(fee)] * 2)
                self.assertEqual(begins, 0)
                self.assertEqual(events(receipt), [] if n["id"] == 29 else [("FeeReceiverChanged", {"from": A.ZERO, "to": CREATOR.address}), ("FeeChanged", {"rate": 10, "token": fee[2], "price": fee[3], "start": start})])

    def test_the_first_payment_pays_it(self):
        """Nobody has to wait for the first fee, and the creator passes it on in the same minute."""
        l = Lab.__new__(Lab)
        l.chain, l.payer = self.fresh_chain(BASE, WL1)
        l.node, l.id = l.chain.node, BASE
        HOME.install(l.chain, CREATOR)
        a, d = l.account(tag=b"first")
        a.submit(l.payer, a.spend_request(d, [W.call(fresh(40), COIN)]))
        C.send(l.chain, CREATOR, HOME.kernel, name_call(SHOP))
        had = l.balance(CREATOR.address)
        a.submit(l.payer, a.spend_request(d, [W.call(fresh(40), COIN)]))
        self.assertEqual((l.balance(fresh(40)), l.balance(SHOP), l.balance(CREATOR.address)), (2 * COIN, COIN // 1000, had))
        wl1 = Helper(l, WL1, Interface(HELPERS["Picky"]["abi"]))
        wl1.send("mint", a.address, COIN)
        a.submit(l.payer, a.spend_request(d, [W.call(fresh(40), COIN)], fee_as_price=True))
        self.assertEqual((wl1.call("balanceOf", SHOP), l.balance(SHOP)), (COIN, COIN // 1000))

    def test_no_price_without_the_token(self):
        """Where there is nothing at the address of wL1, or something else, the share stands alone. PQ0X comes there all the same."""
        some = lab()
        for code in (None, some.chain.code(some.deploy("Dollar", 6).address), some.chain.code(some.deploy("Meter").address), some.chain.code(some.deploy("Dollar", 19).address)):
            chain, _ = self.fresh_chain(BASE, WL1 if code else None, code)
            HOME.install(chain, CREATOR)
            now = A.PQ0X.result("serviceFee", chain.call(HOME.kernel, A.PQ0X.call("serviceFee")))[0]
            self.assertEqual((checksum(now[0]), now[1], checksum(now[2]), now[3]), (CREATOR.address, 10, A.ZERO, 0))

    def test_somebody_else_installs(self):
        """Anybody can bring PQ0X to a chain that the creator has reserved, at the same addresses. Then nobody gets a fee, and only the creator can name who does. That one announces the first fee, a day ahead."""
        chain, rich = self.fresh_chain(BASE, WL1)
        receipt = HOME.install(chain, rich)["PQ0X"]
        ask = lambda: A.PQ0X.result("serviceFee", chain.call(HOME.kernel, A.PQ0X.call("serviceFee")))  # noqa: E731
        self.assertEqual((events(receipt), [[checksum(x[0]), x[1], checksum(x[2]), x[3]] for x in ask()[:2]], ask()[2]), ([], [[A.ZERO, 0, A.ZERO, 0]] * 2, 0))
        l = Lab.__new__(Lab)
        l.chain, l.id = chain, BASE
        for by in (rich.address, SHOP, HOME.kernel, HOME.deployer, A.ZERO):
            self.assertEqual([self.refusal(SHOP, by=by, l=l), self.refusal(10, 0, by=by, l=l)], ["NotFeeReceiver"] * 2, by)
        self.assertEqual(self.refusal(10, 0, by=CREATOR.address, l=l), "NotFeeReceiver")                        # first somebody who gets it
        for nobody in (A.ZERO, HOME.kernel, HOME.deployer, HOME.checker):
            self.assertEqual(self.refusal(nobody, by=CREATOR.address, l=l), "InvalidTerms")
        said = events(C.send(chain, CREATOR, HOME.kernel, name_call(rich.address)))
        self.assertEqual(said, [("FeeReceiverChanged", {"from": A.ZERO, "to": rich.address})])
        self.assertEqual(self.refusal(SHOP, by=CREATOR.address, l=l), "NotFeeReceiver")
        C.send(chain, rich, HOME.kernel, fee_call(10, COIN))
        now, coming, start = ask()
        self.assertEqual((now[1], coming[1], coming[3], checksum(coming[0])), (0, 10, COIN, rich.address))
        self.assertGreater(start, chain.now() + DAY - 60)

    def test_who_counts_as_the_one_who_installs(self):
        """The one who has signed the transaction. A contract in between changes nothing, and nobody can put itself in the creator's place with one."""
        code = "36600080376000600036600034" + "73" + HOME.deployer[2:] + "5af16000523d600060203e3d60200160" + "00f3"          # passes everything on to the deployer
        for payer in (CREATOR, None):
            chain, rich = self.fresh_chain(BASE, WL1)
            relay = checksum(keccak256(b"\xff", to_bytes(HOME.deployer), bytes([3]) * 32, keccak256(init := to_bytes("0x60%02x80600b6000396000f3" % (len(code) // 2) + code)))[12:])
            C.send(chain, rich, HOME.deployer, bytes([3]) * 32 + init)
            self.assertEqual(chain.code(relay).hex(), code.lower())
            C.send(chain, payer or rich, relay, bytes(32) + HOME.init, gas=12_000_000)
            self.assertTrue(HOME.state(chain, "PQ0X"))
            self.assertEqual(fee_receiver(chain), CREATOR.address if payer else A.ZERO)

    # -------------------------------------------------------- who may set it, and how high

    def test_only_within_the_limits(self):
        for fee in ((0, 0), (1, 0), (50, 10 * COIN), (0, 1), (50, 0)):
            self.assertIsNone(self.refusal(*fee))
        for fee in ((51, 0), (65535, 0), (0, 10 * COIN + 1), (50, (1 << 96) - 1)):
            self.assertEqual(self.refusal(*fee), "InvalidTerms", fee)
        self.assertIsNone(self.refusal(SHOP))
        for nobody in (A.ZERO, HOME.kernel, HOME.deployer, HOME.checker):               # nobody could use what comes there, or pass the fee on again
            self.assertEqual(self.refusal(nobody), "InvalidTerms", nobody)
        a, _ = self.l.account(tag=b"fee owner")
        for who in (self.l.payer.address, self.l.stranger.address, SHOP, a.address, HOME.kernel, HOME.deployer, A.ZERO):
            self.assertEqual([self.refusal(1, 0, by=who), self.refusal(SHOP, by=who)], ["NotFeeReceiver"] * 2)
        for who in (CREATOR.address, a.address, A.ZERO):
            self.assertEqual([self.refusal(1, 0, to=a.address, by=who), self.refusal(SHOP, to=a.address, by=who)], ["NotFeeReceiver"] * 2)          # an account has no fee of its own
        other = Lab(1)
        C.send(other.chain, CREATOR, HOME.kernel, name_call(CREATOR.address))
        self.assertEqual(self.refusal(0, 1, l=other), "InvalidTerms")                   # no price in a token that is not there
        self.assertIsNone(self.refusal(50, 0, l=other))

    def test_a_new_receiver_at_once(self):
        """Whoever gets the fee names another one, and that is done with the same transaction: the next fee goes there, and the old one has no say any more. The amount of the fee stays, and so does a change of it that
        is on its way. The creator never gets the right back, whatever happens, so its key is worth nothing to a thief."""
        (a, da), (b, db) = self.l.account(tag=b"gets it"), self.l.account(tag=b"gets it next")
        by = lambda account, key, data: account.submit(self.l.payer, account.spend_request(key, [W.call(HOME.kernel, 0, data)]))
        may = lambda: [(self.refusal(7, 0, by=x) is None, self.refusal(fresh(31), by=x) is None) for x in (CREATOR.address, a.address, b.address)]
        yes, no = (True, True), (False, False)
        self.assertEqual((self.gets(), may()), (CREATOR.address, [yes, no, no]))
        self.creator(fee_call(10, 0))
        self.l.later(DAY + 5)
        self.assertEqual(events(self.creator(name_call(a.address))), [("FeeReceiverChanged", {"from": CREATOR.address, "to": a.address})])
        self.assertEqual((self.gets(), may(), self.now()), (a.address, [no, yes, no], ((10, 0), (10, 0), 0)))
        c, dc = self.l.account(tag=b"pays")
        got = lambda: [self.l.balance(x) for x in (CREATOR.address, a.address, b.address)]
        before = got()
        c.submit(self.l.payer, c.spend_request(dc, [W.call(fresh(32), COIN)]))
        self.assertEqual([x - y for x, y in zip(got(), before)], [0, COIN // 1000, 0])
        self.assertEqual(self.now()[2], 0)
        by(a, da, fee_call(20, COIN))                                                   # one ordinary signature of its daily key
        self.assertEqual((self.now(), may()), (((10, 0), (20, COIN), 24), [no, yes, no]))
        by(a, da, name_call(b.address))                                                 # in the middle of a change
        self.assertEqual((self.gets(), self.now(), may()), (b.address, ((10, 0), (20, COIN), 24), [no, no, yes]))
        before = got()
        c.submit(self.l.payer, c.spend_request(dc, [W.call(fresh(32), COIN)]))
        self.assertEqual([x - y for x, y in zip(got(), before)], [0, 0, COIN // 1000])  # the fee from before the change goes to the new one too
        self.l.later(DAY + 5)
        self.assertEqual((self.gets(), self.now(), may()), (b.address, ((20, COIN), (20, COIN), 0), [no, no, yes]))
        by(b, db, fee_call(0, 0))                                                       # a fee of nothing keeps its receiver
        self.l.later(400 * DAY)
        self.assertEqual((self.gets(), self.now(), may()), (b.address, ((0, 0), (0, 0), 0), [no, no, yes]))
        self.assertEqual([self.refusal(A.ZERO, by=x) for x in (CREATOR.address, a.address, b.address)], ["NotFeeReceiver", "NotFeeReceiver", "InvalidTerms"])      # there is no way back to nobody
        by(b, db, name_call(a.address))
        self.assertEqual(may(), [no, yes, no])

    def test_a_token_gets_no_fee(self):
        """Tokens that are sent to their own contract are lost, so neither the token of the price nor one that was it until now can be the receiver."""
        old, new = self.l.deploy("Dollar", 6).address, self.l.deploy("Dollar", 18).address
        self.assertIsNone(self.refusal(old))
        self.creator(fee_call(10, 1, old))
        self.assertEqual([self.refusal(old), self.refusal(new)], ["InvalidTerms", None])
        self.l.later(DAY + 5)
        self.creator(fee_call(10, 1, new))
        self.assertEqual([self.refusal(old), self.refusal(new)], ["InvalidTerms"] * 2)
        self.assertEqual(self.refusal(A.ZERO), "InvalidTerms")                          # and never nobody, also while both fees have a token

    def test_both_in_one_payment(self):
        """The receiver announces a fee and passes it on with one signature. The other way round the second call has no right any more, and nothing happens."""
        a, d = self.l.account(tag=b"both")
        self.creator(name_call(a.address))
        calls = [W.call(HOME.kernel, 0, fee_call(30, 0)), W.call(HOME.kernel, 0, name_call(SHOP))]
        with self.assertRaisesRegex(W.WalletError, "call 2 would fail"):
            a.spend_request(d, calls[::-1])
        a.submit(self.l.payer, a.spend_request(d, calls))
        self.assertEqual((self.gets(), self.now()[1]), (SHOP, (30, 0)))

    def test_the_level_high_and_a_frozen_account(self):
        """What an account asks for a payment, it asks for a new fee."""
        a, d = self.l.account(guarded=True, tag=b"high")
        self.announce(to=a.address, rate=10)
        r = a.spend_request(d, [W.call(HOME.kernel, 0, fee_call(0, 0))])
        self.assertEqual(self.l.refused(a, dict(r, guarded=False)), "InvalidKey")       # the daily key alone is not enough
        A.sign_with_backup(r, backup(2))
        frozen = a.freeze_request()
        A.sign_with_backup(frozen, backup(1))
        mark = self.l.node.b.take_snapshot()
        a.submit(self.l.payer, frozen)
        self.assertEqual(self.l.refused(a, r), "Frozen")
        self.l.node.b.revert_to_snapshot(mark)
        a.submit(self.l.payer, r)
        self.assertEqual(self.now(), ((10, 0), (0, 0), 24))

    def test_the_token_of_the_price(self):
        """Whoever gets the fee names it: a token with 1 to 18 decimals. The price stays within 10 whole units of it, and a payment pays it only in the token that it names."""
        six, other, many, plain = self.l.deploy("Dollar", 6), self.l.deploy("Dollar", 18), self.l.deploy("Dollar", 19), self.l.deploy("Meter")
        for token, price, answer in ((six.address, 10 ** 7, None), (six.address, 10 ** 7 + 1, "InvalidTerms"), (WL1, 10 * COIN, None), (other.address, 10 * COIN + 1, "InvalidTerms"),
                                     (many.address, 1, "InvalidTerms"), (plain.address, 1, "InvalidTerms"), (fresh(20), 1, "InvalidTerms"), (A.ZERO, 1, "InvalidTerms"), (six.address, 0, "InvalidTerms")):
            self.assertEqual(self.refusal(50, price, token=token), answer, (token, price))
        a, d = self.l.account(tag=b"six")
        six.send("mint", a.address, 10 ** 8)
        self.announce(rate=50, price=5 * 10 ** 6, token=six.address)
        r = a.spend_request(d, [W.call(fresh(21), COIN)], fee_as_price=True)
        self.assertEqual((r["terms"]["feeRate"], r["terms"]["feeToken"], r["terms"]["feePrice"], r["terms"]["feeUnit"]), (0, six.address, str(5 * 10 ** 6), ["USD", 6]))
        self.assertIn(f"Service fee at most 5,000,000 base units of token {six.address} for the whole payment. That is 5 USD if the token has 6 decimals", A.describe(r))
        for token in (WL1, A.ZERO, other.address):                                      # only the token that the payment names pays
            self.assertEqual(self.l.refused(a, a.sign({**r, "terms": {**r["terms"], "feeToken": token}}, d)), "InvalidTerms", token)
        a.submit(self.l.payer, r)
        self.assertEqual((six.call("balanceOf", SHOP), six.call("balanceOf", a.address), self.l.balance(SHOP)), (5 * 10 ** 6, 95 * 10 ** 6, 0))

    def test_a_new_token_for_the_price(self):
        """A new token is a change of the fee like any other, announced a day ahead. The programs offer no price for a payment that would expire after the token
        changes, and a payment that names the old token does not go through after that."""
        a, d = self.l.account(tag=b"new token")
        six = self.l.deploy("Dollar", 6)
        six.send("mint", a.address, 10 ** 8)
        self.wl1.send("mint", a.address, 10 * COIN)
        self.announce(rate=50, price=COIN)
        a.submit(self.l.payer, a.spend_request(d, [W.call(fresh(22), COIN)], fee_as_price=True))
        self.announce(rate=50, price=2 * 10 ** 6, token=six.address, wait=False)
        long = self.l.chain.now() + DAY + 600
        with self.assertRaisesRegex(W.WalletError, "the token of the price changes before this payment expires"):
            a.payment([W.call(fresh(22), COIN)], deadline=long, fee_as_price=True)
        r = a.payment([W.call(fresh(22), COIN)], deadline=long)                          # the share instead
        self.assertEqual((r["terms"]["feeRate"], r["terms"]["feeToken"], r["terms"]["feePrice"]), (50, A.ZERO, "0"))
        r["terms"].update(feeRate=0, feeToken=WL1, feePrice=str(COIN))                   # somebody who names the old token all the same
        a.sign(r, d)
        self.l.later(DAY + 5)
        self.assertEqual(self.l.refused(a, r), "InvalidTerms")
        a.submit(self.l.payer, a.spend_request(d, [W.call(fresh(22), COIN)], fee_as_price=True))
        self.assertEqual((self.wl1.call("balanceOf", SHOP), six.call("balanceOf", SHOP)), (COIN, 2 * 10 ** 6))

    def test_genesisl1_is_free_for_ever(self):
        """Whoever has installed it. Nobody gets a fee there, and nobody can name a receiver."""
        l, own = lab(), Lab.__new__(Lab)
        own.chain, _ = self.fresh_chain(29)
        HOME.install(own.chain, CREATOR)
        for x in (l, own):
            for by in (CREATOR.address, SHOP, A.ZERO):
                for wish in ((1, 0), (50, COIN), (0, 0), (SHOP,), (CREATOR.address,)):
                    self.assertEqual(self.refusal(*wish, l=x, by=by), "NotFeeReceiver")
        a, d = l.account(tag=b"free")
        r = a.spend_request(d, [W.call(fresh(1), COIN)])
        self.assertEqual((r["terms"]["feeRate"], r["terms"]["feePrice"]), (0, "0"))
        r["terms"].update(feeRate=50, feeToken=WL1, feePrice=str(10 * COIN))           # even a signer who accepts a fee pays none
        a.sign(r, d)
        a.submit(l.payer, r)
        self.assertEqual((l.balance(a.address), l.balance(fresh(1))), (4 * COIN, COIN))

    def test_the_tokens_that_the_pages_offer(self):
        """wL1 as the bridge lists it, and USDC as Circle does, in the form that shows typing mistakes."""
        self.assertNotIn("wL1", A.PQ0X.functions)
        for n in NETWORKS:
            if n["id"] in (29, 11155111):
                self.assertNotIn("wl1", n)
            elif "wl1" in n:
                self.assertEqual(n["wl1"], BRIDGE.get(n["id"], EVERYWHERE_ELSE), n["name"])
            self.assertEqual(n.get("usdc"), CIRCLE.get(n["id"]), n["name"])
            for token in (n.get("wl1"), n.get("usdc")):
                self.assertIn(token, (None, checksum(token or A.ZERO)), n["name"])

    def test_a_change_starts_a_day_later(self):
        none = (0, 0)
        self.assertEqual(self.now(), (none, none, 0))
        self.announce(rate=50, wait=False)
        self.assertEqual(self.now(), (none, (50, 0), 24))
        self.l.later(DAY // 2)
        self.announce(rate=20, price=COIN, wait=False)                                  # the new plan takes the place of the old one, and a day again
        self.assertEqual(self.now(), (none, (20, COIN), 24))
        self.l.later(DAY - 60)
        self.assertEqual(self.now()[0], none)
        self.l.later(120)
        self.assertEqual(self.now(), ((20, COIN), (20, COIN), 0))
        self.announce(rate=0, wait=False)                                               # also when it gets cheaper
        self.assertEqual(self.now(), ((20, COIN), none, 24))
        self.announce(rate=50, wait=False)
        start = A.PQ0X.result("serviceFee", self.l.chain.call(HOME.kernel, A.PQ0X.call("serviceFee")))[2]
        for at, fee in ((start - 1, (20, COIN)), (start, (50, 0)), (start + DAY, (50, 0))):              # to the second
            mark = self.l.node.b.take_snapshot()
            self.at_second(at)
            self.assertEqual(self.now()[0], fee)
            self.l.node.b.revert_to_snapshot(mark)
        for at, before in ((start - 2, (20, COIN)), (start - 1, (50, 0)), (start, (50, 0))):            # what is in force stays in force until a further change starts. The block is a second later: the second one is the first with the new fee
            mark = self.l.node.b.take_snapshot()
            self.at_second(at)
            self.announce(rate=5, wait=False)
            self.assertEqual(self.now(), (before, (5, 0), 24))
            self.l.node.b.revert_to_snapshot(mark)

    # ---------------------------------------------------------------- what a payment costs

    def test_a_share_of_coins_and_tokens(self):
        a, d = self.l.account(tag=b"share")
        token, to = self.l.deploy("Token", 0), fresh(2)
        token.send("mint", a.address, 10 ** 9)
        self.announce(rate=10)
        r = a.spend_request(d, [W.call(to, COIN), W.token_call(token.address, to, 500_000_000)])
        self.assertEqual((r["terms"]["feeRate"], r["terms"]["feePrice"]), (10, "0"))
        self.assertIn("Service fee at most 0.1% of the coins and tokens that it sends, on top of them", A.describe(r))
        a.submit(self.l.payer, r)
        self.assertEqual((self.l.balance(to), self.l.balance(SHOP), self.l.balance(a.address)), (COIN, COIN // 1000, 4 * COIN - COIN // 1000))
        self.assertEqual([token.call("balanceOf", x) for x in (to, SHOP, a.address)], [500_000_000, 500_000, 499_500_000])

    def test_small_amounts_round_down(self):
        a, d = self.l.account(tag=b"small")
        self.announce(rate=50)
        a.submit(self.l.payer, a.spend_request(d, [W.call(fresh(3), 199), W.call(fresh(3), 200), W.call(fresh(3), 10_399)]))
        self.assertEqual((self.l.balance(fresh(3)), self.l.balance(SHOP)), (199 + 200 + 10_399, 0 + 1 + 51))

    def test_what_is_free(self):
        a, d = self.l.account(tag=b"free things")
        nft, kitty, token, meter = self.l.deploy("Nft"), self.l.deploy("Kitty"), self.l.deploy("Token", 0), self.l.deploy("Meter")
        nft.send("mint", a.address, 5)
        token.send("mint", a.address, 10 ** 6)
        for n in (2000, 10):                                                            # 0.5% of number 2000 is number 10
            kitty.send("mint", a.address, n)
        self.announce(rate=50)
        a.submit(self.l.payer, a.spend_request(d, [W.nft_call(nft.address, a.address, fresh(4), 5), W.call(kitty.address, 0, kitty.data("transfer", fresh(4), 2000)),
                                                   W.call(token.address, 0, token.data("approve", fresh(4), 10 ** 6)), W.call(meter.address, 0, meter.data("tick"))]))
        self.assertEqual((nft.call("ownerOf", 5), kitty.call("ownerOf", 2000), kitty.call("ownerOf", 10)), (fresh(4), fresh(4), a.address))
        self.assertEqual((self.l.balance(SHOP), self.l.balance(a.address)), (0, 5 * COIN))
        self.assertEqual((token.call("balanceOf", SHOP), token.call("balanceOf", a.address)), (0, 10 ** 6))      # a permission is no transfer

    def test_only_a_token_that_names_its_decimals_pays(self):
        """Some old collections have transfer(address,uint256) too, and there half a percent of number 2000 is somebody's number 10."""
        a, d = self.l.account(tag=b"odd kitties")
        self.announce(rate=50)
        for kind in (0, 1, 2):
            with self.subTest(kind):
                kitty = self.l.deploy("OddKitty", kind)
                for n in (2000, 10):
                    kitty.send("mint", a.address, n)
                a.submit(self.l.payer, a.spend_request(d, [W.call(kitty.address, 0, kitty.data("transfer", fresh(4), 2000))]))
                self.assertEqual((kitty.call("ownerOf", 2000), kitty.call("ownerOf", 10)), (fresh(4), a.address))

    def test_calls_that_only_look_like_a_transfer(self):
        """Too little data, a number that is too large to count with, and a contract that is no token. The fee does not get in their way."""
        a, d = self.l.account(tag=b"odd")
        nothing = self.l.put(bytes.fromhex("60018060" + "0b6000396000f3" + "00"), bytes([7]) * 32)                # a contract that takes every call and says nothing
        self.assertEqual(self.l.chain.code(nothing), bytes(1))
        self.announce(rate=50)
        a.submit(self.l.payer, a.spend_request(d, [W.call(nothing, 0, "0xa9059cbb"), W.call(nothing, 0, "0xa9059cbb" + "11" * 63), W.token_call(nothing, fresh(4), (1 << 256) - 1)]))
        self.assertEqual((a.status()["nonce"], self.l.balance(SHOP)), (1, 0))

    def test_a_price_instead(self):
        a, d = self.l.account(tag=b"price")
        token = self.l.deploy("Token", 0)
        token.send("mint", a.address, 10 ** 6)
        self.announce(rate=50)
        with self.assertRaisesRegex(W.WalletError, "cannot be paid as a price here"):
            a.payment([W.call(fresh(5), 1)], fee_as_price=True)
        self.announce(rate=50, price=3 * COIN)
        calls = [W.call(fresh(5), COIN), W.token_call(token.address, fresh(5), 10 ** 5), W.call(fresh(5), COIN)]
        with self.assertRaisesRegex(W.WalletError, "the service fee is 3 wL1, and the wallet has 0 wL1"):
            a.payment(calls, fee_as_price=True)
        a._enough_for_price = lambda *x: None                                           # somebody who signs it all the same
        r = a.spend_request(d, calls, fee_as_price=True)
        del a._enough_for_price
        self.assertEqual((r["terms"]["feeRate"], r["terms"]["feeToken"], r["terms"]["feePrice"]), (0, WL1, str(3 * COIN)))
        self.assertIn(f"Service fee at most 3,000,000,000,000,000,000 base units of token {WL1} for the whole payment. That is 3 wL1 if the token has 18 decimals", A.describe(r))
        self.assertEqual(self.l.refused(a, r), "InvalidTerms")                          # it has no wL1
        self.wl1.send("mint", a.address, 4 * COIN)
        a.submit(self.l.payer, r)
        self.assertEqual((self.wl1.call("balanceOf", SHOP), self.wl1.call("balanceOf", a.address)), (3 * COIN, COIN))
        self.assertEqual((self.l.balance(SHOP), token.call("balanceOf", SHOP), self.l.balance(a.address)), (0, 0, 3 * COIN))
        self.wl1.send("mint", a.address, 5 * COIN)                                      # 6 now, and the price comes on top of what is sent of it
        send = lambda n: a.payment([W.token_call(self.wl1.address, fresh(5), n)], fee_as_price=True)
        send(3 * COIN)
        with self.assertRaisesRegex(W.WalletError, "3 wL1 on top of what you send, and the wallet has 6"):
            send(3 * COIN + 1)

    def test_too_little_is_said_before_signing(self):
        """The fee and the gas come on top of what is sent. The program finds out before the daily key signs."""
        a, d = self.l.account(tag=b"too little")                                        # it has 5 coins
        token, who = self.l.deploy("Token", 0), {"submitter": self.l.payer.address, "price": 10 ** 13}
        token.send("mint", a.address, 1000)
        coins = lambda n, **terms: a.payment([W.call(fresh(11), n)], **terms)
        tokens = lambda *n: a.payment([W.token_call(token.address, fresh(11), x) for x in n])
        self.announce(rate=50)
        most = next(n for n in range(5 * COIN * 10000 // 10050 + 2, 0, -1) if n + W.share(n, 50) <= 5 * COIN)
        for fine in (coins(most), tokens(996), tokens(500, 496)):                       # 996 and 4 for the fee
            a.enough(fine)
        for r, words in ((coins(most + 1), "this takes .* ETH with the service fee, and the account has 5"), (coins(COIN, **who), "this takes .* ETH with the service fee, and the account has 5"),
                         (tokens(997), "this takes 0.001001 of the token .* with the service fee, and the account has 0.001"), (tokens(500, 497), "this takes 0.001001 of the token")):
            with self.assertRaisesRegex(W.WalletError, words):
                a.enough(r)
        a.submit(self.l.payer, a.sign(tokens(500, 496), d))
        a.submit(self.l.payer, a.sign(coins(most), d))                                  # all that it has, and it goes through
        self.assertLessEqual(self.l.balance(a.address), 1)
        self.assertEqual((self.l.balance(fresh(11)), token.call("balanceOf", a.address), token.call("balanceOf", fresh(11))), (most, 0, 996))
        self.announce(rate=0)
        self.l.pay(a.address, 5 * COIN)
        a.enough(coins(5 * COIN))
        with self.assertRaisesRegex(W.WalletError, "with the gas, and the account has 5"):
            a.enough(coins(5 * COIN, **who))

    def test_never_more_than_the_signer_accepts(self):
        a, d = self.l.account(tag=b"accept")
        self.wl1.send("mint", a.address, 50 * COIN)
        self.announce(rate=20, price=2 * COIN)
        for terms, fine in (({"feeRate": 19}, False), ({"feeRate": 0}, False), ({"feeRate": 0, "feeToken": WL1, "feePrice": str(2 * COIN - 1)}, False),
                            ({"feeRate": 50, "feeToken": WL1, "feePrice": "1"}, False), ({"feeRate": 0, "feeToken": A.ZERO, "feePrice": str(10 * COIN)}, False),
                            ({"feeRate": 0, "feeToken": SHOP, "feePrice": str(10 * COIN)}, False), ({"feeRate": 50}, True), ({"feeRate": 0, "feeToken": WL1, "feePrice": str(10 * COIN)}, True)):
            mark, r = self.l.node.b.take_snapshot(), a.payment([W.call(fresh(6), COIN)])
            r["terms"].update(terms)
            a.sign(r, d)
            self.assertEqual(self.l.refused(a, r), None if fine else "InvalidTerms", terms)
            got = self.l.balance(SHOP), self.wl1.call("balanceOf", SHOP)                # what is taken is the fee of the day, not what was accepted
            self.assertEqual(got, (0, 0) if not fine else (0, 2 * COIN) if "feePrice" in terms else (COIN // 500, 0), terms)
            self.l.node.b.revert_to_snapshot(mark)

    def test_no_way_around_the_share(self):
        """Who accepts a price where none is offered pays the share like everybody else."""
        a, d = self.l.account(tag=b"around")
        self.wl1.send("mint", a.address, 50 * COIN)
        self.announce(rate=50)
        for rate, answer in ((0, "InvalidTerms"), (50, None)):
            r = a.payment([W.call(fresh(16), COIN)])
            r["terms"].update(feeRate=rate, feeToken=WL1, feePrice=str(10 * COIN))
            self.assertEqual(self.l.refused(a, a.sign(r, d)), answer)
        self.assertEqual((self.l.balance(SHOP), self.wl1.call("balanceOf", SHOP)), (COIN // 200, 0))

    def test_a_signed_payment_is_safe_from_changes(self):
        """Whoever gets the fee answers every payment with another one, and none of them is stopped or gets dearer."""
        a, d = self.l.account(tag=b"race", fund=50)
        self.announce(rate=5)
        for n, rate in enumerate((50, 0, 50)):
            r = a.payment([W.call(fresh(7), COIN)], deadline=self.l.chain.now() + DAY - 60)
            a.sign(r, d)
            before = self.l.balance(SHOP)
            self.announce(rate=rate, wait=False)
            self.l.later(DAY - 600)                                                     # nearly until it expires
            a.submit(self.l.payer, r)
            self.assertEqual(self.l.balance(SHOP) - before, COIN // 2000)
        self.l.later(3600)
        self.assertEqual(a.service_fee(), (50, A.ZERO, 0))

    def test_an_announced_fee_is_signed_in_time(self):
        a, d = self.l.account(tag=b"ahead")
        self.announce(rate=30, wait=False)
        soon, late = self.l.chain.now() + 3600, self.l.chain.now() + DAY + 60
        self.assertEqual((a.service_fee(soon), a.service_fee(late), a.service_fee()), ((0, A.ZERO, 0), (30, A.ZERO, 0), (0, A.ZERO, 0)))
        r = a.payment([W.call(fresh(8), COIN)], deadline=late)
        a.sign(r, d)
        self.l.later(DAY + 5)
        with self.assertRaisesRegex(W.WalletError, "higher now than this request accepts"):
            a.check({**r, "terms": {**r["terms"], "feeRate": 29}})
        a.submit(self.l.payer, r)
        self.assertEqual(self.l.balance(SHOP), COIN * 3 // 1000)

    def test_the_gas_figure_with_a_fee(self):
        a, d = self.l.account(tag=b"fee gas")
        token = self.l.deploy("Token", 0)
        token.send("mint", a.address, 10 ** 9)
        self.wl1.send("mint", a.address, 50 * COIN)
        self.announce(rate=50, price=COIN)
        for at in (fresh(9), SHOP):
            self.l.pay(at, 1)
        for calls, wl1 in (([W.call(fresh(9), COIN)], False), ([W.token_call(token.address, fresh(9), 10 ** 6)], False), ([W.call(fresh(9), 5)], True)):
            r = a.payment(calls, submitter=self.l.payer.address, price=self.l.chain.fees()[1], fee_as_price=wl1)
            likely, offered = a.gas(r)
            a.sign(r, d)
            inside = usual(self.l, a, r)
            receipt = a.submit(self.l.payer, r)
            used = int(receipt["gasUsed"], 16)
            self.assertAlmostEqual(likely / usual(self.l, a, r, (inside, used)), 1, delta=.04)
            self.assertGreater(offered, used * 1.2)

    def test_a_token_that_is_slow_to_answer(self):
        """On Monad USDC takes 35,022 gas to name its decimals. A token gets 200,000 for it, so it pays its share there, and a price can be in it."""
        a, d = self.l.account(tag=b"slow")
        for cost in (35_022, 190_000):
            with self.subTest(cost):
                slow = self.l.deploy("Slow", cost, False)
                slow.send("mint", a.address, 10 ** 6, gas=100_000)
                self.announce(rate=50, price=10 * 10 ** 6, token=slow.address)                      # 10 of them at most, so the contract has read the decimals
                self.assertEqual(self.refusal(50, 10 * 10 ** 6 + 1, token=slow.address), "InvalidTerms")
                before = slow.call("balanceOf", SHOP)
                a.submit(self.l.payer, a.spend_request(d, [W.token_call(slow.address, fresh(17), 10 ** 5)]))
                self.assertEqual(slow.call("balanceOf", SHOP) - before, 500)

    def test_no_amount_of_gas_leaves_the_share_out(self):
        """Whoever sends a payment chooses how much gas it gets. With every amount the payment fails as a whole, or the share of coins and tokens arrives with it."""
        a, d = self.l.account(tag=b"left out")
        slow = self.l.deploy("Slow", 190_000, False)
        slow.send("mint", a.address, 10 ** 6, gas=100_000)
        self.announce(rate=50)
        r = a.spend_request(d, [dict(W.token_call(slow.address, fresh(18), 10 ** 5), minGas=2300), dict(W.call(fresh(18), COIN), minGas=2300)])
        data, snapshot, seen = a.data(r), self.l.node.b.take_snapshot(), []
        for gas in range(900_000, 1_900_000, 20_000):
            why = self.l.refused(a, data, gas=gas)
            seen.append(why)
            if why is None:
                self.assertEqual((slow.call("balanceOf", SHOP), self.l.balance(SHOP)), (500, COIN // 200), gas)
            self.l.node.b.revert_to_snapshot(snapshot)
        self.assertTrue(seen[-1] is None and seen[0] is not None)

    # ------------------------------------------------------------------ nobody in the way

    def test_a_receiver_that_a_token_calls(self):
        """Some tokens call the one who receives them. If somebody names a contract that uses up all the gas then, a payment gets dearer by a million gas at most, and goes on.
        So such a receiver cannot stop payments of those tokens."""
        a, d = self.l.account(tag=b"called")
        token, greedy = self.l.deploy("Slow", 0, True), self.l.deploy("Greedy").address
        token.send("mint", a.address, 10 ** 6)
        for to, gas in ((SHOP, 1_050_000), (greedy, 2_050_000)):
            self.announce(to=to, rate=50)
            receipt = a.submit(self.l.payer, a.spend_request(d, [W.token_call(token.address, fresh(19), 10 ** 5)]))
            self.assertLess(int(receipt["gasUsed"], 16), gas)
        self.assertEqual(token.call("balanceOf", fresh(19)), 2 * 10 ** 5)

    def test_receivers_that_get_in_the_way(self):
        """A contract that refuses coins, one that uses up all the gas, and one that sends another payment of the same account in the middle of this one."""
        a, d = self.l.account(tag=b"stubborn", fund=20)
        caller, status = self.l.deploy("Caller"), a.status()
        a._open = lambda: {**status, "nonce": 1}                                        # a request that fits at the moment when the fee is paid
        inner = a.spend_request(d, [dict(W.call(fresh(10), COIN), minGas=50_000)], deadline=self.l.chain.now() + 10 * DAY)
        inner["terms"]["feeRate"] = 50
        a.sign(inner, d)
        del a._open
        caller.send("load", self.l.put(bytes.fromhex("61%04x80600a3d393df3" % len(a.data(inner))) + a.data(inner), bytes(32)))
        for name, gets in (("Refuser", 0), ("Burner", 0), ("Caller", COIN // 200)):
            at, mark = self.l.deploy(name).address, self.l.node.b.take_snapshot()
            self.announce(to=at, rate=50)
            receipt = a.submit(self.l.payer, a.spend_request(d, [W.call(fresh(11), COIN)]))
            self.assertLess(int(receipt["gasUsed"], 16), 1_200_000, name)               # and none of them can make a payment expensive
            self.assertEqual((self.l.balance(at), self.l.balance(fresh(11))), (gets, COIN), name)
            if name != "Caller":
                self.l.node.b.revert_to_snapshot(mark)
        self.assertEqual((a.status()["nonce"], self.l.balance(fresh(10))), (1, 0))
        a.submit(self.l.payer, inner)                                                   # it was good
        self.assertEqual(self.l.balance(fresh(10)), COIN)

    def test_a_token_that_blocks_the_receiver(self):
        a, d = self.l.account(tag=b"blocked")
        token = self.l.deploy("Picky")
        token.send("mint", a.address, 1000 * COIN)
        token.send("block_", SHOP)
        self.announce(rate=50)
        a.submit(self.l.payer, a.spend_request(d, [W.token_call(token.address, fresh(12), 1000 * COIN)]))
        self.assertEqual((token.call("balanceOf", fresh(12)), token.call("balanceOf", SHOP)), (1000 * COIN, 0))

    def test_a_fee_that_does_not_fit_into_the_balance(self):
        """It is taken first, so a payment of everything fails and says so instead of leaving the fee out."""
        a, d = self.l.account(tag=b"everything", fund=1)
        self.announce(rate=50)
        self.assertEqual(self.l.refused(a, a.spend_request(d, [W.call(fresh(13), COIN)])), "CallFailed")
        most = COIN * 10_000 // 10_050
        a.submit(self.l.payer, a.spend_request(d, [W.call(fresh(13), most)]))
        self.assertLess(self.l.balance(a.address), 2)

    # ---------------------------------------------------------------------- nothing else

    def test_the_creator_has_no_other_power(self):
        """Every function, with the creator as the sender, on an account and on PQ0X itself, while it gets the fee and after it has named another receiver. Nothing in the account ever changes. In PQ0X it can use the two
        functions about the fee as long as it gets it, and after that nothing."""
        a, d = self.l.account(tag=b"custody")
        token, r = self.l.deploy("Token", 0), random.Random(9)
        token.send("mint", a.address, 10 ** 6)
        self.wl1.send("mint", a.address, 7 * COIN)
        state = lambda: (self.l.balance(a.address), token.call("balanceOf", a.address), self.wl1.call("balanceOf", a.address), a.status(), self.l.chain.code(a.address), self.l.chain.code(HOME.kernel))  # noqa: E731
        before, good = state(), a.spend_request(d, [W.call(fresh(14), COIN)])

        def value(t):
            """Something of this type that could do harm."""
            if t.endswith("[]"):
                return [value(t[:-2]) for _ in range(r.randrange(3))]
            if t.endswith("[3]"):
                return [backup(n).public for n in (1, 2, 3)]
            if t.startswith("("):
                inner, depth, at, parts = t[1:-1], 0, 0, []
                for i, c in enumerate(inner):
                    depth += (c == "(") - (c == ")")
                    if c == "," and not depth:
                        parts.append(inner[at:i])
                        at = i + 1
                return tuple(value(x) for x in [*parts, inner[at:]])
            if t == "address":
                return r.choice((CREATOR.address, a.address, HOME.kernel, token.address, SHOP, A.ZERO))
            if t == "bool":
                return r.random() < .5
            if t == "bytes":
                return r.choice((b"", r.randbytes(7856), to_bytes(good["daily signature"]), token.data("transfer", CREATOR.address, 10 ** 6)))
            if t == "string":
                return "x"
            if t.startswith("bytes"):
                return r.choice((d.public, a.identity.root, r.randbytes(32)))[:int(t[5:])]
            return r.choice((0, 1, 2, 5, 2300, 60_000, r.getrandbits(int(t[4:])))) % (1 << int(t[4:]))

        kernel, abi = lambda: A.PQ0X.result("serviceFee", self.l.chain.call(HOME.kernel, A.PQ0X.call("serviceFee"))), json.loads((ROOT / "build" / "PQ0X.json").read_text())["abi"]
        writing = {f["name"] for f in abi if f["type"] == "function" and f["stateMutability"] in ("nonpayable", "payable")}
        self.assertEqual(writing, {"activate", "initialize", "execute", "simulate", "setServiceFee", "setFeeReceiver", "freeze", "reset"})        # every function that can write
        for its_right in ({"setServiceFee", "setFeeReceiver"}, set()):
            if not its_right:
                self.announce(rate=50, price=10 * COIN)
                good = a.spend_request(d, [W.call(fresh(14), COIN)])
            tried, fee = 0, kernel()
            for name, (selector, types, _) in A.PQ0X.functions.items():
                for to in (a.address, HOME.kernel):
                    for _ in range(12 if name in writing else 1):
                        data = selector + encode(types, [value(t) for t in types])
                        try:
                            self.l.chain.call(to, data, CREATOR.address, 12_000_000)
                        except C.RpcError:
                            continue
                        if to == HOME.kernel and name in its_right:
                            continue
                        if name in writing:
                            self.fail(f"{name} let the creator through")
                        C.send(self.l.chain, CREATOR, to, data, gas=12_000_000)
                        tried += 1
            self.assertGreater(tried, 10)
            self.assertEqual((state(), kernel()), (before, fee))
        a.submit(self.l.payer, good)                                                    # and the owner's payment still goes through
        self.assertEqual(self.l.balance(fresh(14)), COIN)

    def test_the_code_has_no_back_door(self):
        """PQ0X never runs code by others in its own place, cannot be destroyed, and an account forwards to PQ0X alone."""
        a, _ = self.l.account(tag=b"code")
        for name in ("PQ0X", "SLHDSA128sVerifier"):
            self.assertFalse({"DELEGATECALL", "CALLCODE", "SELFDESTRUCT"} & set(W.changeable(to_bytes(N.artifact(name)["runtime"]))), name)
        code = self.l.chain.code(a.address)
        self.assertEqual((len(code), code), (51, to_bytes("0x36600557005b363d3d373d3d3d363d73" + HOME.kernel[2:] + "5af43d82803e903d91603157fd5bf3")))

    def test_the_most_that_a_fee_ever_takes(self):
        """Random fees and payments. What leaves the account is what was sent, half a percent of it at most or ten whole units of the price's token at most,
        and nothing else."""
        a, d = self.l.account(tag=b"random", fund=500)
        token, r = self.l.deploy("Token", 0), random.Random(1)
        token.send("mint", a.address, 10 ** 15)
        self.wl1.send("mint", a.address, 500 * COIN)
        for turn in range(8):
            rate, price = r.randrange(51), r.choice((0, r.randrange(1, 10 * COIN + 1)))
            self.announce(rate=rate, price=price)
            coins, tokens = [r.randrange(1, COIN) for _ in range(r.randrange(3))], [r.randrange(1, 10 ** 13) for _ in range(r.randrange(1, 3))]
            calls, wl1 = [W.call(fresh(15), n) for n in coins] + [W.token_call(token.address, fresh(15), n) for n in tokens], bool(price) and r.random() < .5
            look = lambda who: (self.l.balance(who), token.call("balanceOf", who), self.wl1.call("balanceOf", who))  # noqa: E731
            mine, shop, theirs = look(a.address), look(SHOP), look(fresh(15))
            a.submit(self.l.payer, a.spend_request(d, calls, fee_as_price=wl1))
            lost, fee, sent = ([abs(x - y) for x, y in zip(look(who), old)] for who, old in ((a.address, mine), (SHOP, shop), (fresh(15), theirs)))
            self.assertEqual(sent, [sum(coins), sum(tokens), 0])
            self.assertEqual(fee, [0, 0, price] if wl1 else [sum(n * rate // 10_000 for n in coins), sum(n * rate // 10_000 for n in tokens), 0])
            self.assertEqual(lost, [x + y for x, y in zip(sent, fee)])
            self.assertTrue(fee[0] <= sum(coins) / 200 and fee[1] <= sum(tokens) / 200 and fee[2] <= 10 * COIN)


if __name__ == "__main__":
    unittest.main()
