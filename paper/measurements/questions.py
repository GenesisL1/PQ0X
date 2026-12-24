# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The four verifiers on a local EVM, and how each one is asked. Needs others.json from build_others.py."""
import json
from meter import HERE, N, Node, encode, to_bytes
from pq0x.keccak import keccak256

others = json.loads((HERE / "others.json").read_text())
address = {name: "0x" + f"c{i}" * 20 for i, name in enumerate(("pq0x", "glaux", "qloak", "sobol"), 1)}
code = {address["pq0x"]: to_bytes(N.artifact("SLHDSA128sVerifier")["runtime"]), **{address[k]: bytes.fromhex(v["code"]) for k, v in others.items()}}
VERIFY = keccak256(b"verify(bytes,bytes32,bytes)")[:4]
method = lambda who, prefix: bytes.fromhex(next(v for k, v in others[who]["methods"].items() if k.startswith(prefix)))
GLAUX, QLOAK, SOBOL = method("glaux", "verifyPure("), bytes.fromhex("51975f3d"), bytes.fromhex("067874cf")
one = lambda r: int.from_bytes(r, "big") == 1
# name: (what to send for a public key, a message and a signature, whether an answer means yes). All of them get pure SLH-DSA with an empty context
question = {
    "pq0x": (lambda pk, m, s: VERIFY + encode(["bytes", "bytes32", "bytes"], [pk, m, s]), lambda r: r[:4] == VERIFY),
    "glaux": (lambda pk, m, s: GLAUX + encode(["bytes"] * 4, [pk, b"", m, s]), one),
    "qloak": (lambda pk, m, s: QLOAK + encode(["bool", "bytes32", "bytes", "bytes", "bytes"], [False, pk, m, b"", s]), one),
    "sobol": (lambda pk, m, s: SOBOL + encode(["bytes"] * 4, [pk, m, b"", s]), one),
}
new_node = lambda **more: Node(29, {**code, **more})
