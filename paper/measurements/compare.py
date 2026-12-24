# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The same signatures through four verifiers. Every twentieth one is checked again with one bit changed, and all four have to refuse it.
The gas is what the call itself uses, without the 21,000 of a transaction and without its calldata.
usage: compare.py OUT.csv [FIRST LAST]. Needs others.json from build_others.py."""
import sys
from meter import call, signatures, steps
from questions import address, new_node, question

node = new_node()
first, last = (int(x) for x in sys.argv[2:4]) if len(sys.argv) > 2 else (0, 10 ** 9)
with open(sys.argv[1], "w") as out:
    out.write("n,steps," + ",".join(f"layer{i}" for i in range(7)) + "," + ",".join(question) + "\n")
    for n, pk, m, s in signatures():
        if not first <= n <= last: continue
        per, gas = steps(pk, m, s), []
        bad = bytearray(s); bad[(n * 7919) % 7856] ^= 1
        for who, (ask, yes) in question.items():
            ok, answer, used = call(node, address[who], ask(pk, m, s)); assert ok and yes(answer), (n, who); gas.append(used)
            if n % 20 == 0:
                ok, answer, _ = call(node, address[who], ask(pk, m, bytes(bad))); assert ok and not yes(answer), (n, who, "changed")
        out.write(",".join(map(str, [n, sum(per), *per, *gas])) + "\n"); out.flush()
