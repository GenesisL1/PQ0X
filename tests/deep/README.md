# Proofs and long random tests of the contract

They go further than the tests that `tools/release.py` runs, and the first three take hours. The author of the contract made them for this contract, 0.15, with one exception from the day before the last changes, which concern only the service fee: the trial on the real networks, [see below](#the-real-networks). They are no audit. Whoever audits the contract can run them again, change them and add to them.

| | What it does | Result |
|---|---|---|
| `python3 tests/deep/run.py proofs` | proves statements about the contract for all values at once, with [Halmos](https://github.com/a16z/halmos) | all 19 statements hold. The 3 others say that the right keys do not work, and fail as they have to. One of the 19 takes more than an hour, that new keys take two backup keys |
| `python3 tests/deep/run.py model` | does everything that can happen to an account in random order, and compares it with a model after each step | 6,000 sequences of 500 steps, 3,000,000 in all, and no difference. Half of them begin with a PQ0X that its creator has installed, and the same ones begin again with one that somebody else has |
| `python3 tests/deep/run.py faults` | puts 31 faults into the contract, one at a time, to see whether the model would notice them | it notices all 31 |
| `python3 tests/deep/run.py bits` | gives the real signature checker a good signature with one bit turned around | it refuses all 62,848 of them, and the same for every bit of three keys and three digests, and for wrong lengths |
| `python3 tests/deep/networks.py` | runs the contract on the nodes of the real networks, in read-only calls that send nothing | everything as it should be on all 12 networks on 22 December 2026, [see below](#the-real-networks) |
| `python3 tests/deep/networks.py --save FILE` | the same, and writes a file with everything that came out: the block of each network, its hash, every question and what every step cost | not run on the real networks yet |
| `python3 tests/deep/networks.py beside FILE` | adds to such a file what the same calls cost on an empty chain of your computer. Needs anvil | the difference is what the network does |
| `python3 tests/deep/networks.py again FILE` | asks everything in such a file once more, about the same blocks | every network the same, as long as its node remembers the block |
| `python3 tests/deep/networks.py stats` | asks each node the question of the page Stats, for as many accounts as the page puts into it, and compares the answer with single questions about the same block | not run yet |
| `python3 tests/deep/networks.py past` | asks each node in the list what it still knows of blocks some days ago | not run yet. The nodes for old blocks were chosen by [measurements that others publish](https://swiftnodes.io/public-rpc), of 20 December 2026 |

The first four need git, [forge](https://getfoundry.sh) 1.7.1 and, for the proofs, `pip install halmos==0.3.3`. The contract is compiled from `src/` with the settings of `tools/build.py`. Everything is put together in `tests/deep/.work`. The others need only Python and the internet.

## What the proofs say

In the place of the signature checker stands `StolenKeys.sol`. It accepts a signature if the proof has given the attacker that key, and refuses every other one. So the proofs are about the rules: which keys it takes to change something. They say nothing about SLH-DSA itself. For that there are NIST's examples, the tests in `tests/test_checker.py`, and `bits`.

| Who has what | What is proved, for every sender, amount, number and time |
|---|---|
| all three backup keys, level Standard | no payment goes out without the daily key |
| all three backup keys, level High | the same |
| the daily key, level High | no payment goes out without a backup key |
| the daily key and one backup key, level High | a payment goes out only with the number of that backup key |
| the daily key | the account cannot be frozen with it |
| one backup key | it can freeze the account and change nothing else, and only with its own number |
| the daily key and one backup key | they cannot set new keys |
| the daily key and one backup key, the account frozen | no payment goes out, and no message is signed |
| two backup keys | after new keys all four are different and none is zero, the counters have moved, the account runs, and the keys are the ones that were signed |
| two backup keys and an old daily key | a key that was replaced never comes back, also not in another place |
| no key | no function changes anything in an account |
| anybody | what is stored in PQ0X itself changes only through the one who gets the service fee, and only in one of two ways. It announces another fee, within the limits: then the receiver stays, and the fee in force stays for a day. Or it names another receiver, which is none of PQ0X's own contracts and no token of a price: then both fees and the day stay as they are |
| nobody | the fee after the installation by the creator is 0.1%, or 1 wL1, and goes to the creator, at any later time as long as nobody has changed it |
| somebody else who installs PQ0X | then there is no fee, and only the creator can change that, by naming somebody whose fee is nothing at first |
| whoever gets the fee | a price is at most 10 whole units of a token with 1 to 18 decimals |
| anybody, on chain 29 | there is no fee, and nobody can set one or name somebody for it, the creator included |
| the daily key | a payment of coins costs at most what it sends, the share and the signed refund, and the share is the one of the rate |
| the daily key | after any of nine ways to give a permission, the spender may take no more of a token than the account holds |
| all keys | a token never gets a yes to a signature |

## What they do not say

- A payment in the proofs has one call. Data of any length is tried with 0 and 65 bytes, and lists with one entry. The model has more variety and proves nothing.
- The prover does not count gas. What happens with too little of it is in `tests/test_limits.py`, `tests/test_fee.py`, `tests/test_spend.py` and `tests/test_prices.py`.
- The share stands in the proof the way the contract writes it, `n / 10000 * rate + n % 10000 * rate / 10000`. That this is `n * rate / 10000`, rounded down and without an overflow, is plain arithmetic: with `n = 10000 * q + r` it is `q * rate` plus the rest.
- `run.py proofs --fault 3` puts one of the faults into the contract first. Then a proof has to fail, if it is about that rule.
- Both stand-ins for the checker take the place of `src/SLHDSA128s.sol` and nothing else, so the rest of the code is the one that gets installed.

## The real networks

A node can try out a transaction without carrying it out, and take some accounts for what they are not. So a contract can be used on a network where nobody has installed it. On 22 December 2026 we made the calls of `networks.py` from a web page, on the nodes that `page/networks.json` names for the 11 networks and Sepolia. On each of them

- the deployer installed PQ0X at its address, with exactly the code of that day, and its checker with it,
- an account opened, and paid with a real signature,
- it paid coins with the share of 0.1%, and the gas was paid back,
- it paid tokens, once with the share and once with a fixed amount, and the receivers had what they should. These were the network's own USDC and wL1 on Base, Ethereum, Polygon PoS, Arbitrum One, OP Mainnet, Avalanche, Monad and Arc, only wL1 on BNB Smart Chain and Robinhood Chain, and only USDC on Sepolia. The fixed amount was 1,000,000 base units: 1 USDC, but only 0.000000000001 wL1,
- an approval of more than the account had was refused,
- a signed message was good for another contract, and not for the token.

**A day later the parts of the contract that set the service fee were changed:** the constructor sets the first one, whoever gets the fee changes it, and names who gets it after that. The rest of the source is as it was, except for the number of the version. So the addresses are new, and the code is 182 bytes longer. The payments of the trial did not use what was changed, because it writes a fee into the storage of the pretended contract, where it looks the same now. But installing runs the constructor, and that was the one of that day.

**What the contract takes as it is,** with the same calls on empty local chains that have the numbers of these networks, on 24 December 2026:

| | Then | Now |
|---|---:|---:|
| Install, by somebody else than the creator | 4,129,674 | 4,166,976. With the number of GenesisL1 4,166,714 |
| Install, by the creator, who sets the first fee | | 4,217,905 to 4,218,241 with a stand-in for wL1, 4,195,796 without wL1 (Sepolia), 4,166,714 on GenesisL1, which has no fee |
| Open | 187,588 | 187,632 |

This is what the inner call takes, without the 21,000 of a transaction and its data. [Whole transactions](../../docs/PROTOCOL.md#costs-in-gas) take more. The gas of a payment cannot be compared in this way: with another contract the account has another address, so the signatures are others and take another number of hashes. The program now also installs PQ0X as the creator would and looks at the first fee. This has run on local chains only.

On GenesisL1 there is no service fee, and the token was wrapped L1. Arc's node does not let its USDC ask, so there only wL1 did.

We did not write down the blocks of that day. The program now asks about one block of each network, and the signatures are the deterministic ones of FIPS 205, so every run asks the same. With `--save` everybody can repeat a run at the same blocks, as long as a node remembers them.

What it cost that day, in gas, against the same calls with the same signatures and the same contract, the one of that day, on a local chain:

| | Install | Open | First payment | Coins, with the share |
|---|---:|---:|---:|---:|
| Base, Ethereum, BNB Smart Chain, Arbitrum One, OP Mainnet, Avalanche, Robinhood Chain, Arc | the same | the same | the same | the same |
| GenesisL1 | the same | the same | the same | 2,800 less |
| Polygon PoS | the same | 5,040 more | 13,440 more | 19,320 more |
| Monad | 2,903 more | 3,133 more | 13,139 more | 38,547 more |
| Sepolia | 27,247,944 more | 495,902 more | 161,700 more | 149,700 more |

In a transaction the last three columns are 7,500 lower on Monad, because the first look at the account that it goes to costs nothing extra. The 2,800 come from how the node of GenesisL1 counts what is only pretended. On Polygon the first look at a place in storage costs 5,460 gas in place of 2,100. On Monad the first look at an account costs 10,100 in place of 2,600, and the first look at a page of 128 places 8,100. Sepolia has the prices that Ethereum is going to have. `tests/test_prices.py` runs the contract at the prices of Monad and Polygon.
