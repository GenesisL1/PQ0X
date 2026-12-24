# Parts by others

The [PolyForm Noncommercial License 1.0.0](LICENSE.md) covers PQ0X. The parts below belong to others and keep their own licenses. Whoever passes them on has to keep these notices.

| Part | From | License |
|---|---|---|
| The network icons in `page/icons/`, except the GenesisL1 mark | [web3icons](https://github.com/0xa3k5/web3icons), Copyright (c) 2024 0xa3k5 | MIT |
| The word list `pq0x/words.txt`, unchanged | [BIP-39](https://github.com/bitcoin/bips/blob/master/bip-0039/english.txt) by Marek Palatinus, Pavol Rusnak, Aaron Voisine and Sean Bowe | MIT |
| The fonts `page/geist.woff2` and `page/geist-mono.woff2`, reduced to Latin characters | [Geist](https://github.com/vercel/geist-font), Copyright 2024 The Geist Project Authors | [SIL Open Font License 1.1](https://openfontlicense.org), its text is in `page/geist-LICENSE.txt` |
| The code of the deployer in `pq0x/installation.py`, unchanged | [Deterministic deployment proxy](https://github.com/Arachnid/deterministic-deployment-proxy) by Arachnid | [Unlicense](https://unlicense.org/) |
| The forwarding sequence in the 51-byte account code, adapted | [ERC-1167](https://eips.ethereum.org/EIPS/eip-1167) | CC0 |
| The exchanges in `tests/swaps.json`, for the tests on a local chain and in no page. `tools/swap_fixtures.py` names the exact sources and builds them again | Uniswap v2, v3, v4 (PoolManager, the liquidity helper of its tests, V4Quoter), QuoterV2 and the Universal Router 2.3.0 by Uniswap Labs, as published on npm; Multicall3 by Matt Solomon and others; Aerodrome's pools and Slipstream by Aerodrome Finance; the Universal Router of Velodrome Finance; PancakeSwap's v3 pools, factory and QuoterV2 and its Universal Router by PancakeSwap, with the libraries that it names | GPL-3.0-or-later (Uniswap v2, Uniswap's and Velodrome's Universal Routers, Aerodrome's pool), GPL-2.0-or-later (both QuoterV2, Slipstream, PancakeSwap's pools and Universal Router), BUSL-1.1 (Uniswap v3's factory, Uniswap v4's PoolManager, Aerodrome's pool factory), MIT (Multicall3, V4Quoter); the liquidity helper of Uniswap v4's tests is published in @uniswap/v4-core without a license of its own |
| `tests/vendor/PancakeFactory.sol`, for the tests only | PancakeSwap's v2 factory and pair, as verified on BscScan, derived from Uniswap v2 | MIT as BscScan gives it; Uniswap v2 is GPL-3.0-or-later |
| The test signatures in `tests/vectors.json` and `page/checks.json`, selected and converted on 18 and 19 December 2026 | [ACVP server](https://github.com/usnistgov/ACVP-Server) of the National Institute of Standards and Technology (NIST) | NIST's terms below |

Network names and logos belong to their owners. QR Code is a registered trademark of DENSO WAVE INCORPORATED. NIST does not endorse this software. Compilers and test tools that you install separately keep their own licenses. The package contains none of them.

Everything else is by Decentralized Science Labs LLC. The signers in `pq0x/slh.py` and `page/shared/core.js` were written from the text of FIPS 205. No library is in the two pages.

## The MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## NIST's terms

NIST-developed software is provided by NIST as a public service. You may use, copy, and distribute copies of the software in any medium, provided that you keep intact this entire notice. You may improve, modify, and create derivative works of the software or any portion of the software, and you may copy and distribute such modifications or works. Modified works should carry a notice stating that you changed the software and should note the date and nature of any such change. Please explicitly acknowledge the National Institute of Standards and Technology as the source of the software. 

NIST-developed software is expressly provided "AS IS." NIST MAKES NO WARRANTY OF ANY KIND, EXPRESS, IMPLIED, IN FACT, OR ARISING BY OPERATION OF LAW, INCLUDING, WITHOUT LIMITATION, THE IMPLIED WARRANTY OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, NON-INFRINGEMENT, AND DATA ACCURACY. NIST NEITHER REPRESENTS NOR WARRANTS THAT THE OPERATION OF THE SOFTWARE WILL BE UNINTERRUPTED OR ERROR-FREE, OR THAT ANY DEFECTS WILL BE CORRECTED. NIST DOES NOT WARRANT OR MAKE ANY REPRESENTATIONS REGARDING THE USE OF THE SOFTWARE OR THE RESULTS THEREOF, INCLUDING BUT NOT LIMITED TO THE CORRECTNESS, ACCURACY, RELIABILITY, OR USEFULNESS OF THE SOFTWARE.

You are solely responsible for determining the appropriateness of using and distributing the software and you assume all risks associated with its use, including but not limited to the risks and costs of program errors, compliance with applicable laws, damage to or loss of data, programs or equipment, and the unavailability or interruption of operation. This software is not intended to be used in any situation where a failure could cause risk of injury or damage to property. The software developed by NIST employees is not subject to copyright protection within the United States.
