#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Write tests/swaps.json: the exchanges that the wallet's swaps use, built from their published sources, for the tests on a local chain.

    python3 tools/swap_fixtures.py            download, compile and write
    python3 tools/swap_fixtures.py --check    compare with tests/swaps.json

Uniswap's contracts come as they are on npm. Their pair and pool give the same init code hashes as on Ethereum. What Uniswap has put at
0x0000000000f3C8B616435Bd4CF6fd1486AFD02C8 is its Universal Router 2.3.1, and npm has 2.3.0. Between the two, in Uniswap's repository from
commit 2fc038e to 60754a7, only the addresses changed that some networks are deployed with, and no contract. Its v4 pools come with the PoolManager of @uniswap/v4-core,
the helper that adds liquidity in Uniswap's own tests, and the V4Quoter of @uniswap/v4-periphery. Multicall3, Aerodrome's and PancakeSwap's
contracts are compiled from the commits below with the compiler and settings of their own repositories: Aerodrome's pools, its concentrated
pools (Slipstream) with the quoter that Aerodrome uses on Base, and the Universal Router that Velodrome deployed on Base at
0xC5b6786D7B64767D775877b0B6A319AD946B11B5; PancakeSwap's v3 pools, whose code has the init code hash of BNB Chain, their factory and
QuoterV2, and the Universal Router that PancakeSwap deployed on BNB Chain and Base at 0xd9C500DfF816a1Da21A48A732d3498Bf09dc9AEB, from the
commit whose files are the ones verified on BscScan. PancakeSwap's v2 pair comes from the copy of its verified source in tests/vendor.

This needs git, the network and a few minutes. The tests themselves need none of it. None of these contracts is part of PQ0X: their licenses
are in THIRD_PARTY_NOTICES.md.
"""
import argparse
import hashlib
import io
import json
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "swaps.json"
NPM = "https://registry.npmjs.org"
GITHUB = "https://github.com"
SOLC = {   # the static Linux builds of solc, with the SHA-256 of each
    "0.5.16": "a15f01700ec7e02f91bbdfd4b6ff4450b3c2decae173e4f41910a3cfbaf5d3d3",
    "0.7.6": "bd69ea85427bf2f4da74cb426ad951dd78db9dfdd01d791208eccc2d4958a6bb",
    "0.8.12": "556c3ec44faf8ff6b67933fa8a8a403abe82c978d6e581dbfec4bd07360bfbf3",
    "0.8.19": "7a5c1d3dc9a8eba62bb2ec37192c9178ae5fe8a54a56e5573fd3c9c17cd9eb48",
    "0.8.26": "d5f23436f443edb85d8e76906d12f0a86ce0490e7663a9e608efeb7a93f149ef",
    "0.8.29": "18d418a40dc04d17656b1b5c8a7b35cfbab8942b51f38d005d5b59e8aa6637e0",
}
NPM_PACKAGES = {     # what the tests take from npm, as published
    "UniswapV2Factory": ("@uniswap/v2-core", "1.0.1", "build/UniswapV2Factory.json"),
    "WETH9": ("@uniswap/v2-periphery", "1.1.0-beta.0", "build/WETH9.json"),
    "UniswapV3Factory": ("@uniswap/v3-core", "1.0.1", "artifacts/contracts/UniswapV3Factory.sol/UniswapV3Factory.json"),
    "QuoterV2": ("@uniswap/v3-periphery", "1.4.4", "artifacts/contracts/lens/QuoterV2.sol/QuoterV2.json"),
    "UniversalRouter": ("@uniswap/universal-router", "2.3.0", "artifacts/contracts/UniversalRouter.sol/UniversalRouter.json"),
    "PoolManager": ("@uniswap/v4-core", "1.0.2", "out/PoolManager.sol/PoolManager.json"),
    "PoolModifyLiquidityTest": ("@uniswap/v4-core", "1.0.2", "out/PoolModifyLiquidityTest.sol/PoolModifyLiquidityTest.json"),
    "V4Quoter": ("@uniswap/v4-periphery", "1.0.3", "foundry-out/V4Quoter.sol/V4Quoter.json"),
}
REPOS = {            # repository, commit, the dependencies that it needs: (folder, repository, commit) or (folder, npm package, version)
    "multicall3": ("mds1/multicall3", "b667d67ecfa5361a81e8f110234ce242613b0012", []),
    "aerodrome": ("aerodrome-finance/contracts", "1ba30815bba620f7e9faa34769ffd00c214c9b82",
                  [("lib/openzeppelin-contracts", "OpenZeppelin/openzeppelin-contracts", "7b3e7b7055d6e1226d4920ca7d7c446c0c0bfff5")]),
    "slipstream": ("aerodrome-finance/slipstream", "f8717faaae6e6717db3c8e3850149c01a79c0603",
                   [("lib/ExcessivelySafeCall", "nomad-xyz/ExcessivelySafeCall", "81cd99ce3e69117d665d7601c330ea03b97acce0"),
                    ("lib/base64", "Brechtpd/base64", "dcbf852ba545b3d15de0ac0ef88dce934c090c8e"),
                    ("lib/openzeppelin-contracts", "OpenZeppelin/openzeppelin-contracts", "04695aecbd4d17dddfd55de766d10e3805d6f42f"),
                    ("lib/solidity-lib", "Uniswap/solidity-lib", "c01640b0f0f1d8a85cba8de378cc48469fcfd9a6")]),
    "velodrome": ("velodrome-finance/universal-router", "540899c395004a50179bcce2774882995b3f381c",
                  [("lib/permit2", "velodrome-finance/permit2", "3ab831bf6b05ce7f89b585e128e468a390ebd0e2"),
                   ("lib/solmate", "transmissions11/solmate", "e0e9ff05d8aa5c7c48465511f85a6efdf5d5c30d"),
                   ("lib/uniswap-v4-periphery", "velodrome-finance/uniswap-v4-periphery", "8d1135f669ef3be22ebedf9042eef778b0348779"),
                   ("lib/uniswap-v4-periphery/lib/uniswap-v4-core", "velodrome-finance/uniswap-v4-core", "90ac18b5a693fa42bb355b425fcf6d635784f1f9"),
                   ("lib/uniswap-v4-periphery/lib/uniswap-v4-core/lib/openzeppelin-contracts", "openzeppelin/openzeppelin-contracts", "dbb6104ce834628e473d2173bbc9d47f81a9eec3"),
                   ("lib/v3-periphery", "uniswap/v3-periphery", "b325bb0905d922ae61fcc7df85ee802e8df5e96c"),
                   ("node_modules/@uniswap/v3-core", "@uniswap/v3-core", "1.0.1"), ("node_modules/@uniswap/v2-core", "@uniswap/v2-core", "1.0.1"),
                   ("node_modules/@hyperlane-xyz/core", "@hyperlane-xyz/core", "8.1.1"),
                   ("node_modules/@hyperlane-xyz/core/node_modules/@openzeppelin/contracts", "@openzeppelin/contracts", "4.9.6"),
                   ("node_modules/@openzeppelin/contracts-upgradeable", "@openzeppelin/contracts-upgradeable", "4.9.6")]),
    "pancake-v3": ("pancakeswap/pancake-v3-contracts", "986847948755cba528324d41be19480731c36c2a", []),
    "pancake": ("pancakeswap/infinity-universal-router", "b303b14af163d4850a06d41d6e4b4537c835eda0",
                [("lib/infinity-periphery", "pancakeswap/infinity-periphery", "481650d4079e213b9d036ffedc908db9b18ffcf5"),
                 ("lib/infinity-periphery/lib/infinity-core", "pancakeswap/infinity-core", "8c8c34ad777ed7a3fb64c5b91a647e6f225a19da"),
                 ("lib/infinity-periphery/lib/permit2", "pancakeswap/permit2", "cc8b7c0715a5916ee1a1c6c3640d98e06326ead6"),
                 ("lib/infinity-periphery/lib/infinity-core/lib/openzeppelin-contracts", "OpenZeppelin/openzeppelin-contracts", "659f3063f82422cef820de746444e6f6cba6ca7c"),
                 ("lib/infinity-periphery/lib/infinity-core/lib/solmate", "transmissions11/solmate", "fadb2e2778adbf01c80275bfb99e5c14969d964b")]),
}
VELODROME_REMAPPINGS = [
    "solmate/=lib/solmate/", "permit2/=lib/permit2/", "@uniswap/v3-core/=node_modules/@uniswap/v3-core/", "@uniswap/v2-core/=node_modules/@uniswap/v2-core/",
    "@uniswap/v3-periphery/=lib/v3-periphery/", "@uniswap/v4-periphery/=lib/uniswap-v4-periphery/", "@uniswap/v4-core/=lib/uniswap-v4-periphery/lib/uniswap-v4-core/",
    "@hyperlane/=node_modules/@hyperlane-xyz/", "@openzeppelin/contracts-upgradeable/=node_modules/@openzeppelin/contracts-upgradeable/",
    "node_modules/@hyperlane-xyz/:@openzeppelin/contracts/=node_modules/@hyperlane-xyz/core/node_modules/@openzeppelin/contracts/",
    "@openzeppelin/contracts/=lib/uniswap-v4-periphery/lib/uniswap-v4-core/lib/openzeppelin-contracts/contracts/",
    "openzeppelin-contracts/=lib/uniswap-v4-periphery/lib/uniswap-v4-core/lib/openzeppelin-contracts/"]
PANCAKE_V3_REMAPPINGS = ["@pancakeswap/v3-lm-pool/=projects/v3-lm-pool/", "@pancakeswap/v3-core/=projects/v3-core/"]
PANCAKE_REMAPPINGS = [
    "@openzeppelin/=lib/infinity-periphery/lib/infinity-core/lib/openzeppelin-contracts/", "openzeppelin-contracts/=lib/infinity-periphery/lib/infinity-core/lib/openzeppelin-contracts/",
    "solmate/=lib/infinity-periphery/lib/infinity-core/lib/solmate/", "infinity-periphery/=lib/infinity-periphery/", "infinity-core/=lib/infinity-periphery/lib/infinity-core/",
    "permit2/=lib/infinity-periphery/lib/permit2/"]
BUILDS = [           # repository, compiler, settings, remappings, [(source, contract, name in swaps.json)]
    ("multicall3", "0.8.12", {"optimizer": {"enabled": True, "runs": 10_000_000}, "evmVersion": "london"}, [], [("src/Multicall3.sol", "Multicall3", "Multicall3")]),
    ("aerodrome", "0.8.19", {"optimizer": {"enabled": True, "runs": 200}, "evmVersion": "paris"}, ["@openzeppelin/=lib/openzeppelin-contracts/"],
     [("contracts/Pool.sol", "Pool", "AerodromePool"), ("contracts/factories/PoolFactory.sol", "PoolFactory", "AerodromePoolFactory")]),
    ("slipstream", "0.7.6", {"optimizer": {"enabled": True, "runs": 200}, "evmVersion": "istanbul"},
     ["@openzeppelin/=lib/openzeppelin-contracts/", "@nomad-xyz/=lib/ExcessivelySafeCall/", "@uniswap/=lib/solidity-lib/", "base64-sol/=lib/base64/"],
     [("contracts/core/CLFactory.sol", "CLFactory", "CLFactory"), ("contracts/core/CLPool.sol", "CLPool", "CLPool"),
      ("contracts/periphery/lens/MixedRouteQuoterV3.sol", "MixedRouteQuoterV3", "MixedRouteQuoterV3")]),
    ("velodrome", "0.8.29", {"viaIR": True, "optimizer": {"enabled": True, "runs": 10_000}, "evmVersion": "cancun"}, VELODROME_REMAPPINGS,
     [("contracts/UniversalRouter.sol", "UniversalRouter", "VelodromeRouter")]),
    ("pancake-v3", "0.7.6", {"optimizer": {"enabled": True, "runs": 400}, "evmVersion": "istanbul", "metadata": {"bytecodeHash": "none"}}, PANCAKE_V3_REMAPPINGS,
     [("projects/v3-core/contracts/PancakeV3PoolDeployer.sol", "PancakeV3PoolDeployer", "PancakeV3PoolDeployer")]),
    ("pancake-v3", "0.7.6", {"optimizer": {"enabled": True, "runs": 1_000_000}, "evmVersion": "istanbul", "metadata": {"bytecodeHash": "none"}}, PANCAKE_V3_REMAPPINGS,
     [("projects/v3-core/contracts/PancakeV3Factory.sol", "PancakeV3Factory", "PancakeV3Factory"), ("projects/v3-periphery/contracts/lens/QuoterV2.sol", "QuoterV2", "PancakeQuoterV2")]),
    ("pancake", "0.8.26", {"viaIR": True, "optimizer": {"enabled": True, "runs": 20_000}, "evmVersion": "cancun", "metadata": {"bytecodeHash": "none"}}, PANCAKE_REMAPPINGS,
     [("src/UniversalRouter.sol", "UniversalRouter", "PancakeRouter")]),
    ("vendor", "0.5.16", {"optimizer": {"enabled": False, "runs": 200}}, [], [("PancakeFactory.sol", "PancakeFactory", "PancakeV2Factory")]),
]
LOCAL = {"vendor": ROOT / "tests" / "vendor"}        # what PancakeSwap publishes nowhere else, kept here: tests/vendor/README.md


def fetch(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def npm(package, version, into):
    raw = fetch(f"{NPM}/{package}/-/{package.split('/')[-1]}-{version}.tgz")
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        for m in t.getmembers():
            if m.isfile() and m.name.startswith("package/"):
                path = into / m.name[len("package/"):]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(t.extractfile(m).read())


def git(repo, commit, into):
    into.mkdir(parents=True, exist_ok=True)
    for args in (["init", "-q"], ["remote", "add", "origin", f"{GITHUB}/{repo}"], ["fetch", "-q", "--depth", "1", "origin", commit], ["checkout", "-q", "FETCH_HEAD"]):
        subprocess.run(["git", *args], cwd=into, check=True)


def solc(version, cache):
    path = cache / f"solc-{version}"
    if not path.exists():
        raw = fetch(f"{GITHUB}/ethereum/solidity/releases/download/v{version}/solc-static-linux")
        if hashlib.sha256(raw).hexdigest() != SOLC[version]:
            sys.exit(f"solc {version} from GitHub is not the build that this tool knows")
        path.write_bytes(raw)
        path.chmod(0o755)
    return path


def compile_(compiler, root, settings, remappings, wanted):
    old = compiler.name.startswith("solc-0.5.")                       # solc 0.5 has no --base-path: it gets the one file that it needs as it is
    given = {"language": "Solidity", "sources": {s: {"content": (root / s).read_text()} if old else {"urls": [s]} for s, _, _ in wanted},
             "settings": {**settings, "remappings": remappings, "outputSelection": {"*": {"*": ["abi", "evm.bytecode.object"]}}}}
    run = subprocess.run([str(compiler), "--standard-json", *([] if old else ["--base-path", str(root)]), "--allow-paths", str(root)], input=json.dumps(given), capture_output=True, text=True, cwd=root)
    out = json.loads(run.stdout)
    errors = [e["formattedMessage"] for e in out.get("errors", []) if e["severity"] == "error"]
    if errors:
        sys.exit("\n".join(errors[:5]))
    return {name: {"abi": out["contracts"][s][c]["abi"], "bytecode": "0x" + out["contracts"][s][c]["evm"]["bytecode"]["object"]} for s, c, name in wanted}


def build():
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        for name, (package, version, file) in NPM_PACKAGES.items():
            where = tmp / "npm" / package / version
            if not where.exists():
                npm(package, version, where)
            art = json.loads((where / file).read_text())
            code = art["bytecode"] if isinstance(art["bytecode"], str) else art["bytecode"]["object"]
            got[name] = {"abi": art["abi"], "bytecode": "0x" + code.removeprefix("0x")}
        for key, (repo, commit, deps) in REPOS.items():
            git(repo, commit, tmp / key)
            for folder, where, pin in deps:
                (npm if where.startswith("@") else git)(where, pin, tmp / key / folder)
        for key, version, settings, remappings, wanted in BUILDS:
            got.update(compile_(solc(version, tmp), LOCAL.get(key, tmp / key), settings, remappings, wanted))
    return got


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--check", action="store_true", help="compare instead of writing")
    check = p.parse_args().check
    text = json.dumps(dict(sorted(build().items())), separators=(",", ":")) + "\n"
    if check and OUT.read_text() != text:
        sys.exit(f"{OUT.relative_to(ROOT)} is not what these sources give")
    if not check:
        OUT.write_text(text)
    print(f"{hashlib.sha256(text.encode()).hexdigest()}  {OUT.relative_to(ROOT)}{', exactly what these sources give' * check}")


if __name__ == "__main__":
    main()
