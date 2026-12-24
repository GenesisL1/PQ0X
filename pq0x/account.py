# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Addresses and digests, computed here and never taken from a server, so an offline machine knows what it signs."""
import datetime

from . import PROTOCOL
from .abi import Interface, checksum, decode, encode, to_bytes
from .installation import artifact, chain_name, coin, here, installation, networks
from .keccak import keccak256

PQ0X = Interface(artifact("PQ0X")["abi"])
_ACCOUNT = to_bytes(artifact("PQ0XAccount")["bytecode"])
# What an open account is made of: these two pieces with PQ0X's address between them.
_FORWARDER = to_bytes("0x36600557005b363d3d373d3d3d363d73"), to_bytes("0x5af43d82803e903d91603157fd5bf3")

GENESIS = "(bytes32,bool)"
CALLS = "(address,uint256,bytes,uint64)[]"
TERMS = "(uint64,address,uint128,uint128,uint16,address,uint96)"
KEYS = "(bytes32,bytes32[3],bool,address,uint64)"
AUTH = "(bytes,uint8,bytes32[3],bytes)"
ZERO = "0x" + "00" * 20
FOREVER = (1 << 64) - 1
NO_BACKUP = (0, [bytes(32)] * 3, b"")
# What freezing does, and what it does not. A token keeps its own list of who may take from whom.
PAUSED = "New wallet payments and signatures are paused. Existing token permissions may still apply."


def _tag(purpose):
    return keccak256(f"PQ0X/{PROTOCOL}/".encode() + purpose)


def _digest(purpose, chain, account, types, values):
    return keccak256(encode(["bytes32", "uint256", "address"] + types, [_tag(purpose), chain, account] + values))


def leaf(chain, genesis):
    return keccak256(encode(["bytes32", "uint256", GENESIS], [_tag(b"LEAF"), chain, genesis]))


class Identity:
    """What an address commits to: three backup keys and, per chain, the state it may start with. It also belongs to
    one installation of PQ0X, named by its creator."""

    def __init__(self, backups, chains, creator=None):
        self.home = installation(creator) if creator else here()
        self.backups = [to_bytes(b) for b in backups]
        self.chains = {int(c): (to_bytes(daily), bool(guarded)) for c, (daily, guarded) in chains.items()}
        if len(self.backups) != 3 or len(set(self.backups)) != 3:
            raise ValueError("an account has three different backup keys")
        nodes = {c: leaf(c, g) for c, g in self.chains.items()}
        self._levels = []
        for _ in range(256):
            self._levels.append(nodes)
            up = {}
            for i in {i >> 1 for i in nodes}:
                up[i] = keccak256(nodes.get(2 * i, bytes(32)), nodes.get(2 * i + 1, bytes(32)))
            nodes = up
        self.root = keccak256(encode(["bytes32", "bytes32", "bytes32[3]"], [_tag(b"ROOT"), nodes.get(0, bytes(32)), self.backups]))
        init = _ACCOUNT + encode(["address", "bytes32", "bytes32"], [self.home.kernel, self.home.kernel_hash, self.root])
        self.address = checksum(keccak256(b"\xff", to_bytes(self.home.kernel), self.root, keccak256(init))[12:])
        self.code = to_bytes(self.home.kernel).join(_FORWARDER)

    def path(self, chain):
        """The neighbours of a chain's leaf, from the bottom up. Works for listed and unlisted chains."""
        bitmap, siblings = 0, []
        for level, nodes in enumerate(self._levels):
            other = nodes.get((chain >> level) ^ 1)
            if other:
                bitmap |= 1 << level
                siblings.append(other)
        return bitmap, siblings


# ------------------------------------------------------------------ requests
# A request is a plain dictionary that says what is to be signed. The machine that signs computes the digest
# from it again, so a request can travel to an offline machine on a memory stick.

def accept(digest):
    return keccak256(encode(["bytes32", "bytes32"], [_tag(b"ACCEPT"), digest]))


def new_keys(r):
    n = r["keys"]
    return (to_bytes(n["daily"]), [to_bytes(b) for b in n["backups"]], n["guarded"], n["checker"], r["deadline"])


def calls(r):
    return [(c["target"], int(c["value"]), to_bytes(c["data"]), c["minGas"]) for c in r["calls"]]


def terms(r):
    t = r["terms"]
    return (r["deadline"], t["submitter"], int(t["maxGasPrice"]), int(t["maxRefund"]), t["feeRate"], t["feeToken"], int(t["feePrice"]))


def digest(r):
    kind, chain, account = r["kind"], int(r["chain"]), r["account"]

    def d(purpose, types, values):
        return _digest(purpose, chain, account, types, values)

    if kind == "open":
        g = r["genesis"]
        return d(b"OPEN", [GENESIS, "uint64"], [(to_bytes(g["daily"]), g["guarded"]), r["deadline"]])
    if kind == "freeze":
        return d(b"FREEZE", ["uint64", "uint64"], [r["backupNonce"], r["deadline"]])
    if kind == "reset":
        return d(b"RESET", ["uint64", KEYS], [r["backupNonce"], new_keys(r)])
    if kind == "spend":
        return d(b"SPEND", ["uint64", "uint64", "bytes32", TERMS], [r["epoch"], r["nonce"], keccak256(encode([CALLS], [calls(r)])), terms(r)])
    if kind == "message":
        return d(b"MESSAGE", ["uint64", "bytes32", "address", "uint64"], [r["epoch"], to_bytes(r["hash"]), r["caller"], r["deadline"]])
    raise ValueError(f"unknown request: {kind!r}")


def sign_with_backup(r, backup):
    """Sign a request with a backup key. A key that the request is about to add shows that it works. If the checker
    changes, the keys that stay do that as well."""
    mine, d = _hex(backup.public), digest(r)
    now, shown = mine in map(_hex, r["backups"]), r["kind"] == "reset" and backup.public in new_keys(r)[1] and mine in r["prove"]
    if not now and not shown:
        raise ValueError("this phrase is not one of the account's backup keys")
    if now:
        r.setdefault("signatures", {})[mine] = _hex(backup.sign(d))
    if shown:
        r.setdefault("proofs", {})[mine] = _hex(backup.sign(accept(d)))


def signature(r, public):
    s = r.get("signatures", {}).get(_hex(public))
    return to_bytes(s) if s else None


def pair(r):
    """Two backup signatures in the form the contract takes, or None if they are not there yet."""
    have = [(i, signature(r, b)) for i, b in enumerate(r["backups"])]
    have = [(i, s) for i, s in have if s]
    if len(have) < 2:
        return None
    (i, a), (j, b) = have[:2]
    return i, j, a, b


def one(r):
    """The backup signature that a freeze or a guarded account needs."""
    for k, b in enumerate(r["backups"]):
        s = signature(r, b)
        if s:
            return k, [to_bytes(x) for x in r["backups"]], s
    return None


# ------------------------------------------------------------- in plain words

def amount(wei, decimals=18):
    whole, part = divmod(int(wei), 10 ** decimals)
    return f"{whole:,}" + (f".{part:0{decimals}d}".rstrip("0") if part else "")


def fee_words(fee, unit=None):
    """(receiver, share in hundredths of a percent, token, price in its base units) in words. `unit` is (symbol, decimals) of the token, if it said them."""
    price = f"{amount(fee[3], unit[1])} {unit[0]} of token {checksum(fee[2])}" if unit else f"{int(fee[3]):,} base units of token {checksum(fee[2])}"
    return " or ".join([f"{amount(fee[1], 2)}% of what is sent"] * (fee[1] > 0) + [f"{price} a payment"] * (int(fee[3]) > 0)) or "none"


def date(t):
    return datetime.datetime.fromtimestamp(t).strftime("%d %B %Y %H:%M")


def when(deadline):
    return "no time limit" if deadline >= 1 << 37 else "valid until " + date(deadline)


def message_hash(text):
    """The hash websites use for a text message (EIP-191)."""
    raw = text.encode()
    return keccak256(b"\x19Ethereum Signed Message:\n" + str(len(raw)).encode() + raw)


def visible(text):
    """Invisible and direction-changing characters could make a text look like another one."""
    return "".join(c if c.isprintable() else f"<U+{ord(c):04X}>" for c in text)


def _hex(x):
    return "0x" + to_bytes(x).hex()


def made_with(r):
    """The keys and chains the account's address was made with. The address proves them."""
    i = r["identity"]
    identity = Identity(i["backups"], {c: (g["daily"], g["guarded"]) for c, g in i["chains"].items()}, i["creator"])
    if identity.address != checksum(r["account"]):
        raise ValueError("the keys in this request do not belong to this address. Somebody changed the request")
    return identity


def describe(r):
    """What signing a request will do. Built from the same fields as the digest, so a request that was changed
    on the way cannot say one thing and do another."""
    chain = int(r["chain"])
    out = [f"Account  {checksum(r['account'])}", f"Chain    {chain_name(chain) if chain in networks() else f'{chain}, which this program does not know'}"]
    if len(r["backups"]) != 3:
        raise ValueError("a request names three backup keys")
    kind = r["kind"]
    if kind in ("open", "reset"):
        g = r["genesis"] if kind == "open" else r["keys"]
        out.append("Opens the account on this chain with:" if kind == "open" else "Sets the account to exactly these keys and unfreezes it:")
        out.append(f"  daily key     {_hex(g['daily'])}")
        out.append(f"  spending      {'daily key AND one backup key' if g['guarded'] else 'daily key alone'}")
        if kind == "reset":
            made = made_with(r)
            if not g["guarded"] and made.chains.get(chain, (0, False))[1]:
                out[-1] += "   CHANGED. The address was made so that a backup key has to sign too"
            for i in range(3):
                new, old = to_bytes(g["backups"][i]), to_bytes(r["backups"][i])
                out.append(f"  backup key {i + 1}  {_hex(new)}" + (f"   NEW, replaces {_hex(old)}" if new != old else "" if new == made.backups[i]
                           else "   WARNING: the address was made with another key. Sign only if you put this one there yourself"))
            if checksum(g["checker"]) != ZERO:
                out += [f"  checker       {checksum(g['checker'])}", "                DANGER: this contract decides which signatures are valid. Whoever controls its code controls",
                        "                the account. Continue only if you put it there yourself and checked its code"]
                if r.get("checker code"):
                    out.append(f"                The computer that made this request found code with the keccak256 {_hex(r['checker code'])} there")
    elif kind == "freeze":
        out += ["Freezes the account. Two backup keys are needed to start it again.", PAUSED]
    elif kind == "spend":
        for i, c in enumerate(r["calls"], 1):
            out += [f"{i}. {line}" if n == 0 else f"   {line}" for n, line in enumerate(_call_words(c, coin(chain), chain, r["account"]))]
        t = r["terms"]
        fee = [f"{amount(t['feeRate'], 2)}% of the coins and tokens that it sends, on top of them"] * (t["feeRate"] > 0)
        if int(t["feePrice"]):
            fee.append(f"{int(t['feePrice']):,} base units of token {checksum(t['feeToken'])} for the whole payment")
            hint = t.get("feeUnit")                                         # a hint that nobody signed, so it stays an "if"
            if isinstance(hint, list) and len(hint) == 2 and isinstance(hint[1], int) and 0 <= hint[1] < 256:
                fee[-1] += f". That is {amount(t['feePrice'], hint[1])} {visible(str(hint[0]))[:12]} if the token has {hint[1]} decimals"
        if fee:
            out.append("Service fee at most " + " or ".join(fee))
        if checksum(t["submitter"]) != ZERO:
            out.append(f"Only {checksum(t['submitter'])} can send it" + (f". The account repays the gas, at most {amount(t['maxRefund'])} {coin(chain)}" if int(t["maxRefund"]) else ""))
    elif kind == "message":
        out.append(f"Signs the message hash {_hex(r['hash'])}")
        out.append("  for " + ("any website or contract" if checksum(r["caller"]) == ZERO else checksum(r["caller"])))
        if r.get("text") is None:
            out.append("  The text behind this hash is unknown. It can be anything, even a permission to take your tokens.")
        elif message_hash(r["text"]) != to_bytes(r["hash"]):
            raise ValueError("the text in this request is not the text that would be signed. Somebody changed the request")
        else:
            out += ["  text: " + visible(line) for line in r["text"].split("\n")]
    until = when(r["deadline"])
    return out + [until[0].upper() + until[1:]]


def _exactly(types, body):
    """Decode, and refuse data that holds anything beyond these values."""
    values = decode(types, body)
    if encode(types, values) != body:
        raise ValueError("unusual encoding")
    return values


SWAP_SELF, SWAP_ROUTER, SWAP_ALL = "0x" + "00" * 19 + "01", "0x" + "00" * 19 + "02", 1 << 255     # "the one who called", "the router itself", "all that it holds"
SWAP_FACTORIES = [0, 1048576, 524288]                     # Aerodrome's concentrated pools: the router's flag for its first, second and third factory


def _swaps(chain):
    """The swaps of a network in page/networks.json."""
    return networks().get(int(chain), {}).get("swap")


def _hops(path, step):
    """The tokens of a path and, between them, a fee, a tick spacing with the flag of its factory, or stable as 1."""
    if (len(path) - 20) % (20 + step) or len(path) < 40 + step:
        raise ValueError("not a path")
    tokens, params, at = [], [], 0
    while True:
        tokens.append(checksum(path[at:at + 20]))
        if at + 20 == len(path):
            return tokens, params
        params.append(int.from_bytes(path[at + 20:at + 20 + step], "big"))
        at += 20 + step


def read_swap(c, chain):
    """A swap through a router of page/networks.json, read out of the bytes of its call: {venue, deadline, steps}, or None. The same as readSwap in the pages."""
    data = to_bytes(c["data"])
    venue = next((v for v in (_swaps(chain) or {}).get("venues", []) if checksum(v["router"]) == checksum(c["target"])), None)
    if not venue or data[:4].hex() != "3593564c":
        return None
    try:
        commands, inputs, deadline = _exactly(["bytes", "bytes[]", "uint256"], data[4:])
        aero, steps = venue["kind"] == "aerodrome", []
        tail = ["uint256[]"] if venue["kind"] == "uniswap" else ["bool"] if aero else []   # Uniswap's limits per pool, Aerodrome's "Uniswap's pools", none at PancakeSwap
        if not commands or len(commands) != len(inputs):
            return None
        for k, x in zip(commands, inputs):
            if k in (0x0B, 0x0C):
                to, n = _exactly(["address", "uint256"], x)
                steps.append({"kind": "wrap" if k == 0x0B else "unwrap", "to": to, "n": n})
                continue
            if k == 0x10:
                step = _read_v4(x) if venue.get("v4") else None
                if not step:
                    return None
                steps.append(step)
                continue
            if k not in (0x00, 0x08):
                return None
            v2 = k == 0x08
            to, n, least, path, payer, *more = _exactly(["address", "uint256", "uint256", "address[]" if not aero and v2 else "bytes", "bool", *tail], x)
            if payer or any(more):
                return None
            kind = ("pool" if v2 else "cl") if aero else ("v2" if v2 else "v3")
            tokens, params = ([checksum(a) for a in path], [0] * (len(path) - 1)) if not aero and v2 else _hops(path, 1 if v2 else 3)
            if len(tokens) < 2 or (kind == "pool" and any(p > 1 for p in params)) or (kind == "cl" and any(p & 0x180000 not in SWAP_FACTORIES or not p & 0x7FFFF for p in params)):
                return None
            steps.append({"kind": "swap", "type": kind, "tokens": tokens, "params": params, "to": to, "n": n, "min": least})
        return {"venue": venue, "deadline": deadline, "steps": steps}
    except (ValueError, IndexError):
        return None


V4_SWAP = "(address,(address,uint24,int24,address,bytes)[],uint256[],uint128,uint128)"


def _read_v4(data):
    """A swap through pools of Uniswap v4 as the wallet makes it: SETTLE, SWAP_EXACT_IN and TAKE, without hooks or limits per pool. The same as readV4 in the pages."""
    actions, params = _exactly(["bytes", "bytes[]"], data)
    if actions.hex() != "0b070e" or len(params) != 3:
        return None
    into, n, payer = _exactly(["address", "uint256", "bool"], params[0])
    (start, path, limits, amount_in, least), = _exactly([V4_SWAP], params[1])
    out, to, take = _exactly(["address", "address", "uint256"], params[2])
    if payer or checksum(into) != checksum(start) or limits or amount_in or take or not path or checksum(path[-1][0]) != checksum(out):
        return None
    if any(checksum(hooks) != ZERO or extra or fee > 1_000_000 or spacing < 1 for _, fee, spacing, hooks, extra in path):
        return None
    return {"kind": "swap", "type": "v4", "tokens": [checksum(start), *(checksum(p[0]) for p in path)], "params": [[fee, spacing] for _, fee, spacing, _, _ in path], "to": to, "n": n, "min": least}


def _pool_words(venue, kind, p):
    if kind == "v4":
        return f"the {venue['name']} v4 pool with a fee of {amount(p[0], 4)}% and a tick spacing of {p[1]}, without hooks"
    if kind == "v3":
        return f"the {venue['name']} v3 pool with a fee of {amount(p, 4)}%"
    if kind == "v2":
        return f"a {venue['name']} v2 pool"
    if kind == "pool":
        return f"an Aerodrome {'stable' if p else 'volatile'} pool"
    return f"an Aerodrome concentrated pool (factory {SWAP_FACTORIES.index(p & 0x180000) + 1}, tick spacing {p & 0x7FFFF})"


def _swap_words(s, c, unit, chain, account):
    def who(a):
        a = checksum(a)
        return "this account" if a == checksum(SWAP_SELF) or account and a == checksum(account) else "the router, for the next step" if a == checksum(SWAP_ROUTER) else a

    def named(t):
        return unit if checksum(t) == ZERO else f"token {t}"

    def much(t, n):
        return f"{amount(n)} {unit}" if checksum(t) == ZERO else f"{n:,} base units of token {t}"
    wrapped = (_swaps(chain) or {}).get("wrapped")
    held = f"token {checksum(wrapped)}" if wrapped else "its wrapped coin"
    lines = [f"Swap through {s['venue']['name']}'s router {checksum(c['target'])}"]
    for x in s["steps"]:
        if x["kind"] == "wrap":
            whole = f"all the {unit} that it holds" if x["n"] == SWAP_ALL else f"{amount(x['n'])} {unit}"
            lines.append(f"It wraps {whole} into {held}, for {who(x['to'])}")
        elif x["kind"] == "unwrap":
            lines.append(f"It unwraps the {held} that it holds and sends at least {amount(x['n'])} {unit} to {who(x['to'])}")
        else:
            head = x["tokens"][0]
            every = f"all the {unit} that it holds" if checksum(head) == ZERO else f"all that it holds of token {head}"
            lines.append(f"It swaps {every if x['n'] == SWAP_ALL else much(head, x['n'])} for at least {much(x['tokens'][-1], x['min'])} and sends them to {who(x['to'])}")
            way = ", by way of " + " and ".join(named(t) for t in x["tokens"][1:-1]) if len(x["tokens"]) > 2 else ""
            lines.append("through " + ", then ".join(_pool_words(s["venue"], x["type"], p) for p in x["params"]) + way)
    lines.append("The router sets no time limit" if s["deadline"] >= 1 << 37 else f"The router refuses it after {date(s['deadline'])}")
    return lines


def _call_words(c, unit="coins", chain=None, account=None):
    """One call in words. Some functions mean one thing in a token and another one in an NFT contract, and nobody here knows which one this is. With the chain, a swap
    through a router of page/networks.json is read too, and with the account it says "this account" where that is the receiver."""
    data, to, value = to_bytes(c["data"]), checksum(c["target"]), int(c["value"])
    if not data:
        return [f"Send {amount(value)} {unit} to {to}"]
    f, body = data[:4].hex(), data[4:]
    swap = None if chain is None else read_swap(c, chain)
    words = _swap_words(swap, c, unit, chain, account) if swap else None
    try:
        if words:
            pass
        elif f == "a9059cbb":
            who, n = _exactly(["address", "uint256"], body)
            words = [f"Send {n:,} base units of token {to} to {who}"]
            if isinstance(c.get("decimals"), int) and 0 <= c["decimals"] < 256:  # a hint that nobody signed, so it stays an "if"
                words.append(f"That is {amount(n, c['decimals'])} if the token has {c['decimals']} decimals")
            else:
                words.append(f"If {to} is an NFT contract, this sends NFT number {n}")
        elif f == PQ0X.functions["setServiceFee"][0].hex():
            rate, token, price = _exactly(PQ0X.functions["setServiceFee"][1], body)
            what = ", or ".join(x for x in (rate and f"{amount(rate, 2)}% of what a payment sends", price and f"{price:,} base units of token {checksum(token)} for a whole payment") if x)
            words = [f"Set the service fee of PQ0X at {to}: {what or 'none'}"]
            if price and isinstance(c.get("decimals"), int) and 0 <= c["decimals"] < 256:
                words.append(f"That is {amount(price, c['decimals'])} if the token has {c['decimals']} decimals")
            words.append("It starts a day later")
        elif f == PQ0X.functions["setFeeReceiver"][0].hex():
            who = checksum(*_exactly(["address"], body))
            words = [f"Give the service fee of PQ0X at {to} to {who}", "That happens at once and cannot be undone: from then on only this address gets the fee, and only it can change the fee or pass it on"]
        elif f == "095ea7b3":
            who, n = _exactly(["address", "uint256"], body)
            words = [f"Let {who} take {'EVERY unit you own or will ever own' if n >= 1 << 255 else f'{n:,} base units'} of token {to}",
                     f"If {to} is an NFT contract, this lets {who} take NFT number {n}"]
        elif f in ("39509351", "d73dd623"):
            who, n = _exactly(["address", "uint256"], body)
            words = [f"Let {who} take {n:,} base units more of token {to} than before"]
        elif f in ("3177029f", "cae9ca51"):
            who, n, *extra = _exactly(["address", "uint256"] + ["bytes"] * (f == "cae9ca51"), body)
            words = [f"Let {who} take {'EVERY unit you own or will ever own' if n >= 1 << 255 else f'{n:,} base units'} of token {to}, and call it"
                     + (f" with {len(extra[0]):,} bytes of data" if extra and extra[0] else "")]
        elif f in ("daea85c5", "959b8c3f"):
            who, = _exactly(["address"], body)
            words = [f"Let {who} take EVERY unit you own or will ever own of token {to}"]
        elif f in ("558a7297", "110496e5", "eecea000"):
            who, yes = _exactly(["address", "bool"], body)
            words = [f"{'Let' if yes else 'Stop letting'} {who} move EVERYTHING that you have at {to}"]
        elif f == "fa6e671d":
            owner, who, yes = _exactly(["address", "address", "bool"], body)
            words = [f"{'Let' if yes else 'Stop letting'} {who} move EVERYTHING that {owner} has at {to}"]
        elif f == "c04a8a10":
            who, n = _exactly(["address", "uint256"], body)
            words = [f"Let {who} borrow {'ANY amount' if n >= 1 << 255 else f'{n:,} base units'} in your name through {to}"]
        elif f == "42232a4c":
            who, n = _exactly(["address", "uint256"], body)
            words = [f"Let {who} take {'EVERY unit you own' if n >= 1 << 255 else f'{n:,} base units'} of token {to} until this payment ends"]
        elif f == "426a8493":
            who, item, n = _exactly(["address", "uint256", "uint256"], body)
            words = [f"Let {who} take {'EVERY unit you own or will ever own' if n >= 1 << 255 else f'{n:,} base units'} of item number {item} of {to}"]
        elif f == "87517c45":
            token, who, n, until = _exactly(["address", "address", "uint160", "uint48"], body)
            words = [f"Let {who} take {'EVERY unit you own or will ever own' if n >= 1 << 159 else f'{n:,} base units'} of token {token} through {to}",
                     "That ends with the same block" if not until else f"That ends on {date(until)}" if until < 1 << 37 else "That has no end"]
        elif f == "42842e0e":
            a, b, n = _exactly(["address", "address", "uint256"], body)
            words = [f"Move NFT number {n} of {to} from {a} to {b}"]
        elif f == "23b872dd":
            a, b, n = _exactly(["address", "address", "uint256"], body)
            words = [f"Move {n:,} base units of token {to} from {a} to {b}", f"If {to} is an NFT contract, this moves NFT number {n}"]
        elif f == "f242432a":
            a, b, n, many, extra = _exactly(["address", "address", "uint256", "uint256", "bytes"], body)
            if not extra:
                words = [f"Move {many:,} of item number {n} of {to} from {a} to {b}"]
        elif f == "a22cb465":
            who, yes = _exactly(["address", "bool"], body)
            words = [f"{'Let' if yes else 'Stop letting'} {who} move EVERY NFT of {to}"]
    except ValueError:
        pass
    words = words or [f"Call {to}", f"function 0x{f}, {len(data):,} bytes of data, keccak256 {_hex(keccak256(data))}"]
    return words + ([f"AND send {amount(value)} {unit} to {to}"] if value else [])
