// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Making a wallet, bringing it back, its keys, and working together with a device that is offline.

const offlineNow = () => navigator.onLine === false;

/** Once, before the first wallet. */
async function acceptRisk(s) {
  if (UNSAFE) throw new Stop(UNSAFE);
  if (store.data.accepted) return;
  const yes = tick(h("span", {}, "I accept the ", textLink("terms of service", () => showDoc("terms")), " and have read the ", textLink("risks", () => showDoc("legal")), ". I can lose everything that I send here."), null, {onchange: () => s.form.allow(yes.input.checked)});
  await s.step({body: [note("warn", strong("Subject to security audit. Use test amounts only."), "PQ0X is experimental scientific software. It can have bugs and security flaws, even after audits."),
    points([["key", "Only you hold the keys. Nobody can bring them back."], ["shield", "There is no warranty of any kind. You use it at your own risk."], ["file", "Free for personal and other noncommercial use."]]), yes], off: true});
  store.save(d => { d.accepted = today(); });
}

/** Whose PQ0X new wallets belong to. */
async function askCreator(s, change = false) {
  if (D.site) throw new Stop("PQ0X is not on any network yet. You can make a wallet as soon as it is.");
  const f = addressField("Creator's address", {value: change ? creatorHere() ?? "" : "", hint: "The account that installed PQ0X."});
  await s.step({body: [quiet("A wallet belongs to one installation of PQ0X."), f], run: () => { const a = f.read(); store.save(d => { d.creator = a; }); }});
  seen.clear();
  redraw();
}
const creatorSheet = () => sheetFlow("PQ0X installation", async s => { await askCreator(s, true); s.close(); look(); });

// ------------------------------------------------------------- making a wallet

const levelPicks = guarded => h("fieldset", {class: "stack tight"}, h("legend", {}, "Security level"),
  pick("policy", "no", "Standard", "The daily key on your device pays.", {checked: !guarded}), pick("policy", "yes", "High", "Every payment also takes 24 words from paper.", {checked: guarded}));
const levelOf = root => picked(root, "policy") === "yes";

/** Show the 24 words of a new backup key until some or all of them were typed from paper. */
async function writeDown(s, words, all = false) {
  const every = [...Array(24).keys()], places = all ? every : every.map(i => [X.number(X.random(8)), i]).sort((a, b) => a[0] < b[0] ? -1 : 1).slice(0, 4).map(x => x[1]).sort((a, b) => a - b);
  for (let wrong = null; ;) {
    await s.step({body: [quiet(`Write PQ0X ${D.contract} at the top of the sheet, then the words with their numbers. No photo, no file.`), wordTable(words), wrong ? note("bad", wrong) : null], main: "I have written them down"});
    const entry = wordEntry(places, {expect: places.map(p => words[p])}), typed = await s.step({body: [para(all ? "Type all 24 words from your paper." : `Type the words ${listing(places.map(p => String(p + 1)))} from your paper.`), entry.el], main: "Check", run: () => entry.words(), extra: [["Show the words again", () => null]]});
    const first = typed ? places.findIndex((p, i) => typed[i] !== words[p]) : -1;
    if (typed && first < 0) return;
    wrong = typed ? `Word ${places[first] + 1} is another one on your paper. Compare the paper with the screen.` : null;
  }
}

const createWallet = () => sheetFlow("Create wallet", async s => {
  if (D.site && !creatorHere()) await askCreator(s);             // it says that there is no PQ0X yet, before it asks for anything
  await acceptRisk(s);
  if (!creatorHere()) await askCreator(s);
  const creator = creatorHere(), name = textInput({value: freeName("Wallet " + (allWallets().length + 1)), maxlength: 40}), nets = networkTicks(networks(), [29, here().id], "Choose every one that you may use. Later it takes two backup keys."), how = levelPicks(false);
  const setup = await s.step({body: [field("Name", name), how, nets.el], run: () => {
    if (!nets.ids().length) throw new Stop("Choose at least one network.");
    return {ids: nets.ids(), guarded: levelOf(how), name: freeName(name.value)};
  }});
  s.keys(0);
  s.title("Three backup keys");
  await s.step({body: [para("Take three sheets of paper. Each one gets a backup key of 24 words."), points([["key", "Any two replace every other key."], ["snow", "One alone can only freeze the wallet."], ["layers", "Keep the sheets in three places."]]),
    offlineNow() ? note("good", "This device is offline. Good.") : note("", "This device is online. It is safer to make the wallet on one that is offline.", textLink("How", localSheet))], main: "I have three sheets"});
  const secrets = [];
  for (let n = 1; n <= 3; n++) {
    s.title(`Backup key ${n} of 3`);
    secrets.push(X.random(32));
    await writeDown(s, toPhrase(secrets.at(-1)));
    s.keys(n);
  }
  s.title("Daily key");
  const passphrase = await choosePassphrase(s);
  s.busy("Making the keys");
  const backups = (await vault.ask("backups", secrets)).map(hx), box = await vault.ask("make", "daily key", passphrase), daily = await vault.ask("dailies", box, setup.ids);
  secrets.forEach(x => x.fill(0));
  const i = identityOf(backups, Object.fromEntries(setup.ids.map((id, n) => [id, {daily: hx(daily[n]), guarded: setup.guarded}])), creator);
  store.save(d => { d.wallets[keyOf(i.address)] = {pq0x: D.contract, name: setup.name, creator, address: i.address, backups: i.backups, chains: listed(i), live: Object.fromEntries(i.ids.map(id => [id, {backups: i.backups, file: 1}])), "daily keys": {1: box}}; });
  navigator.storage?.persist?.().catch(() => {});
  if (!setup.ids.includes(state.net)) state.net = setup.ids[0];
  openWallet(i.address);
  vault.opened.add(box.tag);
  await learnGas(i.address, 1, box);
  s.keys(4);
  s.title("Save your wallet");
  await s.step({body: [para("This is your PQ0X account, with the same address on every network. Write it on the three sheets too, and send nothing there before the wallet is active."), h("div", {class: "offer mid", translate: "no"}, whose(PQ, null, i.address)),
    store.lasting ? quiet("The backup file holds the list of your keys and the encrypted daily key. Keep it apart from the passphrase.") : note("bad", "This browser keeps nothing for this page. Without the backup file the wallet is gone when you close it.")], main: "Download backup", run: () => downloadBackup(i.address)});
  s.keys(null);
  s.title("Create wallet");
  const next = await s.step({body: [success("Your wallet is ready"), points([["check", "Type every phrase once in full from paper. Only that shows that the sheets are right."], ["unlock", strong("Activate it before you receive anything. "), "Until then your papers alone cannot bring it back."]])], main: "Check the three phrases", extra: [["Later", () => "later"]]});
  if (next === "later") return s.close();
  s.title("Check the phrases");
  return phrasesStep(s, me());
});

/** Which papers work where? A key that was replaced on one network still belongs to all the others. */
async function phrasesStep(s, w) {
  const places = placesOf(w), where = new Map(), good = new Set();
  for (const p of places) p.backups.forEach((b, n) => { if (!where.has(low(b))) where.set(low(b), {n: n + 1, at: []}); where.get(low(b)).at.push(p.where); });
  const nameOf = k => `backup key ${where.get(k).n}${where.size > 3 ? `, for ${listing(where.get(k).at)}` : ""}`;
  while (good.size < where.size) {
    const entry = wordEntry([...Array(24).keys()]);
    const key = await s.step({body: [para(`${good.size} of ${where.size} are right. Type the 24 words of ${good.size ? "another" : "a"} backup key.`), offlineNow() ? null : quiet("This device is online. It is safer to do this on one that is offline."), entry.el], main: "Check", run: async () => {
      const k = hx((await vault.ask("backups", [entropyOf(entry)]))[0]);
      if (!where.has(k)) { entry.clear(); throw new Stop("A good phrase, but not a key of this wallet."); }
      return k;
    }, extra: [["Stop here", () => null]]});
    if (!key) break;
    good.add(key);
    toast(`Right: ${nameOf(key)}`);
  }
  const all = good.size === where.size;
  if (all) { changeWallet(w.address, d => { d.checked = today(); }); redraw(); }
  await s.done({body: [all ? success("All phrases are right") : note("warn", strong("Not every backup key was checked.")), all && where.size === 3 ? null : factsList(places.map(p => {
    const have = p.backups.filter(b => good.has(low(b))).length;
    return [p.where[0].toUpperCase() + p.where.slice(1), [strong(`${have} of 3 are right`), have < 2 ? h("small", {}, "That is not enough, two are needed") : null, p.day ? h("small", {}, `Compared with the network: ${p.day}`) : null]];
  }))]});
}
const checkPhrases = w => sheetFlow("Check the phrases", s => phrasesStep(s, w));

// --------------------------------------------------------------- bringing back

const restoreWallet = () => sheetFlow("Restore", async s => {
  await acceptRisk(s);
  const how = await s.menu([{icon: "file", label: "Backup file", small: "The file that you saved", value: "file"}, {icon: "network", label: "From the network", small: "With the address on your paper", value: "chain"}]);
  const told = new Map(), w = how === "file" ? await restoreFile(s, told) : await restoreChain(s), about = told.get(w.address), many = about?.places.size ?? 0, on = [...new Set(about?.places.values())], too = [...told.keys()].filter(a => a !== w.address).map(a => walletAt(a).name);
  openWallet(w.address);
  const net = here(), want = state.want;
  if (!offlineNow()) { s.busy(`Looking at ${net.name}`); await look(net); }
  const now = walletAt(w.address), st = standing(net, now), status = st.kind === "offline" ? null : facts(net).status, there = keyThere(now, net, status), used = Object.entries(now.data.live ?? {}).filter(([, x]) => x.open).map(([c]) => netOf(c)?.name ?? `chain ${c}, which this page does not have yet`);
  await s.done({body: [success(`${w.name} is back`), whose(PQ, null, w.address), too.length ? quiet(`${listing(too)} ${too.length > 1 ? "are" : "is"} back too. This is about ${w.name}.`) : null, st.kind === "offline" ? null : factsList([[net.name, st.word], ["Daily key", !numbersOf(now).length ? "Not on this device" : there === false ? "An old one" : !status || there ? "On this device" : "Not compared yet"]]),
    !numbersOf(now).length ? note("warn", strong("No daily key is on this device."), "Restore it from a backup file too, or let two backup keys set a new one: Keys, New daily key.")
      : there === false ? note("bad", strong("Current daily key missing."), `The file is older than the last change of keys on ${net.name}. Restore a newer file, or let two backup keys set a new key.`) : null,
    about?.bad ? note("warn", strong(`${amount(about.bad, 0)} ${about.bad > 1 ? "entries" : "entry"} in the list of assets can't be read.`), "Your keys are not affected. If you miss a token or an NFT, add it by its contract address.") : null,
    points([["network", strong("Networks. "), used.length > 1 || how === "file" && used.length ? `It was active on ${listing(used)}. Look at each one.` : "Look at each network that you have used."],
      ["layers", strong("Tokens and NFTs. "), `${many ? `${about.files > 1 ? "The files name" : "The file names"} ${amount(many, 0)} on ${on.length > 3 ? `${on.length} networks` : listing(on.map(c => netOf(c)?.name ?? `chain ${c}`))}. ${many > 1 ? "They" : "It"} and the well-known tokens` : "The well-known tokens"} come back by themselves, network by network. Add any other by its contract address.`],
      ["restore", strong("Activity. "), "It is not in the file. Load it from each network."], ["check", strong("Compare the balances"), " before you send anything."]])], main: want ? "Continue with the payment" : "Done"});
  if (want) await fillIn(want);
});
/** The key that works on a network is not here. There are two ways out of it. */
const missingKey = w => sheetFlow("Current daily key missing", async s => {
  const what = await s.menu([{icon: "file", label: "Restore a newer backup file", small: "The one saved after the key was changed", value: restoreWallet}, {icon: "key", label: "Set a new daily key", small: "Takes two backup keys", value: () => newDailyKey(w)}], {head: para(`Another daily key was set on ${here().name}. Nothing can be paid from this device until the right one is here.`)});
  s.close();
  what();
});
/** A newer daily key was set elsewhere. Whoever has the old one can still pay here. */
const olderKey = w => sheetFlow("The old daily key", async s => {
  const net = here(), at = newerElsewhere(w, net);
  if (!at) return s.close();
  const what = await s.menu([{icon: "key", label: "Set the new one here too", small: "Takes two backup keys", value: "set"}, {icon: "check", label: "Keep the old one here", small: "Only if nobody else can have it", value: "keep"}],
    {head: para(`You have set a new daily key on ${at}. On ${net.name} the one from before still works, and whoever has it and its passphrase can pay.`)});
  s.close();
  if (what === "set") newDailyKey(w); else { changeLive(w.address, net.id, {keeps: newestKey(w)}); redraw(); }
});
/** What to write on the papers besides the words, so that they are enough to find the wallet again. */
const papersSheet = w => sheetFlow("For your papers", async s => {
  const on = activeOn(w).map(([c, x]) => [chainName(Number(c)), x.tx]), trial = on.length ? [] : Object.entries(w.data.live ?? {}).filter(([c, x]) => x.open && netOf(c)).map(([c]) => netOf(c).name), all = [[PQ, w.address], ["Creator of its PQ0X", w.identity.home.creator], ...on.map(([name, tx]) => [`Active on ${name}`, tx ? `transaction ${tx}` : "yes"])];
  await s.step({body: [on.length ? para("Write the address and one of these networks on every paper. With them two papers bring the wallet back: Restore, From the network.") : trial.length ? note("warn", strong(`Only active on ${listing(trial)}.`), "That is enough for a trial: write the address and this network on every paper. But a test network, or one that you have added, can end and take its history along. So activate the wallet on another network before it gets anything of value.") : note("warn", strong("Not active on any network yet."), "Until it is, papers alone cannot bring the wallet back. It also takes the backup file."),
    factsList([[PQ, twoLines(w.address)], ["Active on", on.length ? on.map(([name]) => h("div", {}, name)) : trial.length ? trial.map(name => h("div", {}, name)) : "no network"], ["Creator of its PQ0X", twoLines(w.identity.home.creator)]]), on.some(x => x[1]) ? fold("The transactions that activated it", quiet("Not needed on paper. With one of them nobody has to search."), on.filter(x => x[1]).map(([name, tx]) => h("div", {}, quiet(name), raw(tx)))) : null,
    button("Copy all of it", () => copy(all.map(x => x.join(": ")).join("\n")), {icon: "copy"}), quiet("None of it is secret.")], main: null});
});

/** Wallet files, daily key files, or both at once. `told` gathers what they say about assets, see takeWallet(). */
async function restoreFile(s, told) {
  const input = h("input", {type: "file", multiple: true, accept: ".json,application/json"});
  const files = await s.step({body: [field("Backup file", input, {hint: "You can choose several at once."})], main: "Restore", run: async () => {
    if (!input.files.length) throw new Stop("Choose a file.");
    const list = await readFiles(input.files);
    for (const {name, data} of list) if (data.kind && data.kind !== "daily key") throw new Stop(data.kind === "paying account" ? `${name} holds a paying account, not a wallet.` : `${name} is a request. Use it under More, Offline signing.`);
    return list;
  }});
  let w = null;
  for (const f of files.filter(f => !f.data.kind)) w = await takeWallet(s, f, told);
  for (const [address, {lists}] of told) {                                                    // whichever of several files came last, it is enough that one of them has the whole list
    const all = markOf(assetPlaces(walletAt(address)));
    if (lists.has(all)) changeWallet(address, d => { if (d.saved) d.saved.list = all; });
  }
  for (const {data, name} of files.filter(f => f.data.kind)) {
    if (!isBox(data)) throw new Stop(`${name} is damaged, or it was made for another version.`);
    w ??= me();
    if (!w) throw new Stop(`${name} holds a daily key only. Choose the wallet file together with it.`);
    const wish = Number(/daily-(\d+)/.exec(name)?.[1] ?? 0);
    changeWallet(w.address, d => {
      const mine = d["daily keys"] ??= {}, all = Object.values(mine);
      if (all.some(b => b.tag === data.tag)) return;
      const whole = !all.length || savedOn({data: d});
      mine[wish && !mine[wish] ? wish : nextNumber({data: d})] = data;
      if (whole) d.saved = {...d.saved, day: today(), has: contents({data: d})};          // every one of them came out of a file
    });
    w = walletAt(w.address);
  }
  return w;
}

/** Rebuild the wallet file from the transaction that opened the account. */
async function restoreChain(s) {
  const net = select(networks().map(n => [n.id, n.name]), state.net), address = addressField("Address", {hint: "It is on your sheets of paper."}), tx = textInput({placeholder: "0x…", class: "mono"});
  const explorer = h("a", {class: "link", target: "_blank", rel: "noopener noreferrer"}, "Open the explorer"), named = h("p", {class: "quiet"}, "Most explorers show it as the one that created the address. ", explorer);
  const point = () => { const n = netOf(net.value), a = address.input.value.trim(); named.hidden = !n.explorer || n.id === 29; explorer.href = isAddress(a) ? exploreAddress(n, a) : n.explorer ?? ""; };       // the explorer of GenesisL1 does not name it
  const by = fold("I know the transaction", field("Transaction that activated it", tx, {hint: "Then the page need not search for it."}), named);
  net.addEventListener("change", point); address.input.addEventListener("input", point); point();
  return s.step({body: [field("A network where the wallet is active", net), address, by], main: "Look up", run: async () => {
    const n = netOf(net.value), hash = tx.value.trim(), want = address.input.value.trim() || !hash ? address.read() : null;
    if (hash && !/^0x[0-9a-f]{64}$/i.test(hash)) throw new Stop("A transaction hash is 0x and 64 characters.");
    const creator = (want && walletAt(want)?.identity.home.creator) ?? creatorHere();
    if (!hash && !creator) throw new Stop(D.site ? "PQ0X is not on any network yet." : "Choose the PQ0X installation first: More, PQ0X installation.");
    const onStep = block => { toast(`Searching, now at block ${amount(block, 0)}`); return !s.gone; }, found = hash || await openingOf(n, installation(creator), want, onStep);
    if (!found) { by.open = true; throw new Stop(`No node shows the transaction that activated the wallet on ${n.name}. ${named.hidden ? "Enter it here if you know it, or try another node: More, Network settings." : "Open the explorer, copy the transaction that created the address, and enter it here."}`); }
    const {identity: i, block} = await rebuild(n, found, want, creator), backups = await currentBackups(new Account(n, i), block, onStep), old = walletAt(i.address), open = (await codeAt(n, i.address)).length > 0;
    store.save(d => { d.wallets[keyOf(i.address)] = {live: {}, "daily keys": {}, ...(old?.data ?? {}), pq0x: D.contract, name: old?.name ?? freeName("Wallet " + (allWallets().length + 1)), creator: i.home.creator, address: i.address, backups: i.backups, chains: listed(i)}; });
    changeLive(i.address, n.id, {backups, ...(open ? {open: true, compared: today(), tx: low(found)} : {})});
    state.net = n.id;
    return walletAt(i.address);
  }});
}

/** Bring the backup keys of this wallet up to date with a network. */
const compareKeys = w => sheetFlow("Compare with the network", async s => {
  const net = here(), acc = accountOn(w, net);
  s.busy(`Looking at ${net.name}`);
  const before = acc.backups, now = await currentBackups(acc), open = Boolean(await acc.status());
  if (open) compared(w.address, net.id, {backups: now});
  look(net);
  const other = now.map((b, n) => [n, b]).filter(([n, b]) => !same(b, before[n]));
  await s.done({body: !open ? para(`Not active on ${net.name} yet, so it still starts with the keys from the first day.`) : other.length ? [success("Up to date again"), factsList(other.map(([n, b]) => [`Backup key ${n + 1}`, [mono(brief(b)), h("small", {}, "replaces ", mono(brief(before[n])))]]))] : success("The backup keys are the right ones")});
});

// --------------------------------------------------------------- changing keys

/** A stolen or lost daily key: two backup keys set a new one, in a new file. Further networks can then move to the same new one. */
const newDailyKey = (w, why = null) => sheetFlow("New daily key", async s => {
  const net = here(), acc = accountOn(w, net);
  s.busy(`Looking at ${net.name}`);
  await acc.openState();
  const newest = newestKey(w), again = newest > liveOn(w, net.id).file && boxOf(w, newest) ? newest : null;
  const what = again ? await s.menu([{icon: "key", label: `Use daily key ${again}`, small: "It is on this device. Only if nobody else can have it", value: "same"}, {icon: "plus", label: "Make a new one", value: "new"}], {head: why && para(why)}) : "new";
  const number = what === "new" ? await makeDaily(s, w, [why && !again ? para(why) : null, para(`Two backup keys set it in the place of the old one, which stops working on ${net.name}. Do the same on every other network where the wallet is active.`)]) : again;
  const fresh = walletAt(w.address), box = boxOf(fresh, number);
  if (!vault.has(box)) await openDaily(s, fresh, number);
  s.busy("Preparing the request");
  const [pk] = await vault.ask("dailies", box, [net.id]), r = await acc.resetRequest({newDaily: {public: hx(pk), box}});
  r.file = number;
  learnPublic(w.address, number, net.id, hx(pk));
  await carryOut(s, walletAt(w.address), acc, r);
});

/** Start a frozen account again. */
const unfreeze = w => sheetFlow("Start again", async s => {
  const what = await s.menu([{icon: "key", label: "With a new daily key", small: "If the old one may be stolen", value: "new"}, {icon: "restore", label: "With the same daily key", small: "Only if nobody else can have it", value: "same"}], {head: [quiet("Takes two backup keys."), para(STILL, " Look them up after you have started again.")]});
  if (what === "new") { s.close(); newDailyKey(w); return; }
  const acc = accountOn(w, here());
  s.busy("Preparing the request");
  await carryOut(s, w, acc, await acc.resetRequest());
});

const changePolicy = w => sheetFlow("Security level", async s => {
  const net = here(), acc = accountOn(w, net);
  s.busy(`Looking at ${net.name}`);
  const now = (await acc.openState()).guarded, how = levelPicks(now);
  const guarded = await s.step({body: [how, quiet(`For ${net.name}. Takes two backup keys.`)], run: () => { const v = levelOf(how); if (v === now) throw new Stop("It is like that already."); return v; }});
  s.busy("Preparing the request");
  await carryOut(s, w, acc, await acc.resetRequest({guarded}));
});

const replaceBackup = w => sheetFlow("Replace a backup key", async s => {
  const net = here(), acc = accountOn(w, net);
  s.busy(`Looking at ${net.name}`);
  const status = await acc.openState();
  const n = await s.menu(acc.backups.map((b, i) => ({icon: "key", label: `Backup key ${i + 1}`, small: mono(brief(b)), value: i})), {head: quiet(`For ${net.name}. Takes two backup keys.`), foot: quiet("Keep the old sheet. It still belongs to every other network.")});
  const how = await s.menu([{icon: "offline", label: "I made it on an offline device", small: "Enter its public key", value: "key"}, {icon: "pen", label: "Make it here", small: "Less safe while this device is online", value: "here"}]);
  let key = null, secret = null;
  if (how === "key") {
    const input = textInput({placeholder: "0x…", class: "mono"});
    key = await s.step({body: [quiet("Make it there: More, Offline signing, New backup key."), field("Public key of the new backup key", input)], run: () => {
      const k = input.value.trim().toLowerCase();
      if (!/^0x[0-9a-f]{64}$/.test(k) || [...acc.backups.map(low), status.daily].includes(k)) throw new Stop("This takes the public key of a new backup key, 0x and 64 characters.");
      return k;
    }});
  } else {
    if (!offlineNow()) await s.step({body: note("warn", strong("This device is online."), "It will show the 24 words of the new key. Whoever has got into it could read them."), main: "Make it here all the same", danger: true});
    s.agreed = true;
    secret = X.random(32);
    await writeDown(s, toPhrase(secret), true);
    key = hx((await vault.ask("backups", [secret]))[0]);
  }
  s.busy("Preparing the request");
  const r = await acc.resetRequest({backups: acc.backups.map((b, i) => i === n ? key : b)});
  if (secret) { await signWithBackup([r], secret, key); secret.fill(0); }
  await carryOut(s, w, acc, r);
});

/** Another contract that checks the signatures, only if a fault is found in the built-in one. Every key has to sign. */
const changeChecker = w => sheetFlow("Another signature checker", async s => {
  const net = here(), acc = accountOn(w, net);
  s.busy(`Looking at ${net.name}`);
  const now = await acc.openState(), built = now.checker === ZERO;
  const f = addressField("Contract that checks signatures");
  const what = await s.step({body: [note("bad", strong("Only if a fault is found in the built-in checker."), "This contract decides which signatures are valid. Whoever controls its code controls your wallet."), f], main: "Look at the contract", run: () => f.read(), extra: [!built && ["Back to the built-in one", () => ZERO]]});
  let code = null;
  if (what !== ZERO) {
    code = await codeAt(net, what);
    if (!code.length) throw new Stop(`There is no contract at ${what}.`);
    const risky = changeable(code);
    await s.step({body: [factsList([["Contract", twoLines(what)], ["Code", `${amount(code.length, 0)} bytes`], ["keccak256", mono(hx(keccak(code)))]]), para("Compare this with what its authors publish."), risky.length ? note("bad", `Its code has ${listing(risky)}. Such a contract can change what it does, or somebody else can change it. A signature checker does not need that.`) : null], main: "I have compared it", danger: true});
  }
  const daily = await needDaily(s, w, acc, now.daily);
  s.busy("Preparing the request");
  const r = await acc.resetRequest({checker: what, daily});
  if (code) r["checker code"] = hx(keccak(code));
  await carryOut(s, w, acc, r);
});

const freezeNow = w => sheetFlow("Freeze", async s => {
  const acc = accountOn(w, here()), how = await s.menu([{icon: "snow", label: "Freeze now", small: "Takes one backup key", value: "now", bad: true}, {icon: "file", label: "Use a prepared freeze", small: "A file that you signed before", value: "file"}],
    {head: [para(`${PAUSED} This counts for ${here().name} only, until two backup keys start the wallet again.`), note("warn", strong(STILL), "Whoever you have allowed to take a token can still do that. The token decides it, not the wallet.")]});
  if (how === "file") return submitStep(s, w, "freeze");
  s.busy("Preparing the request");
  return carryOut(s, w, acc, await acc.freezeRequest());
});
const prepareFreeze = w => sheetFlow("Prepare a freeze", async s => {
  const acc = accountOn(w, here());
  await s.step({body: [para("One backup key signs a freeze in advance. In an emergency you need only the file, no paper."), quiet(`For ${acc.net.name}. The file can freeze the wallet and do nothing else. It has no time limit, and works until two backup keys next act on ${acc.net.name}, for example to set a new key or another level. Then make a new one. ${STILL}`)]});
  s.busy("Preparing the request");
  await carryOut(s, w, acc, await acc.freezeRequest(true), {forLater: true});
});

/** Open the account: a listed network takes no signature, any other one takes two of the backup keys from the first day. */
const openAccount = w => sheetFlow("Activate", async s => {
  const net = here(), acc = accountOn(w, net);
  s.busy(`Looking at ${net.name}`);
  if (await acc.status()) throw new Stop("Your wallet is already active on this network.");
  await acc.shared();
  if (w.identity.chains[net.id]) return use(s, w, acc);
  const how = levelPicks(false);
  let number = numbersOf(w)[0];
  if (!number) throw new Stop("No daily key is on this device.");
  const guarded = await s.step({body: [para(`Your address does not list ${net.name}. Two of the three backup keys from the first day have to sign.`), how], run: () => levelOf(how)});
  if (!vault.has(boxOf(w, number)) && await openDaily(s, w, number, {why: `A new daily key can take its place on ${net.name}.`})) { w = walletAt(w.address); number = numbersOf(w)[0]; }
  s.busy("Preparing the request");
  const [pk] = await vault.ask("dailies", boxOf(w, number), [net.id]), r = await acc.openRequest(hx(pk), guarded);
  r.file = number;
  return carryOut(s, w, acc, r);
});

const changePassphrase = w => sheetFlow("Change the passphrase", async s => {
  const all = numbersOf(w), n = all.length > 1 ? await s.menu(all.map(x => ({icon: "key", label: `Daily key ${x}`, value: x}))) : all[0];
  if (!n) throw new Stop("No daily key is on this device.");
  if (!vault.has(boxOf(w, n))) await openDaily(s, w, n);
  const passphrase = await choosePassphrase(s);
  s.busy("Encrypting again");
  const box = await vault.ask("reseal", boxOf(w, n), passphrase);
  vault.opened.add(box.tag);
  changeWallet(w.address, d => { d["daily keys"][n] = box; });
  await s.done({body: [success("The passphrase is changed"), quiet("Older backup files still open with the old one. Make a new one and delete them.")], main: "Download backup"});
  downloadBackup(w.address);
});

const renameWallet = w => sheetFlow("Rename", async s => {
  const input = textInput({value: w.name, maxlength: 40, autofocus: true});
  await s.step({body: field("Name", input), main: "Save", run: () => { const t = input.value.trim(); if (!t) throw new Stop("Enter a name."); if (t !== w.name) changeWallet(w.address, d => { d.name = freeName(t); }); }});
  s.close();
  redraw();
});
const removeWallet = w => sheetFlow("Remove from this device", async s => {
  const yes = tick("I have a backup file and its passphrase", null, {onchange: () => s.form.allow(yes.input.checked)});
  await s.step({body: [para(`This removes ${w.name} from this browser: its daily key, its gas account, its assets and its activity. Coins stay where they are.`), quiet("Without a backup file you need two backup keys to pay again, and what is in the gas account is lost."), yes], main: "Remove", danger: true, off: true, extra: [["Download backup first", () => { downloadBackup(w.address); return STAY; }]]});
  vault.lock();
  store.save(d => { delete d.wallets[keyOf(w.address)]; });
  if (!store.data.watch.some(x => same(x.address, w.address))) forget(w.address);
  state.batch = [];
  state.wallet = same(state.wallet, w.address) ? allWallets()[0]?.address ?? null : state.wallet;
  store.save(d => { d.current = {net: state.net, wallet: state.wallet, watch: state.watch}; });
  s.close();
  go("wallet");
  look();
});

// ----------------------------------------------------------------- the keys page

/** What somebody sees on a page that needs a wallet. */
const nobody = text => h("div", {class: "empty"}, mark("cells big", [0, 0, 0, 0]), h("h2", {}, "No wallet yet"), para(text), h("div", {class: "start"}, button("Create wallet", createWallet, {class: "main"}), button("Restore", restoreWallet)));

function keysView() {
  const el = h("div", {class: "narrow"}), group = (title, list) => h("section", {class: "group"}, h("h2", {}, title), rows(list));
  function update() {
    const w = me(), net = here();
    if (!w) return put(el, h("h1", {}, "Keys"), nobody("Its keys show up here."));
    const f = facts(net), st = f.status, on = Boolean(st?.known), all = numbersOf(w), live = liveOn(w, net.id), high = st ? st.guarded : w.identity.chains[net.id]?.guarded, off = !on, first = `After you activate it on ${net.name}`, now = run => () => run(me());
    return put(el, h("h1", {}, "Keys"), h("div", {class: "keymap"}, mark("cells big", [w.data.checked, w.data.checked, w.data.checked, all.length]), h("div", {}, h("p", {}, h("b", {}, "Three backup keys"), h("small", {}, w.data.checked ? `On paper. Checked ${w.data.checked}` : "On paper. Not checked yet")), h("p", {}, h("b", {}, "One daily key"), h("small", {}, all.length ? keyThere(w, net, st) === false ? `The one for ${net.name} is missing` : unlocked(w) ? "On this device, unlocked" : "On this device, encrypted" : "Not on this device")))),
      st && !st.known ? note("warn", strong("The backup keys were changed elsewhere."), button("Update", now(compareKeys), {class: "small"})) : null,
      group("Backup", [{icon: "download", label: "Backup file", small: savedOn(w) ? `Last one ${savedOn(w)}${listSaved(w) ? "" : ", with an older list of assets"}` : w.data.saved ? "Out of date. Save a new one" : "Not saved yet", id: "backup", run: () => downloadBackup(me().address)}, {icon: "check", label: "Check the phrases", small: w.data.checked ? `Last time ${w.data.checked}` : "Type each one once from paper", id: "check", run: now(checkPhrases)},
        {icon: "pen", label: "For your papers", small: "What to write next to the words", id: "papers", run: now(papersSheet)}, {icon: "book", label: "Recovery guide", small: "What to do after a loss or a theft", id: "recovery", run: () => go("guide", "Recovery")}]),
      group(`On ${net.name}`, [{icon: "sliders", label: "Security level", small: off ? first : "Takes two backup keys", value: high ? "High" : "Standard", id: "level", off, run: now(changePolicy)},
        {icon: "key", label: "New daily key", small: off ? first : "After a loss or a theft", id: "daily", off, run: now(newDailyKey)}, {icon: "swap", label: "Replace a backup key", small: off ? first : "Takes two backup keys", id: "replace", off, run: now(replaceBackup)},
        st?.frozen ? {icon: "snow", label: "Start again", small: "Frozen now. Takes two backup keys", id: "unfreeze", run: now(unfreeze)} : {icon: "snow", label: "Freeze", small: off ? first : "Pauses payments and signatures", id: "freeze", bad: true, off, run: now(freezeNow)},
        {icon: "file", label: "Prepare a freeze", small: off ? first : "A signed file for an emergency", id: "prepare", off: off || st?.frozen, run: now(prepareFreeze)}, {icon: "refresh", label: "Compare with the network", small: "Are the backup keys still the same?", id: "compare", run: now(compareKeys)}]),
      group("This device", [all.length ? {icon: "lock", label: "Change the passphrase", small: all.length > 1 ? `${all.length} daily keys, number ${live.file} pays on ${net.name}` : null, id: "passphrase", run: now(changePassphrase)} : null, {icon: "offline", label: "Offline signing", small: "Type the words only on a device that is offline", id: "offline", run: offlineTools},
        {icon: "wallet", label: "Public wallet file", small: "For the offline device. It holds no secret", id: "public", run: () => downloadBackup(me().address, {publicOnly: true})}, {icon: "pen", label: "Rename", id: "rename", run: now(renameWallet)}, {icon: "close", label: "Remove from this device", id: "remove", bad: true, run: now(removeWallet)}]),
      st && st.checker !== ZERO ? note("bad", strong("Not the built-in checker."), `Signatures are checked by ${st.checker}.`) : null,
      fold("If a fault is found in the signature checker", quiet("Two backup keys can move the wallet to another checker, also to a stronger one. The address stays."), button("Another signature checker", now(changeChecker), {class: "small", disabled: off})));
  }
  return {el, update() { if (!el.querySelector("details[open]")) update(); }};
}

// ----------------------------------------------------- together with an offline device

const offlineTools = () => sheetFlow("Offline signing", async s => {
  const w = me(), what = await s.menu([{icon: "pen", label: "Sign a request", small: "On the offline device", value: "sign"}, {icon: "send", label: "Use a signed file", small: "On the online device", value: "submit"},
    {icon: "key", label: "New backup key", small: "Makes 24 words and shows the public key", value: "new"}, w && {icon: "check", label: "Check the phrases", small: "Type them once from paper", value: "check"}, w && {icon: "download", label: "Public wallet file", small: "For the other device. It holds no secret", value: "file"}],
  {head: offlineNow() ? note("good", "This device is offline. Good.") : quiet("Files go back and forth on a memory stick.")});
  if (what === "sign") return signStep(s);
  if (what === "submit") return submitStep(s, me());
  if (what === "check") return phrasesStep(s, w);
  if (what === "file") { downloadBackup(w.address, {publicOnly: true}); return s.done({body: [success("The file is saved"), quiet("On the other device: Restore, Backup file. Bring it again after every change of a backup key.")]}); }
  const secret = X.random(32);
  s.title("New backup key");
  await writeDown(s, toPhrase(secret), true);
  const key = hx((await vault.ask("backups", [secret]))[0]);
  secret.fill(0);
  return s.done({body: [para("Its public key, for Keys, Replace a backup key:"), h("div", {class: "offer"}, mono(key)), button("Copy", () => copy(key), {icon: "copy"})]});
});

/** The wallet on this device that a request belongs to. Without one nobody here could tell whose keys the request names. */
function walletOfRequest(r) {
  const w = isAddress(r.account) ? walletAt(checksum(r.account)) : null;
  if (!w) throw new Stop(`This device has no wallet file for ${visible(String(r.account))}, so it cannot tell whether the keys in this request are yours. Bring the public wallet file and restore it here.`);
  const mine = r.kind === "open" ? w.data.backups : liveOn(w, Number(r.chain)).backups;
  if (r.backups.some((b, i) => !same(low(b), low(mine[i])))) throw new Stop(`DO NOT SIGN THIS. It names other backup keys than ${w.name} on this device. If you have replaced a key yourself since, bring a new copy of the public wallet file first.`);
  return w;
}
/** Say what a request does. Stops if it is damaged, before a person is asked for anything. */
function soundRequest({name, data: r}) {
  try {
    if (r.pq0x !== D.contract || !r.kind || !Array.isArray(r.backups)) throw new Error();
    const view = reviewOf(r);
    digestOf(r); openEnds(r);
    return view;
  } catch (e) { if (e instanceof Stop && !/^(This is an unknown|An address|uint|bytes)/.test(e.message)) throw e; throw new Stop(`${name} is damaged, or it is not a request of PQ0X ${D.contract}.`); }
}

/** For a device that is offline. One phrase signs all the files it is given. */
async function signStep(s) {
  const input = h("input", {type: "file", multiple: true, accept: ".json,application/json"});
  s.title("Sign a request");
  const files = await s.step({body: field("Files from the other device", input), run: async () => {
    if (!input.files.length) throw new Stop("Choose a file.");
    const list = await readFiles(input.files);
    for (const f of list) { f.view = soundRequest(f); f.wallet = walletOfRequest(f.data); }
    if (!list.some(f => Object.keys(wanted(f.data).can).length)) throw new Stop(`No backup key has to sign ${list.length > 1 ? "any of these" : "this"}.`);
    return list;
  }});
  await s.step({body: [files.map(f => h("div", {class: "request"}, quiet(f.name), f.view, f.data.kind === "spend" && !openEnds(f.data).daily && lacks(f.data) ? [quiet(`Your wallet ${f.wallet.name}, and the backup keys fit.`), note("warn", strong("Your signature completes this payment."), stage(f.data))] : quiet(`Your wallet ${f.wallet.name}, and the backup keys fit. ${stage(f.data)}`))), para(strong("Compare this with what you intend."))], main: "It is right. Type the words"});
  for (;;) {
    await wordsHereOnce(s, files.map(f => f.data));
    const rest = files.filter(f => lacks(f.data));
    const next = await s.step({body: [success("Signed"), files.map(f => quiet(`${f.name}: ${stage(f.data)}`))], main: files.length > 1 ? "Save the files" : "Save the file", run: () => { files.forEach(f => saveFile(f.name.replace(/( signed)?\.json$/i, "") + " signed.json", toJSON(f.data))); return "saved"; }, extra: [rest.length && ["Sign with another phrase", () => "more"]]});
    if (next === "saved") return s.done({body: [success("Saved"), quiet("Take the file back to the online device: More, Offline signing, Use a signed file.")]});
  }
}
async function wordsHereOnce(s, requests) {
  if (!s.agreed && !offlineNow()) await s.step({body: note("warn", strong("This device is online."), "Whoever has got into it could read the words that you type."), main: "Type the words here all the same", danger: true});
  s.agreed = true;
  return signPhrase(s, requests.filter(r => lacks(r)), null);
}

/** Use a request from a file. Whatever is missing is named, and nobody is asked for backup words here. */
async function submitStep(s, w, kind = null) {
  const input = h("input", {type: "file", accept: ".json,application/json"});
  s.title(kind ? "Use a prepared freeze" : "Use a signed file");
  const {r, mine, acc} = await s.step({body: field("Signed file", input), run: async () => {
    if (!input.files.length) throw new Stop("Choose a file.");
    const [f] = await readFiles(input.files), r = f.data;
    soundRequest(f);
    if (kind && r.kind !== kind) throw new Stop(`${f.name} is not a ${kind}, so it was not used.`);
    const mine = walletAt(r.account), net = netOf(r.chain);
    if (!mine) throw new Stop(`This device has no wallet file for ${checksum(r.account)}. Restore the public wallet file first.`);
    if (!net) throw new Stop(`This page does not know network ${r.chain}. Add it first.`);
    const acc = accountOn(mine, net);
    await acc.check(r);
    if (lacks(r)) throw new Stop(`${stage(r)} Sign it on the offline device.`);
    return {r, mine, acc};
  }});
  if (state.net !== acc.net.id || !same(state.wallet, mine.address)) { state.net = acc.net.id; openWallet(mine.address); }
  return use(s, mine, acc, r);
}
