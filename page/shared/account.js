// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Addresses, requests and their digests, computed here and never taken from a server. Like installation.py, account.py and
// wallet.py, with the same files, so that a request can go from one to the other and back.

const GENESIS = "(bytes32,bool)", CALLS = "(address,uint256,bytes,uint64)[]", TERMS = "(uint64,address,uint128,uint128,uint16,address,uint96)";
const KEYS = "(bytes32,bytes32[3],bool,address,uint64)", AUTH = "(bytes,uint8,bytes32[3],bytes)", LEAVES = "(uint256,bytes32,bool)[]";
const FOREVER = (1n << 64n) - 1n, NONE = new Uint8Array(32), NO_BACKUP = [0, [NONE, NONE, NONE], new Uint8Array()];
const MANIFEST = utf8(`PQ0X ${D.contract} chains\0`);
const tagOf = purpose => keccak(utf8(`PQ0X/${D.contract}/${purpose}`));

// ------------------------------------------------------------------ files

/** JSON whose whole numbers can have any size, like the ones that Python reads and writes. */
function fromJSON(text) {
  const mark = "int-" + hex(X.random(16)) + ":";
  return JSON.parse(text.replace(/"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g, t => /^-?\d{16,}$/.test(t) ? `"${mark}${t}"` : t),
    (_, v) => typeof v === "string" && v.startsWith(mark) ? BigInt(v.slice(mark.length)) : v);
}
function toJSON(value) {
  const mark = "int-" + hex(X.random(16)) + ":";
  return JSON.stringify(value, (_, v) => typeof v === "bigint" ? mark + v : v, 2).replace(new RegExp(`"${mark}(-?\\d+)"`, "g"), "$1") + "\n";
}

// ---------------------------------------------------------- one installation

const homes = new Map();

/** The addresses and code hashes of one creator's PQ0X. */
function installation(creator) {
  const key = creator.toLowerCase();
  if (!homes.has(key)) {
    const deployer = created(creator, 0), kernel = create2(deployer, NONE, bytes(D.kernel.init)), checker = created(kernel, 1), run = bytes(D.kernel.runtime);
    for (const [name, at] of [["SELF", kernel], ["DEPLOYER", deployer], ["CHECKER", checker]]) for (const spot of D.kernel.links[name]) run.set(join(new Uint8Array(12), bytes(at)), spot);
    homes.set(key, {creator: checksum(creator), at: {Deployer: deployer, PQ0X: kernel, Checker: checker}, hash: {Deployer: D.deployer, PQ0X: hx(keccak(run)), Checker: D.checker}});
  }
  return homes.get(key);
}

/** true, false or "wrong" */
async function partAt(net, home, name) {
  const code = await codeAt(net, home.at[name]);
  return code.length ? hx(keccak(code)) === home.hash[name] || "wrong" : false;
}

/** The service fee of an installation: {now, coming, start}, each fee as {to, rate, token, price, unit}. null on GenesisL1, where there is none for ever.
    The contract keeps it within 0.5% of what is sent, or a price of 10 whole units of a token, and a change starts a day after it was announced. `unit` is what the token of
    the price says of itself, or null. With `block` it is the one of that block, if the node still knows it. */
async function feeOf(net, home, block = null) {
  if (net.id === 29) return null;
  const [now, coming, start] = PQ0X.result("serviceFee", await ethCall(net, home.at.PQ0X, PQ0X.call("serviceFee"), ZERO, null, block));
  const plain = async ([to, rate, token, price]) => ({to, rate: Number(rate), token: checksum(token), price, unit: price ? await unitOf(net, token) : null});
  return {now: await plain(now), coming: await plain(coming), start: Number(start)};
}
/** Who gets the service fee, and alone can change it or pass it on. null where somebody else than the creator has installed PQ0X and the creator has named nobody yet. */
const feeReceiver = f => same(f.coming.to, ZERO) ? null : checksum(f.coming.to);
/** What a token calls itself, and its decimals: {symbol, decimals}, or null if it does not say both. */
async function unitOf(net, token) {
  const or = e => { if (e instanceof NoAnswer) throw e; return null; };
  const [symbol, places] = await Promise.all([read(net, token, "string", "symbol()").catch(or), read(net, token, "uint256", "decimals()").catch(or)]);
  return symbol && places && places < 256n ? {symbol: visible(symbol).slice(0, 12), decimals: Number(places)} : null;
}

/** Calls that let somebody take all of a token, now and later, without an amount in them: approve(address) of some old tokens, authorizeOperator(address) of ERC-777, and setOperator and
    setApprovalForAll with a yes. PQ0X refuses them at a token, which is a contract that names its decimals. */
const takesAll = c => { const d = bytes(c.data), f = hex(d.slice(0, 4)); return ["daea85c5", "959b8c3f"].includes(f) || ["558a7297", "a22cb465"].includes(f) && (d.length < 68 || X.number(d.slice(36, 68)) > 0n); };
/** What a call lets somebody take of a token: {spender, n, more}, or null. With `more` it adds to what the spender may take already. PQ0X refuses an approval
    that covers more than the account holds of a token at that moment: approve, increaseAllowance, increaseApproval and both forms of approveAndCall. */
function approvalOf(c) {
  const data = bytes(c.data), f = hex(data.slice(0, 4));
  if (data.length < 4 || !["095ea7b3", "39509351", "d73dd623", "3177029f", "cae9ca51"].includes(f)) return null;
  if (data.length < 68) return {short: true};           // PQ0X refuses it at a token: an old one would read the missing bytes as zeros
  return {spender: checksum(hx(data.slice(16, 36))), n: X.number(data.slice(36, 68)), more: f === "39509351" || f === "d73dd623"};
}
/** The service fee of an amount, counted like the contract does it. */
const shareOf = (n, rate) => BigInt(n) / 10000n * BigInt(rate) + BigInt(n) % 10000n * BigInt(rate) / 10000n;
/** The most that can be sent if the share comes on top of it. */
function mostOf(have, rate) { let n = have * 10000n / (10000n + BigInt(rate)) + 1n; while (n && n + shareOf(n, rate) > have) n--; return n; }
/** {token: how much of it these calls send, with the service fee} */
function transfers(calls, rate = 0) {
  const out = new Map();
  for (const c of calls) {
    const data = bytes(c.data), token = checksum(c.target);
    if (data.length >= 68 && c.data.startsWith("0xa9059cbb")) { const n = X.number(data.slice(36, 68)); out.set(token, (out.get(token) ?? 0n) + n + shareOf(n, rate)); }
  }
  return out;
}
/** The highest service fee that a payment can meet until then: {rate, price, token, unit}. A price of 0 says that nobody can pay a price, also because its token
    changes before then: the signer names the token. Forms, limits, reviews and signatures all take it from here, so that a fee which starts later than a payment
    expires does not count anywhere. */
function feeUntil(f, until) {
  const plans = f ? [f.now, ...(f.start <= until ? [f.coming] : [])] : [], most = (a, b) => a > b ? a : b, priced = plans.length > 0 && plans.every(x => x.price && same(x.token, plans[0].token));
  return {rate: plans.reduce((n, x) => Math.max(n, x.rate), 0), price: priced ? plans.map(x => x.price).reduce(most) : 0n, token: priced ? plans[0].token : ZERO, unit: priced ? plans[0].unit : null};
}
/** A price in a few words: 5 USDC, or base units of a token that does not say what it is. */
const priceText = x => x.unit ? `${amount(x.price, x.unit.decimals)} ${x.unit.symbol}` : `${amount(x.price, 0)} base units of ${brief(x.token)}`;
/** A service fee in a few words. */
const feeText = x => x.rate || x.price ? [x.rate ? `${amount(x.rate, 2)}%` : "", x.price ? priceText(x) : ""].filter(Boolean).join(" or ") : "None";

/** What it takes to bring PQ0X to a network where it is missing. */
async function wayIn(net, home) {
  if (await partAt(net, home, "Deployer") === true) return "The place for it is reserved, so it can still come here.";
  if (await sentBy(net, home.creator)) return `Its creator ${brief(home.creator)} has already sent another transaction here, so this PQ0X can never be installed on this network.`;
  if (await sentBy(net, home.creator, true)) return `A transaction of its creator ${brief(home.creator)} is still waiting here. Look again when it is in a block.`;
  return `Only its creator ${brief(home.creator)} can bring it here.`;
}

// --------------------------------------------------------------- one address

const identities = new Map();
/** The code of every account of an installation. */
const accountCode = home => "0x36600557005b363d3d373d3d3d363d73" + home.at.PQ0X.slice(2).toLowerCase() + "5af43d82803e903d91603157fd5bf3";
/** What stands at an address on each of these networks, as {net, level}: the security level of the PQ0X account of this installation that is active there, "" where none is, and null where the network does not say. */
const accountsAt = (home, address, nets) => Promise.all([...new Map(nets.map(n => [n.id, n])).values()].map(async net => {
  try {
    if (hx(await codeAt(net, address)) !== accountCode(home)) return {net, level: ""};
    return {net, level: PQ0X.result("status", await ethCall(net, address, PQ0X.call("status")))[0] ? "High" : "Standard"};
  } catch { return {net, level: null}; }
}));

/** What an address commits to: three backup keys and, per chain, the state it may start with. `chains` is {id: {daily, guarded}}. */
function identityOf(backups, chains, creator) {
  const key = JSON.stringify([backups, chains, creator]).toLowerCase();
  if (identities.has(key)) return identities.get(key);
  const home = installation(creator), keys = backups.map(bytes), ids = Object.keys(chains).sort((a, b) => Number(BigInt(a) - BigInt(b)) < 0 ? -1 : 1);
  if (keys.length !== 3 || keys.some(k => k.length !== 32) || new Set(keys.map(hex)).size !== 3) throw new Stop("An account has three different backup keys.");
  const listed = Object.fromEntries(ids.map(id => [id, {daily: bytes(chains[id].daily), guarded: chains[id].guarded === true}]));
  let nodes = new Map(ids.map(id => [BigInt(id), keccak(encode(["bytes32", "uint256", GENESIS], [tagOf("LEAF"), id, [listed[id].daily, listed[id].guarded]]))]));
  const levels = [];
  for (let level = 0; level < 256; level++) {
    levels.push(nodes);
    const up = new Map();
    for (const i of new Set([...nodes.keys()].map(i => i >> 1n))) up.set(i, keccak(nodes.get(2n * i) ?? NONE, nodes.get(2n * i + 1n) ?? NONE));
    nodes = up;
  }
  const root = keccak(encode(["bytes32", "bytes32", "bytes32[3]"], [tagOf("ROOT"), nodes.get(0n) ?? NONE, keys]));
  const init = join(bytes(D.account), encode(["address", "bytes32", "bytes32"], [home.at.PQ0X, home.hash.PQ0X, root]));
  const out = {
    home, backups: keys.map(hx), chains: listed, ids: ids.map(Number), root, address: create2(home.at.PQ0X, root, keccak(init)),
    code: accountCode(home),
    /** The neighbours of a chain's leaf, from the bottom up. Works for listed and unlisted chains. */
    path(chain) {
      let bitmap = 0n;
      const siblings = [];
      levels.forEach((level, n) => { const other = level.get(BigInt(chain) >> BigInt(n) ^ 1n); if (other) { bitmap |= 1n << BigInt(n); siblings.push(other); } });
      return [bitmap, siblings];
    },
  };
  identities.set(key, out);
  return out;
}

/** The public part of a wallet file. The address has to fit the keys, so a changed file is noticed. A website can keep the pages of other contracts in folders with their numbers, and D.kept has these. */
function identityIn(data) {
  const at = D.kept?.includes(data?.pq0x) ? ` This website still has it, at ${D.site}${data.pq0x}/` : "";
  if (data?.pq0x !== D.contract) throw new Stop(data?.pq0x ? `This file was made for PQ0X ${data.pq0x}, not for ${D.contract}. It opens with the wallet page of that version.${at}` : "This is not a PQ0X file.");
  let i = null;
  try { i = identityOf(data.backups, data.chains, data.creator); } catch { /* said below */ }
  if (!i || !Object.values(data.live ?? {0: {}}).every(x => x.backups?.length === 3 && x.backups.every(b => /^0x[0-9a-f]{64}$/i.test(b)))) throw new Stop("This file is damaged, or it is not a wallet file.");
  if (data.address !== i.address) throw new Stop("This file was changed: its address does not fit its keys.");
  return i;
}

// ----------------------------------------------------------------- requests
// A request is a plain object that says what is to be signed. The device that signs computes the digest from it again, so a
// request can travel to an offline device as a file.

const accept = digest => keccak(encode(["bytes32", "bytes32"], [tagOf("ACCEPT"), digest]));
const newKeys = r => [bytes(r.keys.daily), r.keys.backups.map(bytes), r.keys.guarded, r.keys.checker, r.deadline];
const callsOf = r => r.calls.map(c => [c.target, BigInt(c.value), bytes(c.data), c.minGas]);
const termsOf = r => [r.deadline, r.terms.submitter, BigInt(r.terms.maxGasPrice), BigInt(r.terms.maxRefund), r.terms.feeRate, r.terms.feeToken, BigInt(r.terms.feePrice)];

function digestOf(r) {
  const d = (purpose, types, values) => keccak(encode(["bytes32", "uint256", "address", ...types], [tagOf(purpose), r.chain, r.account, ...values]));
  switch (r.kind) {
    case "open": return d("OPEN", [GENESIS, "uint64"], [[bytes(r.genesis.daily), r.genesis.guarded], r.deadline]);
    case "freeze": return d("FREEZE", ["uint64", "uint64"], [r.backupNonce, r.deadline]);
    case "reset": return d("RESET", ["uint64", KEYS], [r.backupNonce, newKeys(r)]);
    case "spend": return d("SPEND", ["uint64", "uint64", "bytes32", TERMS], [r.epoch, r.nonce, keccak(encode([CALLS], [callsOf(r)])), termsOf(r)]);
    case "message": return d("MESSAGE", ["uint64", "bytes32", "address", "uint64"], [r.epoch, bytes(r.hash), r.caller, r.deadline]);
    default: throw new Stop("This is an unknown kind of request.");
  }
}

const low = k => hx(bytes(k));
const signatureOf = (r, key) => r.signatures?.[low(key)] ? bytes(r.signatures[low(key)]) : null;

/** Two backup signatures in the form the contract takes, or null if they are not there yet. */
function pairOf(r) {
  const have = r.backups.map((b, i) => [i, signatureOf(r, b)]).filter(x => x[1]);
  return have.length < 2 ? null : [have[0][0], have[1][0], have[0][1], have[1][1]];
}
/** The backup signature that a freeze or a guarded account needs. */
function oneOf(r) {
  const k = r.backups.findIndex(b => signatureOf(r, b));
  return k < 0 ? null : [k, r.backups.map(bytes), signatureOf(r, r.backups[k])];
}

/** How many backup keys still have to sign, the new keys that still have to, and whether the daily key does. */
function openEnds(r) {
  const need = {open: 2, reset: 2, freeze: 1}[r.kind] ?? (r.guarded ? 1 : 0), have = r.backups.filter(b => signatureOf(r, b)).length;
  return {any: Math.max(0, need - have), fresh: (r.prove ?? []).filter(k => !r.proofs?.[low(k)]).map(low), daily: ["spend", "message"].includes(r.kind) && !r["daily signature"]};
}
/** The backup keys that have to sign in any case, and all that still can, as {public key: what it is}. */
function wanted(r) {
  const {any, fresh} = openEnds(r), now = Object.fromEntries(r.backups.map((b, i) => [low(b), `backup key ${i + 1}`]));
  const must = Object.fromEntries(fresh.map(k => [k, now[k] ?? "the new backup key"]));
  return {must, can: {...Object.fromEntries(Object.entries(now).filter(([b]) => any && !signatureOf(r, b))), ...must}};
}
const listing = names => names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names.at(-1);
/** The backup signatures that a request still needs, in words, or "". */
function lacks(r) {
  const {must} = wanted(r), any = openEnds(r).any - r.backups.filter(b => low(b) in must).length;
  return listing([...(any > 0 ? [`${any} backup signature${any > 1 ? "s" : ""}`] : []), ...Object.values(must).sort()]);
}

/** Sign requests with one backup key. A key that a request is about to add shows that it works, and if the checker changes, the keys that stay do that as well. */
async function signWithBackup(requests, entropy, key) {
  const jobs = [];
  for (const r of requests) {
    const d = digestOf(r), now = r.backups.some(b => low(b) === key), shown = r.kind === "reset" && r.keys.backups.some(b => low(b) === key) && r.prove.some(b => low(b) === key);
    if (!now && !shown) throw new Stop("This phrase is not one of the account's backup keys.");
    if (now) jobs.push([r, "signatures", d]);
    if (shown) jobs.push([r, "proofs", accept(d)]);
  }
  const made = await vault.ask("signBackup", entropy, jobs.map(j => j[2]));
  jobs.forEach(([r, where], i) => { (r[where] ??= {})[key] = hx(made[i]); });
}

// -------------------------------------------------------------- in plain words

/** What freezing does, and what it does not. A token keeps its own list of who may take from whom, and the wallet's contract cannot change that while it is frozen. */
const PAUSED = "New wallet payments and signatures are paused.", STILL = "Existing token permissions may still apply.";
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const dateOf = t => { const d = new Date(Number(t) * 1000); return `${two(d.getDate())} ${MONTHS[d.getMonth()]} ${d.getFullYear()} ${two(d.getHours())}:${two(d.getMinutes())}`; };
const until = t => BigInt(t) >= 1n << 37n ? "No time limit" : `Valid until ${dateOf(t)}`;

/** Two names with the same answer look the same, or nearly. */
const plainName = s => String(s).normalize("NFKC").toLowerCase().replace(/[\p{C}\p{Z}]/gu, "");
/** Invisible and direction-changing characters could make a text look like another one. */
const visible = s => Array.from(s, c => /[\p{C}\p{Z}]/u.test(c) && c !== " " ? `<U+${c.codePointAt(0).toString(16).toUpperCase().padStart(4, "0")}>` : c).join("");
/** The hash that websites use for a text message (EIP-191). */
const messageHash = s => { const raw = utf8(s); return keccak(utf8(`\x19Ethereum Signed Message:\n${raw.length}`), raw); };

/** The keys and chains the account's address was made with. The address proves them. */
function madeWith(r) {
  const i = identityOf(r.identity.backups, r.identity.chains, r.identity.creator);
  if (i.address !== checksum(r.account)) throw new Stop("The keys in this request do not belong to this address. Somebody changed the request.");
  return i;
}

/** What signing a request will do. Built from the same fields as the digest, so a request that was changed on the way cannot say one thing and do another. */
function describe(r) {
  const chain = Number(r.chain), out = {kind: r.kind, account: checksum(r.account), chain: known(chain) ? chainName(chain) : `${chain}, which this program does not know`, title: "", rows: [], calls: [], after: [], until: until(r.deadline)};
  if (r.backups.length !== 3) throw new Stop("A request names three backup keys.");
  const row = (name, value, note = "", bad = false) => out.rows.push({name, value, note, bad});
  if (r.kind === "open" || r.kind === "reset") {
    const g = r.kind === "open" ? r.genesis : r.keys, made = r.kind === "reset" ? madeWith(r) : null;
    out.title = made ? "Sets the account to exactly these keys and unfreezes it:" : "Opens the account on this chain with:";
    row("daily key", low(g.daily));
    const changed = made && !g.guarded && made.chains[chain]?.guarded;
    row("spending", g.guarded ? "daily key AND one backup key" : "daily key alone", changed ? "CHANGED. The address was made so that a backup key has to sign too" : "", changed);
    if (made) {
      g.backups.forEach((b, i) => {
        if (low(b) !== low(r.backups[i])) row(`backup key ${i + 1}`, low(b), `NEW, replaces ${low(r.backups[i])}`);
        else if (low(b) !== low(made.backups[i])) row(`backup key ${i + 1}`, low(b), "WARNING: the address was made with another key. Sign only if you put this one there yourself", true);
        else row(`backup key ${i + 1}`, low(b));
      });
      if (checksum(g.checker) !== ZERO) {
        row("checker", checksum(g.checker), "", true);
        out.after.push("DANGER: this contract decides which signatures are valid. Whoever controls its code controls", "the account. Continue only if you put it there yourself and checked its code");
        if (r["checker code"]) out.after.push(`The computer that made this request found code with the keccak256 ${low(r["checker code"])} there`);
      }
    }
  } else if (r.kind === "freeze") {
    out.title = "Freezes the account. Two backup keys are needed to start it again.";
    out.after.push(`${PAUSED} ${STILL}`);
  } else if (r.kind === "spend") {
    out.calls = r.calls.map(c => callWords(c, known(chain) ? coinOf(chain) : "coins", chain, r.account));
    const unit = r.terms.feeUnit, hinted = Array.isArray(unit) && unit.length === 2 && Number.isInteger(unit[1]) && unit[1] > 0 && unit[1] < 256;   // a hint that nobody signed, so it stays an "if"
    const fee = [r.terms.feeRate && `${amount(r.terms.feeRate, 2)}% of the coins and tokens that it sends, on top of them`,
      BigInt(r.terms.feePrice) && `${amount(r.terms.feePrice, 0)} base units of token ${checksum(r.terms.feeToken)} for the whole payment` + (hinted ? `. That is ${amount(r.terms.feePrice, unit[1])} ${visible(String(unit[0])).slice(0, 12)} if the token has ${unit[1]} decimals` : "")].filter(Boolean);
    if (fee.length) out.after.push(`Service fee at most ${fee.join(" or ")}`);
    if (checksum(r.terms.submitter) !== ZERO) {
      out.after.push(`Only ${checksum(r.terms.submitter)} can send it` + (BigInt(r.terms.maxRefund) ? `. The account repays the gas, at most ${amount(r.terms.maxRefund)} ${known(chain) ? coinOf(chain) : "coins"}` : ""));
    }
  } else if (r.kind === "message") {
    out.title = `Signs the message hash ${low(r.hash)}`;
    out.after.push("for " + (checksum(r.caller) === ZERO ? "any website or contract" : checksum(r.caller)));
    if (r.text === undefined || r.text === null) out.after.push("The text behind this hash is unknown. It can be anything, even a permission to take your tokens.");
    else if (hx(messageHash(r.text)) !== low(r.hash)) throw new Stop("The text in this request is not the text that would be signed. Somebody changed the request.");
    else out.text = r.text.split("\n").map(visible);
  } else throw new Stop("This is an unknown kind of request.");
  return out;
}

/** The same lines as text. */
function asText(d) {
  const pad = d.kind === "reset" ? " ".repeat(16) : d.kind === "message" ? "  " : "";
  return [`Account  ${d.account}`, `Chain    ${d.chain}`, ...(d.title ? [d.title] : []), ...d.rows.map(x => `  ${x.name.padEnd(14)}${x.value}${x.note ? "   " + x.note : ""}`),
    ...d.calls.flatMap((lines, i) => lines.map((line, n) => n ? `   ${line}` : `${i + 1}. ${line}`)), ...d.after.map(x => pad + x), ...(d.text ?? []).map(x => `  text: ${x}`), d.until];
}

/** Decode, and refuse data that holds anything beyond these values. */
function exactly(types, body) {
  const values = decode(types, body);
  if (hex(encode(types, values)) !== hex(body)) throw new Error("unusual encoding");
  return values;
}

// ------------------------------------------------------------------- swaps

/** What a router reads as "the one who called" and "the router itself", and as "all that it holds". */
const SWAP_SELF = "0x0000000000000000000000000000000000000001", SWAP_ROUTER = "0x0000000000000000000000000000000000000002", SWAP_ALL = 1n << 255n;
const SWAP_FACTORIES = [0, 1048576, 524288];                  // Aerodrome's concentrated pools: the router's flag for its first, second and third factory
/** The swaps of a network that the page itself lists. One that a person added has none, so nobody can name a router of their own here. */
const swapsOf = chain => D.networks.find(n => n.id === Number(chain))?.swap ?? null;
const venueAt = (chain, target) => (swapsOf(chain)?.venues ?? []).find(v => same(v.router, target)) ?? null;
/** The hops of a path: tokens and, between them, a fee, a tick spacing with the flag of its factory, or stable as 1. */
function hopsOf(path, step) {
  if ((path.length - 20) % (20 + step) || path.length < 40 + step) throw new Error("not a path");
  const tokens = [], params = [];
  for (let at = 0; ; at += 20 + step) {
    tokens.push(checksum(path.slice(at, at + 20)));
    if (at + 20 === path.length) return {tokens, params};
    params.push(Number(X.number(path.slice(at + 20, at + 20 + step))));
  }
}
/** A swap through a router that the page lists, read out of the bytes of its call, as {venue, deadline, steps}. Each step is one command of the router: a swap through
    some pools, or wrapping or unwrapping the network's coin. In a swap through Uniswap v4 the address 0x0 is the coin itself. null for anything else, also for what this
    wallet never makes: tokens that the router takes from the account itself, limits per pool, pools with hooks, or Uniswap's pools through Aerodrome's router. */
function readSwap(c, chain) {
  const venue = venueAt(chain, c.target), data = bytes(c.data);
  if (!venue || hex(data.slice(0, 4)) !== "3593564c") return null;
  try {
    const [commands, inputs, deadline] = exactly(["bytes", "bytes[]", "uint256"], data.slice(4)), aero = venue.kind === "aerodrome", steps = [];
    const tail = venue.kind === "uniswap" ? ["uint256[]"] : aero ? ["bool"] : [];         // Uniswap's limits per pool, Aerodrome's "Uniswap's pools", none at PancakeSwap
    if (!commands.length || commands.length !== inputs.length) return null;
    for (const [i, k] of [...commands].entries()) {
      if (k === 0x0b || k === 0x0c) { const [to, n] = exactly(["address", "uint256"], inputs[i]); steps.push({kind: k === 0x0b ? "wrap" : "unwrap", to, n}); continue; }
      if (k === 0x10) { const x = venue.v4 ? readV4(inputs[i]) : null; if (!x) return null; steps.push(x); continue; }
      if (k !== 0x00 && k !== 0x08) return null;
      const v2 = k === 0x08, [to, n, min, path, payer, ...more] = exactly(["address", "uint256", "uint256", !aero && v2 ? "address[]" : "bytes", "bool", ...tail], inputs[i]);
      if (payer || more.some(x => Array.isArray(x) ? x.length : x)) return null;
      const type = aero ? v2 ? "pool" : "cl" : v2 ? "v2" : "v3", {tokens, params} = !aero && v2 ? {tokens: path, params: path.slice(1).map(() => 0)} : hopsOf(path, v2 ? 1 : 3);
      if (tokens.length < 2 || (type === "pool" && params.some(p => p > 1)) || (type === "cl" && params.some(p => !SWAP_FACTORIES.includes(p & 0x180000) || !(p & 0x7ffff)))) return null;
      steps.push({kind: "swap", type, tokens, params, to, n, min});
    }
    return {venue, deadline, steps};
  } catch { return null; }
}
const V4_SWAP = "(address,(address,uint24,int24,address,bytes)[],uint256[],uint128,uint128)";
/** A swap through pools of Uniswap v4, as this wallet makes it: the router pays what it holds into the pool manager, swaps all of it from pool to pool, and takes out what
    came of it, for the account or for the router's next step. Pools with hooks, limits per pool and anything else make it null. */
function readV4(input) {
  const [actions, params] = exactly(["bytes", "bytes[]"], input);
  if (hex(actions) !== "0b070e" || params.length !== 3) return null;                     // SETTLE, SWAP_EXACT_IN, TAKE
  const [into, n, payer] = exactly(["address", "uint256", "bool"], params[0]), [[from, path, limits, amountIn, min]] = exactly([V4_SWAP], params[1]), [out, to, take] = exactly(["address", "address", "uint256"], params[2]);
  if (payer || !same(into, from) || limits.length || amountIn || take || !path.length || !same(path.at(-1)[0], out)) return null;
  if (path.some(([, fee, spacing, hooks, extra]) => !same(hooks, ZERO) || extra.length || fee > 1000000n || spacing < 1n)) return null;
  return {kind: "swap", type: "v4", tokens: [checksum(from), ...path.map(p => checksum(p[0]))], params: path.map(([, fee, spacing]) => [Number(fee), Number(spacing)]), to, n, min};
}
/** One pool of a step in words. */
function poolWords(venue, type, p) {
  if (type === "v4") return `the ${venue.name} v4 pool with a fee of ${amount(p[0], 4)}% and a tick spacing of ${p[1]}, without hooks`;
  if (type === "v3") return `the ${venue.name} v3 pool with a fee of ${amount(p, 4)}%`;
  if (type === "v2") return `a ${venue.name} v2 pool`;
  if (type === "pool") return `an Aerodrome ${p ? "stable" : "volatile"} pool`;
  return `an Aerodrome concentrated pool (factory ${SWAP_FACTORIES.indexOf(p & 0x180000) + 1}, tick spacing ${p & 0x7ffff})`;
}
/** A swap in words, built from the bytes alone like everything that a signer sees. */
function swapWords(s, c, unit, account) {
  const who = a => same(a, SWAP_SELF) || account && same(a, account) ? "this account" : same(a, SWAP_ROUTER) ? "the router, for the next step" : a, whole = n => amount(n, 0);
  const wrapped = swapsOf(s.venue.chain)?.wrapped, coin = wrapped ? `token ${wrapped}` : "its wrapped coin", lines = [`Swap through ${s.venue.name}'s router ${checksum(c.target)}`];
  const named = t => same(t, ZERO) ? unit : `token ${t}`, much = (t, n) => same(t, ZERO) ? `${amount(n)} ${unit}` : `${whole(n)} base units of token ${t}`;
  for (const x of s.steps) {
    if (x.kind === "wrap") lines.push(`It wraps ${x.n === SWAP_ALL ? `all the ${unit} that it holds` : `${amount(x.n)} ${unit}`} into ${coin}, for ${who(x.to)}`);
    else if (x.kind === "unwrap") lines.push(`It unwraps the ${coin} that it holds and sends at least ${amount(x.n)} ${unit} to ${who(x.to)}`);
    else {
      const [head] = x.tokens, all = same(head, ZERO) ? `all the ${unit} that it holds` : `all that it holds of token ${head}`;
      lines.push(`It swaps ${x.n === SWAP_ALL ? all : much(head, x.n)} for at least ${much(x.tokens.at(-1), x.min)} and sends them to ${who(x.to)}`);
      lines.push(`through ${x.params.map(p => poolWords(s.venue, x.type, p)).join(", then ")}${x.tokens.length > 2 ? `, by way of ${x.tokens.slice(1, -1).map(named).join(" and ")}` : ""}`);
    }
  }
  lines.push(BigInt(s.deadline) >= 1n << 37n ? "The router sets no time limit" : `The router refuses it after ${dateOf(s.deadline)}`);
  return lines;
}

/** One call in words. Some functions mean one thing in a token and another one in an NFT contract, and nobody here knows which one this is. With the chain, a swap through
    a router that the page lists is read too, and with the account it says "this account" where that is the receiver. */
function callWords(c, unit = "coins", chain = null, account = null) {
  const data = bytes(c.data), to = checksum(c.target), value = BigInt(c.value), f = hex(data.slice(0, 4)), body = data.slice(4), whole = n => amount(n, 0);
  if (!data.length) return [`Send ${amount(value)} ${unit} to ${to}`];
  let words = null;
  const swap = chain === null ? null : readSwap(c, chain);
  if (swap) words = swapWords({...swap, venue: {...swap.venue, chain}}, c, unit, account);
  try {
    if (words) { /* said above */ } else if (f === "a9059cbb") {
      const [who, n] = exactly(["address", "uint256"], body);
      words = [`Send ${whole(n)} base units of token ${to} to ${who}`, Number.isInteger(c.decimals) && c.decimals >= 0 && c.decimals < 256
        ? `That is ${amount(n, c.decimals)} if the token has ${c.decimals} decimals` : `If ${to} is an NFT contract, this sends NFT number ${n}`];
    } else if (f === PQ0X.selector("setServiceFee")) {
      const [rate, token, price] = exactly(["uint16", "address", "uint96"], body), what = [rate ? `${amount(rate, 2)}% of what a payment sends` : "", price ? `${whole(price)} base units of token ${token} for a whole payment` : ""].filter(Boolean).join(", or ");
      words = [`Set the service fee of PQ0X at ${to}: ${what || "none"}`, ...(price && Number.isInteger(c.decimals) && c.decimals >= 0 && c.decimals < 256 ? [`That is ${amount(price, c.decimals)} if the token has ${c.decimals} decimals`] : []), "It starts a day later"];
    } else if (f === PQ0X.selector("setFeeReceiver")) {
      const [who] = exactly(["address"], body);
      words = [`Give the service fee of PQ0X at ${to} to ${who}`, "That happens at once and cannot be undone: from then on only this address gets the fee, and only it can change the fee or pass it on"];
    } else if (f === "095ea7b3") {
      const [who, n] = exactly(["address", "uint256"], body);
      words = [`Let ${who} take ${n >= 1n << 255n ? "EVERY unit you own or will ever own" : `${whole(n)} base units`} of token ${to}`, `If ${to} is an NFT contract, this lets ${who} take NFT number ${n}`];
    } else if (f === "39509351" || f === "d73dd623") {
      const [who, n] = exactly(["address", "uint256"], body);
      words = [`Let ${who} take ${whole(n)} base units more of token ${to} than before`];
    } else if (f === "3177029f" || f === "cae9ca51") {
      const [who, n, extra] = exactly(["address", "uint256", ...(f === "cae9ca51" ? ["bytes"] : [])], body);
      words = [`Let ${who} take ${n >= 1n << 255n ? "EVERY unit you own or will ever own" : `${whole(n)} base units`} of token ${to}, and call it${extra?.length ? ` with ${whole(extra.length)} bytes of data` : ""}`];
    } else if (f === "daea85c5" || f === "959b8c3f") {
      const [who] = exactly(["address"], body);
      words = [`Let ${who} take EVERY unit you own or will ever own of token ${to}`];
    } else if (f === "558a7297" || f === "110496e5" || f === "eecea000") {
      const [who, yes] = exactly(["address", "bool"], body);
      words = [`${yes ? "Let" : "Stop letting"} ${who} move EVERYTHING that you have at ${to}`];
    } else if (f === "fa6e671d") {
      const [owner, who, yes] = exactly(["address", "address", "bool"], body);
      words = [`${yes ? "Let" : "Stop letting"} ${who} move EVERYTHING that ${owner} has at ${to}`];
    } else if (f === "c04a8a10") {
      const [who, n] = exactly(["address", "uint256"], body);
      words = [`Let ${who} borrow ${n >= 1n << 255n ? "ANY amount" : `${whole(n)} base units`} in your name through ${to}`];
    } else if (f === "42232a4c") {
      const [who, n] = exactly(["address", "uint256"], body);
      words = [`Let ${who} take ${n >= 1n << 255n ? "EVERY unit you own" : `${whole(n)} base units`} of token ${to} until this payment ends`];
    } else if (f === "426a8493") {
      const [who, id, n] = exactly(["address", "uint256", "uint256"], body);
      words = [`Let ${who} take ${n >= 1n << 255n ? "EVERY unit you own or will ever own" : `${whole(n)} base units`} of item number ${id} of ${to}`];
    } else if (f === "87517c45") {
      const [token, who, n, until] = exactly(["address", "address", "uint160", "uint48"], body);
      words = [`Let ${who} take ${n >= 1n << 159n ? "EVERY unit you own or will ever own" : `${whole(n)} base units`} of token ${token} through ${to}`, until === 0n ? "That ends with the same block" : until < 1n << 37n ? `That ends on ${dateOf(until)}` : "That has no end"];
    } else if (f === "42842e0e") {
      const [a, b, n] = exactly(["address", "address", "uint256"], body);
      words = [`Move NFT number ${n} of ${to} from ${a} to ${b}`];
    } else if (f === "23b872dd") {
      const [a, b, n] = exactly(["address", "address", "uint256"], body);
      words = [`Move ${whole(n)} base units of token ${to} from ${a} to ${b}`, `If ${to} is an NFT contract, this moves NFT number ${n}`];
    } else if (f === "f242432a") {
      const [a, b, n, many, extra] = exactly(["address", "address", "uint256", "uint256", "bytes"], body);
      if (!extra.length) words = [`Move ${whole(many)} of item number ${n} of ${to} from ${a} to ${b}`];
    } else if (f === "a22cb465") {
      const [who, yes] = exactly(["address", "bool"], body);
      words = [`${yes ? "Let" : "Stop letting"} ${who} move EVERY NFT of ${to}`];
    }
  } catch { /* said below */ }
  words ??= [`Call ${to}`, `function 0x${f}, ${whole(data.length)} bytes of data, keccak256 ${hx(keccak(data))}`];
  return value ? [...words, `AND send ${amount(value)} ${unit} to ${to}`] : words;
}

// ------------------------------------------------------ an account on one network

const WHY = {
  InvalidKey: "A key does not fit: it is not one of the account's, it is there twice, or it was replaced before and cannot come back.",
  InvalidSignature: "A signature is not valid for this account, network or request.",
  InvalidTerms: "The request has expired, or its terms do not fit.",
  InvalidProof: "The address proof is wrong for this network, or a new key did not sign.",
  InvalidAccount: "The account is not open here, or the data does not belong to it.",
  InsufficientGas: "The transaction needs a higher gas limit.",
  Frozen: "The account is frozen. Two backup keys can start it again.",
  Busy: "The account is in the middle of another operation.",
  RefundFailed: "The account cannot repay the gas.",
  NotFeeReceiver: "Only whoever gets the service fee can change it or pass it on, and GenesisL1 never has one.",
};
function explain(e) {
  const got = PQ0X.error(revertData(e));
  if (!got) return plain(e);
  return got[0] === "CallFailed" ? `Action ${Number(got[1][0]) + 1} failed.` : WHY[got[0]] ?? (got[0] === "Error" ? got[1][0] : got[0]);
}

const call = (target, value = 0n, data = new Uint8Array()) => ({target: checksum(target), value: String(value), data: hx(data)});
/** With `decimals` the review can also show the amount the way people write it. The signature does not cover this hint. */
const tokenCall = (token, to, n, decimals) => ({...call(token, 0n, callData("transfer(address,uint256)", to, n)), decimals: Number(decimals)});
const nftCall = (contract, owner, to, id) => call(contract, 0n, callData("safeTransferFrom(address,address,uint256)", owner, to, id));
const multiCall = (contract, owner, to, id, n) => call(contract, 0n, callData("safeTransferFrom(address,address,uint256,uint256,bytes)", owner, to, id, n, new Uint8Array()));

class Account {
  constructor(net, identity, backups) { Object.assign(this, {net, identity, address: identity.address, backups: backups ?? identity.backups}); }

  /** null while the account is not open here. */
  async status() {
    const code = await codeAt(this.net, this.address);
    if (!code.length) return null;
    if (hx(code) !== this.identity.code) throw new Stop(`There is other code at ${this.address} on this network. Do not use the address here.`);
    const [guarded, frozen, epoch, nonce, backupNonce, daily, backupSet, checker] = PQ0X.result("status", await ethCall(this.net, this.address, PQ0X.call("status")));
    return {guarded, frozen, epoch: Number(epoch), nonce: Number(nonce), backupNonce: Number(backupNonce), daily: hx(daily), checker, set: hx(backupSet), known: hx(backupSet) === hx(keccak(encode(["bytes32[3]"], [this.backups])))};
  }
  async openState() {
    const s = await this.status();
    if (!s) throw new Stop(`Your wallet is not active on ${this.net.name} yet. Activate it first.`);
    if (!s.known) throw new Stop("The account's backup keys were changed elsewhere. Update the wallet first: Keys, Compare with the network.");
    return s;
  }
  running(s) { if (s.frozen) throw new Stop(WHY.Frozen); return s; }
  request(kind, fields) { return {pq0x: D.contract, kind, chain: this.net.id, account: this.address, backups: this.backups.map(low), ...fields}; }

  /** A transaction to an address without code succeeds and does nothing, so look before sending one. */
  async shared() {
    if (await partAt(this.net, this.identity.home, "PQ0X") !== true) throw new Stop(`PQ0X is not installed on ${this.net.name}. ${await wayIn(this.net, this.identity.home)}`);
  }

  // ---- opening

  /** For a network the address does not list: two of the original backup keys sign the starting state. */
  async openRequest(daily, guarded) {
    await this.shared();
    return {...this.request("open", {genesis: {daily, guarded}, deadline: await chainTime(this.net) + 7 * 86400}), backups: this.identity.backups.map(low)};
  }
  openData(r = null) {
    const i = this.identity, start = i.chains[this.net.id];
    if (!r && !start) throw new Stop("The address does not list this network, so two backup keys must sign to open it.");
    const genesis = r ? [bytes(r.genesis.daily), r.genesis.guarded] : [start.daily, start.guarded], pair = r ? pairOf(r) : [0, 0, new Uint8Array(), new Uint8Array()];
    if (!pair) throw new Stop("Two backup signatures are needed.");
    // The contract ignores what follows its arguments. The list of chains and the creator go there, so that the wallet file can be rebuilt from this transaction.
    return join(PQ0X.call("activate", genesis, i.backups.map(bytes), i.path(this.net.id), r ? r.deadline : 0, pair, i.root),
      MANIFEST, encode([LEAVES, "address"], [Object.entries(i.chains).map(([c, g]) => [c, g.daily, g.guarded]), i.home.creator]));
  }

  // ---- using the daily key

  /** Find the least gas that each call needs to do all of its work. It is part of what the account signs, so nobody can send the request with too little for a contract that hides a failure further down. */
  async budget(calls) {
    const run = async (limits, gas) => {
      try {
        await ethCall(this.net, this.address, PQ0X.call("simulate", calls.map((c, i) => [c.target, BigInt(c.value), bytes(c.data), limits[i]])), ZERO, gas);
      } catch (e) {
        const got = e instanceof NodeError ? PQ0X.error(revertData(e)) : null;
        if (got?.[0] === "Simulated") return {ok: got[1][0], used: got[1][1].map(Number)};
        if (e instanceof NoAnswer || e instanceof Stop) throw e;
        throw new Stop(`The node could not try this out: ${explain(e)}`);
      }
      throw new Stop("The node could not try this out. Use another node.");
    };
    let gas = D.gas.oneTransaction, first;
    try { first = await run(calls.map(() => 0), gas); } catch (e) { if (e instanceof NoAnswer) throw e; }
    if (!first?.ok.every(Boolean)) { gas = null; first = await run(calls.map(() => 0), gas); }      // a node that refuses this much gas, or calls that need more on a network that allows it
    const bad = first.ok.indexOf(false);
    if (bad >= 0) throw new Stop(`${calls.length > 1 ? `Action ${bad + 1}` : "This"} would fail, so nothing was signed.${await this.whyNot(calls, bad)}`);
    let limits = first.used.map(u => Math.max(30000, u + Math.floor(u / 4) + 5000));
    for (let turn = 0; turn < 8; turn++) {
      const {ok, used} = await run(limits, gas);
      if (ok.every(Boolean) && used.every((u, i) => u >= first.used[i])) return calls.map((c, i) => ({...c, minGas: limits[i]}));
      limits = limits.map(g => g * 2);
    }
    throw new Stop("No gas budget makes these actions do the same work every time.");
  }

  /** Why a call fails, if that is clear. What a later action of a batch needs may come from the ones before it, so only the first one can be tried on its own. */
  async whyNot(calls, n) {
    const c = calls[n], coins = calls.reduce((sum, x) => sum + BigInt(x.value), 0n);
    try {
      const have = await balanceOf(this.net, this.address);
      if (coins > have) return ` The account has only ${amount(have)} ${this.net.coin}.`;
      if (bytes(c.data).length && !(await codeAt(this.net, c.target)).length) return ` There is no contract at ${checksum(c.target)} on ${this.net.name}.`;
      const given = approvalOf(c), or = e => { if (e instanceof NoAnswer) throw e; return null; };
      if (takesAll(c) && await this.places(c.target)) return " It would let somebody take all of a token, now and later. PQ0X allows an approval of what the wallet holds at most, so choose an amount.";
      if (given?.short && await this.places(c.target)) return " It is an approval with fewer bytes than one needs. An old token would read the missing ones as zeros, which could stand for a far larger amount, so PQ0X refuses it.";
      if (given?.n) {
        const [places, held, already] = await Promise.all([this.places(c.target), read(this.net, c.target, "uint256", "balanceOf(address)", this.address).catch(or),
          given.more ? read(this.net, c.target, "uint256", "allowance(address,address)", this.address, given.spender).catch(or) : 0n]);
        if (places && places < 256n && held !== null && already !== null && given.n + already > held) {
          return ` It approves ${amount(given.n + already, Number(places))}, and PQ0X allows an approval of what the wallet holds of a token at most, now ${amount(held, Number(places))}.`;
        }
      }
      if (!n) await rpc(this.net, "eth_call", {from: this.address, to: c.target, value: qty(BigInt(c.value)), data: c.data}, "latest");
    } catch (e) { if (e instanceof NodeError) return /revert(ed)?\.?$/i.test(explain(e)) ? " The contract refused and gave no reason." : ` The contract refused: ${explain(e)}`; }
    return "";
  }

  /** Until when a payment can be used that is made now, and the service fee that it can meet until then: {deadline, rate, price}. A backup signature may take a while, as it comes from a device that is offline. */
  async quote(guarded, fee = undefined) {
    const deadline = await chainTime(this.net) + 3600 * (guarded ? 24 : 1);
    return {deadline, ...feeUntil(fee === undefined ? await feeOf(this.net, this.identity.home) : fee, deadline)};
  }
  /** How many decimals a token has, or null if it does not say. */
  places(token) { return read(this.net, token, "uint256", "decimals()").catch(e => { if (e instanceof NoAnswer) throw e; return null; }); }
  /** Does the service fee take a share of any of these calls? It does of coins and of tokens with decimals, and of nothing else, such as an NFT or a permission. */
  async shares(calls) {
    if (calls.some(c => BigInt(c.value))) return true;
    for (const token of transfers(calls).keys()) if (await this.places(token)) return true;
    return false;
  }
  /** The price comes on top of what the payment itself sends of its token. */
  async enoughForPrice(fee, calls) {
    const have = await read(this.net, fee.token, "uint256", "balanceOf(address)", this.address), sent = transfers(calls).get(checksum(fee.token)) ?? 0n;
    if (have < fee.price + sent) throw new Stop(`The service fee is ${priceText(fee)}${sent ? " on top of what you send" : ""}, and this wallet has ${priceText({...fee, price: have})} on ${this.net.name}.${sent ? "" : " Under Options you can pay it as a share of what you send instead."}`);
  }
  /** A payment that nobody has signed yet. With a submitter the account repays that address for the gas. With `price` the service fee is the price in its
      token instead of a share, if there is one. */
  async payment(calls, {submitter = null, repay = false, price: inPrice = false} = {}) {
    const s = this.running(await this.openState()), {deadline, ...fee} = await this.quote(s.guarded), feeRate = inPrice ? 0 : fee.rate, feePrice = inPrice ? fee.price : 0n;
    if (inPrice && !fee.price) throw new Stop("The service fee cannot be paid as a price here, or its token changes before this payment expires.");
    if (feePrice) await this.enoughForPrice(fee, calls);
    const ready = await this.budget(calls), price = repay ? (await feesOf(this.net)).most : 0n;
    const cap = repay ? BigInt(D.gas.overhead + (s.guarded ? D.gas.second : 0) + Math.floor(ready.reduce((n, c) => n + c.minGas, 0) * 11 / 10)) * price : 0n;
    const terms = {submitter: submitter ?? ZERO, maxGasPrice: String(price), maxRefund: String(cap), feeRate, feeToken: feePrice ? fee.token : ZERO, feePrice: String(feePrice)};
    if (feePrice && fee.unit) terms.feeUnit = [fee.unit.symbol, fee.unit.decimals];      // for the screen of an offline device only. Nobody signs it
    return this.request("spend", {epoch: s.epoch, nonce: s.nonce, guarded: s.guarded, calls: ready, terms, deadline});
  }

  /** The service fee, and the gas that the wallet pays back, come on top of what a payment sends. Stops if there is too little for all of it. */
  async enough(r) {
    const rate = r.terms.feeRate, sent = r.calls.reduce((n, c) => n + BigInt(c.value), 0n), fee = r.calls.reduce((n, c) => n + shareOf(c.value, rate), 0n), back = BigInt(r.terms.maxRefund);
    const need = sent + fee + back, have = await balanceOf(this.net, this.address), coin = this.net.coin;
    if (need > have) {
      const parts = [`${coins(sent, true)} ${coin} that it sends`, fee && `${coins(fee, true)} ${coin} of service fee`, back && `up to ${coins(back, true)} ${coin} of gas that the wallet pays back to ${brief(checksum(r.terms.submitter))}`].filter(Boolean);
      throw new Stop(`This takes ${coins(need, true)} ${coin}: ${parts.length > 1 ? `${parts.slice(0, -1).join(", ")}, and ${parts.at(-1)}` : parts[0]}. The wallet has ${short(have)} ${coin}.${back ? " Send less, or let the wallet's own gas account send it, which goes without being paid back." : ""}`);
    }
    for (const [token, n] of rate ? transfers(r.calls, rate) : []) {
      const [places, held] = await Promise.all([this.places(token), read(this.net, token, "uint256", "balanceOf(address)", this.address).catch(e => { if (e instanceof NoAnswer) throw e; return null; })]);
      if (places && held !== null && n > held) throw new Stop(`This takes ${amount(n, places)} of the token ${token} with the service fee, and the wallet has ${amount(held, places)}.`);      // the contract asks for decimals too, and takes no fee from anything else
    }
  }

  /** Websites accept a signature before the account is open on a listed network (ERC-6492). */
  async loginState() {
    const g = this.identity.chains[this.net.id];
    if (!g || (await codeAt(this.net, this.address)).length) return this.openState();
    await this.shared();
    return {daily: hx(g.daily), guarded: g.guarded, epoch: 1, frozen: false};
  }
  async message(hash, {text = null, caller = ZERO, minutes = 10} = {}) {
    const s = this.running(await this.loginState());
    return this.request("message", {epoch: s.epoch, guarded: s.guarded, hash: hx(hash), caller, deadline: await chainTime(this.net) + 60 * minutes, ...(text === null ? {} : {text})});
  }
  auth(r) {
    const backup = oneOf(r);
    if (r.guarded && !backup) throw new Stop("This account is guarded: one backup key must sign too.");
    return [bytes(r["daily signature"]), ...(r.guarded ? backup : NO_BACKUP)];
  }
  /** What a website or contract passes to isValidSignature. For an account that is not open yet, the call that opens it comes along. */
  async messageSignature(r) {
    const plain = encode(["uint64", "address", AUTH], [r.deadline, r.caller, this.auth(r)]);
    if ((await codeAt(this.net, this.address)).length) return hx(plain);
    return hx(join(encode(["address", "bytes", "bytes"], [this.identity.home.at.PQ0X, this.openData(), plain]), bytes("6492".repeat(16))));
  }

  // ---- using backup keys

  async freezeRequest(forever = false) {
    const s = await this.openState();
    return this.request("freeze", {backupNonce: s.backupNonce, deadline: forever ? FOREVER : await chainTime(this.net) + 86400});
  }
  /** Two backup keys set the account to these keys. What is not given stays as it is. Every new key signs too, and with another checker all keys do. `daily` is {public, box}. */
  async resetRequest({newDaily = null, backups = null, guarded = null, checker = null, daily = null} = {}) {
    const s = await this.openState(), old = this.backups.map(low);
    const n = {daily: newDaily?.public ?? s.daily, backups: (backups ?? old).map(low), guarded: guarded ?? s.guarded, checker: checksum(checker ?? s.checker)};
    const everything = n.checker !== checksum(s.checker), dailyToo = everything || n.daily !== s.daily;
    const r = this.request("reset", {backupNonce: s.backupNonce, deadline: await chainTime(this.net) + 7 * 86400, keys: n, prove: [...(dailyToo ? [n.daily] : []), ...n.backups.filter((b, i) => everything || b !== old[i])]});
    // With this an offline device can tell which backup keys are really the owner's.
    r.identity = {creator: this.identity.home.creator, backups: this.identity.backups, chains: Object.fromEntries(Object.entries(this.identity.chains).map(([c, g]) => [c, {daily: hx(g.daily), guarded: g.guarded}]))};
    if (dailyToo) {
      const signer = newDaily ?? daily;
      if (signer?.public !== n.daily) throw new Stop("The daily key has to show that it works with the new checker.");
      r.proofs = {[n.daily]: hx(await vault.ask("signDaily", signer.box, this.net.id, accept(digestOf(r))))};
    }
    return r;
  }

  // ---- a signed request

  data(r) {
    if (r.kind === "open") return this.openData(r);
    if (r.kind === "spend") return PQ0X.call("execute", callsOf(r), termsOf(r), this.auth(r));
    if (r.kind === "freeze") {
      const one = oneOf(r);
      if (!one) throw new Stop("One backup signature is needed.");
      return PQ0X.call("freeze", one[1], one[0], r.deadline, one[2]);
    }
    if (r.kind === "reset") {
      const pair = pairOf(r), proofs = r.prove.map(k => r.proofs?.[low(k)]);
      if (!pair) throw new Stop("Two backup signatures are needed.");
      if (proofs.some(p => !p)) throw new Stop("Every new key must sign too.");
      return PQ0X.call("reset", newKeys(r), r.backups.map(bytes), pair, proofs.map(bytes));
    }
    throw new Stop("This kind of request cannot be sent.");
  }
  /** How many bytes the transaction of a request has. A signature that is still missing is counted too. */
  size(r) {
    const gap = new Uint8Array(7856), open = r?.kind === "spend" && !r["daily signature"];
    return 130 + (open ? PQ0X.call("execute", callsOf(r), termsOf(r), [gap, ...(r.guarded ? [0, r.backups.map(bytes), gap] : NO_BACKUP)]) : r ? this.data(r) : this.openData()).length;
  }
  /** Where a request goes, or the opening of a listed network if there is none. */
  target(r) { return !r || r.kind === "open" ? this.identity.home.at.PQ0X : this.address; }

  /** Stops if the contract would refuse this request by now, and says why. `sender` is the account that pays for it. */
  async check(r, sender = null) {
    if (Number(r.chain) !== this.net.id || checksum(r.account) !== this.address) throw new Stop(`This request is for ${checksum(r.account)} on ${chainName(Number(r.chain))}.`);
    if (BigInt(await chainTime(this.net)) > BigInt(r.deadline)) throw new Stop("This request has expired. Make it again.");
    if (r.kind === "open") {
      if (await this.status()) throw new Stop("The account is already open on this network.");
      return;
    }
    const s = r.kind === "message" ? await this.loginState() : await this.openState();
    if (r.kind !== "reset") this.running(s);
    const fields = {spend: ["epoch", "nonce", "guarded"], message: ["epoch", "guarded"]}[r.kind] ?? ["backupNonce"];
    if (fields.some(n => r[n] !== s[n])) throw new Stop("Another payment or a change of keys came first, so this request does not fit any more. Make it again.");
    if (r.kind === "spend") {
      const f = await feeOf(this.net, this.identity.home), flat = BigInt(r.terms.feePrice);
      if (f && (flat && f.now.price ? f.now.price > flat || !same(f.now.token, r.terms.feeToken) : f.now.rate > r.terms.feeRate)) throw new Stop("The service fee is higher now than this request accepts, or its token changed. Make it again.");
    }
    const who = r.kind === "spend" ? checksum(r.terms.submitter) : ZERO;
    if (sender && who !== ZERO && who !== sender) throw new Stop(`Only ${who} can send this request, and here ${sender} pays the gas.`);
  }
  /** About how much gas a request takes, and how much its transaction offers. A node cannot tell for a payment that the daily key has not signed yet, so that is a figure from experience. */
  async gas(r, sender) {
    if (r?.kind === "spend" && !r["daily signature"]) {
      const calls = r.calls.map(c => c.minGas), shares = r.terms.feeRate ? calls.length : BigInt(r.terms.feePrice) ? 1 : 0, u = D.gas.usual, two = Number(r.guarded), back = Number(BigInt(r.terms.maxRefund) > 0n);
      const fee = one => this.net.id === 29 ? 0 : D.gas.feeLookup + one * shares, same = this.net.moreGas ?? 0;                      // what reading costs more on this network than on Ethereum
      const offered = same + D.gas.oneCheck + D.gas.secondCheck * two + fee(D.gas.feeDelivery), usual = same + u.one + u.second * two + (u.back + u.backSecond * two) * back + fee(u.delivery);
      return {gas: usual + Math.floor(calls.reduce((a, b) => a + b, 0) * 4 / 5), limit: Math.floor((Math.floor(offered * 21 / 20) + calls.reduce((n, g) => n + Math.floor(g * 64 / 63) + 45000, 0)) * 5 / 4)};
    }
    try {
      const gas = Number(await rpc(this.net, "eth_estimateGas", {from: sender ?? ZERO, to: this.target(r), data: hx(r ? this.data(r) : this.openData())}));
      return {gas, limit: Math.floor(gas * 11 / 10)};
    } catch (e) {
      if (e instanceof NodeError) throw new Stop(explain(e));
      throw e;
    }
  }
}

// ---------------------------------------------------------- bringing a wallet back

/** The wallet file from the transaction that opened an account. A lying node could name an account that belongs to somebody else, so either the transaction hash or the address has to fit. */
async function rebuild(net, hash, address = null, creator = null) {
  const tx = await fromPast(net, "eth_getTransactionByHash", hash);
  if (!tx) throw new Stop(`The node of ${net.name} does not know such a transaction.`);
  if (!tx.blockNumber) throw new Stop("This transaction is not in a block yet. Wait until it is.");
  if (!address) {
    let fits = false;
    try { fits = same(transactionHash(tx), hash); } catch { /* said below */ }
    if (!fits) throw new Stop("The node's answer does not fit this transaction hash. Enter the address of the wallet too.");
  }
  const data = bytes(tx.input), [own, types] = D.abi.functions.activate, h = hex(data), at = h.indexOf(hex(MANIFEST));
  if (h.slice(0, 8) !== own.replace("0x", "")) throw new Stop("This transaction did not open a PQ0X account.");
  const args = decode(types, data.slice(4));
  let chains = null, by = creator;
  if (at >= 0) {
    let list;
    try { [list, by] = decode([LEAVES, "address"], data.slice(at / 2 + MANIFEST.length)); } catch { throw new Stop("The list of chains in this transaction does not fit the address."); }
    chains = Object.fromEntries(list.map(([c, daily, guarded]) => [String(c), {daily: hx(daily), guarded}]));
  }
  if (!by) throw new Stop("This transaction does not say whose PQ0X it used. Choose the installation first.");
  if (!same(tx.to, installation(by).at.PQ0X)) throw new Stop(`This transaction did not open an account of the PQ0X that ${checksum(by)} made. If yours has another creator, choose that installation first.`);
  // Without the list this works only for an address that lists this one chain.
  const i = identityOf(args[1].map(hx), chains ?? {[net.id]: {daily: hx(args[0][0]), guarded: args[0][1]}}, by);
  if (hex(i.root) !== hex(args[5])) throw new Stop(chains ? "The list of chains in this transaction does not fit the address." : "Another program sent this transaction and left out the list of chains, so the wallet cannot be rebuilt from it. Use a backup file.");
  if (address && i.address !== checksum(address)) throw new Stop(`This transaction opened ${i.address}, not ${checksum(address)}.`);
  return {identity: i, block: Number(tx.blockNumber)};
}

/** The first block from which on something is so, and stays so until now. `is` asks a node about one block. About 30 short questions find it, if this node knows the state of old blocks. null if it knows
    none of them. What it does not know counts as not yet, so whatever comes out has to be looked up. */
async function sinceWhen(node, is, first, last) {
  const then = b => is(node, b).catch(e => { if (e instanceof NodeError) return null; throw e; });
  if (last - first > 20000 && await then(last - 20000) === null) return null;
  if (await then(first)) return first;
  for (let a = first; last - a > 1;) {
    const mid = a + Math.floor((last - a) / 2);
    if (await then(mid)) last = mid; else a = mid;
  }
  return last;
}
/** Walk through the logs of a contract from the newest block back to `first`, in steps that the node allows and in `most` of them. The first log that `fits`, or null. `onStep` hears the block, and ends
    the walk with false. */
async function walkLogs(node, filter, fits, {first, last, most, onStep}) {
  for (let step = 100000, n = 0; last >= first && n < most; n++) {
    const start = Math.max(first, last - step + 1);
    let logs;
    try {
      logs = await rpc(node, "eth_getLogs", {...filter, fromBlock: qty(start), toBlock: qty(last)});
    } catch (e) {
      if (!(e instanceof NodeError) || step < 40) throw e;
      step = Math.floor(step / 4);                 // this node allows smaller searches only
      continue;
    }
    const found = logs.reverse().find(fits);
    if (found) return found;
    last = start - 1;
    if (onStep(start) === false) return null;
  }
  return null;
}
/** One log of a contract, which `fits`, from block `first` on. `is` says for a node and a block whether it was written by then, and that leads straight to its block where a node knows old states. With the
    others the page goes from block to block. null if no node has it. */
async function findLog(net, filter, fits, is, {first = 0, onStep = () => {}} = {}) {
  const last = Number(await rpc(net, "eth_blockNumber")), nodes = nodesOf(net);
  first ||= await dayOne(net, last);
  for (const node of nodes) {
    const block = await sinceWhen(node, is, first, last).catch(refused);
    if (block !== null) for (const other of [node, ...nodes.filter(n => n !== node)]) {
      const logs = await rpc(other, "eth_getLogs", {...filter, fromBlock: qty(Math.max(first, block - 2)), toBlock: qty(Math.min(last, block + 2))}).catch(refused), found = logs?.reverse().find(fits);
      if (found) return found;
    }
  }
  for (const node of nodes) {
    const found = await walkLogs(node, filter, fits, {first, last, most: 1000, onStep}).catch(refused);
    if (found) return found;
  }
  return null;
}

/** The account's backup keys on this network. Replaced keys are found in the logs. */
async function currentBackups(acc, first = 0, onStep) {
  const s = await acc.status();
  if (!s || s.known) return acc.backups.map(low);
  const found = await findLog(acc.net, {address: acc.address, topics: [PQ0X.topic("KeysChanged")]}, l => hx(keccak(encode(["bytes32[3]"], [PQ0X.event(l).backups]))) === s.set, async (node, block) => {
    const then = await ethCall(node, acc.address, PQ0X.call("status"), ZERO, null, block);
    return then.length > 0 && hx(PQ0X.result("status", then)[6]) === s.set;
  }, {first, onStep});
  if (!found) throw new Stop(`${host(acc.net.node)} does not show the account's backup keys. Try another node: More, Network settings.`);
  return PQ0X.event(found).backups.map(hx);
}

/** The transaction that opened an address, found in the logs of PQ0X. */
async function openingOf(net, home, address, onStep) {
  if (!(await codeAt(net, address)).length) throw new Stop(`Nobody has activated ${address} on ${net.name}, as far as this node knows. Try the network that is on your paper. A wallet that was never activated needs its backup file.`);
  const found = await findLog(net, {address: home.at.PQ0X, topics: [PQ0X.topic("Activated"), hx(join(new Uint8Array(12), bytes(address)))]}, () => true, async (node, block) => (await rpc(node, "eth_getCode", address, qty(block))).length > 2, {onStep});
  return found?.transactionHash ?? null;
}

/** The instructions in a contract's code with which it could act differently tomorrow. None of them belongs into a signature checker. */
function changeable(code) {
  const names = {0x54: "SLOAD", 0x5c: "TLOAD", 0xf1: "CALL", 0xf2: "CALLCODE", 0xf4: "DELEGATECALL", 0xff: "SELFDESTRUCT"}, found = new Set();
  for (let i = 0; i < code.length; i += 1 + (code[i] >= 0x60 && code[i] <= 0x7f ? code[i] - 0x5f : 0)) if (names[code[i]]) found.add(names[code[i]]);
  return [...found];
}

// --------------------------------------------------------- does PQ0X work here?

/** Five free calls that show whether an installed PQ0X works on a network. */
async function checkInstallation(net, home) {
  const given = D.nist, call4 = signature => callData("verifyMessage(bytes,bytes,bytes,bytes)", bytes(given.key), bytes(given.message), bytes(given.context), signature);
  const good = bytes(given.signature), bad = good.slice();
  bad[100] ^= 1;
  const ask = async (name, ...values) => PQ0X.result(name, await ethCall(net, home.at.PQ0X, PQ0X.call(name, ...values)));
  const sample = identityOf([1, 2, 3].map(n => "0x" + `0${n}`.repeat(32)), {[net.id]: {daily: "0x" + "04".repeat(32), guarded: false}}, home.creator);
  const tests = [
    [`The wallet contract is version ${D.contract}`, async () => await ask("VERSION") === D.contract],
    ["It uses the right signature checker", async () => await ask("CHECKER") === home.at.Checker && await partAt(net, home, "Checker") === true],
    ["A sample wallet gets the same address there as on this page", async () => {
      const root = await ask("accountRoot", [bytes("04".repeat(32)), false], sample.backups.map(bytes), sample.path(net.id), 0);
      return hex(root) === hex(sample.root) && await ask("predict", root) === sample.address;
    }],
    ["The checker accepts a test signature from NIST", async () => X.number(await ethCall(net, home.at.Checker, call4(good))) === 1n],
    ["It refuses the same signature with one bit changed", async () => X.number(await ethCall(net, home.at.Checker, call4(bad))) === 0n],
  ];
  const out = [];
  for (const [title, run] of tests) {
    let ok = false;
    try { ok = await run(); } catch (e) { if (e instanceof NoAnswer) throw e; }      // without an answer nobody knows
    out.push({title, ok});
  }
  return out;
}
