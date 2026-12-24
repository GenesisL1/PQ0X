// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// QR codes (ISO/IEC 18004): drawing them, and reading them from a picture or the camera. Everything stays on this device.

const QR = (() => {
  // For each version from 1 to 40: the error correction bytes in a block, and the number of blocks.
  const PER_BLOCK = {
    L: [7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30],
    M: [10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28],
    Q: [13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30, 28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30],
    H: [17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28, 30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30]};
  const BLOCKS = {
    L: [1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25],
    M: [1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49],
    Q: [1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68],
    H: [1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81]};
  const LEVEL = {L: 1, M: 0, Q: 3, H: 2};          // the two bits that stand for a level
  const MASK = [(x, y) => (x + y) % 2, (x, y) => y % 2, x => x % 3, (x, y) => (x + y) % 3, (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2,
    (x, y) => x * y % 2 + x * y % 3, (x, y) => (x * y % 2 + x * y % 3) % 2, (x, y) => ((x + y) % 2 + x * y % 3) % 2];

  // ---- the field of 256 numbers that the error correction counts in

  const EXP = new Uint8Array(512), LOG = new Uint8Array(256);
  for (let i = 0, x = 1; i < 255; i++, x = x << 1 ^ (x & 128 ? 0x11d : 0)) { EXP[i] = EXP[i + 255] = x; LOG[x] = i; }
  const mul = (a, b) => a && b ? EXP[LOG[a] + LOG[b]] : 0;

  // ---- what belongs where in a code

  /** Centers of the small alignment squares. */
  function centers(version) {
    if (version === 1) return [];
    const n = Math.floor(version / 7) + 2, size = 17 + 4 * version, step = version === 32 ? 26 : Math.ceil((size - 13) / (2 * n - 2)) * 2;
    return [6, ...Array.from({length: n - 1}, (_, i) => size - 7 - step * (n - 2 - i))];
  }
  /** Every place that does not carry data, as a Uint8Array with 1 for those. */
  function reserved(version) {
    const size = 17 + 4 * version, out = new Uint8Array(size * size), fill = (x, y, w, h) => { for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) out[j * size + i] = 1; };
    fill(0, 0, 9, 9); fill(size - 8, 0, 8, 9); fill(0, size - 8, 9, 8); fill(6, 0, 1, size); fill(0, 6, size, 1);
    const c = centers(version), last = c.length - 1;
    c.forEach((x, i) => c.forEach((y, j) => { if (!(i === 0 && j === 0 || i === 0 && j === last || i === last && j === 0)) fill(x - 2, y - 2, 5, 5); }));
    if (version > 6) { fill(size - 11, 0, 3, 6); fill(0, size - 11, 6, 3); }
    return out;
  }
  /** The order in which the data runs through the code: two columns at a time, up and down. */
  function path(version) {
    const size = 17 + 4 * version, taken = reserved(version), out = [];
    for (let right = size - 1, up = true; right > 0; right -= 2, up = !up) {
      if (right === 6) right = 5;
      for (let n = 0; n < size; n++) for (const x of [right, right - 1]) { const y = up ? size - 1 - n : n; if (!taken[y * size + x]) out.push([x, y]); }
    }
    return out;
  }
  function check(value, bits, divisor, length) {   // the remainder that protects the format and the version
    let r = value << length;
    for (let i = bits - 1; i >= 0; i--) if (r >> i + length & 1) r ^= divisor << i;
    return value << length | r;
  }
  const formatBits = (level, mask) => check(LEVEL[level] << 3 | mask, 5, 0x537, 10) ^ 0x5412;
  const versionBits = v => check(v, 6, 0x1f25, 12);
  const total = version => Math.floor(path(version).length / 8);
  const room = (version, level) => total(version) - PER_BLOCK[level][version - 1] * BLOCKS[level][version - 1];
  /** The lengths of the data blocks. */
  function shape(version, level) {
    const n = BLOCKS[level][version - 1], data = room(version, level), short = Math.floor(data / n);
    return Array.from({length: n}, (_, i) => short + (i >= n - data % n ? 1 : 0));
  }

  // ---- drawing

  function parity(data, length) {
    let divisor = Uint8Array.of(1);
    for (let i = 0; i < length; i++) {             // multiply by (x - 2^i)
      const next = new Uint8Array(divisor.length + 1);
      divisor.forEach((c, j) => { next[j] ^= c; next[j + 1] ^= mul(c, EXP[i]); });
      divisor = next;
    }
    const rest = new Uint8Array(data.length + length);
    rest.set(data);
    for (let i = 0; i < data.length; i++) { const f = rest[i]; if (f) divisor.forEach((c, j) => { rest[i + j] ^= mul(c, f); }); }
    return rest.slice(data.length);
  }

  /** The dark and light squares of a text, as rows of 0 and 1. */
  function encode(text, level = "M") {
    const data = new TextEncoder().encode(text);
    let version = 1;
    while (version <= 40 && data.length + (version > 9 ? 3 : 2) > room(version, level)) version++;
    if (version > 40) throw new Error("This text is too long for a QR code.");
    const bits = [], put = (value, n) => { for (let i = n - 1; i >= 0; i--) bits.push(value >> i & 1); }, size = 17 + 4 * version, space = room(version, level) * 8;
    put(4, 4); put(data.length, version > 9 ? 16 : 8); data.forEach(b => put(b, 8)); put(0, Math.min(4, space - bits.length));
    while (bits.length % 8) bits.push(0);
    for (let n = 0; bits.length < space; n++) put(n % 2 ? 17 : 236, 8);
    const words = Uint8Array.from({length: bits.length / 8}, (_, i) => parseInt(bits.slice(8 * i, 8 * i + 8).join(""), 2)), ec = PER_BLOCK[level][version - 1];
    let at = 0;
    const blocks = shape(version, level).map(n => { const d = words.slice(at, at += n); return {d, e: parity(d, ec)}; }), stream = [];
    for (let i = 0; i < blocks.at(-1).d.length; i++) for (const b of blocks) if (i < b.d.length) stream.push(b.d[i]);
    for (let i = 0; i < ec; i++) for (const b of blocks) stream.push(b.e[i]);

    const base = new Uint8Array(size * size), set = (x, y, on) => { base[y * size + x] = on ? 1 : 0; }, ring = (cx, cy, r, on) => {
      for (let y = -r; y <= r; y++) for (let x = -r; x <= r; x++) if (cx + x >= 0 && cx + x < size && cy + y >= 0 && cy + y < size) set(cx + x, cy + y, on(Math.max(Math.abs(x), Math.abs(y))));
    };
    for (let i = 8; i < size - 8; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
    for (const [x, y] of [[3, 3], [size - 4, 3], [3, size - 4]]) ring(x, y, 4, d => d !== 2 && d !== 4);
    const c = centers(version), last = c.length - 1;
    c.forEach((x, i) => c.forEach((y, j) => { if (!(i === 0 && j === 0 || i === 0 && j === last || i === last && j === 0)) ring(x, y, 2, d => d !== 1); }));
    if (version > 6) { const v = versionBits(version); for (let i = 0; i < 18; i++) { const a = size - 11 + i % 3, b = Math.floor(i / 3), on = v >> i & 1; set(a, b, on); set(b, a, on); } }
    const way = path(version);
    let best = null;
    for (let mask = 0; mask < 8; mask++) {
      const m = base.slice(), f = formatBits(level, mask), bit = i => f >> i & 1, dot = (x, y, on) => { m[y * size + x] = on; };
      way.forEach(([x, y], i) => { const on = i >> 3 < stream.length ? stream[i >> 3] >> 7 - (i & 7) & 1 : 0; dot(x, y, on ^ (MASK[mask](x, y) === 0 ? 1 : 0)); });
      for (let i = 0; i < 6; i++) dot(8, i, bit(i));
      dot(8, 7, bit(6)); dot(8, 8, bit(7)); dot(7, 8, bit(8));
      for (let i = 9; i < 15; i++) dot(14 - i, 8, bit(i));
      for (let i = 0; i < 8; i++) dot(size - 1 - i, 8, bit(i));
      for (let i = 8; i < 15; i++) dot(8, size - 15 + i, bit(i));
      dot(8, size - 8, 1);
      const cost = penalty(m, size);
      if (!best || cost < best.cost) best = {cost, m};
    }
    return Array.from({length: size}, (_, y) => best.m.slice(y * size, (y + 1) * size));
  }
  /** How hard a code would be to read, by the rules of the standard. */
  function penalty(m, size) {
    let cost = 0, dark = 0;
    for (const at of [(i, j) => i * size + j, (i, j) => j * size + i]) for (let i = 0; i < size; i++) {
      let run = 0, line = 0;
      for (let j = 0; j < size; j++) {
        const on = m[at(i, j)];
        run = j && on === m[at(i, j - 1)] ? run + 1 : 1;
        if (run === 5) cost += 3; else if (run > 5) cost++;
        line = (line << 1 | on) & 2047;
        if (j > 9 && (line === 0b10111010000 || line === 0b00001011101)) cost += 40;
      }
    }
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const on = m[y * size + x];
      dark += on;
      if (x && y && on === m[y * size + x - 1] && on === m[(y - 1) * size + x] && on === m[(y - 1) * size + x - 1]) cost += 3;
    }
    return cost + 10 * Math.floor(Math.abs(dark * 20 - size * size * 10) / (size * size));
  }

  // ---- reading: from squares to text

  /** Repair a block in place. Gives false if it has too many errors. */
  function repair(block, ec) {
    const at = x => block.reduce((s, c) => mul(s, x) ^ c, 0), syndromes = Array.from({length: ec}, (_, i) => at(EXP[i]));
    if (syndromes.every(s => !s)) return true;
    let sigma = [1], old = [1], length = 0, gap = 1, b = 1;                  // Berlekamp and Massey: the shortest rule that gives the syndromes
    for (let n = 0; n < ec; n++) {
      let d = syndromes[n];
      for (let i = 1; i <= length; i++) d ^= mul(sigma[i] ?? 0, syndromes[n - i]);
      if (!d) { gap++; continue; }
      const f = EXP[(LOG[d] + 255 - LOG[b]) % 255], next = sigma.slice();
      old.forEach((c, i) => { next[i + gap] = (next[i + gap] ?? 0) ^ mul(f, c); });
      for (let i = 0; i < next.length; i++) next[i] ??= 0;
      if (2 * length <= n) { length = n + 1 - length; old = sigma; b = d; gap = 1; } else gap++;
      sigma = next;
    }
    const places = [];
    for (let i = 0; i < block.length; i++) if (!sigma.reduce((s, c, k) => s ^ mul(c, EXP[(255 - i) * k % 255]), 0)) places.push(i);
    if (places.length !== length || 2 * length > ec) return false;
    const omega = Array.from({length: ec}, (_, i) => { let s = 0; for (let k = 0; k <= i; k++) s ^= mul(sigma[k] ?? 0, syndromes[i - k]); return s; });
    for (const p of places) {                      // Forney: how much each of them is off
      const inv = EXP[(255 - p) % 255], top = omega.reduceRight((s, c) => mul(s, inv) ^ c, 0);
      let below = 0;
      for (let k = 1; k < sigma.length; k += 2) below ^= mul(sigma[k], EXP[LOG[inv] * (k - 1) % 255]);
      if (!below) return false;
      block[block.length - 1 - p] ^= top ? EXP[(LOG[top] + 255 - LOG[below] + p) % 255] : 0;
    }
    return Array.from({length: ec}, (_, i) => at(EXP[i])).every(s => !s);
  }
  const distance = (a, b) => { let n = 0; for (let x = a ^ b; x; x &= x - 1) n++; return n; };

  /** The text of a code from its squares, or null. `at(x, y)` is 1 for a dark one. */
  function read(at, size) {
    const version = (size - 17) / 4;
    if (!Number.isInteger(version) || version < 1 || version > 40) return null;
    let one = 0, other = 0;
    for (let i = 0; i < 6; i++) one |= at(8, i) << i;
    one |= at(8, 7) << 6 | at(8, 8) << 7 | at(7, 8) << 8;
    for (let i = 9; i < 15; i++) one |= at(14 - i, 8) << i;
    for (let i = 0; i < 8; i++) other |= at(size - 1 - i, 8) << i;
    for (let i = 8; i < 15; i++) other |= at(8, size - 15 + i) << i;
    const formats = Object.keys(LEVEL).flatMap(level => MASK.map((_, mask) => ({level, mask, off: Math.min(distance(one, formatBits(level, mask)), distance(other, formatBits(level, mask)))})));
    const {level, mask, off} = formats.reduce((a, b) => b.off < a.off ? b : a);
    if (off > 3) return null;
    const bits = path(version).map(([x, y]) => at(x, y) ^ (MASK[mask](x, y) === 0 ? 1 : 0)), count = bits.length >> 3, ec = PER_BLOCK[level][version - 1];
    const words = Uint8Array.from({length: count}, (_, i) => { let b = 0; for (let k = 0; k < 8; k++) b = b << 1 | bits[8 * i + k]; return b; });
    const lengths = shape(version, level), blocks = lengths.map(n => new Uint8Array(n + ec));
    let w = 0;
    for (let i = 0; i < lengths.at(-1); i++) blocks.forEach((b, k) => { if (i < lengths[k]) b[i] = words[w++]; });
    for (let i = 0; i < ec; i++) blocks.forEach((b, k) => { b[lengths[k] + i] = words[w++]; });
    if (!blocks.every(b => repair(b, ec))) return null;
    return letters(blocks.flatMap((b, k) => [...b.subarray(0, lengths[k])]), version);
  }
  function letters(data, version) {
    let at = 0;
    const take = n => { let v = 0; for (let i = 0; i < n; i++, at++) v = v * 2 + (data[at >> 3] >> 7 - (at & 7) & 1); return v; }, left = () => data.length * 8 - at, out = [];
    const big = version < 10 ? 0 : version < 27 ? 1 : 2, ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:", add = s => out.push(...new TextEncoder().encode(s));
    while (left() >= 4) {
      const mode = take(4);
      if (mode === 0) break;
      if (mode === 1) {
        let n = take([10, 12, 14][big]);
        for (; n >= 3; n -= 3) add(String(take(10)).padStart(3, "0"));
        if (n) add(String(take(n === 2 ? 7 : 4)).padStart(n, "0"));
      } else if (mode === 2) {
        let n = take([9, 11, 13][big]);
        for (; n >= 2; n -= 2) { const v = take(11); add(ALNUM[Math.floor(v / 45)] + ALNUM[v % 45]); }
        if (n) add(ALNUM[take(6)]);
      } else if (mode === 4) {
        const n = take(big ? 16 : 8);
        if (left() < 8 * n) return null;
        for (let i = 0; i < n; i++) out.push(take(8));
      } else if (mode === 7) {
        if (take(1)) take(take(1) ? 14 : 14); else take(7);                  // which letters are used. Everything here is read as UTF-8
      } else return null;
    }
    for (const letters of ["utf-8", "iso-8859-1"]) try { return new TextDecoder(letters, {fatal: true}).decode(Uint8Array.from(out)); } catch { /* try the older one */ }
    return null;
  }

  // ---- reading: from a picture to squares

  /** Dark and light of a grey picture, each place compared with its surroundings. */
  function contrast(grey, w, h) {
    const B = 8, bw = Math.ceil(w / B), bh = Math.ceil(h / B), level = new Float32Array(bw * bh), out = new Uint8Array(w * h);
    for (let by = 0; by < bh; by++) for (let bx = 0; bx < bw; bx++) {
      let sum = 0, min = 255, max = 0, n = 0;
      for (let y = by * B; y < Math.min(h, (by + 1) * B); y++) for (let x = bx * B; x < Math.min(w, (bx + 1) * B); x++, n++) { const v = grey[y * w + x]; sum += v; if (v < min) min = v; if (v > max) max = v; }
      let t = sum / n;
      if (max - min < 24) {                        // an even area: light, unless its neighbours say otherwise
        t = min / 2;
        if (bx && by) { const near = (level[by * bw + bx - 1] + level[(by - 1) * bw + bx] * 2 + level[(by - 1) * bw + bx - 1]) / 4; if (min < near) t = near; }
      }
      level[by * bw + bx] = t;
    }
    for (let by = 0; by < bh; by++) for (let bx = 0; bx < bw; bx++) {
      let sum = 0, n = 0;
      for (let y = Math.max(0, by - 2); y <= Math.min(bh - 1, by + 2); y++) for (let x = Math.max(0, bx - 2); x <= Math.min(bw - 1, bx + 2); x++, n++) sum += level[y * bw + x];
      for (let y = by * B; y < Math.min(h, (by + 1) * B); y++) for (let x = bx * B; x < Math.min(w, (bx + 1) * B); x++) out[y * w + x] = grey[y * w + x] <= sum / n ? 1 : 0;
    }
    return out;
  }

  const fits = (r, loose = .5) => { const m = (r[0] + r[1] + r[2] + r[3] + r[4]) / 7; return r.every(Boolean) && m >= 1 && Math.abs(r[2] - 3 * m) < 3 * m * loose && [0, 1, 3, 4].every(i => Math.abs(r[i] - m) < m * loose); };

  /** Runs of 1:1:3:1:1 through a point in a direction. Gives the middle of the center run as a shift, and the size of a square. */
  function cross(dark, w, h, x0, y0, dx, dy, most) {
    const at = t => { const x = Math.round(x0 + t * dx), y = Math.round(y0 + t * dy); return x < 0 || y < 0 || x >= w || y >= h ? -1 : dark[y * w + x]; }, r = [0, 0, 0, 0, 0];
    if (at(0) !== 1) return null;
    let a = 0, b = 1;
    while (at(a) === 1 && r[2] <= most) { r[2]++; a--; }
    const start = a;
    while (at(b) === 1 && r[2] <= most) { r[2]++; b++; }
    const end = b;
    while (at(a) === 0 && r[1] <= most) { r[1]++; a--; }
    while (at(a) === 1 && r[0] <= most) { r[0]++; a--; }
    while (at(b) === 0 && r[3] <= most) { r[3]++; b++; }
    while (at(b) === 1 && r[4] <= most) { r[4]++; b++; }
    return fits(r, .6) ? {shift: (start + end) / 2, unit: (r[0] + r[1] + r[2] + r[3] + r[4]) / 7 * Math.hypot(dx, dy)} : null;
  }

  /** The big squares in the corners: [{x, y, unit, seen}] */
  function corners(dark, w, h) {
    const found = [];
    for (let y = 0; y < h; y += 2) {
      let r = [0, 0, 0, 0, 0], now = 0;
      const look = end => {
        if (!fits(r)) return;
        const x = end - r[4] - r[3] - r[2] / 2, most = r[2] * 2, down = cross(dark, w, h, Math.floor(x), y, 0, 1, most);
        if (!down) return;
        const cy = y + down.shift, over = cross(dark, w, h, Math.floor(x), Math.round(cy), 1, 0, most);
        if (!over || Math.max(over.unit, down.unit) > 1.9 * Math.min(over.unit, down.unit)) return;
        const cx = Math.floor(x) + over.shift, unit = (over.unit + down.unit) / 2;
        if (!cross(dark, w, h, Math.round(cx), Math.round(cy), 1, 1, most) && !cross(dark, w, h, Math.round(cx), Math.round(cy), 1, -1, most)) return;
        const near = found.find(f => Math.hypot(f.x - cx, f.y - cy) < 3 * unit && Math.abs(f.unit - unit) < Math.max(1, unit));
        if (near) { const n = near.seen++; near.x = (near.x * n + cx) / (n + 1); near.y = (near.y * n + cy) / (n + 1); near.unit = (near.unit * n + unit) / (n + 1); } else found.push({x: cx, y: cy, unit, seen: 1});
      };
      for (let x = 0; x <= w; x++) {
        const on = x < w ? dark[y * w + x] : -1;
        if (on === (now % 2 ? 0 : 1)) { r[now]++; continue; }
        if (now === 4) { look(x); r = [r[2], r[3], r[4], on === 0 ? 1 : 0, 0]; now = 3; } else if (now === 0 && !r[0]) continue; else { now++; r[now] = 1; }
      }
    }
    return found;
  }

  /** The mapping from the squares of a code to the places in the picture, through four points of each. */
  function mapping(from, to) {
    const square = ([[x0, y0], [x1, y1], [x2, y2], [x3, y3]]) => {           // from the unit square to these points
      const dx = x0 - x1 + x2 - x3, dy = y0 - y1 + y2 - y3, a = x1 - x2, b = x3 - x2, c = y1 - y2, d = y3 - y2, q = a * d - b * c, g = (dx * d - b * dy) / q, k = (a * dy - dx * c) / q;
      return [x1 - x0 + g * x1, x3 - x0 + k * x3, x0, y1 - y0 + g * y1, y3 - y0 + k * y3, y0, g, k, 1];
    };
    const [a, b, c, d, e, f, g, i, j] = square(from), inverse = [e * j - f * i, c * i - b * j, b * f - c * e, f * g - d * j, a * j - c * g, c * d - a * f, d * i - e * g, b * g - a * i, a * e - b * d], s = square(to);
    const m = [0, 1, 2].flatMap(r => [0, 1, 2].map(col => s[3 * r] * inverse[col] + s[3 * r + 1] * inverse[3 + col] + s[3 * r + 2] * inverse[6 + col]));
    return (x, y) => { const z = m[6] * x + m[7] * y + m[8]; return [(m[0] * x + m[1] * y + m[2]) / z, (m[3] * x + m[4] * y + m[5]) / z]; };
  }

  /** Places that look like the small square near the fourth corner, the best ones first. u and v are the steps from one square of the code to the next. */
  function smallSquares(dark, w, h, x0, y0, u, v) {
    const at = (x, y) => { const i = Math.round(x), j = Math.round(y); return i < 0 || j < 0 || i >= w || j >= h ? -1 : dark[j * w + i]; };
    const unit = (Math.hypot(...u) + Math.hypot(...v)) / 2, R = Math.ceil(unit * 9), spots = [];
    const run = (x, y, dx, dy) => {                // a dark center that is as wide as one square
      let a = 0, b = 0;
      while (at(x + (a - 1) * dx, y + (a - 1) * dy) === 1 && b - a < 3 * unit) a--;
      while (at(x + (b + 1) * dx, y + (b + 1) * dy) === 1 && b - a < 3 * unit) b++;
      return b - a + 1 >= unit * .4 && b - a + 1 <= unit * 1.9 ? (a + b) / 2 : null;
    };
    for (let y = Math.max(0, Math.round(y0 - R)); y < Math.min(h, y0 + R); y++) for (let x = Math.max(0, Math.round(x0 - R)); x < Math.min(w, x0 + R); x++) {
      if (!dark[y * w + x]) continue;
      const sx = run(x, y, 1, 0);
      if (sx === null) { while (x < w && dark[y * w + x]) x++; continue; }
      const sy = run(x + sx, y, 0, 1);
      if (sy === null) continue;
      const cx = x + sx, cy = y + sy, near = spots.find(s => Math.hypot(s.x - cx, s.y - cy) < unit * .5);
      if (near) { const n = near.n++; near.x = (near.x * n + cx) / (n + 1); near.y = (near.y * n + cy) / (n + 1); } else spots.push({x: cx, y: cy, n: 1});
    }
    for (const s of spots) {                       // light around the center, and dark around that. Nobody knows the size here exactly, so try a few
      s.good = 0;
      for (const f of [.75, .88, 1, 1.14, 1.3]) {
        let good = 0;
        for (let i = -2; i < 3; i++) for (let j = -2; j < 3; j++) if (at(s.x + f * (i * u[0] + j * v[0]), s.y + f * (i * u[1] + j * v[1])) === (Math.max(Math.abs(i), Math.abs(j)) === 1 ? 0 : 1)) good++;
        s.good = Math.max(s.good, good);
      }
    }
    return spots.filter(s => s.good > 18).sort((a, b) => b.good - a.good || Math.hypot(a.x - x0, a.y - y0) - Math.hypot(b.x - x0, b.y - y0)).slice(0, 5).map(s => [s.x, s.y]);
  }

  /** The text of the first code in a grey picture, or null. */
  function find(grey, w, h) {
    const dark = contrast(grey, w, h);
    for (const picture of [dark, dark.map(v => v ^ 1)]) {
      const all = corners(picture, w, h).sort((a, b) => b.seen - a.seen).slice(0, 9), groups = [];
      for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) for (let k = j + 1; k < all.length; k++) {
        const t = [all[i], all[j], all[k]], d = (a, b) => Math.hypot(a.x - b.x, a.y - b.y), units = t.map(p => p.unit);
        const sides = [[d(t[1], t[2]), t[0], t[1], t[2]], [d(t[0], t[2]), t[1], t[0], t[2]], [d(t[0], t[1]), t[2], t[0], t[1]]].sort((a, b) => b[0] - a[0]);
        const [long, corner, p, q] = sides[0], a = sides[1][0], b = sides[2][0];
        if (Math.max(...units) > 2 * Math.min(...units) || b < 10 * Math.min(...units) || a > 2 * b) continue;
        const [tr, bl] = (p.x - corner.x) * (q.y - corner.y) - (p.y - corner.y) * (q.x - corner.x) > 0 ? [p, q] : [q, p];
        groups.push({off: Math.abs(long * long / (a * a + b * b) - 1) + (a / b - 1) + (Math.max(...units) / Math.min(...units) - 1) - .02 * (t[0].seen + t[1].seen + t[2].seen), tl: corner, tr, bl, a, b});
      }
      for (const g of groups.sort((x, y) => x.off - y.off).slice(0, 12)) {
        const text = group(picture, w, h, g);
        if (text !== null) return text;
      }
    }
    return null;
  }
  function group(dark, w, h, {tl, tr, bl}) {
    // The size of a square as it is seen along the two sides, because a code that is held at an angle gets smaller to one side.
    const along = (p, q) => { const n = Math.hypot(q.x - p.x, q.y - p.y), u = [p, q].map((c, i) => cross(dark, w, h, c.x, c.y, (q.x - p.x) / n * (i ? -1 : 1), (q.y - p.y) / n * (i ? -1 : 1), n)?.unit ?? c.unit); return n / ((u[0] + u[1]) / 2); };
    const guess = (along(tl, tr) + along(tl, bl)) / 2 + 7, near = 17 + 4 * Math.round((guess - 17) / 4), fourth = [tr.x + bl.x - tl.x, tr.y + bl.y - tl.y];
    for (const size of [near, near - 4, near + 4, near + 8]) {
      if (size < 21 || size > 177) continue;
      const places = [[fourth, size - 3.5]], n = size - 7, part = 1 - 3 / n;
      if (size > 21) places.unshift(...smallSquares(dark, w, h, tl.x + part * (fourth[0] - tl.x), tl.y + part * (fourth[1] - tl.y), [(tr.x - tl.x) / n, (tr.y - tl.y) / n], [(bl.x - tl.x) / n, (bl.y - tl.y) / n]).map(p => [p, size - 6.5]));
      for (const [p, end] of places) for (const flip of [false, true]) {
        const m = mapping([[3.5, 3.5], [size - 3.5, 3.5], [end, end], [3.5, size - 3.5]], flip ? [[tl.x, tl.y], [bl.x, bl.y], p, [tr.x, tr.y]] : [[tl.x, tl.y], [tr.x, tr.y], p, [bl.x, bl.y]]), grid = new Uint8Array(size * size);
        let out = false;
        for (let y = 0; y < size && !out; y++) for (let x = 0; x < size; x++) {
          const [px, py] = m(x + .5, y + .5), i = Math.round(px), j = Math.round(py);
          if (!(i >= 0 && j >= 0 && i < w && j < h)) { out = true; break; }
          grid[y * size + x] = dark[j * w + i];
        }
        const text = out ? null : read((x, y) => grid[y * size + x], size);
        if (text) return text;
      }
    }
    return null;
  }
  /** The mean of each place and its eight neighbours, against the noise of a camera. */
  function smooth(grey, w, h) {
    const out = grey.slice();
    for (let y = 1; y < h - 1; y++) for (let x = 1, i = y * w + 1; x < w - 1; x++, i++) {
      out[i] = (grey[i - w - 1] + grey[i - w] + grey[i - w + 1] + grey[i - 1] + grey[i] + grey[i + 1] + grey[i + w - 1] + grey[i + w] + grey[i + w + 1]) / 9;
    }
    return out;
  }
  const greyOf = ({data, width, height}) => { const g = new Uint8Array(width * height); for (let i = 0; i < g.length; i++) g[i] = (data[4 * i] * 77 + data[4 * i + 1] * 150 + data[4 * i + 2] * 29) >> 8; return g; };
  /** `turns` says how often to smooth the picture. A still picture is tried three times, and the camera goes through them from one frame to the next. */
  function scan(image, turns = [0, 1, 2]) {
    for (const n of turns) {
      let grey = greyOf(image);
      for (let i = 0; i < n; i++) grey = smooth(grey, image.width, image.height);
      const text = find(grey, image.width, image.height);
      if (text !== null) return text;
    }
    return null;
  }
  return {encode, find, read, scan, smooth};
})();
