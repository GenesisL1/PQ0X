# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""An in-memory chain that answers JSON-RPC, so the tests use the same code as the wallet.

Every key here is public. Never send anything to an address from these tests.
"""
import copy
import functools
import hashlib
import json
import logging
import os
import pathlib
import sys

from eth.vm.forks.cancun import CancunVM
from eth.vm.spoof import SpoofTransaction
from eth_tester import PyEVMBackend
from eth_tester.backends.pyevm import main as pyevm

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
logging.disable(logging.WARNING)

from pq0x import account as A, chain as C, installation as N, keys, wallet as W  # noqa: E402
from pq0x.abi import Interface, checksum, encode, to_bytes  # noqa: E402
from pq0x.keccak import keccak256  # noqa: E402

CREATOR = C.Payer(hashlib.sha256(b"public test creator").digest())
os.environ["PQ0X_CREATOR"] = CREATOR.address
HOME = N.here()
DEPLOYER_CODE = bytes.fromhex("7f" + "ff" * 31 + "e03601600081602082378035828234f58015156039578182fd5b8082525050506014600cf3")
HELPERS = json.loads((ROOT / "tests" / "helpers.json").read_text())
COIN = 10 ** 18


def hx(x):
    return hex(x) if isinstance(x, int) and not isinstance(x, bool) else "0x" + bytes(x).hex()


class Node:
    """JSON-RPC requests in, answers out."""

    def __init__(self, chain_id, codes=None):
        state = PyEVMBackend.generate_genesis_state()
        for address, code in (codes or {}).items():
            state[to_bytes(address)] = {"balance": 0, "nonce": 1, "code": code, "storage": {}}
        params = PyEVMBackend.generate_genesis_params(overrides={"gas_limit": 1_000_000_000, "timestamp": 1_790_000_000})
        self.b = PyEVMBackend(genesis_parameters=params, genesis_state=state, vm_configuration=((0, CancunVM),))
        self.b.chain.chain_id = chain_id
        self.chain_id, self.rich, self.sent, self.receipts, self.back = chain_id, self.b.account_keys[0], [], {}, self.b.revert_to_snapshot
        self.more, self.keeps = {}, None            # what a rollup adds to its receipts, and for how many blocks this node keeps old states
        self.b.revert_to_snapshot = self.revert

    def __call__(self, method, params):
        try:
            return {"result": getattr(self, method)(*params)}
        except C.RpcError as e:
            return {"error": e.error}

    def revert(self, snapshot):
        self.back(snapshot)
        head = self.b.chain.get_canonical_head().block_number
        self.receipts = {tx: r for tx, r in self.receipts.items() if int(r["blockNumber"], 16) <= head}

    def _run(self, tx, gas, block="latest"):
        tx = {"from": A.ZERO, **tx}
        inner = self.b.chain.create_unsigned_transaction(
            nonce=self.b.get_nonce(to_bytes(tx["from"])), gas_price=10 ** 10, gas=gas, to=to_bytes(tx.get("to", "0x")), value=int(tx.get("value", "0x0"), 16), data=to_bytes(tx.get("data", "0x")))
        state = pyevm._get_vm_for_block_number(self.b.chain, block).state
        before = state.snapshot()
        state.set_balance(to_bytes(tx["from"]), 10 ** 30)  # like a real node, do not ask who pays for a simulation
        run = state.apply_transaction(SpoofTransaction(inner, from_=to_bytes(tx["from"])))
        state.revert(before)
        return run

    def _revert(self, run):
        raise C.RpcError({"code": 3, "message": "execution reverted", "data": hx(run.output)})

    def eth_chainId(self):
        return hex(self.chain_id)

    def eth_blockNumber(self):
        return hex(self.b.chain.get_canonical_head().block_number)

    def eth_getBlockByNumber(self, n="latest", *_):
        h = (self.b.chain.get_block() if n == "latest" else self.b.chain.get_canonical_block_by_number(int(n, 16))).header
        return {"number": self.eth_blockNumber() if n == "latest" else n, "timestamp": hex(h.timestamp), "baseFeePerGas": hex(h.base_fee_per_gas)}

    def eth_maxPriorityFeePerGas(self):
        return hex(10 ** 9)

    def _at(self, block):
        """A block whose state somebody wants to know, as far as this node keeps old ones."""
        if block in ("latest", "pending"):
            return "latest"
        n = int(block, 16)
        if self.keeps is not None and n < int(self.eth_blockNumber(), 16) - self.keeps:
            raise C.RpcError({"code": -32000, "message": "missing trie node"})
        return n

    def eth_getCode(self, a, block="latest"):
        return hx(self.b.get_code(to_bytes(a), self._at(block)))

    def eth_getBalance(self, a, block="latest"):
        return hex(self.b.get_balance(to_bytes(a), self._at(block)))

    def eth_getTransactionCount(self, a, block="latest"):
        return hex(self.b.get_nonce(to_bytes(a), self._at(block)))

    def eth_call(self, tx, block="latest"):
        run = self._run(tx, int(tx["gas"], 16) if "gas" in tx else 200_000_000, self._at(block))
        return hx(run.output) if run.is_success else self._revert(run)

    def eth_estimateGas(self, tx):
        run = self._run(tx, 200_000_000)
        if not run.is_success:
            self._revert(run)
        gas = run.get_gas_used() * 64 // 63 + 21_000 + 8 * len(tx.get("data", "")) + 30_000
        while not self._run(tx, gas).is_success:
            gas = gas * 103 // 100
        return hex(gas)

    def eth_sendRawTransaction(self, raw):
        digest = self.b.send_raw_transaction(to_bytes(raw))
        self.b.mine_blocks()
        self.sent.append(digest)
        self.receipts[hx(digest)] = self._receipt(hx(digest))
        return hx(digest)

    def eth_getTransactionReceipt(self, tx):
        return copy.deepcopy(self.receipts.get(tx.lower()))

    def _receipt(self, tx):
        """py-evm looks through the whole chain for one, from its end. So every receipt is taken when its block is the last one."""
        r = self.b.get_transaction_receipt(to_bytes(tx))
        return {"status": hex(r["status"]), "gasUsed": hex(r["gas_used"]), "transactionHash": tx, "blockNumber": hex(r["block_number"]),
                "effectiveGasPrice": hex(r["effective_gas_price"]), "from": checksum(r["from"]), **self.more,
                "logs": [{"address": hx(x["address"]), "topics": [hx(t) for t in x["topics"]], "data": hx(x["data"]), "blockNumber": hex(r["block_number"]), "transactionHash": tx, "logIndex": hex(x["log_index"])} for x in r["logs"]]}

    def eth_getTransactionByHash(self, tx):
        t = self.b.get_transaction_by_hash(to_bytes(tx))
        return {"type": "0x2", "chainId": hex(t["chain_id"]), "nonce": hex(t["nonce"]), "maxPriorityFeePerGas": hex(t["max_priority_fee_per_gas"]),
                "maxFeePerGas": hex(t["max_fee_per_gas"]), "gas": hex(t["gas"]), "to": hx(t["to"]), "value": hex(t["value"]), "input": hx(t["data"]),
                "accessList": [], "yParity": hex(t["y_parity"]), "r": hex(t["r"]), "s": hex(t["s"]), "blockNumber": hex(t["block_number"])}

    def eth_getLogs(self, want):
        """Like a real node: no address means any, null in the place of a topic means any, and a list means one of them."""
        first, last, out, topics = int(want["fromBlock"], 16), int(want["toBlock"], 16), [], want.get("topics", [])
        by = {checksum(a) for a in ([want["address"]] if isinstance(want.get("address"), str) else want.get("address", []))}
        for r in self.receipts.values():
            if first <= int(r["blockNumber"], 16) <= last:
                out += [x for x in r["logs"] if ("address" not in want or checksum(x["address"]) in by) and len(x["topics"]) >= len(topics)
                        and all(t is None or got in (t if isinstance(t, list) else [t]) for t, got in zip(topics, x["topics"]))]
        return out


@functools.lru_cache(None)
def backup(n):
    return keys.Backup(hashlib.sha256(b"public test backup %d" % n).digest())


@functools.lru_cache(None)
def daily(chain, number=0, seed=b"public test daily"):
    return keys.Daily(hashlib.sha256(seed + b" %d" % number).digest(), chain)


# Who gets the service fee in the tests: a PQ0X account, the same on these chains. Once it does, only its own keys can change the fee.
_SHOP = {c: daily(c, 0, b"public test shop") for c in (1, 56, 8453)}
SHOP_ID = A.Identity([backup(n).public for n in (1, 2, 3)], {c: (d.public, False) for c, d in _SHOP.items()})
SHOP = SHOP_ID.address


def fee_receiver(chain):
    """Who gets the service fee, and alone can change it or pass it on. Zero as long as nobody does."""
    return checksum(A.PQ0X.result("serviceFee", chain.call(HOME.kernel, A.PQ0X.call("serviceFee")))[1][0])


def set_fee(l, to, rate=0, token=A.ZERO, price=0):
    """Announce a service fee, and see to it that `to` gets it, as the creator or as the shop, whoever may do that now. Gives the receipt of the announcement.
    The chains of a Lab begin without a fee, because somebody else than the creator has installed PQ0X there."""
    announce, name = A.PQ0X.call("setServiceFee", rate, token, price), lambda who: A.PQ0X.call("setFeeReceiver", who)
    if fee_receiver(l.chain) == A.ZERO:
        C.send(l.chain, CREATOR, HOME.kernel, name(CREATOR.address))
    now = fee_receiver(l.chain)
    if now == CREATOR.address:
        receipt = C.send(l.chain, CREATOR, HOME.kernel, announce)
        if to != now:
            C.send(l.chain, CREATOR, HOME.kernel, name(to))
        return receipt
    a = W.Account(l.chain, SHOP_ID)
    if not a.status():
        a.open(l.payer)
    return a.submit(l.payer, a.spend_request(_SHOP[l.id], [W.call(HOME.kernel, 0, announce), *([W.call(HOME.kernel, 0, name(to))] if to != now else [])]))


class Lab:
    """A chain with PQ0X installed: by somebody else, so that it begins without a fee, or with `own` by the creator, who then gets the first one."""

    def __init__(self, chain_id=29, codes=None, own=False):
        self.node = Node(chain_id, codes)
        self.chain = C.Chain(request=self.node)
        self.id = chain_id
        self.payer = C.Payer(self.node.rich.to_bytes())
        self.stranger = C.Payer(hashlib.sha256(b"public test stranger").digest())
        self.pay(self.stranger.address, 1000 * COIN)
        self.pay(CREATOR.address, 10 * COIN)
        self.install_gas = {"Deployer": int(HOME.create_deployer(self.chain, CREATOR)["gasUsed"], 16), **{n: int(r["gasUsed"], 16) for n, r in HOME.install(self.chain, CREATOR if own else self.payer).items()}}

    def pay(self, to, wei):
        return C.send(self.chain, self.payer, to, value=wei, gas=100_000)

    def later(self, seconds):
        self.node.b.time_travel(self.chain.now() + seconds)
        self.node.b.mine_blocks()

    def balance(self, a):
        return self.chain.balance(a)

    def put(self, init, salt):
        """Install any code through the deployer."""
        at = checksum(keccak256(b"\xff", to_bytes(HOME.deployer), salt, keccak256(init))[12:])
        if not self.chain.code(at):
            C.send(self.chain, self.payer, HOME.deployer, salt + init)
        return at

    def deploy(self, name, *args):
        """A helper contract with .call(...) for reading and .send(...) for writing."""
        art = HELPERS[name]
        types = next(([x["type"] for x in i["inputs"]] for i in art["abi"] if i["type"] == "constructor"), [])
        init, salt = to_bytes(art["bytecode"]) + encode(types, args), keccak256(name.encode() + encode(types, args))
        at = self.put(init, salt)
        return Helper(self, at, Interface(art["abi"]))

    def account(self, guarded=False, fund=5, chains=None, backups=(1, 2, 3), tag=b""):
        """An open, funded account with its own address for every combination of arguments."""
        d = daily(self.id, 0, b"public test daily" + tag)
        listed = {self.id: (d.public, guarded), **(chains or {})}
        i = A.Identity([backup(n).public for n in backups], listed)
        a = W.Account(self.chain, i)
        if not a.status():
            a.open(self.payer)
        if fund:
            self.pay(a.address, fund * COIN)
        return a, d

    def refused(self, account, request, payer=None, **options):
        """The contract's own reason for refusing a request, without the wallet's checks. None if it goes through."""
        data = request if isinstance(request, bytes) else account.data(request)
        payer, to = payer or self.payer, options.pop("to", None) or account.address
        try:
            self.chain.call(to, data, payer.address, options.get("gas"))
        except C.RpcError as e:
            known = A.PQ0X.error(e.data)
            return known[0] if known else "reverted"
        C.send(self.chain, payer, to, data, **options)
        return None


class Helper:
    def __init__(self, lab, address, interface):
        self.lab, self.address, self.interface = lab, address, interface

    def data(self, name, *args):
        return self.interface.call(name, *args)

    def send(self, name, *args, value=0, gas=None):
        return C.send(self.lab.chain, self.lab.payer, self.address, self.data(name, *args), value=value, gas=gas)

    def call(self, name, *args):
        return self.interface.result(name, self.lab.chain.call(self.address, self.data(name, *args)))


_labs = {}


def lab(chain_id=29):
    """One shared chain per chain id. Tests use different accounts on it."""
    if chain_id not in _labs:
        _labs[chain_id] = Lab(chain_id)
    return _labs[chain_id]
