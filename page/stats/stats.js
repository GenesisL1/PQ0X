// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// How many wallets each network has, and what they hold together. The networks say all of it themselves, to this page. The website has a page of its own for it, stats.html, and the
// wallet shows the same under More, Stats.

// A network counts for every contract how many others it has created, beginning with 1 for the contract itself. PQ0X has created its signature checker, and since then one contract for
// each wallet. So one short question gives the exact number of wallets. Nodes that remember old blocks also give the number of then. That leads to the blocks where wallets were
// activated without a look at all the others, and the logs there name them.

/** How many blocks one question for logs covers. Every node has a limit of its own, mostly one of these. */
const SPANS = [50000, 10000, 5000, 2000, 1000, 500, 100, 10, 1];
/** What CoinGecko calls the tokens. page/networks.json has its names of the coins. */
const QUOTED = {wL1: "genesisl1", WETH: "ethereum", ETH: "ethereum", "WETH.e": "ethereum", USDC: "usd-coin", USDT: "tether", DAI: "dai", EURC: "euro-coin", FDUSD: "first-digital-usd", WBTC: "wrapped-bitcoin", cbBTC: "coinbase-wrapped-btc", BTCB: "binance-bitcoin",
  AERO: "aerodrome-finance", CAKE: "pancakeswap-token", ARB: "arbitrum", OP: "optimism", WBNB: "binancecoin", WPOL: "polygon-ecosystem-token", WAVAX: "avalanche-2", WMON: "monad"};
/** What counts as funds: the coin of a network, and the tokens that the wallet knows by itself. */
const fundsOn = net => [{symbol: net.coin, decimals: 18, quote: net.price}, ...[...(net.swap?.tokens ?? []), ...(net.wl1 ? [["wL1", net.wl1, 18]] : [])].map(([symbol, address, decimals]) => ({symbol, address, decimals, quote: QUOTED[symbol]}))];

/** What this page knows about one network. `count` is the number of wallets there, null without PQ0X. `found` has those that the page could name, with their blocks, and `held` what each of them has, all of it
    at the same `block`. The page asked at `tried`, and the network gave its number at `time`, which was the one in block `counted`, and the holdings at `read`. So whatever is older than `tried` is from before. `listed` came from a list. The search goes from block `first` to block `upTo` for all that are not `known` yet, and `start` is the first block of all. `way` says which node is asked and how, `span` how many blocks
    one question covers, and `todo` are the parts that are left: the blocks a to b, and how many wallets there were before the first one and after the last one. */
const blank = () => ({count: null, found: new Map(), held: new Map(), listed: new Set(), known: new Set(), start: 0, first: 0, upTo: 0, way: 0, span: 0, todo: [], asked: 0, busy: false, why: null, tried: 0, time: 0, counted: 0, block: 0, read: 0});
const tallies = new Map();
function tallyOf(net, at) {
  const key = `${net.id}:${at}`;
  if (!tallies.has(key)) tallies.set(key, blank());
  return tallies.get(key);
}

/** Begin with the list of wallets that can stand next to a page of the website, stats.json. Then only later blocks have to be looked at. */
async function takeList(at) {
  if (!D.site || !/^https?:$/.test(location.protocol)) return;
  const got = await fetch("stats.json", {cache: "no-cache"}).then(r => r.ok ? r.json() : null).catch(() => null);
  if (!same(got?.at, at)) return;
  for (const [id, x] of Object.entries(got.networks ?? {})) {
    const t = tallyOf({id: Number(id)}, at), list = Array.isArray(x?.wallets) ? x.wallets.filter(w => isAddress(w?.[0]) && Number.isSafeInteger(w[1])) : [];
    if (!t.time && !t.busy && list.length && Number.isSafeInteger(x.to) && x.to > 0) afterList(t, new Map(list.map(([a, b]) => [checksum(a), b])), x.to + 1);
  }
}
/** Begin a search after a list of wallets that ends before block `start`. */
const afterList = (t, found, start) => Object.assign(t, {found, listed: new Set(found.keys()), known: new Set(found.keys()), start, first: start});
/** The same list, made of what this page has found. It has only the networks whose wallets are all there. */
const listNow = at => ({at, networks: Object.fromEntries(networks().map(n => [n.id, tallyOf(n, at)]).filter(([, t]) => t.count && t.found.size >= t.count).map(([id, t]) => [id, {to: t.upTo, wallets: [...t.found]}]))});

const countIn = (net, at, block) => rpc(net, "eth_getTransactionCount", at, block).then(n => Number(n) ? Math.max(0, Number(n) - 2) : null);

/** Find the wallets that are missing, with `more` questions at most. First the nodes that remember old blocks say where to look, one node after the other. What they leave open is looked for block by block,
    from the newest one back. Each of these ways looks at everything that is still open, so it does not matter what an earlier one has missed. */
async function seek(net, at, t, {tell, goOn, more}) {
  const topic = PQ0X.topic("Activated"), most = t.asked + more, nodes = nodesOf(net), ways = [...nodes.map(node => ({node, halves: true})), ...nodes.map(node => ({node}))];
  const open = () => t.found.size < t.count && t.asked < most && goOn();
  let fits = 0;
  const logs = async (node, a, b) => {
    t.asked++;
    for (const l of await rpc(node, "eth_getLogs", {address: at, topics: [topic], fromBlock: qty(a), toBlock: qty(b)})) t.found.set(checksum("0x" + l.topics[1].slice(-40)), Number(l.blockNumber));
  };
  /** How many wallets there were after a block. null if this node does not know. */
  const then = async (node, block) => { t.asked++; return countIn(node, at, qty(block)).then(n => n ?? 0, e => { if (e instanceof NodeError) return null; throw e; }); };
  /** All the wallets of these blocks are there. */
  const whole = x => [...t.found].filter(([a, b]) => b >= x.a && b <= x.b && !t.known.has(a)).length >= x.to - x.from;
  const part = async ({node, halves}, x, size, span) => {
    if (halves && whole(x)) return;
    if (size <= span) return logs(node, x.a, x.b);
    if (halves) {                                  // a half in which no wallet came is left out
      const mid = x.a + Math.floor(size / 2) - 1, n = Math.min(x.to, Math.max(x.from, await then(node, mid) ?? x.from));
      if (n > x.from) t.todo.push({a: x.a, b: mid, from: x.from, to: n});
      if (n < x.to) t.todo.push({a: mid + 1, b: x.b, from: n, to: x.to});
      return;
    }
    const cuts = [];                               // four pieces at once, as soon as one of this size was all right
    for (let b = x.b; b >= x.a && cuts.length < (fits === span ? 4 : 1); b -= span) cuts.push([Math.max(x.a, b - span + 1), b]);
    await Promise.all(cuts.map(c => logs(node, ...c)));
    fits = span;
    if (cuts.at(-1)[0] > x.a) t.todo.push({...x, b: cuts.at(-1)[0] - 1});
  };
  for (; open() && t.way < ways.length; t.way++, t.todo = [], t.span = 0) {
    const way = ways[t.way];
    let busy = 0, over = null;
    if (!t.todo.length) {
      if (way.halves && t.upTo - t.first > 20000 && await then(way.node, t.upTo - 20000).catch(refused) === null) continue;      // this node has no memory
      t.todo.push({a: t.first, b: t.upTo, from: t.known.size, to: t.count});
    }
    const run = async () => {
      while (!over && open() && (t.todo.length || busy)) {
        const x = t.todo.pop();
        if (!x) { await wait(25); continue; }
        const size = x.b - x.a + 1, span = SPANS[t.span];
        busy++;
        try { await part(way, x, size, span); } catch (e) {
          refused(e);
          t.todo.push(x);
          if (!(e instanceof NodeError) || span === 1) over ??= e;
          else while (t.span < SPANS.length - 1 && SPANS[t.span] >= Math.min(size, span)) t.span++;
        }
        busy--;
        tell();
      }
    };
    await Promise.all([run(), run(), run(), run()]);
    if (!over && !open() && t.todo.length) break;  // enough for now. The next time it goes on here
  }
  if (t.found.size < t.count && t.way < ways.length) return;
  t.way = 0; t.todo = []; t.span = 0;
  if (t.found.size < t.count) throw new Stop(`No node of ${net.name} shows where the other wallets are.`);
}

/** What each wallet has: its coins and tokens, its level, whether it is frozen, and its counters. Many wallets are one question, as long as the answer has 24,576 bytes at most: a network takes the question for a
    new contract, and none can be larger. All of these questions are about the same block, so that nothing counts twice that goes from one wallet to another meanwhile, and the answers count together or not at all.
    That block is `top`, or an earlier one where the node does not know it, but never one from before the newest of these wallets: it was not there yet, and what it holds now was somewhere else. */
async function weigh(net, t, top) {
  const newest = [...t.found.values()].reduce((a, b) => Math.max(a, b), 1), last = Math.max(top, newest);
  const tokens = fundsOn(net).slice(1).map(x => x.address), width = 5 + tokens.length, all = [...t.found.keys()], unknown_ = (1n << 256n) - 1n, most = Math.floor(24576 / 32 / width);
  const place = a => join(new Uint8Array(12), bytes(a)), one = (list, block) => rpc(net, "eth_call", {data: hx(join(bytes(D.look), X.word(list.length), ...list.map(place), ...tokens.map(place)))}, qty(block)).then(bytes);
  const ask = async (list, block, held) => {
    let got;
    try { got = await one(list, block); } catch (e) {
      if (!(e instanceof NodeError) || list.length < 2) throw e;
      await one(list.slice(0, 1), block);                                                    // does it know this block at all? Then these were too many at once
      const half = list.length >> 1;
      await ask(list.slice(0, half), block, held);
      return ask(list.slice(half), block, held);
    }
    if (got.length !== 32 * width * list.length) throw new Stop(`${host(net.node)} gave no usable answer.`);
    list.forEach((a, i) => {
      const [coins_, guarded, frozen, epoch, nonce, ...rest] = Array.from({length: width}, (_, n) => X.number(got.subarray(32 * (width * i + n), 32 * (width * i + n + 1))));
      held.set(a, {guarded: guarded > 0n, frozen: frozen > 0n, epoch: Number(epoch), nonce: Number(nonce), funds: [coins_, ...rest.map(n => n === unknown_ ? null : n)]});
    });
    return null;
  };
  for (let turn = 1, block = last; ; turn++) {
    const held = new Map(), queue = [];
    for (let i = 0; i < all.length; i += most) queue.push(all.slice(i, i + most));
    const next = async () => { try { while (queue.length) await ask(queue.shift(), block, held); } catch (e) { queue.length = 0; throw e; } };
    try { await Promise.all([next(), next(), next()]); return Object.assign(t, {held, block, read: Date.now()}); } catch (e) {
      if (turn > 2 || !(e instanceof NodeError)) throw e;
      await wait(1500 * turn);                                                               // of several machines behind one address, one can be some blocks behind the others
      block = Math.min(last, Math.max(newest, Number(await rpc(net, "eth_blockNumber")) - (turn > 1 ? 30 : 3)));
    }
  }
}

/** Ask a network for everything, or for what is new since the last time. `tell` hears whenever there is more to show, and `goOn` says whether somebody still looks at it. */
async function tally(net, at, t, {tell = () => {}, goOn = () => true, more = 300} = {}) {
  if (t.busy) return;
  Object.assign(t, {busy: true, why: null, tried: Date.now()});
  tell();
  try {
    const top = Math.max(t.upTo, Number(await rpc(net, "eth_blockNumber")));
    let counted = top, count = await countIn(net, at, qty(top)).catch(e => { if (e instanceof NodeError) { counted = 0; return countIn(net, at, "latest"); } throw e; });
    if (count !== null && count < t.listed.size) Object.assign(t, blank(), {busy: true, tried: t.tried});       // the list next to this page is about something else
    if (count !== null && count < t.count) [count, counted] = [t.count, t.counted];           // it never goes down, so this machine is some blocks behind the one that answered before
    if (t.todo.length) { if (count > t.count && top > t.upTo) t.todo.push({a: t.upTo + 1, b: top, from: t.count, to: count}); }                                                       // an unfinished search has more to do
    else if (count > t.found.size && t.upTo && t.found.size >= t.count) Object.assign(t, {first: Math.max(t.start, t.upTo - 20), known: new Set(t.found.keys())});    // only what is new, and a little of the last part once more: some nodes behind one address are slower than others
    if (count > t.found.size && !t.first) t.start = t.first = await dayOne(net, top);
    Object.assign(t, {count, counted, upTo: top, time: Date.now()});
    tell();
    let why = null;
    if (count > t.found.size) await seek(net, at, t, {tell, goOn, more}).catch(e => { why = e; Object.assign(t, {first: t.start, known: new Set(t.listed)}); });          // the next time from the start
    if (t.found.size && goOn()) await weigh(net, t, Date.now() - t.time < 10000 ? top : Number(await rpc(net, "eth_blockNumber")));       // after a long search `top` is a block that many nodes have forgotten
    if (why) throw why;
  } catch (e) { noteDown(e); t.why = plain(e); }
  t.busy = false;
  tell();
}

/** What the wallets of a network hold together, in the order of fundsOn(). `of` is the number of wallets that are in it, and `gap` says that the token did not answer for the others. `n` is null if it did not answer
    for any. null as long as the page does not know any of them. */
const sumOf = (net, t) => t.held.size ? fundsOn(net).map((x, i) => { const all = [...t.held.values()].map(w => w.funds[i]), good = all.filter(m => m !== null); return {...x, n: good.length ? good.reduce((n, m) => n + m, 0n) : null, of: good.length, gap: good.length < all.length}; }) : null;

// ------------------------------------------------------------------ dollars

/** Prices from CoinGecko, each with the time that it gives for it: {id: {usd, time}}. What has no price is not in it. */
async function pricesOf(names) {
  const ids = [...new Set(names.filter(Boolean))].sort();
  const got = ids.length ? await fetch(`https://api.coingecko.com/api/v3/simple/price?ids=${ids.join(",")}&vs_currencies=usd&include_last_updated_at=true`, {referrerPolicy: "no-referrer", credentials: "omit"}).then(r => r.json()).catch(() => null) : null;
  return Object.fromEntries(ids.filter(id => Number.isFinite(got?.[id]?.usd)).map(id => [id, {usd: got[id].usd, time: 1000 * (Number(got[id].last_updated_at) || Date.now() / 1000)}]));
}
let quotes = null;
/** Prices of everything that wallets hold, once somebody has asked for them. The old ones go first, so that they never stand next to new amounts. */
async function askQuotes(list) {
  quotes = null;
  const got = await pricesOf(list.flatMap(net => fundsOn(net).map(x => x.quote)));
  if (!Object.keys(got).length) throw new Stop("CoinGecko gave no prices. Try again in a minute.");
  quotes = got;
}
/** The worth of these amounts in dollars, as far as there are prices, and the names of those that have none. */
const worthOf = list => ({usd: list.reduce((n, x) => n + (x.n && quotes?.[x.quote] ? Number(x.n) / 10 ** x.decimals * quotes[x.quote].usd : 0), 0), lacks: list.filter(x => x.n && !quotes?.[x.quote]).map(x => x.symbol)});
/** The same in words. What lacks a price, and whatever else is missing (`more`), makes the sum higher and never lower. */
const worthText = ({usd, lacks}, more = false) => (more ||= lacks.length > 0) && !usd ? "Not known" : `${more ? "At least " : ""}${dollars(usd)}`;
const dollars = v => v >= 1000 ? `$${amount(Math.round(v), 0)}` : v >= .01 ? `$${v.toFixed(2)}` : v > 0 ? "less than 1 cent" : "$0";

// ----------------------------------------------------------------- the page

const manyWallets = n => `${amount(n, 0)} wallet${n === 1 ? "" : "s"}`, inARow = names => names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names.join("");
/** All networks in one table. `at` is the address of PQ0X, and every version of the contract has its own wallets, so the page and its files name both. `single` gives what the sheet of a network has about its single wallets. Only the wallet page has that. */
function statsView({at, single = () => null}) {
  const box = h("div", {class: "stack wide"}), tiles = h("div", {class: "tiles"}), body = h("tbody", {}), rest = quiet(), table = h("table", {class: "tally"}, h("thead", {}, h("tr", {}, h("th", {scope: "col"}, "Network"), h("th", {scope: "col", class: "n"}, "Wallets"), h("th", {scope: "col", class: "n"}, "Funds"))), body), said = h("div", {class: "stack", role: "status"}), nets = networks().filter(n => n.node), sums = nets.filter(n => !n.test), t = net => tallyOf(net, at);
  let waits = false, pricing = false;
  const tell = () => { if (!waits) { waits = true; requestAnimationFrame(() => { waits = false; update(); }); } }, goOn = () => box.isConnected;
  const asked = n => Boolean(t(n).time || t(n).why), silent = n => t(n).count === null && Boolean(t(n).why), there = n => t(n).count !== null;
  /** The last question has brought nothing new, so the number of wallets, or what they hold, is from before. Gives the time of that, or null. */
  const oldCount = n => there(n) && !t(n).busy && t(n).time < t(n).tried ? t(n).time : null, oldFunds = n => t(n).held.size && !t(n).busy && t(n).read < t(n).tried ? t(n).read : null;
  /** Ask the networks, six at a time, with `more` questions to each one at most. */
  async function ask(list = nets, more = 300) {
    const queue = [...list], next = async () => { while (queue.length && goOn()) { const n = queue.shift(); await tally(n, at, t(n), {tell, goOn, more}); } };
    await Promise.all([next(), next(), next(), next(), next(), next()]);
  }
  async function price() { pricing = true; const done = askQuotes(sums); update(); try { await done; } finally { pricing = false; update(); } }
  const head = round("refresh", "Ask the networks again", () => flow(() => Promise.all([ask(), quotes ? price() : null])));                                                                // new amounts take new prices
  const priced = textLink("In dollars", () => flow(price));
  /** The page has not found all wallets of a network yet, or it has, and does not know what all of them hold. */
  const unfound = n => there(n) && t(n).found.size < t(n).count, unread = n => there(n) && !unfound(n) && t(n).held.size < t(n).count;
  /** What the wallets of a network hold: its coin, the worth of everything, the tokens, and how many wallets the page still looks for. */
  function funds(net) {
    const x = t(net), sum = sumOf(net, x), tokens = (sum ?? []).slice(1).filter(y => y.n), gaps = (sum ?? []).filter(y => y.gap).map(y => y.symbol);
    if (silent(net)) return h("span", {class: "faint"}, "No answer");
    return [sum ? h("b", {}, `${short(sum[0].n)} ${net.coin}`) : h("span", {class: "faint"}, !x.count ? "Nothing yet" : x.busy ? "Reading…" : "Not known"), sum && quotes && !net.test ? h("small", {}, worthText(worthOf(sum), gaps.length)) : null,
      tokens.length ? h("small", {}, tokens.map(y => `${short(y.n, y.decimals)} ${y.symbol}`).join(", ")) : null, gaps.length ? h("small", {}, `${inARow(gaps)}: no answer`) : null,
      x.held.size < x.count ? h("small", {}, x.busy || !sum && unfound(net) ? `found ${amount(x.found.size, 0)} of ${manyWallets(x.count)}` : sum ? `in ${amount(x.held.size, 0)} of ${manyWallets(x.count)}` : "The node did not say", x.busy ? null : [". ", textLink("Go on", () => flow(() => ask([net], 1500)))]) : null,
      oldFunds(net) ? h("small", {class: "old"}, `As of ${timeOf(oldFunds(net))}`) : null];
  }
  const about_ = net => sheetFlow(netName(net), async s => {
    const x = t(net), all = [...x.held.values()], sum = sumOf(net, x), many = test => amount(all.filter(test).length, 0), old = oldFunds(net) ?? oldCount(net);
    s.show(x.why ? note("warn", strong(silent(net) ? "No answer." : old ? "No new answer." : "Something is missing."), x.why, old ? ` The numbers here are from ${timeOf(old)}.` : "") : null, factsList([["Wallets", there(net) ? amount(x.count, 0) : "Not known"],
      ...(sum ? [all.length < x.count && ["Found by this page", amount(all.length, 0)], ["With funds", `${all.some(w => w.funds.includes(null) && !w.funds.some(Boolean)) ? "At least " : ""}${many(w => w.funds.some(Boolean))}`], ["Security level High", many(w => w.guarded)], ["Frozen", many(w => w.frozen)],
        ...sum.filter((y, i) => y.n || y.gap || !i).map(y => [y.symbol, [y.n === null ? "No answer" : `${y.gap ? "At least " : ""}${amount(y.n, y.decimals)}`, quotes && y.n && !net.test ? h("small", {}, quotes[y.quote] ? dollars(worthOf([y]).usd) : "No price") : null]])] : []),
      ["PQ0X contract", twoLines(at)], ["Node", host(net.node)], x.counted && x.counted !== x.block && ["Counted in block", amount(x.counted, 0)], x.held.size ? ["Read in block", [amount(x.block, 0), h("small", {}, timeOf(x.read))]] : null]), single(net, x, at), net.explorer ? h("p", {class: "row mid links"}, out(exploreAddress(net, at), "Look at it in an explorer")) : null);
  });
  function update() {
    const known_ = sums.filter(there), wallets = known_.reduce((n, x) => n + t(x).count, 0), first = !nets.some(asked), mute = sums.filter(silent), wait_ = nets.some(n => !asked(n)), blind = mute.length === sums.length;                                                       // nobody has said anything
    const all = new Map(sums.map(n => [n.id, sumOf(n, t(n)) ?? []])), worth = new Map(sums.map(n => [n.id, worthOf(all.get(n.id))])), rank = n => (quotes && !n.test && worth.get(n.id).usd) || (t(n).count ?? -1);
    // Why a sum is not the whole truth. One reason stands right below the number, and all of them stand below the table.
    const names = list => inARow(list.map(netName)), few = list => list.length > 2 ? `${list.length} networks` : names(list), part = known_.filter(unfound), blank_ = known_.filter(unread), lacks = quotes ? [...new Set(sums.flatMap(n => worth.get(n.id).lacks))] : [], gaps = sums.filter(n => all.get(n.id).some(x => x.gap)), late = sums.filter(n => oldFunds(n)), lateCount = sums.filter(n => oldCount(n));
    const asOf = (list, time) => list.length ? `${few(list)}: as of ${timeOf(Math.min(...list.map(time)))}` : null, without = list => list.length ? `Without ${list}` : null, only = list => { const some = list.filter(Boolean); return some.length > 1 ? "Not complete, see below" : some[0] ?? null; };
    const usd = [...worth.values()].reduce((n, x) => n + x.usd, 0), flaws = only([asOf(late, oldFunds), without(inARow(lacks)), without(few(mute)), gaps.length ? "Some tokens gave no answer" : null, part.length ? "Not every wallet is found" : null, blank_.length ? "Not every balance is known" : null]), total = () => worthText({usd, lacks}, mute.length || gaps.length || part.length || blank_.length);
    head.disabled = nets.some(n => t(n).busy);
    const empty = !wallets && !wait_, sumsUp = first ? "…" : blind ? "–" : quotes || empty ? total() : pricing ? "…" : priced;
    put(tiles, [["Wallets", first ? "…" : blind ? "–" : `${mute.length && !wait_ ? "At least " : ""}${amount(wallets, 0)}`, first || blind || wait_ ? null : only([asOf(lateCount, oldCount), without(few(mute))])],
      ["Funds", sumsUp, first || blind || wait_ || !quotes && !empty ? null : flaws], ["Networks", first ? "…" : blind ? "–" : `${known_.length} of ${sums.length}`, first || blind ? null : "have PQ0X"]].map(([a, b, c]) => h("div", {}, h("small", {}, a), h("strong", {}, b), c ? h("small", {class: "old"}, c) : null)));
    put(body, nets.filter(n => there(n) || silent(n)).sort((a, b) => Boolean(a.test) - Boolean(b.test) || rank(b) - rank(a)).map(n => h("tr", {onclick: e => { if (!e.target.closest("button")) about_(n); }},
      h("th", {scope: "row"}, h("button", {type: "button", onclick: () => about_(n)}, coin(n), h("span", {}, netName(n), n.test ? h("small", {}, "Test network") : null))), h("td", {class: "n"}, there(n) ? amount(t(n).count, 0) : h("span", {class: "faint"}, "–")), h("td", {class: "n"}, funds(n)))),
    wait_ ? h("tr", {}, h("td", {colspan: 3, class: "faint"}, "Asking the networks…")) : null);
    table.hidden = save.hidden = !wait_ && !nets.some(n => there(n) || silent(n));
    const none = sums.filter(n => asked(n) && !there(n) && !silent(n)), old = [...new Set([...late, ...lateCount])], times = quotes ? [...new Set(sums.flatMap(n => all.get(n.id).filter(x => x.n && quotes[x.quote]).map(x => quotes[x.quote].time)))] : [], is = list => list.length > 1 ? "are" : "is";
    rest.hidden = wait_ || !none.length;
    rest.textContent = `PQ0X is not on ${names(none)} yet.`;
    put(said, head.disabled || wait_ ? null : [mute.length && `${names(mute)} gave no answer and ${is(mute)} not in the sums.`, old.length && `${names(old)} gave no new answer. The numbers from there are older, ${timeOf(Math.min(...old.map(n => oldFunds(n) ?? oldCount(n))))}.`,
      part.length && `The page has not found every wallet on ${names(part)} yet, so the funds are not complete.`, blank_.length && `The page does not know what every wallet on ${names(blank_)} holds, so the funds are not complete.`, gaps.length && `Not every token on ${names(gaps)} gave an answer, so the funds are not complete.`, lacks.length && `CoinGecko has no price for ${inARow(lacks)} now. The sum in dollars is without ${lacks.length > 1 ? "them" : "it"}.`,
      quotes && `Prices from CoinGecko${times.length ? `, the oldest one from ${timeOf(Math.min(...times))}` : ""}.`].filter(Boolean).map(x => h("p", {class: "quiet"}, x)));
  }
  /** Every row says in which blocks the wallets were counted and their amounts read, when that was, and what it lacks. What nobody knows stays empty, so that no sum takes it for 0. */
  const csvRows = () => nets.filter(n => there(n) || silent(n)).flatMap(n => {
    const x = t(n), sum = sumOf(n, x), list = (sum ?? [{...fundsOn(n)[0], n: null}]).filter((y, i) => y.n || y.gap || !i), old = oldFunds(n) ?? oldCount(n);
    return list.map(y => ({network: netName(n), "chain id": n.id, "PQ0X contract": at, "PQ0X version": D.contract, wallets: x.count, "wallets in the amounts": there(n) ? y.of ?? 0 : null, asset: y.symbol, contract: y.address, amount: y.n === null ? x.count === 0 ? "0" : null : amount(y.n, y.decimals).replaceAll(",", ""), dollars: y.n !== null && quotes?.[y.quote] && !n.test ? worthOf([y]).usd.toFixed(2) : "",
      "counted in block": x.counted || null, block: x.held.size ? x.block : null, "read at (UTC)": x.read || x.time ? new Date(x.read || x.time).toISOString().slice(0, 19).replace("T", " ") : "",
      remarks: [silent(n) && "no answer", old && "no new answer, older numbers", unfound(n) && "not every wallet found", unread(n) && "not every balance known", y.gap && "the token did not answer for every wallet", quotes && y.n && !n.test && !quotes[y.quote] && "no price", n.test && "test network"].filter(Boolean).join("; ")}));
  });
  const save = textLink("CSV", () => { const l = csvRows(); saveTable(`PQ0X stats ${today()}`, Object.keys(l[0]), l); });
  const list = location.hash === "#list" ? textLink("List for the website", () => saveFile("stats.json", JSON.stringify(listNow(at)) + "\n")) : null;
  box.append(tiles, table, rest, h("div", {class: "spread top"}, said, h("span", {class: "spread"}, list, save)), h("div", {class: "quiet"}, `Wallets of PQ0X ${D.contract}, whose contract has this address on every network:`, twoLines(at)));
  update();
  takeList(at).then(() => ask(nets.filter(n => Date.now() - t(n).time > 60000 || t(n).why)));
  return {el: box, head, update};
}
