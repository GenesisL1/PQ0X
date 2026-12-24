// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Swaps: prices from the exchanges' own contracts, the best way through their pools, and calls that pay the service fee like every other payment.

// ------------------------------------------------------------------- prices

const QUOTE_V3 = "quoteExactInputSingle((address,address,uint256,uint24,uint160))", QUOTE_V4 = "quoteExactInputSingle(((address,address,uint24,int24,address),bool,uint128,bytes))";
const QUOTE_AERODROME = "quoteExactInput(bytes,uint256)", VOLATILE = 4194304, STABLE = 2097152;
const V2_FEES = {uniswap: [997n, 1000n], pancake: [9975n, 10000n]};   // what a v2 pair keeps of what goes in: 0.3% at Uniswap, 0.25% at PancakeSwap
const word3 = n => X.word(BigInt(n)).slice(29);
const below = (a, b) => BigInt(a) < BigInt(b);
/** The network's coin itself, as the pools of Uniswap v4 hold it. Every other exchange holds its wrapped token. */
const isCoin = t => same(t, ZERO);
/** The address of a v2 pair, worked out the way its factory makes it. */
function v2Pair(v2, a, b) {
  const [t0, t1] = below(a, b) ? [a, b] : [b, a];
  return checksum(keccak(join(bytes("ff"), bytes(v2.factory), keccak(join(bytes(t0), bytes(t1))), bytes(v2.hash))).slice(12));
}
/** Every pool of a venue that could take a from b, with the question that gives its price for n and how to read the answer. a or b is 0x0 for the coin itself, which only
    pools of Uniswap v4 hold. Uniswap: its v4 pools without hooks of the usual fees, asked through its V4Quoter, its v3 pools of every fee and its v2 pair. PancakeSwap: its v3
    pools and its v2 pair. Aerodrome: its volatile and stable pool and its concentrated pools of every factory and tick spacing, all asked through the quoter that Aerodrome uses. */
function waysOf(venue, a, b, n) {
  const first = d => decode(["uint256"], d)[0], ways = [];
  if (venue.v4 && n < 1n << 128n) {
    const [c0, c1] = below(a, b) ? [a, b] : [b, a];
    for (const [fee, ts] of venue.v4.pools) ways.push({type: "v4", param: fee, ts, ask: [venue.v4.quoter, callData(QUOTE_V4, [[c0, c1, fee, ts, ZERO], below(a, b), n, new Uint8Array()])], out: first});
  }
  if (isCoin(a) || isCoin(b)) return ways;
  if (venue.kind === "aerodrome") {
    const path = p => join(bytes(a), word3(p), bytes(b));
    return [...[[0, VOLATILE], [1, STABLE]].map(([stable, flag]) => ({type: "pool", param: stable, ask: [venue.quoter, callData(QUOTE_AERODROME, path(flag), n)], out: first})),
      ...venue.factories.flatMap(f => venue.spacings.map(ts => ({type: "cl", param: f | ts, ask: [venue.quoter, callData(QUOTE_AERODROME, path(f | ts), n)], out: first})))];
  }
  for (const fee of venue.v3?.fees ?? []) ways.push({type: "v3", param: fee, ask: [venue.v3.quoter, callData(QUOTE_V3, [a, b, n, fee, 0n])], out: first});
  if (venue.v2) {
    const [keep, whole] = V2_FEES[venue.kind];
    ways.push({type: "v2", param: 0, ask: [v2Pair(venue.v2, a, b), bytes("0902f1ac")], out: d => {
      const [r0, r1] = decode(["uint112", "uint112"], d), [rIn, rOut] = below(a, b) ? [r0, r1] : [r1, r0];
      return rIn && rOut ? n * keep * rOut / (rIn * whole + n * keep) : 0n;
    }});
  }
  return ways;
}
/** The pool of a hop again, for another amount. */
const wayOf = (venue, hop, n) => waysOf(venue, hop.a, hop.b, n).find(x => x.type === hop.type && x.param === hop.param && x.ts === hop.ts);
/** For each {venue, a, b, n}: its best pool, as a hop {type, param, ts, a, b, out}, or null where no pool gives anything. */
async function bestHops(net, legs) {
  const ways = legs.map(l => waysOf(l.venue, l.a, l.b, l.n)), answers = await reads(net, ways.flat().map(w => w.ask));
  let i = 0;
  return ways.map((list, k) => {
    let best = null;
    for (const w of list) {
      const d = answers[i++];
      let out = 0n;
      try { out = d ? w.out(d) : 0n; } catch { /* an answer that does not fit counts as none */ }
      if (out > (best?.out ?? 0n)) best = {type: w.type, param: w.param, ts: w.ts, a: legs[k].a, b: legs[k].b, out};
    }
    return best;
  });
}
const routers = new Map();                         // network and router -> whether it has code, asked once per visit
/** The venues of a network whose router is there. A router that a network does not have yet gives no price, so nothing can fail at it. */
async function liveVenues(net) {
  const venues = swapsOf(net.id)?.venues ?? [], key = v => `${net.id}:${checksum(v.router)}`;
  for (const v of venues) if (!routers.has(key(v))) routers.set(key(v), codeAt(net, v.router).then(c => c.length > 0, e => { routers.delete(key(v)); throw e; }));
  const there = await Promise.all(venues.map(v => routers.get(key(v))));
  return venues.filter((v, i) => there[i]);
}
/** The best route for n of one side of a swap: through one venue, directly or by way of one of the network's hubs, such as WETH or USDC. A side is the coin or a token. Where a venue has pools of Uniswap v4, the coin can go into them as it is, and come out of them so, also on the way through a hub. Every venue is asked;
    a route through a hub costs more gas, so it has to give more than 0.05% more. {venue, hops, out}, or null. */
async function findRoute(net, from, to, n) {
  const cfg = swapsOf(net.id), coin = cfg.wrapped ?? null, venues = await liveVenues(net);
  const ends = side => side.native ? coin ? [coin, ZERO] : [cfg.native] : [side.address];
  const kin = (x, y) => same(x, y) || Boolean(coin) && [x, y].every(z => same(z, coin) || isCoin(z));     // one token, or the coin and its wrapped token
  const fits = (venue, x) => !isCoin(x) || Boolean(venue.v4), hubs = [...cfg.hubs ?? [], ...coin && (cfg.hubs ?? []).some(x => same(x, coin)) ? [ZERO] : []];
  const first = [];
  for (const venue of venues) {
    for (const a of ends(from).filter(x => fits(venue, x))) {
      for (const b of ends(to).filter(x => fits(venue, x))) if (!kin(a, b)) first.push({venue, a, b, n});
      for (const hub of hubs.filter(x => fits(venue, x))) if (!kin(hub, a) && !ends(to).some(b => kin(hub, b))) first.push({venue, a, b: hub, n, hub});
    }
  }
  const got = await bestHops(net, first), direct = [], second = [];
  first.forEach((l, i) => {
    const x = got[i];
    if (!x) return;
    if (!l.hub) direct.push({venue: l.venue, hops: [x], out: x.out});
    else for (const b of ends(to).filter(y => fits(l.venue, y))) second.push({venue: l.venue, a: l.hub, b, n: x.out, before: x});
  });
  const more = await bestHops(net, second), viaHub = second.map((l, i) => more[i] && {venue: l.venue, hops: [l.before, more[i]], out: more[i].out}).filter(Boolean);
  const top = list => list.reduce((best, r) => !best || r.out > best.out ? r : best, null), one = top(direct), two = top(viaHub);
  return two && (!one || two.out * 10000n > one.out * 10005n) ? two : one;
}
/** What exactly this route gives for n now, pool by pool. */
async function quoteRoute(net, route, n) {
  for (const hop of route.hops) {
    const w = wayOf(route.venue, hop, n), [d] = await reads(net, [w.ask]);
    try { n = d ? w.out(d) : 0n; } catch { n = 0n; }
    if (!n) return 0n;
  }
  return n;
}

// ------------------------------------------------------------------- calls

/** The calls of a swap. Tokens go to the router with a plain transfer, so the wallet's contract takes the service fee of them, once, as of any payment, and the router pays the
    pools out of what it holds: nobody gets a permission to take anything. Coins go with the call itself, and the router wraps them, or pays them into Uniswap's pool manager as
    they are. What comes out goes to the one who called the router, which is this wallet, as coins where the wallet asked for coins. Each command after the first swaps all
    that the router holds of its token: only this swap has put anything there. */
function swapCalls(net, route, from, to, n, min, deadline) {
  const cfg = swapsOf(net.id), venue = route.venue, router = venue.router, hops = route.hops, wrapped = cfg.wrapped ?? null;
  const wrapIn = from.native && Boolean(wrapped) && (hops.length ? same(hops[0].a, wrapped) : route.wrap), wrapOut = to.native && Boolean(wrapped) && (hops.length ? same(hops.at(-1).b, wrapped) : !route.wrap);
  const tail = venue.kind === "uniswap" ? [["uint256[]", []]] : venue.kind === "aerodrome" ? [["bool", false]] : [], commands = [], inputs = [], groups = [];
  if (wrapIn) { commands.push(0x0b); inputs.push(encode(["address", "uint256"], [hops.length ? SWAP_ROUTER : SWAP_SELF, n])); }
  for (const hop of hops) { const last = groups.at(-1); if (last?.type === hop.type) last.hops.push(hop); else groups.push({type: hop.type, hops: [hop]}); }
  groups.forEach((g, i) => {
    const end = i === groups.length - 1, who = end && !wrapOut ? SWAP_SELF : SWAP_ROUTER, much = i ? SWAP_ALL : n, least = end ? min : 0n, tokens = [g.hops[0].a, ...g.hops.map(x => x.b)];
    if (g.type === "v4") {             // pay in, swap all of it from pool to pool, take out all that came of it
      const path = g.hops.map(x => [x.b, x.param, x.ts, ZERO, new Uint8Array()]);
      commands.push(0x10);
      inputs.push(encode(["bytes", "bytes[]"], [Uint8Array.of(0x0b, 0x07, 0x0e), [encode(["address", "uint256", "bool"], [tokens[0], much, false]), encode([V4_SWAP], [[tokens[0], path, [], 0n, least]]),
        encode(["address", "address", "uint256"], [tokens.at(-1), who, 0n])]]));
      return;
    }
    const [types, values] = [tail.map(x => x[0]), tail.map(x => x[1])];
    if (g.type === "v2") { commands.push(0x08); inputs.push(encode(["address", "uint256", "uint256", "address[]", "bool", ...types], [who, much, least, tokens, false, ...values])); return; }
    const path = join(...tokens.flatMap((t, k) => k ? [g.type === "pool" ? Uint8Array.of(g.hops[k - 1].param) : word3(g.hops[k - 1].param), bytes(t)] : [bytes(t)]));
    commands.push(g.type === "pool" ? 0x08 : 0x00);
    inputs.push(encode(["address", "uint256", "uint256", "bytes", "bool", ...types], [who, much, least, path, false, ...values]));
  });
  if (wrapOut) { commands.push(0x0c); inputs.push(encode(["address", "uint256"], [SWAP_SELF, min])); }
  const data = callData("execute(bytes,bytes[],uint256)", Uint8Array.from(commands), inputs, BigInt(deadline));
  return from.native && wrapped ? [call(router, n, data)] : [tokenCall(from.native ? cfg.native : from.address, router, n, from.decimals), call(router, 0n, data)];
}

/** A swap of this wallet, read back out of a request: {venue, router, pay: {token, n}, get: {token, min}, steps}, with null as the token for coins. Only a request of exactly
    the shape that swapCalls makes counts, so that nothing in it goes elsewhere: a transfer of the token to the router, or coins with the call, steps that hand on exactly
    what the one before gave, and everything back to this account. Refills of the wallet's gas account may follow. null otherwise, and then the review shows each action
    on its own. */
function swapOf(r) {
  if (r.kind !== "spend") return null;
  const calls = r.calls.filter((c, i) => !i || !refills(c, r.account)), [a, b] = calls, cfg = swapsOf(r.chain);
  if (!cfg || calls.length > 2) return null;
  const main = b ?? a, s = readSwap(main, r.chain), sent = b ? transfers([a]) : null;
  if (!s || BigInt(main.value) && b) return null;
  const [token, n] = sent ? [...sent][0] ?? [] : [null, BigInt(main.value)];
  if (sent && (sent.size !== 1 || !n || bytes(a.data).length !== 68 || BigInt(a.value) || !same(hx(bytes(a.data).slice(16, 36)), main.target))) return null;
  if (!sent && (!n || !cfg.wrapped)) return null;
  const here_ = x => same(x, SWAP_SELF) || same(x, r.account), steps = s.steps, [head] = steps, last = steps.at(-1), coinToken = cfg.native ?? null;
  const takes = x => x.kind === "wrap" ? ZERO : x.kind === "unwrap" ? cfg.wrapped : x.tokens[0], gives = x => x.kind === "wrap" ? cfg.wrapped : x.kind === "unwrap" ? ZERO : x.tokens.at(-1);
  if (steps.some((x, i) => i < steps.length - 1 ? !same(x.to, SWAP_ROUTER) : !here_(x.to))) return null;
  if (head.n !== n || !same(takes(head), sent ? token : ZERO)) return null;
  if (steps.slice(1).some((x, i) => x.kind === "wrap" || x.kind === "swap" && x.n !== (i === 0 && head.kind === "wrap" ? n : SWAP_ALL)) || steps.slice(0, -1).some(x => x.kind === "unwrap")) return null;
  if (steps.some((x, i) => i && !same(gives(steps[i - 1]), takes(x)))) return null;
  const out = gives(last), min = last.kind === "swap" ? last.min : last.kind === "unwrap" ? last.n : n;
  const coin_ = t => isCoin(t) || coinToken && same(t, coinToken) ? null : t;
  return {venue: s.venue, router: checksum(main.target), deadline: s.deadline, steps, pay: {token: sent ? coin_(token) : null, n}, get: {token: coin_(out), min}};
}

// ------------------------------------------------------------------- tokens

/** A side of a swap: the network's coin, or a token, as {native, address, symbol, decimals, name}. */
const coinSide = net => ({native: true, address: null, symbol: net.coin, decimals: 18, name: net.name});
const tokenSide = a => ({native: false, address: checksum(a.address), symbol: a.symbol, decimals: a.decimals, name: a.name ?? a.symbol});
const poolToken = (cfg, t) => t.native ? cfg.wrapped ?? cfg.native : t.address;
/** What a token is called, for this wallet: from its own list or from the network's list in the page. Never from the token alone, which can call itself anything. 0x0 is the coin. */
function knownToken(net, address, token) {
  if (!token || isCoin(token)) return coinSide(net);
  const a = assetsOf(net, address).find(x => x.kind === "erc20" && same(x.address, token)), listed = (swapsOf(net.id)?.tokens ?? []).find(([, t]) => same(t, token));
  return listed ? {native: false, address: checksum(token), symbol: listed[0], decimals: listed[2], name: listed[0], from: "page"} : a ? {...tokenSide(a), from: "mine"}
    : net.wl1 && same(token, net.wl1) ? {native: false, address: checksum(token), symbol: "wL1", decimals: 18, name: "wL1", from: "page"} : null;
}
/** The tokens to choose from: the coin, the wallet's own tokens, then those that the page lists for this network. */
function swapTokens(net, address) {
  const cfg = swapsOf(net.id), list = [coinSide(net)], seen = t => list.some(x => !x.native && same(x.address, t)) || cfg.native && same(cfg.native, t);
  for (const a of assetsOf(net, address)) if (a.kind === "erc20" && a.decimals > 0 && !seen(a.address)) list.push({...tokenSide(a), mine: true});
  for (const [symbol, token, decimals] of [...cfg.tokens, ...(net.wl1 ? [["wL1", net.wl1, 18]] : [])]) if (!seen(token)) list.push({native: false, address: checksum(token), symbol, decimals, name: symbol, listed: true});
  return list;
}
const sidePicture = (net, t) => t.native ? coin(net) : pictureOf(net, {address: t.address, symbol: t.symbol});
const sideHeld = (net, address, t) => heldNow(net, address, t.native ? null : {kind: "erc20", address: t.address});
/** Dollars on both sides, as the page lists them for this network: such a pair moves little. */
const DOLLARS = new Set(["USDC", "USDT", "DAI", "USDS", "FDUSD", "USD1", "PYUSD", "USDbC", "USDC.e", "USDT0", "USDe"]);
const dollar = (net, t) => !t.native && knownToken(net, null, t.address)?.from === "page" && DOLLARS.has(knownToken(net, null, t.address).symbol);

/** A stacked sheet to choose a token from, or to paste the address of any other one. Gives the token, or null. Without an address it shows no balances. */
function pickToken(net, address, title) {
  return new Promise(done => {
    let chosen = null;
    sheetFlow(title, async s => {
      s.onclose = () => done(chosen);
      const all = swapTokens(net, address), list = h("div", {}), search = textInput({placeholder: "Name, or the address of a token", "aria-label": "Search", autofocus: true}), held = new Map();
      const take = t => { chosen = t; s.close(); };
      const draw = () => {
        const q = search.value.trim(), word = plainName(q), found = all.filter(t => !word || plainName(t.symbol).includes(word) || plainName(t.name).includes(word) || !t.native && t.address.toLowerCase() === q.toLowerCase());
        let paste = null;
        if (/^0x[0-9a-fA-F]{40}$/.test(q) && !found.length) paste = {icon: "plus", label: "Use this token", small: mono(brief(checksum(q))), run: () => flow(async () => {
          const a = await aboutContract(net, parseAddress(q));
          if (a.kind !== "erc20" || !a.decimals) throw new Stop("This is not a token with decimals, so it cannot be swapped here.");
          take({...tokenSide(a), pasted: true});
        })};
        put(list, rows([...found.map(t => ({picture: sidePicture(net, t), label: t.symbol, small: t.native ? t.name : `${t.name === t.symbol ? "" : `${t.name}, `}${brief(t.address)}`,
          value: held.has(t.native ? "coin" : t.address) ? short(held.get(t.native ? "coin" : t.address), t.decimals) : "", run: () => take(t)})), paste]),
          !found.length && !paste ? quiet("No token in the list has this name. Paste the address of its contract.") : null, quiet("Anybody can copy a name. A token that you paste is shown with its address in the review."));
      };
      search.addEventListener("input", draw);
      draw();
      if (address) Promise.all(all.map(t => sideHeld(net, address, t).then(n => held.set(t.native ? "coin" : t.address, n), () => {}))).then(() => { if (!s.gone) draw(); });
      return s.step({body: [h("div", {class: "field"}, search), list], main: null});
    });
  });
}

// ------------------------------------------------------------------- the page

/** Slippage in basis points. Auto is 0: 0.1% between dollars, 0.5% otherwise. */
const SLIPPAGE = [[0, "Auto"], [10, "0.1%"], [50, "0.5%"], [100, "1%"], [300, "3%"]];
/** The words for the pools of a route: "Uniswap v4 · 0.05%", or "Aerodrome · USDC → WETH → AERO". */
function routeWords(net, address, route) {
  if (!route.hops.length) return `${route.venue.name} · ${route.wrap ? "wrap" : "unwrap"}`;
  const one = x => x.type === "v4" || x.type === "v3" ? `${x.type} · ${amount(x.param, 4)}%` : x.type === "v2" ? "v2" : x.type === "pool" ? (x.param ? "stable pool" : "volatile pool") : `concentrated · ${x.param & 0x7ffff}`;
  if (route.hops.length === 1) return `${route.venue.name} ${one(route.hops[0])}`;
  const name = t => knownToken(net, address, t)?.symbol ?? brief(t);
  return `${route.venue.name} · ${[route.hops[0].a, ...route.hops.map(x => x.b)].map(name).join(" → ")}`;
}
/** The exchanges of a network in a few words: "Uniswap, PancakeSwap and Aerodrome". */
const venueNames = cfg => { const n = cfg.venues.map(v => v.name); return n.length > 1 ? `${n.slice(0, -1).join(", ")} and ${n.at(-1)}` : n[0]; };

/** Where a swap starts from: the home screen and a token's sheet open the page with one side chosen. */
const swapSheet = (want = {}) => { state.swap = want; go("swap"); };

/** The swap page. It shows prices without a wallet too. A network without an exchange hands over to Base, where wL1 has its pools; the page says so. */
function swapView() {
  let net = here(), cfg = swapsOf(net.id);
  const want = state.swap ?? {}, moved = !cfg && !want.stay ? net : null;
  state.swap = null;
  const base = D.networks.find(n => n.id === 8453 && n.swap);
  if (moved && base && !offlineNow()) { queueMicrotask(() => { state.swap = {from_: moved.id}; switchTo(base.id); }); return {el: h("div", {class: "narrow"}, h("h1", {}, "Swap")), update() {}}; }
  const el = h("div", {class: "narrow swap"}), cameFrom = want.from_ ? netOf(want.from_) : null;
  if (!cfg) {
    const there = D.networks.filter(n => n.swap && !n.test);
    put(el, h("h1", {}, "Swap"), note("", strong(`There is no exchange on ${net.name} in this wallet.`), `Swaps work on ${there.map(n => n.name).join(", ")}.`), base ? button("Swap on Base", () => switchTo(base.id), {class: "main"}) : null);
    return {el, update() {}};
  }
  const all = () => swapTokens(net, me()?.address ?? null), wl1 = net.wl1 ? all().find(t => !t.native && same(t.address, net.wl1)) : null, usdc = all().find(t => t.symbol === "USDC");
  let from = want.from ? tokenSide(want.from) : coinSide(net), to = want.to ?? (cameFrom?.id === 29 && wl1 ? wl1 : !from.native ? coinSide(net) : usdc ?? all().find(t => !t.native) ?? null);
  let slip = SLIPPAGE.some(([v]) => v === store.data.slippage) ? store.data.slippage : 0, route = null, found = null, impact = null, problem = null, refused = null, busy = false, seq = 0, timer = 0, owner = null, options = null;

  const much = textInput({inputmode: "decimal", placeholder: "0", id: "swap-amount", value: want.n ? amount(want.n, from.decimals).replaceAll(",", "") : ""});
  const payPick = h("button", {type: "button", class: "pickt"}), getPick = h("button", {type: "button", class: "pickt"});
  const payHave = h("small", {}), getHave = h("small", {}), out = h("output", {class: "got", for: "swap-amount", "aria-live": "polite"}, "0");
  const rate = h("div", {class: "rate"}), more = h("div", {}), alert_ = h("div", {}), opts = h("div", {}), act_ = h("div", {class: "stack tight"});
  const max = textLink("Max", () => flow(async () => { const w = me(); if (!w) throw new Stop("Create or open a wallet first."); const n = await sideHeld(net, w.address, from); much.value = amount(await most(from, n), from.decimals).replaceAll(",", ""); changed(0); }));
  const flip = round("swap", "Switch the two tokens", () => { if (!to) return; [from, to] = [to, from]; if (found?.out) much.value = amount(found.out, from.decimals).replaceAll(",", ""); changed(0); }, {class: "flip"});
  payPick.onclick = () => pickToken(net, me()?.address ?? null, "Pay with").then(t => { if (!t) return; if (to && sameSide(t, to)) to = from; from = t; changed(0); });
  getPick.onclick = () => pickToken(net, me()?.address ?? null, "Get").then(t => { if (!t) return; if (sameSide(t, from)) from = to ?? coinSide(net); to = t; changed(0); });
  much.addEventListener("input", () => changed());
  much.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); review(); } });
  const slipping = segments("Slippage", SLIPPAGE, slip, v => { slip = v; refused = null; store.save(d => { d.slippage = v; }); draw(); });
  const reviewButton = h("button", {type: "button", id: "review", class: "btn main", onclick: () => review()}, "Review swap");

  function sameSide(a, b) { return a && b && a.native === b.native && (a.native || same(a.address, b.address)); }
  /** The slippage that counts: the one chosen, or for Auto 0.1% between dollars and 0.5% otherwise. */
  const slipNow = () => slip || (dollar(net, from) && to && dollar(net, to) ? 10 : 50);
  /** The service fee as the review will take it, from what the network says now. The same words as in the form for sending. */
  const feeOf = n => { let way = "auto"; try { way = options?.way() ?? "auto"; } catch { /* nothing chosen */ } return feeSentence(net, from.native ? null : {kind: "erc20", ...from}, n, way, guarded(), options); };
  const guarded = () => { const w = me(); return facts(net).status?.guarded ?? w?.identity.chains[net.id]?.guarded; };
  /** What the service fee takes of this token on top of n of it, as the review will take it. The same as in the form for sending. */
  async function quote(t) {
    const {rate: r, price, token} = await accountOn(me(), net).quote(guarded()), way = options?.way() ?? "auto";
    return {rate: r, price, way, own: Boolean(price && !t.native && same(t.address, token))};
  }
  async function onTop(t, n) {
    const {rate: r, price, way, own} = await quote(t), share = shareOf(n, r);
    if (way === "price") return own ? price : 0n;
    return way === "auto" && own && r && share > price ? price : share;
  }
  async function most(t, have) {
    const {rate: r, price, way, own} = await quote(t), byShare = mostOf(have, r), byPrice = own && have > price ? have - price : 0n;
    if (way === "price") return own ? byPrice : have;
    return way === "auto" && own && r && byPrice > byShare ? byPrice : byShare;
  }
  const amountIn = () => { try { return much.value.trim() ? units(much.value, from.decimals) : null; } catch { return null; } };
  const plainWrap = () => to && from.native !== to.native && cfg.wrapped && same(poolToken(cfg, from), poolToken(cfg, to));

  function changed(soon = 380) {
    clearTimeout(timer);
    route = null; found = null; impact = null; problem = null; refused = null;
    busy = Boolean(amountIn() && to);
    draw();
    if (busy) timer = setTimeout(price, soon);
  }
  async function price() {
    const mine = ++seq, n = amountIn();
    if (!n || !to) return;
    try {
      const venue = cfg.venues.find(v => v.kind === "uniswap") ?? cfg.venues[0];
      const r = plainWrap() ? {venue, hops: [], out: n, wrap: from.native} : await findRoute(net, from, to, n);
      if (mine !== seq) return;
      route = r; found = r ? {n, out: r.out} : null; busy = false;
      if (!refused?.stays) refused = null;                                   // a new price does not bring more of the token
      if (!r) problem = (await liveVenues(net)).length ? `No pool on ${net.name} swaps ${from.symbol} for ${to.symbol}.` : `No exchange of this wallet is on ${net.name} yet.`;
      draw();
      const small = n / 1000n;
      if (r?.hops.length && small >= 1000n) {
        const tiny = await quoteRoute(net, r, small).catch(() => 0n);
        if (mine === seq && tiny) { const bps = 10000n - r.out * small * 10000n / (tiny * n); impact = bps > 0n ? bps : 0n; draw(); }
      }
    } catch (e) { if (mine === seq) { busy = false; problem = explain(e); draw(); } }
  }

  function draw() {
    const w = me(), address = w?.address ?? null;
    const mine = `${w?.address ?? ""}:${Boolean(facts(net).fee)}`;           // the options depend on the wallet and on the service fee that the network says
    if (mine !== owner) {
      owner = mine; options = w ? payOptions(net, w) : null;
      for (const x of [options?.fee, options?.gas]) x?.addEventListener?.("change", () => { refused = null; draw(); });
      put(opts, options ? fold("Options", options.fee, options.gas) : null);
    }
    put(payPick, sidePicture(net, from), h("b", {}, from.symbol), icon("down", "down"));
    put(getPick, ...(to ? [sidePicture(net, to), h("b", {}, to.symbol)] : [h("b", {}, "Choose")]), icon("down", "down"));
    payPick.setAttribute("aria-label", `Token to pay with: ${from.symbol}`);
    getPick.setAttribute("aria-label", `Token to get: ${to?.symbol ?? "Choose"}`);
    max.hidden = !w;
    for (const [t, el_] of [[from, payHave], [to, getHave]]) {
      if (!t || !address) { el_.textContent = ""; continue; }
      const key = t.native ? null : assetsOf(net, address).find(a => a.kind === "erc20" && same(a.address, t.address)), n = t.native ? facts(net).balance : key ? heldOf(net, address, key) : undefined;
      el_.textContent = n === undefined || n === null ? "" : `You have ${short(n, t.decimals)} ${t.symbol}`;
      if (n === undefined) sideHeld(net, address, t).then(x => { if (t === from || t === to) el_.textContent = `You have ${short(x, t.decimals)} ${t.symbol}`; }, () => {});
    }
    out.className = `got${busy ? " wait" : ""}`;
    out.textContent = found ? short(found.out, to.decimals) : busy ? "…" : "0";
    const n = found?.n, gets = found?.out, bps = slipNow(), fee = found && gets ? feeOf(n) : null;
    const each = found && gets ? n * 10n ** BigInt(to.decimals) / gets : 0n, big = each >= 10n ** BigInt(from.decimals);
    put(rate, found && gets ? [h("span", {}, big ? `1 ${to.symbol} = ${short(each, from.decimals)} ${from.symbol}` : `1 ${from.symbol} = ${short(gets * 10n ** BigInt(from.decimals) / n, to.decimals)} ${to.symbol}`),
      h("span", {class: "tag blue"}, routeWords(net, address, route))] : busy ? quiet(`Asking ${venueNames(cfg)}…`) : null);
    const least = gets ? gets * BigInt(10000 - bps) / 10000n : null, slipWords = slip ? null : h("small", {}, `Auto: ${amount(bps, 2)}%`);
    put(more, factsList([found && gets && ["At least", [`${short(route.hops.length ? least : gets, to.decimals)} ${to.symbol}`, route.hops.length ? h("small", {}, "Less, and nothing happens") : null]],
      fee && ["Service fee", fee], impact !== null && ["Price impact", h("span", {class: impact > 300n ? "bad-text" : ""}, `${impact < 1n ? "less than 0.01" : amount(impact, 2)}%`)],
      ["Slippage", [slipping, slipWords]]]));
    put(alert_, refused ? note("bad", refused.text, refused.max ? h("p", {}, textLink("Swap the most that you can", () => max.click())) : null) : problem ? note("bad", problem) : impact !== null && impact > 500n ? note("bad", strong(`This swap moves the price by ${amount(impact, 2)}%.`), "The pool holds little for this amount. Swap less, or in parts.") : slip >= 300 ? note("warn", "With 3% slippage, a bot can take up to 3% of this swap. Choose less where the price is calm.") : null);
    put(act_, w ? reviewButton : [h("div", {class: "row two"}, button("Create wallet", createWallet, {class: "main"}), button("Restore", restoreWallet)), quiet("Prices show without a wallet. To swap, create one or restore yours.")]);
    reviewButton.disabled = !(found?.out) || busy;
  }

  /** Check the swap once more and make its calls, then review and sign them in a sheet, like every payment. */
  async function review() {
    const w = me();
    if (reviewButton.disabled || !w) return;
    reviewButton.disabled = true;
    refused = null;
    let calls, how, take = to;
    try {
      if (!to) throw new Stop("Choose the token to get.");
      const n = units(much.value, from.decimals), chosen = route;
      if (!chosen || !found || found.n !== n) throw new Stop("Wait for the price.");
      const acc = accountOn(w, net), gets = chosen.hops.length ? await quoteRoute(net, chosen, n) : n;
      if (!gets) throw new Stop("This pool gives nothing for it now. Look for the price again.");
      // the number that a person has looked at decides, so what gets signed never falls further behind it than the slippage allows
      if (gets * 10000n < found.out * BigInt(10000 - slipNow())) throw Object.assign(new Stop("The price has moved by more than your slippage since it was shown. Look at the new one above, then review again."), {moved: true});
      const least = chosen.hops.length ? gets * BigInt(10000 - slipNow()) / 10000n : n, fee = await onTop(from, n), has = await sideHeld(net, w.address, from);
      if (!from.native) { const real = Number(await read(net, from.address, "uint256", "decimals()")); if (real !== from.decimals) throw new Stop("This token says something else about its decimals now. Choose it again."); }
      if (has < n + fee) throw Object.assign(new Stop(`The wallet has ${short(has, from.decimals)} ${from.symbol}${has < n ? "" : ", and the service fee comes on top"}.`), {max: has > 0n});
      const {deadline} = await acc.quote(guarded());
      calls = swapCalls(net, chosen, from, to, n, least, deadline);
      how = termsFrom({...options.how(), other: ""});
      sheetFlow("Swap", async s => {
        let r;
        try { r = await payment(s, w, acc, calls, how); } catch (e) {
          if (e instanceof Stop && /would fail, so nothing was signed\.$/.test(e.message)) throw new Stop("The router would give less than the least. The price has moved: look at it again, or allow more slippage.");
          throw e;
        }
        afterwards.set(r, () => {
          if (take && !take.native && !assetsOf(net, w.address).some(a => a.kind === "erc20" && same(a.address, take.address))) store.save(d => { (d.assets[assetKey(net, w.address)] ??= []).push({kind: "erc20", address: take.address, name: take.name, symbol: take.symbol, decimals: take.decimals}); });
          lookAssets(net, w.address);
          if (document.contains(el)) { much.value = ""; changed(0); }
        });
        return carryOut(s, walletAt(w.address), acc, r);
      });
    } catch (e) {
      noteDown(e);
      if (e.moved) changed(0);                                               // asks for the new price, which comes a moment later
      refused = {text: explain(e), stays: e.moved || e.max !== undefined, max: e.max};
    }
    draw();
  }

  put(el, h("div", {class: "title"}, h("h1", {}, "Swap"), h("span", {class: "tag"}, net.name)),
    cameFrom ? note("", strong(`${cameFrom.name} has no exchange, so this swap is on Base.`), cameFrom.id === 29 ? "wL1, which is L1 on other networks, has its pools here. " : "", textLink(`Back to ${cameFrom.name}`, () => { state.swap = {stay: true}; switchTo(cameFrom.id); })) : null,
    h("div", {class: "swapbox"}, h("div", {class: "sendbox"}, h("div", {class: "spread"}, h("label", {for: "swap-amount"}, "You pay"), payPick), much, h("div", {class: "spread"}, payHave, max)),
      flip, h("div", {class: "sendbox"}, h("div", {class: "spread"}, h("span", {class: "label"}, "You get"), getPick), out, h("div", {class: "spread"}, getHave))),
    rate, alert_, more, opts, act_, quiet(`The wallet compares pools of ${venueNames(cfg)} on ${net.name}, and takes the best direct way, or one through another token where that gives over 0.05% more, because it costs more gas. Others may give more. The service fee is taken once, of what you pay.`));
  draw();
  changed(0);
  const fresh = setInterval(() => { if (!document.contains(el)) clearInterval(fresh); else if (!busy && found && document.visibilityState === "visible" && !document.querySelector("dialog[open]")) price(); }, 30000);
  if (me()) lookAssets(net, me().address);
  return {el, update: draw};
}

// ------------------------------------------------------------------- review

/** What the service fee takes a share of in a swap, in the form of glance(): what is paid, and what fills the gas account up, which is a transfer of its own.
    null for a token that nobody here knows, because then nobody knows its decimals. */
function swapSums(r, x, fills) {
  const paid = knownToken(netOf(r.chain), r.account, x.pay.token);
  return paid && [{sum: {n: x.pay.n, places: paid.decimals, unit: paid.symbol}, contract: x.pay.token ? checksum(x.pay.token) : null}, ...fills];
}
/** A swap in the review: what goes out, the least that comes back, and where. All of it comes from the bytes that get signed. Names come from this wallet's list or the page's. */
function swapReview(r, x, facts_, after, all) {
  const net = netOf(r.chain), say = (token, n, least) => {
    const t = knownToken(net, r.account, token);
    return t ? `${least ? "at least " : ""}${least ? short(n, t.decimals) : amount(n, t.decimals)} ${t.symbol}` : `${least ? "at least " : ""}${amount(n, 0)} base units of ${brief(token)}`;
  };
  const tokenRow = (label, token) => { if (!token) return null; const t = knownToken(net, r.account, token); return [t ? `${t.symbol} contract` : label, t?.from === "page" ? mono(brief(checksum(token))) : [twoLines(checksum(token)), t ? null : h("small", {}, "Not in your list. Anybody can copy a name.")]]; };
  const route = {venue: x.venue, hops: x.steps.filter(s => s.kind === "swap").flatMap(s => s.params.map((p, i) => ({type: s.type, param: s.type === "v4" ? p[0] : p, ts: s.type === "v4" ? p[1] : undefined, a: s.tokens[i], b: s.tokens[i + 1]}))), wrap: x.steps[0].kind === "wrap"};
  const rows_ = facts_.filter(f => f && f[0] !== "Valid"), gets = knownToken(net, r.account, x.get.token);
  return h("div", {class: "review"}, h("div", {class: "swapcard"}, h("div", {}, h("small", {}, "You pay"), h("strong", {}, say(x.pay.token, x.pay.n))), icon("down", "arrow"),
    h("div", {}, h("small", {}, "You get"), h("strong", {}, say(x.get.token, x.get.min, true)))), after,
  factsList([["Exchange", routeWords(net, r.account, route)], gets && ["At least", `${amount(x.get.min, gets.decimals)} ${gets.symbol}`], ["Router", twoLines(x.router)], tokenRow("Token paid", x.pay.token), tokenRow("Token got", x.get.token), ...rows_,
    facts_.some(f => f && f[0] === "Valid") && ["Valid", `until ${dateOf(BigInt(r.deadline) < BigInt(x.deadline) ? r.deadline : x.deadline)}`]]), all);
}
