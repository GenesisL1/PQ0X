// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Hashes, keys and signatures. The page uses this part twice: for itself, and as the program of the worker that holds the
// secrets. It gives the same results as keys.py, slh.py, keccak.py and chain.py.
function core(PROTOCOL) {
  "use strict";

  // ---------------------------------------------------------------- bytes

  const text = s => new TextEncoder().encode(s);
  const hex = b => Array.from(b, x => x.toString(16).padStart(2, "0")).join("");
  function bytes(s) {
    if (s instanceof Uint8Array) return s;
    const h = s.replace(/^0x/i, "");
    if (h.length % 2 || /[^0-9a-fA-F]/.test(h)) throw new Error("This is not hexadecimal data.");
    return Uint8Array.from(h.match(/../g) ?? [], x => parseInt(x, 16));
  }
  function join(...parts) {
    const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
    let at = 0;
    for (const p of parts) { out.set(p, at); at += p.length; }
    return out;
  }
  const random = n => crypto.getRandomValues(new Uint8Array(n));
  const number = b => BigInt("0x" + (hex(b) || "0"));
  const word = n => bytes(BigInt(n).toString(16).padStart(64, "0"));
  const equal = (a, b) => a.length === b.length && a.reduce((d, x, i) => d | x ^ b[i], 0) === 0;

  // ------------------------------------------------------------- SHA-256

  const K = new Int32Array(("428a2f9871374491b5c0fbcfe9b5dba53956c25b59f111f1923f82a4ab1c5ed5d807aa9812835b01243185be550c7dc372be5d7480deb1fe9bdc06a7" +
    "c19bf174e49b69c1efbe47860fc19dc6240ca1cc2de92c6f4a7484aa5cb0a9dc76f988da983e5152a831c66db00327c8bf597fc7c6e00bf3d5a79147" +
    "06ca63511429296727b70a852e1b21384d2c6dfc53380d13650a7354766a0abb81c2c92e92722c85a2bfe8a1a81a664bc24b8b70c76c51a3d192e819" +
    "d6990624f40e3585106aa07019a4c1161e376c082748774c34b0bcb5391c0cb34ed8aa4a5b9cca4f682e6ff3748f82ee78a5636f84c878148cc70208" +
    "90befffaa4506cebbef9a3f7c67178f2").match(/.{8}/g).map(x => parseInt(x, 16)));
  const START = new Int32Array(["6a09e667", "bb67ae85", "3c6ef372", "a54ff53a", "510e527f", "9b05688c", "1f83d9ab", "5be0cd19"].map(x => parseInt(x, 16)));
  const W = new Int32Array(64);

  /** One block: the words in W[0..15] go into the state h, and the result into out. */
  function block(h, out) {
    for (let i = 16; i < 64; i++) {
      const a = W[i - 15], b = W[i - 2];
      W[i] = W[i - 16] + W[i - 7] + ((a >>> 7 | a << 25) ^ (a >>> 18 | a << 14) ^ a >>> 3) + ((b >>> 17 | b << 15) ^ (b >>> 19 | b << 13) ^ b >>> 10) | 0;
    }
    let a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], i = h[7];
    for (let t = 0; t < 64; t += 4) {      // four rounds at a time, so that the eight variables change places less often
      let x = i + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7)) + (g ^ e & (f ^ g)) + K[t] + W[t] | 0;
      d = d + x | 0; i = x + ((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & b ^ c & (a ^ b)) | 0;
      x = g + ((d >>> 6 | d << 26) ^ (d >>> 11 | d << 21) ^ (d >>> 25 | d << 7)) + (f ^ d & (e ^ f)) + K[t + 1] + W[t + 1] | 0;
      c = c + x | 0; g = x + ((i >>> 2 | i << 30) ^ (i >>> 13 | i << 19) ^ (i >>> 22 | i << 10)) + (i & a ^ b & (i ^ a)) | 0;
      x = f + ((c >>> 6 | c << 26) ^ (c >>> 11 | c << 21) ^ (c >>> 25 | c << 7)) + (e ^ c & (d ^ e)) + K[t + 2] + W[t + 2] | 0;
      b = b + x | 0; f = x + ((g >>> 2 | g << 30) ^ (g >>> 13 | g << 19) ^ (g >>> 22 | g << 10)) + (g & i ^ a & (g ^ i)) | 0;
      x = e + ((b >>> 6 | b << 26) ^ (b >>> 11 | b << 21) ^ (b >>> 25 | b << 7)) + (d ^ b & (c ^ d)) + K[t + 3] + W[t + 3] | 0;
      a = a + x | 0; e = x + ((f >>> 2 | f << 30) ^ (f >>> 13 | f << 19) ^ (f >>> 22 | f << 10)) + (f & g ^ i & (f ^ g)) | 0;
      x = a; a = e; e = x; x = b; b = f; f = x; x = c; c = g; g = x; x = d; d = i; i = x;
    }
    out[0] = h[0] + a | 0; out[1] = h[1] + b | 0; out[2] = h[2] + c | 0; out[3] = h[3] + d | 0;
    out[4] = h[4] + e | 0; out[5] = h[5] + f | 0; out[6] = h[6] + g | 0; out[7] = h[7] + i | 0;
  }

  function sha256(...parts) {
    const data = join(...parts), size = (data.length + 8 >> 6) + 1 << 6, padded = new Uint8Array(size), view = new DataView(padded.buffer), h = START.slice();
    padded.set(data); padded[data.length] = 128;
    view.setUint32(size - 8, Math.floor(data.length / 2 ** 29)); view.setUint32(size - 4, data.length << 3);
    for (let at = 0; at < size; at += 64) {
      for (let i = 0; i < 16; i++) W[i] = view.getInt32(at + 4 * i);
      block(h, h);
    }
    const out = new DataView(new ArrayBuffer(32));
    h.forEach((x, i) => out.setInt32(4 * i, x));
    return new Uint8Array(out.buffer);
  }

  function hmac(key, ...parts) {
    const k = new Uint8Array(64);
    k.set(key.length > 64 ? sha256(key) : key);
    return sha256(k.map(x => x ^ 0x5c), sha256(k.map(x => x ^ 0x36), ...parts));
  }

  // --------------------------------------------------- Keccak-256 and SHAKE256

  const ROUND = [], PATH = [];             // the constants of Keccak-f[1600], made the way FIPS 202 defines them
  for (let round = 0, r = 1; round < 24; round++) {
    const c = [0, 0];
    for (let j = 0; j < 7; j++) {
      r = ((r << 1) ^ ((r >> 7) * 0x71)) & 255;
      if (r & 2) c[(1 << j) - 1 >> 5] ^= 1 << ((1 << j) - 1 & 31);
    }
    ROUND.push(c);
  }
  for (let t = 0, x = 1, y = 0; t < 24; t++) {
    const next = (2 * x + 3 * y) % 5;
    PATH.push([x + 5 * y, y + 5 * next, (t + 1) * (t + 2) / 2 % 64]);
    [x, y] = [y, next];
  }
  const cl = new Int32Array(5), ch = new Int32Array(5), bl = new Int32Array(25), bh = new Int32Array(25);

  function keccakF(lo, hi) {
    for (let round = 0; round < 24; round++) {
      for (let x = 0; x < 5; x++) {
        cl[x] = lo[x] ^ lo[x + 5] ^ lo[x + 10] ^ lo[x + 15] ^ lo[x + 20];
        ch[x] = hi[x] ^ hi[x + 5] ^ hi[x + 10] ^ hi[x + 15] ^ hi[x + 20];
      }
      for (let x = 0; x < 5; x++) {
        const a = (x + 4) % 5, b = (x + 1) % 5;
        const l = cl[a] ^ (cl[b] << 1 | ch[b] >>> 31), h = ch[a] ^ (ch[b] << 1 | cl[b] >>> 31);
        for (let i = x; i < 25; i += 5) { lo[i] ^= l; hi[i] ^= h; }
      }
      bl[0] = lo[0]; bh[0] = hi[0];
      for (let i = 0; i < 24; i++) {
        const from = PATH[i][0], to = PATH[i][1], by = PATH[i][2], k = by & 31;
        const l = by < 32 ? lo[from] : hi[from], h = by < 32 ? hi[from] : lo[from];
        bl[to] = k ? l << k | h >>> 32 - k : l;
        bh[to] = k ? h << k | l >>> 32 - k : h;
      }
      for (let y = 0; y < 25; y += 5) for (let x = 0; x < 5; x++) {
        lo[y + x] = bl[y + x] ^ ~bl[y + (x + 1) % 5] & bl[y + (x + 2) % 5];
        hi[y + x] = bh[y + x] ^ ~bh[y + (x + 1) % 5] & bh[y + (x + 2) % 5];
      }
      lo[0] ^= ROUND[round][0]; hi[0] ^= ROUND[round][1];
    }
  }

  /** Both functions have a rate of 136 bytes. They differ in the padding and in the length of the result. */
  function sponge(mark, length, parts) {
    const data = join(...parts), rate = 136, size = (Math.floor(data.length / rate) + 1) * rate;
    const padded = new Uint8Array(size), lo = new Int32Array(25), hi = new Int32Array(25), view = new DataView(padded.buffer);
    padded.set(data); padded[data.length] ^= mark; padded[size - 1] ^= 128;
    for (let at = 0; at < size; at += rate) {
      for (let i = 0; i < rate / 8; i++) { lo[i] ^= view.getInt32(at + 8 * i, true); hi[i] ^= view.getInt32(at + 8 * i + 4, true); }
      keccakF(lo, hi);
    }
    if (length > rate) throw new Error("longer results are not needed here");
    const out = new DataView(new ArrayBuffer(rate));
    for (let i = 0; i < rate / 8; i++) { out.setInt32(8 * i, lo[i], true); out.setInt32(8 * i + 4, hi[i], true); }
    return new Uint8Array(out.buffer, 0, length).slice();
  }
  const keccak = (...parts) => sponge(1, 32, parts);
  const shake = (length, ...parts) => sponge(31, length, parts);

  // --------------------------------------------- SLH-DSA-SHA2-128s (FIPS 205)

  const DEPTH = 9, LAYERS = 7, A = 12, PICKS = 14, CHAINS = 35, SIGNATURE = 7856;
  const [HASH, KEY, TREE, FOREST, ROOTS, WOTS_PRF, FORS_PRF] = [0, 1, 2, 3, 4, 5, 6];      // what an address is for
  const H = new Int32Array(8);             // the last hash. Only its first four words count

  /** Everything that depends on the public seed and the place in the big tree. */
  function Hasher(seed) {
    const base = new Int32Array(8), v = new DataView(join(seed, new Uint8Array(48)).buffer);
    for (let i = 0; i < 16; i++) W[i] = v.getInt32(4 * i);
    block(START, base);
    let w0 = 0, w1 = 0, w2 = 0;

    return {
      /** Layer and tree, the tree as two numbers of 32 bits. */
      at(layer, hi, lo) { w0 = layer << 24 | hi >>> 8; w1 = hi << 24 | lo >>> 8; w2 = lo << 24; },
      /** F and PRF: one value of 16 bytes. */
      one(kind, a, b, c, d0, d1, d2, d3) {
        W[0] = w0; W[1] = w1; W[2] = w2 | kind << 16 | a >>> 16; W[3] = a << 16 | b >>> 16; W[4] = b << 16 | c >>> 16; W[5] = c << 16 | d0 >>> 16;
        W[6] = d0 << 16 | d1 >>> 16; W[7] = d1 << 16 | d2 >>> 16; W[8] = d2 << 16 | d3 >>> 16; W[9] = d3 << 16 | 0x8000;
        W[10] = W[11] = W[12] = W[13] = W[14] = 0; W[15] = 816;
        block(base, H);
      },
      /** H: the two values at x and y of the list n. */
      two(kind, a, b, c, n, x, y) {
        W[0] = w0; W[1] = w1; W[2] = w2 | kind << 16 | a >>> 16; W[3] = a << 16 | b >>> 16; W[4] = b << 16 | c >>> 16; W[5] = c << 16 | n[x] >>> 16;
        W[6] = n[x] << 16 | n[x + 1] >>> 16; W[7] = n[x + 1] << 16 | n[x + 2] >>> 16; W[8] = n[x + 2] << 16 | n[x + 3] >>> 16; W[9] = n[x + 3] << 16 | n[y] >>> 16;
        W[10] = n[y] << 16 | n[y + 1] >>> 16; W[11] = n[y + 1] << 16 | n[y + 2] >>> 16; W[12] = n[y + 2] << 16 | n[y + 3] >>> 16; W[13] = n[y + 3] << 16 | 0x8000;
        W[14] = 0; W[15] = 944;
        block(base, H);
      },
      /** T: all the values in the list n. */
      all(kind, a, n) {
        const size = n.length + 5.5, blocks = Math.ceil((size + 2.25) / 16);
        let from = base;
        for (let b = 0; b < blocks; b++) {
          for (let i = 0; i < 16; i++) {
            const j = 16 * b + i, k = j - 6;
            W[i] = j < 6 ? [w0, w1, w2 | kind << 16 | a >>> 16, a << 16, 0, n[0] >>> 16][j] : k < n.length ? n[k] << 16 | (k + 1 < n.length ? n[k + 1] >>> 16 : 0x8000) : 0;
          }
          if (b === blocks - 1) W[15] = 512 + 32 * size;
          block(from, H);
          from = H;
        }
      },
    };
  }

  const words = b => { const v = new DataView(b.buffer, b.byteOffset, b.length); return Int32Array.from({length: b.length / 4}, (_, i) => v.getInt32(4 * i)); };
  function unwords(w) { const v = new DataView(new ArrayBuffer(4 * w.length)); w.forEach((x, i) => v.setInt32(4 * i, x)); return new Uint8Array(v.buffer); }

  /** The 16 digits of a message of 16 bytes and the three of its checksum. */
  function digits(m, at = 0) {
    const d = [];
    for (let i = 0; i < 32; i++) d.push(m[at + (i >> 3)] >>> 28 - 4 * (i & 7) & 15);
    const check = d.reduce((s, x) => s + 15 - x, 0);
    return [...d, check >> 8 & 15, check >> 4 & 15, check & 15];
  }

  /** The root of one tree of 512 one-time keys. With a leaf also the path from it, with a message its signature too. */
  function tree(h, sk, leaf = -1, message = null) {
    const nodes = new Int32Array(4 << DEPTH), ends = new Int32Array(4 * CHAINS), path = new Int32Array(4 * DEPTH), signed = new Int32Array(4 * CHAINS);
    const d = message && digits(message);
    for (let pair = 0; pair < 1 << DEPTH; pair++) {
      for (let i = 0; i < CHAINS; i++) {
        const keep = pair === leaf && d ? d[i] : -1;
        h.one(WOTS_PRF, pair, i, 0, sk[0], sk[1], sk[2], sk[3]);
        for (let step = 0; step < 15; step++) {
          if (step === keep) signed.set(H.subarray(0, 4), 4 * i);
          h.one(HASH, pair, i, step, H[0], H[1], H[2], H[3]);
        }
        if (keep === 15) signed.set(H.subarray(0, 4), 4 * i);
        ends.set(H.subarray(0, 4), 4 * i);
      }
      h.all(KEY, pair, ends);
      nodes.set(H.subarray(0, 4), 4 * pair);
    }
    for (let z = 1; z <= DEPTH; z++) {
      if (leaf >= 0) { const other = 4 * (leaf >> z - 1 ^ 1); path.set(nodes.subarray(other, other + 4), 4 * (z - 1)); }
      for (let i = 0; i < 1 << DEPTH - z; i++) {
        h.two(TREE, 0, z, i, nodes, 8 * i, 8 * i + 4);
        nodes.set(H.subarray(0, 4), 4 * i);
      }
    }
    return {root: nodes.slice(0, 4), path, signed};
  }

  /** A few-time key: one secret value of each of the 14 trees, and the path from it. */
  function forest(h, sk, pair, picks) {
    const size = 1 << A, out = new Int32Array(4 * PICKS * (A + 1)), roots = new Int32Array(4 * PICKS), nodes = new Int32Array(4 * size);
    let to = 0;
    picks.forEach((pick, i) => {
      for (let j = 0; j < size; j++) {
        h.one(FORS_PRF, pair, 0, i * size + j, sk[0], sk[1], sk[2], sk[3]);
        if (j === pick) out.set(H.subarray(0, 4), to);
        h.one(FOREST, pair, 0, i * size + j, H[0], H[1], H[2], H[3]);
        nodes.set(H.subarray(0, 4), 4 * j);
      }
      to += 4;
      for (let z = 1; z <= A; z++, to += 4) {
        const other = 4 * (pick >> z - 1 ^ 1);
        out.set(nodes.subarray(other, other + 4), to);
        for (let k = 0; k < size >> z; k++) {
          h.two(FOREST, pair, z, (i * size >> z) + k, nodes, 8 * k, 8 * k + 4);
          nodes.set(H.subarray(0, 4), 4 * k);
        }
      }
      roots.set(nodes.subarray(0, 4), 4 * i);
    });
    h.all(ROOTS, pair, roots);
    return {out, root: H.slice(0, 4)};
  }

  /** H_msg, cut into the picks of the forest, the tree at the bottom and its leaf. */
  function split(r, pk, message) {
    const d = sha256(r, pk.subarray(0, 16), sha256(r, pk, message), new Uint8Array(4)), md = number(d.subarray(0, 21));
    return {picks: Array.from({length: PICKS}, (_, i) => Number(md >> BigInt(12 * (13 - i)) & 4095n)), tree: number(d.subarray(21, 28)) & (1n << 54n) - 1n, leaf: Number(number(d.subarray(28, 30)) & 511n)};
  }
  const halves = t => [Number(t >> 32n) | 0, Number(t & 0xffffffffn) | 0];

  /** 48 secret bytes give {pk, sk}. */
  function keygen(seed) {
    if (seed.length !== 48) throw new Error("a key comes from 48 bytes");
    const h = Hasher(seed.subarray(32));
    h.at(LAYERS - 1, 0, 0);
    const pk = join(seed.subarray(32), unwords(tree(h, words(seed.slice(0, 16))).root));
    return {pk, sk: join(seed.subarray(0, 32), pk)};
  }

  /** FIPS 205, algorithm 19. `message` already has the two bytes in front that mark a plain message. */
  function signInternal(message, sk, randomizer) {
    const secret = words(sk.slice(0, 16)), pk = sk.subarray(32), h = Hasher(pk.subarray(0, 16)), r = hmac(sk.subarray(16, 32), randomizer, message).slice(0, 16);
    let {picks, tree: t, leaf} = split(r, pk, message);
    h.at(0, ...halves(t));
    const f = forest(h, secret, leaf, picks), out = [r, unwords(f.out)];
    let node = f.root;
    for (let layer = 0; layer < LAYERS; layer++) {
      h.at(layer, ...halves(t));
      const x = tree(h, secret, leaf, node);
      out.push(unwords(x.signed), unwords(x.path));
      node = x.root; leaf = Number(t & 511n); t >>= 9n;
    }
    const signature = join(...out);
    if (!verifyInternal(message, signature, pk)) throw new Error("The new signature does not verify. Do not use this device.");
    return signature;
  }

  /** FIPS 205, algorithm 20. */
  function verifyInternal(message, signature, pk) {
    if (signature.length !== SIGNATURE || pk.length !== 32) return false;
    const s = words(signature), h = Hasher(pk.slice(0, 16)), two = new Int32Array(8);
    let {picks, tree: t, leaf} = split(signature.subarray(0, 16), pk, message), at = 4;
    const up = (kind, a, z, index, node) => {       // one step from a node to the one above it
      const right = index & 1;
      two.set(node, right ? 4 : 0); two.set(s.subarray(at, at + 4), right ? 0 : 4); at += 4;
      h.two(kind, a, z, index >> 1, two, 0, 4);
      return H.slice(0, 4);
    };
    h.at(0, ...halves(t));
    const roots = new Int32Array(4 * PICKS);
    picks.forEach((pick, i) => {
      let index = (i << A) + pick;
      h.one(FOREST, leaf, 0, index, s[at], s[at + 1], s[at + 2], s[at + 3]); at += 4;
      let node = H.slice(0, 4);
      for (let z = 1; z <= A; z++, index >>= 1) node = up(FOREST, leaf, z, index, node);
      roots.set(node, 4 * i);
    });
    h.all(ROOTS, leaf, roots);
    let node = H.slice(0, 4);
    for (let layer = 0; layer < LAYERS; layer++) {
      const ends = new Int32Array(4 * CHAINS);
      h.at(layer, ...halves(t));
      digits(node).forEach((d, i) => {
        H.set(s.subarray(at, at + 4)); at += 4;
        for (let step = d; step < 15; step++) h.one(HASH, leaf, i, step, H[0], H[1], H[2], H[3]);
        ends.set(H.subarray(0, 4), 4 * i);
      });
      h.all(KEY, leaf, ends);
      node = H.slice(0, 4);
      for (let z = 1, index = leaf; z <= DEPTH; z++, index >>= 1) node = up(TREE, 0, z, index, node);
      leaf = Number(t & 511n); t >>= 9n;
    }
    return equal(unwords(node), pk.subarray(16));
  }
  const plain = message => join(new Uint8Array(2), message);
  const sign = (message, sk) => signInternal(plain(message), sk, random(16));
  const verify = (message, signature, pk) => verifyInternal(plain(message), signature, pk);

  // ------------------------------------------------------------ the two kinds of keys

  const derive = (purpose, ...secret) => shake(48, text(`PQ0X/${PROTOCOL}/${purpose}\0`), ...secret);
  /** A backup key comes from the 32 bytes behind its 24 words. */
  const backupKey = entropy => keygen(derive("BACKUP", entropy));
  /** The daily key of one chain. One seed holds all of them, and no key says anything about another. */
  const dailyKey = (seed, chain) => keygen(derive("DAILY", seed, word(chain)));
  /** The private key of the wallet's gas account, an ordinary account that pays the network. It comes from the same seed, so one file and
      one passphrase hold both. It only goes one way: whoever breaks this key learns nothing about the seed. */
  function gasSecret(seed) { for (let n = 0; ; n++) { const s = derive("GAS", seed, Uint8Array.of(n)).slice(0, 32); if (good(number(s))) return s; } }

  // ----------------------------------------------------------- encrypted files

  /** scrypt with r = 8 and p = 1 (RFC 7914). It fills 128 MB when n is 131072. */
  function scrypt(password, salt, n, length) {
    const R = 32 * 8, u32 = b => { const v = new DataView(b.buffer, b.byteOffset, b.length); return Int32Array.from({length: b.length / 4}, (_, i) => v.getInt32(4 * i, true)); };
    const pbkdf2 = (s, size) => join(...Array.from({length: Math.ceil(size / 32)}, (_, i) => hmac(password, s, Uint8Array.of(0, 0, 0, i + 1)))).slice(0, size);
    let x = u32(pbkdf2(salt, 4 * R)), y = new Int32Array(R);
    const v = new Int32Array(R * n), s = new Int32Array(16);

    function mix() {                       // BlockMix: x becomes the new x, y is room to work in
      for (let i = 0; i < 16; i++) s[i] = x[R - 16 + i];
      for (let at = 0; at < R; at += 16) {
        for (let i = 0; i < 16; i++) s[i] ^= x[at + i];
        let a0 = s[0], a1 = s[1], a2 = s[2], a3 = s[3], a4 = s[4], a5 = s[5], a6 = s[6], a7 = s[7], a8 = s[8], a9 = s[9], a10 = s[10], a11 = s[11], a12 = s[12], a13 = s[13], a14 = s[14], a15 = s[15], q;
        for (let i = 0; i < 4; i++) {      // Salsa20/8
          q = a0 + a12; a4 ^= q << 7 | q >>> 25; q = a4 + a0; a8 ^= q << 9 | q >>> 23; q = a8 + a4; a12 ^= q << 13 | q >>> 19; q = a12 + a8; a0 ^= q << 18 | q >>> 14;
          q = a5 + a1; a9 ^= q << 7 | q >>> 25; q = a9 + a5; a13 ^= q << 9 | q >>> 23; q = a13 + a9; a1 ^= q << 13 | q >>> 19; q = a1 + a13; a5 ^= q << 18 | q >>> 14;
          q = a10 + a6; a14 ^= q << 7 | q >>> 25; q = a14 + a10; a2 ^= q << 9 | q >>> 23; q = a2 + a14; a6 ^= q << 13 | q >>> 19; q = a6 + a2; a10 ^= q << 18 | q >>> 14;
          q = a15 + a11; a3 ^= q << 7 | q >>> 25; q = a3 + a15; a7 ^= q << 9 | q >>> 23; q = a7 + a3; a11 ^= q << 13 | q >>> 19; q = a11 + a7; a15 ^= q << 18 | q >>> 14;
          q = a0 + a3; a1 ^= q << 7 | q >>> 25; q = a1 + a0; a2 ^= q << 9 | q >>> 23; q = a2 + a1; a3 ^= q << 13 | q >>> 19; q = a3 + a2; a0 ^= q << 18 | q >>> 14;
          q = a5 + a4; a6 ^= q << 7 | q >>> 25; q = a6 + a5; a7 ^= q << 9 | q >>> 23; q = a7 + a6; a4 ^= q << 13 | q >>> 19; q = a4 + a7; a5 ^= q << 18 | q >>> 14;
          q = a10 + a9; a11 ^= q << 7 | q >>> 25; q = a11 + a10; a8 ^= q << 9 | q >>> 23; q = a8 + a11; a9 ^= q << 13 | q >>> 19; q = a9 + a8; a10 ^= q << 18 | q >>> 14;
          q = a15 + a14; a12 ^= q << 7 | q >>> 25; q = a12 + a15; a13 ^= q << 9 | q >>> 23; q = a13 + a12; a14 ^= q << 13 | q >>> 19; q = a14 + a13; a15 ^= q << 18 | q >>> 14;
        }
        s[0] += a0; s[1] += a1; s[2] += a2; s[3] += a3; s[4] += a4; s[5] += a5; s[6] += a6; s[7] += a7;
        s[8] += a8; s[9] += a9; s[10] += a10; s[11] += a11; s[12] += a12; s[13] += a13; s[14] += a14; s[15] += a15;
        const to = at % 32 ? (at + R >> 1) - 8 : at >> 1;      // the even blocks come first, then the odd ones
        for (let i = 0; i < 16; i++) y[to + i] = s[i];
      }
      const z = x; x = y; y = z;
    }
    for (let i = 0; i < n; i++) { v.set(x, i * R); mix(); }
    for (let i = 0; i < n; i++) {
      const j = (x[R - 16] & n - 1) * R;
      for (let k = 0; k < R; k++) x[k] ^= v[j + k];
      mix();
    }
    const last = new DataView(new ArrayBuffer(4 * R));
    x.forEach((w, i) => last.setInt32(4 * i, w, true));
    return pbkdf2(new Uint8Array(last.buffer), length);
  }

  /** What Python's str.strip() takes away, so that both programs read a passphrase the same way. */
  const strip = s => s.replace(/^[\t-\r\x1c- \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+|[\t-\r\x1c- \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+$/g, "");
  /** An accent can be a part of its letter or a sign of its own, and looks the same. */
  const typed = passphrase => text(strip(passphrase.normalize("NFKC")));
  const tag = (key, box) => hex(hmac(key, text(
    `{"data": "${box.data}", "kind": "${box.kind}", "pq0x": "${box.pq0x}", "salt": "${box.salt}", "scrypt": {"n": ${box.scrypt.n}, "p": ${box.scrypt.p}, "r": ${box.scrypt.r}}}`)));

  /** Encrypt 32 bytes. The scrypt output is used once: one half is combined with them by XOR, the other half detects changes. */
  function lock(secret, passphrase, kind, n = 1 << 17) {
    if (secret.length !== 32) throw new Error("only secrets of 32 bytes are stored");
    const salt = random(32), key = scrypt(typed(passphrase), salt, n, 64);
    const box = {pq0x: PROTOCOL, kind, scrypt: {n, r: 8, p: 1}, salt: hex(salt), data: hex(secret.map((x, i) => x ^ key[i]))};
    return {...box, tag: tag(key.subarray(32), box)};
  }
  function unlock(box, passphrase, kind) {
    const hexes = [box?.salt, box?.data, box?.tag].every(x => typeof x === "string" && /^[0-9a-f]{64}$/.test(x));
    // The creator's account is an ordinary key and belongs to no version of the contract, so every one opens. The tag covers what the file says about its version.
    const fits = box?.pq0x === PROTOCOL || kind === "creator account" && /^\d+(\.\d+)*$/.test(box?.pq0x);
    if (box?.kind !== kind || !fits || !hexes) throw new Error(`This is not a ${kind} of PQ0X ${PROTOCOL}, or it is damaged.`);
    const {n, r, p} = box.scrypt ?? {};
    if (![14, 15, 16, 17, 18, 19, 20].some(x => n === 1 << x) || r !== 8 || p !== 1) throw new Error("The file has an unexpected scrypt setting.");
    const key = scrypt(typed(passphrase), bytes(box.salt), n, 64);
    if (!equal(text(tag(key.subarray(32), box)), text(box.tag))) throw new Error("Wrong passphrase, or the file was changed.");
    return bytes(box.data).map((x, i) => x ^ key[i]);
  }

  // --------------------------------------------------- secp256k1, for the gas account only

  const P = 2n ** 256n - 2n ** 32n - 977n, ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141n;
  const G = [0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798n, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8n];
  const mod = (a, m) => (a %= m) < 0n ? a + m : a;
  function inverse(a, m) {
    let [r, s, x, y] = [mod(a, m), m, 1n, 0n];
    while (r > 1n) { const q = s / r; [s, r] = [r, s - q * r]; [y, x] = [x, y - q * x]; }
    return mod(x, m);
  }
  function add(a, b) {
    if (!a || !b) return a ?? b;
    if (a[0] === b[0] && mod(a[1] + b[1], P) === 0n) return null;
    const m = a[0] === b[0] ? 3n * a[0] * a[0] * inverse(2n * a[1], P) % P : mod(b[1] - a[1], P) * inverse(b[0] - a[0], P) % P;
    const x = mod(m * m - a[0] - b[0], P);
    return [x, mod(m * (a[0] - x) - a[1], P)];
  }
  function times(k, point) {
    let out = null;
    for (; k; k >>= 1n, point = add(point, point)) if (k & 1n) out = add(out, point);
    return out;
  }
  const good = s => s > 0n && s < ORDER;
  function payerPoint(secret) {
    if (!good(number(secret))) throw new Error("This is not a valid private key.");
    return join(...times(number(secret), G).map(word));
  }
  /** [odd, r, s] with the nonce of RFC 6979 and the low s that Ethereum asks for. */
  function payerSign(secret, digest) {
    const z = number(digest), d = number(secret), seed = join(word(d), word(z % ORDER));
    let v = new Uint8Array(32).fill(1), k = new Uint8Array(32);
    for (const mark of [0, 1]) { k = hmac(k, v, Uint8Array.of(mark), seed); v = hmac(k, v); }
    for (;;) {
      v = hmac(k, v);
      const n = number(v);
      if (good(n)) {
        const [x, y] = times(n, G), r = x % ORDER;
        let s = inverse(n, ORDER) * (z + r * d) % ORDER, odd = Number(y & 1n);
        if (r && s && x < ORDER) {
          if (s > ORDER / 2n) { s = ORDER - s; odd ^= 1; }
          const w = inverse(s, ORDER);
          if (add(times(z * w % ORDER, G), times(r * w % ORDER, times(d, G)))[0] % ORDER !== r) throw new Error("The new signature does not verify. Do not use this device.");
          return [odd, r, s];
        }
      }
      k = hmac(k, v, Uint8Array.of(0)); v = hmac(k, v);
    }
  }

  // ------------------------------------------------------------ what the worker does

  const open = new Map();                  // secrets that a passphrase has opened, by the tag of their box
  const KINDS = ["daily key", "creator account"], ordinary = box => box.kind === "daily key" ? gasSecret(open.get(box.tag)) : open.get(box.tag);
  const tasks = {
    /** Public keys of the backup keys behind these secrets. */
    backups: list => list.map(x => backupKey(x).pk),
    signBackup: (entropy, digests) => { const {sk} = backupKey(entropy); return digests.map(d => sign(d, sk)); },
    /** A new secret in a box that a passphrase opens: the seed of a daily key, or the private key of an ordinary account. */
    make: (kind, passphrase) => { let secret; do secret = random(32); while (!good(number(secret))); const box = lock(secret, passphrase, kind); open.set(box.tag, secret); return box; },
    open: (box, passphrase) => { if (!KINDS.includes(box?.kind)) throw new Error("This is an unknown kind of file."); open.set(box.tag, unlock(box, passphrase, box.kind)); },
    /** The same secret in a new box, for another passphrase. */
    reseal: (box, passphrase) => { const secret = open.get(box.tag), fresh = lock(secret, passphrase, box.kind); open.set(fresh.tag, secret); return fresh; },
    dailies: (box, chains) => chains.map(c => dailyKey(open.get(box.tag), c).pk),
    signDaily: (box, chain, digest) => sign(digest, dailyKey(open.get(box.tag), chain).sk),
    /** The public key of the ordinary account behind a box, and a signature of it. For a daily key that is its gas account. */
    payer: box => payerPoint(ordinary(box)),
    signPayer: (box, digest) => payerSign(ordinary(box), digest),
    verify,
  };
  const serve = scope => {
    scope.onmessage = e => {
      const {id, name, args} = e.data;
      try { scope.postMessage({id, result: tasks[name](...args)}); } catch (x) { scope.postMessage({id, error: x.message || String(x)}); }
    };
  };

  return {text, hex, bytes, join, random, number, word, equal, sha256, hmac, keccak, shake, keygen, sign, verify, signInternal, verifyInternal, backupKey, dailyKey, gasSecret,
    scrypt, strip, lock, unlock, payerPoint, payerSign, tasks, serve};
}
