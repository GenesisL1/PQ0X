# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Signatures for websites and contracts (ERC-1271)."""
import unittest

from lab import A, C, W, backup, daily, HOME, keccak256, lab, to_bytes

MAGIC = bytes.fromhex("1626ba7e")


class Messages(unittest.TestCase):
    def setUp(self):
        self.l = lab()
        self.app = self.l.deploy("App")

    def ask(self, a, h, signature, caller=A.ZERO):
        return self.l.chain.call(a.address, A.PQ0X.call("isValidSignature", h, signature), caller)[:4] == MAGIC

    def test_login_works_whoever_checks(self):
        a, d = self.l.account()
        h = A.message_hash("example.org wants you to sign in")
        s = a.message_signature(a.message_request(d, h))
        self.assertLess(len(s), 8300)
        self.assertTrue(self.ask(a, h, s))                                            # a server asking from no address
        self.assertTrue(self.ask(a, h, s, "0x" + "bd" * 20))                          # a library's own checker
        self.assertTrue(self.app.call("check", a.address, h, s))                      # a contract
        self.assertFalse(self.ask(a, keccak256(b"another text"), s))
        with self.assertRaises(C.RpcError) as e:                                      # the inner step is not open to others
            self.l.chain.call(a.address, A.PQ0X.call("checkMessage", h, A.ZERO, s))
        self.assertEqual(A.PQ0X.error(e.exception.data)[0], "InvalidAccount")
        self.l.later(700)
        self.assertFalse(self.ask(a, h, s))

    def test_signature_for_one_contract(self):
        a, d = self.l.account(tag=b"onecaller")
        h = keccak256(b"order")
        s = a.message_signature(a.message_request(d, h, caller=self.app.address))
        self.assertTrue(self.app.call("check", a.address, h, s))
        self.assertFalse(self.ask(a, h, s))
        open_to_all = bytearray(s)
        open_to_all[32:64] = bytes(32)                                                # the caller is part of what is signed
        self.assertFalse(self.app.call("check", a.address, h, bytes(open_to_all)))

    def test_login_before_the_account_is_open(self):
        """The signature carries the opening along (ERC-6492), so a website accepts it and nothing has been paid yet."""
        site = self.l.deploy("Site")
        for guarded in (False, True):
            d = daily(29, 0, b"unopened")
            a = W.Account(self.l.chain, A.Identity([backup(n).public for n in (1, 2, 3)], {29: (d.public, guarded), 8453: (daily(8453, 0, b"unopened").public, guarded)}))
            h = A.message_hash("example.org wants you to sign in")
            r = a.message_request(d, h)
            if guarded:
                with self.assertRaises(W.WalletError):
                    a.message_signature(r)
                A.sign_with_backup(r, backup(2))
            s = a.message_signature(r)
            self.assertTrue(site.call("check", a.address, h, s))
            self.assertEqual(self.l.chain.code(a.address), b"")
            with self.assertRaises(W.WalletError):
                a.message_request(daily(29, 0, b"somebody else"), h)
            a.open(self.l.payer)
            self.assertTrue(site.call("check", a.address, h, s))                      # still fine once it is open
            self.assertFalse(site.call("check", a.address, keccak256(b"x"), s))

    def test_login_where_the_address_does_not_list_the_chain(self):
        d = daily(29, 77)
        a = W.Account(self.l.chain, A.Identity([backup(n).public for n in (1, 2, 3)], {1: (d.public, False)}))
        with self.assertRaisesRegex(W.WalletError, "not open on this chain"):
            a.message_request(d, keccak256(b"x"))

    def test_garbage_is_refused_quietly(self):
        a, d = self.l.account(tag=b"garbage")
        h = keccak256(b"x")
        good = a.message_signature(a.message_request(d, h))
        for s in (b"", b"\1", b"\0" * 64, b"\xff" * 500, good[:-32], good[:200], d.sign(h), good[:64] + b"\xff" * 32 + good[96:]):
            self.assertFalse(self.ask(a, h, s))
        self.assertEqual(self.l.chain.call(HOME.kernel, A.PQ0X.call("isValidSignature", h, good))[:4], b"\xff" * 4)     # the shared contract signs nothing

    def test_signature_stays_on_its_chain_and_account(self):
        other, d = lab(8453), daily(29)
        chains = {29: (d.public, False), 8453: (d.public, False)}
        i = A.Identity([backup(n).public for n in (1, 2, 5)], chains)
        j = A.Identity([backup(n).public for n in (1, 2, 6)], chains)
        here, there, next_door = W.Account(self.l.chain, i), W.Account(other.chain, i), W.Account(self.l.chain, j)
        for l, a in ((self.l, here), (other, there), (self.l, next_door)):
            a.open(l.payer)
        h = keccak256(b"permit")
        s = here.message_signature(here.message_request(d, h))
        self.assertTrue(self.ask(here, h, s))
        self.assertFalse(self.ask(next_door, h, s))
        self.assertNotEqual(other.chain.call(there.address, A.PQ0X.call("isValidSignature", h, s))[:4], MAGIC)

    def test_a_key_change_ends_all_signatures(self):
        a, d = self.l.account(tag=b"ends")
        h, new = keccak256(b"one"), daily(29, 1, b"public test ends")
        s = a.message_signature(a.message_request(d, h, deadline=A.FOREVER))
        self.assertTrue(self.ask(a, h, s))
        r = a.reset_request(new_daily=new)
        for n in (1, 2):
            A.sign_with_backup(r, backup(n))
        a.submit(self.l.payer, r)
        self.assertFalse(self.ask(a, h, s))
        self.assertTrue(self.ask(a, h, a.message_signature(a.message_request(new, h))))

    def test_a_message_signature_is_not_a_payment(self):
        a, d = self.l.account(tag=b"notapayment")
        r = a.spend_request(d, [W.call("0x" + "66" * 20, 1)])
        m = a.message_request(d, A.digest(r))                                         # a site asks to sign the digest of a payment
        data = A.PQ0X.call("execute", A.calls(r), A.terms(r), (to_bytes(m["daily signature"]), *A.NO_BACKUP))
        self.assertEqual(self.l.refused(a, data), "InvalidSignature")


if __name__ == "__main__":
    unittest.main()
