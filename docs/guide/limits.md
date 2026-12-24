# Limits and risks

> **PQ0X is experimental scientific software, subject to security audit.** It was made with the best intentions, and it can still have bugs and security flaws, even after audits. It comes as is, without warranty of any kind. You use it at your own risk, so use test amounts only.

## What was checked, and what was not

**Nobody outside Decentralized Science Labs LLC has reviewed this version yet.** The audit is still to come. What the company itself has done:

- More than 350 tests, most of them with real signatures on local networks. They play through every theft and every loss in this documentation.
- Computer proofs of 19 statements about the contract, such as: no payment goes out without the daily key, and a key that was replaced never comes back.
- Three million random steps next to a second description of the contract. The two always agreed.
- Read-only trials of the contract on the nodes of all 12 networks, at their own prices and with their own tokens. Since that day only the parts of the contract that set the service fee have changed.
- PQ0X has been installed on the 12 networks since 24 December 2026. The first real payment, on GenesisL1, was repeated on a local network with the same data. It took the same gas and left the same balance.
- The signature checker gives the right answer for all 56 signatures that NIST publishes for this algorithm. That is a comparison, and no certificate from NIST.

Tests find faults. They cannot show that none is left. [The whitepaper](../../paper/PQ0X-whitepaper.pdf) says how each of these was done, and what it does not cover.

## What can go wrong

| What | What follows | What helps |
|---|---|---|
| The contract has a fault | Nobody can repair a contract that is on the chain. What is in the wallet could be stuck or stolen. | Small amounts, until independent people have looked at it |
| Somebody changes the page that you use | It can read what you type, and sign something else than it shows. | [Your own copy](keys.md#keep-the-page-safe), compared with its SHA-256 |
| Your device has malware | It can pay with the daily key once you unlock it. | The level **High**, with the words typed on a device that is offline |
| You lose two sheets | The daily key can never be replaced again. | Three places for three sheets, and [one rehearsal](recovery.md#try-it-before-you-need-it) |
| Somebody reads two sheets | He can take the wallet over, on every network. | Three places that nobody else knows |
| The gas account is empty | The wallet cannot pay before some of the network's coin arrives there. | A little of the coin outside the wallet |
| A network changes what gas costs | Payments get dearer, or stop working. | Look at the news of your networks before big changes. PQ0X was tested with the prices that Ethereum plans for 2027 |
| A network stops or is attacked | The wallet can do no more than the network. | Not everything on one network |

## What PQ0X does not do

- **No WalletConnect** and no connection to an app in the browser. A website gets a signature that you paste, and has to support contract wallets.
- **No unlimited approvals, and no signed permits for tokens.** An app that insists on one of them does not work with PQ0X.
- **No complete list of your permissions.** The wallet looks up one address at a time.
- **No complete books.** Activity shows what this device did, and the tokens and NFTs in the blocks that you have loaded. Coins that arrive leave no trace that it could find.
- **Not every NFT collection.** Some let only ordinary accounts hold or move their items. Do not receive those.
- **Not every exchange.** Swap asks [the ones in the list](networks.md#swaps), and nothing else.
- **No help desk for keys.** Nobody can look a passphrase up, reset a key, or take a payment back.

## What it cannot protect

- **The network.** The validators of every network sign with ordinary keys today. A quantum computer that can forge those breaks the network, and with it every wallet on it.
- **Tokens, bridges and exchanges.** Many have administrators with ordinary keys, who can freeze or make tokens.
- **What an app may already take.** An approval that you gave stays in the token until it is used up or taken back, also while the wallet is frozen.
- **You, from a payment that you confirm.** Compare the address in the review, all of it.

## Before you sign something unusual

- **An approval** lets an app take tokens at any time later. Give it exactly what it needs. What is left of it also reaches tokens that arrive later.
- **Some contracts have permissions of their own**, such as `allow` at Compound, `setAuthorization` at Morpho, `approveDelegation` at Aave, and those inside Permit2. PQ0X cannot limit them. The review says in words what these do.
- **A call that the review has no words for** shows its number and its bytes. If you do not know what it does, do not sign it.
- **A number without its text**, also called a hash, can be anything.

## Rules

[The terms of service](../../TERMS.md) say what applies between you and Decentralized Science Labs LLC, and [the privacy policy](../../PRIVACY.md) what the wallet stores and whom it asks. PQ0X does not track you.

The source code is public. Anyone can read, check and run it, free for noncommercial use.
