# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Where signatures.bin comes from: 1,000 times a public key, a message and a signature.

    sign.py make COUNT [FILE]     signatures number 0 to COUNT - 1. The signer mixes fresh randomness into each one, so every run gives others
    sign.py check [FILE] [A B]    makes every key, every message and every signature of a file again, or number A to B - 1, and compares all bytes. About 25 minutes for 1,000 on one processor

signatures.bin was made on 20 December 2026 with `make 1000`, by the program of PQ0X 0.9 alpha, which is `pq0x/slh.py` and `pq0x/keys.py` with another label:

- message number n is SHA-256("paper message n"),
- key number n is a backup key of the wallet: 48 bytes of SHAKE-256("PQ0X/0.9/BACKUP" || 0x00 || SHA-256("paper key n")) are the three seeds of SLH-DSA-SHA2-128s (FIPS 205, algorithm 18). The label names the contract
  of that day, so the program of a later release gives other keys for the same number unless it is set to this label, as it is here,
- each signature is that of algorithm 22 with an empty context, with 16 fresh random bytes for each. They are not kept. What they lead to, the value R, is the beginning of the signature, and everything after it follows from
  the key, the message and R. `check` takes R from the file and works the rest out."""
import hashlib
import hmac
import os
import pathlib
import sys
import types
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from pq0x import keys, slh  # noqa: E402

LABEL, HERE, RECORD = "0.9", pathlib.Path(__file__).resolve().parent, 32 + 32 + 7856


def number(n):
    """The key and the message with this number."""
    with mock.patch.object(keys, "PROTOCOL", LABEL):
        return keys.Backup(hashlib.sha256(b"paper key %d" % n).digest()), hashlib.sha256(b"paper message %d" % n).digest()


def with_r(key, message, r):
    """The signature that begins with these 16 bytes."""
    known = types.SimpleNamespace(new=lambda *_: types.SimpleNamespace(digest=lambda: r), compare_digest=hmac.compare_digest)
    with mock.patch.object(slh, "hmac", known):
        return slh.sign(message, key._secret, workers=1)


def make(count, file):
    with open(file, "wb") as out:
        for n in range(count):
            key, m = number(n)
            out.write(key.public + m + key.sign(m))
            out.flush()


def check(file, a, b):
    data = pathlib.Path(file).read_bytes()
    assert len(data) % RECORD == 0, "this is no such file"
    b = b or len(data) // RECORD
    for n in range(a, b):
        r, (key, m) = data[n * RECORD:(n + 1) * RECORD], number(n)
        if r != key.public + m + with_r(key, m, r[64:80]):
            sys.exit(f"number {n} is not what this program makes")
    print(f"{b - a} keys, messages and signatures: every byte is the one that this program makes")


if __name__ == "__main__":
    what, *rest = sys.argv[1:] or [""]
    if what == "make" and rest:
        make(int(rest[0]), rest[1] if len(rest) > 1 else HERE / "signatures.new.bin")
    elif what == "check":
        check(rest[0] if len(rest) % 2 else HERE / "signatures.bin", *(map(int, rest[-2:]) if len(rest) > 1 else (0, 0)))
    else:
        sys.exit(__doc__)
