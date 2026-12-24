# Code by others, for the tests only

`PancakeFactory.sol` is the source of PancakeSwap's v2 factory and pair as verified on BscScan for `0xcA143Ce32Fe78f1f7019d7d551a6402fC5350c73` on BNB Chain, with its line endings as `\n`. BscScan gives its license as MIT; it is a fork of Uniswap's v2 core. Its SHA-256 is `81452a1144bd9a2c4a6ab97230851be6f95b4a846ebb2d7b75ff49f5477c7f41`.

PancakeSwap publishes no repository or package with this code, so the tests keep this copy. `tools/swap_fixtures.py` compiles it as BscScan did, with solc 0.5.16 and no optimizer. The pair keeps 0.25% of what goes in, like the pairs on BNB Chain and Base, but its metadata differs from theirs, so its init code hash does too. The tests tell the router and the page the hash of this copy. None of it is part of PQ0X.
