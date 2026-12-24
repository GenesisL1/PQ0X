// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// The worker that holds the secrets, the words of the keys, passphrases, and what else only a page with keys needs.

// ---------------------------------------------------------------- the worker

/** Another page could lay something over this one and steal a click. So inside a frame there is only something to look at. */
const framed = window.top !== window;
/** A gateway of IPFS that shows every website under its own address, as /ipfs/… or /ipns/…, gives all of them one storage. Each of them could read there what this page keeps, and what is typed into it. */
const crowded = /^https?:$/.test(location.protocol) && /^\/ip[fn]s\/[^/]/.test(location.pathname);
/** The same page where nothing else shares its address: the public gateway that has a name for each website, or the program on this computer. */
const ownAddress = (([, cid] = []) => !cid ? null : /^(localhost|127\.0\.0\.1)$/.test(location.hostname) ? `http://${cid}.ipfs.localhost${location.port && ":" + location.port}/` : `https://${cid}.ipfs.inbrowser.link/`)(crowded ? /^\/ipfs\/(b[a-z2-7]{58})(?:\/|$)/.exec(location.pathname) ?? [] : []);
/** Why nobody can make or open a wallet at this address. Empty almost everywhere. */
const UNSAFE = framed ? "This is a preview inside another page. Open the file itself to use it." : crowded ? "Other websites share this address and could read what the page keeps. Open it where it has an address of its own." : "";

/** A program of its own that opens passphrases and signs. Locking ends it, and everything it knew. */
const vault = {
  worker: null, waiting: new Map(), next: 0, opened: new Set(),
  start() {
    if (this.worker) return;
    try {
      const url = URL.createObjectURL(new Blob([`(${core})(${JSON.stringify(D.contract)}).serve(self)`], {type: "text/javascript"}));
      this.worker = new Worker(url);
      URL.revokeObjectURL(url);
      this.worker.onmessage = ({data: {id, result, error}}) => { const w = this.waiting.get(id); this.waiting.delete(id); if (error) w?.reject(new Stop(error)); else w?.resolve(result); };
      this.worker.onerror = () => { for (const w of this.waiting.values()) w.reject(new Stop("The part that signs has stopped. Try again.")); this.lock(); };
    } catch {                                      // a browser without workers for this page. The same work, only the page stands still meanwhile
      this.worker = {postMessage: ({id, name, args}) => setTimeout(() => {
        const w = this.waiting.get(id);
        this.waiting.delete(id);
        try { w?.resolve(X.tasks[name](...args)); } catch (e) { w?.reject(new Stop(e.message)); }
      }, 60), terminate: () => location.reload()};
    }
  },
  ask(name, ...args) {
    if (UNSAFE && !["verify", "backups", "signBackup"].includes(name)) return Promise.reject(new Stop(UNSAFE));
    this.start();
    return new Promise((resolve, reject) => { const id = ++this.next; this.waiting.set(id, {resolve, reject}); this.worker.postMessage({id, name, args}); });
  },
  lock() {
    this.worker?.terminate();
    this.worker = null;
    for (const w of this.waiting.values()) w.reject(new Stop("The wallet was locked."));
    this.waiting.clear(); this.opened.clear();
  },
  has(box) { return Boolean(box && this.opened.has(box.tag)); },
  async open(box, passphrase) { await this.ask("open", box, passphrase); this.opened.add(box.tag); },
};

// --------------------------------------------------------- phrases and passphrases

const WORDS = D.words.split(" ");
/** The number of a word in the list, or -1. Its first four letters are enough, and so are more of them: no two words begin with the same four. */
const wordNumber = w => { const i = WORDS.indexOf(w); return i < 0 && w.length >= 4 ? WORDS.findIndex(x => x.startsWith(w)) : i; };
function toPhrase(entropy) {
  const n = X.number(join(entropy, X.sha256(entropy).slice(0, 1)));
  return Array.from({length: 24}, (_, i) => WORDS[Number(n >> BigInt(11 * (23 - i)) & 2047n)]);
}
function fromPhrase(words) {
  const n = words.reduce((x, w) => x << 11n | BigInt(wordNumber(w)), 0n), entropy = X.word(n >> 8n);
  if (X.sha256(entropy)[0] !== Number(n & 255n)) throw new Stop("The words do not fit together. One of them is wrong or in the wrong place. Start again from the first word.");
  return entropy;
}
/** One of a list, each with the same chance. */
function oneOfList(list) { for (;;) { const b = X.random(4), n = (b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3]) >>> 0, top = 2 ** 32 - 2 ** 32 % list.length; if (n < top) return list[n % list.length]; } }
const newPassphrase = () => Array.from({length: 7}, () => oneOfList(WORDS)).join(" ");      // 77 bits

/** Why a passphrase is too easy to guess, or null. The same rules as keys.py. */
function weakness(passphrase) {
  const p = X.strip(passphrase), l = p.toLowerCase(), c = [...p].map(x => x.codePointAt(0));
  if ([...p].length < 14) return "it is shorter than 14 characters";
  if (new Set(l).size < 7) return "it repeats a few characters";
  for (let n = 1; n <= p.length / 2; n++) if (p === p.slice(0, n).repeat(Math.ceil(p.length / n)).slice(0, p.length)) return "it repeats the same piece";
  if (new Set(c.slice(1).map((x, i) => x - c[i])).size < 4) return "it follows a simple sequence";
  if (["password", "passphrase", "12345", "qwerty", "letmein", "pq0x", "genesisl1"].some(w => l.replaceAll(" ", "").includes(w))) return "it contains a very common password";
  return null;
}

/** 24 words on the screen. They turn blank while the tab is in the background. */
function wordTable(words) {
  const e = h("div", {translate: "no", class: "notranslate"}, h("ol", {class: "words"}, words.map(w => h("li", {}, w)))), look = () => e.classList.toggle("blind", document.hidden);
  document.addEventListener("visibilitychange", () => { if (e.isConnected) look(); });
  return e;
}

/** Typing words from paper, one after the other. Each one is checked against the list at once, and against the paper too if `expect` gives the
    words that belong there. `places` are the words that are asked for, from 0 to 23.
    A word that is not taken leaves the field empty: hidden behind dots, it would stick to whatever comes next and swallow every space.
    Numbers copied from the paper are left out. A word is taken at a space, a comma or Enter. The field has no "next" key, because on Android
    that key only moves on to another field and sends nothing. */
function wordEntry(places, {expect = null} = {}) {
  if (UNSAFE) throw new Stop(UNSAFE);
  const typed = [], chips = places.map(p => h("span", {}, String(p + 1))), say = h("small", {"aria-live": "polite"});
  const input = h("input", {type: "password", autocomplete: "off", autocapitalize: "none", autocorrect: "off", spellcheck: "false", autofocus: true, class: "mono"}), label = h("label", {});
  input.id = "f" + ++field.n; label.htmlFor = input.id;
  const draw = text => {
    chips.forEach((c, i) => { c.className = i < typed.length ? "ok" : i === typed.length ? "at" : ""; });
    label.textContent = typed.length < places.length ? `Word ${places[typed.length] + 1}` : "All words are there";
    say.textContent = text ?? (typed.length < places.length ? "Space after each word. Four letters are enough." : "To change the last word, delete in the empty field.");
    say.className = text ? "bad" : "";
  };
  const refuse = text => { input.value = ""; draw(text); };
  const take = text => {
    for (const word of text.normalize("NFKC").toLowerCase().split(/[\s,.;:()]+/u).filter(t => /\p{L}/u.test(t))) {
      if (typed.length === places.length) return refuse(`Only ${places.length} words are asked for.`);
      const n = places[typed.length] + 1, i = wordNumber(word);
      if (i < 0) return refuse(/[^a-z]/.test(word) ? `Word ${n} has letters other than a to z. Switch the keyboard to English and type it again.` : `Word ${n} is not in the word list. Type it again.`);
      if (expect && WORDS[i] !== expect[typed.length]) return refuse(`That is not word ${n}. Compare your paper with the screen: Show the words again.`);
      typed.push(WORDS[i]);
    }
    refuse(null);
  };
  input.addEventListener("input", e => { if (!e.isComposing && /[\s,]/.test(input.value)) take(input.value); });
  input.addEventListener("compositionend", () => { if (/[\s,]/.test(input.value)) take(input.value); });
  input.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.isComposing && input.value.trim()) { take(input.value); if (say.className || typed.length < places.length) e.preventDefault(); }  // after the last word, Enter goes on
    if (e.key === "Backspace" && !input.value && typed.length) { e.preventDefault(); typed.pop(); draw(); }
  });
  const shown = h("input", {type: "checkbox", onchange: () => { input.type = shown.checked ? "text" : "password"; input.focus(); }});
  const el = h("div", {class: "stack tight", translate: "no"}, h("div", {class: "typed", "aria-hidden": "true"}, chips), h("div", {class: "field"}, h("div", {class: "spread"}, label, h("label", {class: "link"}, shown, "Show")), input, say));
  draw();
  return {el,
    words() {
      if (input.value.trim()) take(input.value);
      const left = places.length - typed.length;
      if (left) { const why = say.className ? say.textContent : left === 1 ? "One word is still missing." : `${left} words are still missing.`; draw(); input.focus(); throw new Stop(why); }
      return typed.slice();
    },
    clear(text) { typed.length = 0; input.value = ""; draw(text); input.focus(); }};
}

/** Choose a passphrase: the one that is offered, or one's own. Whoever types the one on the screen has shown that it was read. One's own is typed twice. */
async function choosePassphrase(s, head = null, what = "wallet") {
  let offer = newPassphrase();
  const one = t => X.strip(t).split(/\s+/).join(" "), box = h("b", {translate: "no", class: "notranslate"}, offer), first = h("input", {type: "password", autocomplete: "off"}), second = h("input", {type: "password", autocomplete: "off"});
  const a = field("Passphrase", first), b = field("Again", second), shape = () => { b.hidden = !first.value || offer.startsWith(one(first.value)); };
  first.addEventListener("input", shape); shape();
  return s.step({body: [head, quiet(`It locks this ${what} on your device. Write it down.`), h("div", {class: "offer"}, box, round("refresh", "Another one", () => { offer = newPassphrase(); box.textContent = offer; shape(); })), a, b, quiet("Type this one, or your own with 14 characters or more.")],
  run() {
    const weak = weakness(first.value);
    if (!first.value) { first.focus(); throw new Stop("Type the passphrase."); }
    if (one(first.value) === offer) return offer;
    b.hidden = false;
    if (weak) throw new Stop(`Too easy to guess: ${weak}.`);
    if (!second.value) { second.focus(); throw new Stop("Type it again."); }
    if (X.strip(first.value) !== X.strip(second.value)) throw new Stop("The two are different.");
    return first.value;
  }});
}

// ------------------------------------------------------------------- pictures

/** A QR code in the style of this wallet. An address gets the mark in the middle. The three corner squares are only a little round, because some readers do not find rounder ones. */
function drawCode(canvas, text, marked = false) {
  const m = QR.encode(text, marked ? "H" : "M"), n = m.length, scale = Math.max(6, Math.floor(960 / (n + 8))), c = canvas.getContext("2d", {alpha: false}), ink = "#12161d";
  canvas.width = canvas.height = (n + 8) * scale;
  c.scale(scale, scale); c.fillStyle = "#fff"; c.fillRect(0, 0, n + 8, n + 8); c.translate(4, 4);
  const on = (x, y) => Boolean(m[y]?.[x]), square = (x, y, w, r) => { c.beginPath(); c.roundRect(x, y, w, w, r); c.fill(); };
  c.fillStyle = ink;
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    if (!on(x, y) || x < 7 && y < 7 || x >= n - 7 && y < 7 || x < 7 && y >= n - 7) continue;
    const l = on(x - 1, y), r = on(x + 1, y), t = on(x, y - 1), b = on(x, y + 1), f = !l && !r && !t && !b ? .43 : .34;
    c.beginPath(); c.roundRect(x, y, 1, 1, [l || t ? 0 : f, r || t ? 0 : f, r || b ? 0 : f, l || b ? 0 : f]); c.fill();
  }
  for (const [x, y] of [[0, 0], [n - 7, 0], [0, n - 7]]) { c.fillStyle = ink; square(x, y, 7, .6); c.fillStyle = "#fff"; square(x + 1, y + 1, 5, .3); c.fillStyle = ink; square(x + 2, y + 2, 3, .3); }
  if (!marked) return canvas;
  const size = n < 29 ? 5 : n < 37 ? 7 : 9, k = size / 110;
  c.fillStyle = "#fff"; square((n - size) / 2, (n - size) / 2, size, 1.45);
  c.translate(n / 2, n / 2); c.scale(k, k); c.translate(-50, -50);
  FOUR.small.forEach((d, i) => { c.fillStyle = i < 3 ? "#1d3a63" : "#4a7dc4"; c.fill(new Path2D(d)); });
  return canvas;
}

// ---------------------------------------------------------------- the page itself

/** The documents that this page brings along. */
const showDoc = name => sheetFlow({legal: "Risks", license: "License", notices: "Parts by others", privacy: "Privacy policy", terms: "Terms of service"}[name], async s => {
  const line = t => t.split(/(\[[^\]]+\]\([^)]+\)|<https:[^>]+>|`[^`]+`|\*\*[^*]+\*\*)/).map(x => { const m = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(x) ?? /^<((.*))>$/.exec(x); return m ? /^https:/.test(m[2]) ? out(m[2], m[1]) : m[1] : /^`/.test(x) ? mono(x.slice(1, -1)) : /^\*\*/.test(x) ? strong(x.slice(2, -2)) : x; });
  const row = t => t.split("|").slice(1, -1).map(x => x.trim()), table = b => h("ul", {class: "parts"}, b.split("\n").slice(2).map(row).map(([first, ...rest]) => h("li", {}, strong(line(first)), rest.map(x => h("div", {}, line(x))))));
  const blocks = D.docs[name].split(/\n{2,}/).map(b => b.trim()).filter((b, i) => b && !(i === 0 && /^# /.test(b))).map(b => /^\|/.test(b) ? table(b) : /^#/.test(b) ? h("h3", {}, b.replace(/^#+\s*/, "")) : /^[-*] /.test(b) ? h("ul", {class: "dots"}, b.split(/\n(?=[-*] )/).map(i => h("li", {}, line(i.slice(2).replace(/\n\s*/g, " "))))) : /^```/.test(b) ? h("pre", {}, b.replace(/^```\w*\n|\n```$/g, "")) : h("p", {}, line(b.replace(/^> ?/gm, "").replace(/\n/g, " "))));
  if (name === "notices") blocks.push(h("h3", {}, "The SIL Open Font License, for the fonts in this page"), h("pre", {}, D.fontLicense));
  await s.done({body: h("div", {class: "doc"}, blocks), main: "Close"});
}, {wide: true});

// Nobody is at the device any more: forget the secrets.
let lastTouch = Date.now();
for (const e of ["pointerdown", "keydown"]) addEventListener(e, () => { lastTouch = Date.now(); }, {passive: true, capture: true});
setInterval(() => { if (vault.worker && Date.now() - lastTouch > 10 * 60000 && !vault.waiting.size && vault.opened.size) { vault.lock(); redraw(); toast("Locked after ten quiet minutes"); } }, 15000);

let waiting_ = false, pressed = 0, later = false;
/** Bring what is on the screen up to date, once for all the changes of this moment, and not under somebody's finger: a button that is replaced between press and release does nothing. */
function redraw() {
  if (waiting_) return;
  waiting_ = true;
  requestAnimationFrame(() => {
    waiting_ = false;
    if (Date.now() - pressed > 2000) return drawNow();
    later = true;
    return setTimeout(released, 2100);             // somebody can also let go outside the window
  });
}
function released() { if (later) { later = false; redraw(); } }
for (const e of ["pointerdown", "keydown"]) addEventListener(e, x => { if (x.key === undefined || x.key === " ") pressed = Date.now(); }, true);
for (const e of ["pointerup", "pointercancel", "keyup"]) addEventListener(e, x => { if (pressed && (x.key === undefined || x.key === " ")) setTimeout(() => { pressed = 0; released(); }, 80); }, true);
/** Without `keep` nothing is written down, so a page that somebody only looks at leaves nothing in the browser. */
function setTheme(theme, keep = true) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]').content = theme === "dark" ? "#0d1015" : "#ffffff";
  if (keep) store.save(d => { d.theme = theme; });
}
