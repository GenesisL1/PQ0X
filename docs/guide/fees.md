# Fees

A payment costs two things, and the review shows both before you sign: the **network fee**, and the **service fee** of PQ0X.

## The network fee

Every network charges for the work that a transaction makes. That is counted in gas. PQ0X lets the network check a post quantum signature, so a payment takes about a million units of it, while an ordinary wallet takes 21,000 to 65,000. On many networks that is a few cents or less. On Ethereum it can be a dollar or several, depending on the day.

| What | Gas on average |
|---|---:|
| Activate a wallet, once per network | 212,000 |
| Send coins | 989,000 |
| Send a token | 998,000 |
| Send coins with the security level High | 1,912,000 |
| Freeze | 927,000 |
| Start again with the same keys | 1,824,000 |
| Set a new daily key, or replace a backup key | 2,738,000 |
| Activate on a network that you did not tick | 1,990,000 |

These are averages, and one signature costs more than another: most payments stay within 5% of the figure, and a few take up to 10% more. A swap costs more than a payment, depending on the exchange. **Several payments in one batch are cheaper than one by one**, because the network checks one signature for all of them.

On Base, Arbitrum One, OP Mainnet and Robinhood Chain a small fee for data comes on top, and some of them also take one for their operator. The review shows both where the network tells them.

**More**, then **Fees**, works the whole network fee out for every network, at the price of the moment and with these two in it. It says "more than" where a network does not tell them. **Live prices** adds dollars.

## The gas account

Every wallet has two addresses, and the page names them everywhere:

| | PQ0X account | Gas account |
|---|---|---|
| What it does | holds your coins, tokens and NFTs | pays the network for your transactions |
| Who gets its address | everybody who pays you | nobody but you, to fill it |
| What to keep in it | everything | a little of the network's coin |
| Post quantum | yes | no |

On these networks only an ordinary account can send a transaction, and your PQ0X account is a contract. That is why there is a second one.

- **You fill it once.** The wallet asks for a little of the network's coin when it needs some, and names the address and the amount.
- **The PQ0X account pays it back** with every payment, inside the same transaction. About 20,000 gas of each payment stay with the gas account, 22,000 with the level High, and on some networks the fees for data and for the operator. When it runs low, a payment fills it up again by itself.
- **It has no rights over your wallet.** It cannot move anything, and it is not post quantum. So keep only a little in it.
- **Its key comes from the daily key**, so the backup file brings it back too.

You can let a browser wallet such as MetaMask pay instead: press **Gas account** on the home screen, then **Let a browser wallet pay instead**. The same place has **Move it to the PQ0X account**, which takes what is left out of the gas account.

## The service fee

**There is no service fee on GenesisL1.** On every other network PQ0X takes **0.1% of the amount, or 1 wL1 per transaction**. wL1 is L1, the coin of GenesisL1, on other networks.

The PQ0X protocol uses [wL1 coins](https://www.coingecko.com/en/coins/genesisl1) across EVM networks to lower service fees: 1 wL1 covers a whole transaction, however large. So it is the cheaper way for every payment worth more than 1,000 wL1.

| You send | Service fee as a share |
|---|---:|
| 10 USDC | 0.01 USDC |
| 100 USDC | 0.1 USDC |
| 1 ETH | 0.001 ETH |
| an NFT, a login, a permission, a change of keys | nothing |

- **It comes on top** of what you send. Whoever you pay gets the full amount.
- **You can pay 1 wL1 instead of the share**, for the whole transaction and whatever it sends: **Options**, then **As the price**. [Where the wL1 has to be](#where-the-wl1-has-to-be).
- **The wallet takes the cheaper way by itself** where it can compare the two, which is when you send wL1: 300 wL1 cost 0.3 wL1, and 2,000 cost 1 wL1. Under **Options** this is **The lower maximum**. With **As a share** it is always 0.1%, so 2 wL1 for 2,000. For other coins and tokens the wallet does not know what they are worth in wL1, so there you choose.
- **A swap pays it once**, of what you pay in. The pool of the exchange keeps a fee of its own, which the price already counts.
- **When a payment also fills up the gas account**, a share is taken of that too. The review has a row for it.

What is in force on the network that you have chosen stands at the bottom of the wallet and under **Networks**.

### Where the wL1 has to be

**In the wallet that pays, on the network where it pays.** wL1 on another network, L1 on GenesisL1 and what is in the gas account do not count. Under **As the price** the wallet says how much it has there.

**You do not need any.** Without wL1 the wallet takes the share by itself, in the coin or token that you send. If you choose the price and the wL1 is not there, the wallet says so before you sign, and nothing is sent. The smart contract would refuse such a payment too.

You get wL1 through [the bridge](https://genesisl1.com/bridge.html) from GenesisL1, or on Base with **Swap**. Every network has a wL1 contract of its own. [Their addresses](networks.md#wl1-as-the-bridge-of-genesisl1-lists-it).

### What protects you

The smart contract sets the limits, and nobody can change them:

- The share is never more than **0.5%**, and the price never more than **10 whole units** of the token that it is in.
- A change starts **24 hours** after it was announced on the network, and the wallet shows it before. If the price is going to be in another token, the wallet names both contracts with their whole addresses, because two tokens can have the same name.
- Every payment names the highest fee that you accept, and the token of it. If the fee is higher when the payment arrives, the payment fails as a whole and costs you no more than gas.
- On GenesisL1 no fee can ever be set.
- Only the address that gets the fee can change it, and only within these limits. It has no power over your wallet. It can name another address that gets the fee from then on. That changes nothing in what you pay.
