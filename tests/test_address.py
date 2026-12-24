# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""One address everywhere, opened only by its owner."""
import random
import unittest

from lab import A, backup, C, COIN, daily, HOME, lab, W


class Address(unittest.TestCase):
    def setUp(self):
        self.l = lab()

    def test_local_address_matches_contract(self):
        rng = random.Random(82)
        for _ in range(25):
            chains = {rng.choice([29, 1, 8453, 2 ** 255 + rng.getrandbits(90), 1 + rng.getrandbits(40), 29 ^ 1 << rng.randrange(200)]):
                      (rng.randbytes(32), rng.random() < .5) for _ in range(rng.randrange(12))}
            chains.pop(0, None)
            i = A.Identity([rng.randbytes(32) for _ in range(3)], chains)
            self.assertEqual(A.PQ0X.result("predict", self.l.chain.call(HOME.kernel, A.PQ0X.call("predict", i.root))), i.address)
            listed = 29 in chains
            g = i.chains[29] if listed else (bytes([7]) * 32, False)

            def root(genesis, path, deadline):
                return A.PQ0X.result("accountRoot", self.l.chain.call(HOME.kernel, A.PQ0X.call("accountRoot", genesis, i.backups, path, deadline)))
            self.assertEqual(root(g, i.path(29), 0 if listed else 5), i.root)
            # every changed proof is refused or belongs to another address
            bitmap, siblings = i.path(29)
            changed = [(g, (bitmap, siblings), 5 if listed else 0), (g, (bitmap ^ 1 << rng.randrange(256), siblings), 0 if listed else 5),
                       (g, (bitmap, siblings + [rng.randbytes(32)]), 0 if listed else 5)]
            if siblings:
                changed += [(g, (bitmap, siblings[1:]), 0 if listed else 5), (g, (bitmap, [bytes(32)] + siblings[1:]), 0 if listed else 5),
                            (g, (bitmap, siblings[:-1] + [rng.randbytes(32)]), 0 if listed else 5)]
            if listed:
                changed.append(((g[0], not g[1]), (bitmap, siblings), 0))
            # an empty neighbour may not be written out, so every chain has exactly one proof
            level = next(n for n in range(256) if not bitmap >> n & 1)
            at = bin(bitmap & (1 << level) - 1).count("1")
            with self.assertRaises(C.RpcError) as e:
                root(g, (bitmap | 1 << level, siblings[:at] + [bytes(32)] + siblings[at:]), 0 if listed else 5)
            self.assertEqual(A.PQ0X.error(e.exception.data)[0], "InvalidProof")
            for c in changed:
                try:
                    self.assertNotEqual(root(*c), i.root)
                except Exception as e:
                    self.assertIn("reverted", str(e))

    def test_same_address_on_two_chains_whoever_installs(self):
        other = lab(8453)
        d1, d2 = daily(29), daily(8453)
        i = A.Identity([backup(n).public for n in (1, 2, 3)], {29: (d1.public, False), 8453: (d2.public, False)})
        self.assertEqual(self.l.chain.code(HOME.kernel), other.chain.code(HOME.kernel))
        for l, d in ((self.l, d1), (other, d2)):
            a = W.Account(l.chain, i)
            l.pay(a.address, COIN)                      # money can arrive first
            self.assertIsNone(a.status())
            a.open(l.stranger)                          # anyone may pay for opening
            s = a.status()
            self.assertEqual((s["daily"], s["epoch"], s["backups known"]), (d.public, 1, True))
            a.submit(l.payer, a.spend_request(d, [W.call("0x" + "51" * 20, COIN)]))
        self.assertEqual(self.l.balance("0x" + "51" * 20), other.balance("0x" + "51" * 20))

    def test_a_thief_cannot_open_the_address(self):
        owner = A.Identity([backup(n).public for n in (1, 2, 3)], {1: (daily(1).public, False)})
        thief = daily(29, seed=b"public test thief")
        # his own leaf gives another address, and the certificate needs two of the owner's keys
        mine = A.Identity(owner.backups, {1: owner.chains[1], 29: (thief.public, False)})
        self.assertNotEqual(mine.address, owner.address)
        a = W.Account(self.l.chain, owner)
        self.assertEqual(self.l.refused(a, A.PQ0X.call("activate", (thief.public, False), owner.backups, mine.path(29), 0, (0, 0, b"", b""), owner.root), to=HOME.kernel), "InvalidAccount")
        r = a.open_request(thief)
        for n in (4, 5):
            with self.assertRaises(ValueError):
                A.sign_with_backup(r, backup(n))
        A.sign_with_backup(r, backup(1))
        one = A.signature(r, backup(1).public)
        for pair, why in (((0, 1, one, one), "InvalidSignature"), ((0, 0, one, one), "InvalidKey"), ((0, 0, b"", b""), "InvalidKey")):
            data = A.PQ0X.call("activate", (thief.public, False), owner.backups, owner.path(29), r["deadline"], pair, owner.root)
            self.assertEqual(self.l.refused(a, data, to=HOME.kernel), why)

    def test_unlisted_chain_opens_with_any_two_backup_keys(self):
        for n, pair in enumerate(((1, 2), (1, 3), (2, 3))):
            i = A.Identity([backup(k).public for k in (1, 2, 3)], {1: (bytes([n + 1]) * 32, False)})
            a, d = W.Account(self.l.chain, i), daily(29, 40 + n)
            self.l.pay(a.address, 2 * COIN)
            with self.assertRaises(W.WalletError):
                a.open(self.l.payer)
            r = a.open_request(d)
            for k in pair:
                A.sign_with_backup(r, backup(k))
            a.open(self.l.payer, r)
            a.submit(self.l.payer, a.spend_request(d, [W.call("0x" + "52" * 20, COIN)]))
        self.assertEqual(self.l.balance("0x" + "52" * 20), 3 * COIN)

    def test_listed_chain_cannot_be_opened_another_way(self):
        i = A.Identity([backup(n).public for n in (1, 2, 3)], {29: (daily(29, 3).public, False)})
        a = W.Account(self.l.chain, i)
        r = a.open_request(daily(29, 4))
        A.sign_with_backup(r, backup(1))
        A.sign_with_backup(r, backup(2))
        self.assertEqual(self.l.refused(a, r, to=HOME.kernel), "InvalidAccount")
        for unused in ((1, 0, b"", b""), (0, 1, b"", b""), (0, 0, b"\1", b""), (0, 0, b"", b"\1")):                # nothing is signed, so nothing may be there
            self.assertEqual(self.l.refused(a, A.PQ0X.call("activate", i.chains[29], i.backups, i.path(29), 0, unused, i.root), to=HOME.kernel), "InvalidProof")
        a.open(self.l.payer)
        self.assertEqual(self.l.refused(a, a.open_data(), to=HOME.kernel), "reverted")     # only once

    def test_certificate_expires_and_stays_on_its_chain(self):
        other = lab(8453)
        i = A.Identity([backup(n).public for n in (1, 2, 3)], {1: (bytes([9]) * 32, False)})
        a, b = W.Account(self.l.chain, i), W.Account(other.chain, i)
        r = a.open_request(daily(29), deadline=self.l.chain.now() + 60)
        A.sign_with_backup(r, backup(1))
        A.sign_with_backup(r, backup(3))
        self.assertEqual(other.refused(b, r, to=HOME.kernel), "InvalidSignature")
        self.l.later(120)
        self.assertEqual(self.l.refused(a, r, to=HOME.kernel), "InvalidTerms")

    def test_bad_starting_keys_are_refused(self):
        b = [backup(n).public for n in (1, 2, 3)]
        for backups, g in ((b, (b[1], False)), (b, (bytes(32), False)), ([b[0], b[1], bytes(32)], (bytes([5]) * 32, False))):
            i = A.Identity(backups, {29: g})
            self.assertEqual(self.l.refused(W.Account(self.l.chain, i), W.Account(self.l.chain, i).open_data(), to=HOME.kernel), "InvalidKey")
        # the wallet would not make these, so the contract works out the address itself
        for twice in ([bytes(32), b[1], b[2]], [b[0], bytes(32), b[2]], [b[0], b[0], b[2]], [b[0], b[1], b[0]], [b[0], b[1], b[1]]):
            g, path = (daily(29).public, False), (0, [])
            root = A.PQ0X.result("accountRoot", self.l.chain.call(HOME.kernel, A.PQ0X.call("accountRoot", g, twice, path, 0)))
            data = A.PQ0X.call("activate", g, twice, path, 0, (0, 0, b"", b""), root)
            self.assertEqual(self.l.refused(None, data, to=HOME.kernel), "InvalidKey")

    def test_wallet_file_can_be_rebuilt_from_the_opening(self):
        i = A.Identity([backup(n).public for n in (1, 2, 3)], {29: (daily(29, 6).public, False), 1: (bytes([6]) * 32, True)})
        tx = W.Account(self.l.chain, i).open(self.l.payer)["transactionHash"]
        again, block = W.rebuild(self.l.chain, tx)
        self.assertEqual((again.address, again.chains, again.backups, again.home), (i.address, i.chains, i.backups, i.home))
        self.assertEqual(hex(block), self.l.chain.rpc("eth_blockNumber"))
        # a node that answers with somebody else's opening is found out
        thief = A.Identity([backup(n).public for n in (1, 5, 6)], {29: (daily(29, 7).public, False)})
        other = W.Account(self.l.chain, thief).open(self.l.payer)["transactionHash"]
        node = self.l.node

        def lying(method, params):
            return node(method, [other] if method == "eth_getTransactionByHash" else params)
        with self.assertRaisesRegex(W.WalletError, "does not fit this transaction hash"):
            W.rebuild(C.Chain(request=lying), tx)
        with self.assertRaisesRegex(W.WalletError, f"opened {thief.address}"):
            W.rebuild(C.Chain(request=lying), tx, i.address)

        def brief(method, params):                                                      # an archive without signatures
            answer = node(method, params)
            return {"result": dict(answer["result"], r="0x0", s="0x0")} if method == "eth_getTransactionByHash" else answer
        with self.assertRaisesRegex(W.WalletError, "leaves out the signature"):
            W.rebuild(C.Chain(request=brief), tx)
        self.assertEqual(W.rebuild(C.Chain(request=brief), tx, i.address)[0].address, i.address)

        def changed(**fields):
            def answer(method, params):
                got = node(method, params)
                return {"result": dict(got["result"], **fields)} if method == "eth_getTransactionByHash" else got
            return C.Chain(request=answer)
        with self.assertRaisesRegex(W.WalletError, "not in a block yet"):
            W.rebuild(changed(blockNumber=None), tx)
        for odd in ({"type": "0x7e"}, {"input": "0x"}):                                        # a kind of transaction that this program cannot check
            with self.assertRaisesRegex(W.WalletError, "does not fit this transaction hash"):
                W.rebuild(changed(**odd), tx)
        with self.assertRaisesRegex(W.WalletError, "did not open a PQ0X account"):
            W.rebuild(self.l.chain, "0x" + self.l.node.sent[0].hex())

    def test_an_opening_by_another_program(self):
        """The contract does not ask for the list of chains, so it can be missing. For one chain nothing is lost, for more the file cannot be rebuilt."""
        def plain(i):
            return C.send(self.l.chain, self.l.payer, HOME.kernel, A.PQ0X.call("activate", i.chains[29], i.backups, i.path(29), 0, (0, 0, b"", b""), i.root))["transactionHash"]
        b = [backup(n).public for n in (1, 2, 3)]
        one, two = A.Identity(b, {29: (daily(29, 61).public, True)}), A.Identity(b, {29: (daily(29, 62).public, False), 1: (bytes([6]) * 32, True)})
        again, _ = W.rebuild(self.l.chain, plain(one))
        self.assertEqual((again.address, again.chains), (one.address, one.chains))
        tx = plain(two)
        for address in (None, two.address):
            with self.assertRaisesRegex(W.WalletError, "another program sent it and left out the list of chains.*\n.*--from FILE"):
                W.rebuild(self.l.chain, tx, address)

    def test_whose_pq0x_an_opening_used(self):
        """The list says it, whatever the setting says. Without the list the setting counts."""
        other, b = self.l.payer.address, [backup(n).public for n in (1, 2, 3)]
        i = A.Identity(b, {29: (daily(29, 63).public, False), 1: (bytes([6]) * 32, True)})
        data = W.Account(self.l.chain, i).open_data()
        self.assertEqual(W.rebuild(self.l.chain, C.send(self.l.chain, self.l.payer, HOME.kernel, data)["transactionHash"], creator=other)[0].address, i.address)
        i = A.Identity(b, {29: (daily(29, 65).public, False)})
        data = W.Account(self.l.chain, i).open_data()
        tx = C.send(self.l.chain, self.l.payer, HOME.kernel, data[:data.index(W.MANIFEST)])["transactionHash"]
        self.assertEqual(W.rebuild(self.l.chain, tx, creator=HOME.creator)[0].address, i.address)
        with self.assertRaisesRegex(W.WalletError, "If yours has another creator"):
            W.rebuild(self.l.chain, tx, creator=other)

    def test_a_list_that_is_cut_off(self):
        i = A.Identity([backup(n).public for n in (1, 2, 3)], {29: (daily(29, 66).public, False)})
        tx = C.send(self.l.chain, self.l.payer, HOME.kernel, W.Account(self.l.chain, i).open_data()[:-40])["transactionHash"]
        for address in (None, i.address):
            with self.assertRaisesRegex(W.WalletError, "the list of chains in this transaction does not fit the address"):
                W.rebuild(self.l.chain, tx, address)

    def test_the_receipt_says_that_the_account_is_open(self):
        """The event of PQ0X in it is the proof. So a node that shows the account only a moment later, or that says nothing any more, does not matter. Without the event, or with one about another account, it is not taken for open."""
        for n, kind in enumerate(("late", "silent", "no event", "another account")):
            i, mined = A.Identity([backup(n).public for n in (1, 2, 3)], {29: (daily(29, 640 + n).public, False)}), []

            def node(method, params, i=i, mined=mined, kind=kind):
                if mined and kind == "silent":
                    raise C.NoAnswer("the line went dead")
                answer = self.l.node(method, params)
                if method == "eth_getCode" and params[0] == i.address:
                    return {"result": "0x"}
                if method == "eth_getTransactionReceipt" and answer["result"]:
                    mined.append(answer["result"]["transactionHash"])
                    logs = [] if kind == "no event" else [{**x, "topics": [x["topics"][0], "0x" + "00" * 12 + "77" * 20, *x["topics"][2:]]} if kind == "another account" else x for x in answer["result"]["logs"]]
                    return {"result": {**answer["result"], "logs": logs}}
                return answer
            with self.subTest(kind):
                a = W.Account(C.Chain(request=node), i)
                if kind in ("late", "silent"):
                    self.assertEqual(a.open(self.l.payer)["transactionHash"], mined[0])
                else:
                    with self.assertRaisesRegex(W.WalletError, "the transaction went through but the account is not open"):
                        a.open(self.l.payer)
                self.assertTrue(self.l.chain.code(i.address))

    def test_account_code_is_the_expected_forwarder(self):
        a, _ = self.l.account()
        self.assertEqual(self.l.chain.code(a.address).hex(), "36600557005b363d3d373d3d3d363d73" + HOME.kernel[2:].lower() + "5af43d82803e903d91603157fd5bf3")

    def test_shared_contract_cannot_be_used_as_an_account(self):
        self.assertEqual(A.PQ0X.result("status", self.l.chain.call(HOME.kernel, A.PQ0X.call("status")))[2], 0)
        empty = A.PQ0X.call("execute", [("0x" + "11" * 20, 0, b"", 30000)], (A.FOREVER, A.ZERO, 0, 0, 0, A.ZERO, 0), (b"", *A.NO_BACKUP))
        self.assertEqual(self.l.refused(W.Account(self.l.chain, A.Identity([b"1" * 32, b"2" * 32, b"3" * 32], {})), empty, to=HOME.kernel), "InvalidAccount")


if __name__ == "__main__":
    unittest.main()
