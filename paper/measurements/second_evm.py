# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The same checks in a second EVM: revm, in anvil, under the rules of Osaka. The numbers of the paper come from py-evm under the rules of Cancun.
A small contract calls a verifier and says how much gas it has less after that. This is what the verifier uses and a few units for the call, the same for every signature.
usage: ANVIL=/path/to/anvil second_evm.py. Needs others.json from build_others.py and results/signatures.csv from compare.py. Writes results/second_evm.json"""
import csv, json, os, subprocess, time, urllib.request
from meter import RESULTS, call, signatures, to_bytes
from questions import address, code, new_node, question

# Its calldata is the address of a verifier in 32 bytes, and then the question. CALLDATASIZE - 32 bytes are copied to memory, GAS, STATICCALL, GAS, and the difference is returned.
METER, AT, PORT = "602036038060205f375a60205f835f5f355afa5a905090035f5260205ff3", "0x" + "d1" * 20, 18545

def rpc(method, *params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}", body, {"Content-Type": "application/json"})))
    assert "error" not in r, r["error"]
    return r["result"]

known = [{k: int(v) for k, v in r.items()} for r in csv.DictReader(open(RESULTS / "signatures.csv"))]
here = new_node(**{AT: bytes.fromhex(METER)})
anvil = subprocess.Popen([os.environ["ANVIL"], "--hardfork", "osaka", "--port", str(PORT), "--silent"])
try:
    for _ in range(100):
        try: rpc("eth_chainId"); break
        except OSError: time.sleep(.1)
    for a, c in {**code, AT: bytes.fromhex(METER)}.items(): rpc("anvil_setCode", a, "0x" + c.hex())
    version, more = rpc("web3_clientVersion"), {}
    for n, pk, m, s in signatures():
        for who, (ask, _) in question.items():
            data = bytes(12) + to_bytes(address[who]) + ask(pk, m, s)
            less = int(rpc("eth_call", {"to": AT, "data": "0x" + data.hex(), "gas": hex(16_000_000)}, "latest"), 16)
            if n < 3: ok, answer, _ = call(here, AT, data); assert ok and int.from_bytes(answer, "big") == less, (n, who, "py-evm says something else")
            more.setdefault(who, set()).add(less - known[n][who])
finally: anvil.terminate()
print(version, {k: sorted(v) for k, v in more.items()})
assert all(len(v) == 1 for v in more.values())                       # the same gas as py-evm, for every signature
(RESULTS / "second_evm.json").write_text(json.dumps({"client": version, "rules": "osaka", "signatures": len(known), "gas for the call itself": {k: min(v) for k, v in more.items()}}, indent=1))
