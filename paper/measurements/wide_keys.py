# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Keys that do not fit into 32 bytes, on the contract as it is. An account moves to the checker in WideChecker.sol, whose public keys have 64 bytes. It pays, signs a message,
freezes, and goes back to the built-in checker with new keys. A second account moves in small steps, one key at a time. What has to be refused on the way is refused.
usage: wide_keys.py SOLC. Writes results/wide_keys.json"""
import json, subprocess, sys
from meter import HERE, RESULTS
from lab import A, C, COIN, HOME, W, backup, checksum, daily, encode, keccak256, lab, to_bytes

KEY, SCHEME, NONE = keccak256(b"PQ0X/0.15/KEY"), keccak256(b"2 x SLH-DSA-SHA2-128s"), (0, [bytes(32)] * 3, b"")

class Wide:
    """A key of two parts. 32 bytes stand for its public key of 64."""
    def __init__(self, one, two):
        self.parts, self.long = (one, two), one.public + two.public
        self.public = keccak256(encode(["bytes32", "bytes32", "bytes"], [KEY, SCHEME, self.long]))
    def sign(self, digest): return self.long + b"".join(p.sign(digest) for p in self.parts)

asked = {"language": "Solidity", "sources": {"W": {"content": (HERE / "WideChecker.sol").read_text()}}, "settings": {"evmVersion": "paris", "viaIR": True, "optimizer": {"enabled": True, "runs": 200}, "metadata": {"bytecodeHash": "none"}, "outputSelection": {"*": {"*": ["evm.bytecode.object"]}}}}
out = json.loads(subprocess.run([sys.argv[1], "--standard-json"], input=json.dumps(asked), capture_output=True, text=True).stdout)
assert not [e for e in out.get("errors", []) if e["severity"] == "error"], out["errors"]
l = lab(); put = lambda until: l.put(bytes.fromhex(out["contracts"]["W"]["WideChecker"]["evm"]["bytecode"]["object"]) + encode(["address", "uint256"], [HOME.checker, until]), bytes(32)); checker = put(0)

to, gas, ask = checksum("0x" + "9a" * 20), {}, A.PQ0X
l.pay(to, 1)
old, backs = daily(29, 0, b"wide"), [backup(n) for n in (1, 2, 3)]
a = W.Account(l.chain, A.Identity([b.public for b in backs], {29: (old.public, False)})); a.open(l.payer); l.pay(a.address, 9 * COIN)
wide, wides = Wide(daily(29, 1, b"wide"), daily(29, 2, b"wide")), [Wide(backup(10 + n), backup(20 + n)) for n in range(3)]

read = lambda name, *x: ask.result(name, l.chain.call(a.address, ask.call(name, *x)))
send = lambda data: C.send(l.chain, l.payer, a.address, data)
def refused(what, data):
    try: l.chain.call(a.address, data, l.payer.address)
    except C.RpcError as e: reason = (ask.error(e.data) or ["reverted"])[0]; print(f"refused, {reason}: {what}"); gas.setdefault("refused", {})[what] = reason; return
    raise AssertionError(what + " was accepted")
def note(what, receipt, data): gas[what] = {"gas": int(receipt["gasUsed"], 16), "bytes": len(data)}; print(what, gas[what])
def reset(keys, signers, positions, current, proofs, change=lambda p: p):
    i, j = positions; digest = read("resetHash", keys); accept = A.accept(digest)
    return ask.call("reset", keys, current, (i, j, signers[i].sign(digest), signers[j].sign(digest)), change([k.sign(accept) for k in proofs]))
def pay(key, change=lambda s: s):
    calls, terms = [(to, 10 ** 6, b"", 2300)], (l.chain.now() + 600, A.ZERO, 0, 0, 0, A.ZERO, 0)
    return ask.call("execute", calls, terms, (change(key.sign(read("operationHash", calls, terms))), *NONE))

# to the other checker
plain, long = [b.public for b in backs], [w.public for w in wides]
keys = (wide.public, long, False, checker, l.chain.now() + 600)
refused("a move in which one new key does not sign", reset(keys, backs, (0, 2), plain, [wide, *wides[:2]]))
refused("a move in which an old key signs for a new one", reset(keys, backs, (0, 2), plain, [wide, *wides[:2], backs[2]]))
refused("a move with old keys that the new checker does not know", reset((old.public, plain, False, checker, keys[4]), backs, (0, 2), plain, [old, *backs]))
data = reset(keys, backs, (0, 2), plain, [wide, *wides]); note("move to keys of 64 bytes", send(data), data)
s = a.status(); assert (s["daily"], checksum(s["checker"]), s["epoch"]) == (wide.public, checker, 2), s

# payments and messages with a key of 64 bytes
before = l.balance(to); data = pay(wide); note("payment with a key of 64 bytes", send(data), data); assert l.balance(to) - before == 10 ** 6
flip = lambda at: lambda s: s[:at] + bytes([s[at] ^ 1]) + s[at + 1:]
refused("the same payment again", data)
refused("the old daily key", pay(old))
refused("another long key", pay(wides[0]))
refused("one bit of the long key changed", pay(wide, flip(40)))
refused("one bit of the first signature changed", pay(wide, flip(64 + 5000)))
refused("one bit of the second signature changed", pay(wide, flip(64 + 7856 + 5000)))
hash_, until = keccak256(b"a login"), l.chain.now() + 600
message = encode(["uint64", "address", A.AUTH], [until, A.ZERO, (wide.sign(read("messageHash", hash_, A.ZERO, until)), *NONE)])
assert read("isValidSignature", hash_, message)[:4].hex() == "1626ba7e"; print("a message is accepted")

# freeze, and back to the built-in checker with four new keys of 32 bytes
until = l.chain.now() + 600; data = ask.call("freeze", long, 1, until, wides[1].sign(read("freezeHash", until))); note("freeze with a key of 64 bytes", send(data), data)
refused("a payment while it is frozen", pay(wide))
new, news = daily(29, 3, b"wide"), [backup(30 + n) for n in range(3)]
refused("going back to keys that were replaced", reset((old.public, plain, False, A.ZERO, until), wides, (0, 1), long, [old, *backs]))
data = reset((new.public, [b.public for b in news], False, A.ZERO, until), wides, (1, 2), long, [new, *news]); note("move back to keys of 32 bytes", send(data), data)
before = l.balance(to); data = pay(new); send(data); assert l.balance(to) - before == 10 ** 6; print("the account pays with its new key")

# in small steps: first to a checker that accepts both kinds of keys for a day, with the old keys, and then one key after the other
old, wide = daily(29, 4, b"wide"), Wide(daily(29, 5, b"wide"), daily(29, 6, b"wide")); now, plain = list(backs), [b.public for b in backs]
a = W.Account(l.chain, A.Identity(plain, {29: (old.public, False)})); a.open(l.payer); l.pay(a.address, COIN); both = put(l.chain.now() + 86400)
def step(what, day, positions, proofs, after):
    n = (day.public, [k.public for k in after], False, both, l.chain.now() + 600); data = reset(n, now, positions, [k.public for k in now], proofs); note(what, send(data), data); now[:] = after
step("small step 1: the checker for both kinds, all keys stay", old, (0, 1), [old, *now], list(now))
step("small step 2: the daily key", wide, (0, 1), [wide], list(now))
for i, pair in enumerate(((1, 2), (0, 2), (0, 1))): step(f"small step {3 + i}: backup key {i + 1}", wide, pair, [wides[i]], [*now[:i], wides[i], *now[i + 1:]])
before = l.balance(to); data = pay(wide); send(data); assert l.balance(to) - before == 10 ** 6; print("the account pays with a key of 64 bytes")
odd = l.chain.now() + 600; one, two = read("freezeHash", odd), daily(29, 7, b"wide")
assert l.chain.call(both, keccak256(b"verify(bytes,bytes32,bytes)")[:4] + encode(["bytes", "bytes32", "bytes"], [two.public, one, two.sign(one)]))[:4] == keccak256(b"verify(bytes,bytes32,bytes)")[:4]
l.later(86400)
assert l.chain.call(both, keccak256(b"verify(bytes,bytes32,bytes)")[:4] + encode(["bytes", "bytes32", "bytes"], [two.public, one, two.sign(one)]))[:4] == b"\xff" * 4; print("after the day a key of 32 bytes counts no more")
before = l.balance(to); data = pay(wide); send(data); assert l.balance(to) - before == 10 ** 6; print("and a key of 64 bytes still does")
(RESULTS / "wide_keys.json").write_text(json.dumps(gas, indent=1))
