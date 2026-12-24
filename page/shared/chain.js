// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// The contract ABI, the networks with their nodes, and the ordinary transactions that pay for gas. Like abi.py and chain.py.

const $ = id => document.getElementById(id);
const D = JSON.parse($("data").textContent);
const X = core(D.contract);
const {hex, bytes, join, keccak, text: utf8} = X;
const hx = b => "0x" + hex(b);
const ZERO = "0x" + "00".repeat(20);
const qty = n => "0x" + BigInt(n).toString(16);
const same = (a, b) => typeof a === "string" && typeof b === "string" && a.toLowerCase() === b.toLowerCase();
const wait = ms => new Promise(done => setTimeout(done, ms));

/** Something that a person did or has to know. Its message is shown as it is. */
class Stop extends Error {}
/** The node answered with an error. */
class NodeError extends Error { constructor(error) { super(String(error?.message ?? "The node refused the request.")); this.code = error?.code; this.error = error; } }
/** The node may or may not have got the question. */
class NoAnswer extends Error {}

// ------------------------------------------------------------------ addresses

/** An address with the capital letters that catch typing mistakes (ERC-55). */
function checksum(address) {
  const low = hex(bytes(address));
  if (low.length !== 40) throw new Stop("An address has 20 bytes.");
  const h = hex(keccak(utf8(low)));
  return "0x" + [...low].map((c, i) => parseInt(h[i], 16) > 7 ? c.toUpperCase() : c).join("");
}
function parseAddress(input) {
  const t = String(input).trim();
  if (!/^0x[0-9a-fA-F]{40}$/.test(t)) throw new Stop("An address is 0x and 40 characters.");
  const good = checksum(t), body = t.slice(2);
  if (body !== body.toLowerCase() && body !== body.toUpperCase() && t !== good) throw new Stop("This address has a typing mistake. Its capital letters do not fit.");
  return good;
}
const isAddress = t => { try { parseAddress(t); return true; } catch { return false; } };
const brief = a => `${a.slice(0, 6)}…${a.slice(-4)}`;
const created = (by, n) => checksum(keccak(Uint8Array.of(0xd6, 0x94), bytes(by), Uint8Array.of(n || 0x80)).slice(12));
const create2 = (by, salt, initHash) => checksum(keccak(Uint8Array.of(0xff), bytes(by), salt, initHash).slice(12));

// ------------------------------------------------------------------------ ABI

/** "a,(b,c)[],d" as a list. */
function parts(inner) {
  const out = [];
  let depth = 0, at = 0;
  [...inner].forEach((c, i) => {
    depth += (c === "(") - (c === ")");
    if (c === "," && !depth) { out.push(inner.slice(at, i)); at = i + 1; }
  });
  return inner ? [...out, inner.slice(at)] : [];
}
function kindOf(t) {
  if (t.endsWith("]")) { const at = t.lastIndexOf("["), n = t.slice(at + 1, -1); return {array: t.slice(0, at), size: n ? Number(n) : null}; }
  return t.startsWith("(") ? {tuple: parts(t.slice(1, -1))} : {one: t};
}
function dynamic(t) {
  const k = kindOf(t);
  return k.array !== undefined ? k.size === null || dynamic(k.array) : k.tuple ? k.tuple.some(dynamic) : t === "bytes" || t === "string";
}
function width(t) {
  const k = kindOf(t);
  return k.array !== undefined ? k.size * width(k.array) : k.tuple ? k.tuple.reduce((n, x) => n + width(x), 0) : 32;
}
const padded = raw => join(raw, new Uint8Array((32 - raw.length % 32) % 32));

function encode(types, values) {
  if (types.length !== values.length) throw new Stop(`${types.length} values are needed here, and there are ${values.length}.`);
  let at = types.reduce((n, t) => n + (dynamic(t) ? 32 : width(t)), 0);
  const heads = [], tails = [];
  types.forEach((t, i) => {
    const data = encodeOne(t, values[i]);
    if (dynamic(t)) { heads.push(X.word(at)); tails.push(data); at += data.length; } else heads.push(data);
  });
  return join(...heads, ...tails);
}
function encodeOne(t, v) {
  const k = kindOf(t);
  if (k.tuple) return encode(k.tuple, [...v]);
  if (k.array !== undefined) {
    if (!Array.isArray(v)) throw new Stop(`${t} needs a list.`);
    if (k.size !== null && v.length !== k.size) throw new Stop(`${t} needs ${k.size} values.`);
    const body = encode(v.map(() => k.array), v);
    return k.size !== null ? body : join(X.word(v.length), body);
  }
  if (t === "string" || t === "bytes") { const raw = t === "string" ? utf8(String(v)) : bytes(v); return join(X.word(raw.length), padded(raw)); }
  if (t === "address") return join(new Uint8Array(12), bytes(parseAddress(v)));
  if (t === "bool") { if (typeof v !== "boolean") throw new Stop("A bool is true or false."); return X.word(v ? 1 : 0); }
  const m = /^(bytes|uint|int)(\d+)$/.exec(t), n = Number(m?.[2]);
  if (m?.[1] === "bytes" && n >= 1 && n <= 32) {
    const raw = bytes(v);
    if (raw.length !== n) throw new Stop(`${t} needs ${n} bytes, and these are ${raw.length}.`);
    return padded(raw);
  }
  if (m && m[1] !== "bytes" && n % 8 === 0 && n >= 8 && n <= 256) {
    let x;
    try { x = BigInt(v); } catch { throw new Stop(`${t} needs a whole number.`); }
    const low = m[1] === "int" ? -(1n << BigInt(n - 1)) : 0n, high = 1n << BigInt(m[1] === "int" ? n - 1 : n);
    if (x < low || x >= high) throw new Stop(`${x} does not fit into ${t}.`);
    return X.word(BigInt.asUintN(256, x));
  }
  throw new Stop(`The type ${t} is not supported.`);
}

/** Numbers come back as BigInt, addresses with their checksum, and bytes as Uint8Array. */
function decode(types, data, base = 0) {
  const out = [];
  let at = base;
  for (const t of types) {
    if (dynamic(t)) { out.push(decodeOne(t, data, base + small(data, at))); at += 32; } else { out.push(decodeOne(t, data, at)); at += width(t); }
  }
  return out;
}
function wordAt(data, at) {
  if (at + 32 > data.length) throw new Error("The data is too short.");
  return data.subarray(at, at + 32);
}
function small(data, at) {                         // a length or an offset
  const n = X.number(wordAt(data, at));
  if (n > BigInt(data.length)) throw new Error("The data is too short.");
  return Number(n);
}
function decodeOne(t, data, at) {
  const k = kindOf(t);
  if (k.tuple) return decode(k.tuple, data, at);
  if (k.array !== undefined) return k.size === null ? decode(Array(small(data, at)).fill(k.array), data, at + 32) : decode(Array(k.size).fill(k.array), data, at);
  const w = wordAt(data, at);
  if (t === "string" || t === "bytes") {
    const n = small(data, at), raw = data.slice(at + 32, at + 32 + n);
    if (raw.length !== n) throw new Error("The data is too short.");
    return t === "string" ? new TextDecoder().decode(raw) : raw;
  }
  if (t === "address") return checksum(w.slice(12));
  if (t === "bool") return w[31] !== 0;
  if (t.startsWith("bytes")) return w.slice(0, Number(t.slice(5)));
  return t.startsWith("int") ? BigInt.asIntN(256, X.number(w)) : X.number(w);
}

const selector = signature => keccak(utf8(signature)).slice(0, 4);
const callData = (signature, ...values) => join(selector(signature), encode(parts(signature.slice(signature.indexOf("(") + 1, -1)), values));

// PQ0X itself. These tables come from the compiled contract.
const PQ0X = {
  call(name, ...values) { const [s, types] = D.abi.functions[name]; return join(bytes(s), encode(types, values)); },
  selector: name => hex(bytes(D.abi.functions[name][0])),
  result(name, data) { const out = decode(D.abi.functions[name][2], data); return out.length === 1 ? out[0] : out; },
  /** [name, values] of an error that the contract or a token raised, or null. */
  error(data) {
    const s = hex(data.slice(0, 4)), known = D.abi.errors[s] ?? {"08c379a0": ["Error", ["string"]], "4e487b71": ["Panic", ["uint256"]]}[s];
    try { return known ? [known[0], decode(known[1], data.slice(4))] : null; } catch { return null; }
  },
  topic: name => Object.keys(D.abi.events).find(t => D.abi.events[t][0] === name),
  /** {name, field: value ...} of a log entry, or null. */
  event(log) {
    const known = D.abi.events[log.topics[0]];
    if (!known) return null;
    const plain = known[1].filter(i => !i[2]), out = {name: known[0]}, values = decode(plain.map(i => i[1]), bytes(log.data));
    plain.forEach((i, n) => { out[i[0]] = values[n]; });
    known[1].filter(i => i[2]).forEach((i, n) => { [out[i[0]]] = decode([i[1]], bytes(log.topics[n + 1])); });
    return out;
  },
};

// ------------------------------------------------------------------- networks

/** The networks that this page knows and those that a person added. */
const networks = () => [...D.networks, ...(store.data.added ?? [])].map(n => ({...n, node: store.data.nodes?.[n.id] ?? n.node}));
const netOf = id => networks().find(n => n.id === Number(id)) ?? null;
const known = id => D.networks.some(n => n.id === Number(id));
const chainName = id => netOf(id) ? `${netOf(id).name} (${id})` : `chain ${id}`;
const coinOf = id => netOf(id)?.coin ?? "coins";
const netName = n => n.name.replace(/ \(.*\)$/, "");
const host = url => { try { return new URL(url).host; } catch { return String(url); } };
const exploreTx = (net, hash) => net.explorer ? `${net.explorer}/tx/${hash}` : null;
const exploreAddress = (net, address) => net.explorer ? `${net.explorer}/address/${address}` : null;

/** Eight questions at once are enough for one node. The others wait for their turn, because public nodes turn away whoever asks for hundreds of things in the same moment. A node that has said nothing for half
    a minute does not keep them waiting: they end with that one. A transaction never waits. */
const lines = new Map();
const lineAt = url => { if (!lines.has(url)) lines.set(url, {open: 0, waiting: []}); return lines.get(url); };
async function post(url, method, params) {
  if (navigator.onLine === false && !/^http:\/\/(localhost|127\.)/.test(url)) throw new NoAnswer("This device is offline.");
  if (method === "eth_sendRawTransaction") return ask_(url, method, params);
  const line = lineAt(url);
  if (line.open < 8) line.open++; else await new Promise((go, no) => line.waiting.push({go, no}));
  try { return await ask_(url, method, params); } finally { const next = line.waiting.shift(); if (next) next.go(); else line.open--; }
}
async function ask_(url, method, params) {
  for (let turn = 1; ; turn++) {
    const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 30000);
    let reply, body, answer = null;
    try {
      reply = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({jsonrpc: "2.0", id: 1, method, params}), signal: stop.signal, referrerPolicy: "no-referrer", credentials: "omit"});
      body = await reply.text();
    } catch {
      if (stop.signal.aborted) for (const x of lineAt(url).waiting.splice(0)) x.no(new NoAnswer(`${host(url)} did not answer.`));
      throw new NoAnswer(`${host(url)} did not answer.`);
    } finally {
      clearTimeout(timer);
    }
    try { answer = JSON.parse(body); } catch { /* handled below */ }
    if (reply.status === 429 || /rate limit|too many requests/i.test(answer?.error?.message ?? "")) {
      if (turn > 4) throw new NoAnswer(`${host(url)} has too many requests right now.`);
      await wait(900 * turn);
      continue;
    }
    if (answer?.error) throw new NodeError(answer.error);
    if (!answer || typeof answer !== "object" || !("result" in answer)) throw new NoAnswer(`${host(url)} gave no usable answer (${reply.status}).`);
    return answer.result;
  }
}

const rightChain = new Map();                      // node URL -> the chain it belongs to, asked once per visit

/** Ask a network's node. Its first answer has to show that it belongs to that network. */
async function rpc(net, method, ...params) {
  if (!net.node) throw new Stop(`There is no node for ${net.name} yet. Enter one in the network settings.`);
  if (!rightChain.has(net.node)) rightChain.set(net.node, Number(await post(net.node, "eth_chainId", [])));
  const id = rightChain.get(net.node);
  if (id !== net.id) { rightChain.delete(net.node); throw new Stop(`${host(net.node)} is a node of ${chainName(id)}, not of ${net.name}. Change it in the network settings.`); }
  return post(net.node, method, params);
}

/** The nodes to ask about old blocks: the one of the network, and behind it those of the list that keep more of them. Whoever has entered a node of his own is asked through that one only. */
const nodesOf = net => [net, ...(store.data.nodes?.[net.id] ? [] : net.past ?? []).map(node => ({...net, node}))];
/** Did a node refuse, or not answer? Then another one may do better. Everything else is a mistake, and stays one. */
const refused = e => { if (e instanceof NodeError || e instanceof NoAnswer || e instanceof Stop) return null; throw e; };
/** Something old, a transaction for example, from the first of these nodes that has it. */
async function fromPast(net, method, ...params) {
  let why = null;
  for (const node of nodesOf(net)) {
    const got = await rpc(node, method, ...params).catch(e => { refused(e); why ??= e; return null; });
    if (got) return got;
  }
  if (why) throw why;
  return null;
}
/** A block from before the first day of this contract, so nothing of it is in an older one. 1 if no node says when its blocks were. */
async function dayOne(net, top) {
  for (let back = 100000; back < top; back *= 2) {
    const block = await fromPast(net, "eth_getBlockByNumber", qty(top - back), false).catch(refused);
    if (!block?.timestamp) break;
    if (Number(block.timestamp) < D.released) return top - back;
  }
  return 1;
}

const codeAt = (net, address) => rpc(net, "eth_getCode", address, "latest").then(bytes);
const balanceOf = (net, address) => rpc(net, "eth_getBalance", address, "latest").then(BigInt);
const ethCall = (net, to, data, from = ZERO, gas = null, block = null) => rpc(net, "eth_call", {from, to, data: hx(data), ...(gas ? {gas: qty(gas)} : {})}, block === null ? "latest" : qty(block)).then(bytes);
const latest = net => rpc(net, "eth_getBlockByNumber", "latest", false);
const chainTime = net => latest(net).then(b => Number(b.timestamp));

/** One answer from a token or any other contract. */
async function read(net, contract, kind, question, ...values) {
  try {
    return decode([kind], await ethCall(net, contract, callData(question, ...values)))[0];
  } catch (e) {
    if (e instanceof NoAnswer || e instanceof Stop) throw e;
    throw new Stop(`The contract at ${contract} does not answer ${question}. Is the address right, and the network?`);
  }
}

/** How many transactions an account has sent. `waiting` also counts those that are not in a block yet. */
async function sentBy(net, address, waiting = false) {
  if (waiting) try { return Number(await rpc(net, "eth_getTransactionCount", address, "pending")); } catch (e) { if (!(e instanceof NodeError)) throw e; }
  return Number(await rpc(net, "eth_getTransactionCount", address, "latest"));
}

/** What a unit of gas costs now, the most to offer for it and the tip in both. With this offer a transaction stays valid until the base fee has doubled. */
async function feesOf(net) {
  const base = BigInt((await latest(net)).baseFeePerGas ?? 0);
  let tip;
  try { tip = BigInt(await rpc(net, "eth_maxPriorityFeePerGas")); } catch (e) {
    if (!(e instanceof NodeError)) throw e;
    tip = BigInt(await rpc(net, "eth_gasPrice")) - base;
    if (tip < 0n) tip = 0n;
  }
  return {now: base + tip, most: 2n * base + tip, tip};
}
/** Does a network charge all the gas that a transaction offers, and not only what it uses? Monad does. Others can change to that, so this page also goes by what its own transactions have cost there. */
const chargesAll = net => Boolean(net.chargesLimit || store.data.whole?.[net.id]);
function learnBilling(net, all) {
  if (!net.chargesLimit && chargesAll(net) !== all) store.save(d => { d.whole = {...d.whole, [net.id]: all}; });
}
/** What a transaction is likely to cost, the most it can cost, and what it has to offer at least to be taken now. The next block can raise the base fee by an eighth. */
async function priceOf(net, {gas, limit}) {
  const {now, most, tip} = await feesOf(net);
  return {likely: BigInt(chargesAll(net) ? limit : gas) * now, most: BigInt(limit) * most, least: BigInt(limit) * (now + (now - tip) / 8n), limit: BigInt(limit), now};
}

/** Does a network have Ethereum's coming gas rules already, where new storage and new contracts cost several times as much? A free trial that stores one value shows it. */
const dearer = net => rpc(net, "eth_call", {data: D.probe, gas: qty(1_000_000)}, "latest").then(x => BigInt(x) > 60_000n, e => { if (e instanceof NodeError) return false; throw e; });

/** What a rollup of the OP kind takes on top of the gas at most: `data` for the data of a transaction with this many bytes, and `operator` for the one who runs the network, for this much gas. Its own contract
    says both, at the same address on all of them. An older one has no fee for the operator. null if a network counts this in another way, or if it did not answer both questions. */
async function chargesOf(net, size, gas) {
  if (!net.dataFee) return null;
  const ask = (question, n) => read(net, "0x420000000000000000000000000000000000000F", "uint256", question, n).catch(e => e instanceof NoAnswer ? undefined : null);
  const [data, operator] = await Promise.all([ask("getL1FeeUpperBound(uint256)", size), ask("getOperatorFee(uint256)", gas)]);
  return data === null || data === undefined || operator === undefined ? null : {data, operator: operator ?? 0n};
}
const dataFeeOf = (net, size, gas) => chargesOf(net, size, gas).then(x => x && x.data + x.operator);
/** What a transaction has cost whoever sent it: `all` of it, and what of that was no gas, `data` for the data and `operator` for the one who runs the network. The receipts of rollups of the OP kind name
    both, the second one as an amount for each unit of gas and one for each transaction, counted as since their Jovian upgrade. Other networks have neither, or count it as gas. `part` says that a receipt of
    such a rollup has no fee for data in it, as some nodes leave it out: then `all` is less than the transaction has cost. `all` is null if a node does not say what the gas has cost. */
function costOf(net, receipt) {
  const has = key => /^0x[0-9a-f]+$/i.test(receipt[key] ?? ""), n = key => has(key) ? BigInt(receipt[key]) : 0n, gas = n("gasUsed"), data = n("l1Fee"), operator = gas * n("operatorFeeScalar") * 100n + n("operatorFeeConstant");
  return {gas, data, operator, all: has("effectiveGasPrice") ? gas * n("effectiveGasPrice") + data + operator : null, part: net.dataFee === "l1Fee" && !has("l1Fee")};
}

/** A transaction was sent, and nobody can say yet what came of it. */
class Unsure extends Stop {}
/** Look until something is there, for nodes that are a block or two behind, or that do not answer for a moment. If the last question got no answer either, that is the error. */
async function again(look, times = 20) {
  let error = null;
  for (let i = 0; i < times; i++) {
    if (i) await wait(2000);
    try { const found = await look(); error = null; if (found) return found; } catch (e) { if (!(e instanceof NoAnswer || e instanceof NodeError)) throw e; error = e; }
  }
  if (error) throw error;
  return null;
}

async function settle(net, hash, seconds = 300) {
  for (const stop = Date.now() + 1000 * seconds, start = Date.now(); Date.now() < stop;) {
    // The transaction is on its way, so a node that stumbles now is no reason to call it failed.
    const receipt = await rpc(net, "eth_getTransactionReceipt", hash).catch(() => null) ?? await walletReceipt(net, hash);
    if (receipt?.blockNumber) return receipt;
    await wait(Date.now() - start < 15000 ? 1200 : 3000);
  }
  throw new Unsure(`Transaction ${hash} was sent, and nobody can say yet whether it is in a block. Look it up before you try again, or you may pay twice.`);
}

// -------------------------------------------------------------------- amounts

/** 1234567890000000000 as "1.23456789", every digit of it. */
function amount(units, decimals = 18) {
  const one = 10n ** BigInt(decimals), n = BigInt(units), part = (n % one).toString().padStart(Number(decimals), "0").replace(/0+$/, "");
  return (n / one).toString().replace(/\B(?=(\d{3})+$)/g, ",") + (part && n % one ? "." + part : "");
}
/** An amount of coins with four significant digits. Rounded down, or up if somebody has to have it. */
function coins(wei, up = false) {
  const n = BigInt(wei);
  let step = 1n;
  while (n / step >= 10000n && step < 10n ** 18n) step *= 10n;
  return amount((up ? (n + step - 1n) / step : n / step) * step);
}
/** An amount that people like to send: one digit, rounded up. */
function roundUp(wei) { let step = 1n; while (wei / step >= 10n) step *= 10n; return (wei + step - 1n) / step * step; }
/** An amount for a list or the card: six significant digits, and never less than the whole coins. Rounded down. */
function short(n, decimals = 18) {
  const one = 10n ** BigInt(decimals);
  let step = 1n;
  while (BigInt(n) / step >= 1000000n && step < one) step *= 10n;
  return amount(BigInt(n) / step * step, decimals);
}
/** An amount such as 1.25 in the smallest units. It goes digit by digit, so nothing is ever rounded. */
function units(input, decimals) {
  const t = String(input).trim();
  if (!/^\d+(\.\d+)?$/.test(t)) throw new Stop(t ? "Write the amount like 1250.5, without a sign and without commas." : "Enter an amount.");
  const [whole, part = ""] = t.split("."), real = part.replace(/0+$/, "");
  if (real.length > decimals) throw new Stop(`This has ${decimals} decimals at most.`);
  const n = BigInt(whole + real.padEnd(decimals, "0"));
  if (n <= 0n || n >= 1n << 256n) throw new Stop("This is not an amount that can be sent.");
  return n;
}

// --------------------------------------------------- the account that pays for gas

function rlp(x) {
  if (Array.isArray(x)) return lengthOf(join(...x.map(rlp)), 0xc0);
  const body = x instanceof Uint8Array ? x : x === 0n || x === 0 ? new Uint8Array() : bytes((h => h.length % 2 ? "0" + h : h)(BigInt(x).toString(16)));
  return body.length === 1 && body[0] < 128 ? body : lengthOf(body, 0x80);
}
function lengthOf(body, base) {
  if (body.length < 56) return join(Uint8Array.of(base + body.length), body);
  const h = body.length.toString(16), n = bytes(h.length % 2 ? "0" + h : h);
  return join(Uint8Array.of(base + 55 + n.length), n, body);
}

/** How nodes say that they have exactly these bytes already. */
const HAS_IT = /already (known|imported|in (the )?mempool|exists in (the )?(cache|mempool))|\bknown transaction/i;
/** Sign a transaction of an ordinary account and send it. Gives its hash. `sign` makes the signature. `most` is what a person agreed to pay for the gas
    at most, `cap` the highest price that somebody else pays back. Without `to` it creates a contract. */
async function sendOwn(net, from, sign, {to = null, data = new Uint8Array(), value = 0n, limit, nonce = null}, {most = null, cap = null} = {}) {
  let {now, most: price, tip} = await feesOf(net);
  const gas = BigInt(limit);
  if (cap && cap < now - tip) throw new Stop("Gas costs more now than this request repays. Make it again.");
  if (most !== null && most / gas < now) throw new Stop("The price of gas went up after you had agreed, so nothing was sent. Start again to see the new price.");
  if (cap && price > cap) price = cap;
  if (most !== null && price > most / gas) price = most / gas;
  if (tip > price) tip = price;
  nonce ??= await sentBy(net, from, true);
  const need = gas * price + value, have = await balanceOf(net, from);
  if (have < need) throw new Stop(`The account needs ${coins(need, true)} ${net.coin} for this and has ${coins(have)}.`);
  const body = [BigInt(net.id), BigInt(nonce), tip, price, gas, to ? bytes(to) : new Uint8Array(), value, data, []];
  const raw = join(Uint8Array.of(2), rlp([...body, ...(await sign(keccak(Uint8Array.of(2), rlp(body)))).map(BigInt)]));
  // Without an answer it may have arrived all the same, so look for it. A node can also have it already: the first of several machines took it, and another one was asked again.
  try { await rpc(net, "eth_sendRawTransaction", hx(raw)); } catch (e) { if (!(e instanceof NoAnswer || e instanceof NodeError && HAS_IT.test(e.message))) throw e; }
  return hx(keccak(raw));
}

/** The hash of a transaction, from the fields that a node shows. Whoever kept the hash can check the node with it. */
function transactionHash(tx) {
  const n = name => BigInt(tx[name] ?? 0), to = tx.to ? bytes(tx.to) : new Uint8Array(), data = bytes(tx.input), signature = [n("r"), n("s")];
  if (n("type") === 0n) return hx(keccak(rlp([n("nonce"), n("gasPrice"), n("gas"), to, n("value"), data, n("v"), ...signature])));
  if (n("type") === 2n) {
    const access = (tx.accessList ?? []).map(x => [bytes(x.address), x.storageKeys.map(bytes)]), odd = "yParity" in tx ? n("yParity") : n("v");
    return hx(keccak(Uint8Array.of(2), rlp([n("chainId"), n("nonce"), n("maxPriorityFeePerGas"), n("maxFeePerGas"), n("gas"), to, n("value"), data, access, odd, ...signature])));
  }
  throw new Stop("This is an unknown kind of transaction.");
}

/** Anything a node or a browser wallet says, in words a person can act on. */
function plain(e) {
  if (e instanceof Stop || e instanceof NoAnswer) return e.message;
  const text = String(e?.message ?? e).replace(/\s+/g, " ").trim(), deep = String(e?.data?.message ?? "");
  if (e?.code === 4001 || e?.code === "ACTION_REJECTED" || /user (rejected|denied|cancell?ed)|rejected by user/i.test(text)) return "You declined it in the browser wallet, so nothing was sent.";
  if (e?.code === -32002) return "The browser wallet still waits for an answer to an earlier question. Open it and look there.";
  if (/insufficient (funds|balance)/i.test(text + deep)) return "The account that pays the gas has too few coins for this.";
  const full = deep && !text.includes(deep) ? `${text} (${deep})` : text;
  return full.length > 300 ? full.slice(0, 300) + "…" : full;
}
/** The data that a contract gave back when it refused, wherever this kind of node puts it. */
function revertData(e) {
  const find = x => {
    if (typeof x === "string") return /0x(?:[0-9a-fA-F]{2}){4,}/.exec(x)?.[0] ?? null;
    if (x && typeof x === "object") for (const v of Object.values(x)) { const hit = find(v); if (hit) return hit; }
    return null;
  };
  return bytes(find(e?.error?.data) ?? find(e?.data) ?? find(e?.error?.message) ?? find(e?.message) ?? "");
}
