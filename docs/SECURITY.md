# Security

**PQ0X 0.15.2 alpha is subject to security audit.** Use test amounts until independent people have reviewed the contract, the signature checker and the tools. This page is for people who want the details. The short form for users is [Keys and security](guide/keys.md) and [Limits and risks](guide/limits.md).

## Who can move your coins

Only you. Everything that leaves a wallet needs its daily key, or two of its backup keys.

| | What they can do |
|---|---|
| Whoever gets the service fee | charge for payments, within limits that nobody can change: 0 to 0.5% of what a payment sends, or 0 to 10 whole units of a token that he names a payment if the payer chooses that. Nothing on GenesisL1. A change starts 24 hours later, also a change of the token, and every payment names the highest fee that its owner accepts. He can also name somebody else who gets it from then on, which changes nothing for those who pay |
| Whoever gets the service fee, beyond that | nothing. He cannot pay out of a wallet, freeze it, see its keys or change the contract |
| The creator, who installed PQ0X | the same as whoever gets the fee, as long as that is the creator. Once it has named somebody else, nothing |
| Whoever sends a transaction for you | get back the gas, as much as you have signed at most |
| Whom you gave an approval | take that much of the token, and no more than the wallet held when it gave the approval. A signed permit does not work: no token gets a signature from the wallet |
| Everybody else | nothing. The contract has no administrator, no upgrade and no way to run other code in its place |

[How the contract keeps the limits](PROTOCOL.md#the-service-fee). `tests/test_fee.py` tries to get around them: every function that can write, called by the creator with random values, on an account and on PQ0X itself, the first fee with and without wL1 and with somebody else who installs, the right to change the fee on its way from the creator to one account and on to the next, random fees and payments, changes of the fee while a payment is on its way, and receivers and tokens that get in the way.

## If a key is stolen

[Loss and theft](guide/recovery.md) has the steps for every case with the wallet page, and [the wallet program](TERMINAL.md#after-a-loss-or-a-theft) those in a terminal. This is the short form, with the commands.

| Stolen | What the thief can do | What you do |
|---|---|---|
| Daily key | spend on that network until you act. He cannot stop you | `freeze` with one backup key, then `reset --new-daily` with two |
| Daily key, with the security level High | nothing | `reset --new-daily` |
| Daily key file and its passphrase | the same on every network that uses the file, also on listed networks that you have not opened, because anyone can open those | the same on every open network. Open the other listed networks and reset them before you send anything there. The page says **Old key** on every network where the old one still works |
| One backup key | freeze the account, again and again. With the security level High he also needs the daily key to spend | `reset --replace-backup` on every open network |
| Two backup keys | take the account on every network, also on those you have not opened | nothing stops him. Race him with `reset`, or move the money |

## Which backup phrases still matter

**Until the account was opened on some network, no set of phrases is enough.** The address is made from the backup keys, the first daily keys of every listed network and the list itself, and the papers have only the first part. The transaction that opens the account for the first time, with the page or the program, names all of it. From then on two papers and the address bring the wallet back on any device. Before that it also takes the wallet file or the backup file, and if every copy is gone, whatever was sent to the address is lost. So **Receive** shows the address only after the first activation, or after you have given the page the backup file that you saved. If a program by somebody else opened the account, the list of networks can be missing in that transaction. Then it is enough only for an address that lists a single network. A test network does not count, because nobody knows how long it keeps its history.

A change of keys counts for one network only. So after you replaced a backup key somewhere, its old sheet still has work to do everywhere else.

| The account on a network | Which keys count | What follows |
|---|---|---|
| open | the three backup keys that are set there now. Two can reset, one can freeze | keep the sheets of the current keys |
| not open, but listed in the address | the daily key and the backup keys from the day you made the wallet. Anyone can pay to open it | if one of them was stolen, open the account there and replace the key before anybody sends something |
| not open and not listed | two of the three backup keys from that day | without two of these sheets it can never be opened there, even if you have all current keys of other networks |

`pq0x check` asks for the phrases and says for each network how many of the sheets in your hand work there. It knows what the wallet file knows, and shows the day when that was last compared with the network. `pq0x show` compares it.

## If a key is lost

| Lost | What you do |
|---|---|
| Daily key | `reset --new-daily` with two backup keys. After that save a new backup file, or copy the new `NAME.daily-N.json`. A file from before brings the wallet back without the key that works now, and both programs say so |
| One backup key | `reset --replace-backup` with the other two, on every open network |
| Two backup keys | move everything out with the daily key. With the security level High that also takes the last backup key. Do not freeze the account: nobody could start it again |
| The wallet file `NAME.json` | `restore --from` with a copy. The file holds no secret, so keep several: `export` writes one and checks it. Without it the account cannot be opened on further networks. If every copy is gone, `restore --tx` rebuilds it from the transaction with which this program opened the account, and checks that the node's answer fits the hash or your address. If another program opened the account, the list of networks is missing there, and that works only for an address that lists a single network |

## The creator

The creator is the ordinary account whose first transaction on each network reserves it for PQ0X. It has no power over wallets or coins. It gets the service fee until it names somebody else for it, and then it has no power left on that network.

If coins arrive at your address on a network without PQ0X, nobody can move them before PQ0X is there. Any account can install it where the creator has reserved the network. Elsewhere only the creator can begin, and if that is not possible any more, the coins are lost.

### Whoever gets the service fee

This is meant to be a PQ0X account with the security level High. Its keys change the fee and pass it on. What holds for every wallet holds for this one, and one thing more:

| | What it means | What you do |
|---|---|---|
| Its daily key is stolen | the thief can spend what has come in on that network. He can also announce another fee within the limits, which starts 24 hours later, and name his own address as the one who gets the fee, at once and for good | choose the level High for this wallet from the beginning: then the daily key alone does nothing, and he needs a backup key too. If a daily key is stolen, set a new one with two backup keys at once |
| Its keys are lost | nobody can change the fee any more. It stays as it is, and what comes in is lost | the same as for every wallet: three sheets in three places, and the backup file |

A foreign creator cannot pass for yours. All addresses follow from the creator and the code, the wallet program computes them itself, and it compares the code on chain with the expected hash before it uses anything.

## What is post quantum, and what is not

| | Safe from a quantum computer | Why |
|---|---|---|
| Daily key and backup keys | yes | SLH-DSA-SHA2-128s rests on SHA-256 alone |
| Keys that are stored, and backup files | yes, as far as the passphrase is good | encrypted with the passphrase through scrypt and HMAC-SHA-256. No elliptic curve and no RSA. [More](PROTOCOL.md#secrets-on-the-users-side) |
| The phrases on paper | yes | 256 random bits each |
| The address of a wallet | yes | keccak256. To find other keys for it would take about 2^80 steps one after the other |
| The gas account of a wallet | **no** | only an ordinary account can send a transaction. It has no rights, so keep only a little in it. Whoever breaks its key learns nothing about the daily key |
| The right to change the service fee and to pass it on | yes, once a PQ0X account gets the fee | it takes a signature of that account |
| The creator's account | **no** | an ordinary account. A thief could waste networks that are not reserved, and take the service fee where this account still gets it. Where it has named a PQ0X account, its key is worth nothing |
| The network | **no** | validators sign with classical keys on every network today. If somebody can forge their signatures, no wallet helps |
| The way the page reaches you | **depends** | HTTPS protects it. Keep a copy of the file, and compare its SHA-256 |

**How good does a passphrase have to be?** The page offers seven random words, which is 77 bits. A quantum computer that guesses with Grover's algorithm would need about 2^38 rounds. Each one is all of scrypt with 128 MB held in the quantum state, and they cannot run side by side without losing the advantage. That comes to about 2^61 runs of Salsa20/8, scrypt's inner function, one after the other, which nobody expects to become possible. A passphrase that a person makes up is usually far easier to guess, for ordinary computers too. The page refuses the worst ones only.

## Strength

There is one signature scheme and no choice of its size. You choose how many keys a payment takes, the **security level**:

| Level | A payment takes | What a thief needs |
|---|---|---|
| Standard | the daily key | the device and the passphrase |
| High | the daily key and one backup key from paper | both of that and a sheet of paper |

SLH-DSA also has larger sizes, of categories 3 and 5. They would be a protection from something that nobody can do for 128s either, and by a rough estimate a payment would cost 5 to 15 times as much gas. The High level protects from what really happens, a stolen device. If a larger size is ever needed, two backup keys can [move a wallet to another checker](PROTOCOL.md#functions) without a new address.

## Why SLH-DSA-SHA2-128s and nothing else

- **SLH-DSA is the most conservative of NIST's signature standards.** It relies on a hash function alone, and SHA-256 has been studied since 2001. ML-DSA relies on newer mathematics about lattices. What NIST has standardized is the algorithm. It has not looked at PQ0X, and neither has a laboratory that certifies products.
- **Its checker here is short** and written for PQ0X, 3,619 bytes. The ML-DSA checker that we tried while designing PQ0X has about twelve times as much code, and its authors say themselves that it is not for production.
- **It is cheaper here.** With that checker a payment took up to 2.6 times as much gas.

What speaks against it:

- NIST intends ML-DSA as its [primary signature standard](https://www.nist.gov/news-events/news/2024/08/nist-releases-first-3-finalized-post-quantum-encryption-standards) and SLH-DSA as the backup in case ML-DSA proves vulnerable. ML-DSA's signatures are smaller and faster to make. For a wallet that signs a few times a day this matters less than the safer foundation.
- 128s belongs to NIST's security category 1, the lowest of five. That means that breaking it should take as much work as finding an AES-128 key, for a quantum computer too.
- A signature has 7,856 bytes, and making one takes this program a second or two.
- The United States' list of algorithms for national security systems, CNSA 2.0, has ML-DSA-87 and not SLH-DSA. If such rules apply to you, PQ0X is not for you.

One key can sign as often as you like. If a fault is ever found in the checker or the scheme, two backup keys can [move the account to another checker](PROTOCOL.md#functions), as long as the old one still accepts good signatures. It costs about 5.4 million gas.

## What you rely on

- **SHA-256** for every key.
- **The checker on chain.** PQ0X brings it along, and its code is part of PQ0X's address. Two backup keys can replace it with any code. `reset --checker` shows the hash of that code and warns if it has instructions with which it could change later. `sign` warns before it signs such a request. Take only a checker that others have reviewed and that nobody can change.
- **keccak256 and 20-byte addresses**, like every account on an EVM network.
- **The Solidity compiler.** Version 0.8.26 has known faults. Two of them are in optimizer steps that could touch code like this one ([SOL-2026-7 and SOL-2026-10](https://docs.soliditylang.org/en/latest/bugs.html)). These steps are switched off in `tools/build.py`, which makes the code about 1% larger. The conditions of the other listed faults do not occur in PQ0X.
- **The network itself.** Validators still use classical signatures on most networks. PQ0X protects your account's authorization, not the consensus.
- **The account that pays the gas is an ordinary account**, the gas account of the page and the paying account of the program. It is not post quantum. It pays gas and can do nothing else, so keep a small amount in it.
- **The node you ask.** It cannot sign for you. A lying node can hide payments, show wrong balances or make you sign the same payment twice with two sequence numbers. Use your own or one you trust.
- **The machine that holds the daily key.** Malware there can spend. The security level High with an offline machine for the backup key closes this gap: `send --save`, then `sign` offline, then `submit`. The offline machine shows what it signs, and signs only if the backup keys in the request are the ones in its own copy of `NAME.json`.
- **The machine on which you type backup words.** Malware there can read them. With `--save`, or "Save for offline signing" in the page, that can be a computer that is never online. Otherwise a warning comes first. Words and passphrases are never shown while you type them. New phrases appear on the second screen of the terminal, which keeps no history. Some terminals can be set to keep it, so close the window afterwards.
- **The signers are not constant-time**, and secrets stay in the memory of the computer while they work. Do not sign on a machine that you share with strangers.
- **Your own eyes before you say yes.** The review shows what leaves the wallet, where it goes, the service fee, and on the offline device what the wallet pays back for gas at most, and to whom. "All details" has every field. It shows addresses, not names, because a token can have any name. The page adds the name only if you have put the token into your list. It shows the exact number of a token's units, and the usual way to write it only with an "if the token has 6 decimals", because nobody signs that. If a function means one thing in a token and another one in an NFT contract, it shows both. A call that it has no words for is shown with its number and its bytes. For a call that you make on the Contracts page, it also reads the values back with the names of the ABI that you gave. Nobody has checked those names.

## The wallet page

The page follows the same rules as the wallet program, with the same files. What is different is the place where it runs.

- **What it keeps.** Wallets, encrypted daily keys, names, lists and activity are in the storage of the browser, for the place that the page was opened from. Phrases are never stored, and neither are passphrases. A browser can delete its storage, so keep a backup file.
- **While it is unlocked**, the daily key and the key of the gas account are in the memory of a separate part of the page, a worker. Locking ends the worker. The page locks itself after ten minutes without use, and when it is closed. JavaScript cannot promise that nothing stays in memory, and its signer is not constant-time either.
- **What can get in.** The page loads no script, font or picture from other places. The browser runs only the one script whose hash stands in the page. Everything that comes from networks, contracts, files, links and codes is shown as plain text. A payment link or a QR code only fills in the form. Inside another page it is a preview that takes no secrets, so that nobody can lay something over its buttons.
- **Who can change it.** Whoever controls the website, and any browser extension that may read the page, can change what it does, and can read your passphrase the next time you type it. So keep your own copy of the file, compare its SHA-256 with `SHA256SUMS`, and use a browser profile without extensions for larger amounts. With the security level High a thief on this device cannot pay without a phrase from paper.
- **Who else can read the storage.** All pages of one website share it, and Chrome counts all files that you open from the disk as one website. They find encrypted keys there, and your addresses.
- **Swaps.** The page asks the exchanges' own quoters through the network's node, and through Multicall3 only where its code is the known one. A node that lies can show a wrong price, but not change what is signed: the router has to give at least the amount after the chosen slippage, or the whole payment fails, and the result goes to the account that called the router, which is the wallet. The tokens go to the router with a plain transfer inside the same payment, so the router can pay the pools with them and nobody gets an approval. The routers are the ones in `page/networks.json`: Uniswap's Universal Router 2.3.1 at the same address on every network, PancakeSwap's Universal Router on BNB Smart Chain and Base, and the router that Velodrome deployed for Aerodrome on Base. A swap through Uniswap v4 pays in what the router holds, swaps it and takes the result out, all inside the router's command `V4_SWAP`; the review accepts only pools without hooks and without limits per pool. The coin itself goes into such pools as it is, with the call. The review reads the swap back out of the bytes, and a swap of another shape, such as one whose result goes elsewhere, shows each action on its own. A bot can still trade right before a swap and take up to the slippage. Only these routers are read as swaps. Others are calls, with their bytes.
- **Whom it talks to.** To the node of the network on the screen, which learns your address. Where that node does not keep old blocks, the next one of the list is asked for them (`past` in `page/networks.json`), unless somebody has set a node of his own. "Look at all" and Stats ask every network's node, and Stats asks about PQ0X and not about you. Chainlist and CoinGecko are asked only when you press their buttons, and CoinGecko once more when you ask the networks again while Stats shows dollars. There is no tracker. A node gets eight questions at once at most. What your tokens are called and how many you have goes as a few questions through Multicall3, where its code is the known one, and one by one everywhere else.

## Things to know

- **Open the account before anybody sends something to it.** Coins can arrive earlier, but [before the first opening the papers are not enough](#which-backup-phrases-still-matter), and only an open account proves that everything works at this address on this network. Networks built with the Cosmos SDK, such as GenesisL1, have one more reason: there, somebody could turn an address that nobody has used into a vesting account, and contract code cannot be stored at one. GenesisL1's node, version 1.6.2.1, refuses such messages in ordinary transactions. An address that has already received a coin cannot be turned into one.
- **A login that was signed before the account is open** carries the opening along ([ERC-6492](https://eips.ethereum.org/EIPS/eip-6492)). Not every website understands that, and such a website refuses this signature also later. In an outside test a website with viem took it, and one with SIWE and ethers did not. So open the account first. Both programs say so before they sign.
- **The gas account bears a little of every payment itself**, about 20,000 gas, or 22,000 with the level High, some 13,000 more on Monad, and on rollups the fee for data. [Why](PROTOCOL.md#the-gas-account).
- **A signature for "any caller" can be used by any contract.** Logins need this. For orders name the contract with `--caller`. Tokens never get one, so a token's signed permit or signed transfer is refused, and an app has to ask for an approval inside a payment.
- **An approval covers at most what the wallet holds of the token when it is given.** What is left of it stays in the token until the app uses it up or you take it back, so it can also take tokens that arrive later, up to its amount. There is no unlimited approval, and at a token no permission without an amount works either, because it covers everything: `approve(address)`, `authorizeOperator`, `setOperator` and `setApprovalForAll`. A batch counts what its calls before have moved. A call that asks for an unlimited approval fails before anything is signed, and the page and the program say why. Give an app exactly what it needs, best in the same batch as the call that uses it. An approval of nothing always works, so you can always take one back. Permissions for NFTs are not limited this way, and neither are tokens that name no decimals or 0, or that need more than 200,000 gas to name them. Such tokens also get the wallet's signatures, as any other contract does. A contract that is a token and a collection at once (ERC-404) counts as a token, so permissions for its items do not work.
- **A contract can have functions of its own that give a permission**, and nobody can know all of them. Examples are `allow` of Compound and `setAuthorization` of Morpho, which let somebody move everything that you have there, `approveDelegation` of Aave, which lets somebody borrow in your name, and Permit2, which has permissions of its own for the tokens that you have approved to it. Some tokens can also run several of their own functions in one call, with `multicall`, and an approval inside of that is not looked at. The contract does not limit any of these. The page and the program say in words what these do, and show every call that they do not know with its bytes. Sign none that you do not understand.
- **Some NFT collections let only ordinary accounts and the wallets on a list hold or move their items.** PQ0X may not be on such a list. An item of such a collection that is sent to your address before the wallet is active could not leave it again. So ask before you move something of value.
- **A message hash without its text can be anything.** `login --hash` says so and shows the hash only.
- **What freezing and resetting do not undo.** Freezing pauses new payments and signatures of the account. A token allowance that the account granted stays valid inside the token, also while the account is frozen, and so does a permission for NFTs. If a thief gave himself one, withdraw it with `approve(thief, 0)` right after the reset, or move the tokens. The page looks up one spender at a time, and the permission for one NFT. It has no list of all permissions, because the tokens have none. Signatures that another contract has already used, for example an order or a permit, stay used.
- **A repaid sender can gain a little** when a batch deletes stored data, because the network's own discount is not visible to the contract. In a constructed worst case this was about 24%. The signed maximum always holds. On rollups the sender pays an extra data fee that the account does not repay, because the contract cannot see that either.
- **A payment in a file that names its sender** has the daily key's signature from the start. With the security level High it is complete as soon as a backup key has signed it, on whichever device that happens. From then on the address that it names can make the payment until the file expires, after an hour, or after a day with the level High. Another payment of yours that comes first makes it worthless.
- **The list of activity is not a set of books.** It has what this device did, up to 500 actions on each network, and what the logs say about tokens and NFTs in the blocks that you have loaded. It names these blocks, on the screen and in the files. Coins that arrive leave no log, and a share of coins that the service fee took is computed from the fee at that moment. The contract goes on without a share that its receiver does not take, so the page compares the wallet's balance before and after the block. The files keep apart the most that was signed, the fee that was worked out, and whether it arrived: yes, no, or not confirmed where the node keeps no older balances. Only what arrived counts in the amount.
- **The prices on the Fees page are examples**, averages from test chains with today's price of gas, and with what a rollup takes for data and for its operator, as far as it tells. On a network that charges all the gas that a transaction offers, they count the reserve too. The review of a payment has the estimate for that payment, the fee that a rollup takes for data if the network tells it, who pays, and what the wallet gives back.
- **A freeze made in advance** works until two backup keys act on that network, then you need a new one. Whoever finds it can freeze the account and do nothing else.
- **Every wallet needs its own three phrases.** With shared phrases one theft reaches all of them.
- **Networks can change their gas rules.** PQ0X is made for the ones that Ethereum plans, see below. Others could make payments more expensive or impossible.

## What was checked

All of this is the work of the author of the code, not of independent people. **There was no security audit yet.**

- **375 tests**, most of them with real signatures on local chains. They include every theft and loss in the tables above, replays on other networks and accounts, changed requests, re-entry, gas starvation, refused repayments, wrong checkers, the service fee with its limits and the token of its price, approvals beyond the balance and shorter than they should be, permissions without an amount, permits and signed transfers of tokens, a wasted first transaction of the creator and an interrupted installation. Some of them run at the prices of Monad and Polygon, where looking things up costs more.
- **Proofs.** [tests/deep](../tests/deep/README.md) proves 19 statements about the contract for all values at once, such as that no payment goes out without the daily key when all three backup keys are stolen, that a key that was replaced never comes back, and that a token never gets a yes. They are about the rules, with a stand-in for the signature checker, and they have limits of their own, which are written there. All of them were proved for the contract as it is.
- **Three million random steps next to a model of the account:** payments, new keys, freezes, messages, fees and thieves in any order, with every signature that was ever made in everybody's hands. After each step the contract and the model agreed. The model noticed 31 of 31 faults that were put into the contract to test it.
- **The signature checker with one bit turned around:** it refused all 62,848 variants of a good signature, and every bit of three keys and three digests.
- **The contract's checks were removed or changed one at a time.** The tests noticed 310 of 335 such variants. We looked at each of the other 25: in most of them a second check does the same job, some only cost or save gas, one matters only under Ethereum's coming gas rules, which were tested separately, and in the rest the case cannot occur. All of this was done with the contract as it is.
- **The signature checker** gives the right answer for all 56 signatures that NIST publishes for this scheme in the pure and the internal mode, 32 good and 24 bad ones. It also agrees with an independent program, noble-post-quantum 0.4.1, on 120 random signatures. A test writes down every input of SHA-256 that the contract makes, for good signatures and for bytes that are none, and compares the list with one that follows the text of the standard step by step. They are the same, and the contract writes into no memory that is not its own. We did this once for all 1,000 signatures of the whitepaper too. The signers in Python and in the pages make the same 10 keys and 28 signatures as NIST. `tests/nist.py` repeats the comparison with NIST's files. It is a comparison and no validation by NIST.
- **Several EVMs**: py-evm, Foundry's anvil under the Paris, Cancun and Osaka rules, and ethereumjs with Ethereum's coming gas rules.
- **The pages give the same results as the wallet program**: 360 random addresses and 360 random requests with their digests and every line of their review, the fee of random amounts, the gas account and its signatures, locked files. Wallets, backup files and half-signed requests went from one to the other and back.
- **The wallet page was used** in Chrome in front of local chains, with its own gas account and with a stand-in browser wallet: making, activating and restoring wallets, every case of [Loss and theft](guide/recovery.md) on devices that had never seen the wallet, every way to pay and receive, the service fee, the High level and key changes with a second device that was offline, freezing, a faulty checker, logins before and after activating, contracts, networks, several tabs, and things that go wrong: declined or lost transactions, rising prices, nodes that are silent, busy or belong elsewhere, other code in PQ0X's place, changed files and a browser without storage.
- **The pages** also work with the keyboard alone, as a file that is opened with a double click, and in WebKitGTK 2.52, which has the engine of Safari. An automatic check for accessibility found nothing in any view, on the desktop and on a phone's size, light and dark.
- **Its QR codes** were read by ZXing and OpenCV, and it read all 281 test pictures, tilted, blurred and with little contrast.
- **The source code** in `build/standard-input.json` compiles to exactly the code on chain.
- **The real networks, without sending anything.** On 22 December 2026 the contract itself ran in read-only calls on the nodes of all 11 networks and of Sepolia. The deployer installed it, with exactly the code of that day. A day later the parts that set the service fee were changed. The constructor is one of them, so installing takes a little more gas now, and the rest of the trial does not use them. An account opened, paid with real signatures, sent coins and paid the gas back. On eight networks it also sent the network's own USDC and wL1, on two only wL1 and on Sepolia only USDC, with the service fee once as a share and once as a fixed amount of 1,000,000 base units. That is 1 USDC but only a tiny part of 1 wL1, so the price of a whole wL1 was paid on local chains only. GenesisL1 has no fee, and there the token was the wrapped coin. An approval beyond the balance was refused, and so was a signed message for a token. Everything came out as on the local chains. The gas was the same too, or a little less, except where a network has other prices: on Monad a payment of coins takes about 31,000 gas more, on Polygon about 19,000, and Sepolia has the prices of Ethereum's next upgrade. [The numbers, and how to do it again](../tests/deep/README.md#the-real-networks). On the 11 networks of the wallet's lists of tokens, all 59 tokens answered the contract's questions within the 200,000 gas that they get. USDC on Monad was the dearest of them, with 35,022.
- **The installations.** On 24 December 2026 PQ0X was installed on the 11 networks and on Sepolia. The code on GenesisL1 is the one that follows from this source, and on the other networks the address says so by itself, because it is derived from the code that was installed. The first account that was opened on GenesisL1 has also paid. Both transactions were sent once more on a local chain with the same data, and took the same gas and left the same balance. [The paper](../paper/README.md) has the transactions.
- **The ten wL1 contracts that the first service fee names** were looked up on their networks on 23 December 2026. Each one is called Wrapped L1coin, wL1, with 18 decimals, and the bridge of GenesisL1 lists the same addresses.
- **Slither 0.11.6**, a static analyzer, found no defect. It points at `tx.origin`, which the contract uses in two places on purpose: the constructor [knows the creator by it](PROTOCOL.md#the-service-fee), because its caller is the deployer, and `simulate` refuses every real transaction with it.

**Not part of this:** a swap or a recovery with real money on a public network, any payment there but the one above, a real wallet extension, the pages on a real phone and with a real camera, and the real servers of Sourcify and gl1x.com. The page Stats and the way to old blocks ran on local and invented networks, whose nodes forget, refuse and answer wrongly as public ones do. The nodes for old blocks were chosen by [measurements that others publish](https://swiftnodes.io/public-rpc), and `python3 tests/deep/networks.py past` asks each of them. `python3 tests/deep/networks.py stats` asks every node the one question with which Stats reads many wallets.

All this does not replace an audit. The contract with its assembly, the signing code in Python and JavaScript, the pages, the encrypted files and the way a release is made need independent specialists.
