# PQ0X

[![PQ0X: post quantum, non-custodial web3 wallet](brand/PQ0X-preview.png)](https://pq0x.com)

**Post quantum. Non-custodial web3 wallet. Your keys – your coins. Make any asset on any EVM quantum secure right now, without waiting for a network update.**

**[Open the wallet](https://pq0x.com)** &nbsp; [Documentation](https://pq0x.com/docs/) &nbsp; [Whitepaper](paper/PQ0X-whitepaper.pdf) &nbsp; [Contracts](#the-contracts) &nbsp; [Security](docs/SECURITY.md)

> **Experimental scientific software, subject to security audit. Use test amounts only.** It comes as is, without warranty of any kind, and can have bugs and security flaws, even after audits: you use it at your own risk. [What was checked, and what was not](docs/SECURITY.md#what-was-checked).

This is the source code of PQ0X 0.15.2 alpha: the smart contracts, the wallet, its documentation, the tests, and [the paper](paper/README.md) with its measurements. The website https://pq0x.com is the branch [gh-pages](../../tree/gh-pages) of this repository.

## How it works

PQ0X is a smart contract wallet with one address on every EVM network you choose, for coins, tokens and NFTs. Every payment, every message and every change of keys takes a signature with SLH-DSA-SHA2-128s, which NIST has standardized as FIPS 205. It rests on the hash function SHA-256 alone, and a contract checks it with what every EVM network has today.

| | |
|---|---|
| **Daily key** | one for each network, encrypted on your device. It pays and signs |
| **Three backup keys** | 24 words each, on paper. One can freeze the wallet, two can replace any key |
| **Security level High** | every payment takes a backup key too |
| **Nobody else** | there is no administrator. Nobody can move your coins, stop a payment or change the contract |

A payment costs about a million gas, because the signature is checked on chain. Service fee: none on GenesisL1. On every other network, 0.1% of the amount or 1 wL1 per transaction. The PQ0X protocol uses [wL1 coins](https://www.coingecko.com/en/coins/genesisl1) across EVM networks to lower service fees.

The wallet is one HTML file with its JavaScript inside. It needs no browser extension and no program on a server, loads nothing from other places, and does not track you.

## The contracts

PQ0X 0.15 and its signature checker have the same address on every network, because it follows from their code.

| | Address | Keccak-256 of the code there |
|---|---|---|
| PQ0X | `0x2560e1634Eb821E601C70fd5DD166BC59284a708` | `e5c099fef7603c2601fcd9933e8a6996cb968b12dbdb0b0d1f2472c743cbb2bd` |
| The signature checker | `0x898D58244c9759D4b824D755312E5667f628c0EC` | `ee9e9858ec93a9a3b4ddfbcca06a65c145ff943fdd06542fc7a144e1ee66b600` |

| Network | Chain ID | Installed in block | Transaction |
|---|---:|---:|---|
| [GenesisL1](https://gl1x.com/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 29 | [14,269,934](https://gl1x.com/block/14269934) | [`0x39ba7091…5af11b67`](https://gl1x.com/tx/0x39ba7091dc93ea2d18155c66c29e1d54a53516efeb09cee2f1d8d0445af11b67) |
| [Base](https://basescan.org/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 8453 | [74,581,855](https://basescan.org/block/74581855) | [`0x64b76b12…89ddca7a`](https://basescan.org/tx/0x64b76b12ed0928a7c5e885e97c1f90d4460e69adc31a7f724a7e6cf489ddca7a) |
| [Ethereum](https://etherscan.io/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 1 | [26,699,543](https://etherscan.io/block/26699543) | [`0x8d4733ae…5e29b359`](https://etherscan.io/tx/0x8d4733ae4fac71f52fbd6b4553a665329f7ec8704f31f23c7d517a895e29b359) |
| [BNB Smart Chain](https://bscscan.com/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 56 | [141,197,832](https://bscscan.com/block/141197832) | [`0x96b2febb…2060ced9`](https://bscscan.com/tx/0x96b2febb048262a9f683eb0d45761b5c306a0b6b2a52d76a6a76c7322060ced9) |
| [Polygon PoS](https://polygonscan.com/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 137 | [99,600,905](https://polygonscan.com/block/99600905) | [`0x2329aa2f…f61a0c3d`](https://polygonscan.com/tx/0x2329aa2fe065e0086c360b93812dd944aa540afc7aa69794bd0cd41df61a0c3d) |
| [Arbitrum One](https://arbiscan.io/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 42161 | [536,252,044](https://arbiscan.io/block/536252044) | [`0x69ef64ab…1fae3249`](https://arbiscan.io/tx/0x69ef64ab0c9d5f2361cd357720e0509e5934fbebd92fa59746a3d90f1fae3249) |
| [OP Mainnet](https://optimistic.etherscan.io/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 10 | [161,254,163](https://optimistic.etherscan.io/block/161254163) | [`0xdb84c98e…3fdaf306`](https://optimistic.etherscan.io/tx/0xdb84c98e21803562e676052b3d6cc19a3f2f12db66670fa35257a6393fdaf306) |
| [Avalanche C-Chain](https://snowtrace.io/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 43114 | [103,965,736](https://snowtrace.io/block/103965736) | [`0xb0ca77ae…3ec5b685`](https://snowtrace.io/tx/0xb0ca77aec0279d41dcf5e39636944609c098010818fe90af5dfcc2a53ec5b685) |
| [Robinhood Chain](https://robinhoodchain.blockscout.com/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 4663 | [145,563,062](https://robinhoodchain.blockscout.com/block/145563062) | [`0xc44a0d10…f110c09e`](https://robinhoodchain.blockscout.com/tx/0xc44a0d10f45c9a1d49e79de345906fbb1d7193e3c064cd13d1f3199af110c09e) |
| [Monad](https://monadscan.com/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 143 | [133,559,466](https://monadscan.com/block/133559466) | [`0xacf77a31…a23a61dc`](https://monadscan.com/tx/0xacf77a31d95e8c90e171bc3ef3ac7c563a9da63ff9da1880669d3217a23a61dc) |
| [Arc](https://explorer.arc.io/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 5042 | [38,027,657](https://explorer.arc.io/block/38027657) | [`0x7d8d2e29…4ae3fb25`](https://explorer.arc.io/tx/0x7d8d2e296997e8ff27825614f411cb8abc9911debc0951de66833e6a4ae3fb25) |
| [Sepolia (test network)](https://sepolia.etherscan.io/address/0x2560e1634Eb821E601C70fd5DD166BC59284a708) | 11155111 | [12,402,285](https://sepolia.etherscan.io/block/12402285) | [`0x30a729a9…54b4be30`](https://sepolia.etherscan.io/tx/0x30a729a981bd5c452fc77259cdc9e410a950eb6d5c27c999da47373854b4be30) |

[The protocol](docs/PROTOCOL.md) has every function, digest and format. [For developers](docs/guide/developers.md) says how an app works with a PQ0X account.

## Files

| | |
|---|---|
| `src/`, `build/` | the smart contracts in Solidity, and what the compiler makes of them |
| `page/` | the parts of the wallet and of the website, `page/networks.json` the networks with their tokens and exchanges |
| `pq0x/` | the wallet as a Python program for a terminal, which needs nothing but Python 3.9. [How to use it](docs/TERMINAL.md) |
| `tools/` | build the contracts, the wallet and the website, and check a release |
| `tests/` | 375 tests. All keys in there are public. `tests/deep/` has the proofs and the long random tests |
| `docs/` | [the documentation](docs/README.md), `docs/guide/` the part that is on the website |
| `paper/` | [the paper](paper/README.md) as PDF and LaTeX, with the scripts, the signatures and the results behind its numbers |
| `brand/` | the icon and the logo |

## Is the website made of this source?

Anybody can find out. These commands build the website from this source, load the one that visitors get, and compare every file:

```sh
python3 tools/make_site.py --creator 0x5406C4a847E5F0764F08465eDf1E3f0ACD40B859 --host github --code https://github.com/GenesisL1/PQ0X --to site
python3 tools/make_site.py --live --to site
```

The wallet page that you save with **Run locally** is `index.html` of the website. `SHA256SUMS` of the website and of the [release](../../releases) have its SHA-256.

## Build it and test it

```sh
sha256sum --quiet -c SHA256SUMS                   # says nothing if every file is right
python3 tools/build.py --check                    # compiles the contracts again with the official solc and compares
python3 tools/make_page.py                        # writes the wallet page that the tests use
python3 -m venv .venv && .venv/bin/pip install -r requirements-test.txt
.venv/bin/python tools/release.py --jobs 2        # everything, and all tests. About 45 minutes on two cores
```

Python 3.9 or newer is enough to build. The tests ran with Python 3.13, and need [anvil](https://getfoundry.sh) and Chrome or Chromium, or the browser of `.venv/bin/playwright install chromium`. [What came out](docs/TESTED.md). The proofs in [tests/deep](tests/deep/README.md) take hours and are separate.

What GitHub does here after every change is less than that: it compares the checksums, compiles the contracts and builds the website. It does not run the tests.

A wallet page from `tools/make_page.py` belongs to no installation of PQ0X yet. It asks for one, so that you can try everything on a chain of your own. The page of the website has it built in.

The contract gets another address with every change, also of a comment, and so does every wallet.

## From IPFS

The website is also a folder in [IPFS](https://ipfs.tech), where an address names the exact files. Each [release](../../releases) names the one of its version. `python3 tools/ipfs.py site` works it out from the files, if they were made with `--host ipfs`. [How to open it, and what to look out for](docs/guide/keys.md#keep-the-page-safe).

## Report a fault

**Never post words from your sheets, a passphrase or a backup file. Nobody from PQ0X asks for them, and nobody writes to you first.**

If a fault puts coins or keys at risk, [report it privately](.github/SECURITY.md). For anything else open an issue. Please ask in an issue before you send code.

## License

Copyright 2026 Decentralized Science Labs LLC.

PQ0X is under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). Personal and other noncommercial use is allowed: read it, run it, change it, share it. Commercial use is reserved to Decentralized Science Labs LLC. The license text decides what counts as which. [Parts by others](THIRD_PARTY_NOTICES.md) keep their own licenses. [Terms](TERMS.md), [privacy](PRIVACY.md), [risks](LEGAL.md).
