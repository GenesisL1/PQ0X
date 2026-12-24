# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The exact distribution of the number of hash chain steps that one SLH-DSA-SHA2-128s verification takes. Needs nothing but Python.
A layer signs a node of 16 bytes: 32 digits of 4 bits, taken as uniform, and 3 digits of the checksum C = sum(15 - digit)."""
import json, math, pathlib

ways = [1]                                     # in how many ways 32 digits give a certain checksum
for _ in range(32):
    new = [0] * (len(ways) + 15)
    for c, w in enumerate(ways):
        for d in range(16): new[c + d] += w
    ways = new
total = 16 ** 32; assert sum(ways) == total
layer = {}
for c, w in enumerate(ways):
    s = c + sum(15 - ((c >> k) & 15) for k in (8, 4, 0)); layer[s] = layer.get(s, 0) + w
mean = sum(s * w for s, w in layer.items()) / total; var = sum(s * s * w for s, w in layer.items()) / total - mean ** 2
assert all(s % 15 == 0 for s in layer)
print(f"one layer: mean {mean:.2f}, standard deviation {math.sqrt(var):.2f}, {min(layer)} to {max(layer)}")
p, seven = {s: w / total for s, w in layer.items()}, {0: 1.0}
for _ in range(7):
    new = {}
    for a, x in seven.items():
        if x < 1e-30: continue
        for b, y in p.items(): new[a + b] = new.get(a + b, 0.0) + x * y
    seven = new
m = sum(s * x for s, x in seven.items()); v = sum(s * s * x for s, x in seven.items()) - m * m
print(f"seven layers: mean {m:.2f}, standard deviation {math.sqrt(v):.2f}, {7 * min(layer)} to {7 * max(layer)}")
acc = 0.0; marks = {}
for s in sorted(seven):
    acc += seven[s]
    for t in (.001, .01, .5, .99, .999):
        if acc >= t: marks.setdefault(t, s)
print("quantiles", marks)
(pathlib.Path(__file__).resolve().parent / "results/steps.json").write_text(json.dumps({str(s): seven[s] for s in sorted(seven)}))
