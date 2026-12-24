# For developers

How a PQ0X wallet looks from outside, how to check its signatures, and what the contract offers. The Solidity source and the addresses are on the page [Smart contracts](https://pq0x.com/contracts.html), and the design with its measurements is in the [whitepaper](../../paper/PQ0X-whitepaper.pdf).

## In short

- A PQ0X wallet is a **contract account**. It signs with SLH-DSA-SHA2-128s (FIPS 205), and the contract checks that with SHA-256, which every EVM network has.
- It supports **ERC-1271**, and **ERC-6492** before it is active. If your app checks signatures with viem, or with another library that knows ERC-1271, logins work without a change.
- **No token gets its signature.** So signed permits (EIP-2612) and signed transfers (EIP-3009) do not work. Ask for an approval of the exact amount.
- It **sends several calls in one transaction**, all or none.
- It receives ERC-721 and ERC-1155 items, and coins sent with `transfer()` and its 2,300 gas.

## The three contracts

| Contract | Where | What it is |
|---|---|---|
| **PQ0X** | the same address on every network | The code of all wallets, and the place that opens new ones. It has no administrator and cannot be changed. |
| **The signature checker** | the same address on every network | It checks SLH-DSA-SHA2-128s, for about 756,000 gas. PQ0X creates it in its constructor. |
| **A wallet** | the same address on every network that the owner uses | 51 bytes that pass every call with data on to PQ0X. A call without data stops at once, so a plain payment costs next to nothing. |

## Is this address a PQ0X wallet?

Compare its code. It is these 16 bytes, the address of PQ0X, and these 15 bytes:

```
36600557005b363d3d373d3d3d363d73 <PQ0X, 20 bytes> 5af43d82803e903d91603157fd5bf3
```

A wallet that is not active yet has no code. Its address can still receive coins.

## Check a signature

`isValidSignature(bytes32 hash, bytes signature)` answers `0x1626ba7e` if the owner has signed the hash, and `0xffffffff` if not. A check takes about 810,000 gas, or 1.6 million with the level High, and the signature itself is long. So check off chain where you can.

With [viem](https://viem.sh), which also knows wallets that are not active yet:

```js
const good = await publicClient.verifyMessage({address, message, signature});
```

With [ethers](https://docs.ethers.org), for a wallet that is active:

```js
const abi = ["function isValidSignature(bytes32, bytes) view returns (bytes4)"];
const wallet = new ethers.Contract(address, abi, provider);
const answer = await wallet.isValidSignature(ethers.hashMessage(message), signature);
const good = answer === "0x1626ba7e";
```

In Solidity, with [OpenZeppelin](https://docs.openzeppelin.com/contracts), also for a wallet that is active:

```solidity
bool good = SignatureChecker.isValidSignatureNow(wallet, hash, signature);
```

Three things to know:

- **The signature has an end and may name a caller.** It is `abi.encode(uint64 deadline, address caller, auth)`. A website gets one that any caller may use. For an order, a contract can be named as the only caller.
- **A token gets no yes.** If the contract that asks answers `decimals()` with more than 0, the answer is `0xffffffff`, whatever was signed. So a signed permit cannot move tokens.
- **Before the wallet is active**, the signature comes wrapped as ERC-6492 describes: `abi.encode(PQ0X, call of activate, signature)`, followed by 32 bytes `6492…6492`.

## Payment requests

The QR code and the link under **Receive**, **Request** hold an address in the form of [EIP-681](https://eips.ethereum.org/EIPS/eip-681), always with the network:

```
ethereum:0xWALLET@8453?value=1000000000000000000
ethereum:0xTOKEN@8453/transfer?address=0xWALLET&uint256=5000000
https://pq0x.com/#pay=<one of the two, encoded with encodeURIComponent>
```

The wallet fills its form in from them. Nothing is sent without a review. A request that asks for more than a payment is refused.

## Read a wallet

`status()` on the wallet gives everything in one call:

| Field | Type | Meaning |
|---|---|---|
| `guarded_` | bool | The security level is High. |
| `frozen_` | bool | The wallet is frozen. |
| `epoch_` | uint64 | 1 for a new wallet. It moves with every change of keys. |
| `nonce_` | uint64 | Moves with every payment, and starts again after a change of keys. |
| `backupNonce_` | uint64 | Moves when two backup keys act. |
| `daily_` | bytes32 | The daily key of this network. |
| `backupSet_` | bytes32 | `keccak256(abi.encode(backups))` of the three backup keys. |
| `checker_` | address | Another signature checker, or 0 for the built-in one. |

`serviceFee()` on PQ0X gives the fee that is in force, the one that was announced last, and when that one starts. Each is `(address to, uint16 rate, address token, uint96 price)`. The rate is in hundredths of a percent, so 10 means 0.1%.

## Send a payment for somebody

The owner can sign a payment that you send. You pay the gas and get it back from the wallet, up to what the owner has signed.

1. The owner opens **Send**, then **Options**, and enters your address under **Somebody else sends it**. That gives a JSON file. With the level High a backup key signs it too.
2. You use the file from the address that it names. In the wallet page, restore the owner's **Public wallet file**, then press **More**, **Offline signing**, **Use a signed file**.

A program can do the second step by itself. The file holds the arguments of `execute(calls, terms, auth)`:

```solidity
struct Call  { address target; uint256 value; bytes data; uint64 minGas; }
struct Terms {
  uint64 deadline; address submitter; uint128 maxGasPrice; uint128 maxRefund;
  uint16 feeRate; address feeToken; uint96 feePrice;
}
struct Auth  { bytes signature; uint8 k; bytes32[3] backups; bytes backupSignature; }
```

```js
const r = JSON.parse(file), signature = r["daily signature"];
let auth = {signature, k: 0, backups: Array(3).fill(ethers.ZeroHash), backupSignature: "0x"};
if (r.guarded) {                       // the level High: one backup key has signed too
  const k = r.backups.findIndex(b => r.signatures[b]);
  auth = {signature, k, backups: r.backups, backupSignature: r.signatures[r.backups[k]]};
}
const wallet = new ethers.Contract(r.account, abi, signer);
await wallet.execute(r.calls, {deadline: r.deadline, ...r.terms}, auth);
```

- Either every call succeeds, or the whole transaction reverts and the signature stays good until its deadline.
- Each call gets at least its `minGas`. With too little gas everything reverts, so a payment cannot be used up without doing its work.
- You get back `(21,000 + calldata + gas used) × min(gas price, maxGasPrice)`, at most `maxRefund`. About 20,000 gas are not in it.
- `submitter` 0 means that anybody may send it. Then nothing is paid back.

`simulate(calls)` tells before the signature what calls would do and how much gas each one uses. It always reverts, with `Simulated(bool[] ok, uint256[] gasUsed)`. Ask it with `eth_call` from the zero address, because it refuses every real sender.

## Functions

The [ABI](https://pq0x.com/contracts/PQ0X.abi.json) has every type. Call `activate`, `setServiceFee`, `setFeeReceiver`, `serviceFee`, `predict` and `accountRoot` on PQ0X, and the others on a wallet.

| Function | Needs | What it does |
|---|---|---|
| `activate(g, backups, path, deadline, pair, root)` | nothing on a network that the address lists, two backup keys on others | Opens a wallet. |
| `execute(calls, terms, auth)` | the daily key, and a backup key with the level High | Runs the calls, all or none, takes the service fee, and may pay the sender back. |
| `freeze(backups, k, deadline, signature)` | one backup key | Pauses payments and signatures. |
| `reset(keys, backups, pair, proofs)` | two backup keys, and a signature of every new key | Sets the daily key, the backup keys, the level and the checker, and starts a frozen wallet again. |
| `isValidSignature(hash, signature)` | | ERC-1271. |
| `simulate(calls)` | `eth_call` | Tries calls out. |
| `setServiceFee(rate, token, price)` | the address that gets the fee | Announces the next service fee within the limits. It starts 24 hours later. Refused on GenesisL1. |
| `setFeeReceiver(to)` | the same | Names who gets the fee from now on, and alone can change it. Refused on GenesisL1. |
| `status()`, `serviceFee()` | | Reading, see above. |
| `predict(root)`, `accountRoot(…)` | | The address of a wallet, and the root that it is made from. |
| `operationHash`, `messageHash`, `freezeHash`, `resetHash`, `openHash` | | The digests that are signed. |
| `supportsInterface(id)` | | ERC-165, for ERC-1271 and for receiving ERC-721 and ERC-1155 items. |
| `onERC721Received`, `onERC1155Received`, `onERC1155BatchReceived` | | Say yes when an item arrives. |
| `initialize`, `checkMessage` | | Only for the contract itself. |

The constants: `VERSION`, `SELF`, `DEPLOYER`, `DEPLOYER_HASH`, `CHECKER`, `MAX_FEE_RATE` (50, which is 0.5%), `MAX_FEE_UNITS` (10) and `FEE_NOTICE` (86,400 seconds).

## Events

| Event | When |
|---|---|
| `Activated(account, root, daily, backups, guarded)` | a wallet was opened. PQ0X logs it |
| `Executed(digest, sequence, sender, refund)` | a payment went through |
| `KeysChanged(epoch, daily, backups, guarded, checker)` | new keys are set |
| `AccountFrozen(backup)` | a wallet was frozen, with the number of the backup key |
| `FeeChanged(rate, token, price, start)` | a service fee was announced. PQ0X logs it, the first one when it is installed |
| `FeeReceiverChanged(from, to)` | somebody else gets the service fee from now on. PQ0X logs it |

Coins that a wallet receives leave no event, like at every ordinary account.

## Errors

| Error | What it means |
|---|---|
| `InvalidSignature` | A signature is not good for this wallet, network or request. |
| `InvalidKey` | A key is not one of the wallet's, is there twice, or was replaced before and cannot come back. |
| `InvalidTerms` | The request has expired, its fee is too low, or its terms do not fit. |
| `InvalidProof` | The path to the root is wrong for this network, or a new key did not sign. |
| `InvalidAccount` | The wallet is not open here, or the data does not belong to it. |
| `InvalidBootstrap` | PQ0X was not created by its deployer. |
| `CallFailed(index)` | This call failed, so nothing happened. |
| `ApprovalTooLarge(index)` | This call would approve more than the wallet holds, or give a permission without an amount. |
| `InsufficientGas` | The transaction needs a higher gas limit. |
| `Frozen` | The wallet is frozen. |
| `Busy` | A payment is running already. |
| `RefundFailed` | The sender could not be paid back. |
| `NotFeeReceiver` | Only the address that gets the service fee can change it or pass it on, and nobody on GenesisL1. |
| `Simulated(ok, gasUsed)` | The answer of `simulate`. |

## What your app should not expect

- **No unlimited approval.** An approval of more than the wallet holds reverts with `ApprovalTooLarge`. Ask for the exact amount, best in the same batch as the call that uses it.
- **No `tx.origin`** of the wallet. The transaction comes from its gas account or from somebody else.
- **No WalletConnect and no injected provider.** The user pastes the text to sign and gives you the signature back.
- **A signature of 7,856 bytes.** With everything around it, it is about 8,200 bytes, with the level High 16,100, and before the wallet is active some 1,200 more. Leave room for it in databases, forms and URLs.

## Run and check it yourself

The wallet is one HTML file with its JavaScript inside, the way it was written. Save it with **More**, **Run locally**, and read it in any editor. [Smart contracts](https://pq0x.com/contracts.html) has the Solidity source and says how to compile exactly the code that is on chain. All of it is free for noncommercial use, under the PolyForm Noncommercial License 1.0.0.
