# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Where the gas of a payment goes. The check of the signature is measured once more on its own and taken off.
usage: parts.py COUNT. Writes results/parts.jsonl"""
import json, sys
from meter import N, Node, RESULTS, call, encode, to_bytes
from lab import A, COIN, W, backup, daily, keccak256, lab

CHECKER = "0x" + "c1" * 20
meter = Node(29, {CHECKER: to_bytes(N.artifact("SLHDSA128sVerifier")["runtime"])}); VERIFY = keccak256(b"verify(bytes,bytes32,bytes)")[:4]
l = lab(); to = "0x" + "9a" * 20; l.pay(to, 1); token = l.deploy("Token", 0); token.send("mint", to, 1)
key = daily(29, 0, b"parts"); a = W.Account(l.chain, A.Identity([backup(i).public for i in (1, 2, 3)], {29: (key.public, False)}))
a.open(l.payer); l.pay(a.address, 50 * COIN); token.send("mint", a.address, 10 ** 6)
coins, tokens = [W.call(to, 1)], [W.token_call(token.address, to, 1)]
for c in (coins, tokens): a.submit(l.payer, a.spend_request(key, c))          # the first payment writes its counter for the first time
price = 10 ** 9
with open(RESULTS / "parts.jsonl", "w") as out:
    for _ in range(int(sys.argv[1])):
        for kind, calls, terms in (("coins", coins, {}), ("token", tokens, {}), ("coins, gas paid back", coins, {"submitter": l.payer.address, "price": price})):
            r = a.spend_request(key, calls, **terms); data, signature = a.data(r), to_bytes(r["daily signature"])
            ok, answer, checker = call(meter, CHECKER, VERIFY + encode(["bytes", "bytes32", "bytes"], [key.public, A.digest(r), signature])); assert ok and answer[:4] == VERIFY
            receipt = a.submit(l.payer, r); zero = data.count(0)
            row = {"kind": kind, "total": int(receipt["gasUsed"], 16), "bytes": len(data), "calldata": 16 * (len(data) - zero) + 4 * zero, "checker": checker}
            if terms:
                row["repaid"] = [e[1]["refund"] for e in (A.PQ0X.event(log) for log in receipt["logs"]) if e and e[0] == "Executed"][0] // price
            row["rest"] = row["total"] - 21000 - row["calldata"] - checker; out.write(json.dumps(row) + "\n"); out.flush(); print(row)
