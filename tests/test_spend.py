# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Payments, repayment of gas, and attempts to make an operation count without doing its work."""
import importlib
import sys
import unittest

from gas import usual
from lab import A, C, COIN, ROOT, W, backup, checksum, daily, encode, keccak256, lab, to_bytes


def fresh(n):
    return checksum(keccak256(b"public recipient %d" % n)[12:])


class Spend(unittest.TestCase):
    def setUp(self):
        self.l = lab()

    def test_coins_tokens_and_nft_in_one_batch(self):
        a, d = self.l.account(tag=b"batch")
        token, nft, to = self.l.deploy("Token", 0), self.l.deploy("Nft"), fresh(1)
        token.send("mint", a.address, 500)
        nft.send("mint", a.address, 7)
        self.assertEqual(checksum(nft.call("ownerOf", 7)), a.address)
        a.submit(self.l.payer, a.spend_request(d, [W.call(to, COIN), W.token_call(token.address, to, 200), W.nft_call(nft.address, a.address, to, 7)]))
        self.assertEqual((self.l.balance(to), token.call("balanceOf", to), nft.call("ownerOf", 7)), (COIN, 200, to))

    def test_approve_and_let_an_application_take_it(self):
        """The usual way to use an exchange or a lending pool, in one step, more than once."""
        a, d = self.l.account(tag=b"vault")
        token, vault = self.l.deploy("Token", 0), self.l.deploy("Vault")
        token.send("mint", a.address, 500)
        approve = keccak256(b"approve(address,uint256)")[:4] + encode(["address", "uint256"], [vault.address, 100])
        for n in (1, 2, 3):
            a.submit(self.l.payer, a.spend_request(d, [W.call(token.address, 0, approve), W.call(vault.address, 0, vault.data("deposit", token.address, 100))]))
            self.assertEqual((vault.call("shares", a.address), token.call("allowance", a.address, vault.address)), (100 * n, 0))

    def test_wrong_signatures_are_refused(self):
        a, d = self.l.account()
        r = a.spend_request(d, [W.call(fresh(2), 5)])
        other = daily(29, 9)
        with self.assertRaisesRegex(W.WalletError, "not the one the account has"):
            a.spend_request(other, [W.call(fresh(2), 5)])
        self.assertEqual(self.l.refused(a, dict(r, **{"daily signature": "0x" + other.sign(A.digest(r)).hex()})), "InvalidSignature")
        bad = bytearray(to_bytes(r["daily signature"]))
        bad[4000] ^= 1
        for s in (bytes(bad), bad[:-1], bad + b"\0", b""):
            self.assertEqual(self.l.refused(a, dict(r, **{"daily signature": "0x" + s.hex()})), "InvalidSignature")
        for change in ({"calls": [dict(r["calls"][0], value="6")]}, {"calls": [dict(r["calls"][0], target=fresh(3))]}, {"calls": [dict(r["calls"][0], minGas=30_001)]},
                       {"deadline": r["deadline"] + 1}, {"calls": r["calls"] * 2}, {"terms": dict(r["terms"], submitter=self.l.payer.address)}):
            self.assertEqual(self.l.refused(a, dict(r, **change)), "InvalidSignature")
        a.submit(self.l.payer, r)
        self.assertEqual(self.l.refused(a, r), "InvalidSignature")                           # only once

    def test_signature_stays_on_its_chain_and_account(self):
        other = lab(8453)
        d = daily(29)
        i = A.Identity([b"\1" * 32, b"\2" * 32, b"\3" * 32], {29: (d.public, False), 8453: (d.public, False)})    # the same key on both
        j = A.Identity([b"\1" * 32, b"\2" * 32, b"\4" * 32], i.chains)
        here, there, next_door = W.Account(self.l.chain, i), W.Account(other.chain, i), W.Account(self.l.chain, j)
        for l, a in ((self.l, here), (other, there), (self.l, next_door)):
            a.open(l.payer)
            l.pay(a.address, COIN)
        self.assertEqual(here.address, there.address)
        r = here.spend_request(d, [W.call(fresh(4), 5)])
        self.assertEqual(other.refused(there, r), "InvalidSignature")
        self.assertEqual(self.l.refused(next_door, r), "InvalidSignature")
        here.submit(self.l.payer, r)

    def test_deadline_and_named_submitter(self):
        a, d = self.l.account(tag=b"terms")
        r = a.spend_request(d, [W.call(fresh(5), 5)], deadline=self.l.chain.now() + 60)
        self.l.later(120)
        self.assertEqual(self.l.refused(a, r), "InvalidTerms")
        r = a.spend_request(d, [W.call(fresh(5), 5)], submitter=self.l.payer.address, price=10 ** 10)
        self.assertEqual(self.l.refused(a, r, payer=self.l.stranger), "InvalidTerms")
        a.submit(self.l.payer, r)

    def test_gas_is_repaid_once_and_within_the_cap(self):
        a, d = self.l.account(tag=b"repaid")
        price = self.l.chain.fees()[1]
        r = a.spend_request(d, [W.call(fresh(6), COIN)], submitter=self.l.payer.address, price=price)
        before = self.l.balance(a.address)
        receipt = a.submit(self.l.payer, r)
        cost = int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)
        paid = before - self.l.balance(a.address) - COIN
        self.assertTrue(0.95 < paid / cost <= 1.0, paid / cost)
        capped = a.spend_request(d, [W.call(fresh(6), COIN)], submitter=self.l.payer.address, price=price)
        capped["terms"]["maxRefund"] = "1000"
        a.sign(capped, d)
        before = self.l.balance(a.address)
        a.submit(self.l.payer, capped)
        self.assertEqual(before - self.l.balance(a.address), COIN + 1000)

    def test_what_stays_with_the_sender(self):
        """The contract cannot see the way to its first line, and not the repayment itself. The documents and the Fees page say how much that is."""
        sys.path.insert(0, str(ROOT / "tools"))
        self.addCleanup(sys.path.remove, str(ROOT / "tools"))
        left = importlib.import_module("make_page").LEFT
        to, token = fresh(26), self.l.deploy("Token", 0)
        self.l.pay(to, 1)
        token.send("mint", to, 1)
        for name, guarded, call in (("coins", False, W.call(to, 5)), ("token", False, W.token_call(token.address, to, 1)), ("guarded", True, W.call(to, 5))):
            a, d = self.l.account(guarded, tag=b"rest")
            token.send("mint", a.address, 500)
            for _ in range(3):
                r = a.spend_request(d, [call], submitter=self.l.payer.address, price=self.l.chain.fees()[1])
                if guarded:
                    A.sign_with_backup(r, backup(1))
                receipt = a.submit(self.l.payer, r)
                back = next(e[1]["refund"] for e in map(A.PQ0X.event, receipt["logs"]) if e and e[0] == "Executed")
                self.assertAlmostEqual(int(receipt["gasUsed"], 16) - back / int(receipt["effectiveGasPrice"], 16), left[name], delta=300, msg=name)

    def test_a_repayment_below_the_price_of_the_day_is_not_sent(self):
        """Such a transaction would wait for ever and block the paying account."""
        a, d = self.l.account(tag=b"cheap")
        r = a.spend_request(d, [W.call(fresh(23), 5)], submitter=self.l.payer.address, price=10 ** 9)
        node = self.l.node

        def dear(method, params):
            answer = node(method, params)
            return {"result": dict(answer["result"], baseFeePerGas=hex(2 * 10 ** 9))} if method == "eth_getBlockByNumber" else answer
        with self.assertRaisesRegex(W.WalletError, r"gas costs 3 gwei now, and this request repays 1 at most"):
            W.Account(C.Chain(request=dear), a.identity).submit(self.l.payer, r)
        a.submit(self.l.payer, r)

    def test_the_gas_figure_before_the_daily_key_has_signed(self):
        """It is shown to a person, so it has to be close to what the payment then uses."""
        to, token = fresh(24), self.l.deploy("Token", 0)
        self.l.pay(to, 1)
        for guarded in (False, True):
            a, d = self.l.account(guarded, tag=b"figure")
            token.send("mint", a.address, 500)
            for call, back in ((W.call(to, 5), {}), (W.token_call(token.address, to, 1), {}), (W.call(to, 5), {"submitter": self.l.payer.address, "price": self.l.chain.fees()[1]})):
                r = a.payment([call], **back)
                self.assertNotIn("daily signature", r)
                likely, offered = a.gas(r)
                a.sign(r, d)
                if guarded:
                    A.sign_with_backup(r, backup(1))
                inside = usual(self.l, a, r)
                used = int(a.submit(self.l.payer, r)["gasUsed"], 16)
                self.assertAlmostEqual(likely / usual(self.l, a, r, (inside, used)), 1, delta=.03)
                self.assertGreater(offered, used * 1.2)                                  # also for the dearest signature

    def test_the_repaid_price_is_the_lower_one(self):
        a, d = self.l.account(tag=b"price")
        r = a.spend_request(d, [W.call(fresh(20), 5)], submitter=self.l.payer.address, price=1000)
        before = self.l.balance(a.address)
        gas = int(a.send(self.l.payer, a.data(r))["gasUsed"], 16)                      # sent at the market's price
        self.assertTrue(0.9 < (before - self.l.balance(a.address) - 5) / (gas * 1000) <= 1.0)
        r = a.spend_request(d, [W.call(fresh(20), 5)], submitter=self.l.payer.address, price=10 ** 12)
        before = self.l.balance(a.address)
        receipt = a.send(self.l.payer, a.data(r))                                      # the market is far below the highest price
        cost = int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)
        self.assertTrue(0.9 < (before - self.l.balance(a.address) - 5) / cost <= 1.0)

    def test_a_submitter_that_cannot_be_paid(self):
        a, d = self.l.account(tag=b"unpayable")
        shy = self.l.deploy("Tolerant")                                                # a contract that takes no coins
        r = a.spend_request(d, [W.call(fresh(21), 5)], submitter=shy.address, price=10 ** 9)
        shy.send("tryCall", a.address, a.data(r), gas=4_000_000)
        self.assertEqual((a.status()["nonce"], self.l.balance(fresh(21))), (0, 0))
        fair = self.l.deploy("Relay")                                                  # the same with one that does
        r = a.spend_request(d, [W.call(fresh(21), 5)], submitter=fair.address, price=10 ** 9)
        fair.send("go", a.address, a.data(r), gas=4_000_000)
        self.assertEqual((a.status()["nonce"], self.l.balance(fresh(21)), self.l.balance(fair.address) > 0), (1, 5, True))

    def test_padding_cannot_inflate_the_repayment(self):
        a, d = self.l.account(tag=b"padding")
        r = a.spend_request(d, [W.call(fresh(7), 5)], submitter=self.l.payer.address, price=10 ** 10)
        self.assertEqual(self.l.refused(a, a.data(r) + b"\1" * 4000), "InvalidTerms")
        free = a.spend_request(d, [W.call(fresh(7), 5)])                                # without a repayment it is the sender's own loss
        self.assertIsNone(self.l.refused(a, a.data(free) + b"\1" * 40))
        r = a.spend_request(d, [W.call(fresh(7), 5)], submitter=self.l.payer.address, price=10 ** 10)
        # unused fields must be empty in an account that is not guarded
        s = a.auth(r)[0]
        for unused in ((0, [b"\1" * 32] * 3, b""), (1, [bytes(32)] * 3, b""), (0, [bytes(32)] * 3, b"\0"), (0, [bytes(32), bytes(32), b"\1" * 32], b"")):
            self.assertEqual(self.l.refused(a, A.PQ0X.call("execute", A.calls(r), A.terms(r), (s, *unused))), "InvalidTerms")
        self.assertIsNone(self.l.refused(a, A.PQ0X.call("execute", A.calls(r), A.terms(r), (s, *A.NO_BACKUP))))

    def test_terms_that_do_not_fit_together(self):
        a, d = self.l.account(tag=b"unfit")
        base = a.spend_request(d, [W.call(fresh(8), 5)])
        me = self.l.payer.address
        for t in ({"submitter": A.ZERO, "maxGasPrice": "1", "maxRefund": "1"}, {"submitter": me, "maxGasPrice": "0", "maxRefund": "1"}, {"submitter": me, "maxGasPrice": "1", "maxRefund": "0"}):
            self.assertEqual(self.l.refused(a, dict(base, terms={**base["terms"], **t})), "InvalidTerms")
        self.assertEqual(self.l.refused(a, dict(base, calls=[])), "InvalidTerms")

    def test_a_batch_happens_completely_or_not_at_all(self):
        a, d = self.l.account(tag=b"atomic")
        liar, to = self.l.deploy("Token", 2), fresh(9)
        calls = [dict(W.call(to, COIN), minGas=50_000), dict(W.token_call(liar.address, to, 1), minGas=100_000)]    # returns false
        with self.assertRaisesRegex(W.WalletError, "call 2 would fail"):
            a.budget(calls)
        for terms in ({}, {"submitter": self.l.payer.address, "price": 10 ** 10}):                            # a failure is never paid for
            r = a.spend_request(d, calls, **terms)
            self.assertEqual(self.l.refused(a, r), "CallFailed")
        with self.assertRaisesRegex(W.WalletError, "call 2 failed"):
            a.submit(self.l.payer, r)
        self.assertEqual((self.l.balance(to), a.status()["nonce"]), (0, 0))
        quiet = self.l.deploy("Token", 1)                                                                     # returns nothing
        quiet.send("mint", a.address, 5)
        a.submit(self.l.payer, a.spend_request(d, [W.token_call(quiet.address, to, 5)]))
        self.assertEqual(quiet.call("balanceOf", to), 5)

    def test_tokens_that_say_no(self):
        """transfer, transferFrom and approve have to answer true or nothing."""
        a, d = self.l.account(tag=b"tokens")
        liar, odd, to = self.l.deploy("Token", 2), self.l.deploy("Token", 3), fresh(23)
        liar.send("mint", a.address, 1)                                                                       # so that approving 1 is within the balance
        for call in (W.token_call(liar.address, to, 1), W.call(liar.address, 0, liar.data("approve", to, 1)), W.call(liar.address, 0, liar.data("transferFrom", a.address, to, 1)),
                     W.token_call(odd.address, to, 0)):
            self.assertEqual(self.l.refused(a, a.spend_request(d, [dict(call, minGas=100_000)])), "CallFailed")

    def test_targets_without_code(self):
        a, d = self.l.account(tag=b"nocode")
        with self.assertRaisesRegex(W.WalletError, "would fail"):          # a token call where there is no token
            a.budget([W.token_call(fresh(11), fresh(12), 5)])
        r = a.spend_request(d, [dict(W.token_call(fresh(11), fresh(12), 5), minGas=60_000)])
        self.assertEqual(self.l.refused(a, r), "CallFailed")
        # native precompiles have no code either, but they answer. Staking on a Cosmos EVM chain works like this.
        a.submit(self.l.payer, a.spend_request(d, [W.call("0x" + "00" * 19 + "02", 0, b"hello")]))

    def test_forbidden_targets(self):
        a, d = self.l.account(tag=b"forbidden")
        for target in (a.address, A.ZERO):
            r = a.spend_request(d, [dict(W.call(target, 1), minGas=50_000)])
            self.assertEqual(self.l.refused(a, r), "InvalidTerms")
        r = a.spend_request(d, [dict(W.call(fresh(1), 1), minGas=2299)])
        self.assertEqual(self.l.refused(a, r), "InvalidTerms")
        self.assertEqual(self.l.refused(a, A.PQ0X.call("simulate", [(fresh(1), 1, b"", 50_000)])), "InvalidAccount")

    def test_no_gas_limit_uses_the_operation_up_without_doing_the_job(self):
        a, d = self.l.account(tag=b"starve")
        job, tolerant = self.l.deploy("Job"), self.l.deploy("Tolerant")
        calls = a.budget([W.call(tolerant.address, 0, tolerant.data("tryCall", job.address, job.data("work")))])
        self.assertGreater(calls[0]["minGas"], 290_000)                    # the job itself, not just the swallowed failure
        r = a.spend_request(d, calls)
        data, node = a.data(r), self.l.node
        done, skipped, before = 0, 0, job.call("done")
        snapshot = node.b.take_snapshot()
        for gas in range(900_000, 2_000_000, 50_000):
            why = self.l.refused(a, data, payer=self.l.stranger, gas=gas)
            if why is None:
                done += job.call("done") == before + 1
                skipped += job.call("done") == before
            node.b.revert_to_snapshot(snapshot)
        self.assertEqual(skipped, 0)
        self.assertGreater(done, 5)

    def test_a_call_gets_at_least_the_gas_that_was_signed(self):
        """Also with the smallest transaction that goes through. With a larger one it gets the rest too."""
        a, d = self.l.account(tag=b"meter")
        meter, node = self.l.deploy("Meter"), self.l.node
        r = a.spend_request(d, [dict(W.call(meter.address, 0, meter.data("tick")), minGas=6_000_000)])
        data, snapshot = a.data(r), node.b.take_snapshot()
        low, high = 6_000_000, 8_000_000
        while high - low > 200:
            gas = (low + high) // 2
            if self.l.refused(a, data, gas=gas) is None:
                self.assertGreater(meter.call("seen"), 6_000_000 - 300)
                high = gas
            else:
                low = gas
            node.b.revert_to_snapshot(snapshot)
        self.assertLess(high, 7_900_000)
        self.assertIsNone(self.l.refused(a, data, gas=20_000_000))
        self.assertGreater(meter.call("seen"), 18_000_000)

    def test_large_data_takes_nothing_off_the_signed_gas(self):
        """The data of a call goes through memory, and much of it costs more there than what the contract keeps back for the call. That is paid before the gas is counted."""
        a, d = self.l.account(tag=b"heavy")
        scale, node = self.l.deploy("Scale"), self.l.node
        r = a.spend_request(d, [dict(W.call(scale.address, 0, scale.data("weigh", bytes(170_000))), minGas=300_000)])
        data, snapshot = a.data(r), node.b.take_snapshot()
        low, high = 1_500_000, 4_000_000
        while high - low > 500:
            gas = (low + high) // 2
            if self.l.refused(a, data, gas=gas) is None:
                self.assertGreater(scale.call("seen"), 300_000 - 1_000)
                high = gas
            else:
                low = gas
            node.b.revert_to_snapshot(snapshot)
        self.assertLess(high, 3_900_000)

    def test_more_gas_than_signed_is_no_failure(self):
        """The amount that was signed protects against a starved call. If a call turns out to need more, it can have it."""
        a, d = self.l.account(tag=b"more")
        job = self.l.deploy("Job")
        before = job.call("done")
        r = a.spend_request(d, [dict(W.call(job.address, 0, job.data("work")), minGas=30_000)])
        self.assertEqual(self.l.refused(a, r, gas=1_120_000), "CallFailed")
        a.submit(self.l.payer, r)
        self.assertEqual(job.call("done"), before + 1)

    def test_a_simulation_gives_a_call_exactly_the_gas_it_is_told(self):
        a, _ = self.l.account(tag=b"simulate")
        job = self.l.deploy("Job")
        found = {}
        for gas in (0, 100_000, 400_000):
            with self.assertRaises(C.RpcError) as e:
                self.l.chain.call(a.address, A.PQ0X.call("simulate", [(job.address, 0, job.data("work"), gas)]))
            name, (ok, used) = A.PQ0X.error(e.exception.data)
            self.assertEqual(name, "Simulated")
            found[gas] = (ok[0], used[0])
        self.assertEqual([ok for ok, _ in found.values()], [True, False, True])
        self.assertTrue(100_000 <= found[100_000][1] < 110_000 < found[0][1])
        self.assertAlmostEqual(found[0][1], found[400_000][1], delta=1_000)

    def test_the_budget_on_nodes_with_other_limits(self):
        a, _ = self.l.account(tag=b"budget")
        job, asked, node = self.l.deploy("Job"), [], self.l.node
        work = [W.call(job.address, 0, job.data("work"))]
        fine = a.budget(work)

        def picky(method, params):
            if method == "eth_call" and "simulate" in [n for n, f in A.PQ0X.functions.items() if params[0]["data"][2:10] == f[0].hex()]:
                asked.append(params[0].get("gas"))
                if params[0].get("gas"):
                    return {"error": {"code": -32000, "message": "gas limit is too high"}}
            return node(method, params)
        b = W.Account(type(self.l.chain)(request=picky), a.identity)
        self.assertEqual(b.budget(work), fine)
        self.assertEqual(asked, [hex(16_777_216), None, None])

    def test_reentry_finds_everything_closed(self):
        """A called contract holds requests that are all valid at that moment, and none of them works."""
        a, d = self.l.account(tag=b"reentry")
        hostile = self.l.deploy("Hostile")
        s = a.status()
        s["nonce"] += 1                                                                # the number that counts while the batch runs
        a._open = lambda: s
        inner = [a.spend_request(d, [dict(W.call(fresh(22), COIN), minGas=50_000)])]
        del a._open
        inner += [a.freeze_request(), a.reset_request(new_daily=daily(29, 61))]
        for r in inner[1:]:
            A.sign_with_backup(r, backup(1))
            A.sign_with_backup(r, backup(2))
        tries = [a.data(r) for r in inner] + [
            A.PQ0X.call("simulate", [(fresh(22), COIN, b"", 50_000)]), A.PQ0X.call("checkMessage", bytes(32), A.ZERO, b""),
            A.PQ0X.call("initialize", a.identity.chains[29], a.backups, a.identity.path(29), 0, (0, 0, b"", b""))]
        hostile.send("load", tries)
        a.submit(self.l.payer, a.spend_request(d, [dict(W.call(hostile.address, 7, hostile.data("poke")), minGas=25_000_000)]))
        self.assertEqual((hostile.call("attempts"), hostile.call("wins"), self.l.balance(hostile.address), self.l.balance(fresh(22))), (len(tries), 0, 7, 0))
        for r in inner:                                                                # each of them was good
            snapshot = self.l.node.b.take_snapshot()
            a.submit(self.l.payer, r)
            self.l.node.b.revert_to_snapshot(snapshot)

    def test_contracts_can_pay_it_with_2300_gas(self):
        a, _ = self.l.account(tag=b"stipend", fund=0)
        self.l.deploy("OldPayer").send("viaTransfer", a.address, value=COIN)
        self.assertEqual(self.l.balance(a.address), COIN)


if __name__ == "__main__":
    unittest.main()
