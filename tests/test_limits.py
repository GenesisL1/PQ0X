# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Two rules for every account, on every network: an approval covers at most what the account holds of a token at the moment that it is given, and no
token can use the account's signatures, so no signed permit can hand its tokens to somebody later."""
import unittest

from lab import A, C, W, encode, keccak256, lab

MAGIC = bytes.fromhex("1626ba7e")


def data(signature, *values, types=("address", "uint256")):
    return keccak256(signature.encode())[:4] + encode(list(types), list(values))


def fresh(n):
    return W.checksum(keccak256(b"public limits spender %d" % n)[12:])


class Approvals(unittest.TestCase):
    def setUp(self):
        self.l = lab()
        self.addCleanup(self.l.node.b.revert_to_snapshot, self.l.node.b.take_snapshot())
        self.a, self.d = self.l.account(tag=b"limits")
        self.gen = self.l.deploy("Generous", 18)
        self.gen.send("mint", self.a.address, 100)

    def run_(self, *calls):
        """What the contract says to these calls, signed by the daily key without the program's checks: None if they went through."""
        r = self.a.sign(self.a.payment([dict(c, minGas=80_000) for c in calls]), self.d)
        return self.l.refused(self.a, r)

    def approve(self, how, n, spender=None, token=None):
        return W.call((token or self.gen).address, 0, data(how, spender or fresh(1), n) if "bytes" not in how else
                      data(how, spender or fresh(1), n, b"", types=("address", "uint256", "bytes")))

    def test_at_most_the_balance(self):
        for how in ("approve(address,uint256)", "approveAndCall(address,uint256)", "approveAndCall(address,uint256,bytes)"):
            with self.subTest(how):
                for n, answer in ((101, "ApprovalTooLarge"), ((1 << 256) - 1, "ApprovalTooLarge"), (100, None), (0, None)):
                    self.assertEqual(self.run_(self.approve(how, n)), answer, n)
        self.assertEqual(self.gen.call("allowance", self.a.address, fresh(1)), 0)

    def test_more_on_top_counts_with_what_was_allowed(self):
        for how in ("increaseAllowance(address,uint256)", "increaseApproval(address,uint256)"):
            with self.subTest(how):
                self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 60)))
                self.assertEqual(self.run_(self.approve(how, 41)), "ApprovalTooLarge")
                self.assertIsNone(self.run_(self.approve(how, 40)))
                self.assertEqual(self.gen.call("allowance", self.a.address, fresh(1)), 100)
                self.assertEqual(self.run_(self.approve(how, (1 << 256) - 1)), "ApprovalTooLarge")          # no overflow either
                self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 0)))

    def test_the_balance_of_that_moment(self):
        """Inside a batch the calls before count: a token that comes in first can be approved after it."""
        mint = W.call(self.gen.address, 0, self.gen.data("mint", self.a.address, 50))
        self.assertEqual(self.run_(self.approve("approve(address,uint256)", 150), mint), "ApprovalTooLarge")
        self.assertIsNone(self.run_(mint, self.approve("approve(address,uint256)", 150)))
        taker = self.l.deploy("Taker")
        self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 150, taker.address), W.call(taker.address, 0, taker.data("take", self.gen.address, self.a.address, 150))))
        self.assertEqual((self.gen.call("balanceOf", self.a.address), self.gen.call("allowance", self.a.address, taker.address)), (0, 0))

    def test_what_is_left_of_an_approval_stays(self):
        """The limit holds when an approval is given, and not after: what the spender has not taken stays in the token, also for tokens that arrive later.
        So the documents say that, and not more."""
        taker, away = self.l.deploy("Taker"), W.call(self.gen.address, 0, self.gen.data("transfer", fresh(2), 100))
        self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 100, taker.address), away))
        self.assertEqual((self.gen.call("balanceOf", self.a.address), self.gen.call("allowance", self.a.address, taker.address)), (0, 100))
        self.gen.send("mint", self.a.address, 100)                                                  # arrives later
        taker.send("take", self.gen.address, self.a.address, 100)
        self.assertEqual((self.gen.call("balanceOf", self.a.address), self.gen.call("balanceOf", taker.address)), (0, 100))
        self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 0, taker.address)))      # taking it back always works

    def test_a_short_approval(self):
        """An old token reads the bytes that are missing at the end of its data as zeros. So 67 bytes of approve could stand for 256 times the amount
        that they show, and a token is never sent less than all 68."""
        for size in (4, 36, 67):
            with self.subTest(size):
                short = W.call(self.gen.address, 0, data("approve(address,uint256)", fresh(1), 0)[:size])
                self.assertEqual(self.run_(short), "ApprovalTooLarge")
                with self.assertRaisesRegex(W.WalletError, r"call 1 would fail, so nothing was signed\. It is an approval with fewer bytes than one needs"):
                    self.a.payment([short])
        art = self.l.deploy("Art")                                                                  # what is no token is not judged by this
        self.assertNotEqual(self.run_(W.call(art.address, 0, data("approve(address,uint256)", fresh(1), 7)[:67])), "ApprovalTooLarge")

    def test_a_token_that_does_not_say_what_it_holds(self):
        """Without its balance there is no approval but one of nothing, and without what it has allowed there is nothing to add to."""
        for kind in (1, 2, 3):                                                                          # refuses, answers nothing, answers 16 bytes
            with self.subTest(kind):
                mute = self.l.deploy("Mute", kind, 0)
                self.assertEqual(self.run_(self.approve("approve(address,uint256)", 1, token=mute)), "ApprovalTooLarge")
                self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 0, token=mute)))
                mute = self.l.deploy("Mute", 0, kind)                                                   # it says what it holds, 100, and not what it has allowed
                self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 1, token=mute)))
                self.assertEqual(self.run_(self.approve("increaseAllowance(address,uint256)", 1, token=mute)), "ApprovalTooLarge")

    def test_what_is_no_token_is_not_limited(self):
        """An NFT has approve(address,uint256) too, and there the number is an item. Neither it nor any other contract without decimals is checked."""
        art = self.l.deploy("Art")
        art.send("mint", self.a.address, 7)
        self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 7, token=art)))
        self.assertEqual(art.call("getApproved", 7), fresh(1))

    def test_everything_without_an_amount(self):
        """Some tokens have permissions that name no amount and cover everything, now and later. None of them is ever given at a token, and each can be taken back. The number
        of decimals decides what a token is, so an NFT collection keeps its setApprovalForAll."""
        eager, art = self.l.deploy("Eager", 18), self.l.deploy("Eager", 0)
        eager.send("mint", self.a.address, (1 << 256) - 1)                                          # even with all of them in the account
        for how, more in (("approve(address)", ()), ("authorizeOperator(address)", ()), ("setOperator(address,bool)", (True,)), ("setApprovalForAll(address,bool)", (True,))):
            with self.subTest(how):
                types = ("address", "bool")[:1 + len(more)]
                yes = data(how, fresh(5), *more, types=types)
                self.assertEqual(self.run_(W.call(eager.address, 0, yes)), "ApprovalTooLarge")
                with self.assertRaisesRegex(W.WalletError, "call 1 would fail, so nothing was signed. It would let somebody take all of a token, now and later"):
                    self.a.payment([W.call(eager.address, 0, yes)])
                self.assertIsNone(self.run_(W.call(art.address, 0, yes)))
                self.assertEqual((eager.call("allowance", self.a.address, fresh(5)), art.call("allowance", self.a.address, fresh(5))), (0, (1 << 256) - 1))
                if more:
                    self.assertEqual(self.run_(W.call(eager.address, 0, yes[:67])), "ApprovalTooLarge")                # the last byte is missing, so nobody knows what it says
                    self.assertEqual(self.run_(W.call(eager.address, 0, yes[:36] + bytes(31) + b"\2")), "ApprovalTooLarge")   # any number but 0 is a yes
                    no = data(how, fresh(5), False, types=types)
                    self.assertIsNone(self.run_(W.call(eager.address, 0, no)))
                    self.a.payment([W.call(eager.address, 0, no)])
                else:
                    self.assertEqual(self.run_(W.call(eager.address, 0, yes + bytes(32))), "ApprovalTooLarge")         # a zero after it is no amount: the token would not read it

    def test_a_token_that_is_slow_to_answer(self):
        """On some networks reading costs several times what it does on Ethereum. On Monad USDC takes 35,022 gas to name its decimals. With too little for that, it would not be known as a
        token, and every approval would go through and every permit would be signed. A token gets 200,000."""
        for cost in (35_022, 100_000, 190_000):
            with self.subTest(cost):
                slow = self.l.deploy("Slow", cost, False)
                slow.send("mint", self.a.address, 100, gas=100_000)
                self.assertEqual([self.run_(self.approve("approve(address,uint256)", n, token=slow)) for n in (101, 100)], ["ApprovalTooLarge", None])
                self.assertEqual([self.run_(self.approve("increaseAllowance(address,uint256)", n, token=slow)) for n in (1, 0)], ["ApprovalTooLarge", None])
                h = keccak256(b"a permit for a slow token")
                s = self.a.message_signature(self.a.message_request(self.d, h))
                with self.assertRaises(C.RpcError):                                                 # the token refuses the permit
                    self.l.chain.call(slow.address, slow.data("permit", self.a.address, fresh(3), 1000, h, s), self.l.payer.address)
        dearer = self.l.deploy("Slow", 201_000, False)                                              # and this is where it ends: such a token is not recognized
        dearer.send("mint", self.a.address, 100, gas=100_000)
        self.assertIsNone(self.run_(self.approve("approve(address,uint256)", 101, token=dearer)))

    def test_a_balance_that_takes_long(self):
        """This one names its decimals at once and takes long to say what the account holds. With up to 200,000 gas an approval within the balance goes through. Beyond that none does,
        because an answer that does not come is no balance. Taking an approval back always works."""
        for cost, why in ((190_000, None), (201_000, "ApprovalTooLarge")):
            with self.subTest(cost):
                token = self.l.deploy("Ponder", cost)
                self.assertEqual([self.run_(self.approve("approve(address,uint256)", n, token=token)) for n in (101, 100, 0)], ["ApprovalTooLarge", why, None])

    def test_a_submitter_cannot_hide_a_token(self):
        """Whoever sends a payment chooses how much gas it gets. With too little of it a token cannot answer, and the contract could take it for something else. But then too little is
        left for the call that the signer has given a minimum. So with every amount of gas the payment fails as a whole, or the approval is refused."""
        slow = self.l.deploy("Slow", 190_000, False)
        slow.send("mint", self.a.address, 100, gas=100_000)
        r = self.a.sign(self.a.payment([dict(self.approve("approve(address,uint256)", 101, token=slow), minGas=2300)]), self.d)
        why = {self.l.refused(self.a, r, gas=gas) for gas in range(850_000, 1_500_000, 13_000)}
        self.assertEqual(why - {"reverted"}, {"InsufficientGas", "ApprovalTooLarge"})
        self.assertEqual(slow.call("allowance", self.a.address, fresh(1)), 0)

    def test_the_program_says_so_before_signing(self):
        with self.assertRaisesRegex(W.WalletError, r"call 1 would fail, so nothing was signed\. It approves 101 base units of .*, and PQ0X allows an approval of what the account holds"):
            self.a.payment([self.approve("approve(address,uint256)", 101)])
        self.a.payment([self.approve("approve(address,uint256)", 100)])

    def test_on_another_network_too(self):
        l = lab(8453)
        a, d = l.account(tag=b"limits elsewhere")
        gen = l.deploy("Generous", 6)
        gen.send("mint", a.address, 10 ** 6)
        r = a.sign(a.payment([dict(W.call(gen.address, 0, data("approve(address,uint256)", fresh(2), 10 ** 6 + 1)), minGas=80_000)]), d)
        self.assertEqual(l.refused(a, r), "ApprovalTooLarge")


class Signatures(unittest.TestCase):
    def setUp(self):
        self.l = lab()
        self.addCleanup(self.l.node.b.revert_to_snapshot, self.l.node.b.take_snapshot())
        self.a, self.d = self.l.account(tag=b"permits")
        self.gen, self.app = self.l.deploy("Generous", 6), self.l.deploy("App")
        self.gen.send("mint", self.a.address, 10 ** 9)

    def ask(self, h, s, caller=A.ZERO):
        return self.l.chain.call(self.a.address, A.PQ0X.call("isValidSignature", h, s), caller)[:4] == MAGIC

    def test_no_token_gets_a_yes(self):
        """A signed permit, the way USDC takes one from a contract since its version 2.2, does not work. Websites and other contracts still get their answer."""
        h = keccak256(b"permit: let 0x...1 take 1,000 tokens")
        for caller in (A.ZERO, self.gen.address):
            s = self.a.message_signature(self.a.message_request(self.d, h, caller=caller))
            self.assertFalse(self.ask(h, s, self.gen.address))                          # the token asks
            with self.assertRaises(C.RpcError):                                        # the token refuses the permit
                self.l.chain.call(self.gen.address, self.gen.data("permit", self.a.address, fresh(3), 1000, h, s), self.l.payer.address)
            self.assertEqual(self.gen.call("allowance", self.a.address, fresh(3)), 0)
            if caller == A.ZERO:
                self.assertTrue(self.ask(h, s) and self.ask(h, s, "0x" + "bd" * 20) and self.app.call("check", self.a.address, h, s))

    def test_a_login_works_as_before(self):
        h = A.message_hash("example.org wants you to sign in")
        s = self.a.message_signature(self.a.message_request(self.d, h))
        self.assertTrue(self.ask(h, s))
        self.assertTrue(self.app.call("check", self.a.address, h, s))


if __name__ == "__main__":
    unittest.main()
