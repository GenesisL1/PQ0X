// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// The accounts that send transactions: one that the page itself holds, or one of a browser wallet such as MetaMask. Neither page needs a browser wallet.

let outside = null;                                // the browser wallet that is connected: {kind: "browser", name, address, provider, chain}
const offered = new Map();                         // browser wallets that announced themselves (EIP-6963)
addEventListener("eip6963:announceProvider", e => {
  const {info, provider} = e.detail ?? {};
  if (!info?.uuid || typeof provider?.request !== "function" || offered.has(info.uuid) || offered.size > 20) return;
  offered.set(info.uuid, {id: String(info.rdns ?? info.name), name: visible(String(info.name)).slice(0, 40), icon: /^data:image\//.test(info.icon) ? info.icon : null, provider});
});
dispatchEvent(new Event("eip6963:requestProvider"));
const browserWallets = () => offered.size ? [...offered.values()] : window.ethereum?.request ? [{id: "window", name: "Browser wallet", icon: null, provider: window.ethereum}] : [];

/** Connect one of them. `again` asks for nothing that a person would have to confirm. `changed` hears of another account or network, with false if no account is left. */
async function connectBrowser(option, {again = false, changed = () => {}} = {}) {
  const ask = (method, params = []) => option.provider.request({method, params}), accounts = await ask(again ? "eth_accounts" : "eth_requestAccounts");
  if (!accounts?.[0] || !isAddress(accounts[0])) { if (again) return null; throw new Stop("The browser wallet did not name an account."); }
  const mine = {kind: "browser", id: option.id, name: option.name, provider: option.provider, address: checksum(accounts[0]), accounts, chain: Number(await ask("eth_chainId"))};
  option.provider.on?.("accountsChanged", list => { if (list?.[0]) { mine.address = checksum(list[0]); mine.accounts = list; } changed(mine, Boolean(list?.[0])); });
  option.provider.on?.("chainChanged", id => { mine.chain = Number(id); changed(mine, true); });
  return mine;
}

/** Bring it to a network, which it may not know yet. */
async function moveBrowser(by, net) {
  const ask = (method, params = []) => by.provider.request({method, params}), to = {chainId: qty(net.id)};
  if (Number(await ask("eth_chainId")) !== net.id) {
    try { await ask("wallet_switchEthereumChain", [to]); } catch (e) {
      const number = e?.data?.originalError?.code ?? e?.code;
      if (number !== 4902 && !/unrecognized chain|not been added|add(ing)? the chain|unknown chain/i.test(e?.message ?? "")) throw e;
      if (!net.node) throw new Stop("The browser wallet does not know this network. Add it there first.");
      await ask("wallet_addEthereumChain", [{...to, chainName: net.name, nativeCurrency: {name: net.coin, symbol: net.coin, decimals: 18}, rpcUrls: [net.node], ...(net.explorer ? {blockExplorerUrls: [net.explorer]} : {})}]);
      if (Number(await ask("eth_chainId")) !== net.id) await ask("wallet_switchEthereumChain", [to]);
    }
  }
  by.chain = Number(await ask("eth_chainId"));
  if (by.chain !== net.id) throw new Stop(`The browser wallet is still on another network. Switch it to ${net.name} and try again.`);
  const accounts = await ask("eth_requestAccounts");
  if (!accounts?.[0]) throw new Stop("The browser wallet did not name an account.");
  by.accounts = accounts;
  return checksum(accounts[0]);
}

/** Choose one of the browser wallets and connect it. */
async function pickBrowser(s, {head = null, more = [], connect = connectBrowser} = {}) {
  dispatchEvent(new Event("eip6963:requestProvider"));
  await wait(60);
  const list = browserWallets();
  return s.menu([...list.map(o => ({icon: "wallet", img: o.icon, label: o.name, small: "Browser wallet", run: () => connect(o)})), ...more],
    {head, foot: list.length ? null : quiet("No browser wallet was found. An extension sees a page that is opened from a file only if its settings allow it. On a phone, use the browser in your wallet app.")});
}

// ------------------------------------------------------------------- sending

const walletReceipt = (net, hash) => outside?.chain === net.id ? outside.provider.request({method: "eth_getTransactionReceipt", params: [hash]}).catch(() => null) : null;

/** Send a transaction and give its hash. `by` is {kind: "own", address, box} or a browser wallet. `most` is what a person agreed to pay for the gas at most, `cap` the highest price that somebody else pays back. */
async function submit(by, net, {to = null, data = new Uint8Array(), value = 0n, limit = null, nonce = null}, {most = null, cap = null, say = () => {}} = {}) {
  if (by.kind === "own") return sendOwn(net, by.address, digest => vault.ask("signPayer", by.box, digest), {to, data, value, limit, nonce}, {most, cap});
  const at = await moveBrowser(by, net);
  if (!same(at, by.address)) { by.address = at; redraw(); throw new Stop(`The browser wallet shows another account now: ${at}. Look at everything once more.`); }
  say("Confirm it in your browser wallet");
  const hash = await by.provider.request({method: "eth_sendTransaction", params: [{from: by.address, ...(to ? {to} : {}), data: hx(data), value: qty(value), ...(limit ? {gas: qty(limit)} : {}), ...(nonce === null ? {} : {nonce: qty(nonce)})}]});
  if (!/^0x[0-9a-f]{64}$/i.test(hash)) throw new Stop("The browser wallet gave no transaction hash. Look there before you try again, or you may pay twice.");
  return hash;
}
/** The same, and wait until it is in a block. */
async function sendFrom(by, net, tx, options = {}) {
  const say = options.say ?? (() => {}), hash = await submit(by, net, tx, options);
  say("Waiting for a block", hash);
  const receipt = await settle(net, hash);
  if (Number(receipt.status) !== 1) throw Object.assign(new Stop(`Transaction ${hash} failed on chain.`), {receipt});      // it has cost its gas all the same
  if (by.kind === "own" && tx.limit && tx.data) learnBilling(net, BigInt(receipt.gasUsed) === BigInt(tx.limit));      // a plain transfer can offer exactly what it uses, a call to a contract never does
  return receipt;
}

/** Show an address that needs coins, and go on when they are there. */
async function askCoins(s, net, to, {name, want, need, text, extra = []}) {
  const have = h("span", {}, "…"), arrived = async () => { const b = await balanceOf(net, to); have.textContent = `${coins(b)} ${net.coin}`; return b >= need; };
  dispatchEvent(new Event("eip6963:requestProvider"));
  await s.step({body: [h("p", {class: "mid"}, "Send about ", strong(`${coins(want)} ${net.coin}`), " here."), h("div", {class: "bigcode"}, drawCode(h("canvas", {"aria-hidden": "true"}), to, true), whose(name, null, to)),
    h("div", {class: "row two"}, button("Copy", () => copy(to, "Address copied"), {icon: "copy", class: "main"}), browserWallets().length ? button("Browser wallet", () => topUp(net, to, want), {icon: "wallet"}) : null),
    factsList([["Network", net.name], ["There now", have]]), quiet(text)], main: null, ready: arrived, extra});
}
/** Coins from a browser wallet into an account of this page. */
const topUp = (net, to, want) => sheetFlow("Send coins", async s => {
  const from = await pickBrowser(s), much = textInput({inputmode: "decimal", class: "big", value: amount(want).replaceAll(",", "")});
  const value = await s.step({body: [field(net.coin, much), factsList([["From", mono(brief(from.address))], ["To", mono(brief(to))], ["Network", net.name]])], main: "Send", run: () => units(much.value, 18)});
  s.busy("Open your browser wallet");
  await sendFrom(from, net, {to, value}, {say: t => s.busy(t)});             // the wallet finds the gas itself. On some rollups a plain transfer takes more than 21,000
  look(net);
  s.close();
});
