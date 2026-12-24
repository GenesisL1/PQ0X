// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// What the page remembers, and the pieces that the views are made of.

// -------------------------------------------------------- what this browser remembers

const store = {
  key: `pq0x-${D.page}-${D.contract}`, data: {}, lasting: true,
  load() {
    if (this.lasting) try { this.data = JSON.parse(localStorage.getItem(this.key)) ?? {}; } catch { this.lasting = false; }
    this.data.wallets ??= {}; this.data.watch ??= []; this.data.assets ??= {}; this.data.log ??= {};
  },
  /** Other tabs may have changed something, so look again before every change. */
  save(change) {
    this.load();
    change(this.data);
    if (!this.lasting) return this.data;
    const write = () => { try { localStorage.setItem(this.key, JSON.stringify(this.data)); return true; } catch { return false; } };
    if (write()) return this.data;
    for (const list of Object.values(this.data.log)) list.length = Math.min(list.length, 40);      // the browser's space is used up. Keys matter more than old activity
    this.lasting = write();
    return this.data;
  },
  erase() { try { localStorage.removeItem(this.key); } catch { /* then there is nothing in it */ } this.data = {}; },
};
/** The names of what the browser keeps for pages like this one, the newest version first. */
const storesOf = start => { try { return Object.keys(localStorage).filter(k => k.startsWith(start)).sort((a, b) => b.localeCompare(a, "en", {numeric: true})); } catch { return []; } };

// ------------------------------------------------------------------ elements

const ICONS = {
  home: '<path d="M4 10.6 12 4l8 6.6V18a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/><path d="M9.5 20v-5.5h5V20"/>', key: '<circle cx="8" cy="16" r="4.5"/><path d="m11.3 12.7 8.2-8.2M16 8l3 3M13.2 10.8l1.8 1.8"/>',
  network: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c5 5 5 12 0 17-5-5-5-12 0-17z"/>', code: '<path d="m8 7-5 5 5 5M16 7l5 5-5 5"/>', more: '<path d="M5.5 12h.01M12 12h.01M18.5 12h.01" stroke-width="3"/>',
  out: '<path d="M7 17 17 7M9 7h8v8"/>', into: '<path d="M17 7 7 17M15 17H7V9"/>', scan: '<path d="M4 8.5V6a2 2 0 0 1 2-2h2.5M15.5 4H18a2 2 0 0 1 2 2v2.5M20 15.5V18a2 2 0 0 1-2 2h-2.5M8.5 20H6a2 2 0 0 1-2-2v-2.5M4 12h16"/>',
  pen: '<path d="m4.5 19.5 1-4.2L16 4.8a2 2 0 0 1 2.8 0l.4.4a2 2 0 0 1 0 2.8L8.7 18.5zM14 7l3 3"/>', copy: '<rect x="8.5" y="8.5" width="11.5" height="11.5" rx="3"/><path d="M15.5 5.2A2.5 2.5 0 0 0 13.2 4H6.5A2.5 2.5 0 0 0 4 6.5v6.7a2.5 2.5 0 0 0 1.2 2.3"/>',
  qr: '<rect x="4" y="4" width="6" height="6" rx="1.5"/><rect x="14" y="4" width="6" height="6" rx="1.5"/><rect x="4" y="14" width="6" height="6" rx="1.5"/><path d="M14 14.5h2.5V17M20 14v2.5M14 20h2.5M20 20v-.01"/>',
  lock: '<rect x="5" y="10.5" width="14" height="9.5" rx="2.8"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>', unlock: '<rect x="5" y="10.5" width="14" height="9.5" rx="2.8"/><path d="M8 10.5V7.6a4 4 0 0 1 7.6-1.7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', search: '<circle cx="10.8" cy="10.8" r="6.3"/><path d="m15.5 15.5 4.5 4.5"/>', close: '<path d="m6.5 6.5 11 11M17.5 6.5l-11 11"/>', check: '<path d="m5 12.6 4.6 4.6L19 7.6"/>',
  down: '<path d="m6 9.5 6 6 6-6"/>', right: '<path d="m9.5 6 6 6-6 6"/>', refresh: '<path d="M19.5 8.5A8 8 0 0 0 5 8M4.5 4v4.2h4.2M4.5 15.5A8 8 0 0 0 19 16M19.5 20v-4.2h-4.2"/>', download: '<path d="M12 4v11m-4.5-4.5L12 15l4.5-4.5M5 19.5h14"/>',
  file: '<path d="M6 5.5A2 2 0 0 1 8 3.5h5.5l5 5V18a2.5 2.5 0 0 1-2.5 2.5H8.5A2.5 2.5 0 0 1 6 18z"/><path d="M13.5 3.8v4.7h4.7"/>', shield: '<path d="M12 3.5c2.2 1.7 4.6 2.6 7.5 2.9v5.2c0 4.3-2.7 7.3-7.5 8.9-4.8-1.6-7.5-4.6-7.5-8.9V6.4C7.4 6.1 9.8 5.2 12 3.5z"/>',
  snow: '<path d="M12 3v18M4.2 7.5l15.6 9M19.8 7.5l-15.6 9M9.5 4.8 12 7.3l2.5-2.5M9.5 19.2 12 16.7l2.5 2.5"/>', info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8v.01" stroke-width="2"/>', sliders: '<path d="M4 8h5m5 0h6M4 16h8m5 0h3"/><circle cx="11.5" cy="8" r="2.4"/><circle cx="14.5" cy="16" r="2.4"/>',
  pump: '<path d="M12 3.5c3.6 4 5.8 6.8 5.8 10a5.8 5.8 0 0 1-11.6 0c0-3.2 2.2-6 5.8-10z"/><path d="M9.2 14a2.8 2.8 0 0 0 2.5 2.8"/>', coins: '<circle cx="9" cy="9" r="5.5"/><path d="M16.6 10.1a5.5 5.5 0 1 1-6.5 6.5"/>', picture: '<rect x="4" y="4" width="16" height="16" rx="3.5"/><path d="m4.5 16.5 4.2-4.2 3.6 3.6 2.5-2.5 4.7 4.2"/><circle cx="14.7" cy="8.8" r="1.2"/>',
  camera: '<path d="M4 9.5A2.5 2.5 0 0 1 6.5 7H8l1.5-2.5h5L16 7h1.5A2.5 2.5 0 0 1 20 9.5v7a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 16.5z"/><circle cx="12" cy="12.8" r="3.3"/>', offline: '<path d="M4 4l16 16M8.8 16.3a4.6 4.6 0 0 1 6.4 0M5.8 13a9 9 0 0 1 4-2.2M18.2 13a9 9 0 0 0-2.6-1.8M3 9.6a13.4 13.4 0 0 1 3.6-2.4M21 9.6a13.4 13.4 0 0 0-10.6-3.4M12 19.5v.01"/>',
  book: '<path d="M12 6.8C9.8 5 7.2 4.6 4 5v13c3.2-.4 5.8 0 8 1.8 2.2-1.8 4.8-2.2 8-1.8V5c-3.2-.4-5.8 0-8 1.8zM12 6.8v13"/>', stats: '<path d="M5.5 19v-5M12 19V5M18.5 19v-9"/>', fees: '<path d="M6 4h12v16l-3-2-3 2-3-2-3 2z"/><path d="M9.5 9h5M9.5 13h5"/>',
  box: '<path d="m12 3.5 7.5 4.2v8.6L12 20.5l-7.5-4.2V7.7zM4.8 7.9 12 12l7.2-4.1M12 12v8.3"/>', layers: '<path d="m12 4 8.5 4.5L12 13 3.5 8.5zM3.5 13 12 17.5l8.5-4.5"/>', eye: '<path d="M2.8 12c3.7-7.3 14.7-7.3 18.4 0-3.7 7.3-14.7 7.3-18.4 0z"/><circle cx="12" cy="12" r="2.8"/>',
  moon: '<path d="M19.5 14A8 8 0 0 1 10 4.5a8 8 0 1 0 9.5 9.5z"/>', sun: '<circle cx="12" cy="12" r="3.8"/><path d="M12 3v1.7M12 19.3V21M3 12h1.7M19.3 12H21M5.6 5.6l1.2 1.2M17.2 17.2l1.2 1.2M5.6 18.4l1.2-1.2M17.2 6.8l1.2-1.2"/>',
  restore: '<path d="M4 5v4.5h4.5M4.3 9.3A8.2 8.2 0 1 1 4.6 15.5"/><path d="M12 8v4.3l2.8 1.7"/>', wallet: '<path d="M5 7.5h12.5A2.5 2.5 0 0 1 20 10v7.5a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 17.5v-11A2.5 2.5 0 0 1 6.5 4H16M15.5 13.8v.01" /><path d="M15.5 13.8h.01" stroke-width="2.6"/>',
  send: '<path d="M20 4 13.8 20l-3.3-6.5L4 10.2zM10.5 13.5 14.5 9.5"/>', swap: '<path d="M4 8.5h14m-3.5-3.5L18 8.5 14.5 12M20 15.5H6m3.5-3.5L6 15.5 9.5 19"/>',
};
/** The mark of this wallet: p, q, 0 and x in four cells. The three rings stand for the three backup keys, the x for the daily key. */
const FOUR = {
  large: ["M6.5 47.5V27a20.5 20.5 0 1 1 20.5 20.5ZM18.4 27a8.6 8.6 0 1 0 17.2 0a8.6 8.6 0 1 0-17.2 0Z", "M93.5 47.5V27a20.5 20.5 0 1 0-20.5 20.5ZM64.4 27a8.6 8.6 0 1 1 17.2 0a8.6 8.6 0 1 1-17.2 0Z",
    "M6.5 73a20.5 20.5 0 1 1 41 0a20.5 20.5 0 1 1-41 0ZM18.4 73a8.6 8.6 0 1 0 17.2 0a8.6 8.6 0 1 0-17.2 0Z", "M52.5 52.5h9.6L73 63.4l10.9-10.9h9.6v9.6L82.6 73l10.9 10.9v9.6h-9.6L73 82.6 62.1 93.5h-9.6v-9.6L63.4 73 52.5 62.1Z"],
  small: ["M6.5 45.5V26a19.5 19.5 0 1 1 19.5 19.5ZM19 26a7 7 0 1 0 14 0a7 7 0 1 0-14 0Z", "M93.5 45.5V26a19.5 19.5 0 1 0-19.5 19.5ZM67 26a7 7 0 1 1 14 0a7 7 0 1 1-14 0Z",
    "M6.5 74a19.5 19.5 0 1 1 39 0a19.5 19.5 0 1 1-39 0ZM19 74a7 7 0 1 0 14 0a7 7 0 1 0-14 0Z", "M54.5 54.5h9.6L74 64.4l9.9-9.9h9.6v9.6L83.6 74l9.9 9.9v9.6h-9.6L74 83.6l-9.9 9.9h-9.6v-9.6l9.9-9.9-9.9-9.9Z"],
};

/** Markup that this page brings along, never anything from outside. */
function markup(html) { const t = document.createElement("template"); t.innerHTML = html; return t.content.firstElementChild; }
const icon = (name, more = "") => markup(`<svg class="i ${more}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`);
/** The mark as a drawing. `on` says for each of the four cells whether its key is there. */
const mark = (cls, on = [1, 1, 1, 1]) => markup(`<svg class="mark ${cls}" viewBox="6.5 6.5 87 87" aria-hidden="true">${FOUR.large.map((d, i) => `<path class="${i < 3 ? "o" : "x"} ${on[i] ? "on" : ""}" style="--i:${i}" d="${d}"/>`).join("")}</svg>`);

/** An element with attributes, listeners and contents. Texts are only ever set as texts. */
function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (["value", "checked", "disabled", "selected"].includes(k)) e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat(9).filter(x => x !== null && x !== undefined && x !== false && x !== ""));
  return e;
}
/** New contents for an element. Whatever is null or false is left out. The focus stays on a button that is still there. */
function put(e, ...kids) {
  const at = document.activeElement, path = [], said = x => x.tagName + x.getAttribute("aria-label") + x.textContent;
  if (at !== e && e.contains(at)) for (let x = at; x !== e; x = x.parentNode) path.unshift([...x.parentNode.children].indexOf(x));
  e.replaceChildren(...kids.flat(9).filter(x => x !== null && x !== undefined && x !== false && x !== ""));
  const now = path.length ? path.reduce((x, i) => x?.children[i], e) : null;
  if (now && now !== at && said(now) === said(at)) now.focus({preventScroll: true});
  return e;
}
const button = (label, run, props = {}) => h("button", {type: "button", ...props, class: `btn ${props.class ?? ""}`, onclick: run}, props.icon ? icon(props.icon) : null, label);
/** A round button that shows a picture only. */
const round = (name, label, run, props = {}) => h("button", {type: "button", ...props, class: `round ${props.class ?? ""}`, "aria-label": label, title: label, onclick: run}, icon(name));
const para = (...kids) => h("p", {}, ...kids);
const quiet = (...kids) => h("p", {class: "quiet"}, ...kids);
const note = (kind, ...kids) => h("div", {class: `note ${kind}`}, ...kids.filter(Boolean).map(k => typeof k === "string" ? h("p", {}, k) : k));
const factsList = pairs => h("dl", {class: "facts"}, pairs.filter(Boolean).map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v))));
/** Rows to press. Each is {icon or picture or img, label, small, value, run, id, bad, off, end}, and nothing for null. */
const rows = (list, done) => h("ul", {class: "rows"}, list.filter(Boolean).map(x => h("li", {}, h(x.run || done ? "button" : "div", {type: x.run || done ? "button" : null, class: x.bad ? "bad" : "", onclick: x.run || done ? () => (done ?? (() => x.run()))(x) : null, "data-row": x.id ?? null, disabled: x.off ?? false},
  x.img ? h("img", {src: x.img, alt: ""}) : x.picture ?? h("span", {class: "pic"}, icon(x.icon)), h("span", {class: "what"}, h("b", {}, x.label), x.small ? h("small", {}, x.small) : null), x.value !== undefined && x.value !== null && !done ? h("span", {class: "much"}, x.value) : null, x.run || done ? icon(x.end ?? "right", "go") : null))));
/** Something that most people never need. */
const fold = (title, ...kids) => h("details", {class: "fold"}, h("summary", {}, title, icon("down", "down")), h("div", {class: "stack"}, ...kids));
const textLink = (label, run) => h("button", {type: "button", class: "link", onclick: run}, label);
/** Short facts, each with a picture. */
const points = list => h("ul", {class: "points"}, list.filter(Boolean).map(([i, ...t]) => h("li", {}, icon(i), h("span", {}, ...t))));
/** A few choices side by side. */
function segments(label, options, value, run) {
  const e = h("div", {class: "seg", role: "group", "aria-label": label}, options.map(([v, t]) => h("button", {type: "button", "aria-pressed": String(v === value), onclick: x => { for (const b of e.children) b.setAttribute("aria-pressed", String(b === x.currentTarget)); run(v); }}, t)));
  return e;
}
const strong = (...kids) => h("strong", {}, ...kids);
const mono = t => h("code", {}, t);
/** Long text to read or to copy. It scrolls, also with the keyboard. */
const raw = (text, props = {}) => h("div", {tabindex: "0", translate: "no", ...props, class: `out ${props.class ?? ""}`}, text);
const out = (href, label, cls = "link") => href ? h("a", {href, target: "_blank", rel: "noopener noreferrer", class: cls}, label) : null;

/** A label with its field. The field is given back as `.input`. */
function field(label, input, {hint, end, wide} = {}) {
  const id = input.id ||= "f" + ++field.n, small = h("small", {id: id + "-h", hidden: !hint}, hint ?? "");
  input.setAttribute("aria-describedby", small.id);
  const e = h("div", {class: `field ${wide ? "wide" : ""}`}, h("div", {class: "spread"}, h("label", {for: id}, label), end), input, small);
  e.input = input;
  e.say = (text, bad = false) => { small.textContent = text ?? ""; small.hidden = !text; small.className = bad ? "bad" : ""; };
  return e;
}
field.n = 0;
const textInput = (props = {}) => h("input", {type: "text", autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", ...props});
const select = (options, value, onchange) => h("select", {onchange}, options.map(([v, label, off]) => h("option", {value: v, selected: String(v) === String(value), disabled: off}, label)));
const tick = (label, small, props = {}) => { const input = h("input", {type: "checkbox", ...props}), e = h("label", {class: "tick"}, input, h("span", {}, label), small ? h("small", {}, small) : null); e.input = input; return e; };
const pick = (name, value, title, small, props = {}) => h("label", {class: "pick"}, h("input", {type: "radio", name, value, ...props}), h("b", {}, title), h("small", {}, small));
const picked = (root, name) => root.querySelector(`input[name="${name}"]:checked`)?.value ?? null;

/** An address field that says at once whether the capital letters fit. */
function addressField(label, {value = "", hint = "", end, id, wide = true} = {}) {
  const f = field(label, textInput({value, placeholder: "0x…", inputmode: "text", id, class: "mono"}), {hint, end, wide});
  f.input.addEventListener("input", () => {
    const t = f.input.value.trim();
    if (t.length < 42) return f.say(hint);
    try { parseAddress(t); f.say(/[a-f]/.test(t.slice(2)) && /[A-F]/.test(t) ? "No typing mistake." : "This one cannot show typing mistakes. Compare all of it."); } catch (e) { f.say(e.message, true); }
  });
  f.read = () => { if (!f.input.value.trim()) { f.input.focus(); throw new Stop(`Enter this first: ${label}.`); } return parseAddress(f.input.value); };
  return f;
}

/** The icon of a network, or its first letter. */
function coin(net) {
  const svg = net?.icon && D.icons[net.icon];
  return svg ? h("img", {class: "coin", alt: "", src: "data:image/svg+xml," + encodeURIComponent(svg)}) : letter(net?.name);
}
const letter = text => h("span", {class: "coin none", "aria-hidden": "true", "data-letter": (text || "?").slice(0, 1).toUpperCase()});      // a picture and no text, so it is drawn by the style sheet
/** A small picture that belongs to an address, so that two wallets look different. */
function face(address) {
  const b = keccak(bytes(address)), hue = (b[0] << 8 | b[1]) % 360, cells = [];
  for (let y = 0; y < 5; y++) for (let x = 0; x < 3; x++) if (b[2 + y * 3 + x] & 1) for (const c of new Set([x, 4 - x])) cells.push(`<rect x="${c + 1.5}" y="${y + 1.5}" width="1.04" height="1.04"/>`);
  const e = markup(`<svg class="coin" viewBox="0 0 8 8" aria-hidden="true" fill="hsl(${hue} 48% 42%)"><rect width="8" height="8" fill="hsl(${hue} 45% 92%)"/>${cells.join("")}</svg>`);
  return e;
}
const twoLines = a => h("code", {}, h("span", {}, a.slice(0, 21)), h("span", {}, a.slice(21)));
/** The names of a wallet's two accounts, the same on every screen. The PQ0X account holds the assets and is post quantum. The gas account is an ordinary one that pays the network. */
const PQ = "PQ0X account", GAS = "Gas account";
/** An account with its name and its short address, for a row of facts. */
const labelled = (name, address) => [name, address ? h("small", {}, mono(brief(address))) : null];
/** The whole address of an account under its name, so that nobody takes one for the other. */
const whose = (name, small, address) => h("div", {class: "whose"}, h("b", {}, name), small ? h("small", {}, small) : null, twoLines(address));
const timeOf = t => new Date(t).toLocaleString("en-US", {dateStyle: "medium", timeStyle: "short"});
const two = n => String(n).padStart(2, "0");
const today = () => { const d = new Date(); return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`; };

// ------------------------------------------------------------- saying something

let toastTimer = 0;
function toast(text, bad = false) {
  const t = $("toast");
  put(t, icon(bad ? "info" : "check"), h("span", {}, text));
  t.hidden = false;
  try { t.hidePopover(); } catch { /* not open */ }
  try { t.showPopover(); } catch { /* an older browser shows it below a sheet */ }
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { try { t.hidePopover(); } catch { /* not open */ } t.hidden = true; }, bad ? 7000 : 3500);
}
async function copy(text, said = "Copied") {
  try { await navigator.clipboard.writeText(text); } catch {
    const a = h("textarea", {class: "sr"}, text);
    (document.querySelector("dialog[open]:last-of-type") ?? document.body).append(a);
    a.select();
    const ok = document.execCommand("copy");
    a.remove();
    if (!ok) return toast("The browser did not allow copying. Select the text and copy it by hand.", true);
  }
  toast(said);
}
function saveFile(name, content, type = "application/json") {
  const url = URL.createObjectURL(content instanceof Blob ? content : new Blob([content], {type})), a = h("a", {href: url, download: name.replace(/[^\p{L}\p{N}. _-]/gu, "")});
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

/** One cell of a table for a spreadsheet. A token can have any name, also one that a spreadsheet would take for a formula. Only a plain number may begin with a minus. */
const csvCell = v => { const t = String(v ?? ""), formula = /^[=+\-@\t\r\n\uff1d\uff0b\uff0d\uff20]/.test(t) && !/^-?\d+(\.\d+)?$/.test(t); return `"${formula ? "'" : ""}${t.replaceAll('"', '""')}"`; };
/** A table as a file for a spreadsheet. Each line is an object with the columns of `head`. */
const saveTable = (name, head, lines) => saveFile(`${name}.csv`, [head.map(csvCell).join(","), ...lines.map(r => head.map(k => csvCell(r[k])).join(","))].join("\r\n") + "\r\n", "text/csv");

// -------------------------------------------------------------------- sheets

/** A person closed the sheet. Nothing to say about that. */
class Closed extends Error {}
const STAY = Symbol("stay");

class Sheet {
  constructor(title, {wide = false} = {}) {
    this.head = h("h2", {id: "s" + ++Sheet.n, tabindex: "-1"}, title);
    this.body = h("div", {class: "sheet"});
    this.sign = h("span", {class: "sign", hidden: true});
    this.el = h("dialog", {class: wide ? "wide" : "", "aria-labelledby": this.head.id}, h("header", {}, this.sign, this.head, round("close", "Close", () => this.close(), {class: "x"})), this.body);
    this.el.addEventListener("close", () => { this.gone = true; this.el.remove(); this.reject?.(new Closed()); this.onclose?.(); if (document.activeElement === document.body) $("content").focus({preventScroll: true}); });
    this.el.addEventListener("pointerdown", e => {                           // a press beside the sheet
      const r = this.el.getBoundingClientRect();
      if (e.target === this.el && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) this.close();
    });
    document.body.append(this.el);
    this.el.showModal();
  }
  close() { if (!this.gone) this.el.close(); }
  title(text) { this.head.textContent = text; }
  /** While a wallet is made, the mark beside the title fills up: a ring for every backup key, then the x for the daily key. */
  keys(many) { this.sign.hidden = many === null; put(this.sign, mark("cells", [0, 1, 2, 3].map(i => i < many))); }
  show(...kids) {
    if (this.gone) throw new Closed();
    put(this.body, kids);
    this.body.scrollTop = 0;
    (this.body.querySelector("[autofocus]") ?? this.head).focus({preventScroll: true});
  }
  /** Show something and wait until a person goes on. `run` gives the result. If it fails, its message shows up here and the person can correct it.
      With `ready` the sheet also goes on by itself, as soon as that gives something. `why` is a message to start with. */
  step({body, main = "Continue", id = null, run = () => true, extra = [], danger = false, off = false, ready = null, why = null}) {
    return new Promise((resolve, reject) => {
      this.reject = reject;
      const problem = h("div", {class: "note bad", role: "alert", hidden: !why}, why ? para(why) : null), buttons = [];
      let over = false;
      const end = value => { over = true; resolve(value); };
      const go = job => async () => {
        if (buttons.some(b => b.dataset.busy)) return;
        problem.hidden = true;
        buttons.forEach(b => { b.dataset.busy = "1"; b.disabled = true; });
        try {
          const value = await job();
          if (value !== STAY) return end(value);
        } catch (e) {
          if (e instanceof Closed) return;
          put(problem, h("p", {}, explain(e)));
          problem.hidden = false;
          problem.scrollIntoView({block: "nearest"});
        }
        buttons.forEach(b => { delete b.dataset.busy; b.disabled = b === buttons[0] && form.off; });
      };
      const enter = e => { if (e.key === "Enter" && main && !e.defaultPrevented && !e.isComposing && e.target.matches("input:not([type=checkbox],[type=radio],[type=file])")) { e.preventDefault(); if (!buttons[0].disabled) go(run)(); } };
      const form = h("form", {class: "stack", novalidate: true, autocomplete: "off", onsubmit: e => e.preventDefault(), onkeydown: enter}, body, problem), foot = h("div", {class: "foot-buttons"});
      form.off = off;
      if (main) buttons.push(h("button", {type: "button", id, class: `btn ${danger ? "danger" : "main"}`, disabled: off, onclick: go(run)}, main));
      for (const [label, job, props] of extra.filter(Boolean)) buttons.push(button(label, go(job), props));
      foot.append(...buttons);
      if (buttons.length) form.append(foot);
      form.allow = yes => { form.off = !yes; if (!buttons[0].dataset.busy) buttons[0].disabled = !yes; };
      this.form = form;
      this.show(form);
      if (ready) (async () => { while (!over && !this.gone) { const got = await Promise.resolve().then(ready).catch(() => null); if (got && !over && !buttons.some(b => b.dataset.busy)) return end(got); await wait(3000); } return undefined; })();
    });
  }
  /** A form, and what is worked out from it before anything is signed or sent. If that fails, the form comes back with the reason and with everything that was typed. */
  async prepare(options, go) {
    for (let why = null, title = this.head.textContent; ;) {
      const got = await this.step({...options, why});
      try { return await go(got); } catch (e) { if (e instanceof Closed || this.gone) throw e; noteDown(e); why = explain(e); this.title(title); }
    }
  }
  /** A list of things to choose from. `run` of the chosen one gives the result, or its message if it fails. */
  menu(items, {head = null, foot = null} = {}) {
    return new Promise((resolve, reject) => {
      this.reject = reject;
      const problem = h("div", {class: "note bad", role: "alert", hidden: true});
      let busy = false;
      const choose = async x => {
        if (busy) return;
        busy = true; problem.hidden = true;
        try { resolve(x.run ? await x.run() : x.value); } catch (e) { if (!(e instanceof Closed)) { put(problem, h("p", {}, explain(e))); problem.hidden = false; } }
        busy = false;
      };
      this.show(head, rows(items, choose), problem, foot);
    });
  }
  busy(text, small) { this.show(h("div", {class: "busy", role: "status"}, mark("working"), h("b", {}, text), small ? quiet(small) : null)); }
  /** The end of something: what happened, and a button that closes. */
  async done({body, main = "Done", run, extra}) { await this.step({body, main, run, extra}); this.close(); }
}
Sheet.n = 0;
/** Something has worked: the four shapes fall into place. */
const success = (title, ...kids) => h("div", {class: "success"}, mark("placed"), h("b", {role: "status"}, title), ...kids);

/** A fault of this page itself belongs into the browser's console. */
const noteDown = e => { if (!(e instanceof Stop || e instanceof NoAnswer || e instanceof NodeError || e?.code)) console.error(e); };
/** Start something that a person asked for. Errors that no sheet has shown come up as a toast. */
async function flow(run) {
  try { await run(); } catch (e) { if (!(e instanceof Closed)) { noteDown(e); toast(explain(e), true); } }
}
/** The same inside a new sheet. An error stays in the sheet. */
const sheetFlow = (title, run, options) => flow(async () => {
  const s = new Sheet(title, options);
  try { await run(s); } catch (e) {
    if (e instanceof Closed || s.gone) throw e;
    noteDown(e);
    await s.done({body: note("bad", explain(e)), main: "Close"});
  }
});
