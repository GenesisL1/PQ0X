# The wallet program

It does in a terminal what the wallet page does in a browser, for people who prefer that and for computers without one. It needs Python 3.9 or newer and nothing else. Run the commands in the folder of the package. `pq0x` stands for `python3 -m pq0x`.

```sh
pq0x creator 0x...                         # once: whose PQ0X it is
pq0x new savings --chains 29,8453,1        # write down the three phrases. Best on a computer that is offline
pq0x check savings                         # type them once from paper. It says which one works where
pq0x export savings FILE                   # a copy of the wallet file. It holds no secret
pq0x payer                                 # an ordinary account that pays the gas
pq0x open savings --rpc base               # open the account on a network, before anybody sends something
pq0x show savings --rpc base               # READY, NOT YET, or DO NOT SEND ANYTHING HERE. Also the service fee
pq0x send savings 0x... 1.5 --rpc base     # also --token and --nft, and --fee-price to pay the price instead of the share
pq0x login savings "text from the website" --rpc base
```

`--rpc` takes the name of a network from the list or the URL of a node. Without it the commands use GenesisL1. Use a node you trust.

**Before anybody sends something to your address, ask `pq0x show` about that network. It has to say READY.** The program looks whether the PQ0X that your wallet belongs to is installed there, and tests it. Nobody can move coins that arrive on a network without it.

**Open the account once before it receives anything.** The three phrases do not know the first daily keys of your networks. The transaction that opens the account for the first time names them, and from then on two papers and the address bring the wallet back. Until then it also takes a copy of `savings.json`, and `show` says NOT YET as long as there is no copy that this program has written with `export` or read with `restore --from`.

**Open the account before you sign in to a website too.** `login` works before that, but only websites that know ERC-6492 can check such a signature.

Before anything is sent, the program shows the account, the network, what happens, the service fee if there is one, how long the request is valid, and what it costs at most. If the price rises above that before it is sent, it asks again.

## Backup keys belong on a computer that is offline

```sh
pq0x reset savings --new-daily --save reset.json    # online: write the request to a file
pq0x sign reset.json                                # offline: read what it does, then type one phrase. Again for the second one
pq0x submit savings reset.json                      # online: look at it once more and send it
```

- `--save` works for `open`, `send`, `call`, `login`, `freeze` and `reset`. It never sends anything, and `submit` never asks for words.
- A payment in a file is worth nothing by itself, because the daily key signs it only when you submit it. **There is one exception:** with `--repay ADDRESS` somebody else sends the payment, so the daily key signs at once. With the security level Standard that file is complete, and this address can make the payment without asking you again. With High it still needs a backup key. Sign it on the offline computer, and from then on it is complete. Another payment of yours that gets into a block before it makes it worthless.
- The offline computer signs only for wallets whose file it has. Bring the file with `pq0x export` and `pq0x restore savings --from FILE`, again after every change of a backup key.
- A new backup key is made there too: `pq0x new-backup`. Then run `pq0x reset savings --replace-backup N --with-key 0x...` with the public key that it shows.
- One phrase can sign many files at once, for example after a theft on several networks.
- Have a freeze ready for an emergency: `pq0x freeze savings --save-ready FILE`, signed once. `pq0x freeze savings --file FILE` uses it. The file can freeze the account and do nothing else.
- Freezing pauses new payments and signatures. Token permissions that the account gave before stay inside the tokens. Withdraw them with `approve(spender, 0)` after the reset.
- After every change of a key copy the files again: `pq0x export` for `savings.json`, and every `savings.daily-N.json` in the folder `.pq0x`. `show` says THE CURRENT DAILY KEY IS MISSING if a newer one was set than the one on this computer, and AN OLDER DAILY KEY WORKS HERE if you have set a newer one on another network only.

Without `--save` the same commands ask for the words on the spot, after a warning.

## After a loss or a theft

[Loss and theft](guide/recovery.md) says what to do in which case. These are the commands for it. `--rpc` names the network, and without it they use GenesisL1.

| | |
|---|---|
| Bring the wallet back from a file | `pq0x restore savings --from FILE`, with the backup file of the page or a copy of `savings.json`. Copy every `savings.daily-N.json` into the folder `.pq0x` too |
| Bring it back from a network | `pq0x restore savings --tx 0x... --address 0x...`, with the transaction that activated it |
| Freeze | `pq0x freeze savings`, or with a prepared one `pq0x freeze savings --file FILE` |
| Set a new daily key | `pq0x reset savings --new-daily` |
| Replace backup key 2 | `pq0x new-backup` on the offline computer, then `pq0x reset savings --replace-backup 2 --with-key 0x...` |
| Start again with the same keys | `pq0x reset savings` |
| See whether an old key still works | `pq0x show savings --rpc base`, once for every network |

To type the words on an offline computer only, add `--save FILE` to `freeze` and `reset`, sign the file there with `pq0x sign FILE`, and use it with `pq0x submit savings FILE`.

`tests/test_cli.py` goes through these cases on local chains.

## Together with the wallet page

Both use the same addresses, phrases and files.

- **From the page to the program:** `pq0x restore savings --from "PQ0X 0.15 Savings backup.json"`. The daily key keeps its passphrase.
- **From the program to the page:** Restore, Backup file, and choose `savings.json` and every `savings.daily-N.json` from the folder `.pq0x` in your home folder, all at once. There is a new number after every new daily key, and networks where you have not changed it still use the old one.
- **Requests** that one of them has saved can be signed and sent with the other.

The program pays with its paying account, and the page with the gas account of the wallet. `pq0x payer --of savings` shows that one, and `pq0x payer --of savings --empty-to 0x...` gets the coins out of it.
