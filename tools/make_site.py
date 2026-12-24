#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Make the public website: the wallet, its documentation, the smart contracts, the terms and the privacy policy, and nothing else of this package.

    python3 tools/make_site.py --creator 0x...        writes site/ for https://pq0x.com. New wallets belong to the PQ0X of this creator
    python3 tools/make_site.py                        the same without a creator: nobody can make a wallet yet
    python3 tools/make_site.py --domain example.org   for another address
    python3 tools/make_site.py --host own             the privacy policy says who runs the server: github, cloudflare, own or ipfs
    python3 tools/make_site.py --code https://...     every page leads to the public repository with the whole source code
    python3 tools/make_site.py --check                compares the folder with what these files give
    python3 tools/make_site.py --live                 compares what visitors of the website get with the folder

page/installations.json lists where one creator has installed PQ0X. The page about the contracts of this creator's website shows it.
stats.json belongs to the website and not to this package: a list with which the page Stats begins. It stays as it is.

The folder has only what this program puts there. A file that does not belong to it is named, and then this ends with an error.
"""
import argparse
import base64
import hashlib
import html
import json
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import guide as G  # noqa: E402
import ipfs  # noqa: E402
import make_page as M  # noqa: E402
from pq0x.abi import checksum  # noqa: E402

HERE = M.HERE / "site"
COMPANY = "Decentralized Science Labs LLC"
LIST = "stats.json"         # what the owner of the website puts there stays
CREATOR = re.compile(r'(<meta name="pq0x-creator" content=")([^"]*)"')
# Runs before anything is drawn: who has a wallet here does not see the start page first, and dark stays dark.
EARLY = ('try{const s=JSON.parse(localStorage.getItem("pq0x-wallet-%s"))??{},e=document.documentElement;if(s.theme==="dark")e.dataset.theme="dark";'
         'if(Object.keys(s.wallets??{}).length||s.current?.watch)e.classList.add("own")}catch{}' % M.PROTOCOL)
read = lambda *path: M.ROOT.joinpath(*path).read_text(encoding="utf-8")
e = lambda text: html.escape(text, quote=True)


def head(site, name, title, text, data, more=""):
    """What search engines and link previews read. A browser loads nothing of it but the icon."""
    address, picture, base = site + name, site + "preview.png", "../" * name.count("/")
    lines = [f'<link rel="canonical" href="{address}">', '<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1">', '<meta name="application-name" content="PQ0X">', '<meta name="apple-mobile-web-app-title" content="PQ0X">']
    shown = {"og:type": "website", "og:site_name": "PQ0X", "og:locale": "en_US", "og:url": address, "og:title": title, "og:description": text, "og:image": picture, "og:image:type": "image/png", "og:image:width": "1200", "og:image:height": "630", "og:image:alt": "PQ0X, the post quantum, non-custodial web3 wallet"}
    lines += [f'<meta property="{k}" content="{e(v)}">' for k, v in shown.items()]
    lines += [f'<meta name="{k}" content="{e(v)}">' for k, v in {"twitter:card": "summary_large_image", "twitter:title": title, "twitter:description": text, "twitter:image": picture, "twitter:image:alt": shown["og:image:alt"]}.items()]
    lines += [f'<link rel="icon" href="{base}favicon.ico" sizes="48x48">', f'<link rel="apple-touch-icon" href="{base}apple-touch-icon.png">']
    graph = json.dumps({"@context": "https://schema.org", "@graph": data}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return "\n" + "\n".join(lines) + f'\n<script type="application/ld+json">{graph}</script>' + more


def known(site, home):
    """The same facts for machines."""
    company = {"@type": "Organization", "@id": site + "#company", "name": COMPANY, "url": site, "logo": {"@type": "ImageObject", "url": site + "icon-512.png", "width": 512, "height": 512}}
    return company, [
        company,
        {"@type": "WebSite", "@id": site + "#website", "url": site, "name": "PQ0X", "alternateName": ["PQ0X wallet", "pq0x.com"], "description": home["description"], "inLanguage": "en", "publisher": {"@id": company["@id"]}},
        {"@type": "WebApplication", "@id": site + "#wallet", "name": "PQ0X", "url": site, "description": home["pitch"], "applicationCategory": "FinanceApplication", "applicationSubCategory": "Non-custodial web3 wallet", "operatingSystem": "Any", "browserRequirements": "Requires JavaScript",
         "softwareVersion": M.__version__.replace("-", " "), "image": site + "preview.png", "isAccessibleForFree": True, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}, "featureList": [t for t, _ in home["points"]], "license": site + "LICENSE.md", "publisher": {"@id": company["@id"]}},
        {"@type": "FAQPage", "@id": site + "#questions", "url": site, "isPartOf": {"@id": site + "#website"}, "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in home["questions"]]},
    ]


def about(site, company, name, title, text, kind="WebPage", trail=(), **more):
    """A page for machines. `trail` has the (name, address) of what stands between it and the wallet, and the name of the page itself at its end."""
    trail = trail or [(title.split(":")[0].removeprefix("PQ0X ").capitalize(), name)]
    return [company, {"@type": kind, "@id": site + name, "url": site + name, "name": title, "description": text, "inLanguage": "en", "isPartOf": {"@type": "WebSite", "@id": site + "#website", "name": "PQ0X", "url": site}, "publisher": {"@id": company["@id"]}, **more},
            {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": site + at} for i, (n, at) in enumerate([("PQ0X", ""), *trail])]}]


def nets():
    return [r for r in M.listed() if "stop" not in r and not r.get("test")]


def coin(row):
    return f'<img class="coin" alt="" src="data:image/svg+xml,{urllib.parse.quote((M.HERE / "icons" / (row["icon"] + ".svg")).read_text().strip(), safe=SAFE)}">'


SAFE = "!'()*-._~"          # what encodeURIComponent leaves as it is
SHORT = {"BNB Smart Chain": "BNB Chain", "Polygon PoS": "Polygon", "Avalanche C-Chain": "Avalanche"}


NOT_YET = "<p class=\"soon\">PQ0X is not installed on any network yet. Look around. You can make a wallet here as soon as it is.</p>"


def start(creator):
    """The first view of the wallet, exactly as its script draws it. tests/test_site.py compares the two."""
    ui, rows = read("page", "shared", "ui.js"), nets()
    large = re.findall(r'"(M[^"]+Z)"', ui[ui.index("large: ["):ui.index("small: [")])
    right = re.search(r"right: '(<path[^']+)'", ui)[1].replace("/>", "></path>")
    drawn = "".join(f'<path class="{"o" if i < 3 else "x"} on" style="--i:{i}" d="{d}"></path>' for i, d in enumerate(large))
    return (f'<div class="intro" data-networks="{len(rows)}"><div class="art" aria-hidden="true"><svg class="mark placed" viewBox="6.5 6.5 87 87" aria-hidden="true">{drawn}</svg></div>'
            '<div class="words-side"><h1>Post quantum <span class="kind">Non-custodial web3 wallet</span></h1><p class="pitch">Your keys – your coins. <strong>Make any asset on any EVM quantum secure right now, without waiting for a network update.</strong></p>'
            '<div class="start"><button type="button" class="btn main" id="create">Create wallet</button><button type="button" id="restore" class="btn ">Restore</button></div>' + ("" if creator else NOT_YET) +
            '<div class="row"><button type="button" class="link">Watch an address</button><button type="button" class="link">How it works</button></div>'
            f'<button type="button" class="strip"><span class="coins" aria-hidden="true">{"".join(map(coin, rows[:9]))}</span>{len(rows)} networks<svg class="i " viewBox="0 0 24 24" aria-hidden="true">{right}</svg></button></div></div>')


def below(home):
    """What stands below the start page."""
    down = '<svg class="i down" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9.5 6 6 6-6"></path></svg>'
    return ('\n<div class="page" id="about">\n<section><h2>Post quantum security for what you own</h2><div class="points-two">' + "".join(f"<div><h3>{e(t)}</h3><p>{e(p)}</p></div>" for t, p in home["points"])
            + '</div></section>\n<section><h2>Networks</h2><ul class="places">' + "".join(f'<li>{coin(r)}<span>{e(SHORT.get(r["name"], r["name"]))}</span></li>' for r in nets())
            + '</ul></section>\n<section><div><h2>Questions</h2><a href="docs/index.html">Read the documentation</a></div><div class="asks">' + "".join(f'<details class="fold"{" open" if not i else ""}><summary>{e(q)}{down}</summary><p>{e(a)}</p></details>' for i, (q, a) in enumerate(home["questions"])) + "</div></section>\n</div>")


def wallet(site, home, creator, kept, code):
    """The wallet page of the website. `kept` are the numbers of other contracts whose pages are on the website too."""
    fill = {
        "ORIGIN": f"This is the wallet of {site} and Run locally saves it as a file of your own.", "TITLE": home["title"], "DESCRIPTION": e(home["description"]), "IMAGES": "'self' ",
        "HEAD": head(site, "", home["share"], home["pitch"], known(site, home)[1], f"\n<script>{EARLY}</script>"), "STYLE": read("page", "shared", "page.css").strip() + "\n" + read("page", "site", "site.css").strip(), "START": start(creator), "ABOUT": below(home),
        "FOOT": '<a href="docs/index.html" target="_blank" rel="noopener">Documentation</a><a href="stats.html" target="_blank" rel="noopener">Stats</a><a href="whitepaper.pdf" target="_blank" rel="noopener">Whitepaper</a><a href="contracts.html" target="_blank" rel="noopener">Smart contracts</a>' + source(code) + '<a href="terms.html" id="terms">Terms</a><a href="privacy.html" id="privacy">Privacy</a>',
    }
    page = M.wallet(fill, site=site, **({"kept": kept} if kept else {}))
    page = page.replace("script-src 'sha256-", f"script-src '{M.hash_of(EARLY)}' 'sha256-", 1)
    return CREATOR.sub(lambda m: f'{m[1]}{creator}"', page, count=1)


def plain(name, title, text, body, site, data, kind="doc", mono=False, lost=False, run=None):
    """A page that is just text. `run` is a script with what it has to know, for a page that asks the networks."""
    font = lambda n: base64.b64encode((M.HERE / f"{n}.woff2").read_bytes()).decode()
    base = "/" if lost else "../" * name.count("/")
    page = M.filled(read("page", "site", "page.html"), {
        "ICON": urllib.parse.quote((M.HERE / "icon.svg").read_text().strip()), "FONT": font("geist"), "MONO": f'@font-face{{font-family:"Geist Mono";font-weight:100 900;font-display:swap;src:url(data:font/woff2;base64,{font("geist-mono")}) format("woff2")}}\n' if mono else "",
        "STYLE": read("page", "shared", "page.css").strip() + "\n" + read("page", "site", "site.css").strip(), "LABEL": M.__version__.replace("-", " "), "KIND": kind, "TITLE": e(title), "DESCRIPTION": e(text),
        "HEAD": '\n<meta name="robots" content="noindex">' if lost else head(site, name, title, text, data), "TEXT": body,
        "WHAT": "One file with its script inside. It asks the nodes of the networks, and nothing is loaded from another site." if run else "One file without any script, and nothing is loaded from another site.",
        "POLICY": f"script-src '{M.hash_of(run[0])}'; connect-src 'self' https: http://localhost:* http://127.0.0.1:*" if run else "connect-src 'self'",
        "END": f'\n<div id="toast" role="status" popover="manual" hidden></div>\n<script type="application/json" id="data">{run[1]}</script>\n<script>{run[0]}</script>' if run else "",
    }, "page/site/page.html")
    return page.replace("{{HOME}}", "/" if lost else base + "index.html").replace("{{BASE}}", base)


def solidity(code):
    """Solidity for reading: comments are grey."""
    return re.sub(r"(/\*.*?\*/|//[^\n]*)", r"<i>\1</i>", e(code).replace("&#x27;", "'").replace("&quot;", '"'), flags=re.S)


CODE = re.compile(r'The whole source code is at <a href="([^"]+)"')


def repository(text):
    """An address such as https://github.com/somebody/pq0x, or nothing."""
    if text and not re.fullmatch(r"https://[a-z0-9.-]+(/[\w.-]+)+", text):
        raise argparse.ArgumentTypeError(f"{text} is not the address of a repository. It looks like https://github.com/somebody/pq0x")
    return text


def source(code):
    """The link to it at the bottom of every page."""
    return f'<a href="{e(code)}" target="_blank" rel="noopener noreferrer">{"GitHub" if code.startswith("https://github.com/") else "Source code"}</a>' if code else ""


def installed(creator):
    """Where this creator has installed PQ0X, by page/installations.json: [(the network, the block, the transaction)]"""
    said = json.loads(read("page", "installations.json"))
    nets = {r["id"]: r for r in M.listed()}
    return [(nets[x["id"]], x["block"], x["transaction"]) for x in said["networks"]] if creator and creator == said["creator"] else []


def whole(code):
    """The sentence about the public repository, in Markdown."""
    return f"The whole source code is at [{code.split('://', 1)[1]}]({code}): the contracts, the wallet, the documentation, the tests, the paper with its measurements, and the tool that makes this website." if code else ""


def contracts(site, company, creator, code):
    title, text = "PQ0X smart contracts: post quantum signatures for any EVM", "The Solidity source of PQ0X: a non-custodial wallet contract and an SLH-DSA-SHA2-128s (FIPS 205) signature verifier that runs on every EVM network."
    kernel, checker = M.N.artifact("PQ0X"), M.N.artifact("SLHDSA128sVerifier")
    facts = [("PQ0X, the code that creates it (keccak256)", M.x(M.keccak256(M.to_bytes(kernel["bytecode"])))), ("The signature checker, its code on chain (keccak256)", M.x(M.keccak256(M.to_bytes(checker["runtime"]))))]
    if creator:
        at = M.N.Installation(creator)
        facts = [("PQ0X, on every network", at.kernel), ("The signature checker, on every network", at.checker), *facts]
    listed = '<div class="hashes">' + "".join(f"<div>{e(k)}<br><code>{v}</code></div>" for k, v in facts) + "</div>"
    where = [f'<li>{coin(n)}<a href="{n["explorer"]}/address/{at.kernel}" target="_blank" rel="noopener noreferrer">{e(SHORT.get(n["name"], n["name"]).replace(" network)", ")"))}</a></li>' for n, *_ in installed(creator)]
    there = '<h2>Where it is installed</h2>\n<p>Each name leads to PQ0X on the explorer of that network.</p>\n<ul class="places">' + "".join(where) + "</ul>" if where else ""
    body = M.written(read("page", "site", "contracts.md")).replace("<p>{{HASHES}}</p>", listed).replace("<p>{{INSTALLED}}</p>\n", there + "\n" if there else "")
    for name in ("PQ0X.sol", "SLHDSA128s.sol"):
        body += f'\n<details class="source"><summary><span>{name}</span><svg class="i down" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9.5 6 6 6-6"/></svg></summary><pre tabindex="0">{solidity(read("src", name))}</pre></details>'
    body += '\n<p>As files: <a href="contracts/PQ0X.sol">PQ0X.sol</a>, <a href="contracts/SLHDSA128s.sol">SLHDSA128s.sol</a>, <a href="contracts/PQ0X.abi.json">PQ0X.abi.json</a>, <a href="contracts/standard-input.json">standard-input.json</a>. They are under the <a href="https://polyformproject.org/licenses/noncommercial/1.0.0" rel="noopener noreferrer">PolyForm Noncommercial License 1.0.0</a>: personal and other noncommercial use is allowed.</p>'
    body += "\n" + M.written(whole(code)) if code else ""
    return plain("contracts.html", title, text, body, site, about(site, company, "contracts.html", title, text, "TechArticle", headline=title, image=site + "preview.png", author={"@id": company["@id"]},
                 about={"@type": "SoftwareSourceCode", "name": "PQ0X smart contracts", "programmingLanguage": "Solidity", "license": "https://polyformproject.org/licenses/noncommercial/1.0.0", "author": {"@id": company["@id"]}, "codeRepository": code or site + "contracts/PQ0X.sol"}), mono=True)


def stats(site, company, creator):
    title, text = "PQ0X stats: wallets and funds on every network", "How many PQ0X wallets are active on each network, and what they hold together. The page reads it from the networks themselves, without a server and without a tracker."
    names = [SHORT.get(r["name"], r["name"]) for r in nets()]
    body = ('<div class="spread"><h1>PQ0X stats</h1><span id="again"></span></div>\n<p>How many wallets are active on each network, and what they hold together. A wallet counts once on every network where it is active. Funds are the coins and the listed tokens.</p>\n'
            + ('<div id="stats"><p class="quiet">Asking the networks…</p></div>\n<noscript><p class="note warn">This page needs JavaScript to ask the networks.</p></noscript>' if creator else NOT_YET)
            + f'\n<h2>What is counted</h2>\n<p>The number of wallets comes from the network itself and is exact. Whoever uses a wallet on three networks is in the sum three times. Funds are the coin of the network and the tokens that the wallet knows by itself, such as USDC, WETH and wL1. Other tokens, NFTs and what is in the gas accounts are not in it. Sepolia is a test network and not in the sums.</p>'
            f'\n<p>All balances of a network are from one block, which its row shows when you press it. Each network has its own block, so what is on its way between two networks at that moment can be missing or be there twice. Whatever the page could not read or could not find a price for is named, and the sum then says “at least”.</p>'
            f'\n<h2>Who is asked</h2>\n<p>The public nodes of {", ".join(names[:-1])} and {names[-1]}, straight from your browser. There is no server of PQ0X and no tracker. CoinGecko gives prices, and only after you press <strong>In dollars</strong>. From then on new amounts come with new prices. <a href="docs/networks.html#stats">More about the stats</a></p>')
    return plain("stats.html", title, text, body, site, about(site, company, "stats.html", title, text), kind="doc stats", mono=True, run=M.stats(site, M.N.Installation(creator).kernel) if creator else None)


def documentation(site, company):
    """The pages of docs/guide/. GitHub Pages shows docs/index.html at docs/, so that is its address."""
    out = {}
    for p in G.PAGES:
        file, at = f'docs/{p["file"]}.html', "docs/" if p["file"] == "index" else f'docs/{p["file"]}.html'
        body, trail = G.page(p), [("Documentation", "docs/")] + ([(p["name"], at)] if at != "docs/" else [])
        out[file] = plain(at, p["title"], p["text"], body, site, about(site, company, at, p["title"], p["text"], "TechArticle", trail, headline=p["title"], image=site + "preview.png", author={"@id": company["@id"]}), kind="docs", mono="<code>" in body)
    return {**out, **G.pictures()}


# What the privacy policy says about the server of the website.
ANY_HOST = "The policy at pq0x.com names the one who runs its server."
HOSTS = {"github": "For this website that is GitHub, which logs the IP addresses of visitors for security.", "cloudflare": "For this website that is Cloudflare, which sees the IP addresses of visitors and can log them for security.",
         "own": f"For this website that is {COMPANY}. Its server keeps no log of visitors.",
         "ipfs": "For this copy in IPFS that is the gateway you have opened it with, which can log the IP addresses of visitors. With a program for IPFS on your own device there is none, but other computers in that network see that yours asks for these files."}
# The page of an earlier contract, for the wallets that belong to it, in a folder that has the number of the contract. The new page leads people there.
EARLIER = re.compile(r"\d+(\.\d+)+/index\.html")
earlier = lambda folder: sorted(name for name in (f.relative_to(folder).as_posix() for f in folder.glob("*/index.html")) if EARLIER.fullmatch(name))  # noqa: E731


def live(url, folder):
    """Do visitors get exactly the files of this folder? Somebody who has got into the server would show here, and so would a host that adds something of its own."""
    names, bad = [line.split("  ", 1)[1] for line in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines()], []
    for name in [*names, "SHA256SUMS", *(n for n in earlier(folder) if n not in names)]:
        if name in ("CNAME", "_headers", "_redirects") or name.startswith("."):   # for the host, and not for visitors
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(url + urllib.parse.quote(name), headers={"User-Agent": "PQ0X make_site.py", "Cache-Control": "no-cache"}), timeout=60) as reply:
                got = reply.read()
        except (urllib.error.URLError, OSError) as e:
            bad.append(f"{name}: {e}")
            continue
        if got != (folder / name).read_bytes():
            bad.append(f"{name}: the website gives something else")
    if bad:
        sys.exit("\n".join([f"{url} is not what this folder has.", *bad]))
    print(f"{url} gives exactly the files of {folder.name}/")


def files(domain, creator="", host="github", others=None, code=""):
    """Every file of the website: its name and its bytes. `others` are the pages of earlier contracts that are there too, in the same form. They stay as they are, and the list of the sums has them. `code` is the address of the public repository."""
    others = others or {}
    site, home = f"https://{domain}/", json.loads(read("page", "site", "home.json"))
    company = known(site, home)[0]
    copy = lambda *path: M.ROOT.joinpath(*path).read_bytes()
    terms, policy = ("PQ0X terms of service", "The terms for using PQ0X, the post quantum, non-custodial web3 wallet by Decentralized Science Labs LLC."), ("PQ0X privacy policy: no tracking at all", "PQ0X does not track you at all: no analytics, no cookies, no sign-up. Your keys never leave your device.")
    text = lambda name, title, says, file: plain(name, title, says, M.written(read(file)), site, about(site, company, name, title, says))
    out = {
        "index.html": wallet(site, home, creator, [name.split("/")[0] for name in others], code), "contracts.html": contracts(site, company, creator, code), "terms.html": text("terms.html", *terms, "TERMS.md"), "privacy.html": text("privacy.html", *policy, "PRIVACY.md").replace(ANY_HOST, HOSTS[host]),
        **documentation(site, company), "stats.html": stats(site, company, creator),
        "404.html": plain("404.html", "PQ0X: page not found", "There is no page at this address.", '<h1>There is no page here</h1><a class="btn main" href="/">Open the wallet</a>', site, [], kind="lost", lost=True),
        "contracts/PQ0X.sol": copy("src", "PQ0X.sol"), "contracts/SLHDSA128s.sol": copy("src", "SLHDSA128s.sol"), "contracts/standard-input.json": copy("build", "standard-input.json"),
        "contracts/PQ0X.abi.json": json.dumps(M.N.artifact("PQ0X")["abi"], separators=(",", ":")) + "\n",
        "CNAME": domain + "\n",                                                  # GitHub Pages: the address of the site
        "robots.txt": f"User-agent: *\nAllow: /\n\nSitemap: {site}sitemap.xml\n",
        "sitemap.xml": '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{site}{n}</loc></url>\n" for n in ("", *("docs/" if p["file"] == "index" else f'docs/{p["file"]}.html' for p in G.PAGES), "stats.html", "contracts.html", "terms.html", "privacy.html", "whitepaper.pdf")) + "</urlset>\n",
        "README.md": read("page", "site", "README.md").replace("{{DOMAIN}}", domain).replace("{{LABEL}}", M.__version__.replace("-", " ")).replace("{{CODE}}", f"{whole(code)}\n\n" if code else ""),
        "LICENSE.md": copy("LICENSE.md"), "THIRD_PARTY_NOTICES.md": M.document("wallet", "notices") + "\n", "geist-LICENSE.txt": copy("page", "geist-LICENSE.txt"),
        "favicon.ico": copy("brand", "favicon.ico"), "apple-touch-icon.png": copy("brand", "PQ0X-icon-square-180.png"), "icon-512.png": copy("brand", "PQ0X-icon-512.png"), "preview.png": copy("brand", "PQ0X-preview.png"), "whitepaper.pdf": copy("paper", "PQ0X-whitepaper.pdf"),
    }
    if host == "github":                                                         # GitHub Pages: publish the files as they are. No other place needs it, and IPFS leaves hidden files out
        out[".nojekyll"] = ""
    if host == "cloudflare":                                                     # what a server of one's own has in its settings
        out["_headers"] = "/*\n  Content-Security-Policy: frame-ancestors 'none'\n  Referrer-Policy: no-referrer\n"
    if host == "ipfs":                                                           # what a gateway shows for an address that is not there
        out["_redirects"] = "/* /404.html 404\n"
    out = {name: body if isinstance(body, bytes) else body.replace("{{SOURCE}}", source(code)).encode() for name, body in out.items()}
    return {**out, LIST: b"{}\n", "SHA256SUMS": "".join(f"{hashlib.sha256(body).hexdigest()}  {name}\n" for name, body in sorted({**others, **out}.items())).encode()}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--domain", help="the address of the website (pq0x.com)")
    p.add_argument("--creator", help="whose PQ0X every new wallet belongs to")
    p.add_argument("--to", type=pathlib.Path, default=M.ROOT / "site", help="the folder (site/)")
    p.add_argument("--host", choices=list(HOSTS), help="who runs the server, for the privacy policy (github)")
    p.add_argument("--code", type=repository, help="the address of the public repository with the source code")
    p.add_argument("--check", action="store_true", help="compare instead of writing")
    p.add_argument("--live", nargs="?", const="", metavar="URL", help="compare what visitors get with the folder")
    a = p.parse_args()
    kept = lambda name: (a.to / name).read_text(encoding="utf-8") if (a.to / name).exists() else ""
    # What was chosen the last time stays, unless something else is said now.
    domain = (a.domain or kept("CNAME").strip() or "pq0x.com").lower()
    if not re.fullmatch(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z0-9-]*[a-z][a-z0-9-]*", domain):
        sys.exit(f"{domain} is not an address for a website. It looks like pq0x.com, without https://")
    creator = a.creator if a.creator is not None else (CREATOR.search(kept("index.html")) or ["", "", ""])[2]
    if creator and (not re.fullmatch(r"0x[0-9a-fA-F]{40}", creator) or creator not in (checksum(creator), creator.lower())):
        sys.exit("The creator is not a correct address. It has 0x and 40 more characters")
    if a.live is not None:
        return live((a.live or f"https://{domain}").rstrip("/") + "/", a.to)
    host = a.host or next((h for h, says in HOSTS.items() if says in kept("privacy.html")), "github")
    code = a.code if a.code is not None else (CODE.search(kept("contracts.html")) or ["", ""])[1]
    made = files(domain, checksum(creator) if creator else "", host, {name: (a.to / name).read_bytes() for name in earlier(a.to)}, code)
    there = {str(f.relative_to(a.to)).replace("\\", "/") for f in a.to.rglob("*") if f.is_file() and ".git" not in f.relative_to(a.to).parts} if a.to.exists() else set()
    there = {name for name in there if not EARLIER.fullmatch(name)}
    if a.check:
        for name in sorted(there | set(made)):
            if name not in made:
                sys.exit(f"{name} does not belong to the website")
            if name not in there or name != LIST and (a.to / name).read_bytes() != made[name]:
                sys.exit(f"{name} is not what these files give")
        print(f"{a.to.name}/ is exactly what these files give, for https://{domain}")
        return
    for name in there & {"_headers", "_redirects", ".nojekyll"} - set(made):       # for another host
        (a.to / name).unlink()
        there.remove(name)
    for name, body in made.items():
        if name == LIST and name in there:
            continue
        (a.to / name).parent.mkdir(parents=True, exist_ok=True)
        (a.to / name).write_bytes(body)
    if there - set(made):
        sys.exit(f"{', '.join(sorted(there - set(made)))}: does not belong to the website. Take it out of {a.to} before you put the folder online")
    print(f"Wrote {len(made)} files to {a.to}, for https://{domain}. The privacy policy says who runs the server: {host}")
    if host == "ipfs":
        print(f"Its address in IPFS: {ipfs.text(ipfs.Folder(a.to).root)}")
    print(f"New wallets belong to the PQ0X of {checksum(creator)}" if creator else "No creator is set, so nobody can make a wallet there yet. Once PQ0X is installed: python3 tools/make_site.py --creator 0x...")


if __name__ == "__main__":
    main()
