# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Five free calls that show whether an installed PQ0X works on a chain. The pages do the same."""
import json

from . import PROTOCOL, account as A, chain as C
from .abi import checksum, encode, to_bytes
from .installation import BUILD
from .keccak import keccak256

YES, NO = (1).to_bytes(32, "big"), bytes(32)
SAMPLE_KEYS, SAMPLE_START = [bytes([n]) * 32 for n in (1, 2, 3)], (bytes([4]) * 32, False)


def nist():
    """(calldata, where the signature starts in it) for eth_call. NIST made this signature, not this project."""
    given = json.loads((BUILD.parent / "page" / "checks.json").read_text())
    key, message, context, signature = (to_bytes(given[k]) for k in ("key", "message", "context", "signature"))
    data = keccak256(b"verifyMessage(bytes,bytes,bytes,bytes)")[:4] + encode(["bytes"] * 4, [key, message, context, signature])
    return data, data.index(signature)


def changed(data, at):
    """The same call with one bit of the signature changed."""
    return data[:at + 100] + bytes([data[at + 100] ^ 1]) + data[at + 101:]


def run(chain, home):
    """[(what should be so, whether it is, why not)]. If the node does not answer, nobody knows, and the error goes to the caller."""
    i = A.Identity(SAMPLE_KEYS, {chain.id(): SAMPLE_START}, home.creator)
    data, where = nist()

    def ask(name, *args):
        return A.PQ0X.result(name, chain.call(home.kernel, A.PQ0X.call(name, *args)))

    def address():
        root = ask("accountRoot", i.chains[chain.id()], i.backups, i.path(chain.id()), 0)
        return root == i.root and checksum(ask("predict", root)) == i.address

    out = []
    for title, find_out in (
            (f"The wallet contract is version {PROTOCOL}", lambda: ask("VERSION") == PROTOCOL),
            ("It uses the right signature checker", lambda: ask("CHECKER") == home.checker and home.state(chain, "SLHDSA128sVerifier") is True),
            ("A sample wallet gets the same address on chain and here", address),
            ("The checker accepts NIST's test signature", lambda: chain.call(home.checker, data) == YES),
            ("It refuses the same signature with one bit changed", lambda: chain.call(home.checker, changed(data, where)) == NO)):
        try:
            out.append((title, bool(find_out()), ""))
        except C.NoAnswer:
            raise
        except (C.RpcError, ValueError, IndexError) as e:
            out.append((title, False, " ".join(str(e).split())[:200]))
    return out
