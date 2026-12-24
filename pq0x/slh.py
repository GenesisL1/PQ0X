# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""SLH-DSA-SHA2-128s, the hash-based signature of FIPS 205 (pure mode, empty context).

Signing takes a second or two in Python because it computes about two million SHA-256 blocks. It is not
constant-time, so sign on a machine you trust.
"""
import hashlib
import hmac
import os
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

N, H_PRIME, D, A, K, WOTS = 16, 9, 7, 12, 14, 35
PUBLIC_KEY, SIGNATURE, SEED = 32, 7856, 48
WOTS_HASH, WOTS_PK, TREE, FORS_TREE, FORS_ROOTS, WOTS_PRF, FORS_PRF = range(7)

# hashlib goes through OpenSSL, which is slow for tiny inputs. CPython's own SHA-256 is the same function.
try:
    from _sha2 import sha256 as _sha256
except ImportError:
    _sha256 = hashlib.sha256

_W = [i.to_bytes(4, "big") for i in range(16)]


def _state(pk_seed):
    return _sha256(pk_seed + bytes(48))


def _hash(base, head, data):
    h = base.copy()
    h.update(head + data)
    return h.digest()[:N]


def _head(layer, tree, kind):
    return bytes([layer]) + tree.to_bytes(8, "big") + bytes([kind])


def _wots_leaf(base, sk_seed, layer, tree, pair):
    """Public key of one WOTS+ key pair."""
    word = pair.to_bytes(4, "big")
    prf = _head(layer, tree, WOTS_PRF) + word
    run = _head(layer, tree, WOTS_HASH) + word
    ends = []
    for i in range(WOTS):
        chain = i.to_bytes(4, "big")
        h = base.copy()
        h.update(prf + chain + _W[0] + sk_seed)
        x = h.digest()[:16]
        at = run + chain
        for step in range(15):
            h = base.copy()
            h.update(at + _W[step] + x)
            x = h.digest()[:16]
        ends.append(x)
    return _hash(base, _head(layer, tree, WOTS_PK) + word + bytes(8), b"".join(ends))


def _xmss(args):
    """Root of one tree of 512 WOTS+ keys and the path from one leaf."""
    pk_seed, sk_seed, layer, tree, leaf = args
    base = _state(pk_seed)
    nodes = [_wots_leaf(base, sk_seed, layer, tree, i) for i in range(1 << H_PRIME)]
    head = _head(layer, tree, TREE) + bytes(4)
    path = []
    for z in range(1, H_PRIME + 1):
        path.append(nodes[(leaf >> (z - 1)) ^ 1])
        at = head + z.to_bytes(4, "big")
        nodes = [_hash(base, at + i.to_bytes(4, "big"), nodes[2 * i] + nodes[2 * i + 1]) for i in range(len(nodes) // 2)]
    return nodes[0], path


def _digits(message):
    d = [x for b in message for x in (b >> 4, b & 15)]
    check = (sum(15 - x for x in d)) << 4
    return d + [(check >> 12) & 15, (check >> 8) & 15, (check >> 4) & 15]


def _wots_sign(base, sk_seed, layer, tree, pair, message):
    word = pair.to_bytes(4, "big")
    out = []
    for i, d in enumerate(_digits(message)):
        chain = i.to_bytes(4, "big")
        x = _hash(base, _head(layer, tree, WOTS_PRF) + word + chain + bytes(4), sk_seed)
        for step in range(d):
            x = _hash(base, _head(layer, tree, WOTS_HASH) + word + chain + _W[step], x)
        out.append(x)
    return b"".join(out)


def _fors_tree(base, sk_seed, tree, pair, i, pick):
    word = pair.to_bytes(4, "big")
    prf = _head(0, tree, FORS_PRF) + word + bytes(4)
    at = _head(0, tree, FORS_TREE) + word
    first = i << A
    nodes = []
    secret = b""
    for j in range(1 << A):
        index = (first + j).to_bytes(4, "big")
        s = _hash(base, prf + index, sk_seed)
        if j == pick:
            secret = s
        nodes.append(_hash(base, at + _W[0] + index, s))
    path = []
    for z in range(1, A + 1):
        path.append(nodes[(pick >> (z - 1)) ^ 1])
        level = at + z.to_bytes(4, "big")
        start = first >> z
        nodes = [_hash(base, level + (start + k).to_bytes(4, "big"), nodes[2 * k] + nodes[2 * k + 1]) for k in range(len(nodes) // 2)]
    return secret + b"".join(path), nodes[0]


def _fors(args):
    pk_seed, sk_seed, tree, pair, picks = args
    base = _state(pk_seed)
    return [_fors_tree(base, sk_seed, tree, pair, i, p) for i, p in picks]


def _split(r, pk, message):
    """H_msg, cut into the FORS picks, the bottom tree and its leaf."""
    inner = hashlib.sha256(r + pk + message).digest()
    digest = hashlib.sha256(r + pk[:N] + inner + bytes(4)).digest()[:30]
    md = int.from_bytes(digest[:21], "big")
    picks = [(md >> (12 * (13 - i))) & 4095 for i in range(K)]
    return picks, int.from_bytes(digest[21:28], "big") & ((1 << 54) - 1), int.from_bytes(digest[28:30], "big") & 511


def keygen(seed):
    """48 secret bytes to (public key, secret key)."""
    if len(seed) != SEED:
        raise ValueError("an SLH-DSA-128s seed has 48 bytes")
    sk_seed, sk_prf, pk_seed = seed[:16], seed[16:32], seed[32:]
    root, _ = _xmss((pk_seed, sk_seed, D - 1, 0, 0))
    pk = pk_seed + root
    return pk, sk_seed + sk_prf + pk


def sign(message, sk, randomize=True, workers=None):
    """Sign a message. With randomize=False the result is the deterministic variant of FIPS 205."""
    return sign_internal(b"\0\0" + message, sk, os.urandom(16) if randomize else sk[32:48], workers)


def sign_internal(message, sk, randomizer, workers=None):
    """FIPS 205 algorithm 19."""
    sk_seed, sk_prf, pk = sk[:16], sk[16:32], sk[32:]
    pk_seed = pk[:16]
    r = hmac.new(sk_prf, randomizer + message, hashlib.sha256).digest()[:16]
    picks, tree, leaf = _split(r, pk, message)
    jobs = []
    t, l = tree, leaf
    for layer in range(D):
        jobs.append((pk_seed, sk_seed, layer, t, l))
        t, l = t >> H_PRIME, t & 511
    numbered = list(enumerate(picks))
    halves = [(pk_seed, sk_seed, tree, leaf, numbered[:7]), (pk_seed, sk_seed, tree, leaf, numbered[7:])]
    workers = workers or min(8, os.cpu_count() or 1)
    try:
        if workers < 2:
            raise NotImplementedError
        with ProcessPoolExecutor(workers) as pool:
            forest, trees = pool.map(_fors, halves), list(pool.map(_xmss, jobs))
            forest = [x for part in forest for x in part]
    except (NotImplementedError, OSError, BrokenProcessPool):  # one processor, or a system that does not allow helpers
        forest, trees = [x for part in halves for x in _fors(part)], [_xmss(j) for j in jobs]
    base = _state(pk_seed)
    out = [r] + [s for s, _ in forest]
    node = _hash(base, _head(0, tree, FORS_ROOTS) + leaf.to_bytes(4, "big") + bytes(8), b"".join(root for _, root in forest))
    for (_, _, layer, t, l), (root, path) in zip(jobs, trees):
        out += [_wots_sign(base, sk_seed, layer, t, l, node)] + path
        node = root
    signature = b"".join(out)
    if not verify_internal(message, signature, pk):
        raise RuntimeError("the new signature does not verify; do not use this machine")
    return signature


def verify(message, signature, pk):
    return verify_internal(b"\0\0" + message, signature, pk)


def verify_internal(message, signature, pk):
    """FIPS 205 algorithm 20."""
    if len(signature) != SIGNATURE or len(pk) != PUBLIC_KEY:
        return False
    base = _state(pk[:16])
    cells = [signature[i:i + 16] for i in range(0, SIGNATURE, 16)]
    picks, tree, leaf = _split(cells[0], pk, message)
    at = 1
    word = leaf.to_bytes(4, "big")
    roots = []
    for i, pick in enumerate(picks):
        index = (i << A) + pick
        head = _head(0, tree, FORS_TREE) + word
        node = _hash(base, head + bytes(4) + index.to_bytes(4, "big"), cells[at])
        for z in range(1, A + 1):
            other = cells[at + z]
            pair = other + node if index & 1 else node + other
            index >>= 1
            node = _hash(base, head + z.to_bytes(4, "big") + index.to_bytes(4, "big"), pair)
        roots.append(node)
        at += A + 1
    node = _hash(base, _head(0, tree, FORS_ROOTS) + word + bytes(8), b"".join(roots))
    for layer in range(D):
        word = leaf.to_bytes(4, "big")
        ends = []
        for i, d in enumerate(_digits(node)):
            x = cells[at + i]
            for step in range(d, 15):
                x = _hash(base, _head(layer, tree, WOTS_HASH) + word + i.to_bytes(4, "big") + _W[step], x)
            ends.append(x)
        node = _hash(base, _head(layer, tree, WOTS_PK) + word + bytes(8), b"".join(ends))
        at += WOTS
        index = leaf
        for z in range(1, H_PRIME + 1):
            other = cells[at + z - 1]
            pair = other + node if index & 1 else node + other
            index >>= 1
            node = _hash(base, _head(layer, tree, TREE) + bytes(4) + z.to_bytes(4, "big") + index.to_bytes(4, "big"), pair)
        at += H_PRIME
        tree, leaf = tree >> H_PRIME, tree & 511
    return hmac.compare_digest(node, pk[16:])
