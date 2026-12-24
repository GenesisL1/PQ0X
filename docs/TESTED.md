# What was tested

Written by `tools/release.py` on 24 December 2026 for PQ0X 0.15.2-alpha, contract version 0.15. **375 tests, 0 failed, 0 skipped.** The contracts, the pages and the website were built again before that and are the same, byte for byte.

All of this is the work of the author of the code, and no audit. [What else was checked](SECURITY.md#what-was-checked).

| Took part | Version |
|---|---|
| Python | 3.13.18 |
| System | Linux x86_64 |
| eth-tester | 0.14.0b1 |
| py-evm | 0.12.1b1 |
| playwright | 1.66.1 |
| solc | 0.8.26+commit.8a97fa7a |
| anvil | 1.7.1 |
| Chromium | 158.0.8127.107 |

| Tests in | Number | Seconds |
|---|---:|---:|
| `tests/test_activity.py` | 14 | 286 |
| `tests/test_address.py` | 14 | 68 |
| `tests/test_chain.py` | 25 | 10 |
| `tests/test_checker.py` | 9 | 448 |
| `tests/test_cli.py` | 36 | 753 |
| `tests/test_crypto.py` | 7 | 20 |
| `tests/test_fee.py` | 36 | 544 |
| `tests/test_guide.py` | 8 | 2 |
| `tests/test_keys.py` | 14 | 481 |
| `tests/test_license.py` | 5 | 0 |
| `tests/test_limits.py` | 15 | 389 |
| `tests/test_messages.py` | 8 | 47 |
| `tests/test_page.py` | 17 | 135 |
| `tests/test_pages.py` | 2 | 2 |
| `tests/test_prices.py` | 6 | 163 |
| `tests/test_recovery.py` | 11 | 464 |
| `tests/test_restored.py` | 16 | 352 |
| `tests/test_site.py` | 18 | 64 |
| `tests/test_spend.py` | 25 | 360 |
| `tests/test_stats.py` | 18 | 141 |
| `tests/test_swap.py` | 20 | 236 |
| `tests/test_wallet.py` | 36 | 656 |
| `tests/test_words.py` | 15 | 6 |

| Page | SHA-256 |
|---|---|
| `PQ0X-v0.15.2-alpha-privacy.html` | `6852edd7557faaf21a7047bd5fa34f987e3ca38487fb0d717b62c6e0f932a218` |
| `PQ0X-v0.15.2-alpha-wallet.html` | `fa9ad99bdcd9567ff5abd84e4e8e28c0415083dec6bc798edb5589324339c494` |
