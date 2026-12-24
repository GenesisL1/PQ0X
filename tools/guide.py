# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The documentation of the website: docs/guide/*.md as pages without any script. tools/make_site.py calls this.

It knows as much Markdown as these files use: headings, paragraphs, lists, tables, code, notes (>), pictures and links.
page/site/docs.json has the order of the pages, and what search engines read about each."""
import html
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
FOLDER = ROOT / "docs" / "guide"
PAGES = json.loads((ROOT / "page" / "site" / "docs.json").read_text(encoding="utf-8"))
HOME = "https://pq0x.com/"                                    # how the files name the website. Its pages get links that work at any address
BESIDE = {"../../paper/PQ0X-whitepaper.pdf": "../whitepaper.pdf", "../../TERMS.md": "../terms.html", "../../PRIVACY.md": "../privacy.html"}
DOWN = '<svg class="i down" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9.5 6 6 6-6"/></svg>'
e = lambda text: html.escape(text, quote=True)


def anchor(title):
    """The name of a heading in a link, as GitHub makes it."""
    return re.sub(r"[^\w\- ]", "", re.sub(r"[`*]", "", title).lower()).strip().replace(" ", "-")


def lead(target):
    """Where a link of these files leads on the website."""
    file, _, part = target.partition("#")
    part = "#" + part if part else ""
    if target.startswith(HOME):
        return "../" + (file.removeprefix(HOME) or "index.html") + part
    if re.match("https?:", target) or not file:
        return target
    if file in BESIDE:
        return BESIDE[file] + part
    if file.removesuffix(".md") in {p["file"] for p in PAGES}:
        return file.removesuffix(".md") + ".html" + part
    raise SystemExit(f"docs/guide leads to {target}, which is not on the website")


def words(text):
    """What stands in a line: code, bold and links."""
    def rest(t):
        t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", html.escape(t, quote=False))
        return t
    def link(m):
        to = lead(m[2])
        return f'<a href="{e(to)}"{" rel=" + chr(34) + "noopener noreferrer" + chr(34) if to.startswith("http") else ""}>{m[1]}</a>'
    kept = []                                                 # code first, so that nothing in it is taken for something else
    t = re.sub(r"`([^`]+)`", lambda m: kept.append(m[1]) or f"\0{len(kept) - 1}\0", text)
    t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, rest(t))
    return re.sub("\0(\\d+)\0", lambda m: f"<code>{e(kept[int(m[1])])}</code>", t)


def size(raw):
    """The width and the height of a WebP picture, in points of the screen. The pictures have two dots for each."""
    kind, little = raw[12:16], lambda a, b: int.from_bytes(raw[a:b], "little")
    if raw[:4] != b"RIFF" or kind not in (b"VP8X", b"VP8 "):
        raise SystemExit("a picture is no ordinary WebP file")
    w, h = (little(24, 27) + 1, little(27, 30) + 1) if kind == b"VP8X" else (little(26, 28) & 0x3FFF, little(28, 30) & 0x3FFF)
    return w // 2, h // 2


def table(lines):
    cells = [[c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))] for line in lines]
    head, right = cells[0], [bool(re.fullmatch("-+:", c)) for c in cells[1]]
    head = [c.replace("Chain ID", "Chain\u00a0ID") for c in head]
    # A phone has no room for three columns of text. There each line becomes a block, and every cell but the first says what it is.
    wide, stack = len(head) > 3, len(head) == 3 and not any(right)
    more = lambda tag, i: (' class="n"' if right[i] else "") + (f' data-label="{e(head[i])}"' if stack and tag == "td" and i and head[i] else "")
    cell = lambda tag, i, c: f"<{tag}{more(tag, i)}>{words(c)}</{tag}>" if c or tag == "td" else "<td></td>"          # a head without words is none
    row = lambda tag, r: "<tr>" + "".join(cell(tag, i, c) for i, (c, _) in enumerate(zip(r, right, strict=True))) + "</tr>"
    return (f'<div class="table{" wide" if wide else " stack" if stack else ""}"{" tabindex=" + chr(34) + "0" + chr(34) if wide else ""}><table>' + (f'<thead>{row("th", head)}</thead>' if any(head) else "")
            + "<tbody>" + "".join(row("td", r) for r in cells[2:]) + "</tbody></table></div>")


def item(lines):
    """One point of a list. What is indented below its first line belongs to it."""
    inner = "\n".join(lines[1:])
    return f"<li>{words(lines[0])}{blocks(re.sub('^ {2,3}', '', inner, flags=re.M))[0] if inner.strip() else ''}</li>"


def blocks(text):
    """The HTML of a text, and its headings of the second level."""
    out, sections, lines, i = [], [], text.strip().split("\n"), 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            end = next(j for j in range(i + 1, len(lines)) if lines[j].startswith("```"))
            out.append(f'<pre tabindex="0"><code>{e(chr(10).join(lines[i + 1:end]))}</code></pre>')
            i = end + 1
        elif m := re.match(r"(#{1,3}) (.+)", line):
            level, name = len(m[1]), anchor(m[2])
            sections += [(name, re.sub(r"[`*]", "", m[2]))] * (level == 2)
            out.append(f"<h{level}{f' id={chr(34)}{name}{chr(34)}' if level > 1 else ''}>{words(m[2])}</h{level}>")
            i += 1
        elif m := re.fullmatch(r"!\[([^\]]+)\]\(([^)]+)\)", line):
            w, h = size((FOLDER / m[2]).read_bytes())
            out.append(f'<figure><img src="{e(m[2])}" alt="{e(m[1])}" width="{w}" height="{h}" loading="lazy"><figcaption aria-hidden="true">{words(m[1])}</figcaption></figure>')
            i += 1
        else:
            kind = next((k for k in (r"\|", "> ?", "- ", r"\d+\. ") if re.match(k, line)), None)
            if kind is None:
                out.append(f"<p>{words(line)}</p>")
                i += 1
                continue
            end = i + 1
            while end < len(lines) and (re.match(kind, lines[end]) or kind in ("- ", r"\d+\. ") and re.match(" {2,3}\\S", lines[end])):
                end += 1
            part = lines[i:end]
            if kind == r"\|":
                out.append(table(part))
            elif kind == "> ?":
                out.append(f'<div class="note warn">{blocks(chr(10).join(re.sub(kind, "", x, count=1) for x in part))[0]}</div>')
            else:
                starts = [j for j, x in enumerate(part) if re.match(kind, x)] + [len(part)]
                points = "".join(item([re.sub(kind, "", part[a], count=1), *part[a + 1:b]]) for a, b in zip(starts, starts[1:]))
                out.append(f'<ul class="dots">{points}</ul>' if kind == "- " else f'<ol class="numbers">{points}</ol>')
            i = end
    return "\n".join(out), sections


def menu(here, sections):
    """All pages, and the parts of this one."""
    inner = "".join(f'<li><a href="#{name}">{e(title)}</a></li>' for name, title in sections)
    return "<ul>" + "".join(f'<li><a href="{p["file"]}.html"' + (f' aria-current="page">{e(p["name"])}</a>' + (f"<ul>{inner}</ul>" if inner else "") if p is here else f'>{e(p["name"])}</a>') + "</li>" for p in PAGES) + "</ul>"


def page(p):
    """The body of one page."""
    text, sections = blocks((FOLDER / f'{p["file"]}.md').read_text(encoding="utf-8"))
    at, all_ = PAGES.index(p), menu(p, sections)
    turn = "".join(f'<a href="{x["file"]}.html" rel="{rel}"><small>{say}</small>{e(x["name"])}</a>' if x else "<span></span>"
                   for x, rel, say in ((PAGES[at - 1] if at else None, "prev", "Back"), (PAGES[at + 1] if at + 1 < len(PAGES) else None, "next", "Next")))
    # not <nav>, because the wallet's styles, which these pages share, make its bar out of that
    menu_ = lambda name, inside, say: f'<div class="{name}" role="navigation" aria-label="{say}">{inside}</div>'
    return (f'{menu_("toc", all_, "Documentation")}\n<article>\n<details class="pages"><summary><span>Documentation</span>{DOWN}</summary>{menu_("folded", all_, "All pages")}</details>\n'
            f'{text}\n{menu_("turn", turn, "Next to this page")}\n</article>')


def pictures():
    return {f"docs/pictures/{f.name}": f.read_bytes() for f in sorted((FOLDER / "pictures").glob("*.webp"))}
