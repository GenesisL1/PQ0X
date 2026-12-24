// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Lists of networks, their nodes, and networks that a person adds.

const fitting = (list, text) => { const t = text.trim().toLowerCase(); return list.filter(n => !t || `${n.name} ${n.coin} ${n.id}`.toLowerCase().includes(t)); };
const finder = (label, run) => h("div", {class: "search"}, icon("search"), h("input", {type: "search", placeholder: label, "aria-label": label, oninput: e => run(e.target.value)}));

/** Choose the node of a network. `after` hears of it, with the number of the network if that was removed. */
const settingsSheet = (id, after) => sheetFlow("Network settings", async s => {
  let net = netOf(id), gone = null;
  const which = select(networks().map(n => [n.id, n.name]), id, () => { net = netOf(which.value); url.value = net.node ?? ""; tell(); }), others = quiet(), url = h("input", {type: "url", value: net.node ?? "", spellcheck: "false", maxlength: 512, class: "mono"});
  const test = async () => {
    const u = url.value.trim();
    if (!/^https:\/\/[^\s]+$/.test(u) && !/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/\S*)?$/.test(u)) throw new Stop("Enter a URL that starts with https://, or a node on this device.");
    const got = Number(await post(u, "eth_chainId", []));
    if (got !== net.id) throw new Stop(`This node belongs to ${chainName(got)}, not to ${net.name}.`);
    return u;
  };
  const original = () => D.networks.find(n => n.id === net.id)?.node;
  const tell = () => { const past = D.page === "wallet" && D.networks.find(n => n.id === net.id)?.past; others.hidden = !past; others.textContent = past ? `For old blocks the wallet also asks ${past.map(host).join(" and ")}. With a node of your own it asks nobody else.` : ""; };
  tell();
  await s.step({body: [field("Network", which), field("Node (RPC URL)", url, {hint: "It sees which addresses you look at, and this page shows what it says. The URL is kept here as plain text, so enter no secret key."}), others], main: "Save", run: async () => {
    const u = await test();
    store.save(d => { d.nodes ??= {}; if (u === original()) delete d.nodes[net.id]; else d.nodes[net.id] = u; });
  }, extra: [["Test", async () => { await test(); toast("This node belongs to the right network"); return STAY; }], ["Default", () => { if (!original()) throw new Stop("This network was added by you, so it has no default."); store.save(d => { delete d.nodes?.[net.id]; }); }],
    !known(net.id) && ["Remove this network", () => { store.save(d => { d.added = (d.added ?? []).filter(n => n.id !== net.id); delete d.nodes?.[net.id]; }); gone = net.id; }, {class: "danger"}]]});
  s.close();
  rightChain.clear();
  toast("Saved");
  after(gone);
});

const addNetwork = after => sheetFlow("Add a network", async s => {
  const f = {name: textInput({maxlength: 40}), id: textInput({inputmode: "numeric", placeholder: "1"}), coin: textInput({maxlength: 12, placeholder: "ETH"}), node: h("input", {type: "url", placeholder: "https://…", spellcheck: "false", class: "mono"}), explorer: h("input", {type: "url", placeholder: "Optional", spellcheck: "false", class: "mono"})}, q = textInput({placeholder: "Name or number"}), hits = h("div", {}), json = h("textarea", {rows: 4, spellcheck: "false", placeholder: "One entry of Chainlist, or a wallet_addEthereumChain request"});
  let book = null;
  /** Both ways to write a network down: that of Chainlist, and that of the request a website sends to a browser wallet. */
  const fill = r => {
    const coin = r?.nativeCurrency, id = Number(r?.chainId), web = list => (Array.isArray(list) ? list : []).map(x => typeof x === "string" ? x : x?.url).find(u => /^https:\/\/[^\s${}]+$/.test(u ?? "")) ?? "";
    if (!Number.isSafeInteger(id) || id < 1 || typeof coin?.symbol !== "string") throw new Stop("This is not a network.");
    if (Number(coin.decimals ?? 18) !== 18) throw new Stop("The coin of this network does not have 18 decimals, so this page would show wrong amounts.");
    f.name.value = visible(String(r.chainName ?? r.name ?? "")).slice(0, 40); f.id.value = id; f.coin.value = visible(coin.symbol).slice(0, 12); f.node.value = web(r.rpcUrls ?? r.rpc); f.explorer.value = web(r.blockExplorerUrls ?? r.explorers);
  };
  const find = button("Search", () => flow(async () => {
    find.disabled = true;
    try {
      book ??= await fetch("https://chainlist.org/rpcs.json", {referrerPolicy: "no-referrer", credentials: "omit"}).then(r => r.json()).catch(() => { throw new Stop("Chainlist did not answer. Enter the network by hand."); });
      const t = q.value.trim().toLowerCase(), hit = (Array.isArray(book) ? book : []).filter(r => Number.isSafeInteger(r?.chainId) && r.nativeCurrency?.decimals === 18 && typeof r.name === "string" && (String(r.chainId) === t || t.length > 1 && r.name.toLowerCase().includes(t))).slice(0, 8);
      put(hits, hit.length ? rows(hit.map(r => ({picture: letter(visible(r.name)), label: visible(r.name), small: `${visible(String(r.nativeCurrency.symbol))}, chain ${r.chainId}`, run: () => flow(async () => { fill(r); put(hits); })}))) : quiet("Nothing was found."));
    } finally { find.disabled = false; }
  }), {icon: "search"});
  const net = await s.step({body: [h("div", {class: "joined"}, field("Find it on Chainlist", q), find), hits, h("div", {class: "grid"}, field("Name", f.name, {wide: true}), field("Chain ID", f.id), field("Coin", f.coin), field("Node (RPC URL)", f.node, {wide: true}), field("Explorer", f.explorer, {wide: true})),
    fold("From JSON", field("Network as JSON", json), button("Fill in the form", () => flow(async () => {
      let j;
      try { j = JSON.parse(json.value); } catch { throw new Stop("This is not valid JSON."); }
      fill([j?.params ?? j].flat(2)[0]);
      toast("Filled in. Check it above.");
    }), {class: "small"})), quiet("PQ0X works there only after its creator has installed it.")], main: "Add", run: async () => {
    const id = Number(f.id.value.trim()), url = f.node.value.trim();
    if (!f.name.value.trim() || !f.coin.value.trim()) throw new Stop("Enter a name and the coin.");
    if (!Number.isSafeInteger(id) || id < 1) throw new Stop("The chain ID is a whole number.");
    if (netOf(id)) throw new Stop(`${netOf(id).name} is there already.`);
    if (D.closed[id]) throw new Stop(`PQ0X does not work there. ${D.closed[id]}`);
    const said = n => plainName(netName(n)), other = networks().find(n => said(n) === said({name: f.name.value.trim()}));
    if (other) throw new Stop(`Chain ${other.id} has the name ${other.name} already. Enter another one, so that you can tell them apart.`);
    if (!/^https:\/\/\S+$/.test(url) && !/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?/.test(url)) throw new Stop("Enter a node whose URL starts with https://.");
    const got = Number(await post(url, "eth_chainId", []));
    if (got !== id) throw new Stop(`This node belongs to chain ${got}, not to ${id}.`);
    return {id, slug: String(id), name: f.name.value.trim(), coin: f.coin.value.trim(), node: url, ...(/^https:\/\/\S+$/.test(f.explorer.value.trim()) ? {explorer: f.explorer.value.trim().replace(/\/$/, "")} : {})};
  }});
  store.save(d => { (d.added ??= []).push(net); });
  s.close();
  toast(`${net.name} was added`);
  after(net);
});

/** How many networks these are: "11 networks and 1 test network". */
function howMany(list) {
  const test = list.filter(n => n.test).length, main = list.length - test, say = (n, kind) => n ? `${n} ${kind}${n > 1 ? "s" : ""}` : null;
  return listing([say(main, "network"), say(test, "test network")].filter(Boolean)) || "None chosen";
}
/** Networks to choose from, several at once. "All" ticks the main networks and leaves test networks as they are. When all of them are ticked it says "None", and unticks everything. */
function networkTicks(list_, chosen, hint = "") {
  const list = h("div", {class: "chips", onchange: () => say()}, list_.map(n => h("label", {class: "netchip"}, h("input", {type: "checkbox", value: n.id, checked: chosen.includes(n.id)}), coin(n), h("span", {}, netName(n))))), boxes = [...list.querySelectorAll("input")];
  const main = boxes.filter(b => !netOf(b.value).test), good = main.length ? main : boxes, full = () => good.every(b => b.checked), ids = () => boxes.filter(b => b.checked).map(b => Number(b.value)), count = h("small", {role: "status"});
  const all = textLink("All", () => { if (full()) boxes.forEach(b => { b.checked = false; }); else good.forEach(b => { b.checked = true; }); say(); });
  const say = () => { all.textContent = full() ? "None" : "All"; count.textContent = howMany(ids().map(netOf)); };
  say();
  return {el: h("fieldset", {class: "stack tight", "aria-label": "Networks"}, h("div", {class: "spread"}, h("span", {class: "label"}, "Networks ", count), all), hint ? quiet(hint) : null, list), ids};
}

// ------------------------------------------------------------- a service fee

/** The fee of a network in a few words: what is in force, and what has been announced. */
const feeLine = f => !f ? "" : !feeReceiver(f) ? "None yet" : f.start * 1000 > Date.now() ? `${feeText(f.now)} now, ${feeText(f.coming)} from ${timeOf(f.start * 1000)}` : feeText(f.now);
/** What the form for a service fee starts with, as texts: the fee that was announced last. `kind` is the token of the price: wl1 and usdc are the ones that the list of networks has. */
function feeTexts(net, fee) {
  const kind = same(fee.token, ZERO) ? net.wl1 ? "wl1" : net.usdc ? "usdc" : "other" : net.wl1 && same(fee.token, net.wl1) ? "wl1" : net.usdc && same(fee.token, net.usdc) ? "usdc" : "other";
  return {share: amount(fee.rate, 2), price: fee.price ? amount(fee.price, fee.unit?.decimals ?? 0).replaceAll(",", "") : "0", kind, token: kind === "other" && fee.price ? checksum(fee.token) : ""};
}
/** The form for a service fee, the same on both pages: a share, and a price with its token. The contract has the same limits. `read` gives what the form says, `on` makes the fee of one network out of that, and `fill` puts
    in what was sent to another network, except for a token that has its address only there. */
function feeForm(start) {
  const share = textInput({inputmode: "decimal", value: start.share}), price = textInput({inputmode: "decimal", value: start.price}), which = select([["wl1", "wL1"], ["usdc", "USDC"], ["other", "Another token"]], start.kind);
  const other = addressField("Token of the price", {value: start.token, hint: "Its address on this network."}), shape = () => { other.hidden = which.value !== "other"; }, none = t => /^0*(\.0*)?$/.test(t);
  which.addEventListener("change", shape);
  shape();
  const read_ = () => {
    const text = price.value.trim(), priced = !none(text), rateText = share.value.trim(), rate = none(rateText) ? 0n : units(rateText, 2);
    if (rate > 50n) throw new Stop("The share is 0.5% at most.");
    if (priced && !rate) throw new Stop("With a price alone nobody has to pay anything. Set a share too.");
    const token = priced && which.value === "other" ? other.read() : null;
    return {rate: Number(rate), priced, text, kind: which.value, token, texts: {share: rateText, price: text, kind: which.value, token: other.input.value.trim()}};
  };
  /** The fee for a network: {rate, token, price, unit}. Where the list has no such token there, the fee is the share alone if `alone` allows that. */
  const on = async (n, x, alone = false) => {
    let token = ZERO, flat = 0n, unit = null;
    const listed = x.priced && x.kind !== "other" ? n[x.kind] ?? null : x.token;
    if (x.priced && !listed && !alone) throw new Stop(`The list of networks has no ${x.kind === "usdc" ? "USDC" : "wL1"} on ${n.name}. Choose another token for it on its own.`);
    if (x.priced && listed) {
      token = checksum(listed);
      unit = (await codeAt(n, token)).length ? await unitOf(n, token) : null;
      if (!unit || !unit.decimals || unit.decimals > 18) throw new Stop(`${brief(token)} on ${n.name} is no token that the contract takes: it needs a symbol and 1 to 18 decimals.`);
      flat = units(x.text, unit.decimals);
      if (flat > 10n * 10n ** BigInt(unit.decimals)) throw new Stop(`The price is 10 ${unit.symbol} at most.`);
    }
    return {rate: x.rate, token, price: flat, unit};
  };
  const fill = texts => { share.value = texts.share; price.value = texts.price; which.value = texts.kind; other.input.value = ""; shape(); };
  return {read: read_, on, fill, el: [h("div", {class: "grid"}, field("Share in %", share, {hint: "0 to 0.5"}), field("Or a price", price, {hint: "0 to 10 whole units"})), field("Price paid in", which), other,
    quiet("The sender of a payment chooses one of the two. The wallet page takes the one whose most is lower where it can compare them, which is in the price's own token. Without a price there is only the share.")]};
}
/** The call that announces a fee. */
const feeCall = (home, fee) => ({...call(home.at.PQ0X, 0n, PQ0X.call("setServiceFee", fee.rate, fee.token, fee.price)), ...(fee.price ? {decimals: fee.unit.decimals} : {})});

/** The form for a new receiver, the same on both pages. Nobody can undo this change, so an address that could never use the fee or pass it on is refused here, as the contract does it. */
function receiverForm(home, hint) {
  const to = addressField("PQ0X account that gets the fee", {hint});
  return {el: to, read: () => {
    const address = to.read();
    if (same(address, ZERO) || Object.values(home.at).some(x => same(x, address))) throw new Stop("This is a contract of PQ0X itself. Nobody can take anything out of it, so every fee would be lost, and nobody could change the fee again. Use the address of a PQ0X account of yours.");
    return address;
  }};
}
/** The call that names a new receiver on a network, whose fee is `fee`. */
function receiverCall(home, net, fee, to) {
  if ([net.usdc, net.wl1, fee.now.token, fee.coming.token].some(a => a && !same(a, ZERO) && same(a, to))) throw new Stop(`${brief(to)} is the address of a token on ${net.name}. What goes there is lost. Use the address of a PQ0X account of yours.`);
  return call(home.at.PQ0X, 0n, PQ0X.call("setFeeReceiver", to));
}
/** What is not going to happen on a network that was asked for too, or has not happened there: {net, why}. */
const leftRows = left => left.map(({net, why}) => ({picture: coin(net), label: netName(net), small: why, value: h("span", {class: "tag bad"}, "Left out"), bad: true}));
/** The last question before the fee goes to somebody else for good. It names how many networks that is about. Each of the networks `nets` has a row that says what stands at the address there, because an account can be active on one and not on the other, and with
    another level. `found` is what accountsAt() gives for them and for GenesisL1, where a wallet can be active first. `says` has more words for a network, and `left` are those that were asked for too. */
async function handOver(s, to, {nets, found, says, left = [], giver}) {
  const sure = tick("I have the keys of this address", "Nobody can undo this change, and nobody else can help with it.", {onchange: () => s.form.allow(sure.input.checked)}), levelOn = n => found.find(x => x.net.id === n.id)?.level ?? null;
  const known_ = found.some(x => x.level), list = nets.some(levelOn) ? nets : [...nets, ...found.filter(x => x.level).map(x => x.net)], weak = list.filter(n => levelOn(n) === "Standard"), many = nets.length > 1 ? howMany(nets) : netName(nets[0]);
  const row = (n, level) => ({picture: coin(n), label: netName(n), small: nets.includes(n) ? says(n) : "It has no service fee", value: h("span", {class: `tag ${level === "High" ? "good" : level === "" ? "" : "warn"}`}, level === null ? "No answer" : level ? `Active, ${level}` : "Not active yet")});
  await s.step({body: [h("div", {class: "review"}, h("div", {class: "to"}, h("small", {}, known_ ? PQ : "Address"), twoLines(to))),
    known_ ? null : note("bad", strong("No PQ0X account is active at this address."), "Compare every character. If it is a new PQ0X account, activate it on one network first: then this page can recognize it, and two of its papers bring it back. An ordinary account is not post quantum."),
    rows([...list.map(n => row(n, levelOn(n))), ...leftRows(left)]),
    weak.length ? note("warn", strong(`Security level Standard on ${listing(weak.map(netName))}.`), "One stolen daily key could give the fee away for good. With the level High that also takes a backup key.") : null,
    known_ && nets.some(n => !levelOn(n)) ? quiet("Where the account is not active yet it gets the fee all the same. To change the fee there, activate it there first.") : null,
    factsList([["Networks", many], ["From", "At once"], ["After that", `Only this address can change the fee or pass it on. ${giver} has no say any more`]]), sure], main: nets.length > 1 || left.length ? `Give it the fee on ${many}` : "Give it the fee", danger: !known_, off: true});
}
