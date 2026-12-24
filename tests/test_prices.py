# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The contract on networks where reading is dear. On Monad the first look at an account costs 10,100 gas and the first look at its data 8,100, against 2,600 and 2,100 on
Ethereum. That look opens a page of 128 places, and the rest of the page is cheap. On Polygon the first look at a place costs 5,460. A few amounts of gas are fixed in the
contract, and they have to do there too. These chains ask the prices that the real nodes gave in December 2026."""
import unittest
from unittest import mock

from eth.vm.forks.berlin import constants as prices
from eth.vm.forks.prague import PragueVM
from eth.vm.state import BaseState

from gas import usual
from lab import A, C, COIN, HELPERS, SHOP, Helper, Interface, Lab, W, backup, checksum, daily, keccak256, set_fee, to_bytes

NETWORKS = {143: {"COLD_SLOAD_COST": 8_100, "COLD_ACCOUNT_ACCESS_COST": 10_100}, 137: {"COLD_SLOAD_COST": 5_460}}
PAGE = {143: 128}


def fresh(n):
    """An address that nobody has used."""
    return checksum(keccak256(b"prices %d" % n)[12:])


class Dear:
    """What the tests below share: a chain that asks the prices of one network, and what a payment costs there."""

    @classmethod
    def setUpClass(cls):
        for name, value in NETWORKS[cls.number].items():
            cls.addClassCleanup(setattr, prices, name, getattr(prices, name))
            setattr(prices, name, value)
        for name in ("is_storage_warm", "mark_storage_warm"):
            was = getattr(BaseState, name)
            cls.addClassCleanup(setattr, BaseState, name, was)
            setattr(BaseState, name, lambda state, address, place, was=was: was(state, address, place // PAGE.get(cls.number, 1)))
        cls.l = Lab(cls.number)
        generous = cls.l.deploy("Generous", 6)
        cls.token = Helper(cls.l, cls.l.deploy("Front", generous.address).address, Interface(HELPERS["Generous"]["abi"]))
        set_fee(cls.l, SHOP, 10, cls.token.address, 5 * 10 ** 6)
        cls.l.later(86_405)

    def account(self, tag, guarded=False):
        a, d = self.l.account(guarded=guarded, tag=tag)
        self.token.send("mint", a.address, 10 ** 10)
        return a, d

    def test_the_costs_that_the_program_names(self):
        """Before the daily key has signed, the program can only estimate. The most that the wallet pays back covers what the sender has paid, all but the part that the contract cannot see."""
        for guarded in (False, True):
            a, d = self.account(b"costs", guarded)
            for call in (W.call(fresh(6 + guarded), COIN // 100), W.token_call(self.token.address, fresh(6 + guarded), 10 ** 6)):
                with self.subTest(guarded=guarded, token=bool(call["data"])):
                    r = a.payment([call], submitter=self.l.payer.address, price=self.l.chain.fees()[1])
                    likely, _ = a.gas(r)
                    a.sign(r, d)
                    if guarded:
                        A.sign_with_backup(r, backup(1))
                    inside = usual(self.l, a, r)
                    receipt = a.submit(self.l.payer, r)
                    used, price = int(receipt["gasUsed"], 16), int(receipt["effectiveGasPrice"], 16)
                    back = next(e[1] for e in map(A.PQ0X.event, receipt["logs"]) if e and e[0] == "Executed")["refund"]
                    self.assertAlmostEqual(likely / usual(self.l, a, r, (inside, used)), 1, delta=.04)
                    self.assertLess(back, int(r["terms"]["maxRefund"]))
                    self.assertTrue(self.unseen[0] < used - back // price < self.unseen[1], used - back // price)


class Polygon(Dear, unittest.TestCase):
    number, unseen = 137, (22_000, 27_000)


class Monad(Dear, unittest.TestCase):
    number, unseen = 143, (30_000, 37_000)

    def test_a_token_behind_a_proxy_is_a_token(self):
        """Naming its decimals takes more than 30,000 gas here, which would be plenty on Ethereum. The contract gives 200,000, so the token pays its share, can carry a price, has a limit on
        approvals, and gets no signature."""
        ask = lambda gas: self.l.chain.call(self.token.address, self.token.data("decimals"), self.l.payer.address, 21_064 + gas)
        self.assertRaises(C.RpcError, ask, 30_000)
        self.assertEqual(int.from_bytes(ask(40_000), "big"), 6)
        a, d = self.account(b"a token")
        self.assertEqual(list(a.fees()[0]), [SHOP, 10, self.token.address, 5 * 10 ** 6])                      # with a price in it
        a.submit(self.l.payer, a.spend_request(d, [W.token_call(self.token.address, fresh(1), 3 * 10 ** 9)]))
        self.assertEqual([self.token.call("balanceOf", x) for x in (fresh(1), SHOP, a.address)], [3 * 10 ** 9, 3 * 10 ** 6, 7 * 10 ** 9 - 3 * 10 ** 6])
        have = self.token.call("balanceOf", a.address)
        for name, args, why in (("approve", (fresh(2), have + 1), "ApprovalTooLarge"), ("increaseAllowance", (fresh(2), have + 1), "ApprovalTooLarge"), ("approve", (fresh(2), have), None), ("increaseAllowance", (fresh(2), 1), "ApprovalTooLarge")):
            self.assertEqual(self.l.refused(a, a.sign(a.payment([dict(W.call(self.token.address, 0, self.token.data(name, *args)), minGas=60_000)]), d)), why, name)
        self.assertEqual(self.token.call("allowance", a.address, fresh(2)), have)
        h = keccak256(b"a permit")
        with self.assertRaises(C.RpcError):
            self.l.chain.call(self.token.address, self.token.data("permit", a.address, fresh(3), 1000, h, a.message_signature(a.message_request(d, h))), self.l.payer.address)

    def test_no_amount_of_gas_hides_anything(self):
        """Whoever sends a payment chooses how much gas it gets. With every amount it fails as a whole, or everything has arrived: the coins at an address that nobody has used, the tokens, and both shares.
        An approval beyond the balance never gets through."""
        a, d = self.account(b"any gas")
        pay = a.data(a.spend_request(d, [dict(W.token_call(self.token.address, fresh(4), 10 ** 9), minGas=60_000), dict(W.call(fresh(4), COIN), minGas=2300)]))
        approve = a.data(a.sign(a.payment([dict(W.call(self.token.address, 0, self.token.data("approve", fresh(5), 10 ** 10 + 1)), minGas=2300)]), d))
        before, snapshot, seen = self.token.call("balanceOf", SHOP), self.l.node.b.take_snapshot(), []
        for gas in range(880_000, 1_560_000, 17_000):
            seen.append(self.l.refused(a, pay, gas=gas))
            if seen[-1] is None:
                self.assertEqual((self.token.call("balanceOf", fresh(4)), self.token.call("balanceOf", SHOP) - before, self.l.balance(fresh(4)), self.l.balance(SHOP)), (10 ** 9, 10 ** 6, COIN, COIN // 1000), gas)
            self.l.node.b.revert_to_snapshot(snapshot)
            self.assertIsNotNone(self.l.refused(a, approve, gas=gas), gas)
        self.assertTrue(seen[0] is not None and seen[-1] is None)

    def test_the_dearest_call_that_runs_code(self):
        """Coins for an account that has code of its own by EIP-7702. Before that code runs, the call costs 29,200 gas on Monad: 10,100 for the account, as much for its code, and 9,000 for the coins.
        Whoever sends the payment chooses its gas, and the contract keeps enough back for the call, so the code never gets less than what was signed."""
        code, at = self.l.chain.code(self.l.deploy("Meter").address), fresh(20)
        with mock.patch("lab.CancunVM", PragueVM):
            l = Lab(143, {fresh(21): code, at: bytes.fromhex("ef0100") + to_bytes(fresh(21))})
        meter = Helper(l, at, Interface(HELPERS["Meter"]["abi"]))
        a, d = l.account(tag=b"dearest")
        data, snapshot = a.data(a.spend_request(d, [dict(W.call(at, 1, meter.data("tick")), minGas=300_000)])), l.node.b.take_snapshot()
        low, high = 900_000, 2_000_000
        while high - low > 200:
            gas = (low + high) // 2
            if l.refused(a, data, gas=gas) is None:
                self.assertEqual(l.balance(at), 1)
                self.assertGreater(meter.call("seen"), 300_000)
                high = gas
            else:
                low = gas
            l.node.b.revert_to_snapshot(snapshot)
        self.assertTrue(900_000 < low and high < 2_000_000)

    def test_freeze_and_new_keys(self):
        a, d = self.account(b"keys")
        new, stop = daily(143, 1, b"prices"), a.freeze_request()
        A.sign_with_backup(stop, backup(1))
        a.submit(self.l.payer, stop)
        self.assertTrue(a.status()["frozen"])
        change = a.reset_request(new_daily=new)
        for n in (1, 3):
            A.sign_with_backup(change, backup(n))
        a.submit(self.l.payer, change)
        a.submit(self.l.payer, a.spend_request(new, [W.token_call(self.token.address, fresh(9), 10 ** 6)]))
        self.assertEqual((a.status()["frozen"], self.token.call("balanceOf", fresh(9))), (False, 10 ** 6))


if __name__ == "__main__":
    unittest.main()
