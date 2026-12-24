# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Everything a wallet does with an account on one chain. The command line in cli.py is a thin layer on top."""
from . import PROTOCOL, account as A, chain as C
from .abi import checksum, decode, encode, to_bytes
from .installation import WalletError, chain_name, coin, here, installation, networks
from .keccak import keccak256

MANIFEST = f"PQ0X {PROTOCOL} chains\0".encode()
LEAVES = "(uint256,bytes32,bool)[]"
# Gas around the calls themselves, for the repayment cap: checking one signature, calldata, bookkeeping.
OVERHEAD, SECOND_SIGNATURE = 1_400_000, 1_000_000
# Ethereum's limit for one transaction. With more than that, nodes with the newest gas rules measure new storage as if it were free.
ONE_TRANSACTION = 16_777_216
# What a transaction offers for a payment is worked out from these: the checks of its signatures, looking the service fee up, and delivering it for one call to somebody who has had nothing yet.
ONE_CHECK, SECOND_CHECK = 905_000, 900_000
FEE_LOOKUP, FEE_DELIVERY = 10_000, 35_000
# What it uses on average, apart from its calls: with one signature, more for the second one, more if the sender is paid back, also for the second signature, and delivering a service fee to somebody who has some already.
USUAL = {"one": 922_000, "second": 887_000, "back": 45_000, "backSecond": 34_000, "delivery": 10_000}
WHY = {
    "InvalidKey": "a key does not fit: it is not one of the account's, it is there twice, or it was replaced before and cannot come back",
    "InvalidSignature": "a signature is not valid for this account, chain or request",
    "InvalidTerms": "the request has expired or its terms do not fit",
    "InvalidProof": "the address proof is wrong for this chain, or a new key did not sign",
    "InvalidAccount": "the account is not open here, or the data does not belong to it",
    "InsufficientGas": "the transaction needs a higher gas limit",
    "Frozen": "the account is frozen. Two backup keys can start it again: pq0x reset",
    "Busy": "the account is in the middle of another operation",
    "RefundFailed": "the account cannot repay the gas",
    "InvalidBootstrap": "this can only be installed through the deployer",
    "NotFeeReceiver": "only whoever gets the service fee can change it or pass it on, and GenesisL1 never has one",
}
# Calls that give somebody a part of a token: approve, increaseAllowance, increaseApproval and both forms of approveAndCall.
# PQ0X refuses one that covers more than the account holds of the token at that moment.
APPROVALS = ("0x095ea7b3", "0x39509351", "0xd73dd623", "0x3177029f", "0xcae9ca51")


def takes_all(c):
    """Does this call give somebody all of a token, now and later, without an amount: approve(address) of some old tokens, authorizeOperator(address) of ERC-777, or setOperator or
    setApprovalForAll with a yes? PQ0X refuses them at a token, which is a contract that names its decimals."""
    return c["data"][:10] in ("0xdaea85c5", "0x959b8c3f") or c["data"][:10] in ("0x558a7297", "0xa22cb465") and (len(c["data"]) < 138 or int(c["data"][74:138], 16) > 0)


def explain(error):
    known = A.PQ0X.error(error.data) if isinstance(error, C.RpcError) else None
    if known and known[0] == "CallFailed":
        return f"call {known[1][0] + 1} failed"
    if known and known[0] == "ApprovalTooLarge":
        return f"call {known[1][0] + 1} approves more of a token than the account holds. PQ0X allows an approval of the balance at most"
    return WHY.get(known[0], str(known)) if known else str(error)


def share(n, rate):
    """The service fee of an amount, counted like the contract does it."""
    return n // 10000 * rate + n % 10000 * rate // 10000


def transfers(calls, rate=0):
    """{token: how much of it these calls send, with the service fee}"""
    out = {}
    for c in calls:
        if c["data"].startswith("0xa9059cbb") and len(c["data"]) >= 138:
            n = int(c["data"][74:138], 16)
            out[checksum(c["target"])] = out.get(checksum(c["target"]), 0) + n + share(n, rate)
    return out

def ask(chain, token, question, *values):
    """A number from a token, or None if it does not answer."""
    try:
        return int.from_bytes(chain.call(token, keccak256(question.encode())[:4] + encode(["address"] * len(values), values))[:32], "big")
    except C.RpcError:
        return None


def unit_of(chain, token):
    """(symbol, decimals) of a token, as it says them, or None."""
    places = ask(chain, token, "decimals()")
    try:
        raw = chain.call(token, keccak256(b"symbol()")[:4])
        symbol = decode(["string"], raw)[0] if len(raw) >= 64 else raw.rstrip(b"\0").decode()
    except (C.RpcError, ValueError, UnicodeDecodeError):
        symbol = None
    return (A.visible(symbol)[:12], places) if symbol and places is not None and 0 < places < 256 else None


# ------------------------------------------------------------------- an account

class Account:
    """One address on one chain."""

    def __init__(self, chain, identity, backups=None):
        self.chain, self.identity, self.address = chain, identity, identity.address
        self.backups = [to_bytes(b) for b in backups or identity.backups]

    def status(self):
        """None while the account is not open here."""
        code = self.chain.code(self.address)
        if not code:
            return None
        if code != self.identity.code:
            raise WalletError(f"there is other code at {self.address} on this chain. Do not use the address here")
        raw = self.chain.call(self.address, A.PQ0X.call("status"))
        names = ("guarded", "frozen", "epoch", "nonce", "backupNonce", "daily", "backupSet", "checker")
        s = dict(zip(names, A.PQ0X.result("status", raw)))
        s["backups known"] = s["backupSet"] == keccak256(encode(["bytes32[3]"], [self.backups]))
        return s

    def _open(self):
        s = self.status()
        if not s:
            raise WalletError("the account is not open on this chain yet. Run: pq0x open")
        if not s["backups known"]:
            raise WalletError("the account's backup keys have changed since this wallet file was written. Run: pq0x restore")
        return s

    def _request(self, kind, **fields):
        return {"pq0x": PROTOCOL, "kind": kind, "chain": self.chain.id(), "account": self.address,
                "backups": ["0x" + b.hex() for b in self.backups], **fields}

    def send(self, payer, data, to=None, **options):
        try:
            return C.send(self.chain, payer, to or self.address, data, **options)
        except C.RpcError as e:
            raise WalletError(explain(e)) from None

    # ---- opening

    def open_request(self, daily, guarded=False, deadline=None):
        """For a chain the address does not list: two of the original backup keys sign the starting state."""
        self._shared()
        r = self._request("open", genesis={"daily": "0x" + daily.public.hex(), "guarded": guarded},
                          deadline=deadline or self.chain.now() + 7 * 86400)
        r["backups"] = ["0x" + b.hex() for b in self.identity.backups]
        return r

    def open_data(self, request=None):
        chain, i = self.chain.id(), self.identity
        if request is None:
            if chain not in i.chains:
                raise WalletError(f"the address does not list chain {chain}, so two backup keys must sign to open it")
            genesis, deadline, pair = i.chains[chain], 0, (0, 0, b"", b"")
        else:
            g = request["genesis"]
            genesis, deadline, pair = (to_bytes(g["daily"]), g["guarded"]), request["deadline"], A.pair(request)
            if not pair:
                raise WalletError("two backup signatures are needed")
        # The contract ignores what follows its arguments. The list of chains and the creator go there, so that the
        # wallet file can be rebuilt from this transaction.
        leaves = [(c, *g) for c, g in sorted(i.chains.items())]
        return (A.PQ0X.call("activate", genesis, i.backups, i.path(chain), deadline, pair, i.root)
                + MANIFEST + encode([LEAVES, "address"], [leaves, i.home.creator]))

    def _shared(self):
        """A transaction to an address without code succeeds and does nothing, so look before sending one."""
        home = self.identity.home
        if home.state(self.chain, "PQ0X") is not True:
            raise WalletError(f"PQ0X is not installed on this chain. {home.way_in(self.chain)}")

    def open(self, payer, request=None, most=None):
        self._shared()
        receipt = self.send(payer, self.open_data(request), to=self.identity.home.kernel, most=most)
        done = [A.PQ0X.event(log) for log in receipt["logs"] if checksum(log["address"]) == self.identity.home.kernel]        # the receipt says it itself, so a node that stumbles now does not matter
        if not any(e and e[0] == "Activated" and checksum(e[1]["account"]) == self.address for e in done):
            raise WalletError("the transaction went through but the account is not open")
        return receipt

    # ---- using the daily key

    def budget(self, calls):
        """Find the least gas that each call needs to do all of its work. It is part of what the account signs, so nobody
        can send the request with too little for a contract that hides a failure further down. The calls themselves
        always get all the gas that the transaction has left."""
        def run(limits, gas):
            data = A.PQ0X.call("simulate", [(c["target"], int(c["value"]), to_bytes(c["data"]), g) for c, g in zip(calls, limits)])
            try:
                self.chain.call(self.address, data, gas=gas)
            except C.RpcError as e:
                got = A.PQ0X.error(e.data)
                if got and got[0] == "Simulated":
                    return got[1]
                raise WalletError(f"the node could not simulate this: {explain(e)}") from None
            raise WalletError("the node did not return a simulation")

        ok, gas = [False], ONE_TRANSACTION
        try:
            ok, used = run([0] * len(calls), gas)
        except WalletError:
            pass
        if not all(ok):  # a node that refuses this much gas, or calls that need more on a chain that allows it
            gas = None
            ok, used = run([0] * len(calls), gas)
        for n, (c, fine) in enumerate(zip(calls, ok), 1):
            if not fine and takes_all(c) and ask(self.chain, c["target"], "decimals()"):
                raise WalletError(f"call {n} would fail, so nothing was signed. It would let somebody take all of a token, now and later, and PQ0X allows an approval of what "
                                  "the account holds at most. Choose an amount")
            if not fine and c["data"][:10] in APPROVALS and len(c["data"]) < 138 and ask(self.chain, c["target"], "decimals()"):
                raise WalletError(f"call {n} would fail, so nothing was signed. It is an approval with fewer bytes than one needs. An old token would read "
                                  "the missing ones as zeros, which could stand for a far larger amount, so PQ0X refuses it")
            if not fine and c["data"][:10] in APPROVALS and int(c["data"][74:138] or "0", 16):
                raise WalletError(f"call {n} would fail, so nothing was signed. It approves {int(c['data'][74:138], 16):,} base units of {checksum(c['target'])}, "
                                  "and PQ0X allows an approval of what the account holds of a token at that moment, at most")
            if not fine:
                raise WalletError(f"call {n} would fail, so nothing was signed")
        limits = [max(30_000, u + u // 4 + 5_000) for u in used]
        for _ in range(8):
            ok, again = run(limits, gas)
            if all(ok) and all(x >= y for x, y in zip(again, used)):
                return [dict(c, minGas=g) for c, g in zip(calls, limits)]
            limits = [g * 2 for g in limits]
        raise WalletError("no gas budget makes these calls do the same work every time")

    def _running(self, s):
        if s["frozen"]:
            raise WalletError(WHY["Frozen"])
        return s

    def sign(self, r, daily):
        """Add the daily key's signature to a payment or a message. Until then nobody can use it."""
        if daily.public != self.login_state()["daily"]:
            raise WalletError("this daily key is not the one the account has on this chain")
        r["daily signature"] = "0x" + daily.sign(A.digest(r)).hex()
        return r

    def auth(self, r):
        backup = A.one(r)
        if r["guarded"] and not backup:
            raise WalletError("this account is guarded: one backup key must sign too")
        return (to_bytes(r["daily signature"]), *(backup if r["guarded"] else A.NO_BACKUP))

    def fees(self):
        """(the fee now, the one announced last, when that starts), each fee as (receiver, share, token, price). GenesisL1 never has one."""
        if self.chain.id() == 29:
            return (A.ZERO, 0, A.ZERO, 0), (A.ZERO, 0, A.ZERO, 0), 0
        return A.PQ0X.result("serviceFee", self.chain.call(self.identity.home.kernel, A.PQ0X.call("serviceFee")))

    def service_fee(self, until=None, as_price=False):
        """(share in hundredths of a percent, token, price in its base units), the highest that a payment can meet until then. Either
        the share or the price is 0. A change is announced a day ahead, so this is known. A price only works if its token
        stays the same until then, because the signer names the token."""
        now, coming, start = self.fees()
        plans = [now] + [coming] * (until is not None and start <= until)
        if not as_price:
            return max(p[1] for p in plans), A.ZERO, 0
        if not all(int(p[3]) for p in plans):
            raise WalletError("the service fee cannot be paid as a price here")
        if len({checksum(p[2]) for p in plans}) > 1:
            raise WalletError("the token of the price changes before this payment expires, so pay the share this time")
        return 0, checksum(now[2]), max(int(p[3]) for p in plans)

    def unit(self, token):
        return unit_of(self.chain, token)

    def shares(self, calls):
        """Does the service fee take a share of any of these calls? It does of coins and of tokens with decimals, and of nothing else,
        such as an NFT or a permission. A price would be paid for nothing then."""
        return any(int(c["value"]) for c in calls) or any(self._ask(token, "decimals()") for token in transfers(calls))

    def _ask(self, token, question, *values):
        return ask(self.chain, token, question, *values)

    def _enough_for_price(self, token, price, calls, unit):
        """The price comes on top of what the payment itself sends of that token."""
        have, sent = self._ask(token, "balanceOf(address)", self.address) or 0, transfers(calls).get(checksum(token), 0)
        if have < price + sent:
            say = (lambda n: f"{A.amount(n, unit[1])} {unit[0]}") if unit else (lambda n: f"{n:,} base units of {checksum(token)}")
            raise WalletError(f"the service fee is {say(price)}{' on top of what you send' if sent else ''}, and the wallet has {say(have)}")

    def payment(self, calls, submitter=None, price=0, deadline=None, fee_as_price=False):
        """A payment that nobody has signed yet. With a submitter the account repays that address for the gas. With `fee_as_price`
        the service fee is the price in its token instead of a share, if there is one."""
        s = self._running(self._open())
        deadline = deadline or self.chain.now() + 3600
        rate, token, flat = self.service_fee(deadline, fee_as_price)
        unit = self.unit(token) if flat else None
        if flat:
            self._enough_for_price(token, flat, calls, unit)
        calls = self.budget(calls) if any(not c.get("minGas") for c in calls) else calls
        cap = (OVERHEAD + SECOND_SIGNATURE * s["guarded"] + sum(c["minGas"] for c in calls) * 11 // 10) * price if submitter else 0
        terms = {"submitter": submitter or A.ZERO, "maxGasPrice": str(price if submitter else 0), "maxRefund": str(cap), "feeRate": rate, "feeToken": token, "feePrice": str(flat)}
        if unit:
            terms["feeUnit"] = list(unit)                      # for the screen of an offline machine only. Nobody signs it
        return self._request("spend", epoch=s["epoch"], nonce=s["nonce"], guarded=s["guarded"], calls=[dict(c, value=str(c["value"])) for c in calls],
                             terms=terms, deadline=deadline)

    def enough(self, r):
        """The service fee, and the gas that the account pays back, come on top of what a payment sends. Raise if there is too little for all of it."""
        rate, coins = r["terms"]["feeRate"], [int(c["value"]) for c in r["calls"]]
        need, have = sum(coins) + sum(share(n, rate) for n in coins) + int(r["terms"]["maxRefund"]), self.chain.balance(self.address)
        if need > have:
            raise WalletError(f"this takes {C.coins(need, up=True)} {coin(self.chain.id())} with {'the service fee' if rate else 'the gas'}, and the account has {C.coins(have)}")
        for token, need in transfers(r["calls"], rate).items() if rate else ():
            places, have = self._ask(token, "decimals()"), self._ask(token, "balanceOf(address)", self.address)
            if places and have is not None and need > have:  # the contract asks for decimals too, and takes no fee from anything else
                raise WalletError(f"this takes {A.amount(need, places)} of the token {token} with the service fee, and the account has {A.amount(have, places)}")

    def spend_request(self, daily, calls, **terms):
        """The same, signed by the daily key. The command line asks in between."""
        return self.sign(self.payment(calls, **terms), daily)

    def login_state(self):
        """Websites accept a signature before the account is open on a listed chain (ERC-6492)."""
        g = self.identity.chains.get(self.chain.id())
        if self.chain.code(self.address) or not g:
            return self._open()
        self._shared()
        return {"daily": g[0], "guarded": g[1], "epoch": 1, "frozen": False}

    def message(self, message_hash, caller=A.ZERO, deadline=None, text=None):
        """A message that nobody has signed yet."""
        s = self._running(self.login_state())
        return self._request("message", epoch=s["epoch"], guarded=s["guarded"], hash="0x" + to_bytes(message_hash).hex(), caller=caller,
                             deadline=deadline or self.chain.now() + 600, **({} if text is None else {"text": text}))

    def message_request(self, daily, message_hash, **terms):
        """The same, signed by the daily key."""
        return self.sign(self.message(message_hash, **terms), daily)

    def message_signature(self, r):
        """What a website or contract passes to isValidSignature. For an account that is not open yet, the
        call that opens it comes along."""
        plain = encode(["uint64", "address", A.AUTH], [r["deadline"], r["caller"], self.auth(r)])
        if self.chain.code(self.address):
            return plain
        return encode(["address", "bytes", "bytes"], [self.identity.home.kernel, self.open_data(), plain]) + b"\x64\x92" * 16

    # ---- using backup keys

    def freeze_request(self, forever=False):
        s = self._open()
        return self._request("freeze", backupNonce=s["backupNonce"], deadline=A.FOREVER if forever else self.chain.now() + 86400)

    def reset_request(self, new_daily=None, backups=None, guarded=None, checker=None, daily=None, deadline=None):
        """Two backup keys set the account to these keys. What is not given stays as it is. Every new key signs too.
        With another checker all keys do, so `daily` is needed then, the daily key that stays."""
        s = self._open()
        old = [to_bytes(b) for b in self.backups]
        if new_daily and new_daily.public == s["daily"]:
            raise WalletError("the account already has this daily key")
        n = {"daily": new_daily.public if new_daily else s["daily"], "backups": [to_bytes(b) for b in backups or old],
             "guarded": s["guarded"] if guarded is None else guarded, "checker": checksum(checker or s["checker"])}
        everything = n["checker"] != checksum(s["checker"])
        daily_too = everything or n["daily"] != s["daily"]
        prove = [n["daily"]] * daily_too + [b for a, b in zip(old, n["backups"]) if everything or a != b]
        r = self._request("reset", backupNonce=s["backupNonce"], deadline=deadline or self.chain.now() + 7 * 86400,
                          keys=dict(n, daily="0x" + n["daily"].hex(), backups=["0x" + b.hex() for b in n["backups"]]), prove=["0x" + k.hex() for k in prove])
        # With this an offline machine can tell which backup keys are really the owner's.
        r["identity"] = {"creator": self.identity.home.creator, "backups": ["0x" + b.hex() for b in self.identity.backups],
                         "chains": {str(c): {"daily": "0x" + g[0].hex(), "guarded": g[1]} for c, g in self.identity.chains.items()}}
        if daily_too:
            signer = new_daily or daily
            if not signer or signer.public != n["daily"]:
                raise WalletError("the account's daily key has to show that it works with the new checker. Add the key, or set a new one")
            r["proofs"] = {"0x" + signer.public.hex(): "0x" + signer.sign(A.accept(A.digest(r))).hex()}
        return r

    # ---- sending a signed request

    def data(self, r):
        kind = r["kind"]
        backups = [to_bytes(b) for b in r["backups"]]
        if kind == "open":
            return self.open_data(r)
        if kind == "spend":
            return A.PQ0X.call("execute", A.calls(r), A.terms(r), self.auth(r))
        if kind == "freeze":
            backup = A.one(r)
            if not backup:
                raise WalletError("one backup signature is needed")
            return A.PQ0X.call("freeze", backups, backup[0], r["deadline"], backup[2])
        if kind == "reset":
            two, proofs = A.pair(r), [r.get("proofs", {}).get(k) for k in r["prove"]]
            if not two:
                raise WalletError("two backup signatures are needed")
            if None in proofs:
                raise WalletError("every new key must sign too")
            return A.PQ0X.call("reset", A.new_keys(r), backups, two, [to_bytes(p) for p in proofs])
        raise WalletError(f"cannot send a request of kind {kind}")

    def check(self, r, sender=None):
        """Raise if the contract would refuse this request by now, and say why. `sender` is the account that pays for it."""
        if int(r["chain"]) != self.chain.id() or checksum(r["account"]) != self.address:
            raise WalletError(f"this request is for {checksum(r['account'])} on {chain_name(int(r['chain']))}")
        kind = r["kind"]
        if self.chain.now() > r["deadline"]:
            raise WalletError("this request has expired. Make it again")
        if kind == "open":
            if self.status():
                raise WalletError("the account is already open on this chain")
            return
        s = self.login_state() if kind == "message" else self._open()
        if kind != "reset":
            self._running(s)
        same = {"spend": ("epoch", "nonce", "guarded"), "message": ("epoch", "guarded")}.get(kind, ("backupNonce",))
        if any(r[n] != s[n] for n in same):
            raise WalletError("another payment or a change of keys came first, so this request does not fit any more. Make it again")
        if kind == "spend":
            (_, rate, token, price), flat = self.fees()[0], int(r["terms"]["feePrice"])
            if (price > flat or checksum(token) != checksum(r["terms"]["feeToken"])) if flat and price else (rate > r["terms"]["feeRate"]):
                raise WalletError("the service fee is higher now than this request accepts, or its token changed. Make it again")
        who = r["terms"]["submitter"] if kind == "spend" else A.ZERO
        if sender and checksum(who) not in (A.ZERO, sender):
            raise WalletError(f"only {checksum(who)} can send this request, and the paying account here is {sender}")

    def gas(self, r=None, sender=A.ZERO):
        """(about how much gas a request takes, how much its transaction offers). Without a request: opening the account. A node cannot
        tell for a payment that the daily key has not signed yet, so that is a figure from experience."""
        if r and r["kind"] == "spend" and "daily signature" not in r:
            calls, t, two, back = [c["minGas"] for c in r["calls"]], r["terms"], bool(r["guarded"]), int(r["terms"]["maxRefund"]) > 0
            same = networks().get(int(r["chain"]), {}).get("moreGas", 0)  # what reading costs more on this network than on Ethereum
            shares = len(calls) if t["feeRate"] else int(t["feePrice"]) > 0
            offered, usual = same + ONE_CHECK + SECOND_CHECK * two, same + USUAL["one"] + USUAL["second"] * two + (USUAL["back"] + USUAL["backSecond"] * two) * back
            if int(r["chain"]) != 29:
                offered, usual = offered + FEE_LOOKUP + FEE_DELIVERY * shares, usual + FEE_LOOKUP + USUAL["delivery"] * shares
            return usual + sum(calls) * 4 // 5, (offered * 21 // 20 + sum(g * 64 // 63 + 45_000 for g in calls)) * 5 // 4
        opening = not r or r["kind"] == "open"
        tx = {"from": sender, "to": self.identity.home.kernel if opening else self.address, "data": "0x" + (self.open_data(r) if opening else self.data(r)).hex()}
        try:
            gas = int(self.chain.rpc("eth_estimateGas", tx), 16)
        except C.RpcError as e:
            raise WalletError(explain(e)) from None
        return gas, gas * 11 // 10

    def submit(self, payer, r, most=None):
        self.check(r, payer.address)
        options = {"most": most}
        if r["kind"] == "spend" and int(r["terms"]["maxRefund"]):
            options["price_cap"] = int(r["terms"]["maxGasPrice"])
        if r["kind"] == "open":
            return self.open(payer, r, most)
        receipt = self.send(payer, self.data(r), **options)
        if r["kind"] == "spend":
            done = [A.PQ0X.event(log) for log in receipt["logs"] if checksum(log["address"]) == self.address]
            if not any(e and e[0] == "Executed" for e in done):
                raise WalletError("the transaction went through but the account did nothing")
        return receipt


def call(target, value=0, data=b""):
    return {"target": checksum(target), "value": value, "data": "0x" + to_bytes(data).hex()}


def token_call(token, to, units, decimals=None):
    """With `decimals` the review can also show the amount the way people write it. The signature does not cover this hint."""
    c = call(token, 0, keccak256(b"transfer(address,uint256)")[:4] + encode(["address", "uint256"], [to, units]))
    return c if decimals is None else {**c, "decimals": decimals}


def nft_call(contract, owner, to, number):
    return call(contract, 0, keccak256(b"safeTransferFrom(address,address,uint256)")[:4] + encode(["address", "address", "uint256"], [owner, to, number]))


def changeable(code):
    """The instructions in a contract's code with which it could act differently tomorrow. None of them belongs into a signature checker."""
    names, found, i = {0x54: "SLOAD", 0x5C: "TLOAD", 0xF1: "CALL", 0xF2: "CALLCODE", 0xF4: "DELEGATECALL", 0xFF: "SELFDESTRUCT"}, [], 0
    while i < len(code):
        if code[i] in names and names[code[i]] not in found:
            found.append(names[code[i]])
        i += 1 + (code[i] - 0x5F if 0x60 <= code[i] <= 0x7F else 0)
    return found


def rebuild(chain, tx_hash, address=None, creator=None):
    """(identity, block number) from the transaction that opened an account. A lying node could name an account that belongs to
    somebody else, so either the transaction hash or the address has to fit."""
    tx = chain.rpc("eth_getTransactionByHash", tx_hash)
    if not tx:
        raise WalletError("this node does not know such a transaction")
    if not tx.get("blockNumber"):
        raise WalletError("this transaction is not in a block yet. Wait until it is")
    if address is None:
        try:
            fits = C.transaction_hash(tx) == to_bytes(tx_hash)
        except (KeyError, ValueError):
            fits = False
        if not fits:
            raise WalletError("the node's answer does not fit this transaction hash, or the node leaves out the signature.\n"
                              "Try another node, or add the address you expect: --address 0x...")
    data = to_bytes(tx["input"])
    selector, types, _ = A.PQ0X.functions["activate"]
    at = data.find(MANIFEST)
    if data[:4] != selector:
        raise WalletError("this transaction did not open a PQ0X account")
    args, chains = decode(types, data[4:]), None
    if at >= 0:
        try:
            leaves, creator = decode([LEAVES, "address"], data[at + len(MANIFEST):])
        except ValueError:
            raise WalletError("the list of chains in this transaction does not fit the address") from None
        chains = {c: (daily, guarded) for c, daily, guarded in leaves}
    home = installation(creator) if creator else here()
    if checksum(tx["to"] or A.ZERO) != home.kernel:
        raise WalletError(f"this transaction did not open an account of the PQ0X that {home.creator} made. If yours has another creator, name it first: pq0x creator 0x...")
    # Without the list this works only for an address that lists this one chain.
    identity = A.Identity(args[1], chains or {chain.id(): args[0]}, home.creator)
    if identity.root != args[5]:
        raise WalletError("the list of chains in this transaction does not fit the address" if chains else
                          "this transaction opened the account, but another program sent it and left out the list of chains. The wallet file cannot be rebuilt from it.\n"
                          "Use a copy of the file: pq0x restore NAME --from FILE")
    if address is not None and identity.address != checksum(address):
        raise WalletError(f"this transaction opened {identity.address}, not {checksum(address)}")
    return identity, int(tx["blockNumber"], 16)


def current_backups(chain, identity, first=0):
    """The account's backup keys on this chain. Replaced keys are found in the logs, the newest first."""
    acc = Account(chain, identity)
    s = acc.status()
    if not s or s["backups known"]:
        return acc.backups
    topic = next("0x" + t.hex() for t, e in A.PQ0X.events.items() if e[0] == "KeysChanged")
    last, step = int(chain.rpc("eth_blockNumber"), 16), 10_000
    while last >= first:
        start = max(first, last - step + 1)
        try:
            logs = chain.rpc("eth_getLogs", {"address": acc.address, "topics": [topic], "fromBlock": hex(start), "toBlock": hex(last)})
        except C.RpcError:
            if step < 40:
                raise
            step //= 4  # this node allows smaller searches only
            continue
        for log in reversed(logs):
            backups = A.PQ0X.event(log)[1]["backups"]
            if keccak256(encode(["bytes32[3]"], [backups])) == s["backupSet"]:
                return [to_bytes(b) for b in backups]
        last = start - 1
    raise WalletError("the logs of this node do not show the account's backup keys. Try another node")
