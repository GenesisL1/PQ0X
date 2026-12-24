#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Write the wallet page and the privacy policy, PQ0X-v*-wallet.html and -privacy.html. Each one is a single file that needs nothing else.

    python3 tools/make_page.py            write them
    python3 tools/make_page.py --check    compare them with what these files give, byte for byte

The wallet comes from page/wallet/ and page/shared/. Everything else comes from build/, pq0x/, page/networks.json and page/checks.json, so
the page cannot differ from them. The privacy policy comes from PRIVACY.md. Nothing in them is compressed and nothing depends on this computer,
so every version of Python writes the same bytes. Both ways show the SHA-256 of each page. A program named page_*.py next to this one can add
a page of its own.
"""
import argparse
import base64
import hashlib
import html
import importlib
import json
import pathlib
import re
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = ROOT / "page"
sys.path.insert(0, str(ROOT))
from pq0x import PROTOCOL, __version__, account as A, installation as N, keys, wallet as W  # noqa: E402
from pq0x.abi import to_bytes  # noqa: E402
from pq0x.keccak import keccak256  # noqa: E402

WALLET = ROOT / f"PQ0X-v{__version__}-wallet.html"
PRIVACY = ROOT / f"PQ0X-v{__version__}-privacy.html"
SHARED = ("core", "chain", "account", "browser", "qr", "ui", "secrets", "networks")
PARTS = {"wallet": ("app", "wallets", "views", "swap", "../stats/stats", "more")}
# 20 December 2026. The contract is not older than that, so the page Stats looks for no wallet in earlier blocks.
RELEASED = 1_797_724_800
# What the wallet page of this package has in the gaps of its template. tools/make_site.py makes the one for the website, with others.
PACKAGE = {
    "ORIGIN": f"Written by tools/make_page.py of the PQ0X {__version__} package from build/ and page/. The page for a website comes from tools/make_site.py.", "HEAD": "", "ABOUT": "", "IMAGES": "",
    "TITLE": "PQ0X: post quantum, non-custodial web3 wallet", "DESCRIPTION": "Post quantum, non-custodial web3 wallet. Your keys – your coins. Make any asset on any EVM quantum secure right now, without waiting for a network update.",
    "START": '<p class="quiet">The wallet starts here. If nothing else appears, this browser is too old for it.</p>',
    "FOOT": '<a href="https://pq0x.com/docs/" target="_blank" rel="noopener">Documentation</a><a href="https://pq0x.com/stats.html" target="_blank" rel="noopener">Stats</a><a href="https://pq0x.com/whitepaper.pdf" target="_blank" rel="noopener">Whitepaper</a><button type="button" id="terms">Terms</button><button type="button" id="privacy">Privacy</button>',
}
DOCUMENTS = {"legal": "LEGAL.md", "license": "LICENSE.md", "notices": "THIRD_PARTY_NOTICES.md", "privacy": "PRIVACY.md", "terms": "TERMS.md"}
# The examples of the fee calculator: the averages that tests/gas.py measures. docs/PROTOCOL.md and docs/guide/fees.md have the same ones. The wallet pays the gas of a payment back, and that is in it.
# COSTS_NEXT is what differs on a network with Ethereum's coming gas rules.
COSTS = {"open": 212_000, "coins": 989_000, "token": 998_000, "guarded": 1_912_000, "freeze": 927_000, "unfreeze": 1_824_000, "daily": 2_738_000, "unlisted": 1_990_000, "checker": 5_402_000}
COSTS_NEXT = {"open": 702_000, "unlisted": 2_490_000}
# Of these payments the wallet pays all back but this. The contract cannot see the way to its first line, and not the repayment itself. tests/test_spend.py measures it.
LEFT = {"coins": 20_000, "token": 20_000, "guarded": 22_000}
# The bytes of these transactions, for the networks that charge for data.
SIZES = {"open": 920, "coins": 8_770, "token": 8_870, "guarded": 16_640, "freeze": 8_230, "unfreeze": 16_490, "daily": 24_420, "unlisted": 16_700, "checker": 48_230}


def x(b):
    return "0x" + bytes(b).hex()


def packed(value):
    """JSON that can stand inside of a page."""
    return json.dumps(value, separators=(",", ":")).replace("<", "\\u003c")


def hash_of(script):
    """The browser runs only the script with this hash, so nothing that gets into the page later can run."""
    if "</script" in script.lower() or "<!--" in script:
        sys.exit("the script would end too early")
    return "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()


def filled(text, fill, name):
    """A template with its gaps filled. Each gap is there once."""
    for gap, value in fill.items():
        if text.count("{{" + gap + "}}") != 1:
            sys.exit(f"{name} must have {{{{{gap}}}}} once")
        text = text.replace("{{" + gap + "}}", value)
    return text


def tables():
    """The functions, errors and events of PQ0X as short lists."""
    i, out = A.PQ0X, {"functions": {}, "errors": {}, "events": {}}
    for name, (selector, types, results) in i.functions.items():
        out["functions"][name] = [x(selector), types, results]
    for selector, (name, types) in i.errors.items():
        out["errors"][selector.hex()] = [name, types]
    for topic, (name, inputs) in i.events.items():
        out["events"][x(topic)] = [name, [[f["name"], f["type"], f["indexed"]] for f in inputs]]
    return out


# The notices speak of the files of this package. In the wallet page they speak of the page.
IN_THE_WALLET = (
    ("The network icons in `page/icons/`, except", "The network icons, except"), ("The word list `pq0x/words.txt`, unchanged", "The word list of the backup keys, unchanged"),
    ("The fonts `page/geist.woff2` and `page/geist-mono.woff2`, reduced", "The fonts Geist and Geist Mono, reduced"), (", its text is in `page/geist-LICENSE.txt`", ", its text is at the end"),
    ("| The code of the deployer in `pq0x/installation.py`, unchanged | [Deterministic deployment proxy](https://github.com/Arachnid/deterministic-deployment-proxy) by Arachnid | [Unlicense](https://unlicense.org/) |\n", ""),
    ("| The exchanges in `tests/swaps.json`, for the tests on a local chain and in no page. `tools/swap_fixtures.py` names the exact sources and builds them again | Uniswap v2, v3, v4 (PoolManager, the liquidity helper of its tests, V4Quoter), QuoterV2 and the Universal Router 2.3.0 by Uniswap Labs, as published on npm; Multicall3 by Matt Solomon and others; Aerodrome's pools and Slipstream by Aerodrome Finance; the Universal Router of Velodrome Finance; PancakeSwap's v3 pools, factory and QuoterV2 and its Universal Router by PancakeSwap, with the libraries that it names | GPL-3.0-or-later (Uniswap v2, Uniswap's and Velodrome's Universal Routers, Aerodrome's pool), GPL-2.0-or-later (both QuoterV2, Slipstream, PancakeSwap's pools and Universal Router), BUSL-1.1 (Uniswap v3's factory, Uniswap v4's PoolManager, Aerodrome's pool factory), MIT (Multicall3, V4Quoter); the liquidity helper of Uniswap v4's tests is published in @uniswap/v4-core without a license of its own |\n| `tests/vendor/PancakeFactory.sol`, for the tests only | PancakeSwap's v2 factory and pair, as verified on BscScan, derived from Uniswap v2 | MIT as BscScan gives it; Uniswap v2 is GPL-3.0-or-later |\n", ""),
    ("The test signatures in `tests/vectors.json` and `page/checks.json`, selected and converted on 18 and 19 December 2026", "A test signature, converted on 19 December 2026"),
    (" Compilers and test tools that you install separately keep their own licenses. The package contains none of them.", ""),
    ("The signers in `pq0x/slh.py` and `page/shared/core.js` were written from the text of FIPS 205. No library is in the two pages.", "The signer in the page was written from the text of FIPS 205. No library is in it."),
)


# What a page changes in one of the texts, and which of them it does not bring along.
CHANGES, WITHOUT = {("wallet", "notices"): IN_THE_WALLET}, {}


def document(page, name):
    """One of the texts that a page brings along, as far as it is about that page."""
    text = (ROOT / DOCUMENTS[name]).read_text(encoding="utf-8").strip()
    for old, new in CHANGES.get((page, name), ()):
        if text.count(old) != 1:
            sys.exit(f"{DOCUMENTS[name]} must have this once: {old.strip()}")
        text = text.replace(old, new)
    return text


def read(folder, part):
    return (HERE / folder / f"{part}.js").read_text(encoding="utf-8").strip()


def listed():
    """Every network in page/networks.json, also those where PQ0X does not work, which say why."""
    return json.loads((HERE / "networks.json").read_text(encoding="utf-8"))


def nets():
    """The networks where PQ0X can be, and their icons."""
    rows = [r for r in listed() if "stop" not in r]
    return rows, {r["icon"]: (HERE / "icons" / f"{r['icon']}.svg").read_text().strip() for r in rows}


def stats(site, at):
    """The script of the website's page with the stats, and what it has to know: the parts of the wallet that ask networks and show things, without wallets and keys. `at` is the address of PQ0X."""
    script = '"use strict";\n' + "\n".join([read("shared", "core"), read("shared", "chain"), read("shared", "ui"), read("stats", "stats"), read("stats", "page")]) + "\n"
    rows, icons = nets()
    return script, packed({"page": "stats", "contract": PROTOCOL, "site": site, "at": at, "networks": rows, "icons": icons, "abi": {"functions": {}, "errors": {}, "events": {t: x for t, x in tables()["events"].items() if x[0] == "Activated"}}, **looking()})


def looking():
    """What the stats need to read many wallets with one question, and the day from which on there can be some."""
    return {"look": N.artifact("Look")["bytecode"], "released": RELEASED}


def page(name, data, fill):
    """A page: the parts that all share, its own parts, and what it has to know."""
    kernel, given, (rows, icons) = N.artifact("PQ0X"), json.loads((HERE / "checks.json").read_text()), nets()
    icon = lambda n: f'<svg class="i" viewBox="0 0 24 24" aria-hidden="true">{drawn[n]}</svg>'
    drawn = dict(re.findall(r"(\w+): '(<[^']+)'", read("shared", "ui")))
    script = '"use strict";\n' + "\n".join([*(read("shared", part) for part in SHARED), *(read(name, part) for part in PARTS[name])]) + "\n"
    data = {
        "page": name, "version": __version__, "contract": PROTOCOL, "networks": rows, "closed": {r["id"]: r["stop"] for r in listed() if "stop" in r},
        "icons": icons,
        "abi": tables(), "account": N.artifact("PQ0XAccount")["bytecode"], "deployer": x(N.DEPLOYER_HASH), "checker": x(keccak256(to_bytes(N.artifact("SLHDSA128sVerifier")["runtime"]))),
        "kernel": {"init": x(keccak256(to_bytes(kernel["bytecode"]))), "runtime": kernel["runtime"], "links": kernel["links"]}, "nist": {k: given[k] for k in ("key", "message", "context", "signature")}, "probe": N.PROBE,
        "words": " ".join(keys.WORDS), "docs": {n: document(name, n) for n in DOCUMENTS if n not in WITHOUT.get(name, ())}, "fontLicense": (HERE / "geist-LICENSE.txt").read_text(encoding="utf-8").strip(), **data,
    }
    template = (HERE / name / "template.html").read_text().replace("{{VERSION}}", __version__)
    for n in re.findall(r"\{\{I-(\w+)\}\}", template):
        template = template.replace("{{I-%s}}" % n, icon(n.lower()))
    fonts = {gap: base64.b64encode((HERE / f"{font}.woff2").read_bytes()).decode() for gap, font in (("FONT", "geist"), ("FONT-MONO", "geist-mono"))}
    return filled(template, {
        "SCRIPT-HASH": hash_of(script), "ICON": urllib.parse.quote((HERE / "icon.svg").read_text().strip()), **fonts, "STYLE": (HERE / "shared" / "page.css").read_text().strip(),
        "LABEL": __version__.replace("-", " "), **fill, "DATA": json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c"), "SCRIPT": script,
    }, f"page/{name}/template.html")


def wallet(fill=PACKAGE, **more):
    return page("wallet", {**more, **looking(), "costs": COSTS, "costsNext": COSTS_NEXT, "left": LEFT, "sizes": SIZES, "gas": {"overhead": W.OVERHEAD, "second": W.SECOND_SIGNATURE, "oneTransaction": W.ONE_TRANSACTION, "oneCheck": W.ONE_CHECK, "secondCheck": W.SECOND_CHECK, "feeLookup": W.FEE_LOOKUP, "feeDelivery": W.FEE_DELIVERY, "usual": W.USUAL}}, fill)


def written(text):
    """A document as HTML: headings, paragraphs, lists, and tables as lists."""
    def words(t):
        t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", html.escape(t.replace("\n", " "), quote=False))
        t = re.sub(r"\[([^\]]+)\]\((https://[^)]+)\)", r'<a href="\2" rel="noopener noreferrer">\1</a>', t)
        return re.sub(r"`([^`]+)`", r"<code>\1</code>", t)

    def block(b):
        lines = b.split("\n")
        if b.startswith("#"):
            n = len(b) - len(b.lstrip("#"))
            return f"<h{n}>{words(b[n:].strip())}</h{n}>"
        if b.startswith("- "):
            return '<ul class="dots">' + "".join(f"<li>{words(line[2:])}</li>" for line in lines) + "</ul>"
        if b.startswith("|"):
            table = [[c.strip() for c in line.split("|")[1:-1]] for line in lines[2:]]
            return '<ul class="parts">' + "".join(f"<li><strong>{words(first)}</strong>" + "".join(f"<div>{words(c)}</div>" for c in rest) + "</li>" for first, *rest in table) + "</ul>"
        return f"<p>{words(b)}</p>"
    return "\n".join(block(b) for b in text.strip().split("\n\n") if not b.startswith("©"))             # the pages have that at the bottom


def privacy():
    """PRIVACY.md as a page of its own, without any script."""
    return filled((HERE / "privacy" / "template.html").read_text(encoding="utf-8").replace("{{VERSION}}", __version__), {
        "ICON": urllib.parse.quote((HERE / "icon.svg").read_text().strip()), "FONT": base64.b64encode((HERE / "geist.woff2").read_bytes()).decode(),
        "STYLE": (HERE / "shared" / "page.css").read_text().strip(), "LABEL": __version__.replace("-", " "), "TEXT": written((ROOT / "PRIVACY.md").read_text(encoding="utf-8")), "WALLET": WALLET.name,
    }, "page/privacy/template.html")


def more():
    """The pages of other programs in this folder: [(file, what is in it)]"""
    return [found for f in sorted(pathlib.Path(__file__).resolve().parent.glob("page_*.py")) for found in importlib.import_module(f.stem).pages()]


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--check", action="store_true", help="compare instead of writing")
    check = p.parse_args().check
    for path, text in ((WALLET, wallet()), *more(), (PRIVACY, privacy())):
        raw = text.encode()
        if not check:
            path.write_bytes(raw)
        elif not path.exists() or path.read_bytes() != raw:
            sys.exit(f"{path.name} is not what these files give")
        print(f"{hashlib.sha256(raw).hexdigest()}  {path.name}, {len(raw):,} bytes{', exactly what these files give' * check}")


if __name__ == "__main__":
    main()
