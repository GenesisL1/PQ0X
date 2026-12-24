# Documentation

## For everybody who uses the wallet

1. [Get started](guide/index.md): from nothing to the first payment
2. [Use the wallet](guide/wallet.md): paying, swapping, NFTs, websites, contracts, several wallets
3. [Keys and security](guide/keys.md): what each key can do, and how to keep them
4. [Loss and theft](guide/recovery.md): what to do when a device, a passphrase or a sheet of paper is gone
5. [Problems and answers](guide/help.md): what the messages of the wallet mean, and what to do
6. [Fees](guide/fees.md): what a payment costs, and who gets it
7. [Networks](guide/networks.md): where PQ0X works, with the exchanges and the addresses of tokens
8. [Limits and risks](guide/limits.md): what can go wrong, and what PQ0X does not do
9. [For developers](guide/developers.md): signatures, payment requests, the contract

These nine are the documentation on the website. `tools/make_site.py` makes its pages from `guide/`, and `tools/pictures.py` takes the pictures anew from the wallet.

[The wallet program](TERMINAL.md) does the same in a terminal.

## For reviewers and auditors

- [The whitepaper](../paper/PQ0X-whitepaper.pdf): the design, the signature checker, measurements and proofs. [Its source and its data](../paper/README.md)
- [The protocol](PROTOCOL.md): addresses, digests, functions, the service fee, formats
- [Security](SECURITY.md): what each key and each party can do, assumptions, things to know, and what was checked
- [Proofs and long random tests](../tests/deep/README.md): 19 statements about the contract, and the trial on the nodes of the real networks
- [What was tested](TESTED.md): the last complete run, with every version that took part
