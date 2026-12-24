# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""JSON-RPC and the ordinary account that pays for gas. Nothing here can move money out of a PQ0X account."""
import hashlib
import hmac
import json
import re
import secrets
import time
import urllib.error
import urllib.request

from . import __version__
from .abi import checksum, to_bytes
from .keccak import keccak256


# How nodes say that they have exactly these bytes already.
HAS_IT = re.compile(r"already (known|imported|in (the )?mempool|exists in (the )?(cache|mempool))|\bknown transaction", re.I)


class RpcError(Exception):
    def __init__(self, error):
        self.error = error if isinstance(error, dict) else {"message": str(error)}
        super().__init__(self.error.get("message", str(error)))

    @property
    def data(self):
        """Revert data, wherever this kind of node puts it."""
        def find(x):
            if isinstance(x, dict):
                for v in x.values():
                    hit = find(v)
                    if hit:
                        return hit
            elif isinstance(x, str):
                hit = re.search(r"0x(?:[0-9a-fA-F]{2}){4,}", x)
                return hit.group(0) if hit else None
            return None
        return to_bytes(find(self.error.get("data")) or find(self.error.get("message")) or b"")


class NoAnswer(RpcError):
    """The node may or may not have got the question."""


class Unsure(RpcError):
    """A transaction was sent, and nobody can say yet what came of it. `tx` is its hash."""

    def __init__(self, message, tx):
        super().__init__(message)
        self.tx = tx


def coins(wei, up=False):
    """An amount with four significant digits. Rounded down, or up if somebody has to have it."""
    step = 1
    while int(wei) // step >= 10_000 and step < 10 ** 18:
        step *= 10
    whole, part = divmod((-(-int(wei) // step) if up else int(wei) // step) * step, 10 ** 18)
    return f"{whole:,}" + (f".{part:018d}".rstrip("0") if part else "")


class Chain:
    def __init__(self, url=None, request=None):
        self.url, self._custom, self._id = url, request, None

    def rpc(self, method, *params):
        if self._custom:
            answer = self._custom(method, list(params))
        else:
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)}).encode()
            ask = urllib.request.Request(self.url, body, {"Content-Type": "application/json", "User-Agent": f"pq0x/{__version__}"})
            try:
                with urllib.request.urlopen(ask, timeout=60) as r:
                    answer = json.loads(r.read())
            except urllib.error.HTTPError as e:
                try:
                    answer = json.loads(e.read())
                except ValueError:
                    raise NoAnswer(f"{self.url} answered {e.code} {e.reason}") from None
            except (OSError, ValueError) as e:
                raise NoAnswer(f"{self.url} did not give a usable answer: {e}") from None
        if not isinstance(answer, dict):
            raise NoAnswer(f"{self.url} did not give a usable answer")
        if answer.get("error"):
            raise RpcError(answer["error"])
        return answer.get("result")

    def id(self):
        if self._id is None:
            self._id = int(self.rpc("eth_chainId"), 16)
        return self._id

    def code(self, address):
        return to_bytes(self.rpc("eth_getCode", checksum(address), "latest"))

    def balance(self, address):
        return int(self.rpc("eth_getBalance", checksum(address), "latest"), 16)

    def sent(self, address, waiting=False):
        """How many transactions an account has sent. `waiting` also counts those that are not in a block yet."""
        if waiting:
            try:
                return int(self.rpc("eth_getTransactionCount", checksum(address), "pending"), 16)
            except RpcError:
                pass  # some nodes answer for the latest block only
        return int(self.rpc("eth_getTransactionCount", checksum(address), "latest"), 16)

    def call(self, to, data, sender="0x" + "00" * 20, gas=None):
        tx = {"from": sender, "to": checksum(to), "data": "0x" + data.hex()}
        if gas:
            tx["gas"] = hex(gas)
        return to_bytes(self.rpc("eth_call", tx, "latest"))

    def now(self):
        return int(self.rpc("eth_getBlockByNumber", "latest", False)["timestamp"], 16)

    def fees(self):
        """(what a unit of gas costs now, the most to offer for it, the tip in both), in wei. With this offer a transaction
        stays valid until the base fee has doubled."""
        block = self.rpc("eth_getBlockByNumber", "latest", False)
        base = int(block.get("baseFeePerGas") or "0x0", 16)
        try:
            tip = int(self.rpc("eth_maxPriorityFeePerGas"), 16)
        except RpcError:
            tip = max(0, int(self.rpc("eth_gasPrice"), 16) - base)
        return base + tip, 2 * base + tip, tip

    def again(self, look, times=20):
        """Look until something is there, for nodes that are a block or two behind, or that do not answer for a moment. If the last question got no answer either, that is the error."""
        error = None
        for n in range(times):
            if n:
                time.sleep(.05 if self._custom else 2)
            try:
                found, error = look(), None
            except RpcError as e:
                error = e
                continue
            if found:
                return found
        if error:
            raise error
        return None

    def wait(self, tx_hash, seconds=300):
        stop = time.time() + seconds
        while time.time() < stop:
            try:
                receipt = self.rpc("eth_getTransactionReceipt", tx_hash)
            except RpcError:  # the transaction is on its way, so a node that stumbles now is no reason to call it failed
                receipt = None
            if receipt:
                return receipt
            time.sleep(.05 if self._custom else 2)
        raise Unsure(f"transaction {tx_hash} was sent, and nobody can say yet whether it is in a block. Look it up before you try again, or you may pay twice", tx_hash)


def cost(receipt, row=None):
    """What a transaction has cost whoever sent it: (all of it, what of that was for data, what of it was for the operator, whether the fee for data is missing). Rollups of the OP kind
    take both on top of the gas, and their receipts say how much, for the operator as an amount for each unit of gas and one for each transaction, counted as since their Jovian upgrade.
    Other networks have neither, or count it as gas. Some nodes leave the fee for data out. `row` is the network's line in page/networks.json, which says where that is missing."""
    def n(name):
        x = receipt.get(name)
        return int(x, 16) if isinstance(x, str) and x.startswith("0x") else 0

    data, operator = n("l1Fee"), n("gasUsed") * n("operatorFeeScalar") * 100 + n("operatorFeeConstant")
    return n("gasUsed") * n("effectiveGasPrice") + data + operator, data, operator, (row or {}).get("dataFee") == "l1Fee" and not isinstance(receipt.get("l1Fee"), str)


# ------------------------------------------------------- secp256k1, for the payer only

P = 2 ** 256 - 2 ** 32 - 977
ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def _add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0:
            return None
        m = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (m * m - a[0] - b[0]) % P
    return x, (m * (a[0] - x) - a[1]) % P


def _times(k, point):
    out = None
    while k:
        if k & 1:
            out = _add(out, point)
        point = _add(point, point)
        k >>= 1
    return out


def _rlp(x):
    if isinstance(x, list):
        body, base = b"".join(map(_rlp, x)), 0xC0
    else:
        body, base = (x.to_bytes((x.bit_length() + 7) // 8, "big") if isinstance(x, int) else bytes(x)), 0x80
        if len(body) == 1 and body[0] < 0x80:
            return body
    if len(body) < 56:
        return bytes([base + len(body)]) + body
    n = len(body).to_bytes((len(body).bit_length() + 7) // 8, "big")
    return bytes([base + 55 + len(n)]) + n + body


def transaction_hash(tx):
    """The hash of a transaction, from the fields a node shows. Whoever kept the hash can check the node with it."""
    def n(name):
        return int(tx.get(name) or "0x0", 16)

    to, data, signature = to_bytes(tx["to"] or b""), to_bytes(tx["input"]), [n("r"), n("s")]
    if n("type") == 0:
        return keccak256(_rlp([n("nonce"), n("gasPrice"), n("gas"), to, n("value"), data, n("v"), *signature]))
    if n("type") == 2:
        access = [[to_bytes(x["address"]), [to_bytes(k) for k in x["storageKeys"]]] for x in tx.get("accessList") or []]
        odd = n("yParity") if "yParity" in tx else n("v")
        return keccak256(b"\2" + _rlp([n("chainId"), n("nonce"), n("maxPriorityFeePerGas"), n("maxFeePerGas"), n("gas"), to, n("value"), data, access, odd, *signature]))
    raise ValueError("unknown kind of transaction")


class Payer:
    """An ordinary account that holds a little of the chain's coin and pays the gas."""

    def __init__(self, secret):
        self.secret = int.from_bytes(secret, "big")
        if not 0 < self.secret < ORDER:
            raise ValueError("not a valid private key")
        self.point = _times(self.secret, G)
        self.address = checksum(keccak256(self.point[0].to_bytes(32, "big") + self.point[1].to_bytes(32, "big"))[12:])

    @staticmethod
    def new_secret():
        while True:
            s = secrets.token_bytes(32)
            if 0 < int.from_bytes(s, "big") < ORDER:
                return s

    def _sign(self, digest):
        """(y parity, r, s) with the nonce of RFC 6979 and the low s Ethereum asks for."""
        z, key = int.from_bytes(digest, "big"), self.secret.to_bytes(32, "big")
        seed = key + (z % ORDER).to_bytes(32, "big")
        v, k = b"\1" * 32, bytes(32)
        for mark in (b"\0", b"\1"):
            k = hmac.new(k, v + mark + seed, hashlib.sha256).digest()
            v = hmac.new(k, v, hashlib.sha256).digest()
        while True:
            v = hmac.new(k, v, hashlib.sha256).digest()
            n = int.from_bytes(v, "big")
            if 0 < n < ORDER:
                x, y = _times(n, G)
                r = x % ORDER
                s = pow(n, -1, ORDER) * (z + r * self.secret) % ORDER
                if r and s and x < ORDER:
                    odd = y & 1
                    if s > ORDER // 2:
                        s, odd = ORDER - s, odd ^ 1
                    w = pow(s, -1, ORDER)
                    if _add(_times(z * w % ORDER, G), _times(r * w % ORDER, self.point))[0] % ORDER != r:
                        raise RuntimeError("the new signature does not verify; do not use this machine")
                    return odd, r, s
            k = hmac.new(k, v + b"\0", hashlib.sha256).digest()
            v = hmac.new(k, v, hashlib.sha256).digest()

    def transaction(self, chain, nonce, tip, price, gas, to, value, data):
        body = [chain, nonce, tip, price, gas, to_bytes(to) if to else b"", value, data, []]
        odd, r, s = self._sign(keccak256(b"\2" + _rlp(body)))
        return b"\2" + _rlp(body + [odd, r, s])


def send(chain, payer, to, data=b"", value=0, gas=None, price_cap=None, most=None, nonce=None):
    """Estimate, sign, send and wait. Raises if the transaction would fail, before it costs anything. Without `to` it creates a contract.
    `price_cap` is the highest price per gas that an account repays, `most` what a person agreed to pay for the gas at most."""
    now, price, tip = chain.fees()
    if gas is None:
        tx = {"from": payer.address, **({"to": checksum(to)} if to else {}), "data": "0x" + data.hex(), "value": hex(value)}
        gas = int(chain.rpc("eth_estimateGas", tx), 16)
        gas += gas // 10
    if price_cap and price_cap < now - tip:
        raise RpcError(f"gas costs {now / 1e9:.4g} gwei now, and this request repays {price_cap / 1e9:.4g} at most. Make it again")
    if most is not None and most // gas < now:
        raise RpcError("the price of gas went up after you had agreed, so nothing was sent. Start again to see the new price")
    price = min(price, price_cap or price, price if most is None else most // gas)
    tip = min(tip, price)
    if nonce is None:
        nonce = chain.sent(payer.address, waiting=True)
    need, have = gas * price + value, chain.balance(payer.address)
    if have < need:
        raise RpcError(f"the paying account {payer.address} needs {coins(need, up=True)} coins for this and has {coins(have)}")
    raw = payer.transaction(chain.id(), nonce, tip, price, gas, to, value, data)
    tx_hash = "0x" + keccak256(raw).hex()
    try:
        chain.rpc("eth_sendRawTransaction", "0x" + raw.hex())
    except RpcError as e:
        # Without an answer it may have arrived all the same, so look for it. A node can also have it already: the first of several machines took it, and another one was asked again.
        if not isinstance(e, NoAnswer) and not HAS_IT.search(str(e)):
            raise
    receipt = chain.wait(tx_hash)
    if int(receipt["status"], 16) != 1:
        raise RpcError(f"transaction {tx_hash} failed on chain")
    return receipt
