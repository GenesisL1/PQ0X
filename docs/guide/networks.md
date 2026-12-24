# Networks

PQ0X works on networks that run ordinary EVM code. Your address is the same on all of them, and each one has its own copy of your wallet with its own keys and its own balance.

**Look before you receive.** Under **Networks** the wallet has to say **Active** or **Ready**. As long as it says **Not installed**, nobody can use a wallet there, and coins that arrive cannot be moved.

## The list

| Network | Chain ID | Coin | Swap in the wallet | Good to know |
|---|---:|---|---|---|
| GenesisL1 | 29 | L1 | no | No service fee, ever. The home of L1. |
| Base | 8453 | ETH | Uniswap, PancakeSwap, Aerodrome | A small fee for data comes on top. |
| Ethereum | 1 | ETH | Uniswap | The dearest network for a payment. |
| BNB Smart Chain | 56 | BNB | Uniswap, PancakeSwap |  |
| Polygon PoS | 137 | POL | Uniswap | A payment takes about 20,000 gas more than elsewhere, because looking things up costs more. |
| Arbitrum One | 42161 | ETH | Uniswap | A small fee for data comes on top. |
| OP Mainnet | 10 | ETH | Uniswap | A small fee for data comes on top. |
| Avalanche C-Chain | 43114 | AVAX | Uniswap |  |
| Robinhood Chain | 4663 | ETH | Uniswap | A small fee for data comes on top. |
| Monad | 143 | MON | Uniswap | A payment takes about 30,000 gas more, and the network charges for all the gas that a transaction offers. The wallet counts both. |
| Arc | 5042 | USDC | no | Its coin is USDC. |
| Sepolia (test network) | 11155111 | SepoliaETH | Uniswap | A test network. Its coins are free and worth nothing, so it is a good place to practice. |

Three networks are not in the list, because PQ0X cannot work there. The wallet refuses to add them:

| Network | Chain ID | Why |
|---|---:|---|
| HyperEVM | 999 | A contract of this size fits only in its big blocks, and an address has to switch to them first. |
| Filecoin | 314 | It counts gas in units of its own, and the fixed amounts in the contract are far too small for them. |
| Linea | 59144 | A block there may use 400 SHA-256 blocks, and one payment needs about 4,300. |

Any other EVM network can be added under **Networks** with the plus sign. PQ0X has to be installed there before you can use it.

## Swaps

The wallet asks these exchanges on the network itself, and nobody else:

- **Uniswap** v2, v3 and v4 on Ethereum, Base, OP Mainnet, Arbitrum One, Polygon PoS, BNB Smart Chain, Avalanche C-Chain, Monad, Robinhood Chain and Sepolia. Of v4 it takes the pools without hooks.
- **PancakeSwap** v2 and v3 on BNB Smart Chain and Base.
- **Aerodrome** on Base, with its volatile, stable and concentrated pools.

It compares their pools for your two tokens, directly and by way of the network's coin, its wrapped form or USDC. Another exchange can give more. On a network without one of these, **Swap** moves to Base and says so.

## Stats

[Stats](https://pq0x.com/stats.html) shows for every network how many wallets there are and what they hold together. The wallet has the same page under **More**, **Stats**. Press a network there to see its single wallets.

- **A wallet counts once on every network** where it was activated, so one that is on three networks is in the sum three times. The network itself has the number of its wallets, and it is exact.
- **Funds** are the coin of the network and the tokens that the wallet knows, such as USDC, WETH and wL1. Other tokens, NFTs and what is in the gas accounts are not in it. Sepolia is a test network and is not in the sums.
- **All balances of a network are from one block**, so nothing counts twice that goes from one wallet to another meanwhile. It is the block in which the wallets were counted, or one a little earlier if the node does not know that one yet, but never one from before the newest wallet. Both blocks and the time are in the sheet of the network and in the CSV file. Different networks have different blocks. What is on its way between two of them at that moment can be missing or be there twice.
- **Prices** come from CoinGecko, and only after you press **In dollars**. From then on, asking the networks again also asks for new prices.
- **“At least” means that something is missing.** A coin without a price, a token that did not answer or a network without an answer is named, and never counts as 0. If nothing is known at all, the page says “Not known”, and the CSV file leaves the field empty. If the page asks again and gets nothing new, the last numbers stay, with their time.
- **To add up the funds, the page has to find the wallets first.** Some nodes show only a few blocks at once, and there it can take a while. Until then the page says how many it has found. **Go on** looks further. If no node remembers the rest, the page says so, and the sums lack them.

## Nodes

A node is a computer that knows a network. The wallet asks one public node on each network. Some of these forget what is older than a day or an hour. For old blocks, and only for them, the wallet then asks the next one in the list: when you restore a wallet **From the network**, load old activity, or open **Stats**.

| Network | Node | For old blocks |
|---|---|---|
| GenesisL1 | `rpc.genesisl1.org` | the same |
| Base | `mainnet.base.org` | the same |
| Ethereum | `ethereum-rpc.publicnode.com` | `eth.api.pocket.network`, `rpc.mevblocker.io` |
| BNB Smart Chain | `bsc-dataseed.bnbchain.org` | `bsc.api.pocket.network`, `bsc-rpc.publicnode.com` |
| Polygon PoS | `polygon.drpc.org` | the same |
| Arbitrum One | `arbitrum-one-rpc.publicnode.com` | `arb-one.api.pocket.network`, `arb1.arbitrum.io/rpc` |
| OP Mainnet | `optimism-rpc.publicnode.com` | `mainnet.optimism.io`, `op.api.pocket.network` |
| Avalanche C-Chain | `api.avax.network/ext/bc/C/rpc` | the same |
| Robinhood Chain | `rpc.mainnet.chain.robinhood.com` | `robinhood.api.pocket.network` |
| Monad | `rpc.monad.xyz` | `rpc-mainnet.monadinfra.com` |
| Arc | `rpc.mainnet.arc.io` | the same |
| Sepolia (test network) | `ethereum-sepolia-rpc.publicnode.com` | `eth-sepolia-testnet.api.pocket.network` |

No node can move your coins, but it sees your IP address and what you ask, and the page shows what it says. **More**, then **Network settings**, sets a node of your own for any network. Then the wallet asks only that one.

## Tokens that the wallet knows

A name proves nothing. These are the addresses that the wallet uses. Any other token can be added by its own address.

### USDC, as Circle lists it

| Network | Address |
|---|---|
| Base | `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913` |
| Ethereum | `0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48` |
| Polygon PoS | `0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359` |
| Arbitrum One | `0xaf88d065e77c8cC2239327C5EDb3A432268e5831` |
| OP Mainnet | `0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85` |
| Avalanche C-Chain | `0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E` |
| Monad | `0x754704Bc059F8C67012fEd69BC8A327a5aafb603` |
| Arc | `0x3600000000000000000000000000000000000000` |
| Sepolia (test network) | `0x1c7D4B196Cb0C7B01d743Fbc6116a902379C7238` |

### wL1, as the bridge of GenesisL1 lists it

wL1 is L1 on another network. [The bridge](https://genesisl1.com/bridge.html) moves it to GenesisL1 and back.

| Network | Address |
|---|---|
| Ethereum, BNB Smart Chain, Polygon PoS, Arbitrum One, OP Mainnet, Avalanche C-Chain, Monad | `0xb7eD2A9fcEeB07eA8a933a9227bA3d7D0C534b85` |
| Robinhood Chain, Arc | `0x48b14dC92A5EedC83270046FAfE4Ab0044e33F4E` |
| Base | `0xE6522A891702Cd2E8CC2A5182638c9DA1DD44B22` |
