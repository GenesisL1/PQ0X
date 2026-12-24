#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Compile PQ0X from source. Python standard library and the official solc binary only.

    python3 tools/build.py            compile everything and write build/
    python3 tools/build.py --check    compile everything and compare with the files in this package

The compiler comes from the Solidity project and is used only if its SHA-256 matches the value below.
To use a copy you already have, set SOLC_0_8_26 to its path.

No address is fixed here. build/PQ0X.json says where the contract's own address and the address of its signature
checker belong in the code ("links"). pq0x/installation.py fills them in for one creator account.
"""
import argparse
import hashlib
import json
import os
import pathlib
import platform
import stat
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent

SOURCES = ("https://binaries.soliditylang.org", "https://raw.githubusercontent.com/ethereum/solc-bin/gh-pages")
VERSION = "0.8.26+commit.8a97fa7a"
SOLC = {"linux": ("linux-amd64/solc-linux-amd64-v0.8.26+commit.8a97fa7a", "d5f23436f443edb85d8e76906d12f0a86ce0490e7663a9e608efeb7a93f149ef"),
        "darwin": ("macosx-amd64/solc-macosx-amd64-v0.8.26+commit.8a97fa7a", "0ff016aef2396b12d1fc65429d8ea6cf53c2ee4b041bb8925644615ee1c30ab9"),
        "windows": ("windows-amd64/solc-windows-amd64-v0.8.26+commit.8a97fa7a.exe", "537fd8d8d4a0433a971bf456fc06f7b021cdcee27b252f74da49e0d8559aeb67")}

# The compiler's default optimizer steps without L, E and S (LoadResolver, EqualStoreEliminator, UnusedStoreEliminator).
# These three have known faults in this version, SOL-2026-7 and SOL-2026-10, so they are switched off. docs/SECURITY.md says more.
STEPS = "dhfoDgvulfnTUtnIfxa[r]scMVcul [j]Trpeulxa[r]cgvifMCTUca[r]sTFOtfDnca[r]IulcscCTUtgvifMx[scCTUt] TOntnfDIulgvifMjmul[jul] VcTOcul jmul:fDnTOcmuO"
SETTINGS = {"viaIR": True, "evmVersion": "paris", "metadata": {"bytecodeHash": "none"},
            "optimizer": {"enabled": True, "runs": 200, "details": {"yul": True, "yulDetails": {"stackAllocation": True, "optimizerSteps": STEPS}}}}
CONTRACTS = {"PQ0X": "src/PQ0X.sol", "SLHDSA128sVerifier": "src/SLHDSA128s.sol"}


def compiler():
    given = os.environ.get("SOLC_0_8_26")
    if given:
        path = pathlib.Path(given)
    else:
        system = platform.system().lower()
        if system not in SOLC:
            sys.exit(f"No pinned solc for {system}. Set SOLC_0_8_26.")
        name, digest = SOLC[system]
        path = ROOT / "tools" / ".solc" / name.split("/")[-1]
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            data = None
            for base in SOURCES:
                url = f"{base}/{name.replace('+', '%2B') if 'soliditylang' in base else name}"
                try:
                    print("Downloading", url)
                    with urllib.request.urlopen(url, timeout=120) as r:
                        data = r.read()
                    break
                except OSError as e:
                    print("  not available:", e)
            if data is None:
                sys.exit("Could not download solc 0.8.26. Set SOLC_0_8_26 to a local copy.")
            if hashlib.sha256(data).hexdigest() != digest:
                sys.exit("solc 0.8.26: the download does not match the pinned SHA-256. Stopped.")
            path.write_bytes(data)
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            sys.exit(f"{path} does not match the pinned SHA-256. Delete it and try again.")
    shown = subprocess.run([str(path), "--version"], capture_output=True, text=True, check=True).stdout
    if VERSION not in shown:
        sys.exit(f"{path} is not solc {VERSION}")
    return path


def solc(files, settings, *more):
    """The compiler's output for these source files, the input it was given, and its warnings."""
    wanted = ["abi", "evm.bytecode.object", "evm.deployedBytecode.object"]
    given = {"language": "Solidity", "sources": {f: {"content": (ROOT / f).read_text()} for f in files}, "settings": {**settings, "outputSelection": {"*": {"*": wanted}}}}
    asked = {**given, "settings": {**settings, "outputSelection": {"*": {"*": wanted + list(more), "": ["ast"]}}}}
    run = subprocess.run([str(compiler()), "--standard-json"], input=json.dumps(asked), capture_output=True, text=True, check=True)
    out = json.loads(run.stdout)
    said = {s: [e["formattedMessage"] for e in out.get("errors", []) if (e["severity"] == "error") == s] for s in (True, False)}
    if said[True]:
        sys.exit("\n".join(said[True]))
    return out, given, said[False]


def immutables(ast):
    """{AST number: name} of the values that the constructor writes into the code"""
    out, todo = {}, [ast]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            if x.get("nodeType") == "VariableDeclaration" and x.get("mutability") == "immutable":
                out[str(x["id"])] = x["name"]
            todo += x.values()
        elif isinstance(x, list):
            todo += x
    return out


def yul(path):
    """The code of a small Yul program."""
    given = {"language": "Yul", "sources": {path: {"content": (ROOT / path).read_text()}}, "settings": {"evmVersion": "paris", "optimizer": SETTINGS["optimizer"], "outputSelection": {"*": {"*": ["evm.bytecode.object"]}}}}
    out = json.loads(subprocess.run([str(compiler()), "--standard-json"], input=json.dumps(given), capture_output=True, text=True, check=True).stdout)
    wrong = [e["formattedMessage"] for e in out.get("errors", []) if e["severity"] == "error"]
    if wrong:
        sys.exit("\n".join(wrong))
    (one,), = [c.values() for c in out["contracts"].values()]
    return "0x" + one["evm"]["bytecode"]["object"]


def build():
    files = {}
    out, given, warnings = solc(CONTRACTS.values(), SETTINGS, "evm.deployedBytecode.immutableReferences")
    size = {}
    for name, path in CONTRACTS.items():
        c = out["contracts"][path][name]
        run = c["evm"]["deployedBytecode"]
        size[name] = len(run["object"]) // 2
        if size[name] > 24576:
            sys.exit(f"{name} is {size[name]} bytes, over the 24,576 limit")
        names = immutables(out["sources"][path]["ast"])
        links = {names[i]: [x["start"] for x in where] for i, where in sorted(run.get("immutableReferences", {}).items(), key=lambda x: names[x[0]])}
        if any(int(run["object"][2 * o:2 * o + 64], 16) for where in links.values() for o in where):
            sys.exit(f"{name}: unexpected value where an address goes")
        files[f"build/{name}.json"] = {"contract": name, "abi": c["abi"], "bytecode": "0x" + c["evm"]["bytecode"]["object"], "runtime": "0x" + run["object"], "links": links}
    account = out["contracts"]["src/PQ0X.sol"]["PQ0XAccount"]["evm"]["bytecode"]["object"]
    files["build/PQ0XAccount.json"] = {"contract": "PQ0XAccount", "bytecode": "0x" + account}
    files["build/Look.json"] = {"contract": "Look", "bytecode": yul("page/stats/look.yul")}            # no contract, a question to a node
    files = {name: json.dumps(x, separators=(",", ":")) + "\n" for name, x in files.items()}
    # What explorers need to show the source code.
    files["build/standard-input.json"] = json.dumps(given) + "\n"
    files["build/sources.json"] = json.dumps({n: {"input": "build/standard-input.json", "compiler": VERSION, "contract": f"{path}:{n}", "license": "PolyForm-Noncommercial-1.0.0"}
                                              for n, path in CONTRACTS.items()}, indent=2) + "\n"
    out, _, _ = solc(["tests/Helpers.sol"], {"evmVersion": "paris", "optimizer": {"enabled": True, "runs": 200}, "metadata": {"bytecodeHash": "none"}})
    tests = {n: {"abi": c["abi"], "bytecode": "0x" + c["evm"]["bytecode"]["object"]} for n, c in sorted(out["contracts"]["tests/Helpers.sol"].items()) if c["evm"]["bytecode"]["object"]}
    files["tests/helpers.json"] = json.dumps(tests, separators=(",", ":")) + "\n"
    return files, size, warnings


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--check", action="store_true", help="compare with the files in this package instead of writing them")
    check = p.parse_args().check
    files, size, warnings = build()
    for w in warnings:
        print(w)
    wrong = []
    for name, text in files.items():
        path = ROOT / name
        if check:
            if not path.exists() or path.read_text() != text:
                wrong.append(name)
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
    if wrong:
        sys.exit("Different from this package: " + ", ".join(wrong))
    print(f"{'Every compiled file matches this package' if check else 'Compiled'}. " + ", ".join(f"{n} {s:,} bytes" for n, s in size.items()) + " (limit 24,576).")


if __name__ == "__main__":
    main()
