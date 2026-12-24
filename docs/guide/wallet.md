# Use the wallet

## The home screen

The card shows the balance of your **PQ0X account** on the network that you have chosen at the top, and its address. The row below the card has your **gas account**, which pays the network, with its own address and balance. [Why there are two](fees.md#the-gas-account). Then come the tokens and NFTs, and what has happened. The word on the card says how the wallet stands on this network:

| It says | What it means |
|---|---|
| **Active** | You can receive and pay. |
| **Ready** | You can receive. Activate the wallet here before you pay, and before larger amounts arrive. |
| **Not active yet** | The wallet was never active on any network. [Activate it](index.md#activate-it) before anything arrives. |
| **Old key** | You have set a new daily key on another network, and here the one from before still works. If somebody may have it, [set the new one here too](recovery.md#somebody-may-have-the-device-or-the-daily-key). |
| **Frozen** | No payment goes out and nothing is signed, until two backup keys start the wallet again. |
| **Not installed** | PQ0X is not on this network. Send nothing there. |

**Networks** in the menu shows the same for all of them. The round arrow there asks every network.

## Send

Press **Send**, or press a token first and then **Send**. **Max** takes everything that can go, less the fees. **My addresses** has your other wallets. Under **Options**:

- **Service fee.** The wallet takes the lower maximum by itself. You can choose the share or the price. [What they are](fees.md#the-service-fee).
- **Repay the gas from this wallet.** Your gas account pays the network, and your PQ0X account pays it back in the same transaction. Leave this on.
- **Somebody else sends it.** You get a file that only the address you name can use. That one pays the gas and gets it back from your wallet. [How to use the file](developers.md#send-a-payment-for-somebody).
- **Add to batch.** The payment waits for others. One signature then sends all of them, or none. That saves gas, because the network checks one signature and not several.

The review comes before every signature. It names both accounts: **From** is your PQ0X account, and **Paid by** the one that pays the network. **All details** has each field in plain words. If something does not fit, close it, and nothing has happened.

## Tokens and NFTs

As soon as you hold some, the wallet lists wL1 by itself, and the common tokens that it can swap, such as USDC and WETH. Add any other one with the plus sign next to **Assets**, by its contract address. A name proves nothing, because every token can call itself USDC. Compare the address with a source that you trust.

Press an NFT to send it. The wallet takes ERC-721 and ERC-1155 items. Some collections let only ordinary accounts hold their items. Do not receive those.

## Swap

**Swap** in the menu shows prices even before you have a wallet. It asks the exchanges on your network for the pools of the two tokens, directly and by way of one other token, and takes the best direct one. A way through another token costs more gas, so it has to give more than 0.05% more. [Which exchanges, and where](networks.md#swaps).

1. Choose what you pay and what you get, and enter the amount.
2. Look at the rate, the **Price impact**, the **Service fee**, and **At least**, which is the least that arrives.
3. Press **Review swap**, compare, and sign.

If less than that would arrive, the swap fails as a whole. You keep what you have, and only the network fee is gone. **Slippage** says how far below the price that is. **Auto** allows 0.5%, or 0.1% between dollar tokens. The tokens go to the exchange inside the same signed payment, so no app gets a permission.

![A swap. The page names the exchange, the fee and the least that arrives.](pictures/swap.webp)

## Sign in to a website

Press **Sign**, paste the text that the website shows, and give the signature back to it. The website has to support contract wallets (ERC-1271). Activate the wallet first, because many websites cannot check the signature of a wallet that is not active yet.

A text that you cannot read can be anything. Do not sign it.

## Permissions

Apps ask for an approval before they can take a token from you. In PQ0X an approval covers at most what the wallet holds of the token at that moment, and never everything for ever. What the app does not use stays allowed, also for tokens that arrive later, until you take it back:

1. Press the token, then **Permissions**.
2. Enter the address of the app and press **Look up**. The page shows what it may still take.
3. Choose **Allow nothing**.

The wallet looks up one address at a time, because the tokens keep no list. The explorer of the network shows the permissions that you gave.

## Contracts

**Contracts** in the menu reads and writes any contract. Choose the interface or paste the ABI, choose a function, and fill it in. Reading costs nothing. Writing goes through the same review as a payment, and the review says in words what the common functions do. **Deploy** creates a contract of your own.

An ABI only describes functions. Compare the contract with a source that you trust.

## Activity

**Activity** lists what this device has done, and the transfers of tokens and NFTs in the blocks that you have loaded. **Load from an earlier block** goes back as far as you like. **Export** writes a file, as CSV for a spreadsheet or as JSON.

The list is no complete record. Coins that somebody sends you leave no trace that the page could find, so compare the balance with an explorer.

## Ask for a payment

Press **Receive**, then **Request**. The QR code and the link hold your address, the network, the asset and the amount. Whoever opens the link in PQ0X gets a form that is filled in, and still sees the review before anything is signed. Other wallets read the code too. [The format](developers.md#payment-requests).

## Several wallets

Press the name on the card to make, restore or choose another wallet. **Watch an address** shows any address without its keys.

## Your own networks and nodes

**Networks**, then the plus sign, adds a network by its number and a node. The page tests whether PQ0X can work there. **More**, then **Network settings**, sets a node of your own for any network. The node sees which addresses you look at, and the page shows what it says, so take one that you trust. [These nodes](networks.md#nodes) are asked as long as you have not set one.

## Run it on your own computer

**More**, then **Run locally**, saves the whole wallet as one HTML file. It opens with a double click, also offline. Each place that the wallet is opened from remembers its own wallets, so take yours along with the backup file. On a phone use the website, because many phones show a file only as a preview.

## Take a wallet off a device

**Keys**, then **Remove from this device**, deletes the wallet with its keys, its assets and its activity. **Erase everything** under **More** also deletes networks and settings. Your coins stay where they are, and the backup file or two sheets bring the wallet back.
