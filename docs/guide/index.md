# Get started

PQ0X is a wallet for coins, tokens and NFTs on EVM networks. Its signatures are made to withstand quantum computers, and it works on the networks of today. Only you hold the keys.

This page takes you from nothing to your first payment. Plan half an hour, because you write 72 words on paper.

> **PQ0X is experimental scientific software.** The security audit is still to come. Use test amounts only, and read [what can go wrong](limits.md) first.

## What you need

- A computer or a phone with a browser of today.
- Three sheets of paper and a pen.
- A little of the coin of one network, for example L1 on GenesisL1 or ETH on Base. It pays the network. The wallet tells you how much.

You need no account, no browser extension and no other wallet.

## Make the wallet

1. Open [the wallet](https://pq0x.com/) and press **Create wallet**. Read the risks before you accept them.
2. Give the wallet a name, and choose its **security level**. With **Standard** the key on your device pays. With **High** every payment also takes 24 words from paper. [Which one is right for you](keys.md#the-security-level).
3. Tick every network that you may ever use. On these you can start whenever you like. On others it takes two backup keys later.
4. Take the three sheets. Write **PQ0X 0.15** on each one, and then its 24 words with their numbers. The page asks for four of the words, to see that the sheet is right. Take no photo and make no file of them.
5. Choose a passphrase. It locks the wallet on this device. The page offers seven random words, which are easier to keep than they look. Write them down, but not on the three sheets.
6. Press **Download backup**, and keep this file in a second place. Write the address of your **PQ0X account** on all three sheets.

![The first choices: a name, the security level, and the networks.](pictures/create.webp)

It is safer to do all this on a device that is offline. [How that works](keys.md#a-device-that-stays-offline).

## Activate it

A new wallet is only an address. Before anything arrives there, activate it on one network:

1. Choose the network at the top of the page.
2. Press **Activate**. The wallet names its own small [gas account](fees.md#the-gas-account) and says how much it needs. Send it that, for example from an exchange or from another wallet. This second address pays the network, and everything else goes to your PQ0X account.
3. Press **Activate** once more. As soon as the network has taken it, the wallet says **Active**.

**Do not leave this out.** Your sheets do not know the first daily keys of your networks. The transaction that activates the wallet for the first time writes them down. From then on two sheets and the address bring your wallet back. Before that it also takes the backup file.

You activate every further network in the same way, once.

![The wallet on the home screen, active on Base.](pictures/home.webp)

## Receive

Press **Receive**, and show the QR code or copy the address of your **PQ0X account**. It is the same on every network. Still, look at the network first: it has to say **Active** or **Ready**. Nobody can move coins that arrive on a network without PQ0X.

## Send

1. Press **Send**. Choose the coin or the token, and enter the amount and the address.
2. Press **Continue**. The **review** shows what leaves the wallet, who gets it, what the network takes, and the service fee.
3. Compare the address, and press **Send**. Signing takes a second or two.

![The review of a payment. Nothing is signed before you press Send. The picture is from a practice chain: on Base itself the network fee is far smaller.](pictures/review.webp)

## Try a recovery once

Do it now, while there is little in the wallet. After that you know that your sheets work and what to do on a bad day. [The steps](recovery.md#try-it-before-you-need-it).

## Go on

- [Use the wallet](wallet.md): swaps, several payments at once, NFTs, websites, contracts.
- [Keys and security](keys.md): what each key can do, and how to keep them.
- [Loss and theft](recovery.md): what to do when a device, a passphrase or a sheet is gone.
- [Problems and answers](help.md): what the messages of the wallet mean.
- [Fees](fees.md): what a payment costs.
