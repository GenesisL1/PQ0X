# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Runs a verifier on a local EVM (py-evm) and counts the hash chain steps of a signature.
It takes the contracts from the source code around this folder, and needs the Python packages in its requirements-test.txt."""
import os, sys, pathlib
PQ0X = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PQ0X), str(PQ0X / "tests")]
from lab import Node, N
from pq0x import slh
from pq0x.abi import to_bytes, encode

HERE = pathlib.Path(__file__).resolve().parent
RESULTS = HERE / "results"
RECORD = 32 + 32 + 7856                        # public key, message, signature

def signatures(file=HERE / "signatures.bin"):
    data = pathlib.Path(file).read_bytes(); assert len(data) % RECORD == 0
    for n in range(len(data) // RECORD):
        r = data[n * RECORD:(n + 1) * RECORD]; yield n, r[:32], r[32:64], r[64:]

def call(node, address, data):
    r = node._run({"to": address, "data": "0x" + data.hex()}, 60_000_000)
    return r.is_success, bytes(r.output), r.get_gas_used()

def steps(pk, m, s):
    """The chain steps in each of the seven layers, counted while checking the signature (FIPS 205, Algorithm 20)."""
    M = b"\0\0" + m
    base = slh._state(pk[:16]); cells = [s[i:i + 16] for i in range(0, 7856, 16)]
    picks, tree, leaf = slh._split(cells[0], pk, M); at = 1; word = leaf.to_bytes(4, "big"); roots = []
    for i, pick in enumerate(picks):
        index = (i << 12) + pick; head = slh._head(0, tree, 3) + word
        node = slh._hash(base, head + bytes(4) + index.to_bytes(4, "big"), cells[at])
        for z in range(1, 13):
            o = cells[at + z]; pair = o + node if index & 1 else node + o; index >>= 1
            node = slh._hash(base, head + z.to_bytes(4, "big") + index.to_bytes(4, "big"), pair)
        roots.append(node); at += 13
    node = slh._hash(base, slh._head(0, tree, 4) + word + bytes(8), b"".join(roots)); per = []
    for layer in range(7):
        word = leaf.to_bytes(4, "big"); ends = []; k = 0
        for i, d in enumerate(slh._digits(node)):
            x = cells[at + i]
            for st in range(d, 15):
                x = slh._hash(base, slh._head(layer, tree, 0) + word + i.to_bytes(4, "big") + slh._W[st], x); k += 1
            ends.append(x)
        per.append(k)
        node = slh._hash(base, slh._head(layer, tree, 1) + word + bytes(8), b"".join(ends)); at += 35; index = leaf
        for z in range(1, 10):
            o = cells[at + z - 1]; pair = o + node if index & 1 else node + o; index >>= 1
            node = slh._hash(base, slh._head(layer, tree, 2) + bytes(4) + z.to_bytes(4, "big") + index.to_bytes(4, "big"), pair)
        at += 9; tree, leaf = tree >> 9, tree & 511
    assert node == pk[16:]
    return per
