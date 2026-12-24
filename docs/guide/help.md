# When something does not work

An error on the page takes nothing from you. Your coins are on the network, and the page only looks at them.

## What the wallet says

| It says | What it means | What to do |
|---|---|---|
| "No answer" | The node of this network is slow or down. | Wait a minute and press the round arrow under **Networks**. If it stays like that, enter another node: **More**, then **Network settings**. |
| "Not installed" | PQ0X is not on this network. | Send nothing there. Take another network. |
| "Do not use" | Something else stands where PQ0X should be, or a test of it failed. | Send nothing there. |
| "The old daily key works here" | You have set a new daily key on another network. | [Set it here too](recovery.md#somebody-may-have-the-device-or-the-daily-key). |
| "Current daily key missing." | The backup file is older than the last change of keys. | Restore a newer file, or let two sheets set a new key: **Keys**, then **New daily key**. |
| "Wrong passphrase, or the file was changed." | One letter is enough. | Type it again, and look at capital letters and the keyboard's language. If it is gone: [two sheets set a new key](recovery.md#the-passphrase-is-forgotten). |
| "would fail, so nothing was signed." | The wallet has tried the payment out, and the network would refuse it. | Compare the address, the token, the amount and the network. Some receivers refuse coins, and some tokens refuse a receiver. |
| "The price of gas went up after you had agreed, so nothing was sent." | The network got more expensive in that moment. | Start again, and look at the new price. |
| "The price has moved by more than your slippage" | The rate of a swap changed while you were reading. | Look at the new one, or allow more **Slippage**. |
| "No node shows the transaction that activated the wallet" | The public nodes of this network have forgotten blocks that old. Your wallet is there. | Press **Open the explorer**, copy the transaction that created the address, and enter it under **I know the transaction**. |
| "No node gives the logs of block" | The same, for the list of activity. Nothing is wrong with the wallet. | The explorer of the network shows everything. Or enter a node that keeps old blocks: **More**, then **Network settings**. |
| "nobody can say yet whether it is in a block." | The transaction is on its way, and the node does not show it yet. | **Look it up in an explorer before you try again, or you may pay twice.** |
| "This address has a typing mistake." | A character is wrong or missing. | Copy the address again. Never correct it by hand. |
| "The words do not fit together." | A word is wrong, or in the wrong place. | Compare each word and its number with the sheet. |
| "A good phrase, but not a key of this wallet." | The sheet belongs to another wallet, or its key was replaced. | Take the sheet with the address of this wallet. |
| "This file is damaged, or it is not a wallet file." | It is another file, or it did not arrive whole. | Take another copy. |

## I have sent something, and it is not there

1. Look at the network at the top of the page. A wallet has a balance of its own on every network, and coins on Base do not show on GenesisL1.
2. A token shows only when it is in the list. Press the plus sign next to **Assets** and enter its contract address. The explorer of the network shows it in the transaction.
3. Look the transaction up in an explorer. If it failed, nothing has moved. If it is not in a block yet, wait.
4. If the network says **Not installed**, the coins cannot be moved now. Whoever has installed PQ0X elsewhere has to install it there first. Do not send more.

## The wallet has coins but cannot pay the gas

Only an ordinary account can send a transaction, so a payment starts from the [gas account](fees.md#the-gas-account), and that one is empty. Send it a little of the network's coin from an exchange or another wallet. The wallet names the address and the amount. A browser wallet can pay instead: press **Gas account** on the home screen, then **Let a browser wallet pay instead**.

## A website does not take my signature

- The website has to support contract wallets (ERC-1271). Many do, not all.
- The wallet has to be active on the network that the website looks at.
- A signature ends after ten minutes, or an hour with the level High. The **Options** have longer times.
- Paste the whole signature. It has more than 16,000 characters.

## An app does not work with PQ0X

Some apps insist on an unlimited approval or on a signed permit, and PQ0X gives neither. Look for a setting such as "exact amount" or "approve in a transaction". Apps that can only connect through WalletConnect or a browser extension do not work either.

## The browser has lost my wallet

Browsers delete what a page has stored when you clear the data of the website, and a private window does it when you close it. Safari can also do it after seven days without a visit. Nothing is lost with a backup file: press **Restore**. Without it, [two sheets and the address](recovery.md#the-device-is-gone) bring back every wallet that was active once.

Each place that the wallet is opened from has a store of its own. A wallet from the website does not show in a file on your disk, and the other way round.

## The camera does not start

A browser gives a website the camera only over HTTPS, and only if you allow it. Some give none to a file on your disk. Then use **Picture**, or paste the text under the code.

## Is this page the real one?

The address is **pq0x.com**, with a zero. Nobody from PQ0X writes to you first, and nobody needs your words or your passphrase. For larger amounts use [your own copy](keys.md#keep-the-page-safe), and compare its SHA-256.
