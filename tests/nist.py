# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""All sample data that NIST publishes for SLH-DSA-SHA2-128s in the pure and the internal mode, against the program, the contract and both pages.

    python3 tests/nist.py FOLDER

FOLDER holds SLH-DSA-keyGen-FIPS205, SLH-DSA-sigGen-FIPS205 and SLH-DSA-sigVer-FIPS205 from https://github.com/usnistgov/ACVP-Server,
folder gen-val/json-files, each with its file internalProjection.json. These are 69 MB, so they are not in the package. tests/vectors.json
has some of them, which the ordinary tests use. They have these numbers (tcId) there:

    keyGen 1, 2, 3    sigGen 160, 271, 474, 583    sigVer 256, 258, 260, 266, 425, 427, 431, 432

The mode with a hash before the signature is left out, because PQ0X does not have it. Agreement with these samples is no validation by NIST.
"""
import hashlib
import json
import pathlib
import sys

from lab import HOME, encode, keccak256, lab
from pq0x import slh

# The files that were used for the numbers in docs/SECURITY.md. Other editions of them can be right as well.
SEEN = {"keyGen": "37e3005b8c9592ea602157e46eb7d9cd17d95455b9c5fc0c1a1a4726609c8592", "sigGen": "88ebee9d9aa95a38cd4ecf6c0bb63668782c3af9a931acbcd6364f86e6693347",
        "sigVer": "fc63f0985992bad1e68d24a74b3eec2b82199b4a94b06ba7195b61c44ec092d0"}
B = bytes.fromhex


def samples(folder, kind):
    raw = (pathlib.Path(folder) / f"SLH-DSA-{kind}-FIPS205" / "internalProjection.json").read_bytes()
    print(f"{kind}: {'the known file' if hashlib.sha256(raw).hexdigest() == SEEN[kind] else 'another edition of the file'}")
    for g in json.loads(raw)["testGroups"]:
        if g["parameterSet"] == "SLH-DSA-SHA2-128s" and g.get("preHash") != "preHash":
            for t in g["tests"]:
                m, c = B(t.get("message", "")), B(t.get("context") or "")
                yield {**t, "m": bytes([0, len(c)]) + c + m if g.get("signatureInterface") == "external" else m, "external": g.get("signatureInterface") == "external"}


def main(folder):
    import test_page                                       # the browser of the other tests
    made, signed, judged = (list(samples(folder, k)) for k in ("keyGen", "sigGen", "sigVer"))
    judged += [{**t, "testPassed": True} for t in signed]
    chain, right = lab().chain, {}

    def count(who, what, ok):
        right.setdefault(who, {}).setdefault(what, [0, 0])
        right[who][what][0] += bool(ok)
        right[who][what][1] += 1

    def contract(t):
        types, values = (["bytes"] * 4, [B(t["pk"]), B(t["message"]), B(t.get("context") or ""), B(t["signature"])]) if t["external"] else (["bytes"] * 3, [B(t["pk"]), t["m"], B(t["signature"])])
        name = "verifyMessage" if t["external"] else "verifyInternal"
        return int.from_bytes(chain.call(HOME.checker, keccak256(f"{name}({','.join(types)})".encode())[:4] + encode(types, values)), "big") == 1

    for t in made:
        count("Program", "keys", slh.keygen(B(t["skSeed"] + t["skPrf"] + t["pkSeed"]))[0] == B(t["pk"]))
    for t in signed:
        count("Program", "signatures", slh.sign_internal(t["m"], B(t["sk"]), B(t["additionalRandomness"]) if t.get("additionalRandomness") else B(t["sk"])[32:48]) == B(t["signature"]))
    for t in judged:
        count("Program", "answers", slh.verify_internal(t["m"], B(t["signature"]), B(t["pk"])) == t["testPassed"])
        count("Contract", "answers", contract(t) == t["testPassed"])

    test_page.setUpModule()

    class Once(test_page.Case):
        def runTest(self):
            for page in test_page.FILES:
                d, who = self.device(page=page, start=""), f"The {page} page"
                for t in made:
                    count(who, "keys", d.js("x => X.hex(X.keygen(bytes(x)).pk)", t["skSeed"] + t["skPrf"] + t["pkSeed"]) == t["pk"].lower())
                for t in signed:
                    count(who, "signatures", d.js("([m, sk, r]) => X.hex(X.signInternal(bytes(m), bytes(sk), bytes(r)))", [t["m"].hex(), t["sk"], t.get("additionalRandomness") or t["sk"][64:96]]) == t["signature"].lower())
                for t in judged:
                    count(who, "answers", d.js("([m, s, k]) => X.verifyInternal(bytes(m), bytes(s), bytes(k))", [t["m"].hex(), t["signature"], t["pk"]]) == t["testPassed"])
    result = test_page.unittest.TextTestRunner(verbosity=0).run(Once())
    test_page.tearDownModule()
    for who, what in right.items():
        print(f"{who}: " + ", ".join(f"{a} of {b} {name}" for name, (a, b) in what.items()))
    print(f"Good signatures among the {len(judged)}: {sum(t['testPassed'] for t in judged)}")
    return 0 if result.wasSuccessful() and len(right) == 2 + len(test_page.FILES) and all(a == b for what in right.values() for a, b in what.values()) else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
