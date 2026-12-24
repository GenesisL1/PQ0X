# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The gas of whole transactions, without the checks of signatures, with tests/gas.py. Writes results/operations.json, and the receipt of every
transaction behind it to results/operations_receipts.json. Takes about seven minutes."""
import json
from meter import RESULTS
import gas                                     # tests/gas.py

receipts = []


def add(self, name, l, a, r):
    """As gas.Table.add, and keeps what the receipt of the transaction says."""
    to, data = (gas.HOME.kernel, a.open_data(r)) if r is None or r["kind"] == "open" else (a.address, a.data(r))
    inside = gas.checks(l.node._run({"from": l.payer.address, "to": to, "data": "0x" + data.hex()}, 16_000_000))
    receipt = a.open(l.payer, r) if r is None or r["kind"] == "open" else a.submit(l.payer, r)
    used = int(receipt["gasUsed"], 16)
    receipts.append({"operation": name, "chain": l.id, "transaction": receipt.get("transactionHash"), "block": int(receipt.get("blockNumber", "0x0"), 16), "to": to,
                     "calldata bytes": len(data), "zero bytes": data.count(0), "gas used": used, "checks": inside, "rest": used - sum(inside)})
    self.rows.setdefault(name, []).append((len(inside), used - sum(inside)))


gas.Table.add = add
reserve, install, setting, lines = gas.measure()
rows = {name: {"checks": checks, "rest": rest} for name, checks, rest, _ in lines}
(RESULTS / "operations.json").write_text(json.dumps({"reserve": reserve, "install, by": dict(install), "the service fee, by the creator": dict(setting), "rows": rows}, indent=1))
(RESULTS / "operations_receipts.json").write_text(json.dumps(receipts, indent=1))
for name, r in rows.items(): print(f"{name}: {r['checks']} checks, {r['rest']:,.0f} gas besides them")
