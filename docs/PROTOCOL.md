# PQ0X 0.15 protocol

This page is for people who read the contract, write another client or review the design. If you want to use PQ0X in an app, begin with [For developers](guide/developers.md). `tag(X)` means `keccak256("PQ0X/0.15/X")`. All hashes are keccak256 over standard ABI encoding.

## Addresses

One account, the creator, decides where everything is.

1. **Deployer**: `keccak256(0xd6 0x94 creator 0x80)`, the last 20 bytes. This is the ordinary address of the first contract that an account creates. The deployer is 69 bytes of public code that run CREATE2 for anyone.
2. **PQ0X**: `keccak256(0xff deployer 0 keccak256(creation code))`, the last 20 bytes. There are no constructor arguments. The constructor refuses any caller that does not have the deployer's code (`0x2fa86add0aed31f33a762c9d88e807c475bd51d0f52bd0955754b2608f7e4989`).
3. **Signature checker**: `keccak256(0xd6 0x94 PQ0X 0x01)`, the last 20 bytes. PQ0X creates it in its constructor, so its code is part of PQ0X's creation code and of its address.

Who sends the transactions after the first one does not matter for the addresses. It matters for [the first service fee](#the-service-fee), which comes along only if the creator installs PQ0X. `links` in `build/PQ0X.json` says at which bytes of the installed code the addresses of PQ0X, the deployer and the checker stand. `pq0x/installation.py` fills them in, and so do the pages.

An account address commits to three backup keys and to a list of chains with the state that the account starts with on each.

1. Leaf of a chain: `keccak256(tag(LEAF), chainId, (daily, guarded))`.
2. Tree: 256 levels, one per bit of the chain id, lowest bit first. An empty subtree is 0, every other node is `keccak256(left, right)`.
3. Root: `keccak256(tag(ROOT), tree, backups)`.
4. Address: CREATE2 from PQ0X, salt = root, with the `PQ0XAccount` creation code and `(PQ0X, its code hash, root)`.

To open a listed chain, anyone submits the leaf's path. Nothing is signed, because the address already fixes the result. To open a chain that is not listed, the path proves that the chain has no leaf, and two backup keys sign the starting state. A listed chain cannot be opened any other way.

The account itself is 51 bytes of code that forward every call with data to PQ0X: `36600557005b363d3d373d3d3d363d73` + PQ0X + `5af43d82803e903d91603157fd5bf3`. A call without data stops at once, so a payment with only 2,300 gas arrives.

**Nobody but the owner can move what is in an account.** PQ0X has no administrator and no upgrade function. It never runs code of others in its own place: it has no DELEGATECALL, CALLCODE or SELFDESTRUCT in it. Everything that leaves an account needs the daily key, and the only thing that anybody else can add to a payment is the [service fee](#the-service-fee), which its owner signs too.

## Keys

Every key is an SLH-DSA-SHA2-128s key of 32 bytes. Signatures are the pure mode of [FIPS 205](https://csrc.nist.gov/pubs/fips/205/final) with an empty context, over the 32-byte digest. They have 7,856 bytes.

| Key | What it can do alone |
|---|---|
| Daily key, one per chain | spend and sign messages |
| Daily key of a guarded account, which the programs call security level High | nothing. Every action also needs one backup key |
| One of the three backup keys | freeze the account on a chain |
| Two of the three backup keys | replace any key, change the guarded mode, unfreeze, replace the checker, open a chain |

## What is signed

Every digest starts with the purpose, the chain id and the account, so a signature fits one purpose on one chain for one account.

| Purpose | Signed by | Fields after `tag, chainId, account` |
|---|---|---|
| OPEN | two backup keys | (daily, guarded), deadline |
| SPEND | daily key | epoch, nonce, hash of the calls, terms |
| MESSAGE | daily key | epoch, message hash, caller, deadline |
| FREEZE | one backup key | backupNonce, deadline |
| RESET | two backup keys | backupNonce, (daily, backups, guarded, checker, deadline) |

In a guarded account one backup key signs the same digest as the daily key. A key that is about to become part of the account signs `keccak256(tag(ACCEPT), digest)`, so a mistyped key is never installed.

`epoch` moves with every change of keys. It ends all open signatures of the daily key. `nonce` moves with every payment. `backupNonce` moves only when two backup keys act. A thief who has the daily key or one backup key cannot move it, so he cannot spoil a request that two backup keys have signed.

## Functions

| Function | Needs | Effect |
|---|---|---|
| `activate` | nothing, or two backup keys on an unlisted chain | opens the account |
| `execute` | daily key | runs a batch of calls, all or none, and may repay the sender |
| `freeze` | one backup key | pauses payments and messages. What token contracts have written down about the account stays |
| `reset` | two backup keys, every new key | sets the daily key, backup keys, guarded mode and checker, and unfreezes |
| `setServiceFee` | whoever gets the service fee | announces the next [service fee](#the-service-fee) within the limits, for all payments on this chain. It starts 24 hours later |
| `setFeeReceiver` | the same, or the creator as long as nobody gets the fee | names who gets the fee, and may change it, from now on |
| `isValidSignature` | | [ERC-1271](https://eips.ethereum.org/EIPS/eip-1271), for any caller but a token |
| `status`, `serviceFee`, `predict`, `accountRoot`, `*Hash` | | reading |
| `simulate` | `eth_call` only | reports what calls would do and how much gas each one uses |

A key that was replaced can never return. The daily key cannot become a backup key or the other way round.

**The checker.** `reset` can point the account to another contract with the [ERC-7913](https://eips.ethereum.org/EIPS/eip-7913) function `verify(bytes key, bytes32 hash, bytes signature)`. This is the way out if a fault is found in the built-in one, and the way to another signature scheme in the future. Then all four keys have to sign and to pass the new checker. The wallet program would have to learn another scheme first. A public key that does not fit into 32 bytes is represented by `keccak256(abi.encode(keccak256("PQ0X/0.15/KEY"), keccak256(name of the scheme), public key))`, and the signature argument is the public key followed by the signature. The checker compares the hash before it checks the signature. With long signatures the move can be too large for one transaction. Then the new checker accepts both kinds of keys until a certain day, the account moves to it with its old keys, and replaces them one at a time. The old checker has to accept the two backup signatures for this last time. If it ever stopped accepting good signatures, for example because a network changed its rules, nothing could move the account away from it. A move counts for one chain. Where the account is not open yet, its address still names the first keys and the built-in checker, so those chains have to be opened and moved too, before the old scheme falls.

## Spending

`execute(calls, terms, auth)` takes calls of the form `(target, value, data, minGas)`, terms `(deadline, submitter, maxGasPrice, maxRefund, feeRate, feeToken, feePrice)`, and `auth = (signature, k, backups, backupSignature)`. The last three fields are for guarded accounts and must be empty in others.

- Either every call succeeds, or everything reverts and the signature can be used again until its deadline.
- Every call is offered all the gas that is left. With less than `minGas` for it everything reverts. So nobody can send the transaction with too little gas for a contract that hides a failure further down and still use the signature up. `minGas` is at least 2,300. The data of the call is in memory before its gas is counted, so large data takes nothing off it.
- A call that carries data must return something if its target has no code. Data sent to an empty address would otherwise seem to succeed. Native precompiles have no code but do answer.
- `transfer`, `transferFrom` and `approve` must return true or nothing.
- **An approval covers at most what the account holds of the token when it is given**, counted after the calls before it in the same batch. `approve`, `approveAndCall` in both forms, and `increaseAllowance` and `increaseApproval`, which add to what the spender may take already, are checked. A larger one reverts with `ApprovalTooLarge(index)`, also in `simulate`, and so does one with fewer than 68 bytes of data, because an old token would read the missing bytes as zeros, and one at a token that does not say its balance, or for the two that add, what it has allowed already. An approval of nothing always works. **A permission that names no amount never works at a token**, because it covers everything, now and later: `approve(address)`, which DAI's older sister SAI and other tokens made with DappHub's library have, `authorizeOperator(address)` of ERC-777, `setOperator(address,bool)` of ERC-7540, and `setApprovalForAll(address,bool)`. Taking one of the last two back works. Only a contract that answers `decimals()` with more than 0 counts as a token, so permissions for NFTs are not checked, and neither are those of a token that names no decimals. There is no unlimited approval, but a token can have functions of its own that give a permission, and the contract cannot know all of them. [The programs have words for the common ones](SECURITY.md#things-to-know). What is left of one stays in the token until it is used up or taken back, so it can also take tokens that arrive later, up to its amount.
- The account cannot call itself.
- A submitter can be named. If the account repays gas, it must be. The repayment is `(21,000 + calldata gas + gas used) × min(transaction gas price, maxGasPrice)`, at most `maxRefund`. [About 20,000 gas are not in it](#the-gas-account). Padded calldata is refused.
- `feeRate` and `feePrice` are the highest service fee that the owner accepts.

`simulate` exists because a normal gas estimate stops at the first amount that does not revert. For a contract that tolerates failures further down, that amount is too small to do the work.

## The service fee

It is in force from the installation on: 0.1%, or 1 wL1 for a whole payment. Whoever gets it can change it. The contract sets the limits, and nobody can change them:

| | Limit |
|---|---|
| Share | 0.5% of the coins that the calls send, and of the tokens if a call is `transfer(address,uint256)` on a token (`MAX_FEE_RATE`, 50 hundredths of a percent) |
| Price | 10 whole units of a token that the fee names, for a whole payment (`MAX_FEE_UNITS`). The token has to answer `decimals()` with 1 to 18. Only if the fee has a price, and only if the owner of the account chooses it instead of the share |
| Notice | a change of the fee starts 24 hours after it was announced (`FEE_NOTICE`), also a change of the token. Another receiver gets it at once |
| GenesisL1 | nothing. On chain 29 the constructor sets no fee, `setServiceFee` and `setFeeReceiver` refuse everybody, and `execute` does not look for a fee |

- **The first fee.** The constructor sets it, if `tx.origin` is the creator, the account whose first contract is the deployer: `FIRST_RATE`, 0.1%, or `FIRST_PRICE`, 1 whole unit of the wL1 that the GenesisL1 bridge has on this chain, and the creator gets it. The addresses of wL1 stand in the source, in the part that runs only once. Where there is none, or where it does not answer `decimals()` with 18, the share stands alone. The constructor needs `tx.origin` because its caller is the deployer, which anybody can use. Besides that only `simulate` looks at it, to refuse every real transaction.
- **If somebody else installs PQ0X,** there is no fee, and nobody gets one. Only the creator can change that, with `setFeeReceiver`. Whom it names then announces the first fee.
- **Who.** Whoever gets the fee: `to` in both fees that `serviceFee()` gives, which is always the same address. Only that one can call `setServiceFee` and `setFeeReceiver`.
- **Another receiver** gets the fee with the next payment. The fee in force stays as it is, and so does one that is announced, with its day. The one before has no say from then on, and nobody can undo that. For whoever pays nothing changes: the owner of an account signs the highest fee, and not who gets it.
- **There is always somebody.** Once there is a receiver, the right never falls back to the creator, because `to` cannot be zero. PQ0X itself, its deployer, its checker and the tokens of the prices are refused too, because they could never use what they get. The contract knows nothing else about `to`. An address that nobody controls would keep the fee as it is for good.
- **A PQ0X account can be the one,** also before it is open there. Then a change of the fee or of its receiver is an ordinary payment of it, with one call to PQ0X that sends nothing, and takes the same keys: with the level High also a backup key.
- **The fee** is `(to, rate, token, price)`. A price names its token, and a token comes only with a price. `serviceFee()` gives the fee now, the one announced last, and when that one starts. `FeeChanged` logs the first fee and every announcement, and `FeeReceiverChanged` every receiver.
- **What a payment accepts.** The owner signs `feeRate`, or `feeToken` and `feePrice`. If the fee of the moment is higher, or its price is in another token than the one signed, the payment reverts. So nobody pays in a token that it did not see. The programs sign the higher one of today's fee and an announced one that starts before the deadline, and offer no price for a payment that would expire after its token changes. They give a payment 24 hours at most, so a change can never stop or surprise a payment that is already signed.
- **The lower maximum.** The wallet page takes the price where the share could come to more: when everything that the share would take is of the price's own token, and the most that the share can take before the payment ends is more than the price. While a higher share is announced, that is the higher one, even if the share of now would be less. Otherwise it takes the share, unless somebody chooses the price. It asks nobody what a coin or a token is worth. The review shows what is paid before anything is signed, and for a share during an announced rise both what it takes now and the most.
- **What it takes.** The fee comes on top of what is sent, rounded down for each call. Messages, opening, freezing, new keys, permissions, NFTs and calls of other functions cost nothing. If the owner chooses the price, the account pays it once, before the first call, and no share. It pays out of its own balance of that token, on the network of the payment. With too little of it the whole payment fails, so the wallet says so before anybody signs.
- **It cannot stop a payment.** A share that cannot be delivered is left out, for example because the receiver refuses it or a token blocks him. The coins for it are sent with 30,000 gas, and a share of tokens with 1,000,000 at most, because some tokens call the one who receives them. So a receiver that uses up all the gas makes a payment dearer by that much, and does not stop it. Whoever submits the payment cannot leave the share out by giving too little gas: then the payment fails too. Coins leave no log. So the wallet page compares the wallet's balance before and after the block to see whether a share of coins arrived, and says so where it cannot tell. The price has to arrive, so a payment that cannot pay it reverts, and the owner signs again with the share.
- **Tokens** are contracts that answer `decimals()` with more than 0, within 200,000 gas. Some old NFT contracts have `transfer(address,uint256)` too, and there the number is an item.
- **Which token.** The first price is in wL1. For another one whoever gets the fee names any token. `page/networks.json` lists wL1 as the GenesisL1 bridge does and USDC as Circle does, and the pages offer them. Any other token works on one network at a time.

## Fixed amounts of gas

A few amounts are fixed in the contract. They have to fit on every network, and networks do not agree on what things cost. We asked the nodes of all 12 networks on 22 December 2026, [in read-only calls](../tests/deep/README.md#the-real-networks). On [Monad](https://docs.monad.xyz/developer-essentials/opcode-pricing) the first look at an account costs 10,100 gas and the first look at a page of storage 8,100, against 2,600 and 2,100 for a place in storage on Ethereum. On Polygon a place costs 5,460. Sepolia already has the prices that Ethereum is going to have. The other nine have those of today's Ethereum.

| | Gas | Why that much |
|---|---:|---|
| A question to a token: `decimals()`, `balanceOf`, `allowance` | 200,000 each | USDC stands behind a proxy, and naming its decimals takes 9,543 gas at Ethereum's prices and 35,022 on Monad. A token that needs more than 200,000 is taken for something that is no token: no share, no limit on approvals, and an answer to signed permits. So the amount leaves plenty of room |
| A share of coins | 30,000 | enough for an ordinary account, a PQ0X account, and a Safe, also on Monad |
| A share of tokens | 1,000,000 at most | far more than a transfer takes, and an end to what a receiver can waste |
| Kept back for each call, on top of its `minGas` | 45,000 | the call itself: at Monad's prices up to 44,100 with coins for an address that nobody has used, 29,200 for an account with code of its own by EIP-7702, 19,100 for a contract. With the prices that Ethereum is going to have, coins for an address that nobody has used cost about 198,000. Then a payment with too little gas fails as a whole, because the call itself does |

**Too little gas from a submitter hides nothing.** A question that runs out of gas had less than its 200,000, and leaves about a 64th of that for each contract that it went through: at most 3,175 gas after one, and 6,300 after a proxy with a contract behind it. The call that follows needs more than 47,000, so the whole payment fails. A share of tokens leaves at most 15,900 for each contract, and the call that follows is a transfer of the same token, which needs about as much as the share did.

## Costs in gas

| | Gas |
|---|---:|
| Reserve a network, once | 68,000 |
| Install PQ0X, once | 4,572,000 |
| Activate a wallet, once per network | 212,000 |
| Send coins | 944,000 |
| the same, and the wallet pays the gas back | 989,000 |
| Send a token | 952,000 |
| the same, and the wallet pays the gas back | 998,000 |
| Send coins with the security level High | 1,833,000 |
| the same, and the wallet pays the gas back | 1,912,000 |
| Freeze | 927,000 |
| Start again with the same keys | 1,824,000 |
| Set a new daily key | 2,738,000 |
| Activate on a network that the address does not list | 1,990,000 |
| Move to another signature checker, in an emergency | 5,402,000 |
| Name who gets the service fee, by the creator | 56,000 |
| Announce another fee, by the creator | 102,000 |
| Announce another fee, by the PQ0X account that gets it | 1,005,000 |
| the same with the security level High | 1,894,000 |
| Pass the fee on, by the PQ0X account that gets it | 960,000 |
| the same with the security level High | 1,849,000 |

These are averages, and `tests/gas.py` measures them again. The check takes more steps for one signature than for another, 1,870 on average, and each step is one use of SHA-256. Of 1,000 signatures the cheapest took 701,845 gas for its check and the dearest 845,631, against 756,006 on average, and 69 were more than 5% away from that. So allow for more than these figures, 10% for a payment with one signature. A service fee adds about 20,000 gas, or 18,000 if it is paid as the price. New gas rules make installing about seven times as expensive. [Ethereum plans them for 26 January 2027](https://ethereum.org/roadmap/glamsterdam/).

## Messages

`isValidSignature(hash, signature)` expects `abi.encode(uint64 deadline, address caller, auth)`. `caller` is the only contract that may use the signature. Zero means any, which website logins need.

**A token never gets a yes.** If the contract that asks answers `decimals()` with more than 0, the answer is `0xffffffff`, whatever was signed. A signed permit (EIP-2612), or a signed transfer (EIP-3009) that USDC accepts from contracts since its version 2.2, could otherwise let somebody take the account's tokens with a signed message alone, outside the rules for payments and beyond the limit on approvals. The account approves a token itself, inside a payment. Websites check a login from an address without code or from a contract of their own, and that works as before.

Before the account is open on a listed chain, the wallet wraps the signature as [ERC-6492](https://eips.ethereum.org/EIPS/eip-6492) describes: `abi.encode(PQ0X, activate call, signature)` followed by 32 bytes `6492…6492`.

## Rebuilding the wallet file

When the wallet program or the wallet page opens an account, the transaction carries `"PQ0X 0.15 chains\0"` and `abi.encode((chainId, daily, guarded)[], creator)` after the arguments. The contract ignores both. With them and the backup public keys from the same transaction anyone can compute the address and all paths again. `KeysChanged` events show later keys. No secret is ever on chain.

The contract does not ask for this list, so an account that another program opened may not have it. Then the wallet file can be rebuilt only if the address lists a single chain. So the transaction is the second way back. The first one is a copy of the wallet file.

## Secrets on the user's side

- A backup phrase is 32 random bytes written as 24 words with the [BIP-39](https://github.com/bitcoin/bips/blob/master/bip-0039.mediawiki) list and checksum. It is not a Bitcoin or Ethereum seed. The key pair comes from `SHAKE256("PQ0X/0.15/BACKUP" 00 entropy)`, 48 bytes: SK.seed, SK.prf, PK.seed.
- A daily key file holds 32 random bytes. The key of a chain comes from `SHAKE256("PQ0X/0.15/DAILY" 00 seed chainId)` with 32 bytes for the chain id.
- **The gas account** of the wallet page is an ordinary secp256k1 account. Its key is the first 32 bytes of `SHAKE256("PQ0X/0.15/GAS" 00 seed n)`, where n is one byte, 0, or the next one in the case that never happens, that this is no valid key.
- Files are encrypted with a 64-byte scrypt output (N = 2^17, r = 8, p = 1, 32-byte salt) that is used once: one half is combined with the secret by XOR, the other half is an HMAC-SHA-256 key. So the passphrase decides how strong the encryption is. Before that, the passphrase is brought into one form (Unicode NFKC, no spaces at its ends), so it is the same on every keyboard and in both programs.
- The wallet file names the creator, because the address follows from it. It is public.
- A backup file of the wallet page is a wallet file with three more fields. `"daily keys": {"1": …}` has the encrypted keys. Each entry is what the wallet program keeps as `NAME.daily-1.json`. `live` says for each network which of these keys belongs to it (`file`), its public key once it was changed (`daily`), the backup keys there, and the transaction that activated the account (`tx`), as far as the device knows that. `assets` says for each network which tokens and NFTs were in the wallet's list, as `{kind, address, id}`, and nothing else about them: when the wallet comes back, the network says what they are called and how many decimals they have, so nobody can give a token another name by changing a file. The list has no limit but the size of the file, 20 MB. The page counts the entries that it cannot read and says so. An entry that the network does not know stays on a list of its own, and goes into the next backup file again.
- The paying account of the wallet program and the creator's account are ordinary secp256k1 keys of their own, locked in the same way. `kind` says what is inside.
- A request is a JSON file that holds every signed field. A payment or a message leaves the online computer without the signature of the daily key, which is added when the file comes back, so nobody can use a file that gets lost on the way. Only a payment that names somebody else as its sender is signed at once, after a person has seen it. The machine that signs computes the digest itself and shows what the same fields mean. A reset also carries the creator, the keys and the chains that the address was made with. The address proves them, so a foreign backup key cannot pass for one of the owner's. See `pq0x/account.py` and `page/shared/account.js`.

## The gas account

Only an ordinary account can send a transaction on an EVM network, and a contract wallet has no such account. So the wallet page gives every wallet one of its own. Nothing depends on it but the gas:

- **It needs no passphrase and no backup of its own.** Its key comes out of the same seed as the daily key. That goes one way only. Whoever breaks the gas account's key, for example with a quantum computer, gets the coins in it and learns nothing about the seed.
- **The wallet pays it back** through `submitter`, `maxGasPrice` and `maxRefund`, which the daily key signs with every payment. A payment also fills it up when it runs low: one more call sends the difference to it.
- **It bears a little of every payment itself.** The contract counts from its first line to the moment when it pays back. It cannot see the way through the account's short code to that line, and not the repayment itself. These are about 20,000 gas of a payment, and 22,000 with the level High (`tests/test_spend.py` measures it), some 13,000 more on Monad and 3,000 more on Polygon, where looking things up costs more, and on rollups all that the network takes for data. So the gas account gets a little less back than it has paid, and needs new coins now and then. If it runs low, the page adds them to a payment by itself.
- **It has no rights.** The contract lets anybody submit a signed request. A browser wallet can take its place at any time.
- Every daily key has its own one, on all networks the same. `pq0x payer --of WALLET` shows them without the page, and `--empty-to` sends what is left to another address.
