// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// The wallets on this device, who pays the gas, and how a request becomes a transaction. The rules are those of cli.py.

// `batch` holds {call, fee, repay, other}, `want` a payment from a link that still waits for a wallet.
const state = {view: "wallet", net: 29, wallet: null, watch: null, pane: "assets", batch: [], want: null};

// ------------------------------------------------------------------ wallets

const keyOf = address => address.toLowerCase();
function walletAt(address) {
  const data = address && store.data.wallets[keyOf(address)];
  return data ? {data, name: data.name, identity: identityIn(data), address: data.address} : null;
}
const me = () => walletAt(state.wallet);
const here = () => netOf(state.net) ?? D.networks[0];
/** What the wallet knows about a network: the backup keys that work there, the number of the daily key, and since when. */
const liveOn = (w, chain) => ({backups: w.data.backups, file: 1, ...(w.data.live?.[chain] ?? {})});
const accountOn = (w, net) => new Account(net, w.identity, liveOn(w, net.id).backups);
const allWallets = () => Object.values(store.data.wallets);

function changeWallet(address, change) { store.save(d => { const w = d.wallets[keyOf(address)]; if (w) change(w); }); }
function changeLive(address, chain, changes) { changeWallet(address, w => { (w.live ??= {})[chain] = {backups: w.backups, file: 1, ...(w.live[chain] ?? {}), ...changes}; }); }
/** The account is open there and has the backup keys that this wallet knows. `tx` is the transaction that activated it, if this device has sent it. A copy on an offline device shows how old that is. */
const compared = (address, chain, changes = {}) => changeLive(address, chain, {open: true, compared: today(), ...changes});
const numbersOf = w => Object.keys(w.data["daily keys"] ?? {}).map(Number).sort((a, b) => b - a);
const nextNumber = w => Math.max(0, ...numbersOf(w), ...Object.values(w?.data.live ?? {}).map(x => x.file ?? 1)) + 1;
const boxOf = (w, n) => w.data["daily keys"]?.[n] ?? null;
const unlocked = w => Boolean(w) && numbersOf(w).some(n => vault.has(boxOf(w, n)));
/** Whatever has changed on a network since the first day. */
function changesOf(w) {
  const first = w.data.backups.map(low).join();
  return Object.entries(w.data.live ?? {}).map(([c, x]) => [c, x.backups.map(low).join(), x.file ?? 1]).filter(x => x[1] !== first || x[2] !== 1).sort();
}
/** What a backup file has to hold: every daily key on this device, and these changes. */
const contents = w => hex(X.sha256(utf8(JSON.stringify([numbersOf(w).map(n => boxOf(w, n).tag).sort(), changesOf(w)]))).slice(0, 8));
/** The day of the last backup file, as long as that one still has everything. */
const savedOn = w => w.data.saved?.has === contents(w) ? w.data.saved.day : null;
const noteSaved = address => { const list = markOf(assetPlaces(walletAt(address))); changeWallet(address, d => { d.saved = {day: today(), has: contents({data: d}), list}; }); };
/** Does the last backup file name every token and NFT that is in the list now? The keys do not depend on that. A file that says nothing about assets, such as the one of a daily key, names none. */
const listSaved = w => (w.data.saved?.list ?? "") === markOf(assetPlaces(w));
/** The transaction that activates a wallet on its first network names all of its keys. From then on two papers and the address bring it back. Before that it also takes
    a wallet file, so nobody should send anything yet, unless the owner has shown such a file to this page. `kept` is the day of that. */
const activeOn = w => Object.entries(w.data.live ?? {}).filter(([c, x]) => x.open && known(Number(c)) && !netOf(c).test);           // a test network or a private one may be gone tomorrow, and its history with it
const everActive = w => activeOn(w).length > 0;
const safe = (w, net = here()) => everActive(w) || Boolean(w.data.kept || w.data.live?.[net.id]?.open);

/** The public daily key of a file on a network, as far as this device knows it without a passphrase. Number 1 is the one from the first day, and the address names its keys. */
function publicOf(w, n, chain) {
  const l = liveOn(w, chain), first = w.identity.chains[chain] ? hx(w.identity.chains[chain].daily) : null;
  return w.data.signs?.[n]?.[chain] ?? (n === l.file ? l.daily ?? first : n === 1 ? first : null);
}
/** Is the daily key that works on a network on this device? null if that takes a passphrase to find out, or if the account is not open there. */
function keyThere(w, net, status) {
  if (!status) return null;
  const all = numbersOf(w).map(n => publicOf(w, n, net.id));
  return all.includes(status.daily) ? true : all.includes(null) ? null : false;
}
/** The number of the newest daily key that this wallet uses on any network, or that was just made. */
const newestKey = w => Math.max(w.data.fresh ?? 0, ...Object.values(w.data.live ?? {}).filter(x => x.open).map(x => x.file));
/** Where a newer daily key works than on this network, in words. After a theft the one from before is the thief's key too. Null if there is nothing to say, or if the owner has decided to keep it here. */
function newerElsewhere(w, net) {
  const x = liveOn(w, net.id), at = Object.entries(w.data.live ?? {}).filter(([c, y]) => Number(c) !== net.id && y.open && y.file > Math.max(x.file, x.keeps ?? 0)).map(([c]) => netOf(c)?.name ?? `chain ${c}`);
  return !at.length || !x.open && !w.identity.chains[net.id] ? null : at.length > 3 ? `${at.length} other networks` : listing(at);
}
const learnPublic = (address, n, chain, key) => changeWallet(address, d => { ((d.signs ??= {})[n] ??= {})[chain] = low(key); });
const listed = i => Object.fromEntries(Object.entries(i.chains).map(([c, g]) => [c, {daily: hx(g.daily), guarded: g.guarded}]));
const policy = guarded => guarded ? "High. A payment takes the daily key and one backup key" : "Standard. A payment takes the daily key";

/** [(where, the three backup keys that work there, the day this was compared with the chain)] */
function placesOf(w) {
  const all = Object.entries(w.data.live ?? {}).map(([c, x]) => [Number(c), x]).sort((a, b) => a[0] - b[0]);
  return [...all.filter(([, x]) => x.open || x.backups.some((b, i) => !same(b, w.data.backups[i]))).map(([c, x]) => ({where: chainName(c), backups: x.backups, day: x.compared ?? "never"})),
    {where: "networks where the account is not open yet", backups: w.data.backups, day: null}];
}
function freeName(wish) {
  const taken = new Set(allWallets().map(w => w.name)), clean = visible(String(wish).trim().replace(/\s+/g, " ")).slice(0, 40) || "Wallet";
  if (!taken.has(clean)) return clean;
  for (let n = 2; ; n++) if (!taken.has(`${clean} ${n}`)) return `${clean} ${n}`;
}

// ------------------------------------------------------------- whose PQ0X

const named = document.querySelector('meta[name="pq0x-creator"]')?.content.trim() ?? "";
/** The installation that new wallets belong to. Every wallet names its own. */
function creatorHere() {
  for (const a of [store.data.creator, named]) if (a && isAddress(a)) return checksum(a);
  for (const name of ["pq0x-deploy-" + D.contract, ...storesOf("pq0x-deploy-")]) {           // whoever has installed PQ0X with this browser
    try { const a = JSON.parse(localStorage.getItem(name))?.creator; if (a && isAddress(a)) return checksum(a); } catch { /* nothing to find */ }
  }
  return null;
}
const homeHere = () => creatorHere() ? installation(creatorHere()) : null;

// ------------------------------------------------------------ looking at a network

const seen = new Map();
const factsOf = (net, who) => { const k = `${net.id}:${who}`.toLowerCase(); if (!seen.has(k)) seen.set(k, {}); return seen.get(k); };
const subject = () => state.wallet ?? state.watch ?? creatorHere() ?? "nobody";
const facts = (net = here()) => factsOf(net, subject());

// ------------------------------------------------------------- asking many contracts

const MULTICALL = "0xcA11bde05977b3631167028862bE2a173976CA11", MULTICALL_CODE = "0xd5c15df687b16f2ff992fc8d767b4216323184a2bbc6ee2f9c398c318e770891";
const multicalls = new Map();                      // network -> whether Multicall3 is there, asked once per visit

/** The answers of many contracts: bytes for each, or null where one failed or said nothing. Multicall3 asks `most` of them with one request, where its code is the known one.
    Without it each is asked on its own. The answers are only shown: what a swap signs is the least that has to arrive, and the router checks that. */
async function reads(net, list, most = 24) {
  if (!list.length) return [];
  if (!multicalls.has(net.id)) multicalls.set(net.id, codeAt(net, MULTICALL).then(c => hx(keccak(c)) === MULTICALL_CODE, e => { multicalls.delete(net.id); throw e; }));
  if (await multicalls.get(net.id)) {
    const parts = [];
    for (let i = 0; i < list.length; i += most) parts.push(list.slice(i, i + most));
    const got = await Promise.all(parts.map(part => ethCall(net, MULTICALL, callData("aggregate3((address,bool,bytes)[])", part.map(([to, data]) => [to, true, data]))).then(raw => decode(["(bool,bytes)[]"], raw)[0])));
    return got.flat().map(([ok, data]) => ok && data.length ? data : null);
  }
  const out = [];
  for (let i = 0; i < list.length; i += 6) out.push(...await Promise.all(list.slice(i, i + 6).map(([to, data]) => ethCall(net, to, data).then(d => d.length ? d : null, e => { if (e instanceof NoAnswer) throw e; return null; }))));
  return out;
}

// ----------------------------------------------------------------- how it stands

/** Can this wallet receive here, and how does it stand? This looks at the wallet's own installation. `all` also looks again at code that was right before.
    Whoever asks while it looks already gets an answer from after that moment. */
function look(net = here(), {all = false} = {}) {
  if (offlineNow()) { redraw(); return null; }
  const f = facts(net);
  f.again = true; f.all ||= all;
  f.busy ??= (async () => {
    while (f.again) { const every = f.all; f.again = f.all = false; await lookOnce(net, f, every); }
    f.busy = null;
    redraw();
  })();
  return f.busy;
}
/** One look. What it finds goes onto the screen all at once, so that nobody sees half of it. */
async function lookOnce(net, f, all) {
  if (f !== facts(net)) return;                    // somebody has switched to another wallet meanwhile
  const w = me(), home = w?.identity.home ?? homeHere(), address = w?.address ?? state.watch, names = ["Deployer", "PQ0X", "Checker"], n = {error: null, no: "", installed: f.installed, there: f.there ?? null, tests: f.tests};
  try {
    [n.balance, n.there] = await Promise.all([address ? balanceOf(net, address) : null, home && (all || f.installed !== true) ? Promise.all(names.map(x => partAt(net, home, x))) : n.there]);
    n.installed = n.there ? n.there.includes("wrong") ? "wrong" : n.there.every(x => x === true) : null;
    if (n.installed === "wrong") n.no = `There is other code where PQ0X should be: ${names.filter((_, i) => n.there[i] === "wrong").map(x => home.at[x]).join(", ")}.`;
    if (n.installed === false) n.no = `This PQ0X is not installed on ${net.name}. Send nothing there. ${await wayIn(net, home)}`;
    if (n.installed === true) [n.fee, n.skew] = await Promise.all([feeOf(net, home), chainTime(net).then(t => t - Date.now() / 1000)]);      // the network's clock decides when a new fee starts
    if (w) {
      n.status = await accountOn(w, net).status();
      if (n.status?.known && !n.no) { const x = w.data.live?.[net.id]; if (!x?.open || x.compared !== today()) compared(w.address, net.id); }
      const own = ownGas(w, net);
      if (own?.address) [n.gas, {one: n.one}] = await Promise.all([balanceOf(net, own.address), tankOf(net, w, n.status)]); else n.gas = undefined;
      await recall(net, w.address);
    }
    if (n.installed === true && !n.no && !n.status && (all || !n.tests)) n.tests = await checkInstallation(net, home);      // nobody has used it here, so find out whether it would work
    const bad = n.status ? [] : (n.tests ?? []).filter(t => !t.ok);
    if (bad.length) n.no = `PQ0X does not work here. Failed: ${bad.map(t => t.title).join(", ")}.`;
    n.time = Date.now();
  } catch (e) {
    if (e instanceof Stop && w && n.there) n.no = e.message; else n.error = explain(e);
  }
  Object.assign(f, n);
}
/** How a network stands for the wallet on the screen, in one word and in a sentence. */
function standing(net = here(), w = me(), f = facts(net)) {
  if (offlineNow()) return {kind: "offline", word: "Offline", text: "Here you can make a wallet, check phrases and sign."};
  if (f.no) return {kind: "no", word: f.installed === false ? "Not installed" : "Do not use", text: f.no};
  if (f.error) return {kind: "silent", word: "No answer", text: f.error};
  if (!f.time) return {kind: "looking", word: "Checking", text: ""};
  if (!w) return {kind: f.installed ? "installed" : "unknown", word: f.installed ? "Installed" : "Unknown", text: ""};
  if (f.status?.frozen) return {kind: "frozen", word: "Frozen", text: `${PAUSED} ${STILL} Two backup keys start the wallet again.`};
  if (f.status && !f.status.known) return {kind: "changed", word: "Out of date", text: "The backup keys were changed elsewhere."};
  const newer = newerElsewhere(w, net), old = newer && {old: true, word: "Old key"};
  if (f.status) return {kind: "open", word: "Active", text: policy(f.status.guarded) + ".", ...(old ? {...old, text: `You have set a new daily key on ${newer}. Here the old one still works. If somebody may have it, set the new one here too before anybody sends something.`} : {})};
  if (!everActive(w)) return {kind: w.identity.chains[net.id] ? "ready" : "unlisted", early: true, word: "Not active yet", text: "Activate it before you receive anything. Until then your papers alone cannot bring it back."};
  if (w.identity.chains[net.id]) return {kind: "ready", word: "Ready", text: "Ready to receive. Activate it before larger amounts.", ...(old ? {...old, text: `You have set a new daily key on ${newer}. Here the wallet would still start with the first one. If somebody may have it, activate the wallet here and set the new key before anybody sends something.`} : {})};
  return {kind: "unlisted", word: "Not listed", text: "Your address does not list this network. Receive here only if you still have two of the three backup keys from the day you made the wallet. Activating takes them."};
}
const stale = (f, ms = 20000) => !f.time || Date.now() - f.time > ms;

// ------------------------------------------------------------------ who pays the gas
// Only an ordinary account can send a transaction. So every wallet has one of its own, the gas account. Its key comes from the same
// seed as the daily key, and the wallet pays it back with every payment. A browser wallet can take its place.

/** The gas account that pays for a wallet on a network. It belongs to the daily key that is in use there, or else to the newest one on this
    device. With `open` one that is unlocked comes first, for whatever does not need the daily key itself. The address of a gas account is
    known once its key was open here. A backup file could name any address, so none is taken from there. */
function ownGas(w = me(), net = here(), open = false) {
  if (!w) return null;
  const all = numbersOf(w), now = liveOn(w, net.id).file, order = all.includes(now) ? [now, ...all] : all, n = (open && order.find(x => vault.has(boxOf(w, x)))) || order[0];
  return n ? {kind: "own", name: GAS, n, box: boxOf(w, n), address: w.data.gas?.[n] ?? null} : null;
}
const payerOf = (w = me(), net = here()) => outside ?? ownGas(w, net);
/** Ask the part that holds the keys for the address of a gas account, and remember it. */
async function learnGas(address, n, box) {
  const at = checksum(keccak(await vault.ask("payer", box)).slice(12));
  if (walletAt(address)?.data.gas?.[n] !== at) { changeWallet(address, d => { (d.gas ??= {})[n] = at; }); look(); }
  return at;
}

/** Connect a browser wallet to pay the gas. */
async function connectPayer(option, again = false) {
  const mine = await connectBrowser(option, {again, changed: (by, there) => { if (!there && outside === by) outside = null; redraw(); }});
  if (mine && allWallets().some(w => same(w.address, mine.address))) throw new Stop("This account is a PQ0X wallet itself. Gas needs an ordinary account.");
  return mine;
}
/** Let a browser wallet pay from now on, or with null the gas account again. */
function payWithBrowser(mine) { outside = mine; store.save(d => { if (mine) d.paidBy = mine.id; else delete d.paidBy; }); redraw(); }
/** After a new start: the browser wallet that paid last, if it still allows this page without a question. */
async function payerAgain() {
  const was = store.data.paidBy;
  for (const pause of was ? [0, 400, 1500] : []) {
    await wait(pause);
    const o = browserWallets().find(x => x.id === was);
    if (o && !outside) { outside = await connectPayer(o, true).catch(() => null); redraw(); return; }
  }
}

// --------------------------------------------------------------- steps in a sheet

/** The account that pays, unlocked. `signs` is false if nothing but the gas needs the daily key. Then a person who has forgotten its passphrase can let a browser wallet pay. */
async function needPayer(s, {address}, net, signs = true) {
  const w = walletAt(address);                     // as it is now. It may have got a daily key since this sheet was opened
  if (outside) return outside;
  if (ownGas(w, net)) return ownPayer(s, w, net, signs);
  const other = await pickPayer(s, {head: para("The gas account belongs to the daily key, and there is none on this device."),
    more: [{icon: "plus", label: "Make a new daily key", small: "It comes with a gas account", value: "make"}]});
  if (other !== "make") { payWithBrowser(other); return other; }
  await makeDaily(s, w);
  return ownPayer(s, walletAt(w.address), net, signs);
}
/** The wallet's own gas account, unlocked. */
async function ownPayer(s, w, net, signs = true) {
  const own = ownGas(w, net, !signs), other = vault.has(own.box) ? null : await openDaily(s, w, own.n, signs ? null : {browser: true, why: "A new daily key comes with a gas account of its own, and that one can pay now. After that, let two backup keys set the new key: Keys, New daily key."});
  if (other === "another key") return ownPayer(s, walletAt(w.address), net, signs);
  if (other) { payWithBrowser(other); return other; }
  return {...own, address: await learnGas(w.address, own.n, own.box)};
}
/** A new daily key in a file of its own. It works on a network once two backup keys have set it there. */
async function makeDaily(s, w, head = null) {
  const passphrase = await choosePassphrase(s, head);
  s.busy("Making the key");
  const box = await vault.ask("make", "daily key", passphrase), number = nextNumber(w);
  vault.opened.add(box.tag);
  changeWallet(w.address, d => { (d["daily keys"] ??= {})[number] = box; d.fresh = number; });
  await learnGas(w.address, number, box);
  return number;
}
const pickPayer = (s, options = {}) => pickBrowser(s, {connect: connectPayer, ...options});

/** The price of a request for the account that sends it. `need` is what that account has to hold: the most that the gas can cost, and what the network takes for data and for its operator. */
async function priceFor(acc, r, by) {
  const g = await acc.gas(r, by.address), [p, more] = await Promise.all([priceOf(acc.net, g), chargesOf(acc.net, acc.net.dataFee ? acc.size(r) : 0, g.limit)]);
  return {...p, data: more?.data ?? null, operator: more?.operator ?? 0n, need: p.most + (more ? more.data + more.operator : 0n)};
}

/** What a gas account needs on a network: `one` pays for a simple payment at the highest price that it may offer, below `low` it is filled up to `full`. */
async function tankOf(net, w, status = factsOf(net, w.address).status) {
  const guarded = status?.guarded ?? w.identity.chains[net.id]?.guarded, {most} = await feesOf(net), limit = Math.ceil((D.gas.oneCheck + (guarded ? D.gas.secondCheck : 0)) * 1.4 + 250000);
  const one = most * BigInt(limit) + 2n * (await dataFeeOf(net, guarded ? 17000 : 9000, limit) ?? 0n);
  return {one, low: one * 3n / 2n, full: roundUp(one * 3n)};
}

/** Ask for coins for the gas account, and go on when they are there. With `fixed` nobody else can pay. */
async function fillGas(s, net, w, by, need, {fixed = false} = {}) {
  const {full} = await tankOf(net, w);
  s.title("Add gas");
  await askCoins(s, net, by.address, {name: by.kind === "own" ? GAS : by.name, want: full > need ? full : roundUp(need * 2n), need, text: "The gas account pays the network for your PQ0X account. It is an ordinary account, not post quantum, so keep only a little in it.",
    extra: fixed ? [] : [["Let a browser wallet pay instead", async () => { payWithBrowser(await pickPayer(s)); return true; }, {class: "plain"}]]});
}
const LOOK_UP = "Nobody can look up a passphrase, and what is in the old gas account is lost.";
/** The daily key that the account uses on this network, open and ready to sign. It is looked for in the recorded file first, then in the others. */
async function needDaily(s, {address}, acc, publicKey) {
  const w = walletAt(address), first = liveOn(w, acc.net.id).file, had = n => w.data.signs?.[n]?.[acc.net.id] ?? null, all = numbersOf(w).filter(n => [null, publicKey].includes(had(n))).sort((a, b) => (had(b) === publicKey) - (had(a) === publicKey) || (b === first) - (a === first) || b - a);
  for (const n of all) {
    const box = boxOf(w, n);
    if (!vault.has(box)) await openDaily(s, w, n);
    s.busy("Opening the daily key");
    const [pk] = await vault.ask("dailies", box, [acc.net.id]);
    learnPublic(w.address, n, acc.net.id, hx(pk));
    if (hx(pk) === publicKey) { if (n !== first) changeLive(w.address, acc.net.id, {file: n, daily: publicKey}); return {public: publicKey, box, number: n}; }
  }
  throw new Stop(`The daily key that works on ${acc.net.name} is not on this device. Restore a newer backup file, or set a new key with two backup keys: Keys, New daily key.`);
}
/** Ask for the passphrase of a daily key. With `instead` another key will do as well: a person who has forgotten the passphrase makes a new one, for the reason in `why`, and the answer is "another key".
    If only the gas is paid with it, a browser wallet can be the answer too. Without `instead` two backup keys have to set a new key first. */
async function openDaily(s, w, n, instead = null) {
  const input = h("input", {type: "password", autocomplete: "off", autofocus: true}), title = s.head.textContent;
  s.title(`Unlock ${w.name}`);
  const other = await s.step({body: [numbersOf(w).length > 1 ? quiet(`Daily key ${n}`) : null, field("Passphrase", input)], main: "Unlock", run: async () => {
    if (!input.value) throw new Stop("Type the passphrase.");
    await vault.open(boxOf(w, n), input.value);
    return null;
  }, extra: [instead?.browser && ["Let a browser wallet pay instead", () => pickPayer(s), {class: "plain"}], ["I have forgotten it", () => "forgotten", {class: "plain"}]]});
  if (other === "forgotten") {
    if (!instead) { s.close(); newDailyKey(walletAt(w.address), LOOK_UP); throw new Closed(); }
    s.title("New daily key");
    await makeDaily(s, w, para(LOOK_UP, " ", instead.why));
    s.title(title);
    return "another key";
  }
  s.title(title);
  s.busy("One moment");
  if (!other) await learnGas(w.address, n, boxOf(w, n));
  redraw();
  return other;
}
const unlockWallet = w => sheetFlow("Unlock", async s => {
  const own = ownGas(w);
  if (!own) throw new Stop("No daily key is on this device.");
  await openDaily(s, w, own.n);
  s.close();
});

/** A call that the wallet has no words for: what the Contracts page can say about it, and its bytes. */
function inside(r, c) {
  const said = readBack(r.chain, c);
  return [said && h("div", {class: "said"}, quiet(said.head), factsList(said.rows)), fold("Encoded call", raw(hx(bytes(c.data))))];
}

/** A call for the eye: {title, big, to, contract, sum}. All of it comes out of the bytes that get signed. Only the name and the decimals of a token come from
    the owner's own list. null if there is no short way to say it. `contract` is the token's, and none for coins. `sum` is what the service fee takes a share of: {n, places, unit}. */
function glance(r, c) {
  const coin = coinOf(r.chain), data = bytes(c.data), value = BigInt(c.value), f = hex(data.slice(0, 4));
  const a = assetsOf({id: Number(r.chain)}, checksum(r.account)).find(x => same(x.address, c.target)), tanks = Object.values(walletAt(r.account)?.data.gas ?? {}), refill = tanks.some(t => same(t, c.target));
  if (!data.length) return {title: refill ? "Fills the gas account up" : "You send", refill, big: `${amount(value)} ${coin}`, to: checksum(c.target), contract: null, sum: {n: value, places: 18, unit: coin}};
  if (value || !a) return null;
  const contract = checksum(a.address), said = (big, to, sum = null) => ({title: "You send", big, to, contract, sum});
  try {
    if (f === "a9059cbb" && a.kind === "erc20") { const [to, n] = exactly(["address", "uint256"], data.slice(4)); return said(`${amount(n, a.decimals)} ${a.symbol}`, to, a.decimals ? {n, places: a.decimals, unit: a.symbol} : null); }
    if (f === "42842e0e" && a.kind === "erc721") { const [, to, id] = exactly(["address", "address", "uint256"], data.slice(4)); return said(`${a.name} #${id}`, to); }
    if (f === "f242432a" && a.kind === "erc1155") { const [, to, id, n] = exactly(["address", "address", "uint256", "uint256", "bytes"], data.slice(4)); return said(`${amount(n, 0)} × ${a.name} #${id}`, to); }
  } catch { /* the words below say what it is */ }
  return null;
}
/** The service fee that a payment accepts, as a list of amounts, or null. Every coin and every token contract is counted on its own, because two tokens can have the same name.
    Then the addresses tell them apart. The order of the actions does not matter. */
function feeWords(r, seen_) {
  if (r.kind !== "spend" || !r.terms.feeRate && !BigInt(r.terms.feePrice)) return null;
  if (BigInt(r.terms.feePrice)) {                 // the unit as the token says it now, never from the request, where nobody signed it
    const f = facts(netOf(Number(r.chain)) ?? here())?.fee, unit = [f?.now, f?.coming].find(x => x?.unit && same(x.token, r.terms.feeToken))?.unit ?? null;
    return [priceText({price: BigInt(r.terms.feePrice), token: checksum(r.terms.feeToken), unit})];
  }
  const share = `${amount(r.terms.feeRate, 2)}%`, sums = new Map(), taxed = seen_.filter(x => x?.sum), rise = riseOf(r);
  if (!seen_.every(Boolean)) return [rise ? `${amount(rise.now, 2)}% of what is sent now, up to ${share} from ${timeOf(rise.start * 1000)}` : `${share} of what is sent`];
  for (const x of taxed) {
    const key = x.contract ?? "", s = sums.get(key) ?? {...x.sum, n: 0n, now: 0n, contract: x.contract};
    s.n += shareOf(x.sum.n, r.terms.feeRate);
    s.now += shareOf(x.sum.n, rise ? rise.now : r.terms.feeRate);
    sums.set(key, s);
  }
  if (!sums.size) return ["None on this"];
  const list = [...sums].sort((a, b) => a[0] < b[0] ? -1 : 1).map(x => x[1]), twins = x => list.filter(y => plainName(y.unit) === plainName(x.unit)).length > 1;
  const said = (x, n) => `${amount(n, x.places)} ${x.unit}${twins(x) && x.contract ? ` ${brief(x.contract)}` : ""}`, all = taxed.every(x => x.refill) ? `${share} of what goes to the gas account` : share;
  if (rise) {                                     // a higher share can start before the payment ends: what it takes now, and the most, which is what was signed
    const from = `from ${timeOf(rise.start * 1000)}`, now = `${amount(rise.now, 2)}%`;
    return list.length > 1 ? [...list.map(x => `${said(x, x.now)} now, up to ${said(x, x.n)}`), `${now} now, ${all} ${from}`] : [`${said(list[0], list[0].now)} (${now}) now`, `up to ${said(list[0], list[0].n)} (${all}) ${from}`];
  }
  return list.length > 1 ? [...list.map(x => said(x, x.n)), all === share ? `${share} of each` : all] : [`${said(list[0], list[0].n)} (${all})`];
}
/** The service fee of a network in full, for a list: what is in force and what has been announced, with the address of the token, who gets it, and when it starts. */
function feeRows(n, f) {
  if (n.id === 29) return [["Service fee", "None, for good"]];
  if (!f.fee) return [["Service fee", "0.5% or a price of 10 tokens at most"]];
  const change = tokenChange(n, f), one = (x, title, token, to) => [[title, feeText(x)], x.price && !change && [token, twoLines(checksum(x.token))], (x.rate || x.price) && [to, twoLines(checksum(x.to))]];        // two tokens stand in changeNote() together
  return [...one(f.fee.now, "Service fee", "Fee token", "Fee goes to"), ...(f.fee.start > clockOf(n) ? one(f.fee.coming, `From ${timeOf(f.fee.start * 1000)}`, "Its token", "It goes to") : [])];
}
/** Another contract has been announced for the price of the service fee: {from, to, at, twins}, or null. Two tokens can have the same name, so both stand there with their whole addresses. */
function tokenChange(n, f) {
  const x = n.id === 29 ? null : f.fee;
  return x?.now.price && x.coming.price && x.start > clockOf(n) && !same(x.now.token, x.coming.token) ? {from: checksum(x.now.token), to: checksum(x.coming.token), at: timeOf(x.start * 1000), twins: x.now.unit && x.coming.unit && plainName(x.now.unit.symbol) === plainName(x.coming.unit.symbol)} : null;
}
function changeNote(n, f) {
  const c = tokenChange(n, f);
  return c ? note("warn", strong("The fee token changes."), `From ${c.at} a price is paid in another contract${c.twins ? ", which has the same name" : ""}. Compare it with the one that was announced for PQ0X.`, factsList([["Until then", twoLines(c.from)], ["From then on", twoLines(c.to)]])) : null;
}
/** The same in one line, for the bottom of the page: what the network on the screen says now. Empty before it has answered. */
function feeNow(n = here(), f = facts(n)) {
  const said = x => feeText(x).replace(/^None$/, "none"), c = tokenChange(n, f);
  return n.id === 29 || !f.fee ? "" : `In force on ${n.name}: ${said(f.fee.now)}${f.fee.start > clockOf(n) ? `, from ${timeOf(f.fee.start * 1000)} ${said(f.fee.coming)}` : ""}.${c ? ` The fee token changes then, from ${c.from} to ${c.to}.` : ""}`;
}
/** The clock of a network, as the last look has found it. */
const clockOf = net => Date.now() / 1000 + (facts(net)?.skew ?? 0);
/** A share that is higher than the one of now and starts before a payment ends, as {now, start}, or null. What a payment signs is the higher one, and the contract takes the
    one in force when the payment is made. */
function riseOf(r) {
  const net = netOf(Number(r.chain)), f = net ? facts(net)?.fee : null;
  if (!f?.now || !(f.start > clockOf(net)) || f.start > Number(r.deadline)) return null;
  const now = Math.min(f.now.rate, r.terms.feeRate);
  return now < r.terms.feeRate ? {now, start: f.start} : null;
}

/** The parts of a payment's service fee that the review shows in full: the token of a price, who gets the fee, and whether this wallet has paid the fee in this token
    before on this network. The receiver is not signed: the contract pays the one whose fee is in force at that moment, so a coming one is named too. */
function feeParts(r) {
  if (r.kind !== "spend" || !r.terms.feeRate && !BigInt(r.terms.feePrice)) return {token: null, to: [], fresh: false, next: null};
  const net = netOf(Number(r.chain)), f = net ? facts(net)?.fee : null, token = BigInt(r.terms.feePrice) ? checksum(r.terms.feeToken) : null;
  const next = token && f?.coming?.price && f.start > clockOf(net) && !same(f.coming.token, token) ? {token: checksum(f.coming.token), start: f.start} : null;      // another one has been announced
  const plans = f ? [f.now, ...(f.start <= Number(r.deadline) ? [f.coming] : [])].filter(x => x && (x.rate || x.price)) : [], to = [...new Set(plans.map(x => checksum(x.to)))];
  let fresh = false;
  try { fresh = Boolean(token && f && !activityOf(net, r.account).some(x => x.flat && same(x.flat, token) && x.status === "done")); } catch { /* no record here, as on a device offline: say nothing */ }
  return {token, to, fresh, next};
}
/** What a request does, made from the same fields as its digest. `costs` are more rows for the list. */
function reviewOf(r, costs = []) {
  const d = describe(r), short = x => /^0x[0-9a-fA-F]{64}$/.test(x) ? mono(`${x.slice(0, 10)}…${x.slice(-8)}`) : /^0x[0-9a-fA-F]{40,}$/.test(x) ? mono(x) : x, cap = x => x[0].toUpperCase() + x.slice(1);
  const swap = swapOf(r), seen_ = r.kind === "spend" ? r.calls.map(c => glance(r, c)) : [], [one] = seen_, simple = one && !one.refill && seen_.slice(1).every(x => x?.refill), token = x => x.contract && ["Contract", mono(brief(x.contract))];
  const fills = seen_.slice(1).filter(x => x?.refill), fee = feeWords(r, swap && swapSums(r, swap, fills) || seen_);          // the gas account's share counts too
  const all = fold("All details", raw(asText(d).join("\n")));
  // Also on the offline device, where nobody sees the price: what the wallet gives back for the gas at most, and to whom.
  const back = r.kind === "spend" && BigInt(r.terms.maxRefund), to = back && checksum(r.terms.submitter), own = back && Object.values(walletAt(r.account)?.data.gas ?? {}).some(t => same(t, to));
  const {token: feeToken, to: feeTo, fresh: newToken, next: nextToken} = feeParts(r);
  const facts_ = [[{spend: "From", message: "Signed by"}[r.kind] ?? "Account", labelled(PQ, d.account)], ["Network", netOf(r.chain)?.name ?? d.chain], simple && token(one), ...(simple || swap ? fills.map(x => ["To the gas account", x.big]) : []), fee && ["Service fee", fee.map(x => h("div", {}, x))],
    feeToken && ["Fee token", twoLines(feeToken)], nextToken && ["Fee token changes to", [twoLines(nextToken.token), h("small", {}, `from ${timeOf(nextToken.start * 1000)}`)]], fee && feeTo.length && ["Fee goes to", feeTo.map(x => twoLines(x))],
    ...costs, back && ["Gas paid back", [`at most ${coins(back, true)} ${coinOf(r.chain)}`, own ? h("small", {}, "by the PQ0X account to your gas account") : [h("small", {}, "by the PQ0X account to"), twoLines(to)]]], (!costs.length || d.kind === "message") && ["Valid", d.until.replace("Valid until ", "until ")]];
  const after = d.kind === "reset" ? d.after.length ? note("bad", d.after.slice(0, 2).join(" "), ...d.after.slice(2)) : null : d.kind === "freeze" ? note("", ...d.after)
    : d.kind === "message" && !d.text ? note("bad", "Nobody can see what this hash stands for. It can be a permission to take your tokens.")
    : newToken ? note("warn", strong("No payment of the service fee in this token is known on this device."), "Two tokens can have the same name. Compare its address with the one that was announced for PQ0X, or pay the fee as a share instead.") : null;
  if (swap) return swapReview(r, swap, facts_, after, all);
  if (simple) return h("div", {class: "review"}, h("div", {class: "amount"}, h("small", {}, one.title), h("strong", {}, one.big)), h("div", {class: "to"}, h("small", {}, "To"), twoLines(one.to)), after, factsList(facts_), all);
  const name = x => ({spending: "Security level"})[x.name] ?? cap(x.name), value = x => x.name !== "spending" ? short(x.value) : /AND/.test(x.value) ? "High" : "Standard";
  return h("div", {class: "review"}, d.kind === "message" ? quiet(d.text ? "You sign this text" : "You sign this hash") : d.title ? para(strong(d.title)) : null, d.kind === "message" && !d.text ? raw(low(r.hash)) : null,
    d.calls.map((lines, i) => { const x = seen_[i]; return h("div", {class: "act"}, h("span", {class: "pic"}, String(i + 1)), h("div", {}, x ? [h("b", {}, `${x.title}${x.refill ? "" : ` ${x.big}`}`), x.refill ? para(x.big) : twoLines(x.to), x.contract ? quiet("Contract ", mono(brief(x.contract))) : null] : [h("b", {}, lines[0]), ...lines.slice(1).map(x => para(x)), ...(lines[0].startsWith("Call ") ? inside(r, r.calls[i]) : [])])); }),
    d.text ? raw(d.text.join("\n")) : null, after,
    factsList([...d.rows.map(x => [name(x), [value(x), x.note ? h("div", {class: x.bad ? "note bad" : "quiet"}, x.note.replace(/0x[0-9a-f]{64}/g, k => brief(k))) : null]]), ...facts_, d.kind === "message" && ["For", checksum(r.caller) === ZERO ? "Any website or contract" : twoLines(checksum(r.caller))]]), all);
}

/** Collect the backup signatures that a request still needs, typed here. Gives false if somebody goes back instead. */
async function wordsHere(s, requests, {why = null, back = false} = {}) {
  if (!s.agreed && !offlineNow()) {
    const go = await s.step({body: note("warn", strong("This device is online."), "Whoever has got into it could read the words that you type. Signing offline is safer."), main: "Type them here all the same", danger: true, extra: [back && ["Back", () => "back"]]});
    if (go === "back") return false;
    s.agreed = true;
  }
  const open = () => requests.filter(r => lacks(r));
  while (open().length) await signPhrase(s, requests, [why, quiet(`Still needed: ${[...new Set(open().map(lacks))].join(", ")}.`)]);
  return true;
}
/** One phrase signs all the requests that it can still sign. */
async function signPhrase(s, requests, head) {
  const can = () => Object.assign({}, ...requests.map(r => wanted(r).can)), entry = wordEntry([...Array(24).keys()]);
  return s.step({body: [head, quiet("The 24 words of one backup key, from paper."), entry.el], main: "Sign", run: async () => {
    const entropy = entropyOf(entry), key = hx((await vault.ask("backups", [entropy]))[0]);
    if (!can()[key]) { entry.clear(); throw new Stop("A good phrase, but not one that is needed here."); }
    const name = can()[key], mine = requests.filter(r => wanted(r).can[key]);
    await signWithBackup(mine, entropy, key);
    toast(`Signed with ${name}`);
    return {key, name, mine};
  }});
}
/** The 32 bytes behind the words that somebody has typed. Words that do not fit together are asked for again. */
function entropyOf(entry) {
  const words = entry.words();
  try { return fromPhrase(words); } catch (e) { entry.clear(); throw e; }
}

/** What a request in a file is worth to somebody who has it. */
function stage(r) {
  const {daily} = openEnds(r), missing = [lacks(r), daily ? "your daily key, which signs when you use the file" : ""].filter(Boolean), only = r.kind === "spend" ? checksum(r.terms.submitter) : ZERO;
  const then = `${only === ZERO ? "whoever has the file" : `only ${only}`} can use it, and nobody asks you again.`;
  if (missing.length) return `Nobody can use it yet. It still needs ${listing(missing)}.${r.kind === "spend" && !daily ? ` With that it is complete: ${then}` : ""}`;
  return `It is complete. ${then[0].toUpperCase()}${then.slice(1)}`;
}
const fileName = (w, r, more = "") => `PQ0X ${w.name} ${r.kind}${more} ${netOf(r.chain)?.slug ?? r.chain} ${today()}.json`;

const steps = list => h("ol", {class: "plainlist"}, list.map(([i, t]) => h("li", {}, icon(i), t)));

/** What the page has to do once a request was sent or saved, such as emptying a form. It happens even if somebody closes the sheet at the end. */
const afterwards = new WeakMap();
const keepFile = (name, r) => { saveFile(name, toJSON(r)); afterwards.get(r)?.(); };

/** Show a new request. Then save it for the offline device, or have it signed here and use it. */
async function carryOut(s, w, acc, r, {forLater = false, saveOnly = null} = {}) {
  while (saveOnly) {                               // somebody else sends this payment, so the daily key signs at once
    const needs = lacks(r), warning = note("warn", strong(`With the ${needs ? "signed " : ""}file ${brief(saveOnly)} can make this payment.`), "Nobody asks you again. Another payment of yours, sent before it, makes the file worthless.");
    const how = await s.step({body: [reviewOf(r), needs ? note("", strong(`Needs ${needs}.`), "Sign on a device that is offline.") : null, warning], main: needs ? "Save for offline signing" : "Sign", run: () => "file", extra: [needs && ["Type the words here", () => "here"]]});
    if (how === "here" && !await wordsHere(s, [r], {back: true})) continue;
    await signDaily(s, w, acc, r);
    keepFile(fileName(w, r), r);
    const give = `Give the ${lacks(r) ? "signed " : ""}file to the owner of ${brief(saveOnly)}, with the public wallet file. They use it under More, Offline signing, Use a signed file.`;
    await s.done({body: [success("The file is saved"), lacks(r) ? steps([["file", "Take it to the offline device, with this page and the public wallet file."], ["pen", "There: More, Offline signing, Sign a request."], ["send", give]]) : quiet(give), quiet(stage(r))]});
    return {saved: true};
  }
  while (lacks(r)) {
    const what = await s.step({body: [reviewOf(r), note("", strong(`Needs ${lacks(r)}.`), "Sign on a device that is offline.")], main: "Save for offline signing", run: () => { keepFile(fileName(w, r), r); return "saved"; },
      extra: [["Type the words here", () => "here"]]});
    if (what === "saved") {
      await s.done({body: [success("The request is saved"), steps([["file", "Take the file to the offline device, with this page and the public wallet file."], ["pen", "There: More, Offline signing, Sign a request."], ["send", forLater ? "Keep the signed file for an emergency. Make a new one after two backup keys have acted on this network." : "Back here: More, Offline signing, Use a signed file."]]), quiet(stage(r))]});
      return {saved: true};
    }
    if (!await wordsHere(s, [r], {back: true})) continue;
    if (forLater) {
      saveFile(fileName(w, r, " ready"), toJSON(r));
      await s.done({body: [success("The freeze is saved"), quiet("Keep the file for an emergency. It can freeze the wallet and do nothing else. Make a new one after two backup keys have acted on this network.")]});
      return {saved: true};
    }
  }
  return use(s, w, acc, r);
}

async function signDaily(s, w, acc, r) {
  const daily = await needDaily(s, w, acc, (await acc.loginState()).daily);
  s.busy("Signing");
  r["daily signature"] = hx(await vault.ask("signDaily", daily.box, acc.net.id, digestOf(r)));
}

/** Ask, let the daily key sign if it has not yet, and send. Without a request this opens the account on a listed network. */
async function use(s, w, acc, r = null) {
  const net = acc.net;
  if (r?.kind === "message") {
    await s.step({body: reviewOf(r), main: "Sign"});
    if (openEnds(r).daily) await signDaily(s, w, acc, r);
    const open = (await codeAt(net, acc.address)).length > 0, signature = await acc.messageSignature(r);
    await s.done({body: [success("Signed"), open ? null : note("warn", "The wallet is not active here yet. If the website refuses this signature, activate the wallet and sign again."), raw(signature, {class: "few"}), button("Copy the signature", () => copy(signature, "Signature copied"), {icon: "copy", class: "main"}), quiet("Paste it into the website.")], main: "Done"});
    return {signature};
  }
  const signs = r?.kind === "spend";
  let by = await needPayer(s, w, net, signs), agreed = 0n;
  const title = s.head.textContent, only = r?.kind === "spend" ? checksum(r.terms.submitter) : ZERO;
  if (by.kind === "browser" && only !== ZERO && only !== by.address && same(only, ownGas(w, net)?.address)) by = await ownPayer(s, w, net);      // the gas account was named, so it has to pay
  for (;;) {
    s.busy("Working out the price");
    if (r) await acc.check(r, by.address);         // also after the question, because something else can have come first in the meantime
    const p = await priceFor(acc, r, by), have = await balanceOf(net, by.address);
    if (by.kind === "own" && have < p.need) {
      await fillGas(s, net, w, by, p.need, {fixed: only !== ZERO});
      s.title(title);
      if (only === ZERO) by = await needPayer(s, w, net, signs);
      continue;
    }
    if (p.least > agreed) {                        // the first time, and again if what was agreed is not enough any more
      const costs = costRows(net, p, by);
      if (r) s.title("Review");
      const choice = await s.step({body: [r ? reviewOf(r, costs) : h("div", {class: "review"}, para("Your wallet goes live on ", strong(net.name), ". You do this once."), factsList([["Payments take", w.identity.chains[net.id].guarded ? "Daily key and one backup key" : "Daily key"], ...costs])),
        agreed ? note("warn", net.dataFee && p.data === null ? `Now ${net.name} has counted its data fee too.` : "The price went up in the meantime.") : null, have < p.need ? note("bad", "The browser wallet has too little. It must hold the highest amount, and gets back what is not used.") : null],
        main: agreed ? "Send it all the same" : !r ? "Activate" : r.kind === "spend" ? "Send" : r.kind === "freeze" ? "Freeze" : r.kind === "open" ? "Activate" : "Set these keys", danger: r?.kind === "freeze", extra: [by.kind === "browser" && ownGas(w, net) && only === ZERO && ["Use the gas account", () => "own", {class: "plain"}]]});
      agreed = choice === "own" ? 0n : p.most;
      s.title(title);
      if (choice === "own") { payWithBrowser(null); by = await needPayer(s, w, net, signs); continue; }
    }
    if (!r || !openEnds(r).daily) return finish(s, w, acc, r, by, {limit: p.limit, agreed});
    await signDaily(s, w, acc, r);
  }
}
/** What the network takes, and who pays it. What the wallet gives back for it stands in the review, because the wallet signs that. */
const costRows = (net, p, by) => [["Network fee", [`about ${coins(p.likely)} ${net.coin}`, h("small", {}, `at most ${coins(p.most, true)} ${net.coin}`)]],
  net.dataFee && ["Data fee", p.data === null ? `extra, set by ${net.name}` : `about ${coins(p.data, true)} ${net.coin}`], p.operator && ["Operator fee", `about ${coins(p.operator, true)} ${net.coin}`], ["Paid by", by.kind === "browser" ? labelled(by.name, by.address) : labelled(GAS, by.address)]].filter(Boolean);

async function finish(s, w, acc, r, by, {limit, agreed}) {
  const net = acc.net, opening = !r || r.kind === "open", say = (text, hash) => s.busy(text, hash ? out(exploreTx(net, hash), brief(hash)) ?? brief(hash) : null);
  if (r) await acc.check(r, by.address);
  if (opening) await acc.shared();
  s.busy(by.kind === "browser" ? "Open your browser wallet" : "Sending");
  let receipt, entry = null;
  try {
    receipt = await sendFrom(by, net, {to: acc.target(r), data: r ? acc.data(r) : acc.openData(), limit}, {most: by.kind === "own" ? agreed : null, cap: r?.kind === "spend" && BigInt(r.terms.maxRefund) ? BigInt(r.terms.maxGasPrice) : null,
      say: (t, hash) => { if (hash) entry ??= remember(w.address, net, {...entryOf(r, acc, facts(net).fee?.now), hash}); say(t, hash); }});
    // The receipt says it itself, so a node that stumbles now does not matter.
    if (opening && !receipt.logs.filter(l => same(l.address, w.identity.home.at.PQ0X)).map(PQ0X.event).some(e => e?.name === "Activated" && same(e.account, acc.address))) throw new Stop("The transaction went through but the account is not open.");
    if (r?.kind === "spend" && !receipt.logs.filter(l => same(l.address, acc.address)).some(l => PQ0X.event(l)?.name === "Executed")) throw new Stop("The transaction went through but the account did nothing.");
  } catch (e) { if (!(e instanceof Unsure)) entry?.(failure(net, e, w.address)); throw e; }
  const cost = outcome(net, receipt, w.address), first = opening && !everActive(w) && known(net.id) && !net.test;
  entry({hash: receipt.transactionHash, ...cost});
  movesOf(net, w.address, receipt.logs ?? []).then(moves => entry({moves}), () => {});
  if (r?.kind === "spend" && r.terms.feeRate && r.calls.some(c => BigInt(c.value))) {                     // a change of the fee can have come in the meantime, and the receiver may not take it
    const block = Number(receipt.blockNumber), now = facts(net).fee?.now ?? null;
    feeThen(net, w.identity.home, block).then(async fee => {
      const [line] = shareLine(r, fee ?? now), seen = await shareSeen(net, w.address, r, block, cost.back, line);
      entry({coins: [...coinsOf(r, w.address), ...shareLine(r, fee ?? now, seen)]});
    });
  }
  compared(w.address, net.id, {...(opening ? {tx: receipt.transactionHash} : {}), ...(r?.kind === "open" ? {daily: low(r.genesis.daily)} : {}), ...(r?.kind === "reset" ? {backups: r.keys.backups.map(low), daily: low(r.keys.daily)} : {}), ...(r?.file ? {file: Number(r.file)} : {})});
  look(net);
  if (r) afterwards.get(r)?.();
  redraw();
  const now = walletAt(w.address), save = r?.kind === "reset" && numbersOf(now).length && !savedOn(now);
  const body = [success(`${doneWords(r)} on ${net.name}`), factsList([["Transaction", out(exploreTx(net, receipt.transactionHash), brief(receipt.transactionHash)) ?? mono(brief(receipt.transactionHash))], cost.paid !== undefined ? ["Network fee", feePaid(net, cost)] : ["Gas", amount(cost.gas, 0)]]),
    first ? quiet(`From now on two of your papers and the address bring the wallet back. Write “active on ${net.name}” on all three.`) : null, save ? note("warn", strong("Save a new backup file."), "The one from before does not have these keys.") : null];
  if (save) await s.done({body, main: "Download backup", run: () => downloadBackup(w.address), extra: [["Later", () => null, {class: "plain"}]]}); else await s.done({body});
  return {receipt};
}
/** What a receipt says about a transaction of an account, for the list of activity. Other contracts can log what they like, so only the account's own words count. */
function outcome(net, receipt, account) {
  const {gas, data, operator, all, part} = costOf(net, receipt), done = (receipt.logs ?? []).filter(l => same(l.address, account)).map(PQ0X.event).find(e => e?.name === "Executed");
  return {status: Number(receipt.status) === 1 ? "done" : "failed", gas: String(gas), ...(all === null ? {} : {paid: String(all)}), ...(data ? {data: String(data)} : {}), ...(operator ? {operator: String(operator)} : {}), ...(part ? {part} : {}), ...(receipt.from ? {payer: checksum(receipt.from)} : {}), block: Number(receipt.blockNumber),
    ...(done?.refund ? {back: String(done.refund), by: done.sender} : {})};
}
/** What to write down about a transaction that did not do its work. One that failed in a block has cost its gas all the same. */
const failure = (net, e, address) => ({...(e.receipt ? outcome(net, e.receipt, address) : {}), status: "failed", why: explain(e)});
/** What a transaction has cost, for the eye, out of what outcome() says. What a rollup has taken for data and for its operator is a part of it, and where a node leaves the first one out, that is said. */
const feePaid = (net, {paid, data, operator, part}) => [`${coins(paid)} ${net.coin}`, data ? h("small", {}, `${coins(data)} of it for data`) : null, operator ? h("small", {}, `${coins(operator)} of it for the operator`) : null,
  part ? h("small", {}, "without the fee for data, which the node does not name") : null];
const doneWords = r => !r || r.kind === "open" ? "Active" : {spend: "Sent", freeze: "Frozen", reset: "New keys are set"}[r.kind];

// --------------------------------------------------------------- what happened

/** Write something into the list of activity. Gives a function that changes the entry later. */
function remember(address, net, entry) {
  const at = `${net.id}:${keyOf(address)}`, id = hex(X.random(8));
  store.save(d => { const list = d.log[at] ??= []; list.unshift({id, time: Date.now(), ...entry, status: "waiting"}); list.length = Math.min(list.length, 500); });
  redraw();
  return more => { store.save(d => { Object.assign(d.log[at]?.find(x => x.id === id) ?? {}, more); }); redraw(); };        // an answer that comes after the wallet was removed finds nothing, and writes nothing
}
/** Transactions of earlier visits that nobody has seen in a block yet. */
async function recall(net, address) {
  const list = (store.data.log[`${net.id}:${keyOf(address)}`] ?? []).filter(x => x.status === "waiting" && x.hash && Date.now() - x.time > 20000).slice(0, 5);
  for (const x of list) {
    const receipt = await rpc(net, "eth_getTransactionReceipt", x.hash).catch(() => undefined), gone = receipt === null && Date.now() - x.time > 3600000 && await rpc(net, "eth_getTransactionByHash", x.hash).then(t => t === null, () => false);
    const now = receipt ? {...outcome(net, receipt, address), ...await movesOf(net, address, receipt.logs ?? []).then(moves => ({moves}), () => ({}))} : gone ? {status: "failed", why: "The network does not know this transaction any more."} : null;
    if (now) store.save(d => { Object.assign(d.log[`${net.id}:${keyOf(address)}`]?.find(y => y.id === x.id) ?? {}, now); });
  }
}
/** Does this call only fill a gas account of this wallet up? */
const refills = (c, address) => !bytes(c.data).length && Object.values(walletAt(address)?.data.gas ?? {}).some(t => same(t, c.target));
/** The coins that a payment sends. They leave no trace in the logs of a network, so they come from the request itself. */
const coinsOf = (r, address) => r.calls.filter(c => BigInt(c.value)).map(c => ({title: refills(c, address) ? "To the gas account" : "Sent", amount: String(c.value), to: checksum(c.target)}));
/** The transfers of tokens that a payment has signed: [token, receiver, amount]. With them the list can tell a payment from the service fee, also if both go to the same address. */
const sendsOf = r => r.calls.flatMap(c => { try { if (!/^0xa9059cbb/i.test(c.data)) return []; const [to, n] = decode(["address", "uint256"], bytes(c.data).slice(4)); return [[checksum(c.target), to, String(n)]]; } catch { return []; } });
/** What a service fee takes of the coins of a payment, as one more line. It is worked out, because coins leave no trace. Without the fee it is the highest share that was signed.
    `seen` says whether the share has arrived: true or false where the wallet's balance tells, null where nothing does (shareSeen). */
function shareLine(r, fee, seen = undefined) {
  const limit = Number(r.terms?.feeRate ?? 0), rate = fee ? Math.min(fee.rate, limit) : limit, of = p => r.calls.reduce((sum, c) => sum + shareOf(c.value, p), 0n), n = of(rate);
  return n ? [{title: "Service fee", amount: String(n), cap: String(of(limit)), to: fee?.to ?? "", source: fee ? "computed" : "limit", ...(seen === undefined ? {} : {delivered: seen})}] : [];
}
/** Whether the share of coins in `line` reached the one who gets the fee: true, false, or null where nothing can tell. Coins leave no log, and the contract goes on without a
    share that its receiver does not take. So the wallet's balance before and after the block has to say it: the wallet lost what its calls sent, the gas that it paid back
    and the share, or the same without the share. Anything else in that block, or a node that keeps no balances of that time, leaves it open. */
async function shareSeen(net, address, r, block, back, line) {
  if (!line || !block) return null;
  try {
    const at = n => rpc(net, "eth_getBalance", address, qty(n)), [before, after] = await Promise.all([at(block - 1), at(block)]);
    const lost = BigInt(before) - BigInt(after), out = r.calls.reduce((n, c) => n + BigInt(c.value), 0n) + BigInt(back ?? 0);
    return lost === out + BigInt(line.amount) ? true : lost === out ? false : null;
  } catch { return null; }
}
/** The service fee that was in force at a block, or null if no node can say that any more. */
const feeThen = (net, home, block) => home ? feeOf(net, home, block).then(f => f?.now ?? null, () => null) : Promise.resolve(null);
/** What a request does, for the list of activity. `fee` is the service fee of that moment. */
function entryOf(r, acc, fee = null, seen = undefined) {
  if (!r || r.kind === "open") return {kind: "open", title: "Activated"};
  if (r.kind === "freeze") return {kind: "freeze", title: "Frozen"};
  if (r.kind === "reset") return {kind: "reset", title: "New keys"};
  const first = r.calls[0], data = bytes(first.data), words = callWords(first, acc.net.coin), real = r.calls.filter((c, i) => !i || !refills(c, acc.address)), coins_ = [...coinsOf(r, acc.address), ...shareLine(r, fee, seen)], sends = sendsOf(r);
  const more = {sends, ...(coins_.length ? {coins: coins_} : {}), ...(BigInt(r.terms?.feePrice ?? 0) ? {flat: checksum(r.terms.feeToken)} : {})}, swap = swapOf(r);
  if (swap) {                                      // what goes out, and the least that was signed to come back. What came is in the logs, except coins, which leave no trace
    const said = (token, n) => { const k = knownToken(acc.net, acc.address, token); return {amount: String(n), decimals: k?.decimals ?? 0, unit: k?.symbol ?? `base units of ${brief(checksum(token))}`, ...(token ? {token: checksum(token)} : {})}; };
    return {kind: "swap", title: "Swap", ...said(swap.pay.token, swap.pay.n), to: swap.router, venue: swap.venue.name, get: said(swap.get.token, swap.get.min), ...more};
  }
  if (real.length > 1) return {kind: "batch", title: `${r.calls.length} actions`, lines: r.calls.map(c => callWords(c, acc.net.coin)[0]), ...more};
  if (!data.length) return {kind: "send", title: "Sent", amount: first.value, unit: acc.net.coin, to: first.target, ...more};
  if (hex(data.slice(0, 4)) === "a9059cbb" && Number.isInteger(first.decimals)) { const [to, n] = decode(["address", "uint256"], data.slice(4)); return {kind: "send", title: "Sent", amount: String(n), decimals: first.decimals, unit: assetAt(acc.net, acc.address, first.target)?.symbol ?? first.symbol ?? brief(first.target), token: first.target, to, ...more}; }
  return {kind: "call", title: words[0].split(" ")[0] === "Move" ? "NFT sent" : words[0].startsWith("Let") ? "Permission" : words[0].startsWith("Set the service fee") ? "Service fee set" : words[0].startsWith("Give the service fee") ? "Service fee passed on" : "Contract call", lines: [words[0]], to: first.target, ...more};
}

const TRANSFER = hx(keccak(utf8("Transfer(address,address,uint256)"))), SINGLE = hx(keccak(utf8("TransferSingle(address,address,address,uint256,uint256)"))), MANY = hx(keccak(utf8("TransferBatch(address,address,address,uint256[],uint256[])")));
const tokenNames = new Map();
/** What a token calls itself, and its decimals, for a list. */
async function nameOf(net, token) {
  const key = `${net.id}:${token}`.toLowerCase();
  if (!tokenNames.has(key)) {
    const or = other => e => { if (e instanceof NoAnswer) throw e; return other; };
    const [symbol, places] = await Promise.all([read(net, token, "string", "symbol()").catch(or(brief(checksum(token)))), read(net, token, "uint256", "decimals()").catch(or(null))]);
    tokenNames.set(key, [visible(symbol).slice(0, 20), places === null || places > 255n ? 0 : Number(places)]);
  }
  return tokenNames.get(key);
}
/** The tokens and NFTs that moved into an address or out of it, from the logs of a network. The transaction, the number of the log and the place in it make the `id` of each,
    so two equal ones stay two. One log can move many items of an ERC-1155 contract. */
async function movesOf(net, address, logs) {
  const out = [];
  for (const l of logs) {
    const [topic, ...where] = l.topics, items = topic === SINGLE || topic === MANY, nft = items || l.topics.length === 4;
    if (!(topic === TRANSFER && l.topics.length >= 3 || items && l.topics.length === 4)) continue;
    const [from, to] = where.slice(items ? 1 : 0).map(t => checksum(t.slice(26))), data = bytes(l.data);
    if (!same(from, address) && !same(to, address)) continue;
    let moved;
    try { moved = topic === MANY ? (([ids, many]) => ids.map((id, i) => [id, many[i]]))(decode(["uint256[]", "uint256[]"], data)) : items ? [decode(["uint256", "uint256"], data)] : nft ? [[X.number(bytes(l.topics[3])), 1n]] : [[null, ...decode(["uint256"], data)]]; } catch { continue; }
    const a = assetAt(net, address, l.address), [symbol, places] = a ? [a.symbol, a.decimals] : await nameOf(net, l.address).catch(() => [`base units of ${brief(checksum(l.address))}`, 0]), into = same(to, address);
    moved.forEach(([id, n], i) => out.push({id: [l.transactionHash, Number(l.logIndex), ...(topic === MANY ? [i] : [])].join(":"), hash: l.transactionHash, log: Number(l.logIndex), ...(topic === MANY ? {item: i} : {}), block: Number(l.blockNumber), status: "done",
      kind: into ? "in" : "out", title: into ? "Received" : "Sent", from, to, token: checksum(l.address), amount: String(n), decimals: nft ? 0 : places, unit: id === null ? symbol : `${symbol} #${id}`}));
  }
  return out;
}

// --------------------------------------------------------------------- files

const publicPart = data => { const {["daily keys"]: _, saved: __, gas: ___, signs: ____, kept: _____, find: ______, ...rest} = data; return rest; };
/** Where an asset is. That is all that a file says about it. */
const placeOf = ({kind, address, id}) => ({kind, address, ...(kind === "erc20" ? {} : {id})}), placeKey = a => `${a.kind}:${keyOf(a.address)}:${a.id ?? ""}`;
/** Where the assets of a wallet are, for its backup file: {network: [{kind, address, id}]}. What they are called and how many decimals they have is no matter of a file. When the wallet
    comes back, the network says it. */
function assetPlaces(w) {
  const places = {};
  for (const [k, list] of Object.entries(store.data.assets)) { const [c, who] = k.split(":"); if (who === keyOf(w.address) && list.length) places[c] = list.map(placeOf); }
  for (const [c, list] of Object.entries(w.data.find ?? {})) places[c] = [...(places[c] ?? []), ...list.map(placeOf)];          // from an earlier file, and not in the list yet
  return places;
}
/** A mark of everything that only a file can bring back into the list of assets. The tokens of the page's own list come back by themselves, so they do not count. */
function markOf(places) {
  const all = Object.entries(places).flatMap(([c, list]) => { const own = new Set(netOf(c) ? listedOn(netOf(c)).map(placeKey) : []); return list.map(placeKey).filter(k => !own.has(k)).map(k => `${c}:${k}`); });
  return all.length ? hex(X.sha256(utf8(all.sort().join())).slice(0, 8)) : "";
}
/** The assets that a file names, as [the same places, how many of its entries nobody can use]. There is no limit but the size of the file, and nothing gets lost without a word. */
function assetsIn(data) {
  const places = {}, given = data.assets ?? {};
  let bad = typeof given === "object" ? 0 : 1;
  for (const [c, list] of bad ? [] : Object.entries(given)) {
    if (!/^\d{1,15}$/.test(c) || !Array.isArray(list)) { bad++; continue; }
    const got = new Map();
    for (const x of list) {
      if (!["erc20", "erc721", "erc1155"].includes(x?.kind) || !isAddress(x.address) || x.kind !== "erc20" && !/^\d{1,78}$/.test(x.id)) { bad++; continue; }
      const place = placeOf({kind: x.kind, address: checksum(x.address), id: String(x.id)});
      got.set(placeKey(place), place);
    }
    if (got.size) places[c] = [...got.values()];
  }
  return [places, bad];
}
function downloadBackup(address, {publicOnly = false} = {}) {
  const w = walletAt(address);
  // The version is in the name too, because every contract has files of its own. Those of another one do not open here.
  saveFile(`PQ0X ${D.contract} ${w.name} ${publicOnly ? "public" : "backup"}.json`, toJSON(publicOnly ? publicPart(w.data) : {...publicPart(w.data), assets: assetPlaces(w), "daily keys": w.data["daily keys"] ?? {}}));
  if (!publicOnly) { noteSaved(address); redraw(); }
}
/** Take a saved file back, only to see that it is there and can bring this wallet back. */
async function checkFile(s, w) {
  const input = h("input", {type: "file", accept: ".json,application/json"});
  await s.step({body: [para("Choose the backup file that you have saved. The page looks whether it is whole and belongs to this wallet."), field("Backup file", input)], main: "Check the file", run: async () => {
    if (!input.files.length) throw new Stop("Choose a file.");
    const [{data}] = await readFiles(input.files), i = data.kind ? null : identityIn(data);
    if (i?.address !== w.address) throw new Stop("This is not a backup file of this wallet.");
    const inside_ = Object.values(data["daily keys"] ?? {}).map(b => b.tag);
    if (numbersOf(w).some(n => !inside_.includes(boxOf(w, n).tag))) throw new Stop("This file does not have the daily key of this wallet. Save a new backup file, and choose that one.");
    changeWallet(w.address, d => { d.kept = today(); });
  }, extra: [["Save a new one", () => { downloadBackup(w.address); return STAY; }]]});
  redraw();
}
async function readFiles(files) {
  const out = [];
  for (const f of files) {
    if (f.size > 2e7) throw new Stop(`${f.name} is too large.`);               // more than a browser keeps for a page, so more than a backup file can have
    let data = null;
    try { data = fromJSON(await f.text()); } catch { /* said below */ }
    if (!data || typeof data !== "object" || !data.pq0x) throw new Stop(`${f.name} is damaged, or it is not a PQ0X file.`);
    out.push({name: f.name, data});
  }
  return out;
}

/** What a wallet file says about each network, in the form that this page keeps. */
const liveIn = live => Object.fromEntries(Object.entries(live ?? {}).filter(([c]) => /^\d{1,15}$/.test(c)).map(([c, x]) => [c, {backups: x.backups.map(low), file: Number.isSafeInteger(x.file) && x.file > 0 ? x.file : 1,
  ...(x.open === true ? {open: true} : {}), ...(/^\d{4}-\d\d-\d\d$/.test(x.compared) ? {compared: x.compared} : {}), ...Object.fromEntries(["daily", "tx"].filter(k => /^0x[0-9a-f]{64}$/i.test(x[k])).map(k => [k, low(x[k])]))}]));
const isBox = b => b?.kind === "daily key" && b.pq0x === D.contract && Object.values(b).every(v => ["string", "object"].includes(typeof v)) && JSON.stringify(b).length < 1000;

/** Take a wallet file in. The address proves the creator, the list of networks and the keys from the first day, but not the keys that came later. `told` gathers what the files say about the assets of each wallet, by its
    address: how many `files`, the `places` that they name together, each with its network, how many entries are `bad`, and the `lists` of the files that have every key. */
async function takeWallet(s, {data, name}, told) {
  const i = identityIn(data), old = walletAt(i.address), boxes = data["daily keys"] ?? {}, changed = [];
  data.live = liveIn(data.live);
  for (const c of new Set([...Object.keys(data.live ?? {}), ...Object.keys(old?.data.live ?? {})])) {
    const fresh = data.live?.[c] ?? data, now = old?.data.live?.[c] ?? old?.data ?? data, from = old ? now.backups : data.backups;
    fresh.backups.forEach((b, n) => { if (!same(b, from[n])) changed.push([`${chainName(Number(c))}, backup key ${n + 1}`, [mono(brief(b)), quiet(`${old ? "on this device" : "on the first day"}: `, mono(brief(from[n])))]]); });
  }
  if (changed.length) await s.step({body: [note("warn", strong("This file names other backup keys."), "Go on only if you have replaced them yourself."), factsList(changed)], main: "I have replaced them myself", danger: true});
  if (typeof boxes !== "object" || !Object.entries(boxes).every(([n, b]) => /^\d{1,6}$/.test(n) && isBox(b))) throw new Stop(`${name} is damaged.`);
  const [places, bad] = assetsIn(data), mine_ = told.get(i.address) ?? {files: 0, places: new Map(), bad: 0, lists: new Set()};
  told.set(i.address, mine_); mine_.files++; mine_.bad += bad;
  for (const [c, list] of Object.entries(places)) for (const x of list) mine_.places.set(`${c}:${placeKey(x)}`, c);
  store.save(d => {
    const before = d.wallets[keyOf(i.address)], mine = before?.["daily keys"] ?? {}, all = {...mine};
    for (const [n, b] of Object.entries(boxes)) { if (Object.values(all).some(x => x.tag === b.tag)) continue; let at = n; while (all[at]) at = String(Number(at) + 1); all[at] = b; }
    const inFile = new Set(Object.values(boxes).map(b => b.tag)), whole = Object.keys(all).length && Object.values(all).every(b => inFile.has(b.tag));       // every daily key is in a file already
    for (const [c, x] of Object.entries(before?.live ?? {})) {                                // an old file does not make this device forget what has happened since
      const y = data.live[c] ??= x;
      if (x.tx) y.tx ??= x.tx;
      if (x.open) y.open = true;
      if (x.file > y.file && mine[x.file]) { y.file = x.file; if (x.daily) y.daily = x.daily; else delete y.daily; }
    }
    const now = {...before, pq0x: D.contract, name: before?.name ?? freeName(data.name ?? "Wallet"), creator: i.home.creator, address: i.address, backups: i.backups, chains: listed(i), live: data.live, "daily keys": all, kept: today()}, find = {...before?.find};
    for (const [c, list] of Object.entries(places)) {                                         // the network has to say what they are. The next look at it asks
      const have = new Set([...(d.assets[`${c}:${keyOf(i.address)}`] ?? []), ...(find[c] ?? [])].map(placeKey)), more = list.filter(x => !have.has(placeKey(x)));
      if (more.length) find[c] = [...(find[c] ?? []), ...more];
    }
    if (Object.keys(find).length) now.find = find;
    if (whole) {
      const has = contents({data: now}), list = markOf(places);
      if (before?.saved?.has !== has) mine_.lists.clear();                                    // the files before this one lack a key
      now.saved = {day: today(), has, list}; mine_.lists.add(list);
    }
    d.wallets[keyOf(i.address)] = now;
  });
  return walletAt(i.address);
}
/** Forget everything that this page has written down about an address, on every network: its assets and what happened. A wallet's own entry holds its keys and names, and goes apart from this. */
function forget(address) {
  const k = keyOf(address);
  store.save(d => { for (const part of [d.assets, d.log, d.gone ?? {}]) for (const at of Object.keys(part)) if (at.endsWith(`:${k}`)) delete part[at]; });
  for (const at of [...seen.keys()]) if (at.endsWith(`:${k}`)) seen.delete(at);
}
function openWallet(address) {
  if (state.wallet && !same(state.wallet, address)) vault.lock();
  state.wallet = address; state.watch = null; state.batch = [];
  store.save(d => { d.current = {net: state.net, wallet: address, watch: null}; });
  go("wallet");
  look();
}
function lockWallet() { vault.lock(); redraw(); toast("Locked"); }

