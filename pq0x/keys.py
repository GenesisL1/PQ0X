# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Secrets: the three backup phrases, the daily key and the encrypted files on disk.

Every key is an SLH-DSA-SHA2-128s key, whose safety rests on SHA-256 alone.
"""
import hashlib
import hmac
import json
import pathlib
import secrets
import unicodedata

from . import PROTOCOL, slh

WORDS = (pathlib.Path(__file__).parent / "words.txt").read_text().split()


def _derive(purpose, secret, n):
    return hashlib.shake_256(f"PQ0X/{PROTOCOL}/".encode() + purpose + b"\0" + secret).digest(n)


# ------------------------------------------------------------------ 24 words

def to_phrase(entropy):
    """32 secret bytes as 24 words (the BIP-39 word list and checksum)."""
    if len(entropy) != 32:
        raise ValueError("a backup phrase holds 32 bytes")
    n = int.from_bytes(entropy, "big") << 8 | hashlib.sha256(entropy).digest()[0]
    return " ".join(WORDS[n >> (11 * i) & 2047] for i in range(23, -1, -1))


def number(word):
    """The number of a word in the list, or None. Its first four letters are enough, and so are more of them: no two words begin with the same four."""
    return next((i for i, x in enumerate(WORDS) if x == word or (len(word) >= 4 and x.startswith(word))), None)


def from_phrase(text):
    words = text.lower().split()
    if len(words) != 24:
        raise ValueError(f"a backup phrase has 24 words, this one has {len(words)}")
    n = 0
    for at, w in enumerate(words, 1):
        if number(w) is None:
            raise ValueError(f"word {at} is not in the word list")
        n = n << 11 | number(w)
    entropy = (n >> 8).to_bytes(32, "big")
    if hashlib.sha256(entropy).digest()[0] != n & 255:
        raise ValueError("the words do not fit together. One of them is wrong or in the wrong place")
    return entropy


class Backup:
    """One of the three backup keys."""

    def __init__(self, entropy):
        self.entropy = entropy
        self.public, self._secret = slh.keygen(_derive(b"BACKUP", entropy, slh.SEED))

    @classmethod
    def new(cls):
        return cls(secrets.token_bytes(32))

    @classmethod
    def from_phrase(cls, text):
        return cls(from_phrase(text))

    @property
    def phrase(self):
        return to_phrase(self.entropy)

    def sign(self, digest):
        return slh.sign(digest, self._secret)


# ----------------------------------------------------------------- daily key

class Daily:
    """The daily key of one chain. One file holds the seed for all of them, and no key says anything about another."""

    def __init__(self, seed, chain):
        self.public, self._secret = slh.keygen(_derive(b"DAILY", seed + chain.to_bytes(32, "big"), slh.SEED))

    def sign(self, digest):
        return slh.sign(digest, self._secret)


def gas_secret(seed):
    """The private key of the wallet's gas account, an ordinary account that pays the network. It comes from the daily key's seed, so
    that one file and one passphrase hold both. It only goes one way: whoever breaks this key learns nothing about the seed."""
    for n in range(256):
        secret = _derive(b"GAS", seed + bytes([n]), 32)
        if 0 < int.from_bytes(secret, "big") < 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141:
            return secret


# ----------------------------------------------------------- encrypted files

def new_passphrase():
    return " ".join(secrets.choice(WORDS) for _ in range(7))  # 77 bits


def weakness(passphrase):
    """Why a passphrase is too easy to guess, or None."""
    p = passphrase.strip()
    if len(p) < 14:
        return "it is shorter than 14 characters"
    if len(set(p.lower())) < 7:
        return "it repeats a few characters"
    for n in range(1, len(p) // 2 + 1):
        if p == (p[:n] * (len(p) // n + 1))[:len(p)]:
            return "it repeats the same piece"
    codes = [ord(c) for c in p]
    if len({b - a for a, b in zip(codes, codes[1:])}) < 4:
        return "it follows a simple sequence"
    if any(w in p.lower().replace(" ", "") for w in ("password", "passphrase", "12345", "qwerty", "letmein", "pq0x", "genesisl1")):
        return "it contains a very common password"
    return None


def _stretch(passphrase, salt, n):
    if not hasattr(hashlib, "scrypt"):
        raise ValueError("this Python was built without scrypt. Install Python from python.org or your system's packages")
    words = unicodedata.normalize("NFKC", passphrase).strip()  # an accent can be a part of its letter or a sign of its own, and looks the same
    return hashlib.scrypt(words.encode(), salt=salt, n=n, r=8, p=1, maxmem=256 * n * 8, dklen=64)


def _tag(key, box):
    rest = {k: v for k, v in box.items() if k != "tag"}
    return hmac.new(key, json.dumps(rest, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def lock(secret, passphrase, kind, n=1 << 17):
    """Encrypt 32 bytes. The scrypt output is used once: one half is combined with them by XOR, the other half detects changes."""
    if len(secret) != 32:
        raise ValueError("only 32-byte secrets are stored")
    salt = secrets.token_bytes(32)
    key = _stretch(passphrase, salt, n)
    box = {"pq0x": PROTOCOL, "kind": kind, "scrypt": {"n": n, "r": 8, "p": 1}, "salt": salt.hex(),
           "data": bytes(a ^ b for a, b in zip(secret, key[:32])).hex()}
    box["tag"] = _tag(key[32:], box)
    return box


def unlock(box, passphrase, kind):
    if box.get("kind") != kind:
        raise ValueError(f"this file is a {box.get('kind')}, not a {kind}")
    n = box["scrypt"]["n"]
    if not 1 << 14 <= n <= 1 << 20:
        raise ValueError("unexpected scrypt setting")
    key = _stretch(passphrase, bytes.fromhex(box["salt"]), n)
    if not hmac.compare_digest(_tag(key[32:], box), box["tag"]):
        raise ValueError("wrong passphrase, or the file was changed")
    return bytes(a ^ b for a, b in zip(bytes.fromhex(box["data"]), key[:32]))
