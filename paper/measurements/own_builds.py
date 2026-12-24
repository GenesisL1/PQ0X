# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Does it matter that all four verifiers were compiled with Solidity 0.8.26? Two of the projects ask for 0.8.28, and both have published what their own builds use. This runs our builds on the same inputs.
usage: own_builds.py FOLDER. FOLDER holds the repositories that build_others.py names, and
  git clone https://github.com/glaux-eth/fips205-evm-bench            (300ad4e, its table reports/gas.csv)
Writes results/own_builds.json"""
import csv, json, pathlib, sys
from collections import Counter
from meter import RESULTS, call, encode
from questions import GLAUX, address, new_node

folder, node, out = pathlib.Path(sys.argv[1]), new_node(), {}
bench = folder / "fips205-evm-bench"
theirs = {r["id"]: int(r["observed_execution_gas"]) for r in csv.DictReader(open(bench / "reports/gas.csv")) if r["transport"] == "GlauxPure" and r["profile"] == "osaka" and r["observed_execution_gas"]}
more, accepted = Counter(), 0
for file in ("pure-empty", "pure-context", "domain-negatives", "malformed"):
    for line in open(bench / f"corpus/{file}.jsonl"):
        v = json.loads(line)
        if v["id"] not in theirs: continue
        fields = [bytes.fromhex(v[k].removeprefix("0x")) for k in ("pk", "ctx", "message", "sig")]
        ok, answer, used = call(node, address["glaux"], GLAUX + encode(["bytes"] * 4, fields)); assert ok
        more[theirs[v["id"]] - used] += 1; accepted += int.from_bytes(answer, "big")
out["glaux"] = {"inputs": sum(more.values()), "accepted": accepted, "their gas minus ours": dict(more)}
data = bytes.fromhex((folder / "pq-verifiers/snapshots/calldata/slh-dsa-sha2-128s.hex").read_text().strip().removeprefix("0x"))
ok, answer, used = call(node, address["qloak"], data); assert ok and int.from_bytes(answer, "big") == 1
out["qloak"] = {"inputs": 1, "theirs": int(json.loads((folder / "pq-verifiers/snapshots/representative.json").read_text())["slh-dsa-sha2-128s"]), "ours": used}
print(json.dumps(out, indent=1)); (RESULTS / "own_builds.json").write_text(json.dumps(out, indent=1))
