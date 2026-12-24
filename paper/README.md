# The paper

**[PQ0X: Post Quantum Authorization for Non-Custodial Wallets on Unmodified EVM Networks](PQ0X-whitepaper.pdf)**

Decentralized Science Labs LLC, 24 December 2026. A preprint, not peer reviewed.

It describes the contract, the check of SLH-DSA signatures in the EVM and the wallet, gives reasons for their security, and measures what they cost. The security audit is still to come.

| | |
|---|---|
| [`PQ0X-whitepaper.pdf`](PQ0X-whitepaper.pdf) | the paper. The same file is at https://pq0x.com/whitepaper.pdf |
| `tex/` | its LaTeX source. `pdflatex paper.tex` in this folder makes it again. Run it twice |
| [`measurements/`](measurements/README.md) | the scripts, the 1,000 signatures and the results behind its numbers, and how to repeat them. The installations on the public networks are there too |

## Cite it

```bibtex
@techreport{pq0x,
  title       = {{PQ0X}: Post Quantum Authorization for Non-Custodial Wallets on Unmodified {EVM} Networks},
  author      = {{Decentralized Science Labs LLC}},
  institution = {Decentralized Science Labs LLC},
  year        = {2026},
  month       = dec,
  url         = {https://pq0x.com/whitepaper.pdf}
}
```

© 2026 Decentralized Science Labs LLC. The paper and everything in this folder are under the [PolyForm Noncommercial License 1.0.0](../LICENSE.md).
