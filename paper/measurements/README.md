# The measurements of the PQ0X paper

Decentralized Science Labs LLC, December 2026. PQ0X 0.15.2 alpha, contract 0.15.

| File | What it does | Result |
|---|---|---|
| `steps.py` | the exact distribution of the hash chain steps | `results/steps.json` |
| `sign.py` | makes signatures, and works the ones of the paper out again. They are in `signatures.bin`: 1,000 times a public key (32 bytes), a message (32) and a signature (7,856) | `signatures.bin` |
| `build_others.py` | compiles the three other public verifiers | `others.json` |
| `questions.py` | the four verifiers, and how each one is asked. The next three use it | |
| `compare.py` | checks every signature with all four verifiers and counts its steps. About 40 minutes | `results/signatures.csv` |
| `second_evm.py` | the same 4,000 checks in a second EVM (revm, in anvil) under the rules of Osaka | `results/second_evm.json` |
| `own_builds.py` | our builds of the other verifiers against the gas that their authors have published for their own ones | `results/own_builds.json` |
| `inputs.py` | every input of SHA-256 that the checker makes for the 1,000 signatures, compared with what the text of FIPS 205 gives. About ten minutes | `results/inputs.json` |
| `operations.py` | the gas of whole transactions, of installing, and of changing the service fee and who gets it, with the receipt of each of the three transactions behind every row | `results/operations.json`, `results/operations_receipts.json` |
| `swaps.py` | the gas of ten kinds of exchange, as the wallet page makes them, through the exchanges' own contracts, with the receipt and the route of each of the three transactions behind every row | `results/swaps.json` |
| `approvals.py` | what the limit on approvals costs: payments that approve a token, with the contract as it is and with this check taken out | `results/approvals.json` |
| `parts.py` | where the gas of a payment goes | `results/parts.jsonl` |
| `speed.py` | how long signing takes | `results/speed.json` |
| `wide_keys.py`, `WideChecker.sol` | an account of the contract as it is moves to keys of 64 bytes and back, at once and one key at a time, and what has to be refused on the way | `results/wide_keys.json` |
| `tests/deep/run.py proofs` | the statements that Halmos checked, for the contract as it is, with the paths and the seconds of each | `results/proofs.json`, what the program said: `results/runs/proofs.log` |
| `tests/deep/networks.py` | the contract on the nodes of the real networks, in read-only calls that send nothing. For the paper a web page made the same calls on 22 December 2026, with the contract of that day, the day before its last changes | `results/networks.json` |
| `tests/deep/networks.py beside` | the same calls with the contract as it is, on local chains with the same twelve chain identifiers | `results/present.json` |
| | what the tests said about contracts with one check or one change of state taken out or altered, each with the test that noticed it, or why it does not matter. The numbers with an L are lines of `src/PQ0X.sol`. All rows were made with the contract as it is | `results/mutations.csv`, the exact changes: `results/altered.json`, what the runs said: `results/runs/altered.log` |
| `altered.py` | makes any of these contracts again out of the source code, and runs the test that noticed it | |
| | the installations on the 11 networks and on Sepolia, with block, transaction, time and gas, as the explorer that is named with each one showed them on 24 December 2026, and the transactions with which the service fee went to a PQ0X account | `results/installed.json` |
| `replay.py` | the first account that was opened on GenesisL1 and its first payment once more, on a local chain with the same data. The gas and what is left in the account have to be the same | the two transactions: `results/genesisl1.json`, what came out: `results/replay.json` |
| `release.py` | how many tests the source code has, from `docs/TESTED.md`, the SHA-256 of `src/PQ0X.sol`, and the Keccak-256 of the compiled contracts, worked out from `build/` | `results/release.json` |
| `make_numbers.py` | the numbers and the figure of the paper, out of `results/`. It works out once more what `release.py` does, and stops if `results/release.json`, the proofs, the altered contracts, `present.json` or the installations are about another contract | `../tex/numbers.tex`, `../tex/data/` |

## Run it again

You need Python 3.11 or later with the packages of [`requirements-test.txt`](../../requirements-test.txt), and Solidity 0.8.26, which [`tools/build.py`](../../tools/build.py) downloads. The scripts take the contracts and the programs from the source code around this folder. `speed.py` and `swaps.py` use the wallet page, which `python3 tools/make_page.py` makes.

```sh
cd paper/measurements
python3 steps.py
python3 build_others.py /path/to/solc-0.8.26 /path/to/repositories     # its first lines say which ones
python3 compare.py results/signatures.csv                              # or a part: compare.py part.csv 0 19
ANVIL=/path/to/anvil python3 second_evm.py
python3 own_builds.py /path/to/repositories
python3 inputs.py
python3 operations.py
CHROME=/usr/bin/google-chrome python3 swaps.py
SOLC_0_8_26=/path/to/solc-0.8.26 python3 approvals.py
python3 parts.py 15
python3 wide_keys.py /path/to/solc-0.8.26
CHROME=/usr/bin/google-chrome python3 speed.py
ANVIL=/path/to/anvil python3 replay.py
SOLC_0_8_26=/path/to/solc-0.8.26 python3 altered.py /path/to/a/new/folder 1 4 262   # rows of the list, or $(seq 335) for all of them, which takes hours
python3 make_numbers.py ../tex                                         # or any other folder. It writes the numbers and the data of the figure there
```

**Where the 1,000 signatures come from.** The file is from 20 December 2026. Keys and messages follow from the numbers 0 to 999. The derivation of a key has a label with the version of the contract, and here it is `PQ0X/0.9/BACKUP`, so the program of a later release gives other keys for the same numbers unless it is set to that label, as `sign.py` does. The signer mixes fresh randomness into each signature, so `sign.py make` gives other signatures with the same distribution. But what comes of the randomness are the first 16 bytes of each signature, and the rest follows from the key, the message and them. `sign.py check` takes these 16 bytes from the file and works everything else out. On 23 December 2026 all 1,000 records came out the same, byte for byte.

`make_numbers.py` gives the same numbers and figure data from `results/`. What is archived differs:

- **The checks:** the inputs themselves, in `signatures.bin`. The gas of a check repeats for the same code, inputs and rules of the EVM.
- **Whole transactions and exchanges:** what the receipts of three transactions for each row said, in `results/operations_receipts.json` and `results/swaps.json`: hash, gas, the gas of each check, the size of the calldata and the route of an exchange. Not the calldata. A new run makes new signatures and differs by a few hundred gas besides the checks.
- **Reserving and installing:** one transaction each. The contract checks no signature in it, so it takes the same gas every time.
- **The nodes of real networks:** a single call for each value, in `results/networks.json`. It depends on the state of the network at that time, and the contract was the one of the day before the last changes. Nobody has repeated it with the contract as it is. `results/present.json` has the same calls with that one on local chains only. Eight networks had USDC and wL1 in it, two wL1 only, Sepolia USDC only, GenesisL1 its wrapped coin. The fixed fee was 1,000,000 base units of the token, which is 1 USDC but only 0.000000000001 wL1.

 The times depend on the hardware. The numbers of the paper come from Python 3.13, py-evm 0.12.1b1, Solidity 0.8.26 and anvil 1.7.1.

The SHA-256 of `signatures.bin` is `53b25f1cfb5496f74cc19620217663930e8fe6447fe3f7b187106f17a1f87908`.

PQ0X and these files are under the PolyForm Noncommercial License 1.0.0, https://polyformproject.org/licenses/noncommercial/1.0.0. Required Notice: Copyright 2026 Decentralized Science Labs LLC. The other verifiers are not here. They belong to their authors, under the MIT License.
