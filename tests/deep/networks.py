#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The contract of this release on the real networks, in read-only calls. Nothing is sent, and nothing costs anything.

    python3 tests/deep/networks.py                every network of the wallet, with the nodes in page/networks.json
    python3 tests/deep/networks.py 143 137        some of them, by their numbers
    python3 tests/deep/networks.py 1=URL          through another node, and 1@26695073 or 1@26695073=URL about a block that you name
    python3 tests/deep/networks.py --save FILE    the same, and everything that came out as JSON, with the block that was asked about, its hash and every question
    python3 tests/deep/networks.py beside FILE    adds to that file what the same calls cost on an empty chain of this computer, so that the difference is what the network does. Needs anvil
    python3 tests/deep/networks.py again FILE     asks everything in that file once more, about the same blocks, and compares every step and every question
    python3 tests/deep/networks.py past           something else: what every node of the list still knows of old blocks
    python3 tests/deep/networks.py stats          and whether every node takes the question of the page Stats

A node can try out a transaction without carrying it out, and take some accounts for what they are not. So PQ0X can be used on a network where nobody has installed it, with the prices of
gas that hold there and with the tokens that are there. All keys are public ones, and the money is pretended. On each network

- the deployer installs PQ0X, and its code and the checker's are compared with this release,
- if the creator does that, the first service fee is in force, with a price where wL1 names 18 decimals,
- an account is opened, gets coins, and pays with a real signature,
- it pays coins and tokens with the service fee, once as a share and once as a price, and pays the gas back,
- an approval of more than the account has is refused,
- and a signed message is good for everybody but a token.

It asks each node about twenty questions, all of them about one block, and says what every step has cost. The signatures are the deterministic ones of FIPS 205, so the questions are the same in every run, and with the
number of the block anybody can ask them again, as long as a node remembers it. tests/deep/README.md has what came out on 22 December 2026, with the contract of that day.
"""
import contextlib
import datetime
import functools
import hashlib
import io
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from pq0x import PROTOCOL, __version__, account as A, chain as C, installation as N, keys, slh  # noqa: E402
from pq0x.abi import checksum, encode, to_bytes  # noqa: E402
from pq0x.keccak import keccak256  # noqa: E402

COIN, FAR, HAVE = 10 ** 18, 1 << 40, 10 ** 13
CREATOR, SOMEBODY, SHOP, SENDER, OTHER = checksum("0x" + "c7" * 20), *("0x" + x * 20 for x in ("91", "5e", "3b", "f0"))
DEPLOYER_CODE = N.DEPLOYER_INIT[14:]
# Where tokens keep what somebody has: the first places, those of upgradeable tokens, and the one of OpenZeppelin 5.
PLACES = [*range(13), 51, 52, 101, 151, 201, 0x52C63247E1F47DB19D5CE0460030C497F067CA4CEBF71BA98EEADABE20BACE00]
WRAPPED = {29: "0x59a153c0fD47C6c1F305Abdb8030A90Aa3001fe2"}
EIGHTEEN = "0x601260005260206000f3"                     # answers everything with 18, as a token does that names its decimals. On an empty chain it stands where wL1 is on the network

# Two small programs that make several calls in a row and return for each whether it worked, how much gas it took, and the first word of the answer. Each call is a byte that says what
# to do, the address, the value, the length of the data, and the data. 0 calls, 1 asks for the balance, 2 returns the code. The first program stands at SENDER.
CALLER = to_bytes("0x61c00060005b3681106016575061bfff190161c000f35b803560001a91600182013560601c6015830135926039603582013560e01c828183819501608037010193600286146092576060949560008052600114607b5760209160806000925a955af1905a91835203602082015260005160408201525b01906005565b505060018252600060208301523160408201526075565b823b80600080863c6000f3")
# The second one is the constructor of a contract, for nodes that do not take accounts for what they are not. It can also create a contract (3) and make a call that has to work and is not in the answer (4).
BUILDER = to_bytes("0x61011580380380916204000039620400000162020000620400005b82811061002e57506201ffff190162020000f35b805160001a91600182015160601c601583015192603581015160e01c9360398581840193010195806001146100f657806002146100ea57806003146100d157806004146100b7576005146100a9576060946020926000928380525a955af1905a918352036020820152600051604082015201915b919061001a565b306000524760205260406000f35b509060009396949184935af16100a2573d6000803e3d6000fd5b5090915094929194f06100a25761bad360005260206000fd5b833b80600080873c6000f35b50505060609250600182526000602083015231604082015201916100a256")


def step(to, data=b"", value=0, kind=0):
    return bytes([kind]) + to_bytes(to) + value.to_bytes(32, "big") + len(data).to_bytes(4, "big") + data


def function(signature, *values):
    return keccak256(signature.encode())[:4] + encode(signature[signature.index("(") + 1:-1].split(","), values)


@functools.lru_cache(None)
def backups():
    return [keys.Backup(hashlib.sha256(b"public test backup %d" % n).digest()).public for n in (1, 2, 3)]


class Network:
    def __init__(self, number, node, block=None):
        net = N.networks().get(number, {})
        self.id, self.chain, self.faults, self.sender, self.empty = number, C.Chain(node), [], SENDER, False
        self.name, self.coin = net.get("name", f"Chain {number}"), net.get("coin", "coins")
        self.tokens = {n: net[k] for n, k in (("USDC", "usdc"), ("wL1", "wl1")) if net.get(k)} or {f"wrapped {self.coin}": WRAPPED[k] for k in WRAPPED if k == number}
        if self.chain.id() != number:
            raise C.RpcError(f"this node belongs to chain {self.chain.id()}")
        # One block for everything, and a few blocks back, because of several machines behind one address some are slower than others.
        newest = int(self.chain.rpc("eth_blockNumber"), 16)
        self.block = hex(block if block is not None else newest - 5 if newest > 100 else newest)
        head = self.chain.rpc("eth_getBlockByNumber", self.block, False)
        if not head:
            raise C.RpcError(f"this node does not know block {int(self.block, 16)}")
        self.asked, self.log = [], {"id": number, "name": self.name, "node": node, "block": int(self.block, 16), "hash of the block": head["hash"], "time of the block": int(head["timestamp"], 16), "gas": {}, "tokens": {}, "steps": []}
        self.pretends = self.chain.rpc("eth_call", {"from": OTHER, "to": SENDER, "data": "0x" + step(OTHER, kind=1).hex()}, self.block, {SENDER: {"code": "0x" + CALLER.hex()}}) not in (None, "0x")
        self.before, self.home = b"", N.Installation(CREATOR)
        if not self.pretends:
            # The contract of the wrapped coin has coins, and one of its own would be the first that it creates. That one gets 50 of them and becomes the creator of an installation.
            self.rich = WRAPPED[number]
            self.tokens = {f"wrapped {self.coin}": self.rich}
            self.sender = N.created(self.rich, int(self.chain.rpc("eth_getTransactionCount", self.rich, self.block), 16))
            with mock.patch.object(N, "created", lambda by, n, made=N.created: made(by, n or 1)):
                self.home = N.Installation(self.sender)
            self.before = step(A.ZERO, N.DEPLOYER_INIT, kind=3)
        self.key = keys.Daily(hashlib.sha256(b"public real node test").digest(), number)
        with mock.patch.object(A, "installation", lambda _: self.home):
            self.me = A.Identity(backups(), {number: (self.key.public, False)}, CREATOR)
        self.install = step(self.home.deployer, bytes(32) + self.home.init)
        self.open = step(self.home.kernel, A.PQ0X.call("activate", (self.key.public, False), self.me.backups, self.me.path(number), 0, (0, 0, b"", b""), self.me.root))

    def run(self, steps, pretended, price=None, gas=10_000_000, by=OTHER):
        tx = {"gas": hex(gas), **({"gasPrice": hex(price)} if price else {})}
        if self.pretends:
            code = {SENDER: {"code": "0x" + CALLER.hex(), "balance": hex(1000 * COIN)}, by: {"balance": hex(10 ** 26)}}
            return self.ask({**tx, "from": by, "to": SENDER, "data": "0x" + steps.hex()}, {**code, **pretended})
        return self.ask({**tx, "from": self.rich, "value": hex(50 * COIN), "data": "0x" + (BUILDER + self.before + steps).hex(), "gas": hex(25_000_000)})

    def ask(self, tx, *pretended):
        """One question about the block. The file of a run names it: its data and what is pretended are long and always the same, so there it is their Keccak-256."""
        short = lambda x: "0x" + keccak256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hex()
        self.asked.append({**{k: v for k, v in tx.items() if k != "data"}, "keccak256 of the data": "0x" + keccak256(to_bytes(tx["data"])).hex(), **({"keccak256 of what is pretended": short(pretended[0])} if pretended else {})})
        return to_bytes(self.chain.rpc("eth_call", tx, self.block, *pretended))

    def results(self, *args, **more):
        r = self.run(*args, **more)
        return [(r[i + 31] == 1, int.from_bytes(r[i + 32:i + 64], "big"), r[i + 64:i + 96]) for i in range(0, len(r), 96)]

    def say(self, what, right, gas=None, more="", under=None):
        """A step and what it cost. `under` is where the file of a run has the gas too: ("gas", name), or the address of a token and what was done with it."""
        if not right:
            self.faults.append(what)
        self.log["steps"].append({"step": what, "right": bool(right), **({"gas": gas} if gas else {}), **({"says": more} if more else {}), "questions": self.asked or "those of the step before"})
        self.asked = []
        if under:
            (self.log["gas"] if under[0] == "gas" else self.log["tokens"].setdefault(under[0], {}))[under[1]] = gas or more
        print(f"  {what:46}{f'{gas:>12,} gas' if gas else ' ' * 16}  {'' if right else 'WRONG '}{more}", flush=True)

    # ---- what is pretended

    def installed(self, token=A.ZERO):
        """PQ0X with a service fee: 0.1% or 1 unit of a token with 6 decimals."""
        codes = {self.home.kernel: {"code": "0x" + self.kernel_code.hex(), "stateDiff": {f"0x{7:064x}": f"0x{10 << 160 | int(SHOP, 16):064x}", f"0x{8:064x}": f"0x{10 ** 6 << 160 | int(token, 16):064x}"}},
                 self.home.checker: {"code": "0x" + self.checker_code.hex()}}
        return codes

    def account(self, token=None):
        """An open account with 100 coins, and with some of a token."""
        state = {f"0x{0:064x}": "0x" + self.key.public.hex(), f"0x{1:064x}": "0x" + keccak256(encode(["bytes32[3]"], [self.me.backups])).hex(), f"0x{2:064x}": f"0x{1:064x}"}
        there = {self.me.address: {"code": "0x" + self.me.code.hex(), "balance": hex(100 * COIN), "stateDiff": state}}
        if token:
            there[token] = {"stateDiff": {"0x" + keccak256(encode(["address", "uint256"], [self.me.address, p])).hex(): f"0x{HAVE:064x}" for p in PLACES}}
        return there

    # ---- what the account signs

    def payment(self, call, submitter=A.ZERO, price=0, refund=0, rate=0, token=A.ZERO, flat=0):
        r = {"kind": "spend", "chain": self.id, "account": self.me.address, "epoch": 1, "nonce": 0, "deadline": FAR, "calls": [dict(zip(("target", "value", "data", "minGas"), call))],
             "terms": {"submitter": submitter, "maxGasPrice": price, "maxRefund": refund, "feeRate": rate, "feeToken": token, "feePrice": flat}}
        return step(self.me.address, A.PQ0X.call("execute", A.calls(r), A.terms(r), (self.sign(r), *A.NO_BACKUP)))

    def sign(self, r):
        return slh.sign(A.digest(r), self.key._secret, randomize=False)

    # ---- the steps

    def check(self):
        print(f"{self.name} ({self.id})" + ("" if self.pretends else ", in one call that does everything for real, without a service fee"), flush=True)
        there = {self.home.deployer: {"code": "0x" + DEPLOYER_CODE.hex()}}
        for most in (8_000_000, 40_000_000):                                           # new code costs far more with Ethereum's coming rules
            (ok, gas, _), = self.results(self.install, there, gas=most)
            if ok:
                break
        self.kernel_code, self.checker_code = (self.run(self.install + step(a, kind=2), there, gas=most) for a in (self.home.kernel, self.home.checker))
        same = (keccak256(self.kernel_code), keccak256(self.checker_code)) == (self.home.code_hash["PQ0X"], self.home.code_hash["SLHDSA128sVerifier"])
        self.say("PQ0X is installed", ok and same, gas, "the code is the one of this release" if same else "the code is another one", ("gas", "install"))
        if not same:
            return
        if self.pretends:
            wl1 = N.networks().get(self.id, {}).get("wl1")
            token = {wl1: {"code": EIGHTEEN}} if wl1 and self.empty else {}
            (_, by_creator, _), fee, *more = self.results(self.install + step(self.home.kernel, A.PQ0X.call("serviceFee")) + (step(wl1, keccak256(b"decimals()")[:4]) if wl1 else b""), {**there, **token}, gas=most, by=CREATOR)
            to, priced = checksum(fee[2][12:]), bool(more) and int.from_bytes(more[0][2], "big") == 18                  # the answer has the receiver first
            self.say("the first service fee, if the creator does it", to == (A.ZERO if self.id == 29 else CREATOR) and priced == bool(wl1), by_creator, "none" if self.id == 29 else f"{'0.1% or 1 wL1' if priced else '0.1%'}, to the creator", ("gas", "install, by the creator"))
        first = (self.install if not self.pretends else b"") + self.open + step(self.me.address, value=10 * COIN) + self.payment((SOMEBODY, COIN // 100, b"", 2300)) + step(SOMEBODY, kind=1)
        *_, opened, funded, paid, got = self.results(first, {k: {"code": v["code"]} for k, v in self.installed().items()})
        self.say("an account is opened", opened[0] and funded[0], opened[1], under=("gas", "open"))
        self.say("its first payment", paid[0] and int.from_bytes(got[2], "big") >= COIN // 100, paid[1], under=("gas", "first payment"))
        if not self.pretends:
            ready = self.install, self.open, step(self.me.address, value=10 * COIN), step(self.rich, keccak256(b"deposit()")[:4], HAVE), step(self.rich, function("transfer(address,uint256)", self.me.address, HAVE))
            self.before += b"".join(bytes([4]) + s[1:] for s in ready)
        fee = self.id != 29 and self.pretends
        now = lambda *who: b"".join(step(a, kind=1) for a in who)
        had = [int.from_bytes(x[2], "big") for x in self.results(now(SOMEBODY, SHOP), {})]
        paid, *got = self.results(self.payment((SOMEBODY, COIN, b"", 2300), self.sender, 10 ** 13, 5 * COIN, 10) + now(SOMEBODY, SHOP, self.sender), {**self.installed(), **self.account()}, price=10 ** 12)
        got = [int.from_bytes(x[2], "big") for x in got]
        back = (got[2] - (1000 if self.pretends else 40) * COIN + (0 if self.pretends else HAVE)) // 10 ** 12
        self.say("coins, with the share, and the gas paid back", paid[0] and got[0] - had[0] == COIN and got[1] - had[1] == COIN // 1000 * fee and paid[1] < back < 2 * paid[1], paid[1], f"{back:,} gas paid back", ("gas", "coins with the share"))
        for name, token in self.tokens.items():
            self.token(name, token, fee)

    def token(self, name, token, fee):
        world = {**self.installed(token), **self.account(token)}
        move, much = function("transfer(address,uint256)", SOMEBODY, 3_000_000), lambda *who: b"".join(step(token, function("balanceOf(address)", a)) for a in who)
        had = [int.from_bytes(x[2], "big") for x in self.results(much(SOMEBODY, SHOP), {})]
        for what, terms, share in (("share", {"rate": 10}, 3_000), ("price", {"token": token, "flat": 10 ** 6}, 10 ** 6)):
            if what == "price" and not self.pretends:
                continue
            paid, *got = self.results(self.payment((token, 0, move, 60_000), **terms) + much(SOMEBODY, SHOP), world)
            got = [int.from_bytes(x[2], "big") - n for x, n in zip(got, had)]
            self.say(f"{name}, with the {what}", paid[0] and got == [3_000_000, share * fee], paid[1], under=(token, f"with the {what}"))
        limit, = self.results(self.payment((token, 0, function("approve(address,uint256)", SOMEBODY, HAVE * 10 ** 12), 60_000), rate=10), world)
        self.say(f"{name}, an approval of more than there is", not limit[0] and limit[2][:4] == keccak256(b"ApprovalTooLarge(uint256)")[:4], more="refused", under=(token, "an approval of more than there is"))
        r = {"kind": "message", "chain": self.id, "account": self.me.address, "epoch": 1, "hash": keccak256(b"a permit on a real network"), "caller": A.ZERO, "deadline": FAR}
        data = A.PQ0X.call("isValidSignature", r["hash"], encode(["uint64", "address", A.AUTH], [FAR, A.ZERO, (self.sign(r), *A.NO_BACKUP)]))
        if not self.pretends:
            answer, = self.results(step(self.me.address, data), {})
            return self.say("a signed message, asked by somebody", answer[2][:4].hex() == "1626ba7e", more="yes")
        for who, wanted in (token, "ffffffff"), (OTHER, "1626ba7e"):
            what = f"{name}, a signed message, asked by {'the token' if who == token else 'somebody'}"
            try:
                answer = self.ask({"from": who, "to": self.me.address, "data": "0x" + data.hex(), "gas": hex(10_000_000)}, world)[:4].hex()
                self.say(what, answer == wanted, more="no" if wanted == "ffffffff" else "yes")
            except C.RpcError as e:
                self.log["steps"].append({"step": what, "says": f"the node does not try this: {e}", "questions": self.asked})
                self.asked = []
                print(f"  {what:46}{' ' * 18}the node does not try this: {e}")


def called(x):
    return f"{x['name']} ({x['id']})"


def beside(file):
    """What the same calls cost on an empty chain with the same number on this computer. The contract, the keys and the signatures are the same, so what differs is what the network does: prices of gas, and precompiled contracts.
    Only the steps that need no token are compared, and the installation by the creator, with a small stand-in for wL1."""
    anvil, run = os.environ.get("ANVIL") or shutil.which("anvil"), json.loads(file.read_text(encoding="utf-8"))
    if not anvil:
        print("anvil is not here. It is a part of Foundry, https://getfoundry.sh. ANVIL can name it")
        return 1
    if run["contract"] != PROTOCOL:
        print(f"this file is about the contract {run['contract']}, and this release has {PROTOCOL}")
        return 1
    for x in run["networks"]:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        chain = subprocess.Popen([anvil, "--chain-id", str(x["id"]), "--port", str(port), "--hardfork", "osaka", "--gas-limit", "60000000", "--silent"])
        try:
            for _ in range(200):
                with contextlib.suppress(C.RpcError):
                    if C.Chain(f"http://127.0.0.1:{port}").id() == x["id"]:
                        break
                time.sleep(.05)
            here = Network(x["id"], f"http://127.0.0.1:{port}")
            here.tokens, here.empty = {}, True
            with contextlib.redirect_stdout(io.StringIO()):
                here.check()
        finally:
            chain.kill()
            chain.wait()
        x["gas on a local chain"] = here.log["gas"]
        print(f"{called(x):34} " + ", ".join(f"{k} {x['gas'][k] - v:+,}" for k, v in here.log["gas"].items() if k in x["gas"]), flush=True)
    file.write_text(json.dumps(run, indent=1) + "\n", encoding="utf-8")
    print(f"Written to {file}")
    return 0


def again(file):
    """Everything in the file of a run once more, about the same blocks. A question is the same if its data is, so this compares what was asked, what came out and what it cost."""
    run, bad = json.loads(file.read_text(encoding="utf-8")), []
    if run["contract"] != PROTOCOL:
        print(f"this file is about the contract {run['contract']}, and this release has {PROTOCOL}")
        return 1
    for x in run["networks"]:
        try:
            net = Network(x["id"], x["node"], x["block"])
            with contextlib.redirect_stdout(io.StringIO()):
                net.check()
            other = [k for k in ("hash of the block", "gas", "tokens", "steps") if net.log[k] != x[k]]
            says = f"block {x['block']:,}: " + ("the same" if not other else "NOT THE SAME: " + ", ".join(other))
        except (C.RpcError, KeyError) as e:
            other, says = [e], f"block {x['block']:,}: no answer that can be used: {e}"
        if other:
            bad.append(x["name"])
        print(f"{called(x):34} {says}", flush=True)
    print(f"\n{len(run['networks']) - len(bad)} of {len(run['networks'])} networks: the same as in the file." + (f" Not so: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


def past(age=200_000):
    """The wallet asks for old blocks when somebody restores a wallet from the network, loads old activity or opens Stats. For that some node has to give the logs of blocks of some days ago. If it also knows
    what was in the contracts then, the page finds the right block at once. Behind each node that gives no old logs, page/networks.json needs one that does (`past`)."""
    short = []
    for number, net in N.networks().items():
        if net.get("stop"):
            continue
        print(f"{net['name']} ({number})", flush=True)
        token, some = net.get("usdc") or net.get("wl1") or WRAPPED[number], False
        for url in [net["node"], *net.get("past", [])]:
            chain = C.Chain(url)

            def asks(*question):
                try:
                    return chain.rpc(*question)
                except C.RpcError:
                    return None
            top = asks("eth_blockNumber")
            if top is None or asks("eth_chainId") != hex(number):
                print(f"  {url:52} no answer that can be used", flush=True)
                continue
            old = max(1, int(top, 16) - age)
            state = asks("eth_getCode", token, hex(old)) == asks("eth_getCode", token, "latest") != None  # noqa: E711, a node that knows nothing gives nothing twice
            logs = next((n for n in (10_000, 5000, 2000, 1000, 500, 100, 10, 1) if asks("eth_getLogs", {"address": token, "topics": ["0x" + "00" * 32], "fromBlock": hex(old), "toBlock": hex(old + n - 1)}) is not None), 0)
            some |= logs > 0
            print(f"  {url:52} {'state' if state else 'no state':9} {f'logs of {logs:,} blocks at once' if logs else 'no logs'}", flush=True)
        if not some:
            short.append(net["name"])
    print(f"\n{'Every network has a node with old logs.' if not short else 'No node with old logs: ' + ', '.join(short) + '.'} The blocks were {age:,} blocks old.")
    return 1 if short else 0


def stats(some=4):
    """The page Stats asks for the coins and tokens of many wallets with one question about one block (page/stats/look.yul). Does the node of every network take it, with as many accounts as the page puts into it,
    and is the answer what single questions about the same block give? The accounts are the contracts of the tokens, which often hold a little, and addresses of nobody."""
    look, bad = to_bytes(json.loads((ROOT / "build" / "Look.json").read_text(encoding="utf-8"))["bytecode"]), []
    for number, net in N.networks().items():
        if net.get("stop"):
            continue
        tokens = [t for _, t, _ in (net.get("swap") or {}).get("tokens", [])] + ([net["wl1"]] if net.get("wl1") else [])
        width, chain, word = 5 + len(tokens), C.Chain(net["node"]), lambda a: bytes(12) + to_bytes(a)
        accounts = ([WRAPPED.get(number, SOMEBODY), *tokens] + ["0x" + keccak256(b"nobody %d" % n).hex()[-40:] for n in range(153)])[:768 // width]
        try:
            block = hex(int(chain.rpc("eth_blockNumber"), 16))
            raw = to_bytes(chain.rpc("eth_call", {"data": "0x" + (look + len(accounts).to_bytes(32, "big") + b"".join(map(word, accounts + tokens))).hex()}, block))
            got = [int.from_bytes(raw[i:i + 32], "big") for i in range(0, len(raw), 32)]
            wanted = [[int(chain.rpc("eth_getBalance", a, block), 16), *(int(chain.rpc("eth_call", {"to": t, "data": "0x" + function("balanceOf(address)", a).hex()}, block)[2:] or "f" * 64, 16) for t in tokens)] for a in accounts[:some]]
            right = len(got) == width * len(accounts) and [[got[width * n], *got[width * n + 5:width * (n + 1)]] for n in range(some)] == wanted
            says = f"{len(accounts)} accounts and {len(tokens)} tokens with one question" if right else "WRONG, single questions give something else"
        except C.RpcError as e:
            right, says = False, f"the node does not take it: {e}"
        if not right:
            bad.append(net["name"])
        print(f"{net['name'] + f' ({number})':34} {says}", flush=True)
    print(f"\n{'Stats can read every network.' if not bad else 'Stats cannot read ' + ', '.join(bad) + '.'}")
    return 1 if bad else 0


def main(args):
    if args == ["past"]:
        return past()
    if args == ["stats"]:
        return stats()
    if len(args) == 2 and args[0] in ("beside", "again"):
        return {"beside": beside, "again": again}[args[0]](pathlib.Path(args[1]))
    file = pathlib.Path(args.pop(args.index("--save") + 1)) if "--save" in args else None
    args = [a for a in args if a != "--save"]
    known = {n: r["node"] for n, r in N.networks().items() if not r.get("stop")}
    parts = [(*a.partition("=")[0].partition("@")[::2], a.partition("=")[2]) for a in args]
    chosen = [(int(n), node, int(block) if block else None) for n, block, node in parts] or [(n, "", None) for n in known]
    good, bad, runs = [], [], []
    for number, node, block in chosen:
        try:
            net = Network(number, node or known[number], block)
            runs.append(net.log)
            net.check()
            (bad if net.faults else good).append(net.name)
        except (C.RpcError, KeyError) as e:
            print(f"  no answer that can be used: {e}")
            bad.append(N.chain_name(number))
    print(f"\n{len(good)} of {len(chosen)} networks: everything as it should be." + (f" Not so: {', '.join(bad)}" if bad else ""))
    if file:
        file.write_text(json.dumps({"date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "release": __version__, "contract": PROTOCOL, "Keccak-256 of the code that creates PQ0X": keccak256(N.Installation(CREATOR).init).hex(), "networks": runs,
                                    "what": "Read-only calls (eth_call) with accounts that are only pretended, each about the block that is named. Gas is counted from the call of the deployer, of PQ0X or of the account, "
                                            "without the 21,000 of a transaction and its data. The keys are public test keys and the signatures deterministic, so tests/deep/networks.py makes the same questions again."}, indent=1) + "\n", encoding="utf-8")
        print(f"Written to {file}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
