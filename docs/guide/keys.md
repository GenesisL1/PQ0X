# Keys and security

Four keys decide over a wallet: one on your device and three on paper. This page says what each one can do, and how to keep them.

## The keys

| Key | Where it is | What it does |
|---|---|---|
| **The daily key** | on your device, encrypted with your passphrase | It pays and signs. There is a different one for every network, and one file holds them all. |
| **Three backup keys** | on paper, 24 words each | **One** can freeze the wallet. **Two** can replace every other key, start a frozen wallet again, and activate the wallet on a network that you did not tick. |

![The page Keys. It says how the keys stand, and has everything that needs a backup key.](pictures/keys.webp)

You can lose any one key and go on. A thief who has the daily key cannot stop your backup keys, and a thief with one sheet can only freeze the wallet.

Every key counts for one network at a time. If you set a new daily key on Base, the old one still works on Ethereum until you set it there too. **Networks** shows **Old key** wherever that is so.

## The security level

You choose it when you make the wallet. Two backup keys can change it later, for each network.

| Level | A payment takes | What a thief needs |
|---|---|---|
| **Standard** | the daily key | your device and the passphrase |
| **High** | the daily key and one backup key | both of that, and a sheet of paper |

Standard is right for money that you use every day. High is right for savings. It costs about twice as much gas, and you type 24 words for every payment, best on a second device that stays offline.

## Who can do what

| Who | What |
|---|---|
| **You** | Only your keys move what is in the wallet. Nobody else can freeze it, change it or recover it. |
| **The makers of PQ0X** | can set the [service fee](fees.md#the-service-fee) within fixed limits, and nothing else. No fee is possible on GenesisL1. |
| **Whoever sends a payment for you** | gets back the gas, at most as much as you have signed. |
| **Apps and tokens** | get what you approve. An approval covers at most what the wallet holds of the token at that moment. No token gets a signature of the wallet, so nobody can take something with a signed permit. |
| **Everybody else** | can look at the chain. The contract has no administrator, and nobody can change its code. |

## The passphrase and the backup file

The passphrase locks the daily key on your device and in the backup file. Whoever has the file and guesses the passphrase can pay, so the file is as strong as the passphrase. The seven words that the page offers have 77 bits, which is out of reach for guessing. A passphrase that people make up is usually far weaker.

**Keep the file and the passphrase apart**, and save a new file after every change of a key. The page tells you when the file is out of date. An old file still brings the wallet back, but without the new daily key.

The file also names your tokens and NFTs, so that they come back into the list. When you have added some since the last file, **Keys** says "with an older list of assets". The keys in that file are still the right ones. A new file only saves you the work of adding those tokens again.

Nobody can look a passphrase up or reset it. If you forget it, [two sheets set a new key](recovery.md#the-passphrase-is-forgotten).

## The three sheets

- Write **PQ0X 0.15** at the top, the words with their numbers, and the address of the wallet. **Keys**, then **For your papers**, shows what else belongs on them.
- Keep them in three places. Whoever has two of them has your wallet.
- Take no photo of them, and type them into nothing but your own copy of the wallet. Nobody who helps you needs your words.
- **Keys**, then **Check the phrases**, shows that each sheet is right. Type every phrase once in full.

The words look like those of other wallets, but they are for PQ0X alone.

## A device that stays offline

The safest place to type the words of a backup key is a device that is never online. Any old laptop does.

1. In the wallet press **More**, then **Run locally**, and carry the file to the offline device on a memory stick. Open it there with a double click.
2. **Make the wallet there**, and carry only the backup file to your everyday device.
3. Later, when something needs a backup key, the online page offers **Save for offline signing**. Carry that file over, and press **More**, **Offline signing**, **Sign a request**. The offline page shows in plain words what the file does. Type the words, and carry the signed file back.
4. On the online device press **More**, **Offline signing**, **Use a signed file**.

A file with a payment is worth nothing by itself, because the daily key signs it only when you send it. The one exception is a payment that somebody else shall send. Once that one is complete, the address that you have named can use it without asking you again.

After every change of a backup key, take the **Public wallet file** over as well. The offline page signs only for wallets that it knows.

## Prepare a freeze

After a theft every minute counts. **Keys**, then **Prepare a freeze**, lets one sheet sign a freeze in advance. Keep that file on a second device. It can freeze the wallet on one network and do nothing else, and it works until two backup keys act on that network the next time.

**Freezing pauses payments and signatures of the wallet. It does not take back what tokens have written down.** An app that you have allowed to take a token can still do that. Take such [permissions](wallet.md#permissions) back before you freeze, or right after you have started again.

## What is post quantum, and what is not

| | Safe from a quantum computer | Why |
|---|---|---|
| The daily key and the backup keys | yes | They are keys of SLH-DSA-SHA2-128s, a signature that NIST has standardized as FIPS 205. It rests on the hash function SHA-256 alone. |
| Stored keys and backup files | yes, if the passphrase is good | They are encrypted with scrypt and HMAC-SHA-256, without elliptic curves. |
| The words on paper | yes | Each phrase has 256 random bits. |
| The gas account | **no** | Only an ordinary account can send a transaction. It has no rights over the wallet, so keep only a little in it. |
| Tokens, exchanges and bridges | **no** | They are contracts by others, often with administrators who use ordinary keys. |
| The network itself | **no** | Its validators sign with ordinary keys. If somebody can forge those, no wallet helps. |

The strength is NIST category 1: breaking a key should take at least as much work as finding an AES-128 key, also with a quantum computer. NIST has standardized the algorithm. It has not looked at PQ0X.

## Keep the page safe

Whoever can change the page can change the wallet. So for larger amounts:

- Use your own copy (**More**, **Run locally**). The page compares its SHA-256 with the one in `SHA256SUMS` of the website, and you can do the same.
- Or open it from [IPFS](https://ipfs.tech). An address there names the exact files, so nobody can put others behind it. Each release on GitHub names the one of its version, which begins with `bafy`. Open it with a program for IPFS on your own device, or at a gateway that gives every website an address of its own, such as `https://bafy….ipfs.inbrowser.link`. Whoever runs a gateway could change the page on its way, a program on your device does not. At a gateway that shows all websites under one address, `/ipfs/bafy…`, others could read what the wallet keeps, so it takes no keys there. A new version has a new address and begins empty: take your wallets along with the backup file.
- Use a browser profile without extensions, because an extension that may read the page can read what you type.
- Lock the wallet when you leave. The page also does that by itself after ten minutes.
- Use **High**, and type the words offline.
