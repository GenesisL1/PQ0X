# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Who can do what with which key, including every way a single key can be stolen or lost."""
import unittest

from lab import A, COIN, W, backup, daily, keccak256, lab, to_bytes

TO = "0x" + "77" * 20


def signed(r, *numbers):
    for n in numbers:
        A.sign_with_backup(r, backup(n))
    return r


def new_key(n, why=b""):
    return daily(29, n, b"public test new" + why)


class Keys(unittest.TestCase):
    def setUp(self):
        self.l = lab()

    def pay(self, a, d, n=1):
        return a.submit(self.l.payer, a.spend_request(d, [W.call(TO, n)]))

    def reset(self, a, r, pair=None, backups=None, proofs=None):
        """The call with one part exchanged."""
        return A.PQ0X.call("reset", A.new_keys(r), backups or a.backups, pair or A.pair(r), [to_bytes(r["proofs"][k]) for k in r["prove"]] if proofs is None else proofs)

    def test_the_daily_key_can_spend_and_change_nothing(self):
        a, d = self.l.account(tag=b"onlyspend")
        self.pay(a, d)
        r = a.reset_request(new_daily=new_key(70))
        s = d.sign(A.digest(r))
        for i, j in ((0, 1), (0, 2), (1, 2)):
            self.assertEqual(self.l.refused(a, self.reset(a, r, (i, j, s, s))), "InvalidSignature")

    def test_stolen_daily_key(self):
        """The thief moves first, every time, and still loses the account."""
        a, d = self.l.account(tag=b"theft")
        rescue = signed(a.reset_request(new_daily=new_key(1)), 1, 3)                                  # signed before anything else happens
        self.pay(a, d)
        self.pay(a, d)
        a.submit(self.l.payer, rescue)
        s = a.status()
        self.assertEqual((s["daily"], s["backups known"], s["nonce"]), (new_key(1).public, True, 0))
        self.pay(a, new_key(1))
        with self.assertRaises(W.WalletError):
            self.pay(a, d)
        self.assertEqual(self.l.refused(a, rescue), "InvalidSignature")                               # only once
        back = signed(a.reset_request(new_daily=d), 1, 2)                                             # and the old key never comes back
        self.assertEqual(self.l.refused(a, back), "InvalidKey")

    def test_stolen_backup_key(self):
        a, d = self.l.account(tag=b"backuptheft")
        r = signed(a.reset_request(new_daily=new_key(2)), 2)
        s = A.signature(r, backup(2).public)
        for pair, why in (((1, 1, s, s), "InvalidKey"), ((2, 1, s, s), "InvalidKey"), ((1, 3, s, s), "InvalidKey"), ((0, 1, s, s), "InvalidSignature"), ((1, 2, s, s), "InvalidSignature")):
            self.assertEqual(self.l.refused(a, self.reset(a, r, pair)), why)
        # all it can do is freeze. The other two replace it and start the account again.
        rescue = a.reset_request(backups=[backup(1).public, backup(6).public, backup(3).public])
        a.submit(self.l.payer, signed(a.freeze_request(), 2))
        a.submit(self.l.payer, signed(rescue, 1, 3, 6))
        a.backups = [backup(1).public, backup(6).public, backup(3).public]
        s = a.status()
        self.assertEqual((s["frozen"], s["backups known"], s["daily"]), (False, True, d.public))
        self.pay(a, d)
        with self.assertRaises(ValueError):
            signed(a.freeze_request(), 2)
        # and it can never come back
        back = a.reset_request(backups=[backup(1).public, backup(2).public, backup(3).public])
        self.assertEqual(self.l.refused(a, signed(back, 1, 3, 2)), "InvalidKey")

    def test_both_the_daily_key_and_a_backup_key_stolen(self):
        a, d = self.l.account(tag=b"twostolen")
        self.pay(a, d)
        a.submit(self.l.payer, signed(a.freeze_request(), 1))
        r = a.reset_request(new_daily=new_key(2), backups=[backup(7).public, backup(2).public, backup(3).public])
        a.submit(self.l.payer, signed(r, 2, 3, 7))
        a.backups = [backup(7).public, backup(2).public, backup(3).public]
        self.pay(a, new_key(2))

    def test_every_pair_of_backup_keys_works(self):
        a, d = self.l.account(tag=b"pairs")
        for n, pair in enumerate(((1, 2), (1, 3), (2, 3))):
            a.submit(self.l.payer, signed(a.reset_request(new_daily=new_key(n)), *pair))
            self.pay(a, new_key(n))

    def test_all_keys_can_be_replaced_at_once(self):
        a, d = self.l.account(tag=b"allnew")
        new = [backup(n).public for n in (8, 9, 10)]
        r = signed(a.reset_request(new_daily=new_key(5), backups=new), 1, 2, 8, 9, 10)
        self.assertEqual(r["prove"], ["0x" + k.hex() for k in (new_key(5).public, *new)])
        missing = dict(r, proofs={k: v for k, v in r["proofs"].items() if k != "0x" + new[2].hex()})
        with self.assertRaisesRegex(W.WalletError, "every new key must sign too"):
            a.data(missing)
        proofs = [to_bytes(r["proofs"][k]) for k in r["prove"]]
        for wrong, why in ((proofs[:3], "InvalidProof"), ([], "InvalidProof"), (proofs + [b""], "InvalidProof"), (proofs + proofs[:1], "InvalidProof"),
                           (proofs[:2] + proofs[3:] + proofs[2:3], "InvalidSignature"), ([b""] + proofs[1:], "InvalidSignature"), (proofs[::-1], "InvalidSignature")):
            self.assertEqual(self.l.refused(a, self.reset(a, r, proofs=wrong)), why)                  # a key that nobody holds is refused
        a.submit(self.l.payer, r)
        a.backups = new
        self.assertTrue(a.status()["backups known"])
        self.pay(a, new_key(5))
        a.submit(self.l.payer, signed(a.freeze_request(), 9))

    def test_bad_new_keys_are_refused(self):
        a, d = self.l.account(tag=b"badkeys")
        b = [backup(n).public for n in (1, 2, 3)]
        for backups in ([b[0], b[0], b[2]], [b[0], bytes(32), b[2]], [b[0], b[1], b[0]], [b[0], b[1], b[1]], [bytes(32), b[1], b[2]], [b[0], d.public, b[2]], [d.public, b[1], b[2]], [b[0], b[1], d.public]):
            r = signed(a.reset_request(backups=backups), 1, 3)
            self.assertEqual(self.l.refused(a, self.reset(a, r, proofs=[b"x"])), "InvalidKey")
        r = signed(a.reset_request(), 1, 3)
        self.assertEqual(self.l.refused(a, self.reset(a, r, proofs=[b"x"])), "InvalidProof")          # nothing may tag along
        self.assertEqual(self.l.refused(a, self.reset(a, r, backups=b[::-1])), "InvalidKey")
        zero = signed(a.reset_request(new_daily=new_key(3)), 1, 3)
        zero["keys"]["daily"] = "0x" + "00" * 32
        zero["signatures"] = {}
        self.assertEqual(self.l.refused(a, self.reset(a, signed(zero, 1, 3), proofs=[b"x"])), "InvalidKey")
        # a key that is being replaced cannot take another place, in either direction
        r = signed(a.reset_request(new_daily=new_key(3), backups=[b[0], d.public, b[2]]), 1, 3)
        r["proofs"]["0x" + d.public.hex()] = "0x" + d.sign(A.accept(A.digest(r))).hex()
        self.assertEqual(self.l.refused(a, r), "InvalidKey")
        r = signed(a.reset_request(new_daily=backup(2), backups=[b[0], backup(6).public, b[2]]), 1, 3, 6)
        self.assertEqual(self.l.refused(a, r), "InvalidKey")
        # a new key that was mistyped or that signs something else
        r = signed(a.reset_request(new_daily=new_key(3)), 1, 3)
        for s in (d.sign(A.accept(A.digest(r))), new_key(3).sign(A.digest(r))):
            self.assertEqual(self.l.refused(a, self.reset(a, r, proofs=[s])), "InvalidSignature")
        self.assertEqual(a.status()["epoch"], 1)
        with self.assertRaisesRegex(W.WalletError, "already has this daily key"):
            a.reset_request(new_daily=d)

    def test_backup_keys_can_change_places(self):
        a, d = self.l.account(tag=b"places")
        order = [backup(n).public for n in (3, 1, 2)]
        r = signed(a.reset_request(backups=order), 1, 2)
        A.sign_with_backup(r, backup(3))
        a.submit(self.l.payer, r)
        a.backups = order
        self.assertTrue(a.status()["backups known"])
        a.submit(self.l.payer, signed(a.freeze_request(), 3))

    def test_freeze_stops_everything_the_daily_key_does(self):
        a, d = self.l.account(tag=b"freeze")
        message = a.message_request(d, keccak256(b"hello"), deadline=A.FOREVER)
        app = self.l.deploy("App")
        signature = a.message_signature(message)
        self.assertTrue(app.call("check", a.address, keccak256(b"hello"), signature))
        waiting = a.spend_request(d, [W.call(TO, 1)], deadline=A.FOREVER)
        ready = signed(a.freeze_request(forever=True), 2)                                             # made in advance
        self.l.later(400 * 86400)
        a.submit(self.l.stranger, ready)                                                              # anyone can send it
        self.assertTrue(a.status()["frozen"])
        self.assertEqual(self.l.refused(a, waiting), "Frozen")
        self.assertFalse(app.call("check", a.address, keccak256(b"hello"), signature))
        self.assertEqual(self.l.refused(a, ready), "Frozen")
        self.l.pay(a.address, COIN)                                                                   # it can still receive
        a.submit(self.l.payer, signed(a.reset_request(), 1, 2))                                       # same keys, running again
        self.assertEqual(self.l.refused(a, waiting), "InvalidSignature")                              # and nothing from before counts
        self.pay(a, d)
        self.assertEqual(self.l.refused(a, ready), "InvalidSignature")                                # the old freeze is spent
        self.assertFalse(app.call("check", a.address, keccak256(b"hello"), signature))

    def test_freeze_needs_a_real_backup_key(self):
        a, d = self.l.account(tag=b"fakefreeze")
        r = a.freeze_request()
        s = d.sign(A.digest(r))
        self.assertEqual(self.l.refused(a, A.PQ0X.call("freeze", a.backups, 0, r["deadline"], s)), "InvalidSignature")
        self.assertEqual(self.l.refused(a, A.PQ0X.call("freeze", [d.public, *a.backups[1:]], 0, r["deadline"], s)), "InvalidKey")
        self.assertEqual(self.l.refused(a, A.PQ0X.call("freeze", a.backups, 3, r["deadline"], s)), "InvalidKey")
        r = signed(a.freeze_request(), 1)
        self.l.later(2 * 86400)
        self.assertEqual(self.l.refused(a, r), "InvalidTerms")

    def test_guarded_account_needs_two_keys_for_everything(self):
        a, d = self.l.account(guarded=True, tag=b"guarded")
        r = a.spend_request(d, [W.call(TO, 1)])
        with self.assertRaisesRegex(W.WalletError, "guarded"):
            a.data(r)
        self.assertEqual(self.l.refused(a, dict(r, guarded=False)), "InvalidKey")                     # daily key alone
        s = to_bytes(r["daily signature"])
        for backup_part, why in (((0, a.backups, s), "InvalidSignature"), ((0, a.backups, b""), "InvalidSignature"), ((3, a.backups, s), "InvalidKey"), ((0, [d.public] + a.backups[1:], s), "InvalidKey")):
            self.assertEqual(self.l.refused(a, A.PQ0X.call("execute", A.calls(r), A.terms(r), (s, *backup_part))), why)
        b = backup(1).sign(A.digest(r))
        self.assertEqual(self.l.refused(a, A.PQ0X.call("execute", A.calls(r), A.terms(r), (b, 0, a.backups, b))), "InvalidSignature")      # backup key alone
        for n in (1, 2, 3):
            a.submit(self.l.payer, signed(a.spend_request(d, [W.call(TO, n)]), n))
        r = signed(a.spend_request(d, [W.call(TO, 1)], submitter=self.l.payer.address, price=1000), 1)  # both checks are repaid
        before = self.l.balance(a.address)
        gas = int(a.send(self.l.payer, a.data(r))["gasUsed"], 16)
        self.assertGreater((before - self.l.balance(a.address) - 1) / (gas * 1000), 0.95)
        app, h = self.l.deploy("App"), keccak256(b"order")
        m = a.message_request(d, h)
        self.assertFalse(app.call("check", a.address, h, a.message_signature(dict(m, guarded=False))))
        self.assertTrue(app.call("check", a.address, h, a.message_signature(signed(m, 2))))
        a.submit(self.l.payer, signed(a.reset_request(guarded=False), 1, 2))                          # two backup keys switch it off
        self.pay(a, d)
        a.submit(self.l.payer, signed(a.reset_request(guarded=True), 1, 2))                           # and on
        self.assertEqual(self.l.refused(a, dict(a.spend_request(d, [W.call(TO, 1)]), guarded=False)), "InvalidKey")

    def test_backup_signatures_stay_on_their_chain(self):
        other = lab(8453)
        d = daily(29)
        i = A.Identity([backup(n).public for n in (1, 2, 4)], {29: (d.public, False), 8453: (d.public, False)})
        here, there = W.Account(self.l.chain, i), W.Account(other.chain, i)
        here.open(self.l.payer)
        there.open(other.payer)
        for r in (signed(here.freeze_request(), 1), signed(here.reset_request(new_daily=new_key(6)), 1, 2)):
            self.assertEqual(other.refused(there, r), "InvalidSignature")
        self.assertIsNone(self.l.refused(here, signed(here.reset_request(new_daily=new_key(6)), 1, 4)))
        self.assertEqual(there.status()["daily"], d.public)

    def test_reset_expires(self):
        a, d = self.l.account(tag=b"resetexpires")
        r = signed(a.reset_request(deadline=self.l.chain.now() + 60), 1, 2)
        self.l.later(120)
        self.assertEqual(self.l.refused(a, r), "InvalidTerms")

    def test_a_reset_signed_in_advance_survives_everything_but_another_reset(self):
        a, d = self.l.account(tag=b"advance")
        ready = signed(a.reset_request(new_daily=new_key(7), deadline=A.FOREVER), 1, 2)
        self.pay(a, d)
        a.submit(self.l.payer, signed(a.freeze_request(), 3))
        self.assertIsNone(self.l.refused(a, ready))
        self.assertEqual((a.status()["frozen"], a.status()["daily"]), (False, new_key(7).public))


if __name__ == "__main__":
    unittest.main()
