#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The address of a folder in IPFS, and the folder as one file for whoever keeps it there. Needs Python alone and no network.

    python3 tools/ipfs.py site                    the address (CID), which follows from the bytes of every file
    python3 tools/ipfs.py site --car pq0x.car     and the whole folder in one file, for `ipfs dag import` or for a service that keeps files online
    python3 tools/ipfs.py --check pq0x.car        whether such a file is whole: every block has the number that it is asked for with, all blocks are there, and what comes out of them fits its own SHA256SUMS

The way from files to an address is the profile unixfs-v1-2025 of the IPFS standards (IPIP-499): pieces of 1 MiB, SHA-256, CID version 1. A file of up to 1 MiB is one piece, so its own address is nothing but its SHA-256 in
another alphabet. `ipfs add --recursive` gives the same address after `ipfs config profile apply unixfs-v1-2025`, with kubo 0.40 or later. Hidden files such as .nojekyll are left out, as it does.
"""
import argparse
import base64
import hashlib
import pathlib
import sys

PIECE, LINKS, RAW, NODE = 1 << 20, 1024, 0x55, 0x70


def number(n):
    """An unsigned number as a varint."""
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    return bytes(out) + bytes([n])


def field(n, value):
    """One field of a protocol buffer: a number, or bytes with their length."""
    return number(n << 3) + number(value) if isinstance(value, int) else number(n << 3 | 2) + number(len(value)) + value


def cid(kind, block):
    return bytes([1, kind, 0x12, 32]) + hashlib.sha256(block).digest()


def text(address):
    return "b" + base64.b32encode(address).decode().lower().rstrip("=")


class Folder:
    """Every block of a folder: {address: bytes}, those that others lead to first."""

    def __init__(self, path):
        self.blocks = {}
        self.root, self.size = self.folder(path)

    def keep(self, kind, block):
        address = cid(kind, block)
        self.blocks.setdefault(address, block)
        return address

    def node(self, links, data):
        """A block that leads to others: [(name, address, size of everything below)]"""
        block = b"".join(field(2, field(1, a) + field(2, n.encode()) + field(3, s)) for n, a, s in links) + field(1, data)
        return self.keep(NODE, block), len(block) + sum(s for _, _, s in links)

    def file(self, path):
        """(address, size of its blocks)"""
        raw = path.read_bytes()
        row = [(self.keep(RAW, raw[i:i + PIECE]), len(raw[i:i + PIECE]), len(raw[i:i + PIECE])) for i in range(0, len(raw) or 1, PIECE)]      # (address, size of its blocks, bytes of the file in it)
        while len(row) > 1:
            up = []
            for i in range(0, len(row), LINKS):
                part = row[i:i + LINKS]
                inside = sum(n for _, _, n in part)
                up.append((*self.node([("", a, s) for a, s, _ in part], field(1, 2) + field(3, inside) + b"".join(field(4, n) for _, _, n in part)), inside))
            row = up
        return row[0][:2]

    def folder(self, path):
        there = sorted((p for p in path.iterdir() if not p.name.startswith(".")), key=lambda p: p.name.encode())
        links = [(p.name, *(self.folder(p) if p.is_dir() else self.file(p))) for p in there]
        address, size = self.node(links, field(1, 1))
        if sum(len(n.encode()) + len(a) for n, a, _ in links) > 200_000:
            sys.exit(f"{path} has too many files for one block")
        return address, size

    def car(self):
        """All blocks in one file (CARv1), the one of the folder itself first."""
        head = b"\xa2eroots\x81\xd8\x2a\x58\x25\0" + self.root + b"gversion\x01"
        order = [self.root, *(a for a in self.blocks if a != self.root)]
        return number(len(head)) + head + b"".join(number(len(a) + len(self.blocks[a])) + a + self.blocks[a] for a in order)


def take(data, at):
    """(a varint, where it ends)"""
    n = shift = 0
    while True:
        n |= (data[at] & 127) << shift
        shift, at = shift + 7, at + 1
        if data[at - 1] < 128:
            return n, at


def parts(block):
    """The fields of a protocol buffer: [(number, value)]"""
    at, out = 0, []
    while at < len(block):
        key, at = take(block, at)
        n, at = take(block, at)
        if key & 7 == 2:
            out.append((key >> 3, block[at:at + n]))
            at += n
        else:
            out.append((key >> 3, n))
    return out


def files(blocks, root, name=""):
    """{name: bytes} of everything in a folder, out of its blocks."""
    if root[1] == RAW:
        return {name: blocks[root]}
    fields = parts(blocks[root])
    links = [(dict(parts(v)).get(2, b"").decode(), dict(parts(v))[1]) for n, v in fields if n == 2]
    if dict(parts(dict(fields)[1]))[1] == 2:                # a file in pieces
        return {name: b"".join(files(blocks, a)[""] for _, a in links)}
    return {n: body for part, a in links for n, body in files(blocks, a, f"{name}/{part}" if name else part).items()}


def check(data):
    """(the address of a file with blocks, how many blocks it has, the files that come out of it). Stops if a block is wrong, missing or not needed, or if the files are not the ones that their own SHA256SUMS lists."""
    size, at = take(data, 0)
    head, at, blocks = data[at:at + size], at + size, {}
    if not head.startswith(b"\xa2eroots\x81\xd8\x2a\x58\x25\0") or not head.endswith(b"gversion\x01"):
        sys.exit("This is not a CAR file with one folder.")
    root = head[len(b"\xa2eroots\x81\xd8\x2a\x58\x25\0"):-len(b"gversion\x01")]
    while at < len(data):
        size, at = take(data, at)
        address, block = data[at:at + 36], data[at + 36:at + size]
        if address != cid(address[1], block):
            sys.exit(f"The block {text(address)} is not the one that this number stands for.")
        blocks[address], at = block, at + size
    want, seen = [root], set()
    while want:
        a = want.pop()
        if a not in blocks:
            sys.exit(f"The block {text(a)} is missing.")
        if a not in seen and a[1] == NODE:
            want += [dict(parts(v))[1] for n, v in parts(blocks[a]) if n == 2]
        seen.add(a)
    if seen != set(blocks):
        sys.exit("There are blocks that do not belong to the folder.")
    out = files(blocks, root)
    for line in out.get("SHA256SUMS", b"").decode().splitlines():
        want, name = line.split("  ", 1)
        if hashlib.sha256(out.get(name, b"")).hexdigest() != want or name not in out:
            sys.exit(f"SHA256SUMS lists {name}, and " + ("the file in there is another one." if name in out else "there is no such file in there."))
    return text(root), len(blocks), out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("folder", nargs="?", type=pathlib.Path)
    p.add_argument("--car", type=pathlib.Path, metavar="FILE", help="write the whole folder into one file")
    p.add_argument("--check", type=pathlib.Path, metavar="FILE", help="look whether such a file is whole")
    a = p.parse_args()
    if bool(a.folder) == bool(a.check):
        p.error("name a folder, or --check with a file")
    if a.check:
        address, n, out = check(a.check.read_bytes())
        print(f"{address}\n{n} blocks and {len(out)} files, all of them right")
        return
    f = Folder(a.folder)
    if a.car:
        a.car.write_bytes(f.car())
    print(text(f.root))


if __name__ == "__main__":
    main()
