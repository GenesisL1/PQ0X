// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Payment links, networks, contracts, fees, statistics and the guide. At the end the page starts.

// ------------------------------------------------------------- payment requests

/** A request in the form that other wallets read too (EIP-681). It always names the network and the asset. The amount can stay open. */
function payUri({chain, to, token = null, n = null}) {
  if (token) return `ethereum:${token}@${chain}/transfer?address=${to}${n ? `&uint256=${n}` : ""}`;
  return `ethereum:${to}@${chain}${n ? `?value=${n}` : ""}`;
}
const payLink = uri => location.protocol === "https:" ? `${location.origin}${location.pathname}#pay=${encodeURIComponent(uri)}` : uri;

/** Read a pasted or scanned request. It only ever fills in a form, so nothing is signed or opened by it. */
function readRequest(text) {
  let t = String(text).trim();
  if (t.length > 1500 || /[^!-~]/.test(t)) throw new Stop("This is not a payment request.");
  const at = t.indexOf("#pay=");
  if (at >= 0 && (at === 0 || /^https?:\/\//i.test(t))) try { t = decodeURIComponent(t.slice(at + 5)); } catch { throw new Stop("This payment link is damaged."); }
  if (/^0x[0-9a-f]{40}$/i.test(t)) return {chain: state.net, to: parseAddress(t), token: null, n: null};
  const m = /^ethereum:(?:pay-)?(0x[0-9a-f]{40})(?:@(\d{1,15}))?(\/transfer)?(?:\?([\w=.+&-]+))?$/i.exec(t);
  if (!m) throw new Stop("This is not an address or a payment request that this page can read.");
  const q = new URLSearchParams(m[4] ?? ""), whole = v => {                 // amounts such as 1.5e18 are allowed, as long as they are whole
    const x = /^(\d{1,78})(?:\.(\d{1,77}))?(?:e(\d{1,2}))?$/i.exec(v ?? ""), left = Number(x?.[3] ?? 0) - (x?.[2]?.length ?? 0);
    if (!x || left < 0 && !/^0*$/.test((x[1] + (x[2] ?? "")).slice(left))) throw new Stop("The amount in this request is not valid.");
    return left >= 0 ? BigInt(x[1] + (x[2] ?? "") + "0".repeat(left)) : BigInt((x[1] + x[2]).slice(0, left) || "0");
  };
  if (new Set(q.keys()).size !== [...q.keys()].length) throw new Stop("This payment request is not clear.");
  const chain = Number(m[2] ?? state.net), allowed = m[3] ? ["address", "uint256"] : ["value"];
  if (!netOf(chain)) throw new Stop(`This request is for network ${chain}, which this page does not know.`);
  if ([...q.keys()].some(k => !allowed.includes(k))) throw new Stop("This request asks for more than a payment, so it was not used.");
  if (m[3]) return {chain, token: parseAddress(m[1]), to: parseAddress(q.get("address") ?? ""), n: q.has("uint256") ? whole(q.get("uint256")) : null};
  return {chain, to: parseAddress(m[1]), token: null, n: q.has("value") ? whole(q.get("value")) : null};
}

/** What a request asks for, in words. Only a token that the owner has put into the list has a name here. */
function wishText(want) {
  const net = netOf(want.chain), a = want.token && assetAt(net, holder(), want.token), what = want.token ? a?.symbol ?? `of token ${brief(want.token)}` : net.coin;
  return `${want.n === null ? want.token && !a ? `Some ${what}` : what : want.token && !a ? `${amount(want.n, 0)} base units ${what}` : `${amount(want.n, a?.decimals ?? 18)} ${what}`} to ${brief(want.to)} on ${net.name}`;
}
/** Put a request into the form for sending. Without a wallet it waits until there is one. Then the owner sees it again, and nothing is sent without a review. */
async function fillIn(want) {
  const w = me(), net = netOf(want.chain);
  if (!w) return sheetFlow("To pay you need a wallet", async s => {
    state.want = want;
    const what = await s.menu([{icon: "plus", label: "Create a wallet", value: createWallet}, {icon: "restore", label: "Restore a wallet", value: restoreWallet}], {head: factsList([["To", twoLines(want.to)], ["Amount", want.n === null ? "Open" : want.token ? `${amount(want.n, 0)} base units of ${brief(want.token)}` : `${amount(want.n)} ${coinOf(want.chain)}`], ["Network", chainName(want.chain)]]), foot: quiet("The payment waits here until you have a wallet.")});
    s.close();
    what();
  });
  if (state.net !== net.id) switchTo(net.id);
  if (want.token && !assetAt(net, w.address, want.token)) {
    const a = await aboutContract(net, want.token);
    if (a.kind !== "erc20") throw new Stop("This request is for an NFT collection, not for a token.");
    await sheetFlow("Another token", async s => {
      await s.step({body: [para("This request asks for a token that is not in your list."), factsList([["Name", a.name], ["Symbol", a.symbol], ["Contract", twoLines(a.address)], ["Network", net.name]]), quiet("Anybody can copy a name. Compare the contract with a source that you trust.")], main: "Add it and go on", run: () => { store.save(d => { (d.assets[assetKey(net, w.address)] ??= []).push(a); }); }});
      s.close();
    });
    if (!assetAt(net, w.address, want.token)) return undefined;
    await lookAssets(net, w.address);
  }
  return sendSheet({asset: want.token ?? "coin", to: want.to, n: want.n, request: want});
}

const scanSheet = () => sheetFlow("Scan", async s => {
  let stop = () => {};
  s.onclose = () => stop();
  const file = h("input", {type: "file", accept: "image/*", class: "sr", tabindex: "-1", "aria-hidden": "true"}), paste = textInput({placeholder: "0x… or a payment link", class: "mono"}), view = h("div", {class: "photo"}, icon("scan"));
  const want = await new Promise((resolve, reject) => {
    const got = text => { try { const r = readRequest(text); stop(); resolve(r); return true; } catch (e) { toast(explain(e), true); return false; } };
    /** Look through the camera. `asked` is false for the first try, which may fail without a word. */
    const look_ = async asked => {
      if (!navigator.mediaDevices?.getUserMedia) { if (asked) throw new Stop("This browser gives the page no camera. Use a picture, or paste the text."); return; }
      let stream;
      stop();
      try { stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: "environment", width: {ideal: 1280}}, audio: false}); } catch { if (asked) throw new Stop("The camera was not allowed, or there is none."); return; }
      const video = h("video", {playsinline: true, muted: true, autoplay: true}), canvas = document.createElement("canvas"), c = canvas.getContext("2d", {willReadFrequently: true});
      video.muted = true; video.srcObject = stream;
      stop = () => { stream.getTracks().forEach(t => t.stop()); video.srcObject = null; stop = () => {}; };
      if (s.gone) { stop(); return; }
      put(view, video);
      await video.play().catch(() => {});
      for (let turn = 0, last = ""; video.srcObject && !s.gone; turn++) {
        await wait(120);
        if (!video.videoWidth) continue;
        const k = Math.min(1, 800 / Math.max(video.videoWidth, video.videoHeight));
        canvas.width = video.videoWidth * k; canvas.height = video.videoHeight * k;
        c.drawImage(video, 0, 0, canvas.width, canvas.height);
        const text = QR.scan(c.getImageData(0, 0, canvas.width, canvas.height), [turn % 3]);
        if (text && text !== last) { last = text; if (got(text)) return; }
      }
    };
    file.addEventListener("change", () => flow(async () => {
      if (!file.files[0]) return;
      const bitmap = await createImageBitmap(file.files[0]).catch(() => { throw new Stop("This file is not a picture."); });
      for (const top of [1000, 1800, 500]) {
        const k = Math.min(1, top / Math.max(bitmap.width, bitmap.height)), canvas = document.createElement("canvas");
        canvas.width = Math.max(1, bitmap.width * k); canvas.height = Math.max(1, bitmap.height * k);
        const c = canvas.getContext("2d");
        c.fillStyle = "#fff"; c.fillRect(0, 0, canvas.width, canvas.height); c.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        const text = QR.scan(c.getImageData(0, 0, canvas.width, canvas.height));
        if (text) { got(text); return; }
      }
      throw new Stop("No QR code was found in this picture.");
    }));
    s.step({body: [view, h("div", {class: "row two"}, button("Camera", () => flow(() => look_(true)), {icon: "camera"}), button("Picture", () => file.click(), {icon: "picture"}), file), field("Or paste it", paste)], main: "Use it", run: () => got(paste.value) ? true : STAY}).catch(reject);
    look_(false).catch(() => {});
  });
  s.close();
  await fillIn(want);
});

// ------------------------------------------------------------------ small sheets

const watchSheet = () => sheetFlow("Watch an address", async s => {
  const f = addressField("Address"), name = textInput({maxlength: 40, placeholder: "Optional"});
  const a = await s.step({body: [f, field("Name", name)], main: "Watch", run: () => f.read()});
  store.save(d => { if (!d.watch.some(x => same(x.address, a))) d.watch.push({address: a, name: visible(name.value.trim()) || `Address ${d.watch.length + 1}`}); });
  s.close();
  watchNow(a);
});
function watchNow(a) {
  vault.lock(); state.wallet = null; state.watch = a; state.batch = [];
  store.save(d => { d.current = {net: state.net, wallet: null, watch: a}; });
  go("wallet");
  look();
}

const walletsSheet = () => sheetFlow("Wallets", async s => {
  const draw = () => {
    const row = (name, address, on, run, more) => h("li", {class: "mine"}, h("button", {type: "button", "aria-pressed": String(on), onclick: run}, face(address), h("span", {class: "what"}, h("b", {}, name), h("small", {}, walletAt(address) ? `${PQ} ` : "", mono(brief(address)))), on ? icon("check", "go") : null), more);
    s.show(allWallets().length || store.data.watch.length ? h("ul", {class: "rows"}, allWallets().map(w => row(w.name, w.address, same(w.address, state.wallet), () => { s.close(); openWallet(w.address); })),
      store.data.watch.map(x => row(`${x.name}, watch only`, x.address, same(x.address, state.watch), () => { s.close(); watchNow(x.address); }, round("close", `Forget ${x.name}`, () => { store.save(d => { d.watch = d.watch.filter(y => y.address !== x.address); }); if (!walletAt(x.address)) forget(x.address); if (same(state.watch, x.address)) { state.watch = null; go("wallet"); } draw(); })))) : quiet("There is none on this device yet."),
    h("div", {class: "row two"}, button("Create wallet", () => { s.close(); createWallet(); }, {class: "main"}), button("Restore", () => { s.close(); restoreWallet(); })), button("Watch an address", () => { s.close(); watchSheet(); }, {class: "plain"}));
  };
  draw();
});

/** The account that pays the network for this wallet. `add` goes straight to filling it up. */
const gasSheet = (add = false) => sheetFlow("Gas account", async s => {
  const net = here(), w = me();
  if (!w) throw new Stop("Create a wallet first.");
  const own = ownGas(w, net), by = outside ?? (own?.address ? own : await needPayer(s, w, net));
  s.busy("One moment");
  const left = await balanceOf(net, by.address), old = [];
  for (const n of numbersOf(w)) { const a = w.data.gas?.[n]; if (a && a !== by.address) { const much = await balanceOf(net, a); if (much) old.push([n, much]); } }
  const fill = async () => { await fillGas(s, net, w, by, left + 1n); look(net); if (outside) return s.close(); s.title("Gas account"); return s.done({body: success("Gas has arrived")}); };
  if (add && by.kind === "own") return fill();
  const what = await s.menu(by.kind === "own" ? [{icon: "plus", label: "Add gas", value: "add"}, {icon: "out", label: "Move it to the PQ0X account", small: "All that is left", value: by.n, off: !left}, ...old.map(([n, much]) => ({icon: "out", label: `Empty the one of daily key ${n}`, small: `${coins(much)} ${net.coin}`, value: n})), {icon: "wallet", label: "Let a browser wallet pay instead", value: "browser"}]
    : [own && {icon: "pump", label: "Use the wallet's gas account", value: "own"}, {icon: "wallet", label: "Another browser wallet", value: "browser"}],
  {head: [h("div", {class: "worth"}, `${coins(left)} ${net.coin}`), factsList([[by.kind === "own" ? GAS : by.name, twoLines(by.address)], ["Pays for", labelled(PQ, w.address)], ["Network", net.name]]), quiet(by.kind === "own" ? `It pays the network, and your PQ0X account pays it back with every payment, all but about ${amount(D.left.coins, 0)} gas${net.dataFee ? " and the fee for data" : ""}. A payment also fills it up when it runs low. It is an ordinary account, not post quantum, so keep only a little in it.` : `${by.name} pays the gas. It cannot move anything in your wallet.`)]});
  if (what === "add") return fill();
  if (what === "own") { payWithBrowser(null); return s.close(); }
  if (what === "browser") { payWithBrowser(await pickPayer(s)); return s.close(); }
  return emptyGas(s, w, net, what);
});
/** Everything that is in a gas account goes into the wallet. */
async function emptyGas(s, w, net, n) {
  if (!vault.has(boxOf(w, n))) await openDaily(s, w, n);
  const from = {kind: "own", n, box: boxOf(w, n), address: await learnGas(w.address, n, boxOf(w, n))};
  s.busy("Working out the price");
  if (stale(facts(net))) await look(net);
  if (!["open", "ready"].includes(standing(net).kind) || !safe(w)) throw new Stop(`Your wallet is not ready on ${net.name}. Activate it first.`);
  const limit = Math.ceil(Number(await rpc(net, "eth_estimateGas", {from: from.address, to: w.address, value: "0x1"})) * 1.2), {most} = await feesOf(net), cost = BigInt(limit) * most;
  const value = await balanceOf(net, from.address) - cost * (net.dataFee ? 20n : 1n);      // where the network also charges for data, a few cents stay behind
  if (value <= 0n) throw new Stop("What is left does not even pay for the transfer.");
  await s.step({body: h("div", {class: "review"}, h("div", {class: "amount"}, h("small", {}, "Into your wallet"), h("strong", {}, `${coins(value)} ${net.coin}`)), factsList([["From", labelled(GAS, from.address)], ["To", labelled(PQ, w.address)], ["Network", net.name], ["Network fee", `at most ${coins(cost, true)} ${net.coin}`]])), main: "Move"});
  s.busy("Sending");
  let entry = null;
  const receipt = await sendFrom(from, net, {to: w.address, value, limit}, {most: cost, say: (t, hash) => { if (hash) entry ??= remember(w.address, net, {kind: "deposit", title: "From the gas account", amount: String(value), decimals: 18, unit: net.coin, from: from.address, hash}); s.busy(t); }}).catch(e => { if (!(e instanceof Unsure)) entry?.(failure(net, e, w.address)); throw e; });
  entry?.(outcome(net, receipt, w.address));
  look(net);
  return s.done({body: success("Moved")});
}

/** Whether this wallet gets the service fee of a network, as far as the last look can tell. Only then it can change the fee or pass it on, and only then More has an entry for it. */
const getsFee = (n, w = me()) => { const f = w ? factsOf(n, w.address).fee : null; return Boolean(f && same(f.coming.to, w.address)); };
/** What this form was used for last on this page: {address, net, texts, sent}. The form begins with what the chosen network has, and offers this one with a button to the same wallet on its other networks. `sent` is
    false for a request that was saved for offline signing: nobody but its owner knows what became of that. */
let lastFee = null;
/** The service fee of a network, for the wallet that gets it. Its keys announce another fee or name another receiver, with a payment that sends nothing: one call to PQ0X, which has to be signed like any other. */
const serviceFeeSheet = () => sheetFlow("Service fee", async s => {
  const w = me(), mine_ = networks().filter(n => getsFee(n, w)), net = getsFee(here(), w) ? here() : await s.menu(mine_.map(n => ({picture: coin(n), id: n.id, label: netName(n), small: feeNow(n, factsOf(n, w.address)), value: n})), {head: para("Choose the network.")});
  if (net.id !== state.net) { s.close(); switchTo(net.id); return serviceFeeSheet(); }
  s.busy("Looking");
  await look(net);
  const f = facts(net), {fee} = f, home = w.identity.home, now = fee && factsList(feeRows(net, f));
  if (!fee) throw new Stop(f.error ?? f.no ?? "The network did not say what the fee is.");
  if (!same(fee.coming.to, w.address)) return s.done({body: [note("", "Another address gets the fee now, and only that one can change it."), now]});
  if (!f.status) {
    const now_ = await s.step({body: [note("", strong(`Activate this wallet on ${net.name} first.`), "It gets the fee there already. To change it or to pass it on, the wallet has to be active on this network."), now], main: "Activate", extra: [["Later", () => false, {class: "plain"}]]});
    s.close();
    if (now_) openAccount(me());
    return undefined;
  }
  const acc = accountOn(w, net), coming = fee.start > clockOf(net) ? note("", strong("A change is on its way."), "A new one takes its place, and starts 24 hours after that.") : null;
  const what = await s.menu([{icon: "fees", label: "Change the fee", small: "Starts 24 hours later", value: "fee"}, {icon: "wallet", label: "Choose who gets it", small: "At once, and for good", value: "who"}], {head: [coming, now]});
  let typed = null, r = null;
  if (what === "who") {
    const form = receiverForm(home, "Another PQ0X account of yours, or of whoever takes over.");
    s.title("Who gets the service fee");
    r = await s.prepare({body: [note("warn", strong("You give the fee away."), `The new address gets the fee on ${net.name} at once, and only that one can change it or pass it on. Other networks stay as they are.`), form.el], main: "Continue", run: form.read}, async to => {
      if (same(to, w.address)) throw new Stop("This wallet gets the fee already.");
      s.busy("Checking");
      const c = receiverCall(home, net, fee, to);
      await handOver(s, to, {nets: [net], found: await accountsAt(home, to, [net, netOf(29)]), says: () => feeLine(fee), giver: "This wallet"});
      s.busy("Checking");
      return payment(s, w, acc, [c]);
    });
  } else {
    const form = feeForm(feeTexts(net, fee.coming)), last = lastFee && same(lastFee.address, w.address) && lastFee.net !== net.id && netOf(lastFee.net);
    s.title("Change the fee");
    r = await s.prepare({body: [coming, quiet(`The form begins with what ${net.name} has now. A change starts 24 hours after you send it. The contract allows 0.5% or a price of 10 whole units of a token at most.`), ...form.el,
      last ? h("p", {}, textLink(`Fill in what you have ${lastFee.sent ? "sent to" : "saved for"} ${last.name}`, () => form.fill(lastFee.texts))) : null], main: "Review", id: "review", run: form.read}, async x => {
      typed = x.texts;
      s.busy("Checking");
      return payment(s, w, acc, [feeCall(home, await form.on(net, x))]);
    });
  }
  const end = await carryOut(s, walletAt(w.address), acc, r);
  if (typed) lastFee = {address: w.address, net: net.id, texts: typed, sent: !end.saved};
  return undefined;
});

const howSheet = () => sheetFlow("How it works", async s => {
  const said = h("strong", {}, "Send 1 token"), result = h("span", {class: "tag"}, "Not signed yet"), words = quiet("Makes a throwaway key on this device and signs the sentence. Nothing is sent.");
  let made = null, one = true;
  const go_ = button("Sign it here", () => flow(async () => {
    go_.disabled = true;
    try {
      if (!made) {
        result.textContent = "Signing…";
        const secret = X.random(32), [pk] = await vault.ask("backups", [secret]), start = performance.now(), [signature] = await vault.ask("signBackup", secret, [messageHash("Send 1 token")]);
        made = {pk, signature};
        words.textContent = `Signed in ${((performance.now() - start) / 1000).toFixed(1)} seconds, ${amount(signature.length, 0)} bytes. Now change the sentence.`;
      } else one = !one;
      said.textContent = one ? "Send 1 token" : "Send 10 tokens";
      const good = await vault.ask("verify", messageHash(said.textContent), made.signature, made.pk);
      result.textContent = good ? "The signature fits" : "The signature does not fit"; result.className = `tag ${good ? "good" : "bad"}`;
      go_.lastChild.textContent = one ? "Change it to 10 tokens" : "Change it back";
    } finally { go_.disabled = false; }
  }));
  await s.step({body: [points([["shield", strong("Non-custodial. "), "Your keys – your coins. The wallet is a small contract, and only your signatures move what is in it."], ["lock", strong("Post quantum. "), "The signatures follow the NIST standard SLH-DSA, which rests on SHA-256 alone."], ["key", strong("Four keys. "), "A daily key pays. Three backup keys on paper can freeze the wallet and replace every key."], ["pump", strong("It pays its own gas. "), "A small gas account sends the transactions, and the wallet pays it back."], ["info", strong("Not covered: "), "the network itself, token contracts, bridges, your device, and permissions that you give."]]),
    h("div", {class: "note"}, h("div", {class: "spread"}, said, result), words, go_)], main: null});
});

/** The wallet page at an address of this website, as it is there now: {text, version, contract, creator, sum, listed}. What it is comes from the file itself, never from the page that is open. `listed` is the SHA-256 that the
    list of the same website has for it, or nothing without a list. null if there is no wallet page. */
async function pageAt(folder, name) {
  const get = file => fetch(new URL(file, folder), {cache: "no-cache"}).then(r => r.ok ? r.text() : null).catch(() => null), [text, list] = await Promise.all([get(name), get("SHA256SUMS")]);
  let says = null;
  try { says = JSON.parse(/<script type="application\/json" id="data">([^<]+)</.exec(text)[1]); } catch { return null; }
  if (says.page !== "wallet" || !/^\d+(\.\d+)+(-\w+)?$/.test(says.version) || !/^\d+(\.\d+)+$/.test(says.contract)) return null;
  return {text, version: says.version, contract: says.contract, creator: text.match(/<meta name="pq0x-creator" content="([^"]*)"/)?.[1] ?? "", sum: hex(X.sha256(utf8(text))), listed: (list ?? "").split("\n").map(x => x.split("  ")).find(x => x[1] === name)?.[0] ?? ""};
}
const localSheet = () => sheetFlow("Run it locally", async s => {
  const web = /^https?:$/.test(location.protocol), area = h("div", {class: "stack"}), called = version => `PQ0X ${version.replace("-", " ")}`;
  /** Save a page under the name of what it is. A file whose number is another one than in the website's own list is never saved. If the list does not come or does not have the file, it is saved, and the sheet says that nothing was compared. */
  const save = p => {
    if (p.listed && p.listed !== p.sum) throw new Stop(`This file is not the one that SHA256SUMS ${D.site ? "of this website" : "next to it"} lists. The website may be changing right now. Try again in a few minutes, and do not use it if that does not help.`);
    const name = `PQ0X-v${p.version}-wallet.html`, mine = !D.site && creatorHere() ? p.text.replace(/(<meta name="pq0x-creator" content=")[^"]*"/, `$1${creatorHere()}"`) : p.text;
    saveFile(name, mine, "text/html");
    put(area, factsList([["Saved", name], ["SHA-256 of the file", mono(hex(X.sha256(utf8(mine))))], mine !== p.text && ["Before your installation was written into it", mono(p.sum)]]),
      p.listed ? points([["check", `SHA256SUMS ${D.site ? "of this website" : "next to it"} has the same number${mine === p.text ? "" : ", the second one"}.`]]) : note("warn", strong("Nothing was compared."), `SHA256SUMS ${D.site ? "of this website" : "next to it"} did not come, or does not have this file. Compare ${mine === p.text ? "the number above" : "the second number"} with the one of the release yourself.`));
  };
  /** A tab can be older than the website. Then its own wallet page may still be there, in the folder of its contract. */
  const download = async () => {
    const old = archived(location.pathname), root = new URL(old ? "../" : "./", location.href.split("#")[0]), file = old ? `${old}/index.html` : location.pathname.split("/").pop() || "index.html", now = await pageAt(root, file);
    if (!now) throw new Stop("The browser did not give the file. Save the page with the browser's own menu.");
    if (now.version === D.version && now.contract === D.contract && (!D.site || same(now.creator, creatorHere() ?? ""))) return save(now);
    const kept = old || !D.site ? null : await pageAt(root, `${D.contract}/index.html`), mine = kept?.version === D.version && same(kept.creator, creatorHere() ?? "") ? kept : null;
    put(area, note("warn", strong(now.version === D.version ? "This website belongs to another PQ0X now." : `This website has ${called(now.version)} now.`), `The page that you have open is ${called(D.version)}. ${now.contract === D.contract && same(now.creator, creatorHere() ?? "") ? "Both open the same wallets." : "The new one does not open the wallets of this page. They need the page that they were made with."}`),
      mine ? button(`Save ${called(D.version)}`, () => flow(() => save(mine)), {class: "main", icon: "download"}) : null, button(now.version === D.version ? "Save the new page" : `Save ${called(now.version)}`, () => flow(() => save(now)), {class: mine ? "" : "main", icon: "download"}), button("Load the new page", () => location.reload(), {icon: "refresh"}));
    return undefined;
  };
  await s.step({body: [para("The whole wallet is one HTML file. No server sees your keys."), web ? button("Download this page", () => flow(download), {class: "main", icon: "download"}) : note("good", "You are running a local copy."), area, points([["file", "Open the file with a double click."], ["offline", "Offline you can make wallets, check phrases and sign requests."], ["restore", "Each place that the page is opened from remembers its own wallets. Bring yours along with a backup file."]])], main: null});
});

/** Everything that this page keeps in the browser, gone at once. */
const eraseSheet = () => sheetFlow("Erase everything", async s => {
  const list = allWallets(), yes = tick(list.length ? "I have a backup file of every wallet, and its passphrase" : "Yes, erase it", null, {onchange: () => s.form.allow(yes.input.checked)});
  await s.step({body: [para("This deletes all that this page keeps in this browser: wallets with their daily keys and gas accounts, watched addresses, assets, activity, networks and settings."), list.length ? factsList(list.map(w => [w.name, mono(brief(w.address))])) : null,
    quiet("Coins stay where they are. Files that you have saved stay too."), yes], main: "Erase", danger: true, off: true});
  vault.lock();
  store.erase();
  location.reload();
});

const moreSheet = () => sheetFlow("More", async s => {
  const dark = document.documentElement.dataset.theme === "dark", to = (i, label, run) => ({icon: i, label, run: () => { s.close(); run(); }});
  s.show(rows([to("wallet", "Wallets", walletsSheet), me() && to("pump", "Gas account", () => gasSheet()), to("offline", "Offline signing", offlineTools), networks().some(n => getsFee(n)) && to("fees", "Service fee", serviceFeeSheet)]), rows([to("fees", "Fees", () => go("fees")), to("stats", "Stats", () => go("stats")), to("book", "Guide", () => go("guide"))]),
    rows([to("sliders", "Network settings", () => nodeSettings()), !D.site && to("box", "PQ0X installation", creatorSheet), to(dark ? "sun" : "moon", dark ? "Light mode" : "Dark mode", () => setTheme(dark ? "light" : "dark")), to("download", "Run locally", localSheet), to("close", "Erase everything", eraseSheet)]),
    h("p", {class: "row mid links"}, textLink("Terms", () => showDoc("terms")), textLink("Privacy", () => showDoc("privacy")), textLink("Risks", () => showDoc("legal")), textLink("License", () => showDoc("license")), textLink("Parts by others", () => showDoc("notices"))));
});

// ------------------------------------------------------------------- networks

function switchTo(id) {
  if (id === state.net) return;
  state.net = id; state.batch = [];
  store.save(d => { d.current = {net: id, wallet: state.wallet, watch: state.watch}; });
  go(state.view);
  look();
}
const nodeSettings = (id = state.net) => settingsSheet(id, gone => { if (state.net === gone) state.net = 29; seen.clear(); go(state.view); look(); });
const newNetwork = () => addNetwork(net => switchTo(net.id));
/** A network in a list, with how the wallet stands there if that is known. */
function netRow(n, run) {
  const w = me(), f = factsOf(n, subject()), st = f.time || f.error || f.busy ? standing(n, w, f) : null, old = !st && Boolean(w && newerElsewhere(w, n)), tone = st?.early || st?.old || old ? "warn" : {open: "good", ready: "good", installed: "good", frozen: "bad", no: "bad"}[st?.kind] ?? "", word = st ? st.word : old ? "Old key" : w ? w.identity.chains[n.id] ? "Listed" : "" : "";
  return {picture: coin(n), id: n.id, label: netName(n), small: `${n.coin}${n.test ? ", test network" : ""}`, value: [word ? h("span", {class: `tag ${tone}`}, word) : null, f.balance ? h("small", {}, `${short(f.balance)} ${n.coin}`) : null], run};
}
const networkSheet = () => sheetFlow("Network", async s => {
  const list = h("div", {}), draw = (t = "") => put(list, rows(fitting(networks(), t).map(n => ({...netRow(n, () => { s.close(); switchTo(n.id); }), ...(n.id === state.net ? {end: "check"} : {})}))));
  draw();
  s.show(finder("Find a network", draw), list, button("Add a network", () => { s.close(); newNetwork(); }, {class: "plain", icon: "plus"}));
});

/** One network in detail. */
const aboutNetwork = n => sheetFlow(netName(n), async s => {
  const f = factsOf(n, subject()), w = me(), home = w?.identity.home ?? homeHere();
  if (stale(f)) { s.busy("Looking"); await look(n); }
  const st = standing(n, w, f), kind = st.early || st.old ? "warn" : {no: "bad", frozen: "bad", silent: "warn", unlisted: "warn", changed: "warn", open: "good", ready: "good", installed: "good"}[st.kind] ?? "", here_ = () => { if (state.net !== n.id) switchTo(n.id); };
  const what = await s.menu([n.id !== state.net && {icon: "check", label: "Use this network", value: () => { here_(); go("wallet"); }}, w && ["ready", "unlisted"].includes(st.kind) && {icon: "unlock", label: "Activate", small: st.kind === "ready" ? "Once for this network" : "Takes two backup keys", value: () => { here_(); openAccount(me()); }}, n.explorer && {icon: "network", label: "Explorer", small: host(n.explorer), value: () => open(home ? exploreAddress(n, home.at.PQ0X) : n.explorer, "_blank", "noopener,noreferrer")}, {icon: "sliders", label: "Node", small: n.node ? host(n.node) : "None yet", value: () => nodeSettings(n.id)}],
    {head: [note(kind, strong(`${st.word}.`), st.text), n.nfts ? note("warn", n.nfts) : null, changeNote(n, f), (f.tests ?? []).length ? points(f.tests.map(x => [x.ok ? "check" : "close", x.title])) : null, factsList([["Chain ID", String(n.id)], ["Coin", n.coin], ...feeRows(n, f), home && ["PQ0X contract", twoLines(home.at.PQ0X)]])]});
  s.close();
  what();
});

function networksView() {
  const list = h("div", {}), every = round("refresh", "Look at all", () => flow(async () => { every.disabled = true; const queue = networks(), next = async () => { while (queue.length) await look(queue.shift()); }; try { await Promise.all([next(), next(), next(), next()]); } finally { every.disabled = false; } }));
  let text = "";
  const update = () => put(list, rows(fitting(networks(), text).map(n => netRow(n, () => aboutNetwork(n)))));
  return {el: h("div", {class: "narrow"}, h("div", {class: "title"}, h("h1", {}, "Networks"), h("span", {class: "row"}, every, round("plus", "Add a network", newNetwork))), finder("Find a network", t => { text = t; update(); }), list,
    h("ul", {class: "rows"}, h("li", {}, h("a", {href: "https://genesisl1.com/bridge.html", target: "_blank", rel: "noopener noreferrer"}, h("span", {class: "pic"}, icon("swap")), h("span", {class: "what"}, h("b", {}, "Bridge wL1"), h("small", {}, "Works with a browser wallet")), icon("out", "go"))))), update};
}

// ------------------------------------------------------------------ contracts

const TEMPLATES = {
  "ERC-20 token": "function name() view returns (string)\nfunction symbol() view returns (string)\nfunction decimals() view returns (uint8)\nfunction totalSupply() view returns (uint256)\nfunction balanceOf(address owner) view returns (uint256 balance)\nfunction allowance(address owner, address spender) view returns (uint256)\nfunction transfer(address to, uint256 amount) returns (bool)\nfunction approve(address spender, uint256 amount) returns (bool)\nfunction transferFrom(address from, address to, uint256 amount) returns (bool)",
  "ERC-721 NFT": "function name() view returns (string)\nfunction symbol() view returns (string)\nfunction ownerOf(uint256 id) view returns (address)\nfunction balanceOf(address owner) view returns (uint256)\nfunction tokenURI(uint256 id) view returns (string)\nfunction getApproved(uint256 id) view returns (address)\nfunction isApprovedForAll(address owner, address operator) view returns (bool)\nfunction safeTransferFrom(address from, address to, uint256 id)\nfunction approve(address to, uint256 id)\nfunction setApprovalForAll(address operator, bool allowed)",
  "ERC-1155 tokens": "function balanceOf(address owner, uint256 id) view returns (uint256)\nfunction balanceOfBatch(address[] owners, uint256[] ids) view returns (uint256[])\nfunction uri(uint256 id) view returns (string)\nfunction isApprovedForAll(address owner, address operator) view returns (bool)\nfunction safeTransferFrom(address from, address to, uint256 id, uint256 amount, bytes data)\nfunction setApprovalForAll(address operator, bool allowed)",
  "Governor": "function proposalThreshold() view returns (uint256)\nfunction state(uint256 proposal) view returns (uint8)\nfunction hasVoted(uint256 proposal, address voter) view returns (bool)\nfunction proposalVotes(uint256 proposal) view returns (uint256 against, uint256 for, uint256 abstain)\nfunction castVote(uint256 proposal, uint8 support) returns (uint256)\nfunction castVoteWithReason(uint256 proposal, uint8 support, string reason) returns (uint256)",
  "Wrapped coin": "function balanceOf(address owner) view returns (uint256)\nfunction deposit() payable\nfunction withdraw(uint256 amount)",
};

/** "(address a, uint256 b)[] calls" as {type, name}. */
function parameter(text) {
  const t = text.trim().replace(/^tuple\s*(?=\()/, "");
  if (t.startsWith("(")) {
    let depth = 0, end = 0;
    for (; end < t.length; end++) { depth += (t[end] === "(") - (t[end] === ")"); if (!depth) break; }
    const rest = /^((?:\[\d*\])*)\s*(.*)$/.exec(t.slice(end + 1));
    return {type: `(${parts(t.slice(1, end)).map(x => parameter(x).type).join(",")})${rest[1]}`, name: rest[2].split(/\s+/).pop()};
  }
  const [type, ...rest] = t.split(/\s+/), full = type.replace(/^(u?int)(?=$|\[)/, "$1256");
  if (!/^(address|bool|string|bytes\d{0,2}|u?int\d{1,3})(\[\d*\])*$/.test(full)) throw new Stop(`The type ${type} is not known.`);
  return {type: full, name: rest.filter(x => !["memory", "calldata", "storage", "payable", "indexed"].includes(x)).pop() ?? ""};
}
/** Functions and the constructor, from JSON, from what a compiler writes, or from one line for each function. */
function parseAbi(input) {
  const text = input.trim(), out = {functions: [], creator: null};
  if (/^[[{]/.test(text)) {
    let j;
    try { j = JSON.parse(text); } catch { throw new Stop("This is not valid JSON."); }
    const list = Array.isArray(j) ? j : j.abi ?? j.output?.abi;
    if (!Array.isArray(list)) throw new Stop("There is no ABI in this JSON.");
    if (list.length && list.every(x => typeof x === "string")) return parseAbi(list.join("\n"));
    const typeOf = i => i.type.startsWith("tuple") ? `(${(i.components ?? []).map(typeOf).join(",")})${i.type.slice(5)}` : i.type, shape = l => (l ?? []).map(i => ({type: parameter(typeOf(i)).type, name: String(i.name ?? "")}));
    for (const f of list.filter(x => ["function", "constructor"].includes(x?.type))) {
      const state = f.stateMutability ?? (f.constant ? "view" : f.payable ? "payable" : ""), x = {name: f.name, inputs: shape(f.inputs), outputs: shape(f.outputs), view: ["view", "pure"].includes(state), payable: state === "payable"};
      if (f.type === "constructor") out.creator = x; else if (/^[A-Za-z_$][\w$]*$/.test(f.name ?? "")) out.functions.push(x); else throw new Stop("A function in this ABI has no proper name.");
    }
  } else for (const line of text.split("\n").map(x => x.trim().replace(/;$/, "")).filter(x => x && !/^((event|error)\s|(receive|fallback)\s*\(|\/\/)/.test(x))) {
    const m = /^(?:(constructor)|(?:function\s+)?([A-Za-z_$][\w$]*))\s*\(/.exec(line);
    if (!m) throw new Stop(`This line is not a function: ${line.slice(0, 60)}`);
    let depth = 0, end = m[0].length - 1;
    for (; end < line.length; end++) { depth += (line[end] === "(") - (line[end] === ")"); if (!depth) break; }
    const rest = line.slice(end + 1), back = /returns\s*\((.*)\)\s*$/.exec(rest), x = {name: m[2], inputs: parts(line.slice(m[0].length, end)).map(parameter), outputs: back ? parts(back[1]).map(parameter) : [], view: /\b(view|pure)\b/.test(rest), payable: /\bpayable\b/.test(rest)};
    if (m[1]) out.creator = x; else out.functions.push(x);
  }
  return out;
}
const signatureText = f => `${f.name}(${f.inputs.map(i => i.type).join(",")})`;
const valueName = (i, n) => `${visible(i.name) || `Value ${n + 1}`} (${i.type})`;
const shown = v => v instanceof Uint8Array ? hx(v) : Array.isArray(v) ? `[${v.map(shown).join(", ")}]` : typeof v === "string" ? visible(v) : String(v);

/** What this page knows about the calls that it has made itself. The review uses it to read the values back, out of the bytes that get signed. */
const readers = new Map(), readerOf = (chain, c) => `${Number(chain)} ${checksum(c.target)} ${hex(bytes(c.data).slice(0, 4))}`;
const readBack = (chain, c) => { try { return readers.get(readerOf(chain, c))?.(bytes(c.data)) ?? null; } catch { return null; } };

/** One field for each value that a function takes. */
function valueFields(inputs) {
  const fields = inputs.map((i, n) => {
    const label = valueName(i, n), list = /[\])]$/.test(i.type), f = i.type === "address" ? addressField(label) : field(label, i.type === "bool" ? select([["true", "true"], ["false", "false"]], "true") : textInput({placeholder: list ? '["1", "2"]' : /^u?int/.test(i.type) ? "0" : i.type === "string" ? "" : "0x…"}), {hint: list ? "As a JSON list, with numbers in quotes." : ""});
    f.value = () => {
      const t = f.input.value;
      if (i.type === "address") return f.read();
      if (i.type === "bool") return t === "true";
      if (list) { try { return fromJSON(t); } catch { throw new Stop(`${label}: write it like ["1", "2"].`); } }
      if (i.type === "string") return t;
      if (!t.trim()) throw new Stop(`Enter this first: ${label}.`);
      return t.trim();
    };
    return f;
  });
  return {el: fields, values: () => encode(inputs.map(i => i.type), fields.map(f => f.value()))};
}

function contractsView() {
  const net = here(), tool = h("div", {}), draw = k => { state.contracts = k; put(tool, k === "deploy" ? deployTool(net) : interactTool(net)); }, seg = segments("What to do", [["interact", "Use one"], ["deploy", "Deploy"]], state.contracts ?? "interact", draw);
  draw(state.contracts ?? "interact");
  return {el: h("div", {class: "narrow"}, h("div", {class: "title"}, h("h1", {}, "Contracts"), seg), tool), update() {}};
}

function interactTool(net) {
  const address = addressField("Contract"), names = Object.keys(TEMPLATES), which = select([...names.map(n => [n, n]), ["custom", "Your own ABI"]], names[0], () => load()), custom = h("textarea", {rows: 6, spellcheck: "false", class: "mono", placeholder: "function stake(uint256 amount)"}), customField = field("ABI", custom);
  const method = select([], "", () => pickMethod()), body = h("div", {class: "stack"}), result = h("div", {}), seg = segments("Kind of function", [[false, "Read"], [true, "Write"]], false, v => { write = v; fill(); });
  let abi = {functions: []}, write = false, fields = null, value = null;
  custom.addEventListener("input", () => load());
  const current = () => abi.functions.filter(f => f.view !== write)[method.value];
  function load() {
    customField.hidden = which.value !== "custom";
    customField.say("JSON, or one function for each line.");
    try { abi = which.value === "custom" ? custom.value.trim() ? parseAbi(custom.value) : {functions: []} : parseAbi(TEMPLATES[which.value]); } catch (e) { abi = {functions: []}; customField.say(e.message, true); }
    fill();
  }
  function fill() { const list = abi.functions.filter(f => f.view !== write); put(method, ...list.map((f, i) => h("option", {value: i}, signatureText(f)))); method.disabled = !list.length; pickMethod(); }
  function pickMethod() {
    const f = current();
    put(result);
    if (!f) { put(body, quiet(which.value === "custom" && !custom.value.trim() ? "Enter an ABI first." : `There is no function to ${write ? "write" : "read"}.`)); return; }
    fields = valueFields(f.inputs);
    value = f.payable ? field(`${net.coin} to send along`, textInput({inputmode: "decimal", placeholder: "0"})) : null;
    const data = () => join(selector(signatureText(f)), fields.values()), make = async (w, on) => {
      const c = call(address.read(), value?.input.value.trim() ? units(value.input.value, 18) : 0n, data());
      readers.set(readerOf(on.id, c), raw => ({head: "In the words of the ABI that you gave:", rows: [["Method", signatureText(f)], ...exactly(f.inputs.map(i => i.type), raw.slice(4)).map((v, n) => [valueName(f.inputs[n], n), shown(v)])]}));
      return [c];
    };
    put(body, ...fields.el, value, write ? h("div", {class: "row two"}, button("Review", () => act("Contract call", make), {class: "main"}), button("Add to batch", () => act("", make, {batch: true})))
      : button("Read", () => flow(async () => {
        const to = address.read();
        if (!(await codeAt(net, to)).length) throw new Stop(`There is no contract at this address on ${net.name}.`);
        let got;
        try { got = await ethCall(net, to, data(), holder() ?? ZERO); } catch (e) { if (e instanceof NodeError) throw new Stop(`The contract refused: ${explain(e)}`); throw e; }
        let text;
        try { text = f.outputs.length ? decode(f.outputs.map(o => o.type), got).map((v, i) => `${f.outputs[i].name || f.outputs[i].type}: ${shown(v)}`).join("\n") : "The call gave nothing back."; } catch { text = `The answer does not fit this ABI:\n${hx(got)}`; }
        put(result, raw(text, {role: "status"}));
      }), {class: "main"}), textLink("Show the encoded call", () => flow(async () => { put(result, raw(hx(data()))); })));
  }
  load();
  return h("div", {class: "stack wide"}, address, h("div", {class: "joined"}, field("Interface", which), seg), customField, field("Function", method), body, result, quiet(`On ${net.name}. An ABI only describes functions. Compare the contract with a source that you trust.`));
}

/** Deploys through the small public contract that also installs PQ0X. It is the deterministic deployment proxy by Arachnid. */
function deployTool(net) {
  const code = h("textarea", {rows: 6, spellcheck: "false", class: "mono", placeholder: "0x6080… or the JSON file of a compiler"}), file = h("input", {type: "file", accept: ".json,.bin,.txt"}), salt = textInput({value: hx(X.random(32)), class: "mono"}), value = textInput({inputmode: "decimal", placeholder: "0"}), args = h("div", {class: "stack"}), result = h("div", {});
  let parsed = null, fields = null;
  file.addEventListener("change", () => flow(async () => { if (file.files[0]) { if (file.files[0].size > 4e6) throw new Stop("This file is too large."); code.value = (await file.files[0].text()).trim(); read_(); } }));
  code.addEventListener("input", () => read_());
  const read_ = () => {
    parsed = null; fields = null;
    codeField.say("");
    const t = code.value.trim();
    if (!t) return put(args);
    try {
      let hexes = t, creator = null;
      if (t.startsWith("{")) {
        const j = JSON.parse(t), b = j.bytecode?.object ?? j.bytecode ?? j.evm?.bytecode?.object ?? j.data?.bytecode?.object;
        if (typeof b !== "string") throw new Stop("There is no creation code in this file. Choose the file of a single contract.");
        hexes = b; creator = j.abi ? parseAbi(JSON.stringify(j.abi)).creator : null;
      }
      if (/__/.test(hexes)) throw new Stop("This code still needs the addresses of its libraries.");
      const raw = bytes(hexes);
      if (!raw.length) throw new Stop("This code is empty.");
      parsed = {raw, payable: creator?.payable ?? false};
      fields = valueFields(creator?.inputs ?? []);
      put(args, ...fields.el);
      codeField.say(`${amount(raw.length, 0)} bytes of creation code.`);
    } catch (e) { codeField.say(e instanceof Stop ? e.message : "This is not the code of a contract.", true); put(args); }
    return undefined;
  };
  const codeField = field("Creation code", code);
  async function plan() {
    if (!parsed) throw new Stop("Enter the creation code of the contract.");
    const init = join(parsed.raw, fields.values()), s = bytes(salt.value.trim()), by = (me()?.identity.home ?? homeHere())?.at.Deployer;
    if (s.length !== 32) throw new Stop("The salt has 32 bytes, 0x and 64 characters.");
    if (init.length > 49152) throw new Stop("This contract is too large for one transaction.");
    if (!by) throw new Stop("Choose the PQ0X installation first. Its deployer is used here.");
    if (hx(keccak(await codeAt(net, by))) !== D.deployer) throw new Stop(`The deployer of PQ0X is not on ${net.name} yet.`);
    const address = create2(by, s, keccak(init));
    if ((await codeAt(net, address)).length) throw new Stop(`There is a contract at ${address} already. Choose another salt.`);
    return {by, data: join(s, init), address};
  }
  const make = async (w, on) => {
    const p = await plan(), c = call(p.by, value.value.trim() ? units(value.value, 18) : 0n, p.data);
    put(result, raw(p.address));
    readers.set(readerOf(on.id, c), raw => ({head: "This is the deployer of PQ0X. It makes a new contract:", rows: [["Address", create2(p.by, raw.slice(0, 32), keccak(raw.slice(32)))], ["Creation code", `${amount(raw.length - 32, 0)} bytes`], ["Salt", hx(raw.slice(0, 32))]]}));
    return [c];
  };
  return h("div", {class: "stack wide"}, codeField, field("Or a file", file), args, fold("Options", field("Salt", salt, {hint: "The same code with the same salt gets the same address on every network."}), field(`${net.coin} for the constructor`, value)),
    note("", "The constructor sees the deployer as its caller, not your wallet. If the contract needs an owner, give it your wallet's address as a value."),
    h("div", {class: "row two"}, button("Review", () => act("Deploy a contract", make), {class: "main"}), button("Show the address", () => flow(async () => { const p = await plan(); put(result, raw(`${p.address}\nThe place is free. Send nothing there before the contract exists.`, {role: "status"})); }))), result);
}

// ----------------------------------------------------------------------- fees

const ACTIONS = [["coins", "Send coins"], ["token", "Send a token"], ["guarded", "Send coins, high security"], ["open", "Activate"], ["unlisted", "Activate where it is not listed"], ["freeze", "Freeze"], ["unfreeze", "Start again"], ["daily", "New daily key"], ["checker", "Another signature checker"]];

/** The part that a transaction offers on top of what it uses, so that it never runs out of gas. It is charged on some networks. */
const SPARE = .15;

/** Coin prices that somebody has asked for on this page, as pricesOf() gives them. They are not kept, so an old one never looks like a new one. */
const coinPrices = {};
/** What a network takes for an action: an example for one network, and a comparison of all of them. Both show what `told` and the two fields say at this moment, so they cannot differ. */
function feesView() {
  /** What each network has said last, all of it at the same time: {what, time, gwei, dearer, more}, or {what, why} if no answer came. `more` is what it takes for the data of the action `what` and for its operator, null if it does
      not tell. `asking` has the networks that have not answered the last question yet, and `unpriced` those without a price for their coin. */
  const told = {}, asking = new Map(), unpriced = new Set();
  /** Which of the two fields has something that a person has typed. That counts for the chosen network, until live prices take its place or another network is chosen. */
  const own = {gas: false, price: false};
  let compared = false;
  const said = quiet(""), top = h("div", {class: "bill"}), table = h("div", {}), net_ = () => netOf(which.value);
  const which = select(networks().map(n => [n.id, netName(n)]), state.feeNet ?? state.net, () => { state.feeNet = Number(which.value); own.gas = own.price = false; show(); const t = told[which.value]; if (t?.what !== action.value || t.why || Date.now() - t.time > 60000) ask(net_()); });
  const action = select(ACTIONS, "coins", () => { askAll([...new Set([net_(), ...(compared ? Object.keys(told).map(netOf) : [])])]); }), gasPrice = textInput({inputmode: "decimal", placeholder: "…"}), price = textInput({inputmode: "decimal", placeholder: "Optional"});
  for (const [key, input] of [["gas", gasPrice], ["price", price]]) input.addEventListener("input", () => { own[key] = Boolean(input.value.trim()); if (key === "price") unpriced.delete(net_().id); draw(); });
  const num = i => { const t = i.value.trim().replace(",", "."); return /^\d+(\.\d+)?$/.test(t) ? Number(t) : null; }, usd = v => v >= .01 ? `$${v.toFixed(2)}` : v > 0 ? "less than 1 cent" : "$0", figure = v => v >= 1000 ? String(Math.round(v)) : String(Number(v.toPrecision(4)));
  /** Average gas on test chains. Where new storage costs more already, activating does too. */
  const gasFor = (n, dear = told[n.id]?.dearer) => ((dear ? D.costsNext[action.value] : null) ?? D.costs[action.value]) + (action.value === "open" ? 0 : n.moreGas ?? 0), pays = () => ["coins", "token", "guarded"].includes(action.value);
  const spareOf = (n, gas = gasFor(n)) => chargesAll(n) ? Math.round(gas * SPARE / 1000) * 1000 : 0;
  /** Everything that a network takes for this action: `all` in its coin and `dollars`, with `gas`, `more` and the `rate` in gwei behind it. `lacks` says that it does not tell what it takes for data. As long as an answer is
      missing there is no sum. */
  function billOf(n) {
    const t = asking.has(n.id) ? null : told[n.id], mine = n.id === net_().id, rate = mine ? num(gasPrice) : t?.gwei ? Number(t.gwei) : null, coin_ = mine ? num(price) : coinPrices[n.price]?.usd ?? null;
    const more = !n.dataFee ? {data: 0n, operator: 0n} : !t ? undefined : t.why ? null : t.what === action.value ? t.more : undefined, gas = rate === null ? null : (gasFor(n) + spareOf(n)) * rate / 1e9;
    const all = gas === null || more === undefined ? null : gas + (more ? Number(more.data + more.operator) / 1e18 : 0);
    return {rate, gas, more, lacks: more === null, all, dollars: all === null || coin_ === null ? null : all * coin_};
  }
  function draw() {
    const n = net_(), t = told[n.id], p = coinPrices[n.price], spare = spareOf(n), {gas, all, more, lacks, dollars} = billOf(n), f = factsOf(n, subject()), over = lacks && all !== null ? " more than" : "";
    const kept = [`about ${amount(D.left[action.value] ?? 0, 0)} gas`, n.dataFee && "the data fee", more?.operator && "the operator fee", spare && "the reserve"].filter(Boolean);
    put(top, h("small", {}, `Network fee, for example${over}`), h("strong", {}, all === null ? "…" : `${figure(all)} ${n.coin}`), dollars !== null ? h("span", {}, usd(dollars)) : null,
      pays() ? changeNote(n, f) : null, factsList([["Gas, on average", [amount(gasFor(n), 0), gas !== null && (n.dataFee || spare) ? h("small", {}, `${figure(gas)} ${n.coin}${spare ? " with the reserve" : ""}`) : null]], n.dataFee && ["Data fee", more ? `about ${coins(more.data, true)} ${n.coin}` : more === undefined ? "…" : "extra, set by the network"], more?.operator && ["Operator fee", `about ${coins(more.operator, true)} ${n.coin}`],
        spare && ["Reserve", `about ${amount(spare, 0)} gas more. This network charges that too`], ["Paid by", "Gas account"], ["Paid back by the wallet", pays() ? `All but ${listing(kept)}` : "Nothing"], ...(pays() ? feeRows(n, f) : [["Service fee", n.id === 29 ? "None, for good" : "None"]])]),
      quiet("The sum is everything that the network takes. A service fee comes on top. The gas is an average, measured on test chains. Before you send something, the review shows the estimate for it."));
    said.textContent = [asking.has(n.id) ? "Asking…" : t?.why ?? (t && !own.gas ? `Gas price from ${host(n.node)}.` : ""), p && !own.price ? `Price of ${n.coin} from CoinGecko, as of ${timeOf(p.time)}.` : !unpriced.has(n.id) ? "" : n.price ? "CoinGecko gave no price." : `${n.coin} has no price.`].filter(Boolean).join(" ");
    put(table, compared ? rows(networks().filter(x => x.id in told || asking.has(x.id)).map(x => {
      const {rate, all: sum, lacks: open, dollars: worth} = billOf(x), over_ = open ? "more than " : "";
      return {picture: coin(x), label: netName(x), small: asking.has(x.id) ? "Asking…" : rate === null ? "No answer" : `${Number(rate.toPrecision(3))} gwei${open ? ", and a fee for data" : ""}`, value: sum === null ? "" : [`${over_}${figure(sum)} ${x.coin}`, worth === null ? null : h("small", {}, `${over_}${usd(worth)}`)]};
    })) : null);
  }
  /** Put into the fields what nobody has typed, and draw everything. */
  function show() {
    const n = net_();
    if (!own.gas) gasPrice.value = told[n.id]?.gwei ?? "";
    if (!own.price) price.value = coinPrices[n.price]?.usd ?? "";
    draw();
  }
  /** Ask a network for its gas price, its gas rules, and what it takes for the data of this action and for its operator. All of that counts together, and only if nobody has asked again meanwhile. A new gas price takes
      the place of one that somebody has typed only if it is `live`. */
  async function ask(n, live = false) {
    const what = action.value, turn = {}, before = told[n.id]?.dearer;
    asking.set(n.id, turn);
    draw();
    const got = await Promise.all([feesOf(n), dearer(n).catch(() => before)]).then(async ([fees, dear]) => {
      const gas = gasFor(n, dear);
      return {what, time: Date.now(), gwei: amount(fees.now, 9).replaceAll(",", ""), dearer: dear, more: await chargesOf(n, D.sizes[what], gas + spareOf(n, gas))};
    }).catch(e => { noteDown(e); return {what, why: plain(e), dearer: before}; });
    if (asking.get(n.id) !== turn) return;
    asking.delete(n.id);
    told[n.id] = got;
    if (live && !got.why && n.id === net_().id) own.gas = false;
    show();
  }
  const askAll = (list, live = false) => { const queue = [...list], next = async () => { while (queue.length) await ask(queue.shift(), live); }; return Promise.all(Array.from({length: 6}, next)); };
  /** The old prices go first, so that they never stand next to new amounts. A price that somebody has typed stays if none comes. */
  async function askPrices(list) {
    for (const n of list) { delete coinPrices[n.price]; unpriced.delete(n.id); }
    show();
    Object.assign(coinPrices, await pricesOf(list.map(n => n.price)));
    for (const n of list) if (!coinPrices[n.price]) unpriced.add(n.id);
    if (coinPrices[net_().price]) own.price = false;
    show();
  }
  /** Both buttons ask for everything anew that is to be seen: the chosen network, or all of them. */
  const live = all => flow(async () => {
    compared ||= all;
    const list = compared ? networks().filter(n => n.node) : [net_()];
    one.disabled = many.disabled = true;
    try { await Promise.all([askAll(list, true), askPrices(list)]); } finally { one.disabled = many.disabled = false; }
  }), one = button("Live prices", () => live(false), {class: "main", icon: "refresh"}), many = button("Compare", () => live(true), {icon: "layers"});
  show(); ask(net_());
  return {el: h("div", {class: "narrow"}, h("h1", {}, "Fees"), h("div", {class: "stack wide"}, h("div", {class: "grid"}, field("Network", which), field("Action", action)), top, fold("Prices", h("div", {class: "grid"}, field("Gas price in gwei", gasPrice), field("Coin price in USD", price))),
    h("div", {class: "row two"}, one, many), said, table)), update: draw};
}

// ----------------------------------------------------------------- statistics

/** The single wallets of a network, for its sheet in the stats. Whoever holds the most comes first, and a file has all of them. */
function walletsIn(net, t, at) {
  const kinds = fundsOn(net), worth = x => quotes ? worthOf(kinds.map((a, i) => ({...a, n: x.funds[i] ?? 0n}))).usd : Number(x.funds[0]), all = [...t.held].map(([account, x]) => ({account, block: t.found.get(account), ...x})).sort((a, b) => worth(b) - worth(a) || b.block - a.block), look_ = x => exploreAddress(net, x.account);
  if (!all.length) return null;
  const lines = () => all.map(x => ({account: x.account, network: netName(net), "chain id": net.id, "PQ0X contract": at, "PQ0X version": D.contract, "activated in block": x.block, "security level": x.guarded ? "High" : "Standard", frozen: x.frozen, "changes of keys": x.epoch - 1, "payments since the last change": x.nonce, "read in block": t.block, ...Object.fromEntries(kinds.map((a, i) => [a.symbol, x.funds[i] === null ? "" : amount(x.funds[i], a.decimals).replaceAll(",", "")]))}));
  const name = `PQ0X wallets ${net.slug ?? net.id} ${today()}`, csv = textLink("CSV", () => { const l = lines(); saveTable(name, Object.keys(l[0]), l); }), json = textLink("JSON", () => saveFile(`${name}.json`, JSON.stringify(lines(), null, 2) + "\n"));
  return h("section", {}, h("div", {class: "spread"}, h("h3", {}, "Wallets"), h("span", {class: "spread"}, csv, json)),
    all.length > 50 ? quiet("The list shows 50, a file has them all.") : null,
    rows(all.slice(0, 50).map(x => ({picture: face(x.account), label: mono(brief(x.account)), small: `Block ${amount(x.block, 0)}${x.guarded ? ", high level" : ""}${x.frozen ? ", frozen" : ""}`, value: `${short(x.funds[0])} ${net.coin}`, run: look_(x) ? () => open(look_(x), "_blank", "noopener,noreferrer") : null}))));
}
function statsPage() {
  const box = h("div", {class: "narrow"});
  let at, inner = null;
  function update() {
    const now = (me()?.identity.home ?? homeHere())?.at.PQ0X ?? null;
    if (at === now) return inner?.update();
    at = now; inner = at ? statsView({at, single: walletsIn}) : null;
    put(box, h("div", {class: "title"}, h("h1", {}, "Stats"), inner?.head), inner ? h("div", {class: "stack wide"}, quiet("A wallet counts once on every network where it is active. Funds are the coins and the listed tokens. ", h("a", {href: webPage("docs/networks.html#stats"), target: "_blank", rel: "noopener", class: "link"}, "How this is counted")), inner.el)
      : D.site ? para("PQ0X is not on any network yet.") : [para("Choose the PQ0X installation first."), button("Choose", creatorSheet, {class: "main"})]);
    return undefined;
  }
  update();
  return {el: box, update};
}

// ---------------------------------------------------------------------- guide

const GUIDE = [
  ["Safety", [
    ["Is it safe from quantum computers?", "Its signatures are made for that. Payments and key changes take SLH-DSA-SHA2-128s, an algorithm that NIST has standardized (FIPS 205) and that rests on the hash function SHA-256 alone. The daily key is stored encrypted with your passphrase, through scrypt and HMAC-SHA-256. None of it uses the kind of mathematics that a quantum computer breaks. Still ordinary are the gas account, the network and its validators, token contracts and bridges."],
    ["How strong are the keys?", "NIST category 1, at least as hard to break as AES-128, also for a quantum computer. There is nothing to choose. The weak point would be a passphrase of your own that is easy to guess. The seven words that the page offers have 77 bits."],
    ["Who can move my coins?", "Only you. The wallet is non-custodial: your keys – your coins. There is no administrator, and nobody can change or stop the contract. The account that pays the gas cannot move anything either."],
    ["What can the makers of PQ0X do?", "Set the service fee, and nothing else. The contract allows 0.5% of what is sent at most, or a price of up to 10 whole units of a token that you can pay instead, and no fee at all on GenesisL1. A change starts a day after it was announced. You see the fee before you sign, and a payment never costs more than you signed. Only the address that gets the fee can change it, or name another address that gets it from then on."],
    ["Can an app take my tokens later?", "Up to what you allowed and it has not taken yet. An approval can be what the wallet holds of a token at that moment at most, and there is no unlimited approval. A permission for everything, which some tokens have, is refused. What the app does not use stays allowed until you take it back under Permissions of the token, also for tokens that arrive later. So allow what it needs, and take the rest back. Tokens cannot use your signatures at all, so no signed permit can hand your tokens to somebody. Signing in to websites works as before."],
    ["Was it audited?", "The security audit is still to come. Use test amounts only. NIST has standardized the algorithm, but nobody has certified PQ0X."]]],
  ["Keys", [
    ["What is the daily key?", "It pays and signs. It stays on your device, encrypted with your passphrase, with a different key for every network. The page forgets it when you lock the wallet, close the page, or leave it alone for ten minutes."],
    ["What are the three backup keys?", "24 words each, on paper only. One can freeze the wallet. Two can replace every other key, start a frozen wallet again, and activate it on a network that it does not list. You can lose any one key."],
    ["What is the security level?", "Standard: the daily key pays. High: every payment also takes the 24 words of one backup key, so somebody who takes over your device cannot pay. You can change it for each network with two backup keys."],
    ["What does freezing do?", "It pauses new payments and signatures of the wallet on that network, until two backup keys start it again. It does not touch what token contracts have written down: whoever you have allowed to take a token can still do that. Take such a permission back before you freeze, or right after you have started again: press the token, Permissions."],
    ["Is my old backup file still good?", "Only until a key changes. The page says when a file is out of date. An old one still brings the wallet back, but without the new daily key, and then it takes two backup keys to set another one. If only the list of assets in it is older, the keys are still the right ones, and you add the newer tokens again by their addresses."]]],
  ["Recovery", [
    ["What brings my wallet back?", "One of these two, as long as the wallet is active on some network:", ["The backup file and its passphrase. They bring access to the wallet back at once, and the list of your tokens with it.", "Two of the three sheets of paper and the address. They set a new daily key."],
      "A new daily key comes with a gas account of its own, and that one is empty. So it also takes a little of the network's coin from somewhere else. The page names the amount and the account. Before the first activation the papers alone are not enough: then it takes the backup file too. Recovery means control of the wallet. What a thief has sent away is gone."],
    ["What is back after a restore, and what is not?", "Access to the wallet is back. What it holds was never in the file: it is on the networks. So look at them one after the other:", ["Choose each network that you have used, at the top of the page.", "Tokens and NFTs: those in the backup file, however many, and the tokens that the page knows itself come back when you open their network. Add any other one by its contract address.",
      "Activity: press Load from an earlier block. Where the page knows the block in which the wallet was activated, it stands there already."], "Compare the balances with an explorer before you send anything. A list that is not complete yet has nothing to do with what you own."],
    ["How do I try it before I need it?", "Do this once, before anything of value arrives:", ["Activate the wallet. Write its address and the network on all three sheets: Keys, For your papers.", "Save the backup file, and type every phrase once from paper: Keys, Check the phrases.",
      "Open this page on another device or in another browser. Choose Restore, then From the network, and enter the address from a sheet.", "There, press New daily key under Keys, type two phrases, and send a small amount to yourself."], "It costs the gas of one change of keys. The first device has an old daily key after that, so restore the new backup file there."],
    ["My device is lost or broken.", "If you are sure that nobody else has it and that your passphrase was good:", ["On another device, choose Restore and then Backup file.", "Without the file, choose From the network and enter the address from a sheet. Then press New daily key under Keys and type two phrases. Do that on every network where the wallet is active."],
      "If somebody may have the device, go on as after a theft. Without the backup file, what was in the gas account is lost."],
    ["Somebody may have my device or my daily key.", "Be quick. Until you act he can pay, unless the wallet has the High level. Do this on every network where the wallet is active:", ["Restore the wallet on a device that you trust, if you need to.", "Freeze it: Keys, Freeze. That takes one phrase, or a freeze that you have prepared. With two sheets at hand, leave this out and go on at once.", "Set a new daily key: Keys, New daily key. That takes two phrases, shuts the old key out, and starts a frozen wallet again.",
      "Look at what he has done: Activity, and the round arrow loads it from the network. If there is a Permission, he has allowed an address to take a token. Take it back: press the token, then Permissions, enter that address, and choose Allow nothing."], "Networks shows Old key wherever the old one still works, also where the wallet is not active yet. There, activate it and set the new key before anybody sends something. Then save a new backup file and delete the old ones."],
    ["I forgot the passphrase.", "Nobody can look it up. Press I have forgotten it where the page asks for it. Two backup keys then set a new daily key with a new passphrase. Do that on every network where the wallet is active. What is in the old gas account is lost, because its key comes from the old daily key."],
    ["A sheet of paper is lost, or somebody has read it.", "With one phrase he can only freeze the wallet, again and again. Replace that key on every network where the wallet is active:", ["Make the new one on a device that is offline: More, Offline signing, New backup key.", "Press Replace a backup key under Keys, choose the old one, and enter the public key of the new one. The new phrase and two of the old ones sign."],
      "Keep the old sheet if you still have it. It counts on the networks where the wallet is not active yet."],
    ["Two sheets are lost, or somebody has read them.", "Lost: nobody can set new keys any more, so do not freeze the wallet. Send everything to a new wallet while the daily key still works. Read by somebody: he can take the wallet over. Replace one of the two keys at once, then the other one, on every network, or send everything to a new wallet if that is quicker."],
    ["Why does everything count for one network only?", "Each network has a copy of the keys of its own, and none of them knows about the others. So a freeze, a new key or another level has to be set on each one. Networks tells you where your wallet is active."]]],
  ["Paying", [
    ["What does a payment cost?", "Two things, both shown before you sign. The network's gas, which the wallet pays back to its gas account. And the service fee of PQ0X: none on GenesisL1; on every other network 0.1% of the amount, or 1 wL1 per transaction if you pay it in wL1. What is in force on the network that you have chosen stands at the bottom of the page. A swap pays it once, of what you pay in. When a payment also fills the gas account up, a share is taken of that too, and the review shows it. The pool of the exchange keeps its own fee, and the price that the wallet shows already counts it."],
    ["Do I need wL1?", "No. Without it the service fee is 0.1% of what you send, in the same coin or token, and the wallet takes it that way by itself. wL1 is L1, the coin of GenesisL1, on other networks. If you have some, you can pay 1 wL1 instead: Options, then As the price. It has to be in this wallet, on the network where you pay. wL1 on another network, L1 on GenesisL1 and what is in the gas account do not count."],
    ["How does Swap find a price?", "It asks Uniswap (v2, v3 and v4), PancakeSwap and Aerodrome, where the network has them, for every pool of the two tokens and for the ways through the network's coin or USDC. It takes the best direct way. One through another token costs more gas, so it has to give over 0.05% more. An exchange that it does not ask can give more. Slippage Auto allows 0.5%, or 0.1% between dollar tokens. If less than the least would arrive, nothing happens. No app gets a permission to take your tokens."],
    ["What is the gas account?", "The small second account of your wallet. Your PQ0X account holds what you own. The gas account pays the network, because on these networks only an ordinary account can send a transaction, and the PQ0X account pays it back with every payment. Send it a little of the network's coin once. About 20,000 gas of each payment stay with it, and on rollups the fee for data. When it runs low, a payment fills it up again. No other wallet is needed. It is not post quantum, so keep only a little in it. Its key comes from the daily key and is in the same backup file."],
    ["Is my address the same on every network?", "Yes, on every network that has PQ0X. Before anybody sends something, look at that network here. It has to say Ready or Active. If it says Not active yet, activate the wallet first. Nobody can move coins that arrive on a network without PQ0X."],
    ["What can I send?", "Coins, tokens, NFTs and any contract call. A batch does several things with one signature."],
    ["Does the activity list have everything?", "No. It has what this device did, the last 500 actions on each network, and the transfers of tokens and NFTs in the blocks that you have loaded. It names these blocks, and Load from an earlier block goes back as far as you want. Coins that somebody sends you leave no trace there. An explorer shows more."],
    ["How do I sign in to a website?", "Activate the wallet first. Then press Sign, paste the text of the website and give the signature back. The website has to support contract wallets (ERC-1271). Before the activation only websites that also know ERC-6492 accept a signature. There is no WalletConnect."]]],
  ["This page", [
    ["Where are my wallets kept?", "In this browser, for the place that the page was opened from. A browser can delete that, so keep a backup file."],
    ["How do I delete them?", "Remove from this device, under Keys, deletes a wallet with its keys, its assets and its activity. Erase everything, under More, also deletes networks and settings. Coins stay where they are."],
    ["Whom does it talk to?", "To the node of the network on the screen, which sees your address. Some nodes forget old blocks. Then the wallet asks a second one for them, which Network settings names. The round arrow under Networks and the page Stats ask the nodes of all networks. Chainlist and CoinGecko are asked only when you press their buttons. There is no tracker."],
    ["How many wallets are there?", "More, Stats, shows it for every network, with what the wallets hold together. The networks say it themselves, at that moment."],
    ["Can I read the source code?", "Yes, it is public. This page is one HTML file with its JavaScript inside, the way it was written, and the smart contracts are on the website. Anyone can read, check, change and run all of it for noncommercial purposes. Commercial use is reserved to Decentralized Science Labs LLC. License, at the bottom of the page, has the exact words."]]]];

/** A page of the website. A copy of the wallet that somebody has saved alone has none next to it. One that stays on the website for the wallets of an earlier contract, in a folder with its number, has them one level up. */
const webPage = name => !D.site ? "https://pq0x.com/" + name : location.protocol === "file:" && !location.pathname.endsWith("/index.html") ? D.site + name : (archived(location.pathname) ? "../" : "") + name;
/** The folder of an earlier contract that a page of the website stands in, or "". */
function archived(path) { return /\/(\d+(?:\.\d+)+)\/(?:index\.html)?$/.exec(path)?.[1] ?? ""; }

/** The guide. Each answer is a paragraph, perhaps some steps, and perhaps a last word. With `help` one of its parts comes first. */
function guideView() {
  const body = h("div"), first = state.help, list_ = [...GUIDE].sort((a, b) => (b[0] === first) - (a[0] === first));
  const draw = (t = "") => put(body, ...list_.map(([title, list]) => { const hits = list.filter(x => x.flat().join(" ").toLowerCase().includes(t.trim().toLowerCase())); return hits.length ? h("section", {class: "group"}, h("h2", {}, title), hits.map(([a, b, steps_, end]) => h("details", {class: "fold", open: Boolean(t.trim())}, h("summary", {}, a, icon("down", "down")),
    h("div", {class: "stack tight"}, para(b), steps_ ? h("ol", {class: "numbers"}, steps_.map(x => h("li", {}, x))) : null, end ? para(end) : null)))) : null; }), h("p", {class: "quiet nothing"}, "Nothing fits. Try another word."));
  draw();
  return {el: h("div", {class: "narrow guide"}, h("h1", {}, "Guide"), finder("Search", draw), body, h("p", {class: "more"}, h("a", {href: webPage("docs/index.html"), target: "_blank", rel: "noopener"}, "The whole documentation"), ", with pictures and a part for developers.")), update() {}};
}

// ---------------------------------------------------------------- the page itself

const VIEWS = {wallet: () => holder() ? homeView() : startView(), keys: keysView, swap: swapView, networks: networksView, contracts: contractsView, fees: feesView, stats: statsPage, guide: guideView};
let screen_ = null;

function drawBar() {
  const net = here(), w = me(), open_ = unlocked(w);
  put($("net"), coin(net), h("span", {}, netName(net)), icon("down", "down"));
  $("lock").hidden = !w || !numbersOf(w).length;
  put($("lock"), icon(open_ ? "unlock" : "lock"));
  $("lock").setAttribute("aria-label", open_ ? "Lock the wallet" : "Unlock the wallet"); $("lock").title = open_ ? "Lock" : "Unlock"; $("lock").classList.toggle("on", open_);
  const at = {fees: "more", stats: "more", guide: "more"}[state.view] ?? state.view;
  for (const e of document.querySelectorAll("[data-view]")) if (e.dataset.view === at) e.setAttribute("aria-current", "page"); else e.removeAttribute("aria-current");
  $("fee-now").textContent = feeNow(net);
}
const drawNow = () => { drawBar(); screen_?.update(); };

function rebuild_() {
  const at = $("content"), about = $("about");
  screen_ = VIEWS[state.view]();
  if (at.firstElementChild !== screen_.el) put(at, screen_.el);
  if (about) about.hidden = !at.querySelector(".intro");               // what the website says about PQ0X, below the start page only
  document.documentElement.classList.remove("own");
  drawBar();
  screen_.update();
}
/** Change the address of the page. A preview may have none that it could change, and then the view changes all the same. */
function setHash(hash, how = "pushState") { try { history[how](null, "", hash || location.pathname + location.search); } catch { /* nothing is lost */ } }
function go(view, help = null) {
  const other = view !== state.view;
  state.view = view; state.help = help;
  const hash = view === "wallet" ? "" : "#" + view;
  if (location.hash !== hash) setHash(hash);
  rebuild_();
  if (other) { scrollTo(0, 0); $("content").focus({preventScroll: true}); }
}
/** What the address of the page asks for: a view, a payment, or an installation. */
function route() {
  const hash = location.hash, clean = () => setHash("", "replaceState");
  if (hash === "#privacy" || hash === "#terms") { clean(); showDoc(hash.slice(1)); return; }
  if (hash.startsWith("#pay=")) { clean(); flow(() => { state.want = readRequest(hash); redraw(); return fillIn(state.want); }); return; }
  if (hash.startsWith("#creator=")) {
    if (D.site) { clean(); return; }                     // a link cannot change whose PQ0X the website uses
    let a = "";
    try { a = decodeURIComponent(hash.slice(9)); } catch { /* not an address then */ }
    clean();
    if (isAddress(a) && !same(a, creatorHere())) {
      const use_ = () => { store.save(d => { d.creator = checksum(a); }); seen.clear(); rebuild_(); look(); };
      if (!creatorHere()) { use_(); toast(`New wallets belong to the PQ0X of ${brief(checksum(a))}`); } else sheetFlow("Another PQ0X", async s => { await s.step({body: [para("This link names another installation of PQ0X. New wallets would belong to it. Wallets that you have keep theirs."), factsList([["Now", twoLines(creatorHere())], ["In the link", twoLines(checksum(a))]])], main: "Use the one in the link", run: use_, extra: [["Keep mine", () => null]]}); s.close(); });
    }
    return;
  }
  const view = hash.slice(1) || "wallet";
  if (VIEWS[view] && view !== state.view) { state.view = view; rebuild_(); scrollTo(0, 0); }
}

function begin() {
  store.load();
  const c = store.data.current ?? {};
  if (netOf(c.net)) state.net = c.net;
  state.wallet = store.data.wallets[keyOf(c.wallet ?? "")] ? c.wallet : allWallets().length && !c.watch ? allWallets()[0].address : null;
  state.watch = state.wallet ? null : c.watch ?? null;
  const view = location.hash.slice(1);
  if (VIEWS[view]) state.view = view;
  setTheme(store.data.theme === "dark" ? "dark" : "light", false);
  $("net").onclick = networkSheet; $("more").onclick = moreSheet; $("lock").onclick = () => { if (unlocked(me())) lockWallet(); else unlockWallet(me()); };
  for (const e of document.querySelectorAll("a[data-view]")) e.addEventListener("click", x => { x.preventDefault(); go(e.dataset.view); });
  for (const [id, run] of [["local", localSheet], ["terms", () => showDoc("terms")], ["privacy", () => showDoc("privacy")], ["risks", () => showDoc("legal")], ["f-license", () => showDoc("license")]]) $(id).onclick = e => { e.preventDefault(); run(); };
  for (const a of document.querySelectorAll("footer a[href], #about a[href]")) if (!/^https?:/.test(a.getAttribute("href"))) a.href = webPage(a.getAttribute("href"));
  addEventListener("hashchange", route);
  addEventListener("popstate", route);
  addEventListener("storage", e => { if (e.key === store.key) { store.load(); if (state.wallet && !me()) { state.wallet = null; vault.lock(); rebuild_(); } redraw(); } });
  addEventListener("online", () => { look(); redraw(); }); addEventListener("offline", redraw);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && stale(facts())) look(); });
  if (framed) $("content").before(h("div", {class: "page"}, note("warn", strong("This is a preview inside another page."), "Look around. To make or open a wallet, open the file itself.")));
  else if (crowded) $("content").before(h("div", {class: "page"}, note("warn", strong("Other websites share this address."), "They could read what this page keeps, so nobody can make or open a wallet here. Open it where it has an address of its own.", ownAddress ? out(ownAddress, new URL(ownAddress).host.replace(/^(.{12}).+?(\.ipfs\.)/, "$1…$2")) : null)));
  rebuild_();
  route();
  look();
  payerAgain();
}
begin();
