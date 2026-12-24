// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Home: the card, the next step, assets and activity. Also sending, receiving and signing, and the page for somebody without a wallet.

// ------------------------------------------------------------------- assets

const assetKey = (net, address) => `${net.id}:${keyOf(address)}`;
const assetsOf = (net, address) => address ? store.data.assets[assetKey(net, address)] ?? [] : [];
const assetAt = (net, address, token) => assetsOf(net, address).find(a => a.kind === "erc20" && same(a.address, token)) ?? null;
const isNft = a => a.kind === "erc721" || a.kind === "erc1155";
const idOf = a => a.address + (a.id ?? "");
const titleOf = a => isNft(a) ? `${a.name} #${a.id}` : a.symbol;
/** Anybody can copy a name. So where somebody looks at a list or chooses out of it, those that look the same also say which contract they are. */
const twinsIn = list => { const n = new Map(), name = a => plainName(titleOf(a)); for (const a of list) n.set(name(a), (n.get(name(a)) ?? 0) + 1); return a => n.get(name(a)) > 1; };
const labelsOf = list => { const two = twinsIn(list); return list.map(a => two(a) ? `${titleOf(a)}, ${brief(a.address)}` : titleOf(a)); };
const holder = () => me()?.address ?? state.watch;

/** The balances of everything in the list, and of what belongs into it. */
async function lookAssets(net = here(), address = holder()) {
  if (!address) return;
  await Promise.all([askHeld(net, address, assetsOf(net, address)), findAssets(net, address).catch(noteDown)]);
  redraw();
}
/** What somebody has of each of these: a number, or null where no answer came. Many questions go as one, where the network has the known Multicall3. */
async function heldMany(net, address, list) {
  const ask = a => [a.address, a.kind === "erc721" ? callData("ownerOf(uint256)", a.id) : a.kind === "erc1155" ? callData("balanceOf(address,uint256)", address, a.id) : callData("balanceOf(address)", address)], parts = [];
  const said = (a, data) => { try { const [x] = decode([a.kind === "erc721" ? "address" : "uint256"], data); return a.kind !== "erc721" ? x : same(x, address) ? 1n : 0n; } catch { return null; } };
  for (let i = 0; i < list.length; i += 60) parts.push(list.slice(i, i + 60));
  return (await Promise.all(parts.map(async part => {
    try { return (await reads(net, part.map(ask), 60)).map((data, i) => data && said(part[i], data)); } catch (e) {
      refused(e);
      return Promise.all(part.map(a => e instanceof NoAnswer ? null : heldNow(net, address, a).catch(() => null)));                 // too much for this node at once, so one by one
    }
  }))).flat();
}
async function askHeld(net, address, list) {
  const held = factsOf(net, address).assets ??= {}, got = await heldMany(net, address, list);
  list.forEach((a, i) => { held[idOf(a)] = got[i]; });
}
/** The tokens of the page's own list on a network. */
const listedOn = net => [...(swapsOf(net.id)?.tokens ?? []), ...(net.wl1 ? [["wL1", net.wl1, 18]] : [])].map(([symbol, token, decimals]) => ({kind: "erc20", address: checksum(token), name: symbol, symbol, decimals}));
/** The entries of a backup file that are not in the list of assets yet. */
const openAssets = (net, address) => walletAt(address)?.data.find?.[net.id] ?? [];
/** Assets that nobody has to add by hand: those that the backup file of the wallet has listed, and the tokens of the page's own list that are in the wallet. That list has the address of
    each token, so nobody gets a token with a familiar name into it by sending one. What a person has removed stays away. Two looks at once are one. */
function findAssets(net, address) {
  const f = factsOf(net, address);
  return f.seeking ??= seekAssets(net, address, f).finally(() => { f.seeking = null; });
}
async function seekAssets(net, address, f) {
  const key = assetKey(net, address), wanted = openAssets(net, address).filter(x => !x.no), listed_ = listedOn(net);
  if (offlineNow() || !wanted.length && Date.now() - (f.sought ?? 0) < 60000) return;
  f.sought = Date.now();
  /** Put these into the list and ask how many there are. `from` are the entries of the file that this settles. The network knows nothing about the `odd` ones, and they stay, with a mark. */
  const settle = async (good, from = [], odd = []) => {
    const done = new Set(from.map(placeKey)), marked = new Set(odd.map(placeKey));
    store.save(d => {
      const w = d.wallets[keyOf(address)], list = d.assets[key] ?? [], there = new Set(list.map(placeKey));
      if (!w && !same(state.watch, address)) return;                                         // it was removed meanwhile
      for (const a of good) if (!there.has(placeKey(a))) { there.add(placeKey(a)); list.push(a); }
      if (list.length) d.assets[key] = list;
      if (!w?.find?.[net.id]) return;
      w.find[net.id] = w.find[net.id].filter(x => !done.has(placeKey(x))).map(x => marked.has(placeKey(x)) ? {...x, no: true} : x);
      if (!w.find[net.id].length) delete w.find[net.id];
    });
    redraw();
    await askHeld(net, address, good);
    redraw();
  };
  const by = new Map(), parts = [];                                                          // one look at a collection, however many of its NFTs are there
  for (const x of wanted) { if (!by.has(x.address)) by.set(x.address, []); by.get(x.address).push(x); }
  for (let list = [...by]; list.length; list = list.slice(10)) parts.push(list.slice(0, 10));
  const next = async () => {
    while (parts.length) {
      const part = parts.shift(), told = await aboutMany(net, part.map(([a]) => a), listed_), good = [], from = [], odd = [];
      part.forEach(([, list], i) => { if (told[i] !== null) for (const x of list) if (told[i]?.kind === x.kind) { good.push({...told[i], ...(x.id === undefined ? {} : {id: x.id})}); from.push(x); } else odd.push(x); });
      if (good.length || odd.length) await settle(good, from, odd); else parts.length = 0;   // no answer at all. The next look goes on here
    }
  };
  await Promise.all([next(), next(), next()]);
  const order = new Map(wanted.map((x, i) => [placeKey(x), i])), at = a => order.get(placeKey(a)) ?? -1;
  if (order.size) store.save(d => { d.assets[key]?.sort((a, b) => at(a) - at(b)); });        // as in the file, whichever answer came first
  const there = new Set([...assetsOf(net, address).map(placeKey), ...openAssets(net, address).map(placeKey)]), gone = store.data.gone?.[key] ?? [], rest = listed_.filter(a => !there.has(placeKey(a)) && !gone.includes(keyOf(idOf(a))));
  const has = await heldMany(net, address, rest), fresh = rest.filter((_, i) => has[i]);
  if (fresh.length) await settle((await aboutMany(net, fresh.map(a => a.address), listed_)).filter(Boolean));
}
const heldNow = (net, address, a) => !a ? balanceOf(net, address) : a.kind === "erc721" ? read(net, a.address, "address", "ownerOf(uint256)", a.id).then(o => same(o, address) ? 1n : 0n)
  : a.kind === "erc1155" ? read(net, a.address, "uint256", "balanceOf(address,uint256)", address, a.id) : read(net, a.address, "uint256", "balanceOf(address)", address);
const heldOf = (net, address, a) => a ? factsOf(net, address).assets?.[idOf(a)] : factsOf(net, address).balance ?? undefined;
/** What somebody has of something, for a list or in full. */
function muchOf(net, a, n, full = false) {
  if (n === undefined) return "…";
  if (n === null) return "No answer";
  if (a?.kind === "erc721") return n ? "Owned" : "Not owned";
  if (a?.kind === "erc1155") return amount(n, 0);
  return full ? `${amount(n, a?.decimals ?? 18)} ${a?.symbol ?? net.coin}` : short(n, a?.decimals ?? 18);
}
const pictureOf = (net, a) => !a ? coin(net) : net.wl1 && same(a.address, net.wl1) ? coin(netOf(29)) : letter(a.symbol === "NFT" ? "#" : a.symbol);
const assetRow = (net, address, a, two) => ({picture: pictureOf(net, a), label: a ? titleOf(a) : net.coin, small: a ? `${isNft(a) ? a.kind === "erc721" ? "NFT" : "ERC-1155" : a.name}${two(a) ? `, ${brief(a.address)}` : ""}` : net.name, value: muchOf(net, a, heldOf(net, address, a)), run: () => assetSheet(net, address, a)});

/** A token or a collection of NFTs, made of what a contract has answered about itself: whether it is one of the two kinds of NFT, its name, its symbol and its decimals. null if that is neither. */
function assetOf(address, [single, many, name, symbol, decimals]) {
  if (single || many) return {kind: single ? "erc721" : "erc1155", address, name: name || "Collection", symbol: "NFT"};
  return decimals === null || decimals > 255n ? null : {kind: "erc20", address, name: name || "Token", symbol: symbol?.slice(0, 16) || brief(address), decimals: Number(decimals)};
}
const shown40 = x => typeof x === "string" ? visible(x).slice(0, 40) : x;
/** What a contract says about itself: a token, or a collection of NFTs. */
async function aboutContract(net, address) {
  const ask = (type, question, ...v) => read(net, address, type, question, ...v).then(shown40, e => { if (e instanceof NoAnswer) throw e; return null; });
  if (!(await codeAt(net, address)).length) throw new Stop(`There is no contract at this address on ${net.name}.`);
  const kinds = await Promise.all(["80ac58cd", "d9b67a26"].map(id => ask("bool", "supportsInterface(bytes4)", bytes(id))));
  const a = assetOf(address, [...kinds, ...await Promise.all([ask("string", "name()"), ...(kinds.some(Boolean) ? [] : [ask("string", "symbol()"), ask("uint256", "decimals()")])])]);
  if (!a) throw new Stop("This is not a usual token. It does not say how many decimals it has.");
  return a;
}
/** The same for many contracts at once: false for one that is neither, and null where no answer came. The page knows the symbol and the decimals of the tokens on its own list, `listed_`. */
async function aboutMany(net, list, listed_) {
  const asks = [["bool", "supportsInterface(bytes4)", bytes("80ac58cd")], ["bool", "supportsInterface(bytes4)", bytes("d9b67a26")], ["string", "name()"], ["string", "symbol()"], ["uint256", "decimals()"]], n = asks.length;
  const said = (type, data) => { try { return data ? shown40(decode([type], data)[0]) : null; } catch { return null; } };
  let got = null;
  try { got = await reads(net, list.flatMap(a => asks.map(([, ...q]) => [a, callData(...q)])), 50); } catch (e) { refused(e); if (e instanceof NoAnswer) return list.map(() => null); }
  return Promise.all(list.map(async (a, i) => {
    const told = asks.map(([type], k) => said(type, got?.[n * i + k])), known_ = listed_.find(y => same(y.address, a));
    if (known_) return {...known_, name: told[2] || known_.name};
    return assetOf(a, told) ?? await aboutContract(net, a).catch(e => { refused(e); return e instanceof Stop ? false : null; });
  }));
}
/** What the backup file has named and what is not in the list, with what somebody can do about it. */
function openLines(net, address) {
  const all = openAssets(net, address), odd = all.filter(x => x.no), left = all.length - odd.length;
  return [left ? quiet(factsOf(net, address).seeking ? `Looking up ${amount(left, 0)} more from your backup…` : [`${amount(left, 0)} more from your backup ${left > 1 ? "are" : "is"} not looked up yet. `, offlineNow() ? null : textLink("Look now", () => { lookAssets(net, address); redraw(); })]) : null,
    odd.length ? quiet(`${net.name} does not know ${amount(odd.length, 0)} ${odd.length > 1 ? "entries" : "entry"} of your backup. `, textLink(odd.length > 1 ? "Look at them" : "Look at it", () => oddAssets(net, address))) : null];
}
/** Entries of a backup file that are no token and no NFT of their kind on this network. They stay in every new backup file until somebody takes them out. */
const oddAssets = (net, address) => sheetFlow("Not known here", async s => {
  const list = openAssets(net, address).filter(x => x.no), kinds = {erc20: "Token", erc721: "NFT", erc1155: "ERC-1155"}, change = how => changeWallet(address, d => { const left = (d.find?.[net.id] ?? []).flatMap(how); if (left.length) d.find[net.id] = left; else if (d.find) delete d.find[net.id]; });
  await s.step({body: [para(`Your backup file names ${list.length > 1 ? "these" : "this"}, but on ${net.name} there is no contract at the address, or it is something else. The node may also have given a wrong answer.`), factsList(list.slice(0, 50).map(x => [`${kinds[x.kind]}${x.id === undefined ? "" : ` #${x.id}`}`, twoLines(x.address)])), list.length > 50 ? quiet(`The first 50 of ${amount(list.length, 0)}.`) : null],
    main: "Look again", run: () => { change(x => [placeOf(x)]); }, extra: [[list.length > 1 ? "Forget them" : "Forget it", () => { change(x => x.no ? [] : [x]); }, {class: "danger"}]]});
  s.close();
  lookAssets(net, address);
  redraw();
});

/** Put a token or an NFT into the list. With `given`, the address of a contract, only the question is left whether it is the right one. */
const addAsset = (given = null) => sheetFlow("Add an asset", async s => {
  const net = here(), owner = holder();
  if (!owner) throw new Stop("Create a wallet first, or watch an address.");
  if (given) s.busy("Looking");
  const f = addressField("Contract", {hint: "A token or an NFT collection.", end: net.wl1 ? textLink("wL1", () => { f.input.value = net.wl1; f.input.dispatchEvent(new Event("input")); }) : null}), id = textInput({inputmode: "numeric", placeholder: "42"});
  const a = given ? await aboutContract(net, given) : await s.step({body: [quiet(net.name), f], run: async () => aboutContract(net, f.read())});
  await s.step({body: [factsList([["Name", a.name], !isNft(a) && ["Symbol", a.symbol], !isNft(a) && ["Decimals", String(a.decimals)], ["Contract", twoLines(a.address)]]), isNft(a) ? field("Number of the NFT", id) : null, quiet("Anybody can copy a name. Compare the contract with a source that you trust.")], main: "Add", run: () => {
    if (isNft(a)) { a.id = id.value.trim().replace(/^0+(?=\d)/, ""); if (!/^\d{1,78}$/.test(a.id)) throw new Stop("Enter the number of the NFT."); }
    if (assetsOf(net, owner).some(x => idOf(x) === idOf(a))) throw new Stop("This is in your list already.");
    store.save(d => { const k = assetKey(net, owner); (d.assets[k] ??= []).push(a); if (d.gone?.[k]) d.gone[k] = d.gone[k].filter(x => x !== keyOf(idOf(a))); });
  }});
  s.close();
  if (!given) state.pane = "assets";
  lookAssets(net, owner);
  redraw();
});

const assetSheet = (net, address, a) => sheetFlow(a ? titleOf(a) : net.coin, async s => {
  const w = me(), mine = w && same(w.address, address), n = heldOf(net, address, a), web = a ? exploreAddress(net, a.address) : exploreAddress(net, address);
  const what = await s.menu([mine && {icon: "out", label: "Send", value: "send"}, {icon: "into", label: "Receive", value: "ask"}, mine && swapsOf(net.id) && (!a || a.kind === "erc20" && a.decimals > 0) && {icon: "swap", label: "Swap", value: "swap"}, mine && a && {icon: "key", label: "Permissions", small: "Who else may take it", value: "allow"}, web && {icon: "network", label: "Explorer", value: "web"}, a && {icon: "close", label: "Remove from the list", small: "It stays in your wallet", value: "gone"}],
    {head: [h("div", {class: "worth"}, muchOf(net, a, n, true)), factsList([["Network", net.name], a && ["Name", a.name], a && ["Contract", twoLines(a.address)]])]});
  if (what === "allow") return permissions(s, w, net, a);
  s.close();
  if (what === "send") sendSheet({asset: a ? idOf(a) : "coin"});
  if (what === "ask") receiveSheet(a?.kind === "erc20" ? a : null);
  if (what === "swap") swapSheet({from: a});
  if (what === "web") open(web, "_blank", "noopener,noreferrer");
  if (what === "gone") { store.save(d => { const k = assetKey(net, address); d.assets[k] = (d.assets[k] ?? []).filter(x => idOf(x) !== idOf(a)); (d.gone ??= {})[k] = [...new Set([...(d.gone[k] ?? []), keyOf(idOf(a))])]; }); redraw(); }
  return undefined;
});

/** Look up what somebody else may take, and change it. */
async function permissions(s, w, net, a) {
  const nft = isNft(a), who = addressField(nft ? "Operator" : "Spender", {hint: nft ? "It may move every item of the collection." : "It may take up to the limit without asking you again."}), acc = accountOn(w, net);
  const one = a.kind === "erc721" ? await read(net, a.address, "address", "getApproved(uint256)", a.id).catch(e => { if (e instanceof NoAnswer) throw e; return ZERO; }) : ZERO, pay = (form, data) => s.prepare(form, d => payment(s, w, acc, [call(a.address, 0n, data ?? d)])).then(r => carryOut(s, walletAt(w.address), acc, r));
  const found = await s.step({body: [one !== ZERO ? note("warn", strong("Somebody may take this NFT:"), twoLines(one)) : null, who, quiet(`This looks one address up. Others can have a permission too, and ${nft ? "the collection" : "the token"} has no list of them. The network's explorer shows the permissions that you gave.`)], main: "Look up",
    extra: [one !== ZERO && ["Take that permission back", () => ({one})]], run: async () => {
    const address = who.read();
    return {address, now: nft ? await read(net, a.address, "bool", "isApprovedForAll(address,address)", w.address, address) : await read(net, a.address, "uint256", "allowance(address,address)", w.address, address)};
  }});
  const which = ["Contract", twoLines(a.address)];
  if (found.one) return pay({body: factsList([["NFT", titleOf(a)], which, ["May take it now", twoLines(found.one)]]), main: "Take it back"}, callData("approve(address,uint256)", ZERO, a.id));
  const some = nft ? found.now : found.now > 0n, much = textInput({inputmode: "decimal", placeholder: "0"});
  const give = {label: nft ? "Allow it" : "Set this limit", run: async () => {
    if (nft) return callData("setApprovalForAll(address,bool)", found.address, true);
    const n = units(much.value, a.decimals), held = await heldNow(net, w.address, a);
    if (n > held) throw new Stop(`A limit can be what the wallet holds at most, now ${short(held, a.decimals)} ${a.symbol}. PQ0X allows no more.`);
    return callData("approve(address,uint256)", found.address, n);
  }};
  const stop = {label: "Allow nothing", run: () => nft ? callData("setApprovalForAll(address,bool)", found.address, false) : callData("approve(address,uint256)", found.address, 0n)}, [first, second] = some ? [stop, give] : [give];
  return pay({body: [factsList([[nft ? "Collection" : "Token", a[nft ? "name" : "symbol"]], which, [nft ? "Operator" : "Spender", twoLines(found.address)], ["May take now", !found.now ? "Nothing" : nft ? "Every item" : found.now >= 1n << 255n ? "Everything" : `${amount(found.now, a.decimals)} ${a.symbol}`]]), nft ? null : field("New limit", much, {hint: `In ${a.symbol}, at most what the wallet holds now. What the app does not take stays allowed, also for tokens that arrive later.`})], main: first.label, run: first.run, extra: second && !(nft && some) ? [[second.label, second.run]] : []});
}

// ------------------------------------------------------------------ paying

/** A payment out of some calls, tried out on the network and ready to review. The wallet pays the gas back if it has enough coins for that, and fills its
    gas account up when that runs low. `other` is an address that sends the payment instead. */
async function payment(s, w, acc, calls, {other = null, repay = null, fee = "auto"} = {}) {
  let price = fee === "price" || fee === "auto" && await priceIsCheaper(acc, calls, facts(acc.net).status?.guarded ?? w.identity.chains[acc.net.id]?.guarded);
  if (price && !await acc.shares(calls)) price = false;                    // a price would be paid for nothing, because the fee takes no share of this
  for (const net = acc.net, title = s.head.textContent; ;) {
    const by = other ? null : await needPayer(s, w, net), own = by?.kind === "own", back = other ? true : repay ?? own, all = {submitter: other ?? by.address, repay: true, price};
    s.busy("Checking");
    const [have, tank, left] = await Promise.all([balanceOf(net, acc.address), own ? tankOf(net, w) : null, own ? balanceOf(net, by.address) : null]);
    /** The coins that a payment takes from the wallet at most, and from the gas account. */
    const takes = r => r.calls.reduce((n, c) => n + BigInt(c.value) + shareOf(c.value, r.terms.feeRate), 0n) + BigInt(r.terms.maxRefund), needs = async r => own ? (await priceFor(acc, r, by)).need : 0n;
    let r = null;
    if (back && own && left < tank.low && calls.reduce((n, c) => n + BigInt(c.value), 0n) + tank.full - left < have) {
      r = await acc.payment([...calls, call(by.address, tank.full - left)], all);
      if (takes(r) > have || await needs(r) > left) r = null;
    }
    if (!r && back) { r = await acc.payment(calls, all); if (!other && takes(r) > have) r = null; }
    r ??= await acc.payment(calls, {price});
    await acc.enough(r);
    const most = await needs(r);
    if (!own || left >= most) return r;
    await fillGas(s, net, w, by, most);
    s.title(title);
  }
}
/** The same from start to end inside a sheet. `after` runs once the payment was sent or saved. */
async function payWith(s, w, acc, calls, {after = null, ...options} = {}) {
  const r = await payment(s, w, acc, calls, options);
  if (after) afterwards.set(r, after);
  return carryOut(s, walletAt(w.address), acc, r, {saveOnly: options.other ?? null});
}
/** A form on a page hands its calls to this: make a payment of them now, or keep them for a batch. */
const act = (title, make, {batch = false, after = null} = {}) => flow(async () => {
  const w = me(), net = here();
  if (!w) throw new Stop("Create or open a wallet first.");
  const acc = accountOn(w, net), calls = await make(w, net, acc);
  if (batch) return addToBatch(calls);
  return sheetFlow(title, s => payWith(s, w, acc, calls, {after}));
});
/** Is the price of the service fee certainly cheaper than its share of these calls? Only when all that the share would take is of the price's own token, so that the
    two can be compared without asking anybody what a coin or a token is worth. Otherwise the share is taken, unless somebody chooses the price. */
async function priceIsCheaper(acc, calls, guarded) {
  const fee = await acc.quote(guarded);
  if (!fee.price || !fee.rate || calls.some(c => BigInt(c.value))) return false;
  let share = 0n;
  for (const c of calls) {                                                  // call by call, rounded down like the contract does it
    const [[token, n] = []] = transfers([c]);
    if (token === undefined || !await acc.places(token)) continue;          // the fee takes nothing of it
    if (!same(token, fee.token)) return false;
    share += shareOf(n, fee.rate);
  }
  return share > fee.price;
}
/** Keep calls for a batch. `how` is how they were meant to be paid for: {fee, repay, other}. What nobody has chosen is left out. */
function addToBatch(calls, how = {}) { state.batch.push(...calls.map(c => ({call: c, ...how}))); redraw(); toast(`${state.batch.length} in the batch`); }

/** How a payment is paid for: the service fee as the lower maximum of share and price, or as one of them, who bears the gas, and who sends it. `actions` are those of a batch,
    each with what was chosen for it. Where they agree, that is set. Where they do not, nothing is set, and a person has to choose for all of them. */
function payOptions(net, w, actions = []) {
  const f = facts(net), guarded = f.status?.guarded ?? w.identity.chains[net.id]?.guarded, clock = clockOf(net), until = clock + 3600 * (guarded ? 24 : 1), offer = feeUntil(f.fee, until), {rate} = offer, percent = `${amount(rate, 2)}%`;
  const change = f.fee?.now && f.fee.start > clock && f.fee.start <= until ? f.fee : null, from = change ? timeOf(change.start * 1000) : "", now_ = Math.min(f.fee?.now?.rate ?? rate, rate);
  const was = key => [...new Set(actions.map(x => x[key]).filter(x => x !== undefined))], split = ["fee", "repay", "other"].some(k => was(k).length > 1 && (k !== "fee" || offer.price && rate));
  /** One setting. `picks` are its values with their words, [value, title, small], for the case that the actions differ. */
  const one = (key, title_, picks, simple) => {
    const all = was(key);
    if (all.length < 2) return simple(all[0]);
    const el = h("fieldset", {class: "stack tight"}, h("legend", {}, title_), picks.map(([v, title, small]) => pick(key, String(v), title, small)));
    return {el, read: () => { const p = picks.find(([v]) => String(v) === picked(el, key)); if (!p) throw new Stop("Choose the settings for the whole batch first."); return p[0]; }};
  };
  const box = (label, small, checked) => { const t = tick(label, small, {checked}); return {el: t, read: () => t.input.checked}; };
  const choice = (key, title_, picks, value) => {
    const el = h("fieldset", {class: "stack tight"}, h("legend", {}, title_), picks.map(([v, title, small]) => pick(key, v, title, small, {checked: v === value})));
    return {el, read: () => picks.find(([v]) => v === picked(el, key))?.[0]};
  };
  // The lower maximum compares the most that each can take before the payment ends: with a higher share announced, that is the higher one, even if the share would be less now.
  const shareWords = change && now_ < rate ? `${amount(now_, 2)}% now, ${percent} from ${from}` : `${percent} of what is sent`;
  // The price comes out of this wallet, on this network. How much of its token is there, the network says a moment later.
  const purse = h("span", {}), ways = offer.price && rate ? [["auto", "The lower maximum", `The share. Where you send ${offer.unit?.symbol ?? "the token of the price"} alone, ${priceText(offer)} if that is less`], ["share", "As a share", shareWords], ["price", "As the price", [`${priceText(offer)} for all of it, out of this wallet.`, purse]]] : [];
  if (ways.length && !offlineNow()) heldMany(net, w.address, [{kind: "erc20", address: offer.token}]).then(([n]) => { if (n !== null) purse.textContent = ` It has ${offer.unit ? `${short(n, offer.unit.decimals)} ${offer.unit.symbol}` : priceText({...offer, price: n})} on ${net.name}.`; }).catch(noteDown);
  const gone = !offer.price && f.fee?.now?.price && change ? quiet(`The service fee cannot be paid as the price here: it changes ${from}, before this payment would end. A share is taken.`) : null;
  const fee = ways.length ? one("fee", "Service fee", ways, v => choice("fee", "Service fee", ways, v ?? "auto")) : {el: gone, read: () => undefined};
  const gas = one("repay", "Gas", [[true, "Repay it from this wallet", "The account that sends this gets the gas back"], [false, "Do not repay it", "The account that sends this bears the cost"]], v => box("Repay the gas from this wallet", null, v ?? !outside));
  const sender = one("other", "Who sends it", was("other").map(a => a ? [a, `${brief(a)} sends it`, "You get a file that only this address can use"] : [a, "I send it", "From this device"]), v => { const a = addressField("Somebody else sends it", {value: v ?? "", hint: "You get a file that only this address can use. It gets the gas back."}); return {el: a, read: () => a.input.value.trim() ? a.read() : ""}; });
  return {fee: fee.el, gas: gas.el, sender: sender.el, named: Boolean(was("other").some(Boolean)), split, lost: was("fee").includes("price") && !ways.length, way: () => fee.read() ?? "auto", how: () => ({fee: fee.read(), repay: gas.read(), other: sender.read()})};
}
/** Whether the next payment will fill the gas account up, as far as the last look can tell. That is a transfer of coins too, so the fee takes its share of it.
    How much it is depends on the gas price of the moment, so a form can only say that it comes on top. The review has the numbers. */
function refillSoon(net, w, options) {
  const f = facts(net), own = w ? ownGas(w, net) : null;
  try { if (options?.how().repay === false || options?.how().other) return false; } catch { /* an address that is not finished yet */ }
  return Boolean(own?.address && !outside && f.status && f.gas !== undefined && f.one && f.gas < f.one * 3n / 2n);
}
/** The service fee of a payment of n of an asset, in a few words, as the network says it now and as the review will take it: a share of what is sent, or the
    price where that is chosen, or where it is cheaper and paid in its own token. null before the network has answered. */
function feeSentence(net, a, n, way = "auto", guarded = false, options = null) {
  const f = facts(net).fee;
  if (!f) return null;
  const offer = feeUntil(f, clockOf(net) + 3600 * (guarded ? 24 : 1)), taxed = !a || a.kind === "erc20" && a.decimals > 0, own = Boolean(offer.price && a && same(a.address, offer.token));
  if (!offer.rate && !offer.price) return net.id === 29 ? "None on GenesisL1" : "None";
  const share = taxed ? shareOf(n, offer.rate) : 0n;
  if (offer.price && (way === "price" || way === "auto" && own && offer.rate && share > offer.price)) return priceText(offer);
  const percent = `${amount(offer.rate, 2)}%`, more = options && refillSoon(net, me(), options) ? `${percent} of what goes to the gas account` : null;
  if (!taxed) return more ?? "None on this";
  return `${short(share, a ? a.decimals : 18)} ${a ? a.symbol : net.coin} (${percent})${more ? `, and ${more}` : ""}`;
}
/** The same for `payment`, which takes null for "nobody else". */
const termsFrom = how => ({fee: how.fee ?? "auto", repay: how.repay, other: how.other || null});

const batchSheet = () => sheetFlow("Batch", async s => {
  const w = me(), net = here(), acc = accountOn(w, net), list = h("div", {}), below = h("div", {class: "stack"});
  if (stale(facts(net), 60000)) { s.busy(`Looking at ${net.name}`); await look(net); }        // the settings depend on the service fee
  let options = null, how = null;
  const draw = () => {
    if (!state.batch.length) return s.close();
    options = payOptions(net, w, state.batch);
    const said = c => { const x = glance({chain: net.id, account: w.address}, c); return x ? [h("b", {}, x.big), h("small", {}, `to ${brief(x.to)}`), x.contract ? h("small", {}, `contract ${brief(x.contract)}`) : null] : h("small", {class: "ink"}, callWords(c, net.coin)[0]); };
    put(list, h("ul", {class: "rows"}, state.batch.map((x, i) => h("li", {}, h("div", {}, h("span", {class: "pic"}, String(i + 1)), h("span", {class: "what"}, said(x.call)), round("close", `Remove action ${i + 1}`, () => { state.batch.splice(i, 1); redraw(); draw(); }))))));
    put(below, options.split ? note("warn", strong("You added these with different settings."), "Choose what counts for all of them.") : null, options.lost ? note("warn", "The service fee cannot be paid as a price any more. A share is taken instead.") : null,
      options.fee, options.gas, options.named ? options.sender : fold("More options", options.sender));
    return undefined;
  };
  draw();
  const r = await s.prepare({body: [quiet("One signature. All of them succeed, or nothing happens."), list, below], run: () => { how = termsFrom(options.how()); return state.batch.map(x => x.call); }, extra: [["Clear", () => null]]}, calls => calls && payment(s, w, acc, calls, how));
  if (r) {
    afterwards.set(r, () => { state.batch = []; redraw(); });
    return carryOut(s, walletAt(w.address), acc, r, {saveOnly: how.other});
  }
  state.batch = [];
  redraw();
  return s.close();
});

/** Another wallet or address on this device, for an address field. */
const pickOwn = to => sheetFlow("My addresses", async s => {
  const list = [...allWallets().map(w => [w.name, w.address, !safe(walletAt(w.address))]), ...store.data.watch.map(x => [x.name, x.address])].filter(([, a]) => !same(a, state.wallet));
  if (!list.length) return s.done({body: para("There is no other address on this device yet.")});
  to.input.value = await s.menu(list.map(([n, a, early]) => ({picture: face(a), label: n, small: early ? "Activate it first" : mono(brief(a)), value: a, off: early})));
  to.input.dispatchEvent(new Event("input"));
  return s.close();
});

/** `want` can fill the form in: {asset, to, n}. With `request` it comes from a payment link, which is done with once this is sent. */
const sendSheet = (want = {}) => sheetFlow("Send", async s => {
  const w = me(), net = here(), acc = accountOn(w, net), list = assetsOf(net, w.address), options = payOptions(net, w);
  const names = labelsOf(list), kind = select([["coin", net.coin], ...list.map((a, i) => [idOf(a), names[i]])], want.asset ?? "coin", () => shape()), chosen = () => list.find(a => idOf(a) === kind.value) ?? null;
  kind.setAttribute("aria-label", "Asset");
  const much = textInput({inputmode: "decimal", placeholder: "0", id: "amount", autofocus: !want.to}), label = h("label", {for: "amount"}, "Amount"), have = h("small", {});
  /** What the service fee takes of this asset on top of n of it, as the review will take it: a share, or the price where it is paid in this asset. For the lower
      maximum this is the same choice that payment() makes, the price where the share of this one call would be more. Max, this form's check and the review agree. */
  const quote = async a => {
    const {rate, price, token} = await acc.quote(facts(net).status?.guarded ?? w.identity.chains[net.id]?.guarded), way = options.way();
    return {rate: !a || a.kind === "erc20" && a.decimals > 0 ? rate : 0, price, way, own: Boolean(price && a && same(a.address, token))};
  };
  const onTop = async (a, n) => {
    const {rate, price, way, own} = await quote(a), share = shareOf(n, rate);
    if (way === "price") return own ? price : 0n;
    return way === "auto" && own && rate && share > price ? price : share;
  };
  /** The coins that the wallet keeps for the gas when somebody else sends the payment. That sender is always paid back, so the most that it can get stays in the wallet.
      The wallet's own gas account goes without where the wallet has too little, as payment() does it. The most depends on the gas, so it is asked for each time. */
  const kept = async (a, have) => {
    let other = "";
    try { other = a ? "" : options.how().other; } catch { return 0n; }          // an address that is not finished yet is for the review to say
    if (!other || !have) return 0n;
    let target = other;
    try { target = to.read(); } catch { /* the address of the sender does for the gas of a plain payment */ }
    return BigInt((await acc.payment([call(target, have / 2n)], {submitter: other, repay: true})).terms.maxRefund);
  };
  /** The most that can be sent of what the wallet holds. For the lower maximum also with the price where it is paid in this asset, as the fee is never more than that. */
  const most = async (a, held) => {
    const keep = await kept(a, held), have = held > keep ? held - keep : 0n;
    const {rate, price, way, own} = await quote(a), byShare = mostOf(have, rate), byPrice = own && have > price ? have - price : 0n;
    if (way === "price") return own ? byPrice : have;
    return way === "auto" && own && rate && byPrice > byShare ? byPrice : byShare;
  };
  const max = textLink("Max", () => flow(async () => { const a = chosen(), n = await heldNow(net, w.address, a); much.value = amount(await most(a, n), a ? a.decimals ?? 0 : 18).replaceAll(",", ""); sayFee(); }));
  const to = addressField("To", {id: "to", value: want.to ?? "", end: h("span", {class: "row"}, textLink("My addresses", () => pickOwn(to)), textLink("Scan", () => { s.close(); scanSheet(); }))});
  const fee = h("small", {class: "fee"}), box = h("div", {class: "sendbox"}, h("div", {class: "spread"}, label, kind), much, h("div", {class: "spread"}, have, max), fee);
  /** What the service fee comes to, as one types. */
  const sayFee = () => {
    const a = chosen();
    let n = 0n, way = "auto";
    try { n = much.value.trim() ? units(much.value, a ? a.kind === "erc20" ? a.decimals : 0 : 18) : 0n; } catch { /* not a number yet */ }
    try { way = options.way(); } catch { /* the batch has to choose */ }
    const said = feeSentence(net, a, a?.kind === "erc721" ? 1n : n, way, facts(net).status?.guarded ?? w.identity.chains[net.id]?.guarded, options);
    fee.textContent = said === null ? "" : `Service fee: ${said}`;
  };
  much.addEventListener("input", sayFee);
  for (const x of [options.fee, options.gas, options.sender]) x?.addEventListener?.("change", sayFee);
  function shape() {
    sayFee();
    const a = chosen(), n = heldOf(net, w.address, a), single = a?.kind === "erc721";
    much.hidden = max.hidden = single;
    label.textContent = single ? "NFT" : a?.kind === "erc1155" ? "How many" : "Amount";
    have.textContent = n === undefined || n === null ? "" : single ? n ? "It is yours" : "It is not yours" : `You have ${short(n, a ? a.decimals ?? 0 : 18)} ${a ? isNft(a) ? "" : a.symbol : net.coin}`;
  }
  if (want.n) much.value = amount(want.n, chosen()?.decimals ?? 18).replaceAll(",", "");
  shape();
  async function calls() {
    const a = chosen(), target = to.read(), no = [ZERO, w.address, a?.address, ...Object.values(w.identity.home.at)];
    if (no.some(x => x && same(x, target))) throw new Stop("Whatever you send to that address is lost.");
    const n = a?.kind === "erc721" ? 1n : units(much.value, a ? a.kind === "erc20" ? a.decimals : 0 : 18), share = await onTop(a, n), real = a?.kind === "erc20" ? Number(await read(net, a.address, "uint256", "decimals()")) : null, has = await heldNow(net, w.address, a);
    if (a?.kind === "erc721" && !has) throw new Stop("This NFT is not in your wallet.");
    if (real !== null && real !== a.decimals) throw new Stop("This token says something else about its decimals now. Remove it from the list and add it again.");
    if (has < n + share) throw new Stop(`The wallet has ${short(has, a ? a.decimals ?? 0 : 18)} ${a ? isNft(a) ? "of them" : a.symbol : net.coin}${has < n ? "" : ", and the service fee comes on top"}.`);
    return [!a ? call(target, n) : a.kind === "erc20" ? tokenCall(a.address, target, n, a.decimals) : a.kind === "erc721" ? nftCall(a.address, w.address, target, a.id) : multiCall(a.address, w.address, target, a.id, n)];
  }
  let how = null;
  const r = await s.prepare({id: "review", body: [box, to, fold("Options", options.fee, options.gas, options.sender, button("Add to batch", () => flow(async () => { const c = await calls(), set = options.how(); s.close(); addToBatch(c, set); }), {class: "small", icon: "layers"}))], run: calls},
    list_ => { how = termsFrom(options.how()); return payment(s, w, acc, list_, how); });
  if (want.request) afterwards.set(r, () => { if (state.want === want.request) { state.want = null; redraw(); } });
  return carryOut(s, walletAt(w.address), acc, r, {saveOnly: how.other});
});

const signSheet = () => sheetFlow("Sign", async s => {
  const w = me(), net = here();
  if (standing(net).kind === "ready") {
    const what = await s.step({body: [note("warn", strong("Activate your wallet first."), "Before that, only websites that know ERC-6492 can check your signature. Many do not, and they refuse it later as well."), quiet("After that, every website that supports contract wallets can check it.")], main: "Activate", run: () => "open", extra: [["Sign all the same", () => "sign"]]});
    if (what === "open") { s.close(); return openAccount(w); }
  }
  const acc = accountOn(w, net), guarded = facts(net).status?.guarded ?? w.identity.chains[net.id]?.guarded;
  const text = h("textarea", {rows: 5, spellcheck: "false", autofocus: true}), minutes = select([["10", "10 minutes"], ["60", "1 hour"], ["1440", "1 day"]], guarded ? "60" : "10"), caller = addressField("Only for this contract", {hint: "Leave it empty for a website."}), raw = textInput({placeholder: "0x…", class: "mono"});
  const r = await s.prepare({body: [field("Message", text, {hint: "Paste the whole text from the website."}), fold("Options", field("Valid for", minutes), caller, field("Or a hash of 32 bytes", raw, {hint: "Nobody can see what it stands for."}))], run: () => {
    const hash = raw.value.trim();
    if (hash && !/^0x[0-9a-f]{64}$/i.test(hash)) throw new Stop("A hash is 0x and 64 characters.");
    if (!hash && !text.value) throw new Stop("Paste the text first.");
    return {hash: hash ? bytes(hash) : messageHash(text.value), text: hash ? null : text.value, minutes: Number(minutes.value), caller: caller.input.value.trim() ? caller.read() : ZERO};
  }}, async ({hash, ...rest}) => { s.busy("Checking"); return acc.message(hash, rest); });
  return carryOut(s, w, acc, r);
});

// --------------------------------------------------------------- receiving

const receiveSheet = (asset = null) => sheetFlow("Receive", async s => {
  const w = me(), address = holder(), net = here(), f = facts(net);
  if (w && stale(f)) { s.busy(`Looking at ${net.name}`); await look(net); }
  const st = w ? standing(net) : null;
  if (st && ["no", "silent", "looking"].includes(st.kind)) return s.done({body: st.kind === "no" ? note("bad", strong("DO NOT SEND ANYTHING HERE."), st.text) : note("warn", strong(`No answer from ${net.name}.`), "Nobody knows whether your wallet works there. Try again."), main: "Close"});
  if (w && !safe(w)) {
    const offline = st.kind === "offline", how = await s.step({body: [note("warn", strong("Activate your wallet first."), "Until then your papers alone cannot bring it back. If this browser loses its data before that, it also takes the backup file."), offline ? quiet("That takes a device that is online.") : null],
      main: offline ? null : "Activate", run: () => "open", extra: [["I have saved the backup file", () => "file"]]});
    if (how === "open") { s.close(); return openAccount(w); }
    await checkFile(s, w);
  }
  const early = st?.early, list = assetsOf(net, address).filter(a => a.kind === "erc20"), names = labelsOf(list), kind = select([["coin", net.coin], ...list.map((a, i) => [a.address, names[i]])], asset?.address ?? "coin"), much = textInput({inputmode: "decimal", placeholder: "Any"}), much_ = field("Amount", much), form = h("div", {class: "grid"}, much_, field("Asset", kind)), box = h("div", {class: "bigcode"}), copies = h("div", {class: "row two"});
  let request = false;
  /** Either the address alone, or a request that also names the network, the asset and perhaps an amount. While the amount is not valid there is nothing to scan, to copy or to share. */
  const draw = () => {
    const a = list.find(x => x.address === kind.value) ?? null, typed = much.value.trim();
    let uri = null;
    much_.say(""); form.hidden = !request;
    if (request) try { uri = payUri({chain: net.id, to: address, token: a?.address, n: typed ? units(typed, a?.decimals ?? 18) : null}); } catch (e) { much_.say(e.message, true); }
    const text = request ? uri && payLink(uri) : address;
    put(box, request && !uri ? h("div", {class: "nocode"}, quiet("No code without a valid amount")) : drawCode(h("canvas", {role: "img", "aria-label": request ? "Code of the request" : `Code of the ${w ? PQ : "watched address"}`}), uri ?? address, !request), request ? uri && h("div", {class: "asked"}, strong(typed ? `${amount(units(typed, a?.decimals ?? 18), a?.decimals ?? 18)} ${a?.symbol ?? net.coin}` : a?.symbol ?? net.coin), quiet(`to ${brief(address)} on ${net.name}`), a ? [quiet("The contract of this token"), twoLines(a.address)] : null) : w ? whose(PQ, "Post quantum. Holds your coins, tokens and NFTs", address) : whose("Watched address", null, address));
    put(copies, button(request ? "Copy request" : "Copy address", () => copy(text, request ? "Request copied" : "Address copied"), {icon: "copy", class: "main", disabled: !text}), navigator.share ? button("Share", () => navigator.share({text}).catch(() => {}), {icon: "out", disabled: !text}) : null);
  };
  kind.addEventListener("change", draw); much.addEventListener("input", draw);
  draw();
  return s.step({body: [early ? note("warn", strong("Not active yet."), "Until you activate it, only the backup file brings this wallet back, not the papers alone.") : null, st?.old ? note("warn", strong("The old daily key works here."), st.text) : st?.kind === "unlisted" && !st.early ? note("warn", st.text) : st?.kind === "offline" ? note("warn", `This device is offline. Look at ${net.name} online before anybody sends something.`) : st?.kind === "frozen" ? note("warn", strong("Frozen."), st.text) : null,
    net.nfts ? note("warn", net.nfts) : null, segments("What to show", [[false, "Address"], [true, "Request"]], false, v => { request = v; draw(); }), box, form, copies, h("p", {class: "quiet mid"}, "On ", strong(net.name), " only. Check other networks here first."), w && browserWallets().length ? button("From a browser wallet", () => { s.close(); depositSheet(); }, {icon: "wallet", class: "plain"}) : null], main: null});
});

/** From an ordinary account in a browser wallet into this wallet. */
const depositSheet = () => sheetFlow("From a browser wallet", async s => {
  const w = me(), net = here(), list = assetsOf(net, w.address), names = labelsOf(list), kind = select([["coin", net.coin], ...list.map((a, i) => [idOf(a), names[i]])], "coin", () => { much_.hidden = chosen()?.kind === "erc721"; }), chosen = () => list.find(a => idOf(a) === kind.value) ?? null, much = textInput({inputmode: "decimal", placeholder: "0"}), much_ = field("Amount", much);
  const from = outside ?? await pickPayer(s), {tx, n, places, words, a} = await s.prepare({body: [factsList([["From", `${from.name}, ${brief(from.address)}`]]), h("div", {class: "grid"}, much_, field("Asset", kind))], run: () => { const a = chosen(); return {a, n: a?.kind === "erc721" ? 1n : units(much.value, a ? a.decimals ?? 0 : 18)}; }}, async ({a, n}) => {
    s.busy("Checking");
    await look(net);
    if (!["open", "ready", "unlisted", "changed", "frozen"].includes(standing(net).kind)) throw new Stop(facts(net).no || `${net.name} has not answered. Try again.`);
    const places = a ? a.decimals ?? 0 : 18, tx = !a ? {to: w.address, value: n} : a.kind === "erc20" ? {to: a.address, data: callData("transfer(address,uint256)", w.address, n)} : a.kind === "erc721" ? {to: a.address, data: callData("safeTransferFrom(address,address,uint256)", from.address, w.address, a.id)}
      : {to: a.address, data: callData("safeTransferFrom(address,address,uint256,uint256,bytes)", from.address, w.address, a.id, n, new Uint8Array())};
    try { tx.limit = Math.floor(Number(await rpc(net, "eth_estimateGas", {from: from.address, to: tx.to, data: hx(tx.data ?? new Uint8Array()), value: qty(tx.value ?? 0n)})) * 12 / 10); } catch (e) { if (e instanceof NodeError) throw new Stop(`This would fail: ${explain(e)}`); throw e; }
    return {tx, n, places, a, words: a?.kind === "erc721" ? titleOf(a) : `${amount(n, places)} ${a ? isNft(a) ? `× ${titleOf(a)}` : a.symbol : net.coin}`};
  });
  await s.step({body: h("div", {class: "review"}, h("div", {class: "amount"}, h("small", {}, "Into your wallet"), h("strong", {}, words)), factsList([["From", labelled(from.name, from.address)], ["To", labelled(PQ, w.address)], ["Network", net.name], a && ["Contract", twoLines(a.address)]])), main: "Continue"});
  let entry = null;
  s.busy("Open your browser wallet");
  const receipt = await sendFrom(from, net, tx, {say: (t, hash) => { if (hash) entry ??= remember(w.address, net, {kind: "deposit", title: "Received", amount: String(n), decimals: places, unit: a ? titleOf(a) : net.coin, from: from.address, ...(a ? {token: a.address} : {}), hash}); s.busy(t); }}).catch(e => { if (!(e instanceof Unsure)) entry?.(failure(net, e, w.address)); throw e; });
  entry?.(outcome(net, receipt, w.address));
  movesOf(net, w.address, receipt.logs ?? []).then(moves => entry?.({moves}), () => {});
  look(net); lookAssets(net);
  await s.done({body: success("Received", para(words))});
});

// ---------------------------------------------------------------- activity

const KIND = {send: "out", batch: "layers", call: "code", deposit: "into", in: "into", out: "out", open: "check", freeze: "snow", reset: "key", swap: "swap"};
/** What this device did and what the network showed, newest first. A transaction of this wallet is one entry, with everything that moved in it. What somebody else has sent is an entry of its own,
    for each movement, also if two of them look the same. If something went out and the account has logged no payment, somebody used a permission, or a contract only pretends it:
    anybody can make a token say that nothing went to an address that looks like one of yours, so that you copy it from this list. */
function activityOf(net, address) {
  const mine = store.data.log[`${net.id}:${keyOf(address)}`] ?? [], found = new Map(), list = [], out_ = walletAt(address) ? "Not sent by you" : "Sent";
  for (const e of factsOf(net, address).events?.values() ?? []) found.set(e.hash, [...(found.get(e.hash) ?? []), e]);
  for (const x of mine) {                          // the receipt has every movement of a transaction, so the search adds nothing to it
    const more = found.get(x.hash) ?? [], done = more.find(e => e.back);
    found.delete(x.hash);
    list.push({...(done ? {back: done.back, by: done.by} : {}), moves: more.filter(e => !e.own), ...x, key: x.id});
  }
  for (const more of found.values()) {
    const own = more.filter(e => e.own), moves = more.filter(e => !e.own);
    list.push(...own.map((e, i) => ({...e, moves: i ? [] : moves, key: e.id})), ...(own.length ? [] : moves.map(e => ({...e, key: e.id, ...(e.kind === "out" ? {title: out_, foreign: true} : {})}))));
  }
  return list.sort((a, b) => b.time - a.time || (b.block ?? 0) - (a.block ?? 0) || (b.log ?? 0) - (a.log ?? 0));
}
/** Which movements of tokens in a payment were the service fee. Who got them does not tell that, because a payment can go to the same address as the fee. But the contract takes a share right before
    the transfer that it belongs to, and a price before everything else. So the transfers that were signed are found first, by token, receiver and amount, and the fee is what stands before them.
    `flat` is the token of the price that a payment of this device paid. */
function feesAmong(net, x) {
  const out = (x.moves ?? []).filter(m => m.kind === "out").sort((a, b) => a.log - b.log || (a.item ?? 0) - (b.item ?? 0)), fees = new Set(), now = factsOf(net, subject()).fee;
  const taker = m => [now?.now.to, now?.coming.to].some(a => a && a !== ZERO && same(a, m.to)), small = (m, n) => BigInt(m.amount) * 200n <= BigInt(n);
  let at = 0;
  if (!x.sends) {                                  // passed on by another device or contract, so nobody knows what was signed. Then the receiver, the token of the price and the amounts have to do
    const [m] = out, priced = t => [now?.now, now?.coming].some(f => f?.price && same(f.token, t) && BigInt(m.amount) <= f.price);
    if (m && priced(m.token) && taker(m) && (out.length > 1 || x.amount !== undefined && !same(x.token, m.token))) fees.add(m);
    for (const m of out) if (taker(m) && out.some(o => o.log > m.log && same(o.token, m.token) && small(m, o.amount))) fees.add(m);
    return fees;
  }
  const inPrice = t => Boolean(x.flat && t) && same(t, x.flat);
  if (out[0] && inPrice(out[0].token) && out.filter(m => inPrice(m.token)).length > x.sends.filter(([t]) => inPrice(t)).length) { fees.add(out[0]); at = 1; }
  for (const [token, to, n] of x.sends) {
    const i = out.findIndex((m, k) => k >= at && same(m.token, token) && same(m.to, to) && m.amount === n), share = m => Array.from({length: 50}, (_, r) => shareOf(n, r + 1)).includes(BigInt(m.amount));
    for (const m of out.slice(at, i < 0 ? undefined : i)) if (same(m.token, token) && BigInt(m.amount) && (i < 0 ? taker(m) && small(m, n) : share(m))) fees.add(m);      // without a match the token takes something off on the way
    if (i >= 0) at = i + 1;
  }
  return fees;
}
/** Everything that moved in an entry, as {title, amount, decimals, unit, to or from, token}: coins as the request says, tokens as the network has logged them, and the gas that the wallet gave back. */
function movedIn(net, x) {
  const coin = {decimals: 18, unit: net.coin}, into = x.kind === "deposit";
  if (x.status === "failed") return [];
  const fees = feesAmong(net, x);
  return [...(x.coins ?? []).map(c => ({...coin, kind: "out", source: c.title === "Service fee" ? "computed" : "signed", ...c})), ...(x.amount !== undefined && !x.coins && !x.moves?.length ? [{title: x.title, kind: into ? "in" : "out", amount: String(x.amount), decimals: x.decimals ?? 18, unit: x.unit, to: x.to, from: x.from, token: x.token, source: "signed"}] : []),
    ...(x.moves ?? []).map(m => ({...m, title: fees.has(m) ? "Service fee" : m.title, source: "logged", ...(fees.has(m) ? {delivered: true} : {})})), ...(x.back ? [{...coin, title: "Gas paid back", kind: "out", amount: x.back, to: x.by, source: "logged"}] : [])];
}
const filters = {all: () => true, in: x => ["in", "deposit"].includes(x.kind) || x.moves?.some(m => m.kind === "in"), out: x => ["send", "out", "batch", "swap"].includes(x.kind) || x.moves?.some(m => m.kind === "out"), other: x => !filters.in(x) && !filters.out(x)};
const whenOf = x => `${x.about ? "about " : ""}${timeOf(x.time)}`;

function activityList(net, address) {
  const el = h("div", {class: "log"}), opened = new Set(), choice = segments("Show", [["all", "All"], ["in", "In"], ["out", "Out"], ["other", "Other"]], "all", k => { filter = k; update(); }), list = h("div", {});
  let filter = "all", many = 12;
  const listed_ = t => assetsOf(net, address).some(a => same(a.address, t)), moved = m => [m.title, [`${amount(m.amount, m.decimals)} ${m.unit}`, m.to || m.from ? h("small", {}, `${m.kind === "in" ? "from" : "to"} ${brief(m.kind === "in" ? m.from : m.to)}`) : null,
    m.token ? h("small", {}, `contract ${brief(m.token)}`) : null, m.source === "limit" ? h("small", {}, "or less. It was signed as the most") : null,
    m.title === "Service fee" && m.delivered === false ? h("small", {}, "Its receiver did not take it, so the payment went on without it.") : m.title === "Service fee" && m.source !== "logged" && !m.delivered ? h("small", {}, "Nothing confirms that it arrived. Coins leave no log.") : null]];
  function details(x) {
    let head = x.amount !== undefined;               // the lines above have the first movement already
    const moves = x.token && !x.moves ? [] : movedIn(net, x).filter(m => { const same_ = head && m.title !== "Service fee" && m.amount === String(x.amount) && (m.kind === "in" ? m.from : m.to) === (x.from ?? x.to); if (same_) head = false; return !same_; });
    return [!x.foreign ? null : walletAt(address) ? note("warn", strong("This wallet has not sent it."), "Somebody used a permission that you gave, or it is a fake that shall make you copy a wrong address.") : note("", "A token contract says so, and anybody can make one up. Do not copy addresses from this list."), factsList([["Time", whenOf(x)], x.amount !== undefined && ["Amount", `${amount(x.amount, x.decimals ?? 18)} ${x.unit ?? ""}`], x.get && ["Gets at least", [`${amount(x.get.amount, x.get.decimals)} ${x.get.unit}`, h("small", {}, `${x.venue ? `through ${x.venue}. ` : ""}What came is below, as the network logged it. Coins leave no log.`)]], x.to && [x.kind === "swap" ? "Router" : "To", twoLines(x.to)], x.from && ["From", twoLines(x.from)], x.token && ["Token", [twoLines(x.token), listed_(x.token) ? null : h("small", {}, "Not in your list. Anybody can copy a name. ", x.decimals ? textLink("Look at it", () => addAsset(x.token)) : null)]],
      ...(x.lines ?? []).map((l, i) => [`Action ${i + 1}`, l]), ...moves.map(moved), x.unread && ["Not read yet", "What it has sent. The round arrow looks it up."], x.through && ["Sent by", "Another contract, which has passed it on. Coins in it are not known here."], x.why && ["Why", x.why],
      x.paid !== undefined ? ["Network fee", [feePaid(net, x), x.payer ? h("small", {}, `paid by ${Object.values(walletAt(address)?.data.gas ?? {}).some(t => same(t, x.payer)) ? "the gas account " : ""}${brief(x.payer)}`) : null]] : x.gas && ["Gas", amount(x.gas, 0)], x.block && ["Block", amount(x.block, 0)],
      x.hash && ["Transaction", out(exploreTx(net, x.hash), brief(x.hash)) ?? mono(brief(x.hash))]])];
  }
  function update() {
    const all = activityOf(net, address), some = all.filter(filters[filter]), f = factsOf(net, address);
    choice.hidden = all.length < 6;
    put(list, some.slice(0, many).map(x => h("details", {open: opened.has(x.key), ontoggle: e => { if (e.currentTarget.open) opened.add(x.key); else opened.delete(x.key); }}, h("summary", {}, h("span", {class: "pic"}, icon(KIND[x.kind] ?? "code")), h("span", {class: "what"}, h("b", {}, x.title), h("small", {}, {waiting: "Waiting for a block", failed: "Failed"}[x.status] ?? whenOf(x))), x.amount === undefined ? null : h("span", {class: "much"}, `${["in", "deposit"].includes(x.kind) ? "+" : ""}${short(x.amount, x.decimals ?? 18)} ${x.unit ?? ""}`)), details(x))),
    all.length ? null : h("div", {class: "empty"}, icon("restore"), para("Nothing here yet.")), some.length > many ? button("Show more", () => { many += 25; update(); }, {class: "plain"}) : null,
    h("p", {class: "quiet mid"}, f.scanned ? `${coverage(f)}${unread(f) ? ` ${unread(f)} payments are not read yet.` : ""}${f.scanned.from || unread(f) ? " The round arrow loads more." : ""} Coins that somebody sends you leave no trace there.` : all.length ? "What this device did. The round arrow adds what the network shows." : "What happened before this device knew the wallet is only on the network. The round arrow loads it.",
      !f.scanned || f.scanned.from ? [" ", textLink("Load from an earlier block", () => olderSheet(net, address))] : null));
  }
  el.append(choice, list);
  return {el, update};
}
/** How many payments of other devices are known to have happened, but not yet what they have sent. */
const unread = f => [...f.events?.values() ?? []].filter(e => e.unread).length;
/** Which blocks the list covers. Nothing outside of them was looked at. */
const coverage = f => `Blocks ${amount(f.scanned.from, 0)} to ${amount(f.scanned.to, 0)}${f.scanned.from ? `, since about ${timeOf(f.scanned.since)}. Older ones are not loaded.` : ", all there are."}${f.scanned.named ? " Only tokens that this wallet knows, as the node tells no more." : ""}`;

/** Transfers of tokens and NFTs, and what the account itself logged: the blocks since the last look, and some thousand older ones each time, or all of them back to block `back`.
    They come in pieces as large as the node takes them, the newest first, and each piece counts at once. So nothing is lost if somebody stops, which `goOn` says, or if the nodes give up.
    Some nodes keep only the newest blocks, and some tell only about contracts that the question names. So one after the other is asked, and at last about the tokens that the wallet knows.
    `tell` hears after each piece which block it is at and how many events there are. */
async function loadEvents(net, address, {back = null, goOn = () => true, tell = () => {}} = {}) {
  const f = factsOf(net, address), me32 = hx(join(new Uint8Array(12), bytes(address))), tip = await latest(net), top = Number(tip.number), span = 5000, old = f.scanned, known_ = f.events ??= new Map(), found = new Set();
  const mine = new Set((store.data.log[`${net.id}:${keyOf(address)}`] ?? []).map(x => x.hash)), pace = top > 1000 ? (Number(tip.timestamp) - Number((await rpc(net, "eth_getBlockByNumber", qty(top - 1000), false).catch(() => tip))?.timestamp ?? tip.timestamp)) / 1000 : 1, guess = b => Number(tip.timestamp) - (top - b) * pace;
  const filters = [{topics: [[TRANSFER, SINGLE, MANY], null, me32]}, {topics: [TRANSFER, me32]}, {topics: [[SINGLE, MANY], null, null, me32]}, {address}];
  const nodes = nodesOf(net), named = [...new Set([...assetsOf(net, address), ...listedOn(net)].map(a => low(a.address)))], ways = [...nodes.map(node => ({node})), ...(named.length ? nodes.map(node => ({node, address: named})) : [])];
  let why = null;                                  // what the first of them said
  const take = async logs => {
    const events = await movesOf(net, address, logs);
    for (const l of logs) {
      const e = same(l.address, address) ? PQ0X.event(l) : null;
      if (!e || !["Executed", "KeysChanged", "AccountFrozen"].includes(e.name)) continue;
      events.push({id: `${l.transactionHash}:${Number(l.logIndex)}`, hash: l.transactionHash, log: Number(l.logIndex), block: Number(l.blockNumber), status: "done", own: true, kind: {Executed: "call", KeysChanged: "reset", AccountFrozen: "freeze"}[e.name],
        title: {Executed: "Payment", KeysChanged: "New keys"}[e.name] ?? `Frozen by backup key ${Number(e.backup) + 1}`, ...(e.name === "Executed" && !mine.has(l.transactionHash) ? {unread: true} : {}), ...(e.refund ? {back: String(e.refund), by: e.sender} : {})});
    }
    const fresh = events.filter(e => !known_.has(e.id)), others = fresh.filter(e => !mine.has(e.hash)), blocks = [...new Set(others.map(e => e.block))], times = new Map(logs.filter(l => l.blockTimestamp).map(l => [Number(l.blockNumber), Number(l.blockTimestamp)])), todo = blocks.filter(b => !times.has(b)).slice(0, 30);
    const each = async run => { while (todo.length) await run(todo.shift()); }, ask = b => fromPast(net, "eth_getBlockByNumber", qty(b), false).then(x => { if (x?.timestamp) times.set(b, Number(x.timestamp)); }, () => {});
    await Promise.all([each(ask), each(ask), each(ask), each(ask)]);
    for (const e of fresh) { const at = times.get(e.block); e.time = 1000 * (at ?? guess(e.block)); if (at === undefined) e.about = true; }
    for (const e of fresh) known_.set(e.id, e);
    for (const e of others) found.add(e.id);
  };
  /** The blocks from `last` down to `first`. Says whether it got to the end. */
  const pieces = async (first, last, done = () => {}) => {
    for (let hi = last, step = span, most = 200000; hi >= first;) {
      if (!goOn()) return false;
      const lo = Math.max(first, hi - step + 1);
      let logs;
      const [{node, ...only}] = ways;
      try { logs = (await Promise.all(filters.map(x => rpc(node, "eth_getLogs", {...only, ...x, fromBlock: qty(lo), toBlock: qty(hi)})))).flat(); } catch (e) {
        if (e instanceof NodeError && step >= 40) { most = Math.floor(step / 2); step = Math.floor(step / 4); continue; }
        refused(e);
        why ??= e;
        if (ways.length < 2) throw why instanceof NodeError ? new Stop(`No node gives the logs of block ${amount(hi, 0)} and before. What is loaded stays. A node of your own may have them: More, Network settings.`) : why;
        ways.shift(); step = span; most = 200000;
        continue;
      }
      await take(logs);
      done(lo, Boolean(only.address));
      tell(lo, found.size);
      hi = lo - 1; step = Math.min(step * 2, most);
    }
    return true;
  };
  if (old && await pieces(old.to + 1, top, (_, less) => { old.named ||= less; })) old.to = Math.max(top, old.to);
  const end = old ? old.from - 1 : top;
  await pieces(back === null ? Math.max(0, end - span + 1) : back, end, (lo, less) => { f.scanned = {from: lo, to: f.scanned?.to ?? top, since: 1000 * guess(lo), named: f.scanned?.named || less}; if (back !== null) redraw(); });
  redraw();
  for (let left = Infinity; goOn();) {
    const list = [...known_.values()].filter(e => e.unread);
    if (!list.length || list.length >= left) break;                        // all are read, or no node knows the rest
    left = list.length;
    await readPayments(net, address, list.slice(0, 40));
    redraw();
    if (back === null) break;
  }
  toast(found.size ? `${found.size} events found` : "No other events in these blocks");
}
/** Load the activity back to a block of one's choice, as after a wallet was restored. The block in which it was activated is there already, where that is known. */
const olderSheet = (net, address) => sheetFlow("Load activity", async s => {
  const tx = walletAt(address)?.data.live?.[net.id]?.tx, block = textInput({inputmode: "numeric", placeholder: "0"});
  s.busy(`Looking at ${net.name}`);
  const [top, first] = await Promise.all([latest(net).then(b => Number(b.number)), tx ? fromPast(net, "eth_getTransactionReceipt", tx).then(r => r ? Number(r.blockNumber) : null, () => null) : null]);
  if (first !== null) block.value = String(first);
  const back = await s.step({body: [field("From block", block, {hint: first !== null ? "Your wallet was activated in this block." : `${net.name} is at block ${amount(top, 0)} now. An explorer shows the block of a payment.`}), quiet("A long time back can take minutes. You can stop, and what is loaded stays.")], main: "Load", run: () => {
    const t = block.value.replace(/[\s,.']/g, "");
    if (!/^\d{1,15}$/.test(t) || Number(t) > top) throw new Stop(`Enter the number of a block, at most ${amount(top, 0)}.`);
    return Number(t);
  }});
  let on = true;
  const at = h("span", {}, "The newest blocks come first."), loading = loadEvents(net, address, {back, goOn: () => on && !s.gone, tell: (b, n) => { at.textContent = `At block ${amount(b, 0)}, ${n} events found.`; }});
  s.show(h("div", {class: "busy", role: "status"}, mark("working"), h("b", {}, "Loading"), quiet(at)), button("Stop here", e => { on = false; e.currentTarget.disabled = true; }, {class: "plain"}));
  await loading;
  s.close();
});
/** A payment that another device has sent says in the logs only that it happened. Its transaction has the calls, and its receipt says what it has cost. One that no node tells about stays unread,
    and the next look asks again. */
async function readPayments(net, address, list) {
  const home = walletAt(address)?.identity.home ?? homeHere(), read_ = async e => {
    const [r, receipt] = await Promise.all([requestIn(net, address, e.hash), fromPast(net, "eth_getTransactionReceipt", e.hash)]);
    if (!r) { e.through = true; delete e.unread; return; }
    if (!receipt) return;
    receipt.effectiveGasPrice ??= r.price;
    const {back, status: _, block: __, by: ___, ...cost} = outcome(net, receipt, address), fee = r.terms.feeRate && r.calls.some(c => BigInt(c.value)) ? await feeThen(net, home, e.block) : null, [line] = r.terms.feeRate ? shareLine(r, fee) : [];
    Object.assign(e, entryOf(r, {net, address}, fee, line ? await shareSeen(net, address, r, Number(receipt.blockNumber), back, line) : undefined), cost);
    delete e.unread;
  }, work = async () => { while (list.length) await read_(list.shift()).catch(() => {}); };
  await Promise.all([work(), work(), work(), work()]);
}
/** The payment in a transaction: its calls, and the service fee that it has accepted. null if another contract has passed it on. */
async function requestIn(net, address, hash) {
  const tx = await fromPast(net, "eth_getTransactionByHash", hash), [own, types] = D.abi.functions.execute, input = bytes(tx?.input ?? "0x");
  if (!tx) throw new NoAnswer(`${host(net.node)} does not know this transaction.`);
  if (!tx.to || !same(tx.to, address) || hx(input.slice(0, 4)) !== own) return null;
  const [calls_, terms] = decode(types, input.slice(4)), calls = calls_.map(([target, value, body]) => ({target, value: String(value), data: hx(body)}));
  for (const c of calls) if (c.data.startsWith("0xa9059cbb")) [c.symbol, c.decimals] = await nameOf(net, c.target);
  return {kind: "spend", calls, terms: {feeRate: Number(terms[4]), feeToken: checksum(terms[5]), feePrice: String(terms[6])}, price: tx.gasPrice};   // as termsOf in account.js
}
/** Every movement on a line of its own, with the number of its log, and one line for the transaction that it belongs to. */
function recordsOf(net, address, list) {
  const line = (x, more) => ({time: new Date(x.time).toISOString(), "time is": x.about ? "estimated" : "exact", network: net.name, "chain id": net.id, what: "", status: x.status, amount: "", "base units": "", asset: "", token: "", from: "", to: "", "comes from": "", block: x.block ?? "", transaction: x.hash ?? "", log: "", item: "", gas: "", "network fee": "", "of it for data": "", "of it for the operator": "", "network fee lacks": "", "network fee paid by": "", "fee signed at most": "", "fee worked out": "", "fee delivered": "", details: "", ...more}), plain_ = n => amount(n).replaceAll(",", "");
  /** A service fee of coins is worked out, and only moved if its receiver took it. What is not confirmed stays out of "amount", so that a sum of it holds only what moved. */
  const feeCells = m => {
    if (m.title !== "Service fee") return {};
    const worked = amount(m.amount, m.decimals).replaceAll(",", ""), [moved, said] = m.source === "logged" ? [m.amount, "yes, in the log"] : m.delivered === true ? [m.amount, "yes, the wallet's balance shows it"]
      : m.delivered === false ? ["0", "no, its receiver did not take it"] : ["", "not confirmed"];
    return {amount: moved === "" ? "" : amount(moved, m.decimals).replaceAll(",", ""), "base units": moved, "fee signed at most": m.cap ? amount(m.cap, m.decimals).replaceAll(",", "") : "", "fee worked out": worked, "fee delivered": said};
  };
  const move = (x, m) => line(x, {what: m.title.toLowerCase(), amount: amount(m.amount, m.decimals).replaceAll(",", ""), "base units": m.amount, asset: m.unit, token: m.token ?? "", from: m.kind === "in" ? m.from : address, to: m.kind === "in" ? address : m.to ?? "", "comes from": {logged: "log", signed: "request", computed: "fee in force", limit: "highest fee signed"}[m.source ?? "logged"], log: m.log ?? "", item: m.item ?? "", ...feeCells(m)});
  return list.flatMap(x => x.token && !x.moves ? [move(x, x)] : [line(x, {what: x.title.toLowerCase(), gas: x.gas ?? "", "network fee": x.paid ? plain_(x.paid) : "", "of it for data": x.data ? plain_(x.data) : "", "of it for the operator": x.operator ? plain_(x.operator) : "", "network fee lacks": x.part ? "the fee for data, which the node does not name" : "", "network fee paid by": x.payer ?? "",
    details: x.unread ? "not read yet, so what it sent can be missing" : x.through ? "passed on by another contract, so coins that it sent are missing" : (x.lines ?? []).join("; ") || (x.why ?? "")}), ...movedIn(net, x).map(m => move(x, m))]);
}
const exportActivity = (net, address) => sheetFlow("Export activity", async s => {
  const list = activityOf(net, address), f = factsOf(net, address);
  const what = await s.menu([{icon: "file", label: "CSV", small: "For a spreadsheet", value: "csv"}, {icon: "code", label: "JSON", small: "Exact values", value: "json"}],
    {head: [quiet(`${list.length} entries on ${net.name}. ${f.scanned ? coverage(f) : "Only what this device did. Nothing was loaded from the network."}`), note("", "This is no complete record. Coins that somebody sends you are missing, and whatever happened outside of these blocks on another device.")], foot: quiet("Keep the file private.")});
  const lines = recordsOf(net, address, list), head = Object.keys(recordsOf(net, address, [{time: 0, title: ""}])[0]), name = `PQ0X activity ${brief(address).replace("…", "-")} ${net.slug ?? net.id} ${f.scanned ? `blocks ${f.scanned.from}-${f.scanned.to}` : "this device only"} ${today()}`;
  if (what === "csv") saveTable(name, head, lines);
  else saveFile(`${name}.json`, JSON.stringify({address, network: net.name, "chain id": net.id, "from block": f.scanned?.from ?? null, "to block": f.scanned?.to ?? null, complete: false, "not in it": "coins that somebody sent to the wallet, and whatever happened outside of these blocks on another device", lines}, null, 2) + "\n");
  s.close();
});

// --------------------------------------------------------------------- home

/** The one thing that matters most now, or null. */
function nextStep(w, net, f, st) {
  const again_ = {label: "Try again", run: () => { f.error = null; f.time = 0; look(net, {all: true}); redraw(); }};
  if (st.kind === "no") return {bad: true, title: "Do not send anything here", text: st.text, ...again_};
  if (st.kind === "silent") return {title: "No answer", text: st.text, ...again_};
  if (st.kind === "offline") return {title: "You are offline", text: st.text, label: "Sign", run: offlineTools};
  if (st.kind === "frozen") return {bad: true, title: "Your wallet is frozen", text: st.text, label: "Start again", run: () => unfreeze(me())};
  if (st.kind === "changed") return {title: "Your keys changed", text: st.text, label: "Update", run: () => compareKeys(me())};
  if (!savedOn(w) && numbersOf(w).length) return {title: w.data.saved ? "Save a new backup" : "Save your backup", text: !store.lasting ? "This browser keeps nothing. Without the file the wallet is gone when you close the page." : w.data.saved ? "Your keys have changed since the last file." : "The wallet exists only in this browser.", label: "Save", id: "save", run: () => downloadBackup(me().address)};
  if (keyThere(w, net, f.status) === false) return {bad: true, title: "The current daily key is missing", text: `The wallet is active on ${net.name}, but the daily key that works there is not on this device.`, label: "What to do", id: "missing", run: () => missingKey(me())};
  if (st.old && st.kind === "open") return {title: "The old daily key works here", text: `You have set a new one on ${newerElsewhere(w, net)}.`, label: "What to do", id: "older", run: () => olderKey(me())};
  if (st.kind === "unlisted") return {title: st.early ? "Activate your wallet" : `${net.name} is not listed`, text: "Activating takes two backup keys.", label: "Activate", id: "open", run: () => openAccount(me())};
  if (st.kind === "ready") return {title: "Activate your wallet", text: st.early ? "Until then your papers alone cannot bring it back." : st.old ? "Then set your new daily key here too." : `Once for ${net.name}.`, label: "Activate", id: "open", run: () => openAccount(me())};
  if (st.kind === "open" && !outside && f.gas !== undefined && f.one && f.gas < f.one) return {title: f.gas ? "Gas is low" : "Add gas", text: "The gas account pays the network for you.", label: "Add", run: () => gasSheet(true)};
  if (!w.data.checked) return {title: "Check your three phrases", text: "Type each one once from paper.", label: "Check", run: () => checkPhrases(me())};
  return null;
}

/** How the wallet stands on this network, and what it is made of. */
const standSheet = () => sheetFlow(here().name, async s => {
  const net = here(), w = me(), f = facts(net), st = standing(net, w, f), gas = ownGas(w, net)?.address;
  await s.step({body: [st.text ? note(st.early || st.old ? "warn" : {no: "bad", frozen: "bad", silent: "warn", changed: "warn", unlisted: "warn"}[st.kind] ?? "", strong(`${st.word}.`), st.text) : null, changeNote(net, f), factsList([[PQ, twoLines(w.address)], [GAS, gas ? twoLines(gas) : "Not known on this device yet"], outside && ["Pays instead", labelled(outside.name, outside.address)], ["Signature", "SLH-DSA-SHA2-128s"], ["Security level", (f.status?.guarded ?? w.identity.chains[net.id]?.guarded) ? "High" : "Standard"], f.status && ["Daily key", {true: "On this device", false: "The one that works here is not on this device", null: "On this device, not compared yet"}[keyThere(w, net, f.status)]], f.status && ["Payments", f.status.epoch > 1 ? `${f.status.nonce} since the keys were changed last` : String(f.status.nonce)], ...(f.fee || net.id === 29 ? feeRows(net, f) : []), ["Listed networks", w.identity.ids.map(n => netOf(n)?.name ?? n).join(", ")], ["PQ0X contract", twoLines(w.identity.home.at.PQ0X)], ["Its creator", twoLines(w.identity.home.creator)]]),
    h("div", {class: "row two"}, button("Look again", () => { s.close(); f.time = 0; look(net, {all: true}); lookAssets(net); redraw(); }, {icon: "refresh"}), exploreAddress(net, w.address) ? h("a", {class: "btn", href: exploreAddress(net, w.address), target: "_blank", rel: "noopener noreferrer"}, "Explorer") : null)], main: null});
});

function homeView() {
  const net = here(), address = holder(), w0 = me(), card = h("section", {class: "card", "aria-label": w0 ? "Wallet" : "Watched address"}), acts = h("div", {class: "acts"}), under = h("div", {class: "under"}), tools = h("span", {class: "row"}), pane = h("div", {role: "tabpanel"});
  const tabs = h("div", {class: "tabs"}, h("div", {role: "tablist", "aria-label": "Show"}, [["assets", "Assets"], ["activity", "Activity"]].map(([k, t]) => h("button", {type: "button", role: "tab", "data-tab": k, onclick: () => { state.pane = k; show(); }}, t))), tools);
  tabs.firstChild.addEventListener("keydown", e => { if (["ArrowRight", "ArrowLeft"].includes(e.key)) { state.pane = state.pane === "assets" ? "activity" : "assets"; show(); tabs.querySelector('[aria-selected="true"]').focus(); } });
  let log = null, shown_ = null, most = 50;
  function show() {
    shown_ = state.pane;
    for (const b of tabs.firstChild.children) { const on = b.dataset.tab === state.pane; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; }
    log = state.pane === "activity" ? activityList(net, address) : null;
    put(tools, log ? [round("refresh", "Load from the network", () => flow(() => loadEvents(net, address))), round("download", "Export", () => exportActivity(net, address))] : round("plus", "Add an asset", () => addAsset()));
    put(pane, log?.el);
    drawPane();
  }
  const drawPane = () => {
    if (log) return log.update();
    const list = assetsOf(net, address), two = twinsIn(list);
    return put(pane, rows([null, ...list.slice(0, most)].map(a => assetRow(net, address, a, two))), h("div", {class: "below"}, list.length > most ? h("p", {class: "mid"}, textLink(`Show more, ${amount(list.length - most, 0)} are left`, () => { most += 100; drawPane(); })) : null, openLines(net, address)));
  };
  function drawCard() {
    const w = me(), f = facts(net), st = w ? standing(net, w, f) : {kind: "watch", word: "Watch only"}, name = w?.name ?? store.data.watch.find(x => same(x.address, address))?.name ?? "Address", tone = st.early || st.old ? "warn" : {open: "good", ready: "good", unlisted: "warn", changed: "warn", silent: "warn", frozen: "bad", no: "bad"}[st.kind] ?? "";
    put(card, mark("ghost"), h("div", {class: "spread"}, h("button", {type: "button", class: "who", onclick: walletsSheet, "aria-label": `${name}. Switch wallet`}, h("span", {}, name), icon("down")), h(w ? "button" : "span", {type: w ? "button" : null, class: `state ${tone}`, id: "standing", onclick: w ? standSheet : null}, st.word)),
      h("div", {}, h("div", {class: "sum"}, h("strong", {id: "balance"}, f.balance === undefined || f.balance === null ? "…" : short(f.balance)), h("span", {}, net.coin)),
        h("div", {class: "spread"}, h("div", {class: "acct"}, h("small", {}, w ? PQ : "Watched address"), h("button", {type: "button", class: "addr", onclick: () => w && !safe(w) ? receiveSheet() : copy(address, w ? "Address of the PQ0X account copied" : "Address copied"), "aria-label": `${brief(address)}, copy the address${w ? ` of the ${PQ}` : ""}`}, mono(brief(address)), icon("copy"))), round("qr", "Show the QR code", () => receiveSheet()))));
    const step = w ? nextStep(w, net, f, st) : null, by = w ? payerOf(w, net) : null;
    put(under, step ? h("div", {class: `prompt ${step.bad ? "bad" : ""}`, role: "status"}, h("span", {class: "what"}, h("b", {}, step.title), h("small", {}, step.text)), button(step.label, step.run, {class: "main small", id: step.id})) : null,
      state.want ? h("div", {class: "prompt three", id: "waiting"}, h("span", {class: "what"}, h("b", {}, "A payment waits"), h("small", {}, wishText(state.want))), button("Continue", () => flow(() => fillIn(state.want)), {class: "main small"}), round("close", "Forget this payment", () => { state.want = null; redraw(); })) : null,
      state.batch.length ? h("div", {class: "prompt"}, h("span", {class: "what"}, h("b", {}, `${state.batch.length} in the batch`), h("small", {}, "One signature for all")), button("Review", batchSheet, {class: "main small"})) : null,
      w && st.kind !== "offline" ? rows([{icon: "pump", label: GAS, small: outside ? [mono(brief(outside.address)), `, ${outside.name}`] : !by ? "No daily key here" : by.address ? mono(brief(by.address)) : "Unlock to see it",
        value: !outside && !by ? null : [outside || f.gas === undefined ? outside || !by.address ? null : "…" : `${coins(f.gas)} ${net.coin}`, h("small", {}, "pays the network")], run: () => gasSheet()}]) : null);
  }
  const button4 = (i, t, run) => h("button", {type: "button", onclick: run}, h("span", {}, icon(i)), t);
  put(acts, w0 ? [button4("out", "Send", () => sendSheet()), button4("into", "Receive", () => receiveSheet()), button4("swap", "Swap", () => swapSheet()), button4("scan", "Scan", () => scanSheet()), button4("pen", "Sign", signSheet)]
    : [button4("into", "Receive", () => receiveSheet()), button4("network", "Explorer", () => { const a = exploreAddress(net, address); if (a) open(a, "_blank", "noopener,noreferrer"); else toast("This network has no explorer here.", true); }), button4("plus", "Create", createWallet), button4("close", "Close", () => { state.watch = null; store.save(d => { d.current = {net: state.net, wallet: null, watch: null}; }); go("wallet"); })]);
  show();
  lookAssets(net, address);
  return {el: h("div", {class: "home"}, h("h1", {class: "sr"}, w0 ? `${w0.name} on ${net.name}` : "Watched address"), h("div", {class: "left"}, card, acts, under), h("section", {class: "right", "aria-label": "Assets and activity"}, tabs, pane)), update() { if (!holder()) return; drawCard(); if (shown_ !== state.pane) show(); else drawPane(); }};
}

// ------------------------------------------------------------ without a wallet

function startView() {
  const list = networks().filter(n => !n.test), some = list.slice(0, 9), there = $("content").querySelector(".intro[data-networks]");
  // The website brings this view along in its HTML, so that it is there before any script runs. It is the same one, and only needs its buttons.
  if (there?.dataset.networks === String(list.length)) {
    const does = [createWallet, restoreWallet, watchSheet, howSheet, () => go("networks")];
    there.querySelectorAll("button").forEach((b, i) => { b.onclick = does[i]; });
    delete there.dataset.networks;
    return {el: there, update() {}};
  }
  return {el: h("div", {class: "intro"}, h("div", {class: "art", "aria-hidden": "true"}, mark("placed")),
    h("div", {class: "words-side"}, h("h1", {}, "Post quantum ", h("span", {class: "kind"}, "Non-custodial web3 wallet")), h("p", {class: "pitch"}, "Your keys – your coins. ", h("strong", {}, "Make any asset on any EVM quantum secure right now, without waiting for a network update.")),
      h("div", {class: "start"}, button("Create wallet", createWallet, {class: "main", id: "create"}), button("Restore", restoreWallet, {id: "restore"})), D.site && !creatorHere() ? h("p", {class: "soon"}, "PQ0X is not installed on any network yet. Look around. You can make a wallet here as soon as it is.") : null, h("div", {class: "row"}, textLink("Watch an address", watchSheet), textLink("How it works", howSheet)),
      h("button", {type: "button", class: "strip", onclick: () => go("networks")}, h("span", {class: "coins", "aria-hidden": "true"}, some.map(coin)), `${list.length} networks`, icon("right")))), update() {}};
}
