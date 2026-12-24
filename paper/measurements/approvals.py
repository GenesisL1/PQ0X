# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What the check of approvals costs. Payments that approve a token, once with the contract as it is and once with the check taken out,
which is the only change. The checks of the signatures are taken off, as in operations.py, because they vary from one signature to the next.
usage: approvals.py. Needs SOLC_0_8_26, as tools/build.py does. Writes results/approvals.json. Takes about three minutes."""
import json, os, pathlib, shutil, subprocess, sys, tempfile
from meter import PQ0X, RESULTS

MEASURE = r'''
import json, sys
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
from lab import A, COIN, W, backup, daily, encode, keccak256, lab
import gas
l, spender, rows = lab(), "0x" + "5a" * 20, []
token = l.deploy("Token", 0)
approve = lambda n: W.call(token.address, 0, keccak256(b"approve(address,uint256)")[:4] + encode(["address", "uint256"], [spender, n]))
for n in range(3):
    key = daily(l.id, 0, b"approvals %d" % n)
    a = W.Account(l.chain, A.Identity([backup(i).public for i in (1, 2, 3)], {l.id: (key.public, False)}))
    a.open(l.payer); l.pay(a.address, 50 * COIN); token.send("mint", a.address, 10 ** 9)
    a.submit(l.payer, a.spend_request(key, [approve(10 ** 6)]))      # the first payment writes the counter and the allowance for the first time
    for k in range(1, 3):
        r = a.spend_request(key, [approve(10 ** 6 + k)])
        inside = gas.checks(l.node._run({"from": l.payer.address, "to": a.address, "data": "0x" + a.data(r).hex()}, 16_000_000))
        rows.append(int(a.submit(l.payer, r)["gasUsed"], 16) - sum(inside))
print(json.dumps(rows))
'''
CHECK = "    function _withinBalance(Call calldata c) private view returns (bool) {\n"


def measure(release):
    out = subprocess.run([sys.executable, "-c", MEASURE, str(release)], capture_output=True, text=True, check=True).stdout
    return json.loads(out.strip().splitlines()[-1])


with tempfile.TemporaryDirectory() as folder:
    without = pathlib.Path(folder) / "release"
    shutil.copytree(PQ0X, without, ignore=shutil.ignore_patterns(".git", "__pycache__", "site", "signatures.bin"))
    source = (without / "src" / "PQ0X.sol").read_text()
    assert source.count(CHECK) == 1
    (without / "src" / "PQ0X.sol").write_text(source.replace(CHECK, CHECK + "        if (c.minGas >= 0) return true;               // taken out for this measurement\n"))
    subprocess.run([sys.executable, "tools/build.py"], cwd=without, check=True, capture_output=True)
    rows = {"as it is": measure(PQ0X), "without the check": measure(without)}
mean = {k: sum(v) / len(v) for k, v in rows.items()}
result = {"payments": rows, "mean": mean, "the check": mean["as it is"] - mean["without the check"]}
(RESULTS / "approvals.json").write_text(json.dumps(result, indent=1))
print(json.dumps(result, indent=1))
