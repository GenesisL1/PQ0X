# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What the paper says about the source code as a whole, out of the source code itself: how many tests it has, by its docs/TESTED.md, and the hashes of the contract, worked out from its source and its build.
usage: release.py. It writes results/release.json. make_numbers.py works the same out once more and compares"""
import hashlib, json, pathlib, re, sys

NAMES = {"PQ0X, the code that creates it": ("PQ0X", "bytecode"), "the checker, its code on chain": ("SLHDSA128sVerifier", "runtime")}


def facts(folder):
    sys.path.insert(0, str(folder))
    from pq0x import __version__
    from pq0x.keccak import keccak256
    tests = int(re.search(r"([\d,]+) tests", (folder / "docs/TESTED.md").read_text(encoding="utf-8"))[1].replace(",", ""))
    code = lambda name, key: json.loads((folder / "build" / f"{name}.json").read_text(encoding="utf-8"))[key]
    return {"tests": tests, "version": __version__, "SHA-256": {"src/PQ0X.sol": hashlib.sha256((folder / "src/PQ0X.sol").read_bytes()).hexdigest()},
            "Keccak-256": {what: keccak256(bytes.fromhex(code(*where).removeprefix("0x"))).hex() for what, where in NAMES.items()}}


if __name__ == "__main__":
    said = facts(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).parents[2]).resolve())
    (pathlib.Path(__file__).resolve().parent / "results/release.json").write_text(json.dumps(said, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(said, indent=1))
