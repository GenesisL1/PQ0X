# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Keccak-256 as Ethereum uses it (the original padding, not SHA3-256)."""

_M = (1 << 64) - 1
_RC = []
_r = 1
for _round in range(24):
    _c = 0
    for _j in range(7):
        if _r & 1:
            _c |= 1 << ((1 << _j) - 1)
        _r = (_r << 1) ^ (0x171 if _r & 0x80 else 0)
    _RC.append(_c)

# (source lane, destination lane, rotation) for rho and pi.
_RHO_PI = []
_x, _y = 1, 0
for _t in range(24):
    _nx, _ny = _y, (2 * _x + 3 * _y) % 5
    _RHO_PI.append((_x + 5 * _y, _nx + 5 * _ny, ((_t + 1) * (_t + 2) // 2) % 64))
    _x, _y = _nx, _ny


def _permute(a):
    for rc in _RC:
        c0 = a[0] ^ a[5] ^ a[10] ^ a[15] ^ a[20]
        c1 = a[1] ^ a[6] ^ a[11] ^ a[16] ^ a[21]
        c2 = a[2] ^ a[7] ^ a[12] ^ a[17] ^ a[22]
        c3 = a[3] ^ a[8] ^ a[13] ^ a[18] ^ a[23]
        c4 = a[4] ^ a[9] ^ a[14] ^ a[19] ^ a[24]
        d = (c4 ^ ((c1 << 1) & _M | c1 >> 63), c0 ^ ((c2 << 1) & _M | c2 >> 63),
             c1 ^ ((c3 << 1) & _M | c3 >> 63), c2 ^ ((c4 << 1) & _M | c4 >> 63),
             c3 ^ ((c0 << 1) & _M | c0 >> 63))
        b = [a[0] ^ d[0]] + [0] * 24
        for src, dst, n in _RHO_PI:
            v = a[src] ^ d[src % 5]
            b[dst] = (v << n) & _M | v >> (64 - n)
        for y in (0, 5, 10, 15, 20):
            b0, b1, b2, b3, b4 = b[y:y + 5]
            a[y] = b0 ^ (~b1 & b2)
            a[y + 1] = b1 ^ (~b2 & b3)
            a[y + 2] = b2 ^ (~b3 & b4)
            a[y + 3] = b3 ^ (~b4 & b0)
            a[y + 4] = b4 ^ (~b0 & b1)
        a[0] ^= rc


def keccak256(*parts):
    data = b"".join(parts)
    pad = 136 - len(data) % 136
    data += b"\x81" if pad == 1 else b"\x01" + bytes(pad - 2) + b"\x80"
    a = [0] * 25
    for at in range(0, len(data), 136):
        for i in range(17):
            a[i] ^= int.from_bytes(data[at + 8 * i:at + 8 * i + 8], "little")
        _permute(a)
    return b"".join(x.to_bytes(8, "little") for x in a[:4])
