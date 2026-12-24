#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Proofs and long random tests of the contract. README.md in this folder says what they show and what they do not.

    python3 tests/deep/run.py proofs        what somebody can do with some of the keys, for all values at once
    python3 tests/deep/run.py model         random sequences of everything that can happen, compared with a model of the account
    python3 tests/deep/run.py faults        puts 31 faults into the contract, one at a time, and says whether the model notices them
    python3 tests/deep/run.py bits          the signature checker with every bit of a signature, a key and a digest turned around

They need git and forge (https://getfoundry.sh), and the proofs also halmos (pip install halmos==0.3.3). They are no part of tools/release.py, because they take hours.
Everything is put together in tests/deep/.work, or in the folder that --at names. Nothing else is changed.
"""
import argparse
import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
sys.dont_write_bytecode = True

import build  # noqa: E402
from pq0x import slh  # noqa: E402

LIBS = {"forge-std": ("https://github.com/foundry-rs/forge-std", "429be6ed31a005436cf769b5919680a53d3cefac"),
        "halmos-cheatcodes": ("https://github.com/a16z/halmos-cheatcodes", "6da4e692c357ba6d641a2e677a28298cac9f76ab")}
PROOFS = {"StandardProof": 0, "GuardedProof": 0, "ResetProof": 0, "KernelProof": 0, "SomebodyProof": 0, "GenesisProof": 0, "NobodyProof": 0, "TokenProof": 1, "CostProof": 0, "CanaryProof": 2}     # and how many of each have to fail

# What changes in the contract, and why nobody should want that. Each text stands in src/PQ0X.sol exactly once.
FAULTS = [
    ("a payment does not use its number up", "uint64 sequence = nonce++;", "uint64 sequence = nonce;"),
    ("new keys do not end the old signatures", "        ++epoch;\n", ""),
    ("new keys do not end old requests for new keys", "        ++backupNonce;\n", ""),
    ("a replaced key can come back", "        if (retired[key]) revert InvalidKey();\n", ""),
    ("the old daily key is not written down", "        if (n.daily != daily) retired[daily] = true;\n", ""),
    ("approvals are not checked", "if (!_withinBalance(c)) revert ApprovalTooLarge(i);", ""),
    ("setOperator(true) passes", "        if (yes) return false;\n", "        if (yes) return true;\n"),
    ("approve(address) passes", "if (all || c.data.length < 68) return false;", "if (all) return true; if (c.data.length < 68) return false;"),
    ("a token gets a yes", " || _divisible(msg.sender)) return 0xffffffff;", ") return 0xffffffff;"),
    ("a frozen account still signs", "epoch == 0 || frozen || ", "epoch == 0 || "),
    ("a fee above the signed one", "        if (f.rate > t.feeRate) revert InvalidTerms();\n", ""),
    ("a share that is one too large", "return n / 10000 * rate + n % 10000 * rate / 10000;", "return n / 10000 * rate + n % 10000 * rate / 10000 + (n > 0 ? 1 : 0);"),
    ("a refund above the signed one", "            if (refund > t.maxRefund) refund = t.maxRefund;\n", ""),
    ("a price on top of a share", "            return (address(0), 0);\n        }\n        if (f.rate", "            return (f.to, f.rate);\n        }\n        if (f.rate"),
    ("another sender than the signed one", "(t.submitter != address(0) && t.submitter != msg.sender)", "false"),
    ("a payment after its end", "calls.length == 0 || block.timestamp > t.deadline || ", "calls.length == 0 || "),
    ("new keys after their end", "        if (block.timestamp > n.deadline) revert InvalidTerms();\n", ""),
    ("a freeze after its end", "        if (block.timestamp > deadline) revert InvalidTerms();\n        if (k > 2", "        if (k > 2"),
    ("a payment while frozen", "        if (frozen) revert Frozen();\n", ""),
    ("a fee that starts at once", "feeStart = block.timestamp + FEE_NOTICE;", "feeStart = block.timestamp;"),
    ("somebody sets the fee who does not get it", "to == address(0) || msg.sender != to) revert NotFeeReceiver();", "to == address(0)) revert NotFeeReceiver();"),
    ("the creator keeps the right to name the receiver", "!(from == address(0) ? _created(msg.sender) : msg.sender == from)", "!(_created(msg.sender) || msg.sender == from)"),
    ("somebody names the receiver who does not get the fee", "!(from == address(0) ? _created(msg.sender) : msg.sender == from)", "(from == address(0) && !_created(msg.sender))"),
    ("the old receiver gets the fee until the next change", "        feeBefore.to = to;\n", ""),
    ("a receiver that is nobody", "if (to == address(0) || to == SELF", "if (to == SELF"),
    ("the first fee without the creator", " || !_created(tx.origin)) return;", ") return;"),
    ("a share of 0.6%", "uint256 public constant MAX_FEE_RATE = 50;", "uint256 public constant MAX_FEE_RATE = 60;"),
    ("two of the same key", "|| b[0] == b[1] || b[0] == b[2] || b[1] == b[2]) revert InvalidKey();", ") revert InvalidKey();"),
    ("a second payment inside the first", "        if (entered) revert Busy();\n", ""),
    ("one backup key is enough", "        _check(by, backups[p.j], digest, p.b);\n", ""),
    ("High without a backup key", "            _check(by, a.backups[a.k], digest, a.backupSignature);\n", ""),
]


def folder(at, checker, tests, change=None):
    """A folder for forge: the contract, with the real checker or a stand-in for it, and compiled the way that tools/build.py does it."""
    shutil.rmtree(at, ignore_errors=True)
    for name in ("src", "test"):
        (at / name).mkdir(parents=True)
    contract = (ROOT / "src/PQ0X.sol").read_text()
    if change:
        old, new = change
        if contract.count(old) != 1:
            sys.exit(f"This text stands {contract.count(old)} times in the contract: {old!r}")
        contract = contract.replace(old, new)
    (at / "src/PQ0X.sol").write_text(contract)
    shutil.copy(HERE / checker if checker else ROOT / "src/SLHDSA128s.sol", at / "src/SLHDSA128s.sol")
    for name in tests:
        shutil.copy(HERE / name, at / "test")
    details = build.SETTINGS["optimizer"]["details"]["yulDetails"]
    (at / "foundry.toml").write_text(f"""[profile.default]
libs = ["lib"]
solc = "{build.compiler()}"
via_ir = true
optimizer = true
optimizer_runs = {build.SETTINGS["optimizer"]["runs"]}
evm_version = "{build.SETTINGS["evmVersion"]}"
bytecode_hash = "none"
ast = true
remappings = ["forge-std/=lib/forge-std/src/", "halmos-cheatcodes/=lib/halmos-cheatcodes/src/"]
fs_permissions = [{{ access = "read", path = "./" }}]
gas_limit = "18446744073709551615"
memory_limit = 1073741824

[profile.default.optimizer_details]
yul = true

[profile.default.optimizer_details.yulDetails]
stackAllocation = true
optimizerSteps = "{details["optimizerSteps"]}"

[invariant]
fail_on_revert = true
""")
    libs = at.parent / "lib"
    for name, (url, commit) in LIBS.items():
        if not (libs / name).exists():
            subprocess.run(["git", "clone", "--quiet", url, libs / name], check=True)
            subprocess.run(["git", "-C", libs / name, "checkout", "--quiet", commit], check=True)
        found = subprocess.run(["git", "-C", libs / name, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        if found != commit:
            sys.exit(f"{libs / name} is not at {commit}")
    (at / "lib").symlink_to(libs, target_is_directory=True)
    return at


def said(command, at, **env):
    run = subprocess.run(command, cwd=at, capture_output=True, text=True, env={**os.environ, **env})
    return re.sub(r"\x1b\[[0-9;]*m", "", run.stdout + run.stderr)


def proofs(work, only, change=None):
    at, good = folder(work / "proofs", "StolenKeys.sol", ["Base.sol", "Auth.t.sol", "More.t.sol", "Proofs.t.sol"], change), True
    for name, canaries in PROOFS.items():
        if only and name not in only:
            continue
        text = said(["halmos", "--contract", name, "--loop", "10", "--default-bytes-lengths", "0,65", "--default-array-lengths", "1", "--solver-timeout-assertion", "180000"], at)
        lines = [x for x in text.split("\n") if re.match(r"\[(PASS|FAIL|ERROR|TIMEOUT)\]", x)]
        wrong = [x for x in lines if x.startswith("[PASS]") == ("canary" in x)]
        fine = bool(lines) and not wrong and sum("canary" in x for x in lines) == canaries
        good &= fine
        print(name, "as it should be" if fine else "NOT AS IT SHOULD BE", flush=True)
        print("".join(f"    {x}\n" for x in lines or [text[-2000:]]), end="", flush=True)
    return good


def model(work, runs, change=None, name="model"):
    """Half of the runs begin with a PQ0X that its creator has installed, the other half with one that somebody else has."""
    at = folder(work / name, "OldSignatures.sol", ["Model.t.sol"], change)
    return said(["forge", "test", "-vv"], at, FOUNDRY_INVARIANT_RUNS=str(runs // 2), FOUNDRY_INVARIANT_DEPTH="500")


def bits(work):
    at = folder(work / "bits", None, ["Bits.t.sol"])
    for n in range(3):
        seed, digest = hashlib.sha512(b"public deep test %d" % n).digest()[:48], hashlib.sha256(b"digest %d" % n).digest()
        public, secret = slh.keygen(seed)
        (at / f"v{n}.bin").write_bytes(public + digest + slh.sign(digest, secret, randomize=False))
    return said(["forge", "test", "-vv"], at)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["proofs", "model", "faults", "bits"])
    p.add_argument("--at", type=pathlib.Path, default=HERE / ".work", help="the folder to work in")
    p.add_argument("--runs", type=int, default=6000, help="how many sequences of 500 calls the model runs (6000 are 3,000,000 calls and about a quarter of an hour)")
    p.add_argument("--only", nargs="*", help="names of proof contracts, or numbers of faults")
    p.add_argument("--fault", type=int, help="put the fault with this number into the contract before the proofs. Then one of them has to fail")
    a = p.parse_args()
    work = a.at.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if a.what == "proofs":
        good = proofs(work, a.only, None if a.fault is None else FAULTS[a.fault][1:])
    elif a.what == "faults":
        good = True
        for n, (name, old, new) in enumerate(FAULTS):
            if a.only and str(n) not in a.only:
                continue
            why = re.findall(r"\[FAIL: ([^\]]*)\]", model(work, 500, (old, new), "faults"))
            good &= bool(why)
            print(f"{n:2} {'noticed' if why else 'NOT NOTICED'}: {name}{f' ({why[0]})' if why else ''}", flush=True)
    else:
        text = model(work, a.runs) if a.what == "model" else bits(work)
        good = "[PASS]" in text and "[FAIL" not in text
        print("\n".join(x for x in text.split("\n") if re.match(r"\[|\| Handler|  \w|Suite", x)) or text[-3000:])
    print("Good." if good else "NOT GOOD.")
    sys.exit(not good)


if __name__ == "__main__":
    main()
