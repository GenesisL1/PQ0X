# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The command line. Try: python3 -m pq0x --help"""
import argparse
import contextlib
import datetime
import functools
import getpass
import json
import os
import pathlib
import re
import secrets
import sys
import warnings

from . import PROTOCOL, __version__, account as A, chain as C, checks, keys, wallet as W
from .abi import checksum, decode, encode, parse_address, to_bytes
from .installation import SETTING, chain_name, coin, here, networks, price
from .keccak import keccak256

GENESISL1 = "https://rpc.genesisl1.org"


# --------------------------------------------------------------- files

def home():
    path = pathlib.Path(os.environ.get("PQ0X_HOME", pathlib.Path.home() / ".pq0x"))
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def write(path, data, fresh=False, mode=0o600):
    path = pathlib.Path(path)
    if fresh and path.exists():
        raise W.WalletError(f"{path} already exists. Nothing was overwritten")
    part = path.with_name(path.name + ".part")
    part.unlink(missing_ok=True)
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, path)


def read(path):
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise W.WalletError(f"there is no file {path}") from None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not data.get("pq0x"):
        raise W.WalletError(f"{path} is damaged or not a PQ0X file")
    return data


def identity_in(data, path):
    """The keys and chains in a wallet file. The address has to fit them, so a changed file is noticed."""
    if data["pq0x"] != PROTOCOL:
        raise W.WalletError(f"{path} was made for PQ0X {data['pq0x']}, not for {PROTOCOL}")
    try:
        i = A.Identity(data["backups"], {c: (g["daily"], g["guarded"]) for c, g in data["chains"].items()}, data["creator"])
        fits = data["address"] == i.address and all(len(x["backups"]) == 3 and int(x["file"]) > 0 for x in data["live"].values())
    except (KeyError, TypeError, AttributeError, ValueError):
        raise W.WalletError(f"{path} is damaged or not a wallet file") from None
    if not fits:
        raise W.WalletError(f"{path} was changed: its address does not fit its keys")
    return i


def daily_keys_in(data, path):
    """Take the encrypted daily keys out of a backup file of the wallet page, as {number: what belongs into NAME.daily-N.json}."""
    found = data.pop("daily keys", {})
    if not isinstance(found, dict) or not all(n.isdigit() and isinstance(x, dict) and x.get("kind") == "daily key" and x.get("tag") for n, x in found.items()):
        raise W.WalletError(f"{path} is damaged or not a wallet file")
    return {int(n): x for n, x in found.items()}


class Files:
    """NAME.json holds no secret. NAME.daily-1.json, -2 and so on are encrypted."""

    def __init__(self, name):
        if not name.replace("-", "").replace("_", "").isalnum() or name == "payer":
            raise W.WalletError("a wallet name has letters, digits, - and _ only, and is not payer")
        self.name, self.path, self.rpc = name, home() / f"{name}.json", ""

    def load(self):
        self.data = read(self.path)
        self.identity = identity_in(self.data, self.path)
        return self

    def save(self, fresh=False):
        write(self.path, self.data, fresh)

    def live(self, chain):
        """What this file knows about a chain: the backup keys that work there, the number of the daily key file, and since when."""
        return self.data["live"].setdefault(str(chain), {"backups": self.data["backups"], "file": 1})

    def compared(self, chain):
        """The account is open there and has the backup keys of this file. A copy on an offline computer shows how old that is."""
        self.live(chain).update(open=True, compared=datetime.date.today().isoformat())
        self.save()

    def known_to_papers(self):
        """The transaction that opens an account for the first time names all of its keys. From then on two papers and the address bring it back. A test
        network or a private one does not count, because it may be gone tomorrow. Before that it also takes a copy of this file. `kept` is the day when this program has written one or read one."""
        return any(x.get("open") and int(c) in networks() and not networks()[int(c)].get("test") for c, x in self.data["live"].items())

    def key_there(self, chain, public):
        """Is the daily key that works on a chain on this computer? None if that takes a passphrase to find out."""
        live, first = self.live(chain), self.identity.chains.get(chain)
        first = first and "0x" + first[0].hex()                # number 1 is the key from the first day, and the address names it
        all_ = [live.get("daily") or first if n == live["file"] else first if n == 1 else None for n in self.numbers()]
        return True if public in all_ else None if None in all_ else False

    def newest(self):
        """The number of the newest daily key that this wallet uses on any chain, or that was just made."""
        return max([self.data.get("fresh", 0)] + [x["file"] for x in self.data["live"].values() if x.get("open")])

    def newer_elsewhere(self, chain):
        """The chains where a newer daily key works than on this one. After a theft the one from before is the thief's key too."""
        mine = self.live(chain)["file"]
        return [chain_name(c) for c, x in sorted((int(c), x) for c, x in self.data["live"].items()) if c != chain and x.get("open") and x["file"] > mine]

    def places(self):
        """[(where, the three backup keys that work there, the day this was compared with the chain)]"""
        known = sorted((int(c), x) for c, x in self.data["live"].items())
        return [(chain_name(c), x["backups"], x.get("compared", "never")) for c, x in known if x.get("open") or x["backups"] != self.data["backups"]] + [
            ("chains where the account is not open yet", self.data["backups"], None)]

    def daily_path(self, number):
        return home() / f"{self.name}.daily-{number}.json"

    def numbers(self):
        """The daily key files on this machine, the newest first."""
        found = (p.stem.rsplit("-", 1)[1] for p in home().glob(f"{self.name}.daily-*.json"))
        return sorted((int(n) for n in found if n.isdigit()), reverse=True)

    def add_daily_keys(self, found):
        """Save daily keys from a backup file. One that is here already stays as it is, and no file is overwritten."""
        here_ = set()
        for n in self.numbers():
            with contextlib.suppress(W.WalletError):
                here_.add(read(self.daily_path(n)).get("tag"))
        for n, box in sorted(found.items()):
            if box["tag"] not in here_:
                while self.daily_path(n).exists():
                    n += 1
                write(self.daily_path(n), box, fresh=True)
                print(f"Saved {self.daily_path(n)}. It opens with the passphrase that it has in the wallet page.")

    def seed(self, number):
        path = self.daily_path(number)
        return keys.unlock(read(path), hidden(f"Passphrase for {path.name}: "), "daily key")

    def new_seed(self):
        used = [x["file"] for x in self.data["live"].values()] if hasattr(self, "data") else []
        number, seed = max([0, *self.numbers(), *used]) + 1, secrets.token_bytes(32)
        write(self.daily_path(number), keys.lock(seed, choose_passphrase(f"the new daily key file {self.daily_path(number).name}"), "daily key"), fresh=True)
        return number, seed


# -------------------------------------------------------- asking a person

def hidden(prompt):
    """Read a secret from the keyboard without showing it. Nothing is taken from a file or a pipe."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except getpass.GetPassWarning:
            raise W.WalletError("secrets are typed on a keyboard, where nobody can see them. Run this in a terminal and without a pipe") from None


@contextlib.contextmanager
def private_screen():
    """The second screen of a terminal. What was on it is gone afterwards, from the window's history too. It cannot be scrolled,
    so this gives a function that empties it and shows a text at its top."""
    if not sys.stdout.isatty():
        raise W.WalletError("secrets are shown on a screen only and never written to a file. Run this in a terminal and without a pipe")
    second = os.name != "nt" and os.environ.get("TERM", "dumb") != "dumb"
    print("\x1b[?1049h" if second else "", end="", flush=True)
    try:
        yield lambda text: print(("\x1b[H\x1b[2J" if second else "\n") + text, flush=True)
    finally:
        print("\x1b[?1049l" if second else "\n" * 60, end="", flush=True)


def confirm(question):
    if input(f"{question} Type yes: ").strip().lower() != "yes":
        raise W.WalletError("stopped. Nothing was saved or sent")


def choose_passphrase(what):
    offer, wrong = keys.new_passphrase(), ""
    with private_screen() as show:
        while True:
            show(f"{wrong}A passphrase protects {what}. This one is strong:\n\n    {offer}\n")
            p = hidden("Write it down and press Enter to use it, or type your own: ")
            if not p:
                if hidden("Type it once to check: ").split() == offer.split():
                    return offer
                wrong = "That was not the same.\n\n"
                continue
            weak = keys.weakness(p)
            if not weak and hidden("Again: ") == p:
                return p
            wrong = f"Too easy to guess: {weak}.\n\n" if weak else "The two were different.\n\n"


def ask_guarded(given=None):
    """Who may pay is the owner's decision, so there is no silent default."""
    if given:
        return given == "yes"
    print("\nWhat should a payment take?\n"
          "  1  Security level Standard: the daily key alone. It is in a file on your everyday computer, so whoever takes over that computer can pay as well.\n"
          "  2  Security level High: the daily key and one backup key. Then every payment also takes 24 words from paper.")
    while True:
        answer = input("Type 1 or 2: ").strip()
        if answer in ("1", "2"):
            return answer == "2"


def policy(guarded):
    return "Security level High: payments take the daily key and one backup key" if guarded else "Security level Standard: payments take the daily key alone"


def write_down(backup, title, all_of_it=False):
    """Show the 24 words of a new backup key until some or all of them were typed from paper."""
    words, wrong = backup.phrase.split(), ""
    spots = sorted(range(24) if all_of_it else secrets.SystemRandom().sample(range(24), 4))
    asked = "all 24 words" if all_of_it else "words " + ", ".join(str(s + 1) for s in spots)
    table = "\n".join("   " + "".join(f"{i + j + 1:>4} {words[i + j]:10}" for j in range(4)) for i in range(0, 24, 4))
    with private_screen() as show:
        while True:
            show(f"{title}\n\n{table}\n{wrong}")
            typed = [w if keys.number(w) is None else keys.WORDS[keys.number(w)]       # four letters are enough, and numbers from the paper are left out
                     for w in hidden(f"Write them down. Then type {asked} from your paper: ").lower().split() if any(ch.isalpha() for ch in w)]
            if typed == [words[s] for s in spots]:
                return
            first = next((spots[n] + 1 for n, w in enumerate(typed[:len(spots)]) if w != words[spots[n]]), None)
            wrong = f"\n{f'Word {first} is another one' if first else 'Some words are missing or too many'}. Compare the paper with the screen.\n"


def type_words(stop=False):
    """24 words, all at once or one by one, hidden while they are typed. None if `stop` is set and the first line is empty."""
    words = []
    while len(words) < 24:
        typed = hidden(f"Word {len(words) + 1} of 24{', or Enter to stop' if stop and not words else ''}: ").lower().split()
        if not typed and not words and stop:
            return None
        for w in typed:
            if keys.number(w) is None:
                print(f"Word {len(words) + 1} is not in the word list. Go on from there.")
                break
            words.append(w)
    return " ".join(words)


def ask_backup(allowed, why, stop=False):
    """Read words until they are one of these backup keys, given as {public key: what it is}."""
    print(f"\n{why}")
    while True:
        words = type_words(stop)
        if words is None:
            return None
        try:
            b = keys.Backup.from_phrase(words)
        except ValueError as e:
            print(f"{e}. Again from the first word.")
            continue
        if b.public in allowed:
            print(f"That is {allowed[b.public]}.")
            return b
        print("These words fit together, but they are not a key that belongs here.")


def words_here(a):
    """Asked once per command, before somebody types backup words on a computer that is online."""
    if not getattr(a, "agreed", False):
        print("This takes words from your paper, and this computer is online. Whoever has got into it could read them.\n"
              "Safer: run the command again with --save FILE, sign the file on a computer that is offline, then use pq0x submit here.")
        confirm("Type the words here all the same?")
        a.agreed = True


@functools.lru_cache(None)
def payer(create=False):
    """Unlocked once per run."""
    path = home() / "payer.json"
    if not path.exists():
        if not create:
            raise W.WalletError("there is no paying account yet. Run: pq0x payer")
        secret = C.Payer.new_secret()
        write(path, keys.lock(secret, choose_passphrase("the paying account"), "paying account"), fresh=True)
        print("The paying account is an ordinary account that only pays for gas. Keep a small amount in it.")
        return C.Payer(secret)
    return C.Payer(keys.unlock(read(path), hidden("Passphrase for the paying account: "), "paying account"))


def units(text, decimals):
    """An amount such as 1.25 in the smallest units. It goes digit by digit, so nothing is ever rounded."""
    if not 0 <= decimals < 256:
        raise W.WalletError(f"this token claims to have {decimals} decimals")
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", text):
        raise W.WalletError(f"{text} is not an amount. Write it like 1250.5, without a sign and without commas")
    whole, _, part = text.partition(".")
    part = part.rstrip("0")
    if len(part) > decimals:
        raise W.WalletError(f"{text} has more than {decimals} decimals")
    n = int(whole + part.ljust(decimals, "0"))
    if not 0 < n < 1 << 256:
        raise W.WalletError(f"{text} is not an amount that can be sent")
    return n


# --------------------------------------------- requests and their signatures

def open_ends(r):
    """(how many backup keys still have to sign, the new keys that still have to, whether the daily key does)"""
    need = {"open": 2, "reset": 2, "freeze": 1}.get(r["kind"], int(r.get("guarded", False)))
    have = sum(A.signature(r, b) is not None for b in r["backups"])
    return max(0, need - have), [k for k in r.get("prove", []) if k not in r.get("proofs", {})], r["kind"] in ("spend", "message") and "daily signature" not in r


def wanted(r):
    """({key: what it is} for the backup keys that have to sign in any case, the same for all that still can)"""
    more, new, _ = open_ends(r)
    now = {to_bytes(b): f"backup key {n}" for n, b in enumerate(r["backups"], 1)}
    must = {to_bytes(k): now.get(to_bytes(k), "the new backup key") for k in new}
    return must, {**{b: name for b, name in now.items() if more and not A.signature(r, b)}, **must}


def lacks(r):
    """The backup signatures that a request still needs, in words, or nothing."""
    must = wanted(r)[0]
    any_ = open_ends(r)[0] - sum(b in map(to_bytes, r["backups"]) for b in must)  # any key will do for these
    return both([f"{any_} backup signature{'s' * (any_ > 1)}"] * (any_ > 0) + sorted(must.values()))


def both(names):
    return ", ".join(names[:-1]) + " and " * (len(names) > 1) + names[-1] if names else ""


def stage(r):
    """What a request in a file is worth to somebody who has it."""
    missing = both([lacks(r)] * bool(lacks(r)) + ["your daily key, which signs when you submit it"] * open_ends(r)[2])
    only = checksum(r["terms"]["submitter"]) if r["kind"] == "spend" else A.ZERO
    then = f"{'whoever has the file' if only == A.ZERO else 'only ' + only} can use it, and nobody asks you again."
    if missing:
        return f"Nobody can use it yet. It still needs {missing}." + f" With that it is complete: {then}" * (r["kind"] == "spend" and not open_ends(r)[2])
    return f"It is complete. {then[0].upper()}{then[1:]}"


def show_request(r):
    """Say what a request does. Raises if it is damaged, before a person is asked for anything."""
    try:
        if r["pq0x"] != PROTOCOL:
            raise KeyError("pq0x")
        words = A.describe(r)
        A.digest(r), open_ends(r)
    except (KeyError, TypeError, AttributeError, IndexError):
        raise W.WalletError("this request is damaged or made for another version") from None
    print("\n" + "\n".join(words) + "\n")


def collect(a, r):
    """Ask for the words that a request still needs on this computer."""
    while lacks(r):
        words_here(a)
        A.sign_with_backup(r, ask_backup(wanted(r)[1], f"This still needs {lacks(r)}."))


def fee_to(acc, r):
    """Who gets the service fee of a payment. Nobody signs that: the contract pays the receiver whose fee is in force when the payment is sent,
    so the one of an announced fee is named too if it can start before the payment ends."""
    now, coming, start = acc.fees()
    has = lambda x: x[1] > 0 or int(x[3]) > 0
    to = [checksum(x[0]) for x, at in ((now, 0), (coming, start)) if has(x) and at <= r["deadline"] and (x is now or start > acc.chain.now())]
    return " or ".join(dict.fromkeys(to))


def finish(a, f, acc, r):
    """Show a new request. Then save it for the offline computer, or have it signed here and use it."""
    show_request(r)
    if r["kind"] == "spend" and (r["terms"]["feeRate"] or int(r["terms"]["feePrice"])) and (to := fee_to(acc, r)):
        print(f"The service fee goes to {to}.\n")
    if a.save:
        save(a, f, acc, r)
    else:
        collect(a, r)
        use(f, acc, r)


def save(a, f, acc, r):
    """Write a request to a file. The daily key signs only when it comes back, unless somebody else shall send it."""
    other = r["kind"] == "spend" and r["terms"]["submitter"] != A.ZERO and a.repay != "payer"
    if other:
        confirm(f"With the {'signed ' * bool(lacks(r))}file {r['terms']['submitter']} can make this payment, and nobody asks you again. Another payment of yours, sent before it, makes the file worthless. Sign it with the daily key?")
        acc.sign(r, daily_for(f, acc))
    elif not lacks(r):
        raise W.WalletError("no backup key has to sign this, because the account has the security level Standard. Leave out --save" + (", or name somebody else who sends it: --repay ADDRESS" if r["kind"] == "spend" else ""))
    write(a.save, r, fresh=True)
    print(f"Saved to {a.save}. {stage(r)}")
    if lacks(r):
        print(f"Sign it on the offline computer: pq0x sign {a.save}")
    if r["kind"] == "freeze" and r["deadline"] == A.FOREVER:
        print("Then keep it. This file can freeze the account and do nothing else. It works until two backup keys next act on this chain, so make a new one after that.\n"
              f"In an emergency: pq0x freeze {f.name} --file {a.save}{f.rpc}")
    elif other:
        print(f"Then give it to the owner of that address, with a copy of {f.path.name}. They use it with: pq0x submit {f.name} {a.save}{f.rpc}")
    else:
        print(f"Then use it here: pq0x submit {f.name} {a.save}{f.rpc}")


def submit_file(f, acc, path, kind=None):
    """Use a request from a file. Whatever is missing is named, and nobody is asked for backup words here."""
    r = read(path)
    show_request(r)
    if kind and r["kind"] != kind:
        raise W.WalletError(f"{path} is not a {kind}, so it was not used")
    acc.check(r)
    if lacks(r):
        raise W.WalletError(f"{stage(r)} Sign it on the offline computer: pq0x sign {path}")
    use(f, acc, r)


def use(f, acc, r=None):
    """Ask, let the daily key sign if it has not yet, and send. Without a request this opens the account on a listed chain."""
    c, row = acc.chain, networks().get(acc.chain.id(), {})
    if r and r["kind"] == "message":
        if not c.code(acc.address):
            print(f"The account is not open here yet. Only websites that know ERC-6492 can check its signature now. Many do not, and they refuse it later as well. It is better to open the account first: pq0x open {f.name}{f.rpc}")
        confirm("Sign this?")
        if open_ends(r)[2]:
            acc.sign(r, daily_for(f, acc))
        print("0x" + acc.message_signature(r).hex())
        return
    p, unit = payer(), coin(c.id())
    agreed, have = 0, c.balance(p.address)
    while True:
        if r:
            acc.check(r, p.address)  # also after the question, because something else can have come first in the meantime
        likely, most, least = price(c, *acc.gas(r, p.address))
        if least > agreed:  # the first time, and again if what was agreed is not enough any more
            print(f"Gas: about {C.coins(likely)} {unit}, at most {C.coins(most, up=True)} {unit}{', and the fee for data of this network' * bool(row.get('dataFee'))}. The paying account {p.address} has {C.coins(have)}.")
            if have < most:
                raise W.WalletError("the paying account has too little. It must have the highest amount, and gets back what is not used")
            confirm("Send this?" if not agreed else "That is more than before. Send it all the same?")
            agreed = most
        if not r or not open_ends(r)[2]:
            break
        acc.sign(r, daily_for(f, acc))
    receipt = acc.submit(p, r, agreed) if r else acc.open(p, most=agreed)
    gas, (paid, data, operator, part) = int(receipt["gasUsed"], 16), C.cost(receipt, row)
    more = " and ".join([f"{C.coins(data)} for data"] * bool(data) + [f"{C.coins(operator)} for the operator"] * bool(operator))
    print(f"Done: {receipt['transactionHash']}  ({gas:,} gas{f', {C.coins(paid)} {unit}' if paid else ''}{f' with {more}' if more else ''}{', without the fee for data, which the node does not name' if part else ''})")
    live, first = f.live(c.id()), not f.known_to_papers()
    if r and r["kind"] == "reset":
        live["backups"], live["daily"] = r["keys"]["backups"], "0x" + to_bytes(r["keys"]["daily"]).hex()
    if not r or r["kind"] == "open":
        live["tx"] = receipt["transactionHash"]
        if r:
            live["daily"] = "0x" + to_bytes(r["genesis"]["daily"]).hex()
    if r and r.get("file"):
        live["file"] = r["file"]
    f.compared(c.id())
    if "tx" in live and first:
        print(f"From now on two of your papers and the address bring the wallet back. Write \"open on {chain_name(c.id())}\" on all three.")
    if r and r["kind"] == "reset":
        print(f"Make a new copy of {f.path.name}" + (f" and of {f.daily_path(r['file']).name}" if r.get("file") else "") + ". Copies from before do not have these keys.")


def daily_for(f, acc):
    """The daily key that the account uses on this chain. It is looked for in the recorded file first, then in the others."""
    chain, public = acc.chain.id(), acc.login_state()["daily"]
    live = f.live(chain)
    for file in sorted(f.numbers(), key=lambda n: (n != live["file"], -n)):
        d = keys.Daily(f.seed(file), chain)
        if d.public == public:
            live.update(file=file, daily="0x" + public.hex())
            return d
        print(f"{f.daily_path(file).name} has another key than the one that the account uses on this chain.")
    raise W.WalletError(f"the account's daily key is not on this computer. Bring a newer copy of its file, {f.name}.daily-N.json, or let two backup keys set a new one: pq0x reset {f.name} --new-daily{f.rpc}")


# ------------------------------------------------------------- commands

def default_rpc():
    return os.environ.get("PQ0X_RPC", GENESISL1)


def open_chain(a):
    """--rpc is the URL of a node, or the name or number of a network that this program knows."""
    row = next((r for r in networks().values() if a.rpc.lower() in (r["slug"], str(r["id"]))), None)
    c = C.Chain(row["node"] if row else a.rpc)
    if row and c.id() != row["id"]:
        raise W.WalletError(f"{row['node']} is a node of {chain_name(c.id())}, not of {row['name']}")
    return c


def on_chain(a):
    f, c = Files(a.name).load(), open_chain(a)
    f.rpc = again(a)
    return f, c, W.Account(c, f.identity, f.live(c.id())["backups"])


def again(a):
    """For the commands that the program suggests: the network that this one is about."""
    return "" if a.rpc == default_rpc() else f" --rpc {a.rpc}"


def cmd_creator(a):
    if a.address:
        write(SETTING, {"creator": parse_address(a.address)}, mode=0o644)
        print("Wallets that you make from now on belong to this installation. Wallets that you have keep theirs.\n")
    home_ = here()
    print(f"Creator   {home_.creator}\nPQ0X      {home_.kernel}\nDeployer  {home_.deployer}")


def cmd_new(a):
    f, home_ = Files(a.name), here()
    if f.path.exists():
        raise W.WalletError(f"there already is a wallet called {a.name}")
    if not re.fullmatch(r"[0-9]+(,[0-9]+)*", a.chains) or not all(0 < int(c) < 1 << 256 for c in a.chains.split(",")):
        raise W.WalletError("write the numbers of the chains like this: --chains 29,8453,1")
    chains = sorted({int(c) for c in a.chains.split(",")})
    for c in chains:
        if c not in networks() or "stop" in networks()[c]:
            print(networks()[c]["stop"] if c in networks() else f"This program does not know a chain with the number {c}.")
            confirm(f"List {chain_name(c)} all the same?")
    guarded = ask_guarded(a.guarded)
    print("\nThree backup keys belong to this wallet, 24 words each. Write each one on its own sheet of paper and keep\n"
          "the sheets in different places. Any two of them can replace every other key, on every chain. One alone can\n"
          "only freeze the account. They are never saved on a computer. Best make the wallet on one that is offline.")
    input("Press Enter when you have three sheets of paper: ")
    backups = []
    for n in range(1, 4):
        backups.append(keys.Backup.new())
        write_down(backups[-1], f"Backup key {n} of 3 for {a.name}")
    number, seed = f.new_seed()
    print("Making the daily keys...")
    public = ["0x" + b.public.hex() for b in backups]
    i = A.Identity(public, {c: (keys.Daily(seed, c).public, guarded) for c in chains})
    f.data = {"pq0x": PROTOCOL, "name": a.name, "creator": i.home.creator, "address": i.address, "backups": public, "chains": listed(i),
              "live": {str(c): {"backups": public, "file": number} for c in chains}}
    f.save(fresh=True)
    print(f"\n{i.address}\n\nThis is your address, the same on every chain. Write it on the three sheets too. Listed: {', '.join(map(chain_name, chains))}. {policy(guarded)}."
          f"\nIt works only where the PQ0X of {home_.creator} is installed. Nobody can move coins that arrive anywhere else."
          f"\nSo before anybody sends something, ask for that chain: pq0x show {a.name} --rpc NETWORK. It has to say READY."
          f"\n\nUNTIL THE ACCOUNT WAS OPENED ONCE, THE PAPERS ALONE CANNOT BRING IT BACK. It also takes {f.path.name}, and pq0x open {a.name} ends that."
          f"\n{f.path} holds no secret, and without it the account cannot be opened on further chains. Keep copies: pq0x export {a.name} FILE"
          f"\nNow type every phrase once in full from paper: pq0x check {a.name}")


def listed(identity):
    return {str(c): {"daily": "0x" + daily.hex(), "guarded": guarded} for c, (daily, guarded) in identity.chains.items()}


def cmd_check(a):
    """Which papers work where? A key that was replaced on one chain still belongs to all the others."""
    f = Files(a.name).load()
    where, seen = {}, set()
    for place, backups, _ in f.places():
        for n, b in enumerate(backups, 1):
            where.setdefault(to_bytes(b), (n, []))[1].append(place)
    names = {b: f"backup key {n}" + (", for " + " and ".join(at) if len(where) > 3 else "") for b, (n, at) in where.items()}
    print("The words stay hidden while you type them. Best do this on a computer that is offline.")
    while len(seen) < len(where):
        b = ask_backup(names, f"{len(seen)} of {len(where)} backup keys checked.", stop=True)
        if not b:
            break
        seen.add(b.public)
    print()
    for place, backups, day in f.places() if len(f.places()) > 1 or len(seen) < len(where) else ():
        have = [n for n, b in enumerate(backups, 1) if to_bytes(b) in seen]
        print(f"{place[0].upper()}{place[1:]}: {len(have)} of 3 papers are right{'' if len(have) > 1 else '. THAT IS NOT ENOUGH, two are needed'}."
              + ("" if len(have) == 3 else " Not checked: backup key " + ", ".join(str(n) for n in (1, 2, 3) if n not in have) + ".")
              + ("" if day is None else f" Compared with the chain: {day}."))
    if len(where) > 3 or any(day for _, _, day in f.places()):
        print(f"This is what {f.path.name} on this computer knows. If a key was replaced since then from another computer, bring a new copy of the file first.")
    if len(seen) < len(where):
        raise W.WalletError("not every backup key was checked")
    print("All phrases are right.")


def cmd_show(a):
    """Can this wallet receive here, and how does it stand? This looks at the wallet's own installation, whatever the creator setting says."""
    f, c, acc = on_chain(a)
    cid, home_, s = c.id(), f.identity.home, acc.status()
    print(f"{acc.address}\n{chain_name(cid)}: {A.amount(c.balance(acc.address))} {coin(cid)}\n")
    there, no = {name: home_.state(c, name) for name in home_.address}, networks().get(cid, {}).get("stop", "").rstrip(".")
    if "wrong code" in there.values():
        no = "There is other code where PQ0X should be: " + ", ".join(home_.address[n] for n, state in there.items() if state == "wrong code")
    elif not all(there.values()):
        no = f"The PQ0X of {home_.creator} is not installed on this chain. {home_.way_in(c)}"
    elif not s and not no:  # nobody has used the account here, so find out whether it would work
        bad = [title for title, ok, _ in checks.run(c, home_) if not ok]
        no = "PQ0X is installed here and does not do what it should. Failed: " + ", ".join(bad) if bad else ""
    if no:
        print(f"DO NOT SEND ANYTHING HERE. {no}.")
    if no and not s:
        return 1
    if not s:
        if not f.known_to_papers() and not f.data.get("kept"):  # and the account is not open here
            print("NOT YET. PQ0X is installed here and passed its five tests, but this account was never opened. Until it is, the papers alone cannot bring it back.\n"
                  f"Open it first: pq0x open {a.name}{f.rpc}\nOr keep a copy of {f.path.name} in another place, which the papers need until then: pq0x export {a.name} FILE")
            return 1
        if cid in f.identity.chains:
            print(f"READY to receive. PQ0X is installed and passed its five tests.\nThe account is not open yet. Open it before you send a larger amount: pq0x open {a.name}{f.rpc}\n{policy(f.identity.chains[cid][1])}."
                  + f"\nUntil it is open on some chain, the papers alone cannot bring it back. Keep the copy of {f.path.name}." * (not f.known_to_papers()))
            if newer := f.newer_elsewhere(cid):
                print(f"THE FIRST DAILY KEY STILL COUNTS HERE. You have set a newer one on {', '.join(newer)}. If somebody may have the first one, open the account here and set a new key before anybody sends something: "
                      f"pq0x reset {a.name} --new-daily{f.rpc}")
        else:
            print("READY to receive only if you still have two of the three backup keys from the day you made the wallet. This chain is not in the address's\n"
                  f"list, so opening the account takes them: pq0x open {a.name}{f.rpc}")
        return 0
    print(f"FROZEN. {A.PAUSED}\nTwo backup keys start the account again: pq0x reset {a.name}{f.rpc}" if s["frozen"]
          else f"{'The' if no else 'READY. The'} account is open. {policy(s['guarded'])}.")
    if s["checker"] != A.ZERO:
        print(f"Signatures are checked by {s['checker']}, not by the built-in checker.")
    now, coming, start = (A.ZERO, 0, A.ZERO, 0), (A.ZERO, 0, A.ZERO, 0), 0
    if not no:
        now, coming, start = acc.fees()
    if now[1] or int(now[3]):
        print(f"Service fee: {A.fee_words(now, acc.unit(now[2]) if int(now[3]) else None)}, to {checksum(now[0])}" + (". The price instead of the share: --fee-price" if now[1] and int(now[3]) else "."))
    if start > c.now():
        print(f"Service fee from {A.date(start)}: {A.fee_words(coming, acc.unit(coming[2]) if int(coming[3]) else None)}" + (f", to {checksum(coming[0])}." if coming[1] or int(coming[3]) else "."))
    if f.key_there(cid, "0x" + s["daily"].hex()) is False:
        print("THE CURRENT DAILY KEY IS MISSING. " + (f"Another one was set here than the one in {f.daily_path(f.live(cid)['file']).name}. Bring a newer copy of the files" if f.numbers() else "None is on this computer. Bring a copy of its file")
              + f", or let two backup keys set a new one: pq0x reset {a.name} --new-daily{f.rpc}")
    elif newer := f.newer_elsewhere(cid):
        print(f"AN OLDER DAILY KEY WORKS HERE. You have set a newer one on {', '.join(newer)}. If somebody may have the older one, set a new key here too: pq0x reset {a.name} --new-daily{f.rpc}")
    if s["backups known"]:
        f.compared(cid)
    else:
        print(f"The backup keys were changed elsewhere, so {f.path.name} is out of date. Run: pq0x restore {a.name}{f.rpc}")
    return int(bool(no))


def cmd_payer(a):
    """The paying account, or with --of the gas accounts that the wallet page has for this wallet, one for every daily key."""
    to, f = parse_address(a.empty_to) if a.empty_to else None, Files(a.of).load() if a.of else None
    if f and not f.numbers():
        raise W.WalletError(f"there is no daily key of {f.name} on this computer, and its gas account comes from that")
    for n in f.numbers() if f else [None]:
        p = C.Payer(keys.gas_secret(f.seed(n))) if f else payer(create=True)
        print(p.address)
        c = open_chain(a)
        unit, have = coin(c.id()), c.balance(p.address)
        print(f"{A.amount(have)} {unit} on {chain_name(c.id())}")
        if to and (have or not f):
            gas = int(c.rpc("eth_estimateGas", {"from": p.address, "to": to, "value": "0x1"}), 16)
            value = have - gas * c.fees()[1] * 5 // 4
            if value <= 0:
                raise W.WalletError("that does not even pay for the transfer")
            confirm(f"Send {A.amount(value)} {unit} to {to}?")
            print("Done: " + C.send(c, p, to, value=value, gas=gas)["transactionHash"])


def cmd_open(a):
    f, c, acc = on_chain(a)
    if acc.status():
        raise W.WalletError("the account is already open on this chain")
    acc._shared()
    start = f.identity.chains.get(c.id())
    if start:
        # The address fixes how the account starts here, so there is nothing to sign and nothing to choose.
        if a.save:
            raise W.WalletError("nobody has to sign this, because the address lists this chain. Leave out --save")
        if a.guarded and (a.guarded == "yes") != start[1]:
            raise W.WalletError(f"the address lists this chain with another start, and that cannot change before the account is open: {policy(start[1])}.\n"
                                f"Open it without --guarded. Then two backup keys can change it: pq0x reset {a.name} --guarded {a.guarded}{f.rpc}")
        print(f"\nOpens  {acc.address}\non     {chain_name(c.id())}\n{policy(start[1])}.\n")
        use(f, acc)
    else:
        if not f.numbers():
            raise W.WalletError("no daily key file is on this computer")
        number = f.numbers()[0]
        r = acc.open_request(keys.Daily(f.seed(number), c.id()), ask_guarded(a.guarded))
        r["file"] = number
        finish(a, f, acc, r)
        if a.save:
            return
    print(f"Keep copies of {f.path.name}: pq0x export {a.name} FILE. If all are lost, the program can rebuild it from this transaction.")


def spend(a, calls):
    f, c, acc = on_chain(a)
    acc._running(acc._open())
    if not f.numbers():
        daily_for(f, acc)
    who, highest = None, 0
    if a.repay:
        who = parse_address(a.repay) if a.repay != "payer" else payer().address
        highest = c.fees()[1]
    # Whoever signs on another computer needs time. Such a file is worth nothing before the last signature is there.
    hours, wishes = 24 if a.save and (a.repay in (None, "payer") or acc._open()["guarded"]) else 1, calls(c, acc)
    if a.fee_price and not acc.shares(wishes):
        print("The service fee takes nothing from this, so no price is paid either.")
        a.fee_price = False
    r = acc.payment(wishes, submitter=who, price=highest, deadline=c.now() + 3600 * hours, fee_as_price=a.fee_price)
    acc.enough(r)
    finish(a, f, acc, r)


def ask(c, contract, kind, question, *args):
    """One answer from a token or NFT contract."""
    types = [t for t in question[question.index("(") + 1:-1].split(",") if t]
    try:
        return decode([kind], c.call(contract, keccak256(question.encode())[:4] + encode(types, args)))[0]
    except C.NoAnswer:
        raise
    except (C.RpcError, ValueError):
        raise W.WalletError(f"the contract at {contract} does not answer {question}. Is the address right, and the chain?") from None


def cmd_send(a):
    to, asset = parse_address(a.to), parse_address(a.token or a.nft) if a.token or a.nft else None

    def calls(c, acc):
        if to in (A.ZERO, acc.address, asset, *acc.identity.home.address.values()):
            raise W.WalletError("whatever you send to that address is lost")
        if a.nft:
            if not re.fullmatch(r"[0-9]+", a.amount):
                raise W.WalletError(f"{a.amount} is not the number of an NFT")
            owner = ask(c, asset, "address", "ownerOf(uint256)", int(a.amount))
            if owner != acc.address:
                raise W.WalletError(f"NFT number {int(a.amount)} belongs to {owner}")
            return [W.nft_call(asset, acc.address, to, int(a.amount))]
        places = ask(c, asset, "uint256", "decimals()") if asset else 18
        n = units(a.amount, places)
        have = ask(c, asset, "uint256", "balanceOf(address)", acc.address) if asset else c.balance(acc.address)
        if have < n:
            raise W.WalletError(f"the account has {A.amount(have, places)} {'of this token' if asset else coin(c.id())}")
        return [W.token_call(asset, to, n, places) if asset else W.call(to, n)]

    spend(a, calls)


def cmd_call(a):
    spend(a, lambda c, acc: [W.call(parse_address(a.target), units(a.value, 18) if a.value else 0, to_bytes(a.data))])


def cmd_login(a):
    f, c, acc = on_chain(a)
    text = None if a.hash else a.text if a.file is None else pathlib.Path(a.file).read_bytes().decode()
    acc.login_state()
    if not f.numbers():
        daily_for(f, acc)
    minutes = a.minutes or (60 if a.save else 10)
    if minutes < 0:
        raise W.WalletError("--minutes is a positive number")
    finish(a, f, acc, acc.message(to_bytes(a.hash) if a.hash else A.message_hash(text), parse_address(a.caller) if a.caller else A.ZERO, c.now() + 60 * minutes, text))


def cmd_reset(a):
    f, c, acc = on_chain(a)
    s = acc._open()
    backups, checker, code = list(acc.backups), None, b""
    if bool(a.replace_backup) != bool(a.with_key):
        raise W.WalletError("a new backup key is made on the offline computer: pq0x new-backup. Then name its public key here: --replace-backup N --with-key 0x...")
    if a.with_key:
        backups[a.replace_backup - 1] = key = to_bytes(a.with_key)
        if len(key) != 32 or key in (*acc.backups, s["daily"]):
            raise W.WalletError("--with-key takes the public key of a new backup key, 0x and 64 digits")
        print(f"Keep the old sheet of backup key {a.replace_backup} if you have it. It still belongs to every other chain, until you replace it there.")
    if a.checker:
        checker = A.ZERO if a.checker == "built-in" else parse_address(a.checker)
        code = c.code(checker) if checker != A.ZERO else b""
        if checker != A.ZERO:
            if not code:
                raise W.WalletError(f"there is no contract at {checker}")
            risky = W.changeable(code)
            print(f"The contract at {checker} has {len(code):,} bytes of code with the keccak256 0x{keccak256(code).hex()}. Compare that with what its authors publish.")
            if risky:
                print(f"WARNING: its code has {', '.join(risky)}. Such a contract can change what it does, or somebody else can change it. A signature checker does not need that.")
    new, number = None, None
    if s["frozen"] and not a.new_daily:
        confirm("This starts the account again with the same daily key. If that key may be stolen, stop and add --new-daily. Continue?")
    if a.new_daily:
        # A stolen file means a new file. Further chains can then move to the same new file.
        number = f.newest()
        if number > f.live(c.id())["file"] and number in f.numbers() and input(
                f"{f.daily_path(number).name} was made for another chain after a theft or loss. If nobody else can have it, use it here too."
                " Type yes, or press Enter to make a new one: ").strip().lower() == "yes":
            seed = f.seed(number)
        else:
            number, seed = f.new_seed()
            f.data["fresh"] = number
            f.save()
        new = keys.Daily(seed, c.id())
    stays = daily_for(f, acc) if checker and not new else None
    r = acc.reset_request(new, backups, {"yes": True, "no": False, None: None}[a.guarded], checker, stays)
    if number:
        r["file"] = number
    if code:
        r["checker code"] = "0x" + keccak256(code).hex()
    finish(a, f, acc, r)


def cmd_freeze(a):
    f, c, acc = on_chain(a)
    if a.file:
        submit_file(f, acc, a.file, "freeze")
        return
    r = acc.freeze_request(forever=bool(a.save_ready))
    a.save = a.save or a.save_ready
    finish(a, f, acc, r)


def wallet_of(r):
    """The wallet on this computer that a request belongs to. Without one nobody here could tell whose keys the request names."""
    for path in sorted(home().glob("*.json")):
        try:
            data = read(path)
        except W.WalletError:
            continue
        if data.get("address") != checksum(r["account"]) or "backups" not in data:
            continue
        f = Files(path.stem).load()
        mine = f.data["backups"] if r["kind"] == "open" else f.live(int(r["chain"]))["backups"]
        if [to_bytes(b) for b in r["backups"]] != [to_bytes(b) for b in mine]:
            raise W.WalletError(f"DO NOT SIGN THIS. It names other backup keys than {path.name} on this computer.\n"
                                f"If you have replaced a key yourself since, bring a new copy of the file first: pq0x restore {f.name} --from FILE")
        return f
    raise W.WalletError(f"this computer has no wallet file for {checksum(r['account'])}, so it cannot tell whether the keys in this request are yours.\n"
                        "Bring a copy of the file. It holds no secret: pq0x restore NAME --from FILE")


def cmd_sign(a):
    """For a computer that is offline. One phrase signs all the files it is given."""
    requests, allowed, f = [(path, read(path)) for path in a.files], {}, None
    for path, r in requests:
        print(f"\n--- {path}")
        show_request(r)
        f = wallet_of(r)
        print(f"This is your wallet {f.name}, and the backup keys fit. {stage(r)}")
        allowed.update(wanted(r)[1])
    if not allowed:
        raise W.WalletError("no backup key has to sign " + ("this" if len(requests) == 1 else "any of these"))
    b = ask_backup(allowed, "Compare this with what you intend. If it is right, type the words of a backup key. Press Ctrl-C to refuse.")
    mine = [(path, r) for path, r in requests if b.public in wanted(r)[1]]
    confirm("Sign this?" if len(mine) == 1 else f"Sign these {len(mine)} requests?")
    for path, r in mine:
        A.sign_with_backup(r, b)
        write(path, r)
        print(f"Signed {path}. {stage(r)}")


def cmd_submit(a):
    f, _, acc = on_chain(a)
    submit_file(f, acc, a.file)


def cmd_new_backup(a):
    b = keys.Backup.new()
    write_down(b, "A new backup key. Nothing saves it, so paper is the only copy.", all_of_it=True)
    print(f"Its public key, for pq0x reset WALLET --replace-backup N --with-key:\n0x{b.public.hex()}")


def cmd_export(a):
    """A copy of the public wallet file, read back and checked."""
    f = Files(a.name).load()
    write(a.file, {k: v for k, v in f.data.items() if k != "kept"}, fresh=True)
    i = identity_in(read(a.file), a.file)
    f.data["kept"] = datetime.date.today().isoformat()
    f.save()
    others = ", ".join(f.daily_path(n).name for n in sorted(f.numbers()))
    print(f"{a.file} is a good copy. It holds no secret.{f' The daily keys are in files of their own, copy them too: {others}.' * bool(others)}\nAddress  {i.address}\nCreator  {i.home.creator}\nChains   {', '.join(map(chain_name, i.chains))}")


def cmd_restore(a):
    """Bring NAME.json back from a copy or from the transaction that opened the account, and bring its backup keys up to date."""
    f, old, daily = Files(a.name), None, {}
    if f.path.exists():
        try:
            old = read(f.path)
            identity_in(old, f.path)
        except W.WalletError:  # what a damaged file says is worth nothing, but it is not thrown away either
            old = None
            if not a.copy and not a.tx:
                raise
            damaged = f.path.with_name(f.path.name + ".damaged")
            os.replace(f.path, damaged)
            print(f"{f.path.name} was damaged. It has the name {damaged.name} now.")

    def same(i):
        if old and old.get("address") != i.address:
            raise W.WalletError(f"{f.path} belongs to another address. Choose another name")

    if a.copy:
        f.data = read(a.copy)
        i, daily = identity_in(f.data, a.copy), daily_keys_in(f.data, a.copy)
        same(i)
        f.data["name"], asked = a.name, False
        # The address proves the creator, the list of chains and the keys from the first day, but not the keys that came later.
        here_ = old or {"live": {}, "backups": f.data["backups"]}
        for c in sorted({*f.data["live"], *here_["live"]}, key=int):
            new, now = (x["live"].get(c, x) for x in (f.data, here_))
            for n, (b, was) in enumerate(zip(new["backups"], now["backups"]), 1):
                if to_bytes(b) != to_bytes(was):
                    print(f"{chain_name(int(c))}, backup key {n}\n  in the copy   {b}, compared with the chain: {new.get('compared', 'never')}\n"
                          f"  {'in the file here' if old else 'on the first day'}  {was}" + (f", compared with the chain: {now.get('compared', 'never')}" if old else ""))
                    asked = True
        if asked:
            confirm("Only go on if you have replaced these keys yourself. Take the ones from the copy?")
        for c, x in (old or {"live": {}})["live"].items():  # an old copy does not make this computer forget what has happened since
            y = f.data["live"].setdefault(c, x)
            if x.get("open"):
                y["open"] = True
            if x["file"] > y["file"] and f.daily_path(x["file"]).exists():
                y.pop("daily", None)
                y.update({k: x[k] for k in ("file", "daily") if k in x})
        f.data["kept"] = datetime.date.today().isoformat()
    else:
        c, f.rpc = open_chain(a), again(a)
        if a.tx:
            i, first = W.rebuild(c, a.tx, parse_address(a.address) if a.address else None, old and old["creator"])
            same(i)
            f.data = {"live": {}, **(old or {}), "pq0x": PROTOCOL, "name": a.name, "creator": i.home.creator, "address": i.address, "backups": ["0x" + b.hex() for b in i.backups], "chains": listed(i)}
        elif old:
            i, first = f.load().identity, 0
        else:
            raise W.WalletError("give a copy of the wallet file, --from FILE, or the transaction with which this program opened the account, --tx 0x...")
        print("Comparing the backup keys with the chain...")
        f.live(c.id())["backups"] = ["0x" + b.hex() for b in W.current_backups(c, i, first)]
        if c.code(i.address):
            f.live(c.id()).update({"tx": a.tx} if a.tx else {})
            f.compared(c.id())
    f.save()
    f.add_daily_keys(daily)
    print(f"{i.address}\nSaved {f.path}. Creator {i.home.creator}. Listed: {', '.join(map(chain_name, i.chains))}.")
    if not f.numbers():
        print(f"No daily key is on this computer. Copy the newest {a.name}.daily-N.json here, or let two backup keys set a new one: pq0x reset {a.name} --new-daily{f.rpc}")


GROUPS = {
    "Start": ("creator", "new", "check", "export", "payer", "open"),
    "Use": ("show", "send", "login", "call"),
    "Emergency": ("freeze", "reset", "restore"),
    "With an offline computer": ("sign", "submit", "new-backup"),
}


def parser():
    p = argparse.ArgumentParser(prog="pq0x", usage="python3 -m pq0x COMMAND [options]", formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"{__version__}, for the contract PQ0X {PROTOCOL}")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND", help=argparse.SUPPRESS)
    words = {}

    def add(name, run, text, wallet=True, rpc=True):
        words[name] = text
        s = sub.add_parser(name, description=text[0].upper() + text[1:] + ".")
        s.set_defaults(run=run, save=None, repay=None)
        if wallet:
            s.add_argument("name", metavar="WALLET")
        if rpc:
            s.add_argument("--rpc", default=default_rpc(), metavar="NETWORK",
                           help="the URL of a node, or the name of a network from page/networks.json, for example base (default: GenesisL1, or PQ0X_RPC)")
        return s

    def saving(s):
        s.add_argument("--save", metavar="FILE", help="write the request to a file, to sign it on a computer that is offline. Sends nothing")

    def guard(s, text):
        s.add_argument("--guarded", nargs="?", const="yes", choices=("yes", "no"), help=text)

    s = add("creator", cmd_creator, "show or choose the installation that new wallets belong to", wallet=False, rpc=False)
    s.add_argument("address", nargs="?", help="the account that made the installation")
    s = add("new", cmd_new, "make a wallet, works offline", rpc=False)
    s.add_argument("--chains", default="29", help="chain numbers to list in the address, for example 29,8453,1 (default: 29, GenesisL1)")
    guard(s, "the security level: yes is High, every payment takes the daily key and one backup key. no is Standard. Without it the program asks")
    add("check", cmd_check, "type the backup phrases from paper and see which ones work where, works offline", rpc=False)
    s = add("export", cmd_export, "write a copy of the wallet file and check it, works offline. It holds no secret", rpc=False)
    s.add_argument("file", metavar="FILE")
    s = add("payer", cmd_payer, "make or show the ordinary account that pays for gas", wallet=False)
    s.add_argument("--of", metavar="WALLET", help="the gas account that the wallet page has for this wallet")
    s.add_argument("--empty-to", metavar="ADDRESS", help="send what is left in it to this address")
    s = add("open", cmd_open, "open the account on a chain")
    guard(s, "for a chain that the address does not list: the security level. yes is High, no is Standard")
    saving(s)
    add("show", cmd_show, "whether the wallet can receive on a chain, its balance and its state")
    s = add("send", cmd_send, "send coins, tokens or an NFT")
    s.add_argument("to", metavar="TO")
    s.add_argument("amount", metavar="AMOUNT", help="amount, or the token number with --nft")
    group = s.add_mutually_exclusive_group()
    group.add_argument("--token", metavar="ADDRESS")
    group.add_argument("--nft", metavar="ADDRESS")
    t = add("call", cmd_call, "call any contract")
    t.add_argument("target", metavar="CONTRACT")
    t.add_argument("data", metavar="DATA", help="0x...")
    t.add_argument("--value", help="coins to send along")
    for x in (s, t):
        x.add_argument("--fee-price", action="store_true", help="pay the service fee as the price in its token instead of a share, where there is one")
        x.add_argument("--repay", nargs="?", const="payer", metavar="ADDRESS", help="the account pays the gas back to the paying account, or to ADDRESS, which is then the only one that can send it")
        saving(x)
    s = add("login", cmd_login, "sign a message for a website")
    group = s.add_mutually_exclusive_group(required=True)
    group.add_argument("text", nargs="?")
    group.add_argument("--file", help="sign the text in this file, exactly as it is")
    group.add_argument("--hash", help="sign this 32-byte hash. You will not see what it stands for")
    s.add_argument("--caller", metavar="ADDRESS", help="only this contract may use the signature")
    s.add_argument("--minutes", type=int, help="how long the signature is valid (default: 10, or 60 with --save)")
    saving(s)
    s = add("freeze", cmd_freeze, "stop the account at once, takes one backup key")
    group = s.add_mutually_exclusive_group()
    group.add_argument("--file", help="use a freeze that was signed before")
    group.add_argument("--save-ready", metavar="FILE", help="write a freeze without a time limit, to sign it offline and keep it for an emergency")
    saving(group)
    s = add("reset", cmd_reset, "replace keys or unfreeze, takes two backup keys")
    s.add_argument("--new-daily", action="store_true", help="after a theft or loss: a new daily key in a new file")
    s.add_argument("--replace-backup", type=int, choices=(1, 2, 3), metavar="N", help="put the key of --with-key in the place of backup key N")
    s.add_argument("--with-key", metavar="PUBLIC_KEY", help="the public key of a backup key that was made with pq0x new-backup")
    s.add_argument("--guarded", choices=("yes", "no"), help="the security level: yes is High, every payment also takes a backup key. no is Standard")
    s.add_argument("--checker", metavar="ADDRESS", help="only if a fault is found in the built-in signature checker: use this contract instead, or built-in to go back. Every key has to sign")
    saving(s)
    s = add("restore", cmd_restore, "bring the wallet file back, or bring its backup keys up to date")
    group = s.add_mutually_exclusive_group()
    group.add_argument("--from", dest="copy", metavar="FILE", help="a copy of the wallet file, or a backup file of the wallet page. Works offline")
    group.add_argument("--tx", help="the transaction with which this program opened the account")
    s.add_argument("--address", help="with --tx: the address you expect, for nodes that do not show whole transactions")
    s = add("sign", cmd_sign, "add a backup signature to saved requests, works offline", wallet=False, rpc=False)
    s.add_argument("files", metavar="FILE", nargs="+")
    s = add("submit", cmd_submit, "use a saved and signed request. Never asks for backup words")
    s.add_argument("file", metavar="FILE")
    add("new-backup", cmd_new_backup, "make one new backup key, works offline", wallet=False, rpc=False)
    p.description = "Post quantum, non-custodial web3 wallet. Your keys - your coins. One address on every EVM chain. Subject to security audit.\n\n" + "\n\n".join(
        f"{title}\n" + "\n".join(f"  {name:12}{words[name]}" for name in names) for title, names in GROUPS.items()) + "\n\nMore about a command: pq0x COMMAND --help"
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    payer.cache_clear()
    try:
        return a.run(a) or 0
    except (W.WalletError, C.RpcError, ValueError, OSError) as e:
        print("pq0x: " + "\n".join(map(A.visible, W.explain(e).split("\n"))), file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.", file=sys.stderr)
        return 130
