# Loss and theft

What to do when a device, a passphrase or a sheet of paper is gone.

> **Only you can do it.** Nobody can look up a passphrase, reset a key or take a payment back. Whoever offers that wants your words. Type them into your own copy of the wallet and nowhere else, best on a device that is offline.

## What has happened?

| What has happened | What to do |
|---|---|
| The device is lost or broken, and nobody else can use it | [Restore the wallet on another one](#the-device-is-gone) |
| Somebody may have the device or the daily key | [Freeze the wallet or set a new key, now](#somebody-may-have-the-device-or-the-daily-key) |
| You have forgotten the passphrase | [Set a new key with two sheets](#the-passphrase-is-forgotten) |
| One sheet is lost, or somebody has read it | [Replace that backup key](#one-sheet-is-lost-or-somebody-has-read-it) |
| Two sheets are lost, or somebody has read them | [Move everything to a new wallet](#two-sheets-are-lost-or-somebody-has-read-them) |
| The wallet was never active, and the browser has lost it | [Find a copy of the backup file](#the-wallet-was-never-active) |

## What you still have decides

| You have | What it is good for |
|---|---|
| The backup file and its passphrase | access to the wallet at once, on every network. [Tokens and activity](#what-comes-back-and-what-does-not) come back step by step |
| Two sheets of paper and the address | new keys on every network where the wallet is active |
| One sheet and the address | freezing the wallet, nothing else |
| The daily key, and fewer than two sheets | payments, but never a new key. With the level High they take a sheet too |
| Two sheets, and the wallet was never active anywhere | nothing, until you find a copy of the backup file. Its passphrase is not needed |
| None of this | nothing, and nobody can help |

Setting a new key on a new device also takes **a little of the network's coin from outside the wallet**. Only an ordinary account can send a transaction. A new daily key comes with a new [gas account](fees.md#the-gas-account), and that one is empty. The page names the account and the amount. Coins from an exchange or from a friend will do, or a browser wallet that pays instead. So do not keep all your coins of a network in the wallet. [What it costs](#what-it-costs).

## Before it happens

1. **Activate the wallet** on the network that you use most. The transaction writes down what the papers do not know. Until then two sheets are not enough.
2. **Write the address and that network on all three sheets**: Keys, For your papers. Nobody can work the address out from the words. Keep the sheets in three places.
3. **Save the backup file** in a second place, and its passphrase somewhere else. Keep a copy of the wallet page with the file (More, Run locally), so that you do not depend on a website.
4. **Type all three phrases once from paper**: Keys, Check the phrases.
5. **To be quick after a theft, prepare a freeze** for every network: Keys, Prepare a freeze. One phrase signs it in advance. Keep the file on a second device that also has the wallet. It can freeze the wallet and do nothing else. It has no time limit, but it works only until two backup keys next act on that network, for example to set a new key or another security level. Prepare a new one after that.

## Try it before you need it

Do this once, before anything of value arrives. It costs the gas of one change of keys.

1. Open the wallet page on another device or in another browser.
2. Choose Restore, then From the network. Enter the address from a sheet and choose the network that stands next to it.
3. Under Keys, press New daily key. Choose a passphrase, type two phrases, and send the new gas account what the page asks for.
4. Send a small amount to another address of your own. The wallet refuses its own address.
5. Save the new backup file and restore it on the first device, which has an old key now.

## The device is gone

This is for a device that nobody else can use. If you are not sure, go on with the next part.

- **With the backup file:** on another device choose Restore, then Backup file. The wallet can pay at once, and its gas account is back too.
- **Without it:** choose Restore, then From the network, and enter the address from a sheet. Then set a new daily key on every network where the wallet is active: Keys, New daily key. It takes two phrases. What was in the old gas account is lost.

The search for the address can take a few minutes. With the transaction that activated the wallet there is nothing to search. Most explorers show it as the one that created the address. If no public node remembers it, the page says so and has the link to the explorer.

### What comes back, and what does not

Your backup restores access to the wallet. What it holds was never in the file: it is on the networks. So go through these steps on the new device:

1. **Choose each network that you have used**, at the top of the page. After a restore from the file the page names those where the wallet was active. A network that you had added yourself has to be added again first.
2. **Look at the tokens.** The backup file says where your tokens and NFTs are, and the page puts them back into the list as soon as you open their network. There is no limit to their number. With many of them it takes a moment, and below the list the page says how many it still looks for. It also finds the tokens that it knows itself, such as USDC and wL1. Add any other one by its contract address: the plus next to Assets. After a restore from the network, that can be several.
   If the page says that the network **does not know** an entry of your backup, there is no contract at that address, or it is something else. The entry stays in the page and in every new backup file until you press **Forget it**. **Look again** asks once more, because a node can be wrong.
3. **Load the activity**, on each network: Activity, then **Load from an earlier block**. Where the page knows the block in which the wallet was activated, it stands there already. Otherwise an explorer shows the block of a payment that you remember. The round arrow loads some thousand blocks at a time. A payment to you in a token that is not in the list has **Look at it**, which adds the token. Coins that came in leave no log, so the list can miss them.
4. **Compare the balances** with an explorer, or with what you have written down, before you send anything.

A list that is not complete yet has nothing to do with what you own. The balance of a token is right as soon as the token is in the list.

## Somebody may have the device or the daily key

Until you act he can pay, as soon as he knows or guesses the passphrase. With the level High he also needs a sheet of paper. Nobody can stop your backup keys, and he cannot either.

1. Take a device that you trust. Restore the wallet there if you have to, from the file or from the network.
2. **Freeze the wallet on every network where it is active**: Keys, Freeze. That takes one phrase, or the freeze that you have prepared. With two sheets at hand, leave this step out: the next one shuts him out as well.
3. **Set a new daily key on each of them**: Keys, New daily key. That takes two phrases and starts a frozen wallet again. On the second network you can choose the key that you have just made.
4. **Look for Old key.** The page says that on every network where the old key still works, under Networks and next to the balance. It also says it where the wallet is not active yet, because there it would start with the stolen key. Activate it there and set the new key, before anybody sends something.
5. **Look at what he has done**: Activity, and the round arrow loads it from the network. An entry called Permission means that he has allowed an address to take a token. That stays in force while the wallet is frozen, and after it too. Take it back: press the token, then Permissions, enter that address, and choose Allow nothing.
6. Save a new backup file. Delete the old ones.

What he has sent away is gone.

## The passphrase is forgotten

Where the page asks for the passphrase, press **I have forgotten it**. You choose a new one, and two phrases set a new daily key. Do the same on every network where the wallet is active. What was in the old gas account is lost, because its key comes from the old daily key.

## One sheet is lost, or somebody has read it

Whoever has one phrase can freeze the wallet, again and again, and do nothing else. You can still do everything with the other two. So there is time, but do not wait for the second loss.

1. Make a new backup key on a device that is offline: More, Offline signing, New backup key. Write it on a new sheet, with the address. The page shows its public key.
2. On the online device press Keys, Replace a backup key. Choose the old one and enter the public key of the new one.
3. The new phrase and two of the old ones sign, best on the offline device.
4. Do it on every network where the wallet is active, and save a new backup file.

**Keep the old sheet if you still have it.** On a network where the wallet is not active yet, the keys of the first day count.

## Two sheets are lost, or somebody has read them

- **Lost:** nobody can set new keys any more. Make a new wallet, activate it, and send everything there while the daily key still works: the tokens and NFTs first, the coins last, with Max. **Do not freeze the old one.** Nobody could start it again.
- **Read by somebody:** he can take the wallet over, on every network. Replace one of the two keys at once, then the other one. If it is quicker, send everything to a new wallet.

## The wallet was never active

Then the papers know too little, and no network knows the rest. It takes a copy of the backup file, also an old one. With it:

1. Choose Restore, then Backup file.
2. Press Activate. If you do not know the passphrase, press **I have forgotten it**. A new daily key then pays from a gas account of its own.
3. Press Keys, New daily key, and choose the key that you have just made. Two phrases set it.

Coins that were sent to the address before are there after that. Without any copy of the file they are lost.

## Every network counts on its own

Each network has its own copy of the wallet's keys, and none knows about the others. A freeze, a new key or another level has to be set on each one. The page does this for the network on the screen. **Networks** shows how the wallet stands on every one. The round arrow there, **Look at all**, asks them all.

## What it costs

| | Gas | On GenesisL1, at the price of 18 December 2026 |
|---|---:|---:|
| Freeze | 927,000 | 0.05 L1 |
| Set a new daily key, or replace a backup key | 2,738,000 | 0.15 L1 |
| Start again with the same keys | 1,824,000 | 0.10 L1 |
| Activate on a network that the address lists | 212,000 | 0.01 L1 |

The gas account has to hold more than twice as much, because the price can rise before the transaction is in a block. The page says how much. What is not used stays there and pays for your next payments.

All of these cases were tried on test networks inside a computer, with a separate browser for each device. Your own devices and your own handwriting were not part of that. So [try it yourself](#try-it-before-you-need-it), with a small amount, before you rely on it.
