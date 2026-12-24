# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Compiles the three other public verifiers with the settings of their own projects, and with Solidity 0.8.26 like PQ0X.
usage: build_others.py SOLC FOLDER. FOLDER holds the three repositories at the commits that the paper names:
  git clone https://github.com/glaux-eth/slh-dsa-verifier             (21f7cfa)
  git clone https://github.com/Qloak-ai/pq-verifiers                  (d93cab9)
  git clone https://github.com/andreysobol/quantum-smart-wallet       (868d1d1)"""
import json, pathlib, subprocess, sys
import meter

solc, folder = sys.argv[1], pathlib.Path(sys.argv[2])

def build(files, settings, contract, change=lambda text: text):
    sources = {name: {"content": change((folder / path).read_text())} for name, path in files.items()}
    asked = {**settings, "outputSelection": {"*": {"*": ["evm.deployedBytecode.object", "evm.methodIdentifiers"]}}}
    out = json.loads(subprocess.run([solc, "--standard-json"], input=json.dumps({"language": "Solidity", "sources": sources, "settings": asked}), capture_output=True, text=True).stdout)
    assert not [e for e in out.get("errors", []) if e["severity"] == "error"], out["errors"]
    evm = out["contracts"][contract[0]][contract[1]]["evm"]
    return {"code": evm["deployedBytecode"]["object"], "methods": evm["methodIdentifiers"]}

result = {
    # Its source asks for exactly 0.8.28, so this one line is changed. Its EVM version Prague is not known to 0.8.26, and it uses nothing of it.
    "glaux": build({"src/GlauxSlhVerifier.sol": "slh-dsa-verifier/src/GlauxSlhVerifier.sol", "src/ISlhDsaVerifier.sol": "slh-dsa-verifier/src/ISlhDsaVerifier.sol"},
                   {"optimizer": {"enabled": True, "runs": 10000}, "evmVersion": "cancun", "metadata": {"bytecodeHash": "none"}},
                   ("src/GlauxSlhVerifier.sol", "GlauxSlhVerifier"), lambda text: text.replace("pragma solidity =0.8.28;", "pragma solidity 0.8.26;")),
    "qloak": build({"src/slh-dsa/SlhDsaSha2.sol": "pq-verifiers/src/slh-dsa/SlhDsaSha2.sol", "test/slh-dsa/SlhDsaHarness.sol": "pq-verifiers/test/slh-dsa/SlhDsaHarness.sol"},
                   {"optimizer": {"enabled": True, "runs": 10000}, "evmVersion": "shanghai"}, ("test/slh-dsa/SlhDsaHarness.sol", "SlhDsaHarness")),
    "sobol": build({"src/SlhDsaSha2_128s.sol": "quantum-smart-wallet/slhsol/src/SlhDsaSha2_128s.sol"},
                   {"optimizer": {"enabled": True, "runs": 200}, "evmVersion": "cancun", "viaIR": True}, ("src/SlhDsaSha2_128s.sol", "SlhDsaVerifier")),
}
(meter.HERE / "others.json").write_text(json.dumps(result))
print({name: len(c["code"]) // 2 for name, c in result.items()}, "bytes")
