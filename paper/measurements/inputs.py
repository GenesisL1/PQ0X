# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What the checker of PQ0X hashes: every input of SHA-256 that it makes for the 1,000 signatures of the paper, compared one after the other with the inputs that the text of
FIPS 205 gives. The second list comes from as_the_standard_says in tests/test_checker.py, which writes down Algorithms 24, 20, 17, 13, 11 and 8 as they stand
there and shares no code with the signers. Every twentieth signature is also taken with one bit changed. Writes results/inputs.json. Takes about ten minutes."""
import json
from unittest import mock
from eth.vm.forks.cancun.computation import CancunComputation
from meter import RESULTS, signatures
from lab import HOME, encode, keccak256, lab                    # in tests/
from test_checker import as_the_standard_says

SHA, OWN = bytes(19) + b"\2", CancunComputation._precompiles[bytes(19) + b"\2"]
ASK, NODE = keccak256(b"verify(bytes,bytes32,bytes)")[:4], lab().node
seen = {"signatures": 0, "changed by one bit": 0, "hashes": 0}


def compare(key, m, s, good):
    asked = []

    def listen(computation):
        asked.append(computation.msg.data_as_bytes)
        return OWN(computation)
    with mock.patch.object(CancunComputation, "_precompiles", {**CancunComputation._precompiles, SHA: listen}):
        run = NODE._run({"to": HOME.checker, "data": "0x" + (ASK + encode(["bytes", "bytes32", "bytes"], [key, m, s])).hex()}, 30_000_000)
    fine, said = as_the_standard_says(key, m, s)
    assert fine is good and (bytes(run.output)[:4] == ASK) is good and asked == said
    seen["signatures" if good else "changed by one bit"] += 1
    seen["hashes"] += len(said)


for n, key, m, s in signatures():
    compare(key, m, s, True)
    if n % 20 == 0:
        bad = bytearray(s)
        bad[(n * 7919) % 7856] ^= 1
        compare(key, m, bytes(bad), False)
    if n % 100 == 99:
        print(seen, flush=True)
(RESULTS / "inputs.json").write_text(json.dumps(seen, indent=1))
