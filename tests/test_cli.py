# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The command line from a first wallet to recovery after a theft, with a scripted person at the keyboard."""
import builtins
import contextlib
import getpass
import io
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

from lab import A, C, checksum, COIN, CREATOR, HOME, keccak256, keys, lab, N, Node, ROOT, set_fee, SHOP, to_bytes, W
from pq0x import cli

SECRET = "river lantern orbit plaza cactus"
TABLE = re.compile(r"(\d+) ([a-z]+)")


class Screen(io.StringIO):
    def isatty(self):
        return True


class Person:
    """Answers the prompts. Knows only what was on the screen or on paper."""

    def __init__(self):
        self.screen, self.hand, self.answer, self.guarded, self.written = Screen(), [], "yes", "1", []

    def text(self):
        return self.screen.getvalue()

    def typed(self, prompt=""):
        """What everybody can see. Words and passphrases must never be asked for here."""
        self.screen.write(prompt)
        if "Type 1 or 2" in prompt:
            return self.guarded
        if "Type yes" in prompt:
            return self.answer
        if "Press Enter when" in prompt:
            return ""
        raise AssertionError(f"unexpected question: {prompt}")

    def hidden(self, prompt=""):
        self.screen.write(prompt)
        if "from your paper" in prompt:
            table = self.text()[:self.text().rindex("Write them down")].rsplit("\x1b[2J", 1)[-1].split("\n", 1)[1]
            words = [w for _, w in sorted((int(n), w) for n, w in TABLE.findall(table))]
            assert len(words) == 24, table
            if " ".join(words) not in self.written:
                self.written.append(" ".join(words))
            return " ".join(words if "all 24" in prompt else [f"{n}. {words[int(n) - 1][:4]}" for n in re.findall(r"\d+", prompt)])   # with the numbers of the paper
        if prompt.startswith("Word 1 of 24"):
            if not self.hand:
                raise AssertionError("words were asked for, and nobody expected that")
            return self.hand.pop(0)
        return SECRET


class CommandLine(unittest.TestCase):
    def run_as(self, *args, hand=(), code=0):
        p = self.person
        p.hand, p.screen = list(hand), Screen()
        with contextlib.redirect_stdout(p.screen), contextlib.redirect_stderr(p.screen):
            got = cli.main(list(args))
        self.assertEqual(got, code, p.text())
        self.assertEqual(p.hand, [], "phrases left over")
        for phrase in filter(None, hand):
            self.assertNotIn(phrase, p.text())
        return p.text()

    def setUp(self):
        self.person = Person()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.home = pathlib.Path(self.dir.name)
        saved = builtins.input, getpass.getpass, cli.open_chain, os.environ.get("PQ0X_HOME")

        def back():
            builtins.input, getpass.getpass, cli.open_chain = saved[:3]
            os.environ.pop("PQ0X_HOME") if saved[3] is None else os.environ.__setitem__("PQ0X_HOME", saved[3])
        self.addCleanup(back)
        builtins.input, getpass.getpass = self.person.typed, self.person.hidden
        cli.open_chain = lambda a: lab(int(a.rpc)).chain
        os.environ["PQ0X_HOME"] = str(self.home)
        os.environ["TERM"] = "xterm"

    def make(self, *extra):
        self.person.written = []
        out = self.run_as("new", "savings", *extra)
        paper = list(self.person.written)
        self.assertEqual([len(p.split()) for p in paper], [24] * 3)
        return paper, json.loads((self.home / "savings.json").read_text())["address"], out

    def payer(self, chain):
        return re.search(r"0x[0-9a-fA-F]{40}\n", self.run_as("payer", "--rpc", str(chain))).group(0).strip()

    def funded(self, chain, *extra):
        """A wallet that is open on a chain, with money in it and in the paying account."""
        l = lab(chain)
        paper, address, _ = self.make(*extra)
        l.pay(address, 5 * COIN)
        l.pay(self.payer(chain), 5 * COIN)
        self.opened = re.search(r"Done: (0x[0-9a-f]{64})", self.run_as("open", "savings", "--rpc", str(chain)))[1]
        return l, paper, address

    def file(self, name):
        return str(self.home / name)

    def new_backup(self):
        """(phrase on paper, public key) from pq0x new-backup"""
        self.person.written = []
        out = self.run_as("new-backup")
        return self.person.written[0], re.search(r"0x[0-9a-f]{64}", out).group(0)


class AWholeLife(CommandLine):
    def test_from_new_wallet_to_recovery(self):
        l = lab()
        paper, address, out = self.make("--chains", "29")
        self.assertIn(address, out)
        self.assertIn("What should a payment take?", out)
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["savings.daily-1.json", "savings.json"])
        everything = "".join(p.read_text() for p in self.home.iterdir())
        for phrase in paper:
            self.assertNotIn(keys.from_phrase(phrase).hex(), everything)
        for p in self.home.iterdir():
            self.assertEqual(p.stat().st_mode & 0o077, 0)
        self.assertIn("All phrases are right", self.run_as("check", "savings", hand=[paper[2], paper[0], paper[1]]))
        self.assertIn("already is a wallet", self.run_as("new", "savings", code=1))

        payer = self.payer(29)
        self.assertIn("NOT YET. PQ0X is installed here", self.run_as("show", "savings", "--rpc", "29", code=1))
        early = self.run_as("login", "savings", "early", "--rpc", "29")
        self.assertLess(early.index("not open here yet"), early.index("Sign this?"))          # before the question
        self.assertTrue(l.deploy("Site").call("check", address, A.message_hash("early"), to_bytes(early.split()[-1])))
        l.pay(address, 10 * COIN)
        self.assertIn("has too little", self.run_as("open", "savings", "--rpc", "29", code=1))
        l.pay(payer, 5 * COIN)
        opened = re.search(r"0x[0-9a-f]{64}", self.run_as("open", "savings", "--rpc", "29")).group(0)
        self.assertIn("already open", self.run_as("open", "savings", "--rpc", "29", code=1))

        to = checksum("0x" + "5c" * 20)
        shown = self.run_as("send", "savings", to, "1.5", "--rpc", "29")
        for text in (f"Send 1.5 L1 to {to}", "Chain    GenesisL1 (29)", "Gas: about 0.0", "at most 0.0", f"The paying account {payer} has"):
            self.assertIn(text, shown)
        self.assertEqual(l.balance(to), COIN * 3 // 2)
        token, nft = l.deploy("Token", 0), l.deploy("Nft")
        token.send("mint", address, 5_000_000)
        nft.send("mint", address, 41)
        shown = self.run_as("send", "savings", to, "2.25", "--token", token.address, "--rpc", "29", "--repay")
        self.assertIn(f"Send 2,250,000 base units of token {token.address} to {to}\n   That is 2.25 if the token has 6 decimals", shown)
        self.run_as("send", "savings", to, "41", "--nft", nft.address, "--rpc", "29")
        self.assertEqual((token.call("balanceOf", to), nft.call("ownerOf", 41)), (2_250_000, to))
        for why, *bad in (("typing mistake", to[:-1] + "D", "1"), ("not an amount that", to, "0"), ("more than 18 decimals", to, "1.0000000000000000001"), ("not an amount", to, "nan"), ("not an amount", to, "1e1"),
                          ("not an amount", to, "1,5"), ("has 2.75 of this token", to, "9", "--token", token.address), ("is lost", token.address, "1", "--token", token.address), ("is lost", address, "1"),
                          ("is lost", A.ZERO, "1"), ("is lost", HOME.kernel, "1"), ("is lost", HOME.checker, "1"), ("the account has 8.", to, "1000"), ("belongs to " + to, to, "41", "--nft", nft.address),
                          ("does not answer ownerOf", to, "4", "--nft", token.address), ("not the number of an NFT", to, "4_1", "--nft", nft.address), ("does not answer decimals()", to, "1", "--token", payer)):
            self.assertIn(why, self.run_as("send", "savings", *bad, "--rpc", "29", code=1))

        text = "example.org wants you to sign in\r\n\nNonce: 7\n"
        (self.home / "login.txt").write_bytes(text.encode())
        signature = self.run_as("login", "savings", "--file", self.file("login.txt"), "--rpc", "29").split()[-1]
        self.assertTrue(l.deploy("App").call("check", address, A.message_hash(text), to_bytes(signature)))
        app = l.deploy("App")
        blind = self.run_as("login", "savings", "--hash", "0x" + "77" * 32, "--caller", app.address, "--rpc", "29")
        self.assertIn("can be anything", blind)
        self.assertTrue(app.call("check", address, b"\x77" * 32, to_bytes(blind.split()[-1])))

        ready = self.file("freeze.json")
        self.assertIn("Nobody can use it yet", self.run_as("freeze", "savings", "--save-ready", ready, "--rpc", "29"))
        self.assertIn("It is complete. Whoever has the file can use it", self.run_as("sign", ready, hand=[paper[1]]))
        self.run_as("freeze", "savings", "--file", ready, "--rpc", "29")
        self.assertIn("FROZEN", self.run_as("show", "savings", "--rpc", "29"))
        self.assertIn("frozen", self.run_as("send", "savings", to, "1", "--rpc", "29", code=1))
        # the computer was stolen: a new daily key in a new file, and a new sheet for backup key 2
        new_paper, public = self.new_backup()
        self.run_as("reset", "savings", "--new-daily", "--replace-backup", "2", "--with-key", public, "--rpc", "29", hand=[paper[0], paper[2], new_paper])
        (self.home / "savings.daily-1.json").unlink()
        self.run_as("send", "savings", to, "2", "--rpc", "29")
        self.assertEqual(l.balance(to), COIN * 7 // 2)

        # the wallet file is gone too, and comes back from the chain
        before = json.loads((self.home / "savings.json").read_text())
        (self.home / "savings.json").unlink()
        self.run_as("restore", "savings", "--tx", opened, "--rpc", "29")
        after = json.loads((self.home / "savings.json").read_text())
        self.assertEqual((after["address"], after["backups"], after["live"]["29"]["backups"]), (address, before["backups"], before["live"]["29"]["backups"]))
        self.run_as("send", "savings", to, "0.5", "--rpc", "29")
        self.run_as("freeze", "savings", "--rpc", "29", hand=[new_paper])
        # another theft: the new file must not take the name of an old one
        self.run_as("reset", "savings", "--new-daily", "--rpc", "29", hand=[new_paper, paper[2]])
        self.assertEqual(sorted(p.name for p in self.home.glob("*.daily-*")), ["savings.daily-2.json", "savings.daily-3.json"])
        self.run_as("send", "savings", to, "0.5", "--rpc", "29", "--repay")
        self.assertEqual(l.balance(to), COIN * 9 // 2)

    def test_unlisted_chain_with_an_offline_computer(self):
        l = lab(8453)
        paper, address, _ = self.make("--chains", "29", "--guarded")
        l.pay(self.payer(8453), 5 * COIN)
        l.pay(address, 3 * COIN)
        self.run_as("export", "savings", self.file("copy.txt"))
        self.assertIn("READY to receive only if you still have two of the three backup keys", self.run_as("show", "savings", "--rpc", "8453"))
        request = self.file("open.json")
        self.person.guarded = "2"
        self.run_as("open", "savings", "--save", request, "--rpc", "8453")
        for phrase in (paper[0], paper[2]):
            shown = self.run_as("sign", request, hand=[phrase])
            self.assertIn("daily key AND one backup key", shown)
            self.assertIn("the backup keys fit", shown)
        self.assertIn("no backup key has to sign this", self.run_as("sign", request, code=1))          # two are enough, so nobody types a third phrase
        self.run_as("submit", "savings", request, "--rpc", "8453")
        self.assertIn("Security level High", self.run_as("show", "savings", "--rpc", "8453"))
        to = checksum("0x" + "5d" * 20)
        self.run_as("send", "savings", to, "1", "--rpc", "8453", hand=[paper[1]])
        payment = self.file("payment.json")
        self.run_as("send", "savings", to, "1", "--save", payment, "--rpc", "8453")
        self.assertIn(f"Send 1 ETH to {to}", self.run_as("sign", payment, hand=[paper[2]]))
        self.run_as("submit", "savings", payment, "--rpc", "8453")
        self.assertEqual(l.balance(to), 2 * COIN)
        self.assertIn("came first", self.run_as("submit", "savings", payment, "--rpc", "8453", code=1))  # only once, and it says why
        # a login with the backup key on the offline computer
        login = self.file("login.json")
        self.run_as("login", "savings", "hello", "--save", login, "--rpc", "8453")
        self.assertIn("text: hello", self.run_as("sign", login, hand=[paper[0]]))
        shown = self.run_as("submit", "savings", login, "--rpc", "8453").split()[-1]
        self.assertTrue(l.deploy("App").call("check", address, A.message_hash("hello"), to_bytes(shown)))
        self.assertIn("on Base (8453)", self.run_as("submit", "savings", login, "--rpc", "29", code=1))
        fresh, public = self.new_backup()
        self.run_as("reset", "savings", "--replace-backup", "3", "--with-key", public, "--rpc", "8453", hand=[paper[0], paper[1], fresh])
        paper[2] = fresh
        # one phrase signs several requests, for example after a theft on every chain
        files = [self.file(f"many-{n}.json") for n in (1, 2)]
        self.run_as("freeze", "savings", "--save", files[0], "--rpc", "8453")
        self.run_as("reset", "savings", "--guarded", "no", "--save", files[1], "--rpc", "8453")
        self.assertIn("Sign these 2 requests", self.run_as("sign", *files, hand=[paper[1]]))
        self.run_as("sign", files[1], hand=[paper[0]])
        self.run_as("submit", "savings", files[0], "--rpc", "8453")
        self.assertIn("FROZEN", self.run_as("show", "savings", "--rpc", "8453"))
        self.run_as("submit", "savings", files[1], "--rpc", "8453")
        self.assertIn("the daily key alone", self.run_as("show", "savings", "--rpc", "8453"))
        self.run_as("reset", "savings", "--guarded", "yes", "--rpc", "8453", hand=[paper[0], paper[1]])
        # a request changed on the way cannot be used
        changed = self.file("changed.json")
        self.run_as("send", "savings", to, "0.1", "--save", changed, "--rpc", "8453")
        self.run_as("sign", changed, hand=[paper[2]])
        r = json.loads(pathlib.Path(changed).read_text())
        r["calls"][0]["target"] = checksum("0x" + "66" * 20)
        pathlib.Path(changed).write_text(json.dumps(r))
        self.assertIn("not valid", self.run_as("submit", "savings", changed, "--rpc", "8453", code=1))
        for damaged in ({"pq0x": "0.99", "kind": "\x1b[2Jfreeze", "chain": 29}, {**r, "pq0x": "9"}, {k: v for k, v in r.items() if k != "epoch"}, {**r, "terms": {}}):
            pathlib.Path(changed).write_text(json.dumps(damaged))
            self.assertIn("damaged", self.run_as("sign", changed, code=1))

    def test_a_faulty_checker_is_replaced(self):
        l, paper, address = self.funded(29, "--chains", "29")
        code = to_bytes(N.artifact("SLHDSA128sVerifier")["bytecode"])
        at = l.put(code, b"\x21" * 32)                # the same code at another address stands in for a corrected one
        self.assertIn("there is no contract at", self.run_as("reset", "savings", "--checker", "0x" + "cd" * 20, "--rpc", "29", code=1))
        request = self.file("checker.json")
        shown = self.run_as("reset", "savings", "--checker", at, "--save", request, "--rpc", "29")
        digest = "0x" + keccak256(l.chain.code(at)).hex()
        self.assertIn(f"3,619 bytes of code with the keccak256 {digest}", shown)
        self.assertNotIn("WARNING: its code", shown)
        self.assertIn("It still needs backup key 1, backup key 2 and backup key 3.", shown)
        for n in (0, 2, 1):
            shown = self.run_as("sign", request, hand=[paper[n]])
            self.assertIn("DANGER", shown)
            self.assertIn(digest, shown)
        self.run_as("submit", "savings", request, "--rpc", "29")
        self.assertIn(f"Signatures are checked by {at}", self.run_as("show", "savings", "--rpc", "29"))
        to = checksum("0x" + "5f" * 20)
        self.run_as("send", "savings", to, "1", "--rpc", "29")
        self.run_as("reset", "savings", "--checker", "built-in", "--rpc", "29", hand=[paper[1], paper[2], paper[0]])
        self.assertNotIn("Signatures are checked", self.run_as("show", "savings", "--rpc", "29"))
        self.run_as("send", "savings", to, "1", "--rpc", "29")
        self.assertEqual(l.balance(to), 2 * COIN)
        # a contract that keeps something in storage could change its mind
        risky = self.run_as("reset", "savings", "--checker", l.deploy("Token", 0).address, "--save", self.file("risky.json"), "--rpc", "29")
        self.assertIn("WARNING: its code has SLOAD", risky)

    def test_a_theft_on_two_chains(self):
        """One new daily key file serves both chains, if its owner says that it is safe."""
        l, paper, address = self.funded(29, "--chains", "29,8453,10")
        other = lab(8453)
        other.pay(self.payer(8453), 5 * COIN)
        self.run_as("open", "savings", "--rpc", "8453")

        def files():
            return sorted(p.name for p in self.home.glob("*.daily-*"))
        self.assertNotIn("OLDER DAILY KEY", self.run_as("show", "savings", "--rpc", "8453"))
        self.run_as("export", "savings", self.file("before"))
        self.run_as("reset", "savings", "--new-daily", "--rpc", "29", hand=[paper[0], paper[1]])
        self.run_as("restore", "savings", "--from", self.file("before"))                                  # a copy from before the change does not make this computer forget it
        self.assertEqual(files(), ["savings.daily-1.json", "savings.daily-2.json"])
        self.assertIn("AN OLDER DAILY KEY WORKS HERE. You have set a newer one on GenesisL1 (29).", self.run_as("show", "savings", "--rpc", "8453"))
        self.assertIn("THE FIRST DAILY KEY STILL COUNTS HERE. You have set a newer one on GenesisL1 (29).", self.run_as("show", "savings", "--rpc", "10"))
        self.assertNotIn("OLDER DAILY KEY", self.run_as("show", "savings", "--rpc", "29"))
        self.assertIn("savings.daily-2.json was made for another chain", self.run_as("reset", "savings", "--new-daily", "--rpc", "8453", hand=[paper[0], paper[1]]))
        self.assertEqual(files(), ["savings.daily-1.json", "savings.daily-2.json"])
        for chain in (l, other):
            chain.pay(address, COIN)
            self.run_as("send", "savings", checksum("0x" + "5b" * 20), "1", "--rpc", str(chain.id))
        self.assertNotIn("OLDER DAILY KEY", self.run_as("show", "savings", "--rpc", "8453"))
        # the next thief has file 2 as well, so the second chain must not get it again
        self.run_as("reset", "savings", "--new-daily", "--rpc", "8453", hand=[paper[0], paper[1]])
        self.assertEqual(files()[-1], "savings.daily-3.json")
        self.person.answer = ""
        self.run_as("reset", "savings", "--new-daily", "--rpc", "29", code=1)  # the owner does not trust file 3, and does not go on either
        self.assertEqual(files()[-1], "savings.daily-4.json")

    def test_the_paying_account(self):
        rich = C.Chain(request=(node := Node(29)))
        cli.open_chain = lambda a: rich
        payer = self.payer(29)
        C.send(rich, C.Payer(node.rich.to_bytes()), payer, value=COIN)
        left, home = checksum("0x" + "ab" * 20), rich.balance(payer)
        self.run_as("payer", "--empty-to", left)
        self.assertGreater(rich.balance(left), home * 99 // 100)
        self.assertIn("does not even pay", self.run_as("payer", "--empty-to", left, code=1))

    def test_the_gas_accounts_of_the_wallet_page(self):
        """Every daily key has one. Its coins come back without the page too."""
        rich = C.Chain(request=(node := Node(29)))
        cli.open_chain = lambda a: rich
        self.assertIn("no file", self.run_as("payer", "--of", "savings", code=1))
        self.make("--chains", "29")
        box, left = self.home / "savings.daily-1.json", checksum("0x" + "ac" * 20)
        at = C.Payer(keys.gas_secret(keys.unlock(json.loads(box.read_text()), SECRET, "daily key"))).address
        C.send(rich, C.Payer(node.rich.to_bytes()), at, value=COIN)
        self.assertIn(f"{at}\n1 L1 on GenesisL1", self.run_as("payer", "--of", "savings"))
        self.run_as("payer", "--of", "savings", "--empty-to", left)
        self.assertGreater(rich.balance(left), COIN * 99 // 100)
        self.assertFalse((self.home / "payer.json").exists())
        box.unlink()
        self.assertIn("there is no daily key of savings on this computer", self.run_as("payer", "--of", "savings", code=1))

    def test_a_service_fee(self):
        """It is named before anything is signed, and comes on top of what is sent."""
        l, shop, to = lab(56), SHOP, checksum("0x" + "5d" * 20)
        set_fee(l, shop, 25)
        _, _, address = self.funded(56, "--chains", "56")
        self.assertRegex(self.run_as("show", "savings", "--rpc", "56"), rf"Service fee from .+: 0\.25% of what is sent, to {shop}\.")
        l.later(86_405)
        self.assertIn(f"\nService fee: 0.25% of what is sent, to {shop}.\n", self.run_as("show", "savings", "--rpc", "56"))
        self.assertIn("BNB with the service fee, and the account has 5", self.run_as("send", "savings", to, "4.99", "--rpc", "56", code=1))
        self.assertIn("cannot be paid as a price here", self.run_as("send", "savings", to, "2", "--rpc", "56", "--fee-price", code=1))
        self.assertEqual(l.balance(shop), 0)
        self.assertIn(f"Service fee at most 0.25% of the coins and tokens that it sends, on top of them\n", out := self.run_as("send", "savings", to, "2", "--rpc", "56"))
        self.assertIn(f"\nThe service fee goes to {shop}.\n", out)                                 # who gets it is not signed, so it is said
        self.assertEqual((l.balance(to), l.balance(shop)), (2 * COIN, COIN // 200))
        usd = l.deploy("Dollar", 6)                                                    # a price in a token with 6 decimals
        set_fee(l, shop, 25, usd.address, 2 * 10 ** 6)
        l.later(86_405)
        self.assertIn(f"\nService fee: 0.25% of what is sent or 2 USD of token {usd.address} a payment, to {shop}. The price instead of the share: --fee-price\n", self.run_as("show", "savings", "--rpc", "56"))
        self.assertIn("the service fee is 2 USD, and the wallet has 0 USD", self.run_as("send", "savings", to, "1", "--rpc", "56", "--fee-price", code=1))
        usd.send("mint", address, 5 * 10 ** 6)
        self.assertIn(f"Service fee at most 2,000,000 base units of token {usd.address} for the whole payment. That is 2 USD if the token has 6 decimals",
                      self.run_as("send", "savings", to, "1", "--rpc", "56", "--fee-price"))
        self.assertEqual((l.balance(to), l.balance(shop), usd.call("balanceOf", shop), usd.call("balanceOf", address)), (3 * COIN, COIN // 200, 2 * 10 ** 6, 3 * 10 ** 6))

    def test_the_fee_for_data(self):
        """A rollup takes it on top of the gas. The program says afterwards what the whole transaction has cost."""
        l, _, _ = self.funded(10, "--chains", "10")
        self.addCleanup(l.node.more.clear)
        l.node.more.update({"l1Fee": hex(10 ** 15), "operatorFeeScalar": "0x1", "operatorFeeConstant": hex(10 ** 14)})
        self.assertIn("and the fee for data of this network", self.run_as("send", "savings", "0x" + "5e" * 20, "1", "--rpc", "10"))
        r = l.node.eth_getTransactionReceipt("0x" + l.node.sent[-1].hex().removeprefix("0x"))
        gas, data = int(r["gasUsed"], 16), 10 ** 15
        operator = 10 ** 14 + gas * 100
        self.assertIn(f"({gas:,} gas, {C.coins(gas * int(r['effectiveGasPrice'], 16) + data + operator)} ETH with {C.coins(data)} for data and {C.coins(operator)} for the operator)", self.person.text())

    def test_a_changed_wallet_file_is_noticed(self):
        self.make("--chains", "29,1")
        path = self.home / "savings.json"
        data = json.loads(path.read_text())
        for change, why in (({"address": checksum("0x" + "11" * 20)}, "was changed"), ({"chains": {"29": data["chains"]["29"]}}, "was changed"), ({"live": None}, "damaged"), ({"backups": "?"}, "damaged"), ({"pq0x": "0.99"}, f"made for PQ0X 0.99, not for {A.PROTOCOL}")):
            path.write_text(json.dumps({**data, **change}))
            self.assertIn(why, self.run_as("show", "savings", "--rpc", "29", code=1))
        path.write_text("[1, 2]")
        self.assertIn("damaged", self.run_as("show", "savings", "--rpc", "29", code=1))
        self.assertIn("no file", self.run_as("show", "other", "--rpc", "29", code=1))
        self.assertIn("name has", self.run_as("show", "../x", "--rpc", "29", code=1))

    def test_which_chains_to_list(self):
        self.assertIn("write the numbers of the chains", self.run_as("new", "savings", "--chains", "29 8453", code=1))
        self.assertIn("write the numbers of the chains", self.run_as("new", "savings", "--chains", "0", code=1))
        self.person.answer = ""
        self.assertIn("does not know a chain with the number 8543", self.run_as("new", "savings", "--chains", "29,8543", code=1))      # 8453 was meant
        self.assertIn("400 SHA-256 blocks", self.run_as("new", "savings", "--chains", "29,59144", code=1))
        self.assertEqual(list(self.home.iterdir()), [])


class Safety(CommandLine):
    """Words are typed where they are safe, a file is worth no more than it says, nothing is ready before it is, and amounts and costs are exact."""

    def test_the_commands_in_the_documents(self):
        """Every command that a document names exists, with these options."""
        seen = set()
        for file in (ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))):
            text = file.read_text(encoding="utf-8")
            for line in re.findall(r"`pq0x ([a-z][^`]*)`", text) + re.findall(r"^pq0x ([a-z].*)$", text, re.M):
                args = shlex.split(line.split("  ")[0].split(" #")[0])
                if len(args) < 2 and args[0] not in ("payer", "new-backup"):                         # only its name
                    self.assertIn(args[0], cli.parser().format_help(), f"{file.name}: {line}")
                    continue
                long = {"--tx", "--with-key"}
                args = [("0x" + "ab" * (32 if args[i - 1] in long else 20)) if x == "0x..." else "2" if x == "N" else x for i, x in enumerate(args)]
                with contextlib.redirect_stderr(io.StringIO()) as said:
                    try:
                        cli.parser().parse_args(args)
                    except SystemExit:
                        self.fail(f"{file.name}: pq0x {line}: {said.getvalue()}")
                seen.add(args[0])
        self.assertGreaterEqual(seen, {"new", "check", "export", "open", "show", "send", "login", "freeze", "reset", "restore", "sign", "submit", "payer", "new-backup"})

    def test_the_offline_way_never_asks_for_words_online(self):
        l, paper, address = self.funded(29, "--chains", "29")
        request = self.file("r.json")
        shown = self.run_as("reset", "savings", "--replace-backup", "2", "--save", request, "--rpc", "29", code=1)
        self.assertIn("pq0x new-backup", shown)
        self.assertNotIn("Write them down", shown)
        fresh, public = self.new_backup()
        self.run_as("reset", "savings", "--replace-backup", "2", "--with-key", public, "--save", request, "--rpc", "29")
        for phrase, missing in ((paper[0], "2 backup signatures and the new backup key"), (paper[2], "1 backup signature and the new backup key"), (fresh, "the new backup key")):
            shown = self.run_as("submit", "savings", request, "--rpc", "29", code=1)                     # nobody is asked for words: the scripted person would object
            self.assertIn(f"It still needs {missing}. Sign it on the offline computer: pq0x sign", shown)
            self.run_as("sign", request, hand=[phrase])
        self.run_as("submit", "savings", request, "--rpc", "29")
        self.assertEqual(json.loads((self.home / "savings.json").read_text())["live"]["29"]["backups"][1], public)

    def test_words_on_an_online_computer_take_a_decision(self):
        l, paper, address = self.funded(29, "--chains", "29")
        self.person.answer = "no"
        shown = self.run_as("freeze", "savings", "--rpc", "29", code=1)
        self.assertIn("this computer is online", shown)
        self.assertFalse(W.Account(l.chain, cli.Files("savings").load().identity).status()["frozen"])

    def test_the_offline_computer_signs_for_its_own_wallets_only(self):
        l, paper, address = self.funded(29, "--chains", "29")
        request, copy = self.file("r.json"), self.file("copy.txt")
        self.run_as("freeze", "savings", "--save", request, "--rpc", "29")
        good = json.loads(pathlib.Path(request).read_text())
        thief = "0x" + keys.Backup(b"\x66" * 32).public.hex()
        pathlib.Path(request).write_text(json.dumps({**good, "backups": [good["backups"][0], thief, good["backups"][2]]}))
        self.assertIn("DO NOT SIGN THIS", self.run_as("sign", request, code=1))
        pathlib.Path(request).write_text(json.dumps(good))
        self.run_as("export", "savings", copy)
        (self.home / "savings.json").unlink()
        self.assertIn("no wallet file for", self.run_as("sign", request, code=1))
        (self.home / "unrelated.json").write_text("not json")                                            # must not get in the way
        self.run_as("restore", "savings", "--from", copy)
        self.run_as("sign", request, hand=[paper[2]])

    def test_secrets_come_from_a_keyboard_and_go_to_a_screen(self):
        l, paper, address = self.funded(29, "--chains", "29")
        request = self.file("r.json")
        self.run_as("freeze", "savings", "--save", request, "--rpc", "29")
        builtins.input, getpass.getpass = input, getpass.getpass
        env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
        piped = subprocess.run([sys.executable, "-m", "pq0x", "sign", request], input=paper[0] + "\nyes\n", capture_output=True, text=True, env=env, start_new_session=True, timeout=120)
        self.assertEqual(piped.returncode, 1)
        self.assertIn("secrets are typed on a keyboard", piped.stderr)
        self.assertNotIn("signatures", json.loads(pathlib.Path(request).read_text()))
        written = subprocess.run([sys.executable, "-m", "pq0x", "new-backup"], input="", capture_output=True, text=True, env=env, start_new_session=True, timeout=120)
        self.assertEqual((written.returncode, written.stdout), (1, ""))
        self.assertIn("secrets are shown on a screen only", written.stderr)

    def test_words_can_be_typed_one_by_one(self):
        paper, _, _ = self.make("--chains", "29")
        lines = [*paper[0].split()[:3], "abandonn", " ".join(paper[0].split()[3:23]), "", paper[0].split()[23][:4] + " ", *[""]]
        real, asked = self.person.hidden, []

        def hidden(prompt=""):
            self.person.screen.write(prompt)
            asked.append(prompt)
            return lines.pop(0)
        getpass.getpass = hidden
        shown = self.run_as("check", "savings", code=1)
        getpass.getpass = real
        self.assertIn("Word 4 is not in the word list. Go on from there.", shown)
        self.assertIn("That is backup key 1.", shown)
        self.assertEqual(asked[3:5], ["Word 4 of 24: "] * 2)
        self.assertEqual(lines, [])

    def test_a_saved_payment_is_worth_nothing(self):
        """In a guarded account the daily key signs when the file comes back. In any other one there is nothing to save."""
        l, paper, address = self.funded(29, "--chains", "29")
        to, file = checksum("0x" + "71" * 20), self.file("p.json")
        data = "0x" + (keccak256(b"poke()")[:4]).hex()
        for command in (("send", "savings", to, "1.2"), ("call", "savings", to, "0x", "--value", "1"), ("login", "savings", "hello")):
            self.assertIn("no backup key has to sign this, because the account has the security level Standard", self.run_as(*command, "--save", file, "--rpc", "29", code=1))
            self.assertFalse(pathlib.Path(file).exists())
        self.run_as("reset", "savings", "--guarded", "yes", "--rpc", "29", hand=paper[:2])
        app = l.deploy("App")
        for n, command in enumerate((("send", "savings", to, "1.2"), ("call", "savings", app.address, data), ("login", "savings", "hello"))):
            file = self.file(f"p{n}.json")
            if n == 1:
                self.assertIn("would fail", self.run_as(*command, "--save", file, "--rpc", "29", code=1))  # it has no such function
                continue
            shown = self.run_as(*command, "--save", file, "--rpc", "29")
            self.assertIn("Nobody can use it yet. It still needs 1 backup signature and your daily key, which signs when you submit it.", shown)
            self.assertIn("Valid until", shown)
            shown = self.run_as("sign", file, hand=[paper[0]])
            self.assertIn("Nobody can use it yet. It still needs your daily key", shown.split("Signed")[-1])
            self.assertNotIn("daily signature", json.loads(pathlib.Path(file).read_text()))
            self.person.answer = "no"
            self.run_as("submit", "savings", file, "--rpc", "29", code=1)
            self.person.answer = "yes"
        self.assertEqual(l.balance(to), 0)
        self.run_as("submit", "savings", self.file("p0.json"), "--rpc", "29")
        self.assertEqual(l.balance(to), COIN * 12 // 10)

    def test_a_payment_for_somebody_else_to_send(self):
        """This one file is complete, so a person sees everything and says yes before the daily key signs."""
        l, paper, address = self.funded(29, "--chains", "29")
        to, file = checksum("0x" + "73" * 20), self.file("p.json")
        command = ("send", "savings", to, "1.2", "--repay", l.stranger.address, "--save", file, "--rpc", "29")
        self.person.answer = "no"
        shown = self.run_as(*command, code=1)
        for text in (address, "GenesisL1 (29)", f"Send 1.2 L1 to {to}", f"Only {l.stranger.address} can send it. The account repays the gas, at most", "Valid until", "nobody asks you again"):
            self.assertIn(text, shown)
        self.assertNotIn("Passphrase", shown)
        self.assertFalse(pathlib.Path(file).exists())
        self.person.answer = "yes"
        self.assertIn(f"It is complete. Only {l.stranger.address} can use it", self.run_as(*command))
        self.assertIn(f"only {l.stranger.address} can send this request", self.run_as("submit", "savings", file, "--rpc", "29", code=1))
        a, r = W.Account(l.chain, cli.Files("savings").load().identity), json.loads(pathlib.Path(file).read_text())
        self.assertEqual(l.refused(a, r, payer=l.payer), "InvalidTerms")
        a.submit(l.stranger, r)
        self.assertEqual(l.balance(to), COIN * 12 // 10)

    def test_the_check_knows_which_paper_works_where(self):
        l, paper, address = self.funded(29, "--chains", "29,8453")
        second, public = self.new_backup()
        self.run_as("reset", "savings", "--replace-backup", "2", "--with-key", public, "--rpc", "29", hand=[paper[0], paper[2], second])
        shown = self.run_as("check", "savings", hand=[*paper, ""], code=1)                               # the original papers
        self.assertRegex(shown, r"GenesisL1 \(29\): 2 of 3 papers are right\. Not checked: backup key 2\. Compared with the chain: 20\d\d-\d\d-\d\d\.")
        self.assertIn("Chains where the account is not open yet: 3 of 3 papers are right.", shown)
        self.assertNotIn("All phrases are right", shown)
        self.assertIn("That is backup key 2, for chains where the account is not open yet.", shown)
        shown = self.run_as("check", "savings", hand=[second, *paper])
        self.assertIn("That is backup key 2, for GenesisL1 (29).", shown)
        self.assertIn("All phrases are right", shown)
        # after a second change only one of the original papers works there
        third, public = self.new_backup()
        self.run_as("reset", "savings", "--replace-backup", "3", "--with-key", public, "--rpc", "29", hand=[paper[0], second, third])
        shown = self.run_as("check", "savings", hand=[*paper, ""], code=1)
        self.assertIn("GenesisL1 (29): 1 of 3 papers are right. THAT IS NOT ENOUGH, two are needed. Not checked: backup key 2, 3.", shown)
        self.assertIn("If a key was replaced since then from another computer", shown)

    def test_readiness_is_about_the_wallet_and_not_about_the_setting(self):
        """Two creators, two chains. Whoever changes the setting cannot make a blocked wallet look ready."""
        other = C.Payer(b"\x31" * 32)
        chains = {}
        for chain, creator in ((29, CREATOR), (8453, other)):
            node = Node(chain)
            chains[str(chain)] = c = C.Chain(request=node)
            rich = C.Payer(node.rich.to_bytes())
            for who in (CREATOR, other):
                C.send(c, rich, who.address, value=COIN)
            N.Installation(creator.address).install(c, creator)
        C.send(chains["8453"], CREATOR, other.address, value=1)                                          # so CREATOR's PQ0X can never come there
        cli.open_chain = lambda a: chains[a.rpc]
        self.make("--chains", "29,8453")
        self.run_as("export", "savings", self.file("copy.txt"))
        for setting in (CREATOR.address, other.address):
            saved = os.environ["PQ0X_CREATOR"]
            os.environ["PQ0X_CREATOR"] = setting
            self.addCleanup(os.environ.__setitem__, "PQ0X_CREATOR", saved)
            self.assertIn("READY to receive. PQ0X is installed and passed its five tests.", self.run_as("show", "savings", "--rpc", "29"))
            shown = self.run_as("show", "savings", "--rpc", "8453", code=1)
            self.assertIn(f"DO NOT SEND ANYTHING HERE. The PQ0X of {CREATOR.address} is not installed on this chain.", shown)
            self.assertIn("so this PQ0X can never be installed here", shown)
            self.assertNotIn("READY", shown)
            self.assertIn("not installed on this chain", self.run_as("open", "savings", "--rpc", "8453", code=1))

    def test_an_installation_that_fails_a_test_is_not_ready(self):
        l = lab(29)
        self.make("--chains", "29")
        real = l.chain

        def broken(method, params):
            says_yes = method == "eth_call" and checksum(params[0].get("to", A.ZERO)) == HOME.checker
            return {"result": "0x" + "00" * 31 + "01"} if says_yes else l.node(method, params)
        cli.open_chain = lambda a: C.Chain(request=broken)
        shown = self.run_as("show", "savings", code=1)
        self.assertIn("DO NOT SEND ANYTHING HERE. PQ0X is installed here and does not do what it should. Failed: It refuses the same signature with one bit changed", shown)
        cli.open_chain = lambda a: C.Chain(request=lambda m, p: {"result": "0xe708"} if m == "eth_chainId" else l.node(m, p))
        self.assertIn("DO NOT SEND ANYTHING HERE. Linea allows 400", self.run_as("show", "savings", code=1))
        cli.open_chain = lambda a: real
        self.assertIn("NOT YET. PQ0X is installed here and passed its five tests", self.run_as("show", "savings", code=1))

    def test_open_does_what_it_was_told_or_nothing(self):
        l = lab(29)
        paper, address, _ = self.make("--chains", "29")
        l.pay(self.payer(29), 5 * COIN)
        sent, file = len(l.node.sent), self.file("o.json")
        self.assertIn("Leave out --save", self.run_as("open", "savings", "--save", file, "--rpc", "29", code=1))
        self.assertIn("Leave out --save", self.run_as("open", "savings", "--guarded", "--save", file, "--rpc", "29", code=1))
        shown = self.run_as("open", "savings", "--guarded", "--rpc", "29", code=1)
        self.assertIn("payments take the daily key alone", shown)
        self.assertIn("pq0x reset savings --guarded yes", shown)
        self.assertEqual((len(l.node.sent), pathlib.Path(file).exists()), (sent, False))
        shown = self.run_as("open", "savings", "--rpc", "29")
        self.assertLess(shown.index("payments take the daily key alone."), shown.index("Send this?"))

    def test_copies_of_the_wallet_file(self):
        l, paper, address = self.funded(29, "--chains", "29,8453")
        copy, second = self.file("copy.txt"), self.file("second.txt")
        shown = self.run_as("export", "savings", copy)
        for text in ("is a good copy", address, HOME.creator, "GenesisL1 (29), Base (8453)"):
            self.assertIn(text, shown)
        self.assertIn("already exists", self.run_as("export", "savings", copy, code=1))
        fresh, public = self.new_backup()
        self.run_as("reset", "savings", "--replace-backup", "1", "--with-key", public, "--rpc", "29", hand=[paper[1], paper[2], fresh])
        self.run_as("export", "savings", second)
        new = json.loads((self.home / "savings.json").read_text())
        # an older copy, or one that names other keys, is not taken over silently
        for file in (copy, second):
            (self.home / "savings.json").write_text(json.dumps(new if file == copy else json.loads(pathlib.Path(copy).read_text())))
            self.person.answer = "no"
            shown = self.run_as("restore", "savings", "--from", file, code=1)
            self.assertIn("GenesisL1 (29), backup key 1\n", shown)
            self.assertIn(public, shown)
            self.person.answer = "yes"
        (self.home / "savings.json").unlink()
        self.run_as("restore", "savings", "--from", second)
        self.assertEqual(json.loads((self.home / "savings.json").read_text()), new)
        self.assertIn("belongs to another address", self.other_wallet(copy))
        pathlib.Path(copy).write_text(json.dumps({**new, "creator": checksum("0x" + "12" * 20)}))
        self.assertIn("was changed", self.run_as("restore", "savings", "--from", copy, code=1))
        for broken in ("{", json.dumps({**new, "address": self.payer(29)}), json.dumps({**new, "live": 5})):                # a damaged file gets out of the way and is kept
            (self.home / "savings.json").write_text(broken)
            self.assertIn("It has the name savings.json.damaged now", self.run_as("restore", "savings", "--from", second))
            self.assertEqual((self.home / "savings.json.damaged").read_text(), broken)
            self.assertEqual(json.loads((self.home / "savings.json").read_text()), new)
        # a damaged file comes back from the opening transaction
        (self.home / "savings.json").write_text(json.dumps({**new, "backups": new["backups"][::-1], "live": "?"}))
        self.run_as("restore", "savings", "--tx", self.opened, "--rpc", "29")
        self.assertEqual(json.loads((self.home / "savings.json").read_text())["live"]["29"], {k: v for k, v in {**new["live"]["29"], "file": 1}.items() if k != "daily"})
        # out of date, and brought up to date from the chain
        (self.home / "savings.json").write_text(json.dumps({**new, "live": {}}))
        self.assertIn("were changed elsewhere", self.run_as("show", "savings", "--rpc", "29"))
        self.run_as("restore", "savings", "--rpc", "29")
        self.assertEqual(json.loads((self.home / "savings.json").read_text())["live"]["29"]["backups"][0], public)

    def test_a_backup_file_of_the_wallet_page(self):
        """It is the wallet file with the encrypted daily keys inside, and its name can have any letters."""
        l, paper, address = self.funded(29, "--chains", "29")
        copy, first, second = self.file("copy.txt"), self.home / "savings.daily-1.json", self.home / "savings.daily-2.json"
        data, box = json.loads((self.home / "savings.json").read_text()), json.loads(first.read_text())

        def backup_file(daily):
            pathlib.Path(copy).write_text(json.dumps({**data, "name": "\u0421\u0435\u0439\u0444 1", "daily keys": daily}, ensure_ascii=False), encoding="utf-8")
        first.unlink()
        (self.home / "savings.json").unlink()
        backup_file({"1": box})
        for _ in range(2):                                                                               # the second time changes nothing
            self.run_as("restore", "savings", "--from", copy)
            self.assertEqual((json.loads(first.read_text()), second.exists()), (box, False))
        self.assertEqual({k: v for k, v in json.loads((self.home / "savings.json").read_text()).items() if k != "kept"}, data)
        self.run_as("send", "savings", self.payer(29), "1", "--rpc", "29")
        other = keys.lock(b"\x05" * 32, SECRET, "daily key", n=1 << 14)
        backup_file({"1": other})                                                                         # another key with the same number
        self.assertIn("savings.daily-2.json", self.run_as("restore", "savings", "--from", copy))
        self.assertEqual((json.loads(first.read_text()), json.loads(second.read_text())), (box, other))
        for wrong in ([box], {"x": box}, {"1": {**box, "kind": "paying account"}}, {"1": None}):
            backup_file(wrong)
            self.assertIn("is damaged", self.run_as("restore", "savings", "--from", copy, code=1))

    def other_wallet(self, copy):
        self.person.written = []
        self.run_as("new", "other", "--chains", "29", "--guarded", "no")
        return self.run_as("restore", "other", "--from", copy, code=1)

    def test_a_new_computer_needs_the_transaction_only(self):
        """The creator and the list of chains are in the transaction, so a fresh copy of PQ0X does not have to know them."""
        l, paper, address = self.funded(29, "--chains", "29,8453")
        for p in self.home.iterdir():
            p.unlink()
        setting, saved = cli.SETTING, os.environ.pop("PQ0X_CREATOR")
        self.addCleanup(os.environ.__setitem__, "PQ0X_CREATOR", saved)
        N.SETTING = cli.SETTING = self.home / "creator.json"
        self.addCleanup(lambda: (setattr(N, "SETTING", setting), setattr(cli, "SETTING", setting)))
        shown = self.run_as("restore", "savings", "--tx", self.opened, "--rpc", "29")
        for text in (address, f"Creator {HOME.creator}", "GenesisL1 (29), Base (8453)", "No daily key is on this computer", "pq0x reset savings --new-daily"):
            self.assertIn(text, shown)
        l.pay(self.payer(29), 5 * COIN)
        self.assertIn("daily key is not on this computer", self.run_as("send", "savings", checksum("0x" + "5a" * 20), "1", "--rpc", "29", code=1))
        self.run_as("reset", "savings", "--new-daily", "--rpc", "29", hand=paper[1:])
        self.run_as("send", "savings", checksum("0x" + "5a" * 20), "1", "--rpc", "29")

    def test_a_freeze_file_holds_a_freeze(self):
        l, paper, address = self.funded(29, "--chains", "29")
        to, file = checksum("0x" + "72" * 20), self.file("p.json")
        self.run_as("send", "savings", to, "1", "--repay", self.payer(29), "--save", file, "--rpc", "29")
        self.assertIn("is not a freeze, so it was not used", self.run_as("freeze", "savings", "--file", file, "--rpc", "29", code=1))
        self.assertEqual(l.balance(to), 0)
        for both in (("--file", file, "--save", file), ("--save-ready", file, "--save", file), ("--file", file, "--save-ready", file)):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                cli.main(["freeze", "savings", *both])
        # what the contract would refuse is refused before anybody is asked for anything
        ready = self.file("f.json")
        self.run_as("freeze", "savings", "--save-ready", ready, "--rpc", "29")
        self.run_as("sign", ready, hand=[paper[0]])
        good = json.loads(pathlib.Path(ready).read_text())
        for change, why in (({"deadline": 1}, "has expired"), ({"backupNonce": 3}, "came first"), ({"chain": 1}, "on Ethereum (1)"), ({"account": to}, f"is for {to}")):
            pathlib.Path(ready).write_text(json.dumps({**good, **change}))
            shown = self.run_as("freeze", "savings", "--file", ready, "--rpc", "29", code=1)
            self.assertIn(why, shown)
            self.assertNotIn("Passphrase", shown)

    def test_amounts_are_exact(self):
        for text, decimals, n in (("10000000000.000000000000000001", 18, 10 ** 28 + 1), ("1.50", 18, 15 * 10 ** 17), ("7", 0, 7), ("0007.0", 0, 7), ("0.000001", 6, 1), (str(2 ** 256 - 1), 0, 2 ** 256 - 1)):
            self.assertEqual(cli.units(text, decimals), n)
            self.assertEqual(A.amount(n, decimals).replace(",", ""), text.rstrip("0").rstrip(".").lstrip("0").rjust(1, "0") if "." in text and not text.startswith("0.") else text)
        for whole in (0, 1, 999_999_999_999, 10 ** 40 + 7):
            for part in ("1", "000000000000000001", "123456789012345678", "999999999999999999", "10"):
                n = cli.units(f"{whole}.{part}", 18)
                self.assertEqual(n, whole * 10 ** 18 + int(part.ljust(18, "0")))
                self.assertEqual(cli.units(A.amount(n).replace(",", ""), 18), n)                         # what the review shows is what is encoded
        for text, decimals in (("1.0000000000000000001", 18), ("1.5", 0), ("0", 18), ("0.0", 18), ("-1", 18), ("+1", 18), ("1e3", 18), ("1_000", 18), ("1,000", 18), (" 1", 18), ("1.", 18), (".5", 18), ("\u0661", 18), ("", 18),
                               ("inf", 18), (str(2 ** 256), 0), ("9" * 70, 18), ("1", 10 ** 9)):
            with self.assertRaises(W.WalletError):
                cli.units(text, decimals)

    def test_nobody_pays_more_than_was_agreed(self):
        l, paper, address = self.funded(29, "--chains", "29")
        to = checksum("0x" + "74" * 20)
        block = {"times": 1}

        def dearer(method, params):
            answer = l.node(method, params)
            if method == "eth_getBlockByNumber":
                answer["result"]["baseFeePerGas"] = hex(10 ** 9 * block["times"])
            return answer
        cli.open_chain = lambda a: C.Chain(request=dearer)
        agree = self.person.typed

        def typed(prompt=""):
            if "Send this?" in prompt:
                block["times"] = 40                                                                      # between the yes and the sending
            answer = agree(prompt)
            return "no" if "more than before" in prompt else answer
        builtins.input = typed
        shown = self.run_as("send", "savings", to, "1", "--rpc", "29", code=1)
        before, after = (float(x) for x in re.findall(r"Gas: about ([\d.]+)", shown))
        self.assertGreater(after, before)
        self.assertIn("stopped. Nothing was saved or sent", shown)
        self.assertEqual(l.balance(to), 0)
        # and nothing is sent either if it goes up in the last moment, when nobody can be asked
        a, d = l.account()
        r = a.spend_request(d, [W.call(to, COIN)])
        with self.assertRaisesRegex(W.WalletError, "went up after you had agreed, so nothing was sent"):
            a.submit(l.payer, r, most=10 ** 12)
        self.assertEqual(l.balance(to), 0)
        builtins.input, block["times"] = agree, 1
        shown = self.run_as("send", "savings", to, "1", "--rpc", "29")
        most, paid = (float(re.search(p, shown).group(1)) for p in (r"at most ([\d.]+)", r"gas, ([\d.]+) L1\)"))
        self.assertLess(paid, most)


class Papers(CommandLine):
    """What the papers can do and what they cannot, and what the program says about it. The same for the page is in test_wallet.py."""

    def test_papers_are_not_enough_before_the_first_opening(self):
        l = lab(29)
        _, address, out = self.make("--chains", "29,8453")
        self.assertIn("UNTIL THE ACCOUNT WAS OPENED ONCE, THE PAPERS ALONE CANNOT BRING IT BACK.", out)
        shown = self.run_as("show", "savings", "--rpc", "29", code=1)
        self.assertIn("Until it is, the papers alone cannot bring it back.", shown)
        self.assertNotIn("READY", shown)
        self.assertIn("The daily keys are in files of their own, copy them too: savings.daily-1.json.", self.run_as("export", "savings", self.file("copy.txt")))
        self.assertNotIn("kept", json.loads(pathlib.Path(self.file("copy.txt")).read_text()))
        self.assertIn("Until it is open on some chain, the papers alone cannot bring it back. Keep the copy of savings.json.", self.run_as("show", "savings", "--rpc", "29"))
        l.pay(self.payer(29), 5 * COIN)
        self.assertIn('two of your papers and the address bring the wallet back. Write "open on GenesisL1 (29)" on all three.', self.run_as("open", "savings", "--rpc", "29"))
        (self.home / "savings.json").write_text(json.dumps({k: v for k, v in json.loads((self.home / "savings.json").read_text()).items() if k != "kept"}))
        self.assertIn("READY. The account is open", self.run_as("show", "savings", "--rpc", "29"))
        lab(8453)
        self.assertNotIn("papers", self.run_as("show", "savings", "--rpc", "8453"))                     # one network is enough

    def test_an_old_daily_key_is_named(self):
        _, paper, _ = self.funded(29, "--chains", "29,8453")
        old = {p.name: p.read_text() for p in self.home.glob("savings*")}
        self.assertIn("Make a new copy of savings.json and of savings.daily-2.json.", self.run_as("reset", "savings", "--new-daily", "--rpc", "29", hand=paper[:2]))
        self.assertNotIn("MISSING", self.run_as("show", "savings", "--rpc", "29"))
        for p in self.home.glob("savings*"):
            p.unlink()
        for name, text in old.items():
            (self.home / name).write_text(text)
        shown = self.run_as("show", "savings", "--rpc", "29")
        self.assertIn("READY. The account is open.", shown)                                              # two facts
        self.assertIn("THE CURRENT DAILY KEY IS MISSING. Another one was set here than the one in savings.daily-1.json.", shown)
        (self.home / "savings.daily-1.json").unlink()
        self.assertIn("THE CURRENT DAILY KEY IS MISSING. None is on this computer.", self.run_as("show", "savings", "--rpc", "29"))

    def test_no_price_for_something_free(self):
        """The service fee takes no share of an NFT, so nobody pays the price for it either."""
        l, _, address = self.funded(29, "--chains", "29")
        art, to = l.deploy("Art"), checksum("0x" + "5e" * 20)
        art.send("mint", address, 9)
        self.assertIn("so no price is paid either", self.run_as("send", "savings", to, "9", "--nft", art.address, "--fee-price", "--rpc", "29"))
        self.assertEqual(checksum(art.call("ownerOf", 9)), to)

    def test_a_file_for_somebody_else_with_the_high_level(self):
        """It takes two signatures, the second one from the offline computer. So it has time, and it says when it is complete."""
        l, paper, address = self.funded(29, "--chains", "29", "--guarded")
        to, sender, file = checksum("0x" + "5d" * 20), l.stranger.address, self.file("pay.json")
        shown = self.run_as("send", "savings", to, "1", "--repay", sender, "--save", file, "--rpc", "29")
        self.assertIn(f"With the signed file {sender} can make this payment, and nobody asks you again.", shown)
        self.assertIn(f"It still needs 1 backup signature. With that it is complete: only {sender} can use it, and nobody asks you again.", shown)
        r = json.loads(pathlib.Path(file).read_text())
        self.assertAlmostEqual(r["deadline"] - l.chain.now(), 86_400, delta=60)
        self.assertIn(f"It is complete. Only {sender} can use it", self.run_as("sign", file, hand=[paper[1]]))
        before = l.balance(to)
        W.Account(l.chain, cli.identity_in(json.loads((self.home / "savings.json").read_text()), "")).submit(l.stranger, json.loads(pathlib.Path(file).read_text()))
        self.assertEqual(l.balance(to) - before, COIN)


class Places(CommandLine):
    def test_a_chain_without_pq0x(self):
        """Coins sent to an address on such a chain are stuck, so the program says it wherever an address is shown."""
        node = Node(29)
        empty = C.Chain(request=node)
        _, address, out = self.make("--chains", "29")
        self.assertIn("Nobody can move coins that arrive anywhere else", out)
        self.assertIn("It has to say READY", out)
        cli.open_chain = lambda a: empty
        only, anyone = f"Only its creator {HOME.creator} can bring it here", "Any account can install it here"
        show = self.run_as("show", "savings", code=1)
        self.assertIn("DO NOT SEND ANYTHING HERE", show)
        self.assertIn(only, show)
        self.assertIn(only, self.run_as("open", "savings", code=1))
        rich = C.Payer(node.rich.to_bytes())
        C.send(empty, rich, CREATOR.address, value=COIN)
        HOME.create_deployer(empty, CREATOR)
        for out in (self.run_as("show", "savings", code=1), self.run_as("open", "savings", code=1)):
            self.assertIn(anyone, out)
        HOME.install(empty, rich)
        self.run_as("export", "savings", self.file("copy.txt"))
        self.assertIn("READY to receive", self.run_as("show", "savings"))

    def test_other_code_at_the_address(self):
        """It must not pass for an open account."""
        l = lab(29)
        _, address, _ = self.make("--chains", "29")

        def other(method, params):
            return {"result": "0x6001"} if method == "eth_getCode" and checksum(params[0]) == address else l.node(method, params)
        cli.open_chain = lambda a: C.Chain(request=other)
        self.assertIn(f"there is other code at {address}", self.run_as("show", "savings", code=1))
        for name in HOME.address:
            address = HOME.address[name]
            self.assertIn(f"DO NOT SEND ANYTHING HERE. There is other code where PQ0X should be: {address}.", self.run_as("show", "savings", code=1))

    def test_every_wallet_keeps_its_installation(self):
        """The setting decides for new wallets only."""
        other = C.Payer(b"\x31" * 32).address
        _, first, _ = self.make("--chains", "29")
        saved, setting = os.environ.pop("PQ0X_CREATOR"), cli.SETTING
        self.addCleanup(lambda: os.environ.__setitem__("PQ0X_CREATOR", saved))
        N.SETTING = cli.SETTING = self.home / "creator.json"
        self.addCleanup(lambda: (setattr(N, "SETTING", setting), setattr(cli, "SETTING", setting)))
        self.assertIn("does not know yet", self.run_as("creator", code=1))
        self.assertIn("does not know yet", self.run_as("new", "second", code=1))
        self.assertIn("typing mistake", self.run_as("creator", other[:-1] + ("A" if other[-1] != "A" else "B"), code=1))
        self.assertIn(N.Installation(other).kernel, self.run_as("creator", other))
        self.assertIn(other, self.run_as("creator"))
        self.assertIn(first, self.run_as("show", "savings", "--rpc", "29", code=1))
        data = json.loads((self.home / "savings.json").read_text())
        self.assertEqual(data["creator"], HOME.creator)
        (self.home / "savings.json").write_text(json.dumps({**data, "creator": other}))
        self.assertIn("was changed", self.run_as("show", "savings", "--rpc", "29", code=1))

    def test_a_network_by_name(self):
        cli.open_chain = self.real_open_chain
        rows = N.networks()
        self.addCleanup(setattr, C.Chain, "id", C.Chain.id)
        C.Chain.id = lambda c: 8453
        for name in ("base", "Base", "8453"):
            self.assertEqual(cli.open_chain(type("a", (), {"rpc": name})).url, rows[8453]["node"])
        self.assertEqual(cli.open_chain(type("a", (), {"rpc": "http://127.0.0.1:1"})).url, "http://127.0.0.1:1")
        with self.assertRaisesRegex(W.WalletError, "is a node of Base"):
            cli.open_chain(type("a", (), {"rpc": "ethereum"}))

    real_open_chain = staticmethod(cli.open_chain)


if __name__ == "__main__":
    unittest.main()
