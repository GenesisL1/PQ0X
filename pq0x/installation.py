# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Where PQ0X is on every chain.

One ordinary account, the creator, makes an installation. Its first transaction on a chain creates the deployer, a small
public contract. Through the deployer anyone can install PQ0X, which brings its signature checker along. All addresses
follow from the creator's address, so they are the same on every chain. If the creator's first transaction on a chain is
anything else, that chain can never have this installation. If the creator installs PQ0X itself, the service fee is in force
from the beginning and goes to the creator. If somebody else does, there is none before the creator names who gets it.
"""
import functools
import json
import os
import pathlib

from . import chain as C
from .abi import checksum, parse_address, to_bytes
from .keccak import keccak256

BUILD = pathlib.Path(__file__).resolve().parent.parent / "build"
SETTING = BUILD.parent / "creator.json"
# The deterministic deployment proxy by Arachnid, the same code that other chains have at 0x4e59...956C.
DEPLOYER_INIT = to_bytes("0x604580600e600039806000f350fe7fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffe0360160008160208237803582"
                         "8234f58015156039578182fd5b8082525050506014600cf3")
DEPLOYER_HASH = to_bytes("0x2fa86add0aed31f33a762c9d88e807c475bd51d0f52bd0955754b2608f7e4989")
PARTS = ("Deployer", "PQ0X")
# What the two transactions use today, and with the gas rules of Ethereum's Glamsterdam upgrade (EIP-8037 and EIP-8038), where new
# code costs about seven times as much. Other chains may follow. This is with the first service fee and its price in wL1. Without
# them installing takes about 50,000 gas less, and with a wL1 behind a proxy some thousand more.
GAS = {"Deployer": 68_137, "PQ0X": 4_571_796}
GAS_NEXT = {"Deployer": 314_525, "PQ0X": 32_231_776}
# Stores 1 in an empty place and returns the gas that this took: about 22,000 today, about 110,000 with the new rules.
PROBE = "0x5a60016000555a900360005260206000f3"


class WalletError(Exception):
    pass


@functools.lru_cache(None)
def networks():
    """What page/networks.json says about the networks that this copy of PQ0X knows, by chain id."""
    return {r["id"]: r for r in json.loads((BUILD.parent / "page" / "networks.json").read_text())}


def chain_name(chain_id):
    return f"{networks()[chain_id]['name']} ({chain_id})" if chain_id in networks() else f"chain {chain_id}"


def coin(chain_id):
    return networks().get(chain_id, {}).get("coin", "coins")


def price(chain, gas, limit):
    """What a transaction is likely to cost, the most it can cost, and what it has to offer at least to be taken now, all in wei.
    The next block can raise the base fee by an eighth. Some networks charge the whole limit, whatever is used."""
    now, most, tip = chain.fees()
    return (limit if networks().get(chain.id(), {}).get("chargesLimit") else gas) * now, limit * most, limit * (now + (now - tip) // 8)


@functools.lru_cache(None)
def artifact(name):
    return json.loads((BUILD / f"{name}.json").read_text())


def created(by, number):
    """The address of the contract that an account creates with this transaction number. For a contract, 1 is the first one."""
    return checksum(keccak256(b"\xd6\x94", to_bytes(by), bytes([number or 0x80]))[12:])


def expected_gas(chain):
    """The table above that fits this chain."""
    try:
        new = int(chain.rpc("eth_call", {"data": PROBE, "gas": hex(1_000_000)}, "latest"), 16) > 60_000
    except (C.RpcError, ValueError, TypeError):  # a node that does not run loose code
        new = False
    return GAS_NEXT if new else GAS


def gas_limit(name, gas, estimate=0):
    """What a transaction offers: what it is known to use and a reserve, so that the price can be named before. More only if the
    node's estimate comes too close. Running out of gas would also count as the creator's first transaction, so that one gets far more."""
    if name == "Deployer":
        known = max(150_000, gas * 3 // 2)
        return known if known >= estimate * 5 // 4 else estimate * 3 // 2
    known = gas * 11 // 10
    return known if known >= estimate * 101 // 100 else estimate * 11 // 10


def step_price(chain, name):
    """(likely cost, highest cost) of one of the two transactions."""
    gas = expected_gas(chain)[name]
    return price(chain, gas, gas_limit(name, gas))[:2]


class Installation:
    """The addresses, the code and the code hashes of one creator's PQ0X."""

    def __init__(self, creator):
        self.creator = checksum(creator)
        self.deployer = created(self.creator, 0)
        self.init = to_bytes(artifact("PQ0X")["bytecode"])
        self.kernel = checksum(keccak256(b"\xff", to_bytes(self.deployer), bytes(32), keccak256(self.init))[12:])
        self.checker = created(self.kernel, 1)
        code = bytearray(to_bytes(artifact("PQ0X")["runtime"]))
        for name, at in (("SELF", self.kernel), ("DEPLOYER", self.deployer), ("CHECKER", self.checker)):
            for spot in artifact("PQ0X")["links"][name]:
                code[spot:spot + 32] = bytes(12) + to_bytes(at)
        self.address = {"Deployer": self.deployer, "PQ0X": self.kernel, "SLHDSA128sVerifier": self.checker}
        self.code_hash = {"Deployer": DEPLOYER_HASH, "PQ0X": keccak256(bytes(code)), "SLHDSA128sVerifier": keccak256(to_bytes(artifact("SLHDSA128sVerifier")["runtime"]))}
        self.kernel_hash = self.code_hash["PQ0X"]

    def state(self, chain, name):
        """True, False or 'wrong code'"""
        code = chain.code(self.address[name])
        return False if not code else True if keccak256(code) == self.code_hash[name] else "wrong code"

    def installed(self, chain):
        return {n: self.state(chain, n) for n in PARTS}

    def obstacle(self, chain):
        """Why the deployer cannot be created on this chain now, or None. Only the creator's first transaction can."""
        if chain.sent(self.creator):
            return f"the creator {self.creator} has already sent another transaction on this chain, so this PQ0X can never be installed here"
        if chain.sent(self.creator, waiting=True):
            return f"a transaction of the creator {self.creator} is still waiting on this chain. Wait until it is in a block and look again"
        return None

    def way_in(self, chain):
        """What it takes to bring PQ0X to a chain where it is missing."""
        if self.state(chain, "Deployer") is True:
            return "Any account can install it here"
        problem = self.obstacle(chain)
        return problem[0].upper() + problem[1:] if problem else f"Only its creator {self.creator} can bring it here"

    def create_deployer(self, chain, creator, most=None, mined=None):
        """The creator's first transaction on a chain. Returns its receipt, or None if the deployer is there already. `mined` gets the receipt as soon as there is one, before anything else is asked."""
        there = self.state(chain, "Deployer")
        if there is True:
            return None
        if there:
            raise WalletError(f"this chain has other code at {self.deployer}. PQ0X cannot be used here")
        if creator.address != self.creator:
            raise WalletError(f"only the creator {self.creator} can create the deployer")
        problem = self.obstacle(chain)
        if problem:
            raise WalletError(problem)
        estimate = int(chain.rpc("eth_estimateGas", {"from": creator.address, "data": "0x" + DEPLOYER_INIT.hex()}), 16)
        receipt = C.send(chain, creator, None, DEPLOYER_INIT, gas=gas_limit("Deployer", expected_gas(chain)["Deployer"], estimate), nonce=0, most=most)
        return self._arrived(chain, "Deployer", receipt, mined)

    def create_kernel(self, chain, payer, most=None, mined=None):
        """Anyone can do this, as often as it takes. The address depends on the code and the deployer alone."""
        data = bytes(32) + self.init
        # A node that does not know the new deployer yet would estimate far too little.
        estimate = int(chain.rpc("eth_estimateGas", {"from": payer.address, "to": self.deployer, "data": "0x" + data.hex()}), 16)
        receipt = C.send(chain, payer, self.deployer, data, gas=gas_limit("PQ0X", expected_gas(chain)["PQ0X"], estimate), most=most)
        return self._arrived(chain, "PQ0X", receipt, mined)

    def _arrived(self, chain, name, receipt, mined=None):
        """Some public nodes answer from a block or two ago, so ask more than once. Gives the receipt back."""
        if mined:
            mined(receipt)
        try:
            code = chain.again(lambda: chain.code(self.address[name]))
        except C.RpcError as e:
            raise C.Unsure(f"transaction {receipt['transactionHash']} is in a block, and the node does not say whether {name} is there now: {e}", receipt["transactionHash"]) from None
        if not code or keccak256(code) != self.code_hash[name]:
            raise WalletError(f"{name} did not arrive at {self.address[name]} with the expected code. Do not use PQ0X on this chain")
        return receipt

    def install(self, chain, payer):
        """Install what is missing, the deployer too if `payer` is the creator. Returns the receipts by name."""
        have = self.installed(chain)
        if "wrong code" in have.values():
            raise WalletError("this chain has other code at " + ", ".join(n for n, s in have.items() if s == "wrong code") + ". PQ0X cannot be used here")
        return {name: self.step(chain, payer, name) for name, there in have.items() if not there}

    def step(self, chain, payer, name, most=None, mined=None):
        """One of the two transactions. `most` is what a person agreed to pay for it at most."""
        return {"Deployer": self.create_deployer, "PQ0X": self.create_kernel}[name](chain, payer, most, mined)


@functools.lru_cache(None)
def installation(creator):
    return Installation(creator)


def setting():
    """The creator this copy of PQ0X is set to, or None."""
    if os.environ.get("PQ0X_CREATOR"):
        return parse_address(os.environ["PQ0X_CREATOR"])
    try:
        creator = json.loads(SETTING.read_text()).get("creator")
    except FileNotFoundError:
        return None
    except (ValueError, AttributeError):
        raise ValueError(f"{SETTING} is damaged") from None
    return parse_address(creator) if creator else None


def here():
    """The installation that new wallets belong to. Every wallet file names its own."""
    creator = setting()
    if not creator:
        raise WalletError("this copy of PQ0X does not know yet whose installation it belongs to. Tell it the creator's address: pq0x creator 0x...")
    return installation(creator)
