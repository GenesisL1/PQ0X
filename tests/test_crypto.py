# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The signer against NIST's vectors, and the small building blocks against known answers."""
import json
import pathlib
import unittest

from lab import C, backup, keccak256, keys
from pq0x import abi, slh

V = json.loads((pathlib.Path(__file__).parent / "vectors.json").read_text())
B = bytes.fromhex


def message(t):
    m = B(t["message"])
    c = B(t.get("context", ""))
    return bytes([0, len(c)]) + c + m if t["external"] else m


class Crypto(unittest.TestCase):
    def test_slh_dsa_matches_nist(self):
        for t in V["keygen"]:
            self.assertEqual(slh.keygen(B(t["skSeed"] + t["skPrf"] + t["pkSeed"]))[0].hex(), t["pk"].lower())
        for t in V["sign"]:
            sk = B(t["sk"])
            self.assertEqual(slh.sign_internal(message(t), sk, B(t["random"]) if t["random"] else sk[32:48]).hex(), t["signature"].lower())
        for t in V["verify"]:
            self.assertEqual(slh.verify_internal(message(t), B(t["signature"]), B(t["pk"])), t["testPassed"], t["reason"])

    def test_signatures_are_randomized_and_checked(self):
        b = backup(1)
        self.assertNotEqual(b.sign(b"x" * 32), b.sign(b"x" * 32))
        real, slh.verify_internal = slh.verify_internal, lambda *_: False           # a machine that makes mistakes
        try:
            with self.assertRaises(RuntimeError):
                b.sign(b"x" * 32)
        finally:
            slh.verify_internal = real

    def test_backup_phrases(self):
        self.assertEqual(keys.to_phrase(bytes(32)), "abandon " * 23 + "art")
        self.assertEqual(keys.to_phrase(b"\xff" * 32), "zoo " * 23 + "vote")
        b = backup(2)
        self.assertEqual(keys.Backup.from_phrase(b.phrase.upper().replace(" ", "\n ")).public, b.public)
        self.assertEqual(keys.Backup.from_phrase(" ".join(w[:4] for w in b.phrase.split())).public, b.public)
        self.assertEqual(keys.Backup.from_phrase(" ".join(w[:5] for w in b.phrase.split())).public, b.public)          # more than four letters as well
        self.assertIsNone(keys.number("abandonn"))
        w = b.phrase.split()
        for wrong in ("", b.phrase + " zoo", " ".join(w[:23]), " ".join(["nosuchword"] + w[1:]), " ".join([w[1], w[0]] + w[2:])):
            with self.assertRaises(ValueError):
                keys.from_phrase(wrong)

    def test_the_keys_of_different_chains_are_unrelated(self):
        seed = b"\7" * 32
        self.assertEqual(len({keys.Daily(seed, c).public for c in (1, 29, 8453)} | {keys.Backup(seed).public}), 4)
        self.assertEqual(keys.Daily(seed, 29).public, keys.Daily(seed, 29).public)

    def test_locked_files(self):
        box = keys.lock(b"\x2a" * 32, "correct horse battery", "daily key", n=1 << 14)
        self.assertEqual(keys.unlock(box, " correct horse battery ", "daily key"), b"\x2a" * 32)
        self.assertNotEqual(box["data"], keys.lock(b"\x2a" * 32, "correct horse battery", "daily key", n=1 << 14)["data"])
        for bad, p, kind in ((box, "correct horse batterY", "daily key"), (dict(box, data="00" * 32), "correct horse battery", "daily key"),
                             (dict(box, kind="paying account"), "correct horse battery", "paying account"), (box, "correct horse battery", "paying account"),
                             (dict(box, scrypt={"n": 2, "r": 8, "p": 1}), "correct horse battery", "daily key")):
            with self.assertRaises(ValueError):
                keys.unlock(bad, p, kind)

    def test_weak_passphrases(self):
        for p in ("aaaaaaaaaaaa", "aaaaaaaaaaaaaaaaaaaa", "abcabcabcabcabcabc", "Password123456789", "12345678901234567", "abcdefghijklmnopq", "short"):
            self.assertIsNotNone(keys.weakness(p), p)
        for _ in range(50):
            self.assertIsNone(keys.weakness(keys.new_passphrase()))

    def test_known_answers(self):
        self.assertEqual(keccak256(b"").hex(), "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")
        self.assertEqual(keccak256(b"a" * 136).hex(), keccak256(b"a" * 100, b"a" * 36).hex())
        self.assertEqual(abi.checksum("0x" + "5aaeb6053f3e94c9b9a09f33669435e7ef1beaed"), "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed")
        for wrong in ("0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAeD", "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAe", "5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed00"):
            with self.assertRaises(ValueError):
                abi.parse_address(wrong)
        self.assertEqual(C.Payer(b"\x46" * 32).address, "0x9d8A62f656a8d1615C1294fd71e9CFb3E4855A4F")       # from EIP-155
        # abi.encode(uint256(0x123), [0x456, 0x789], bytes10("1234567890"), "Hello, world!") from the ABI specification
        got = abi.encode(["uint256", "uint32[]", "bytes10", "bytes"], [0x123, [0x456, 0x789], b"1234567890", b"Hello, world!"])
        self.assertEqual(got.hex(), "0" * 61 + "123" + "0" * 62 + "80" + "31323334353637383930" + "0" * 44 + "0" * 62 + "e0" + "0" * 63 + "2" + "0" * 61 + "456"
                         + "0" * 61 + "789" + "0" * 63 + "d" + "48656c6c6f2c20776f726c6421" + "0" * 38)
        for wrong in ((["uint8"], [256]), (["bytes32"], [b"x"]), (["address"], [b"x"]), (["uint8[2]"], [[1]]), (["uint64"], [-1])):
            with self.assertRaises(ValueError):
                abi.encode(*wrong)


if __name__ == "__main__":
    unittest.main()
