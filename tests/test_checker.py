# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The contract that checks signatures: against NIST's vectors, and how an account moves to another one."""
import hashlib
import json
import pathlib
import unittest
from unittest import mock

from eth.vm.forks.cancun.computation import CancunComputation
from eth.vm.memory import Memory

from lab import A, backup, daily, encode, HOME, keccak256, lab, N, to_bytes, W
from pq0x import slh

TO = "0x" + "78" * 20
V = json.loads((pathlib.Path(__file__).parent / "vectors.json").read_text())
B = bytes.fromhex


def as_the_standard_says(key, message, s):
    """FIPS 205, Algorithms 24, 20, 17, 13, 11 and 8, written down as they stand there, for SLH-DSA-SHA2-128s: (is the signature good, every input of SHA-256 in its order). It shares nothing with pq0x/slh.py."""
    seed, root, said, number = key[:16], key[16:], [], lambda b: int.from_bytes(b, "big")

    def sha(x):
        said.append(x)
        return hashlib.sha256(x).digest()

    def hashed(layer, tree, kind, a, b, c, m):                                      # Section 11.2.1, with the compressed address of 22 bytes
        return sha(seed + bytes(48) + bytes([layer]) + tree.to_bytes(8, "big") + bytes([kind]) + b"".join(x.to_bytes(4, "big") for x in (a, b, c)) + m)[:16]

    r, parts = s[:16], [s[i:i + 16] for i in range(16, 7856, 16)]
    digest = sha(r + seed + sha(r + seed + root + b"\0\0" + message) + bytes(4))[:30]
    picks, tree, leaf = [number(digest[:21]) >> 12 * (13 - i) & 4095 for i in range(14)], number(digest[21:28]) % 2 ** 54, number(digest[28:30]) % 2 ** 9
    roots = []
    for i, pick in enumerate(picks):                                                # fors_pkFromSig
        index = (i << 12) + pick
        node = hashed(0, tree, 3, leaf, 0, index, parts.pop(0))
        for height in range(1, 13):
            other, odd, index = parts.pop(0), index & 1, index >> 1
            node = hashed(0, tree, 3, leaf, height, index, other + node if odd else node + other)
        roots.append(node)
    node = hashed(0, tree, 4, leaf, 0, 0, b"".join(roots))
    for layer in range(7):                                                          # ht_verify
        digits = [number(node) >> 4 * (31 - i) & 15 for i in range(32)]
        total = sum(15 - d for d in digits)
        ends = []
        for i, d in enumerate(digits + [total >> 8 & 15, total >> 4 & 15, total & 15]):    # wots_pkFromSig
            x = parts.pop(0)
            for step in range(d, 15):
                x = hashed(layer, tree, 0, leaf, i, step, x)
            ends.append(x)
        node, index = hashed(layer, tree, 1, leaf, 0, 0, b"".join(ends)), leaf
        for height in range(1, 10):                                                 # the rest of xmss_pkFromSig
            other, odd, index = parts.pop(0), index & 1, index >> 1
            node = hashed(layer, tree, 2, 0, height, index, other + node if odd else node + other)
        tree, leaf = tree >> 9, tree & 511
    return node == root and not parts, said


class Toy:
    """A key of the toy scheme."""
    def __init__(self, n):
        self.secret = bytes([n]) * 64
        self.public = keccak256(self.secret)

    def sign(self, _):
        return self.secret


class Checker(unittest.TestCase):
    def setUp(self):
        self.l = lab()

    def ask(self, name, *args):
        data = keccak256(f"{name}({','.join(['bytes'] * len(args))})".encode())[:4] + encode(["bytes"] * len(args), args)
        return int.from_bytes(self.l.chain.call(HOME.checker, data), "big")

    def test_it_agrees_with_nist(self):
        good = 0
        for t in V["verify"]:
            key, message, context, signature = B(t["pk"]), B(t["message"]), B(t.get("context", "")), B(t["signature"])
            got = self.ask("verifyMessage", key, message, context, signature) if t["external"] else self.ask("verifyInternal", key, message, signature)
            self.assertEqual(got, int(t["testPassed"]), t["reason"])
            good += t["testPassed"]
        self.assertEqual((good, len(V["verify"])), (2, 8))
        for t in V["sign"]:
            key, message, context, signature = B(t["sk"])[32:], B(t["message"]), B(t.get("context", "")), B(t["signature"])
            self.assertEqual(self.ask("verifyMessage", key, message, context, signature) if t["external"] else self.ask("verifyInternal", key, message, signature), 1)

    def test_every_part_of_a_signature_counts(self):
        """One changed bit in each of its 491 pieces of 16 bytes, a changed key and a changed message."""
        b, m = backup(1), keccak256(b"message")
        s = b.sign(m)

        def fine(key, message, signature):
            return int.from_bytes(self.l.chain.call(HOME.checker, keccak256(b"verify(bytes,bytes32,bytes)")[:4] + encode(["bytes", "bytes32", "bytes"], [key, message, signature])), "big") >> 224 == 0x024ad318

        self.assertEqual((len(s), keccak256(b"verify(bytes,bytes32,bytes)")[:4].hex()), (7856, "024ad318"))     # ERC-7913
        self.assertTrue(fine(b.public, m, s))
        for at in range(0, 7856, 16):
            wrong = s[:at + at // 16 % 16] + bytes([s[at + at // 16 % 16] ^ 1 << at // 16 % 8]) + s[at + at // 16 % 16 + 1:]
            self.assertFalse(fine(b.public, m, wrong), at)
        for key, message, signature in ((backup(2).public, m, s), (b.public, keccak256(b"another"), s), (b.public, m, s[:-1]), (b.public, m, s + b"\0"), (b.public[:31], m, s), (b.public + b"\0", m, s), (b.public, m, b""), (bytes(32), bytes(32), bytes(7856))):
            self.assertFalse(fine(key, message, signature))
        for at in range(32):
            self.assertFalse(fine(b.public[:at] + bytes([b.public[at] ^ 128]) + b.public[at + 1:], m, s))

    def test_every_hash_is_the_one_of_the_standard(self):
        """The contract asks SHA-256 for exactly what the standard hashes, one input after the other, for good signatures and for bytes that are none. And it writes into no memory that is not its own:
        nothing below the free pointer once that stands, and never into the two words that Solidity relies on."""
        sha, write, key, m = bytes(19) + b"\2", Memory.write, backup(1).public, keccak256(b"every hash")
        good = [(backup(n).public, m, backup(n).sign(m)) for n in (1, 2)]
        for public, message, s in (*good, (key, m, bytes(7856)), (key, m, b"\xff" * 7856), (key, m, hashlib.shake_256(b"any bytes").digest(7856)), (key, keccak256(b"another"), good[0][2])):
            asked, written = [], []

            def listen(computation, own=CancunComputation._precompiles[sha]):
                asked.append(computation.msg.data_as_bytes)
                return own(computation)

            def note(memory, start, size, value):
                written.append((start, size, bytes(value)))
                return write(memory, start, size, value)

            with mock.patch.object(CancunComputation, "_precompiles", {**CancunComputation._precompiles, sha: listen}), mock.patch.object(Memory, "write", note):
                run = self.l.node._run({"to": HOME.checker, "data": "0x" + (keccak256(b"verify(bytes,bytes32,bytes)")[:4] + encode(["bytes", "bytes32", "bytes"], [public, message, s])).hex()}, 30_000_000)
            fine, said = as_the_standard_says(public, message, s)
            self.assertEqual((run.output[:4].hex() == "024ad318", asked), (fine, said))
            self.assertEqual(fine, (public, message, s) in good)
            last = max(i for i, (start, size, _) in enumerate(written) if start == 0x40)
            free = int.from_bytes(written[last][2], "big")
            self.assertTrue(all(start >= free for start, size, _ in written[last + 1:] if size))
            self.assertEqual([w for w in written if w[1] and w[0] < 0x80 and w[0] + w[1] > 0x40 and w[0] != 0x40], [])
            self.assertLessEqual(max(start + size for start, size, _ in written), free + 0x360 + 48 + 64)

    def test_it_agrees_with_the_wallet_program(self):
        for n in range(6):
            key, secret = slh.keygen(keccak256(b"public test %d" % n) + bytes([n]) * 16)
            m = keccak256(b"text %d" % n)
            self.assertEqual(self.ask("verifyInternal", key, b"\0\0" + m, slh.sign(m, secret)), 1)

    def test_it_comes_with_the_wallet_contract(self):
        self.assertEqual(keccak256(self.l.chain.code(HOME.checker)), HOME.code_hash["SLHDSA128sVerifier"])
        self.assertEqual(A.PQ0X.result("CHECKER", self.l.chain.call(HOME.kernel, A.PQ0X.call("CHECKER"))), HOME.checker)

    # ---- another checker for one account

    def move(self, a, numbers=(1, 2), **options):
        r = a.reset_request(**options)
        for n in numbers:
            A.sign_with_backup(r, backup(n))
        return r

    def test_the_same_checker_at_another_address(self):
        """It stands in for a corrected one. The account keeps its address, its keys and its money."""
        a, d = self.l.account(tag=b"corrected")
        other = self.l.put(to_bytes(N.artifact("SLHDSA128sVerifier")["bytecode"]), b"\1" * 32)
        with self.assertRaisesRegex(W.WalletError, "has to show that it works"):
            a.reset_request(checker=other)
        r = self.move(a, checker=other, daily=d)
        self.assertEqual(r["prove"], ["0x" + k.hex() for k in (d.public, *a.backups)])
        with self.assertRaisesRegex(W.WalletError, "every new key must sign too"):                 # the third backup key has to show it too
            a.data(r)
        A.sign_with_backup(r, backup(3))
        a.submit(self.l.payer, r)
        self.assertEqual(a.status()["checker"], other)
        a.submit(self.l.payer, a.spend_request(d, [W.call(TO, 1)]))
        # a later change of keys keeps it, and an empty entry goes back to the built-in one
        new = daily(29, 1, b"public test corrected")
        a.submit(self.l.payer, self.move(a, (2, 3), new_daily=new))
        self.assertEqual(a.status()["checker"], other)
        a.submit(self.l.payer, self.move(a, (1, 2, 3), checker=A.ZERO, daily=new))
        self.assertEqual(a.status()["checker"], A.ZERO)
        a.submit(self.l.payer, a.spend_request(new, [W.call(TO, 1)]))

    def test_a_checker_that_does_not_work_is_refused(self):
        """Nobody can lock the account with a wrong address, not even its owner."""
        a, d = self.l.account(tag=b"nochecker")
        for wrong, why in ((self.l.deploy("NoChecker").address, "InvalidSignature"), ("0x" + "cd" * 20, "reverted"), (HOME.kernel, "reverted"), (self.l.deploy("ToyChecker").address, "InvalidSignature")):
            self.assertEqual(self.l.refused(a, self.move(a, (1, 2, 3), checker=wrong, daily=d)), why)
        self.assertEqual((a.status()["epoch"], a.status()["checker"]), (1, A.ZERO))

    def test_moving_to_another_signature_scheme(self):
        """The old keys sign the move, the new ones show that they work with the new checker. From then on only those count."""
        a, d = self.l.account(tag=b"toy")
        toy = self.l.deploy("ToyChecker").address
        k = [Toy(n) for n in (4, 5, 6, 7)]
        r = self.move(a, new_daily=k[0], backups=[x.public for x in k[1:]], checker=toy)
        for x in k[1:]:
            A.sign_with_backup(r, x)
        a.submit(self.l.payer, r)
        a.backups = [x.public for x in k[1:]]
        a.submit(self.l.payer, a.spend_request(k[0], [W.call(TO, 1)]))
        r = a.spend_request(k[0], [W.call(TO, 1)])
        r["daily signature"] = "0x" + d.sign(A.digest(r)).hex()
        self.assertEqual(self.l.refused(a, r), "InvalidSignature")
        r = a.freeze_request()
        A.sign_with_backup(r, k[2])
        a.submit(self.l.payer, r)
        self.assertTrue(a.status()["frozen"])

    def test_one_key_cannot_bring_a_checker(self):
        a, d = self.l.account(tag=b"onekey")
        r = self.move(a, (1, 2, 3), checker=self.l.deploy("ToyChecker").address, daily=d)
        one = A.signature(r, backup(1).public)
        for pair in ((0, 1, one, one), (0, 2, one, one), (1, 2, one, one)):
            data = A.PQ0X.call("reset", A.new_keys(r), a.backups, pair, [to_bytes(r["proofs"][k]) for k in r["prove"]])
            self.assertEqual(self.l.refused(a, data), "InvalidSignature")


if __name__ == "__main__":
    unittest.main()
