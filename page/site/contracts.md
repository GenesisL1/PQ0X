# Smart contracts

PQ0X is two smart contracts, written in Solidity. Their source code is public, and it stands at the end of this page. Nobody can change them: there is no administrator, no upgrade and no way to run other code in their place.

| Contract | What it does |
|---|---|
| `PQ0X.sol` | The wallet. It holds the rules for paying, freezing, new keys and messages (ERC-1271). Every account is a tiny contract that runs this one. |
| `SLHDSA128s.sol` | The signature checker. It checks SLH-DSA-SHA2-128s (FIPS 205) with the SHA-256 that every EVM has. One check takes about 760,000 gas. |

## Who can do what

| Who | What |
|---|---|
| The daily key | Pays and signs messages. With the security level High it also needs one backup key. |
| One backup key | Freezes the wallet, and nothing else. That pauses payments and signatures. Permissions inside token contracts stay. |
| Two backup keys | Replace any key, start a frozen wallet again, and open it on a network that its address does not list. |
| Whoever gets the service fee | Can change it: at most 0.5% of a payment, or a price of up to 10 whole units of a token that the payer can choose instead, and nothing on GenesisL1. A change starts 24 hours later, and no payment takes more than its owner has signed, nor in another token. Can also name somebody else who gets it from then on. |
| Whoever installed PQ0X | Gets the service fee until somebody else is named for it. After that, no power is left. |
| Apps and tokens | An app gets what the wallet approves, and an approval covers at most what the wallet holds of the token when it is given. What is left of it can also take tokens that arrive later, until it is used up or taken back. No token gets a signature of the wallet, so no signed permit can take anything. |
| Everybody else | Can only look at the chain. |

## Check the code

The contracts are made with Solidity 0.8.26 through its IR, for the EVM version Paris. `standard-input.json` holds both sources with every setting. Give it to `solc --standard-json`, and you get exactly this code:

{{HASHES}}

The check of signatures gives the right answer for all 56 signatures that NIST publishes for it, 32 good and 24 bad ones. That is a test, and no certificate from NIST. **The security audit is still to come.**

{{INSTALLED}}

## Source code
