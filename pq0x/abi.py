# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The part of the Ethereum contract ABI this wallet needs: every static type, bytes, string, arrays and tuples."""
from .keccak import keccak256


def to_bytes(x):
    if isinstance(x, str):
        return bytes.fromhex(x[2:] if x[:2] in ("0x", "0X") else x)
    return bytes(x)


def checksum(address):
    low = to_bytes(address).hex()
    if len(low) != 40:
        raise ValueError("an address has 20 bytes")
    h = keccak256(low.encode()).hex()
    return "0x" + "".join(c.upper() if int(h[i], 16) > 7 else c for i, c in enumerate(low))


def parse_address(text):
    """A 0x address. Mixed case must carry the right checksum, so a typing mistake is caught."""
    if not isinstance(text, str) or len(text) != 42 or text[:2] != "0x":
        raise ValueError(f"not an address: {text}")
    good = checksum(text)
    body = text[2:]
    if body not in (body.lower(), body.upper()) and text != good:
        raise ValueError(f"the address has a typing mistake (its checksum is wrong): {text}")
    return good


def _split(inner):
    out, depth, at = [], 0, 0
    for i, c in enumerate(inner):
        depth += (c == "(") - (c == ")")
        if c == "," and depth == 0:
            out.append(inner[at:i])
            at = i + 1
    return out + [inner[at:]] if inner else []


def _kind(t):
    """('array', item, size or None), ('tuple', parts) or ('one', name)"""
    if t.endswith("]"):
        at = t.rindex("[")
        return "array", t[:at], int(t[at + 1:-1]) if t[at + 1:-1] else None
    if t.startswith("("):
        return "tuple", _split(t[1:-1]), None
    return "one", t, None


def _dynamic(t):
    kind, inner, size = _kind(t)
    if kind == "array":
        return size is None or _dynamic(inner)
    if kind == "tuple":
        return any(map(_dynamic, inner))
    return inner in ("bytes", "string")


def _size(t):
    """Bytes a static type takes in place."""
    kind, inner, size = _kind(t)
    if kind == "array":
        return size * _size(inner)
    if kind == "tuple":
        return sum(map(_size, inner))
    return 32


def _encode_many(types, values):
    if len(types) != len(values):
        raise ValueError(f"expected {len(types)} values, got {len(values)}")
    at = sum(32 if _dynamic(t) else _size(t) for t in types)
    heads, tails = [], []
    for t, v in zip(types, values):
        data = _encode_one(t, v)
        if _dynamic(t):
            heads.append(at.to_bytes(32, "big"))
            tails.append(data)
            at += len(data)
        else:
            heads.append(data)
    return b"".join(heads + tails)


def _encode_one(t, v):
    kind, inner, size = _kind(t)
    if kind == "tuple":
        return _encode_many(inner, v)
    if kind == "array":
        if size is not None and len(v) != size:
            raise ValueError(f"{t} needs {size} values")
        body = _encode_many([inner] * len(v), v)
        return body if size is not None else len(v).to_bytes(32, "big") + body
    if inner in ("bytes", "string"):
        raw = v.encode() if inner == "string" else to_bytes(v)
        return len(raw).to_bytes(32, "big") + raw + bytes(-len(raw) % 32)
    if inner == "address":
        raw = to_bytes(v)
        if len(raw) != 20:
            raise ValueError("an address has 20 bytes")
        return bytes(12) + raw
    if inner == "bool":
        if v not in (True, False):
            raise ValueError("a bool is True or False")
        return int(v).to_bytes(32, "big")
    if inner.startswith("bytes"):
        raw = to_bytes(v)
        if len(raw) != int(inner[5:]):
            raise ValueError(f"{inner} needs {inner[5:]} bytes, got {len(raw)}")
        return raw + bytes(32 - len(raw))
    if inner.startswith("uint"):
        if not 0 <= int(v) < 1 << int(inner[4:]):
            raise ValueError(f"{v} does not fit {inner}")
        return int(v).to_bytes(32, "big")
    if inner.startswith("int"):
        bits = int(inner[3:])
        if not -(1 << bits - 1) <= int(v) < 1 << bits - 1:
            raise ValueError(f"{v} does not fit {inner}")
        return (int(v) % (1 << 256)).to_bytes(32, "big")
    raise ValueError(f"unsupported type {t}")


def encode(types, values):
    """abi.encode. `types` is a list such as ["uint8", "(address,uint256,bytes)[]"]."""
    return _encode_many(list(types), list(values))


def _decode_many(types, data, base):
    out, at = [], base
    for t in types:
        if _dynamic(t):
            out.append(_decode_one(t, data, base + int.from_bytes(data[at:at + 32], "big")))
            at += 32
        else:
            out.append(_decode_one(t, data, at))
            at += _size(t)
    return out


def _decode_one(t, data, at):
    kind, inner, size = _kind(t)
    if at + (0 if size == 0 else 32) > len(data):
        raise ValueError("the data is too short")
    if kind == "tuple":
        return _decode_many(inner, data, at)
    if kind == "array":
        if size is None:
            size = int.from_bytes(data[at:at + 32], "big")
            at += 32
            if size > len(data):
                raise ValueError("the data is too short")
        return _decode_many([inner] * size, data, at)
    word = data[at:at + 32]
    if inner in ("bytes", "string"):
        n = int.from_bytes(word, "big")
        raw = data[at + 32:at + 32 + n]
        if len(raw) != n:
            raise ValueError("the data is too short")
        return raw.decode("utf-8", "replace") if inner == "string" else raw
    if inner == "address":
        return checksum(word[12:])
    if inner == "bool":
        return word[31] != 0
    if inner.startswith("bytes"):
        return word[:int(inner[5:])]
    if inner.startswith("int"):
        n = int.from_bytes(word, "big")
        return n - (1 << 256) if n >> 255 else n
    return int.from_bytes(word, "big")


def decode(types, data):
    return _decode_many(list(types), bytes(data), 0)


def _type(item):
    if item["type"].startswith("tuple"):
        return "(" + ",".join(_type(c) for c in item["components"]) + ")" + item["type"][5:]
    return item["type"]


class Interface:
    """Encodes calls and reads answers, errors and events of a contract from its ABI."""

    def __init__(self, abi):
        self.functions, self.errors, self.events = {}, {}, {}
        for item in abi:
            if item["type"] not in ("function", "error", "event"):
                continue
            types = [_type(i) for i in item["inputs"]]
            digest = keccak256(f"{item['name']}({','.join(types)})".encode())
            if item["type"] == "function":
                self.functions[item["name"]] = digest[:4], types, [_type(o) for o in item["outputs"]]
            elif item["type"] == "error":
                self.errors[digest[:4]] = item["name"], types
            else:
                self.events[digest] = item["name"], item["inputs"]

    def call(self, name, *args):
        selector, types, _ = self.functions[name]
        return selector + encode(types, args)

    def result(self, name, data):
        out = decode(self.functions[name][2], data)
        return out[0] if len(out) == 1 else out

    def error(self, data):
        """(name, values) of a custom error, or None."""
        data = to_bytes(data or b"")
        if data[:4] in self.errors:
            name, types = self.errors[data[:4]]
            return name, decode(types, data[4:])
        if data[:4] == bytes.fromhex("08c379a0"):
            return "Error", decode(["string"], data[4:])
        if data[:4] == bytes.fromhex("4e487b71"):
            return "Panic", decode(["uint256"], data[4:])
        return None

    def event(self, log):
        """(name, {field: value}) of a log entry, or None."""
        topics = [to_bytes(t) for t in log["topics"]]
        if not topics or topics[0] not in self.events:
            return None
        name, inputs = self.events[topics[0]]
        plain = [i for i in inputs if not i["indexed"]]
        values = dict(zip([i["name"] for i in plain], decode([_type(i) for i in plain], to_bytes(log["data"]))))
        for i, t in zip([i for i in inputs if i["indexed"]], topics[1:]):
            values[i["name"]] = decode([_type(i)], t)[0]
        return name, values
