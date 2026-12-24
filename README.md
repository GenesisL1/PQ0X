# PQ0X

[![PQ0X: post quantum, non-custodial web3 wallet](preview.png)](https://pq0x.com)

**Post quantum. Non-custodial web3 wallet. Your keys – your coins. Make any asset on any EVM quantum secure right now, without waiting for a network update.**

Open it at **https://pq0x.com**

**The source code is public.** The smart contracts are in `contracts/`, and `index.html` has the whole wallet with its JavaScript inside, the way it was written. Anybody can read, check, change and run it, free for noncommercial use.

The whole source code is at [github.com/GenesisL1/PQ0X](https://github.com/GenesisL1/PQ0X): the contracts, the wallet, the documentation, the tests, the paper with its measurements, and the tool that makes this website.

| | |
|---|---|
| `index.html` | the wallet. One HTML file with everything inside. No program runs on a server, and it loads nothing from other places |
| `stats.html` | how many wallets there are on each network, and what they hold together. The page asks the networks, and `stats.json` can have a list for it to begin with |
| `contracts/` | the smart contracts: the wallet and its SLH-DSA-SHA2-128s (FIPS 205) signature checker, in Solidity |
| `terms.html`, `privacy.html` | the terms of service, and the privacy policy: PQ0X does not track you at all |
| `docs/` | the documentation: how to use the wallet, how to keep the keys, what to do after a loss, and how to build on it |

**PQ0X 0.15.2 alpha. Experimental scientific software, subject to security audit. It comes as is, without warranty of any kind, and can have bugs and security flaws, even after audits. Use it at your own risk, with test amounts only.**

Service fee: none on GenesisL1. On every other network, 0.1% of the amount or 1 wL1 per transaction. The PQ0X protocol uses [wL1 coins](https://www.coingecko.com/en/coins/genesisl1) across EVM networks to lower service fees.

## Run it locally

Press **Run locally** in the wallet, or download these files (on GitHub press **Code**, then **Download ZIP**) and open `index.html` with a double click. Each place that the wallet is opened from remembers its own wallets, so take yours along with a backup file.

`sha256sum -c SHA256SUMS` checks the files.

## License

Copyright 2026 Decentralized Science Labs LLC.

PQ0X is under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). Personal and other noncommercial use is allowed. Commercial use is reserved to Decentralized Science Labs LLC. [Parts by others](THIRD_PARTY_NOTICES.md) keep their own licenses.
