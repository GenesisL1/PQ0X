# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What docs/guide/recovery.md and the guide of the wallet page tell somebody to do after a loss or a theft, step by step, mostly on devices that have never seen the wallet. Needs the same browser as test_page.py."""
import json
import re
import unittest

from lab import COIN, ROOT, Lab, W, checksum, hx, keys, lab
from test_page import TO, setUpModule, tearDownModule  # noqa: F401, the browser of that module
from test_wallet import OTHER, Given, Owner, call, words

SEPOLIA = 11155111
PLACE = {29: "GenesisL1", 8453: "Base", 10: "OP Mainnet", SEPOLIA: "Sepolia"}


class Recovery(Owner):
    """The person in these tests has papers, perhaps a file, and what the page says. No browser wallet, so the wallet has to get along alone."""

    def looks(self, d, net):
        """Open the page again and look at a network."""
        d.page.reload()
        self.at(d, net)

    def at(self, d, net, view="wallet"):
        d.js("id => switchTo(id)", net)
        d.page.locator(f"nav [data-view={view}]").click()
        d.page.wait_for_function("() => facts().time")
        d.still()

    def from_paper(self, d, address, net=29):
        """Restore, From the network, with the address on a sheet and a network that stands next to it."""
        d.page.locator("#restore").click()
        d.accept()
        d.choose("From the network")
        d.sheet.get_by_label("A network where the wallet is active", exact=True).select_option(str(net))
        d.fill("Address", address)
        d.press("Look up")
        self.assertIn("Not on this device", d.wait("is back"))
        d.finish()

    def from_file(self, d, *files):
        d.page.locator("#restore").click()
        if not d.js("Boolean(store.data.accepted)"):
            d.accept()
        d.choose("Backup file")
        d.give("Backup file", *files)
        d.press("Restore")
        shown = d.wait("is back")
        d.finish()
        return shown

    def signs(self, d, *phrases):
        """Words from paper, typed on this device."""
        d.wait("Needs ")
        d.press("Type the words here", "Type them here all the same")
        for p in phrases:
            d.type_words(p)
            d.press("Sign")

    def does(self, d, l, word, done):
        """Say yes. The gas account may have to be filled first."""
        self.get_to_the_review(d, l)
        d.press(word)
        return d.wait(done)

    def new_daily_key(self, d, l, net, *phrases, again=None):
        """Keys, New daily key. Gives the new backup file. With `again` it is a key that this device has already."""
        self.at(d, net, "keys")
        d.page.locator("[data-row=daily]").click()
        if again:
            d.choose(f"Use daily key {again}")
        else:
            d.passphrase()
        self.signs(d, *phrases)
        self.assertIn("Save a new backup file.", self.does(d, l, "Set these keys", f"on {PLACE[net]}"))
        return d.saves(lambda: d.press("Download backup"))

    def pays(self, d, l, much="0.25", to=TO):
        d.page.locator("nav [data-view=wallet]").click()
        before = l.balance(to)
        self.form(d, much, to, options=None)
        d.page.locator("#review").click()
        self.get_to_the_review(d, l)
        d.send()
        self.assertEqual(l.balance(to) - before, round(float(much) * COIN))

    def daily_there(self, l, given):
        return hx(W.Account(l.chain, given.identity).status()["daily"])

    def test_the_names_in_the_guides(self):
        """Whatever the document and the guide of the page tell somebody to press has this name in the page."""
        page = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "page" / "wallet").glob("*.js")}
        guide = page["more.js"][page["more.js"].index("const GUIDE = ["):page["more.js"].index("function guideView()")]
        labels = set(re.findall(r'(?:label: |button\(|textLink\(|title: |\[|word: |sheetFlow\(|(?:round|to)\("[a-z]+", )"([^"]+)"', "".join(page.values()).replace(guide, "")))
        labels |= {x for two in re.findall(r'\? "([A-Z][^"]+)" : "([A-Z][^"]+)"', "".join(page.values()).replace(guide, "")) for x in two}       # a button with two names
        labels |= set(re.findall(r'\["[a-z]+", "([A-Z][^"]+)", ', "".join(page.values()).replace(guide, "")))                                          # one of several choices
        labels |= {re.sub(r"\{\{.*?\}\}", "", x).strip() for x in re.findall(r">([^<>]+)<", (ROOT / "page" / "wallet" / "template.html").read_text(encoding="utf-8"))}
        named = set()
        for text in (guide, (ROOT / "docs" / "guide" / "recovery.md").read_text(encoding="utf-8")):
            names = re.findall(r"(?:Keys|More|Restore|Offline signing|then|choose|Choose|press|Press|under) (?:Keys, |More, |\*\*)?([A-Z][a-z]*(?: [a-z]+)*)", text)
            names += re.findall(r"(?=\b(?:Keys|More|Offline signing), ([A-Z][a-z]+(?: [a-z]+)*))", text) + re.findall(r"Look at all|Old key|Max\b", text)
            for n in names:
                fits = [x for x in labels if n == x or n.startswith(x + " ")]
                self.assertTrue(fits, f"nothing in the page is called {n!r}")
                named.add(max(fits, key=len))
        self.assertGreaterEqual(named, {"Activate", "Backup file", "Check the phrases", "For your papers", "Freeze", "From the network", "I have forgotten it", "Look at all", "Max", "New backup key", "New daily key", "Offline signing", "Old key",
                                        "Permissions", "Prepare a freeze", "Replace a backup key", "Run locally"})

    # ------------------------------------------------------------------------------ before it happens

    def test_the_rehearsal(self):
        """A wallet from its first day. Two sheets with the address bring it back on a clean device, and then the first device takes the new file."""
        l = lab()
        first = self.device({29: l.node})
        paper = first.create()
        self.at(first, 29, "keys")
        first.page.locator("[data-row=papers]").click()
        first.wait("Not active on any network yet.")
        first.press("Close")
        first.page.locator("nav [data-view=wallet]").click()
        l.pay(first.address, 5 * COIN)
        first.activate(l)
        self.at(first, 29, "keys")
        first.page.locator("[data-row=papers]").click()
        sheet = first.wait("Write the address and one of these networks on every paper.")
        address, = {checksum(a) for a in re.findall(r"0x[0-9a-fA-F]{40}", re.sub(r"\s", "", sheet.split("Active on")[0]))}
        self.assertEqual(address, first.address)
        self.assertIn("Active on\nGenesisL1", re.sub(r"\n+", "\n", sheet))
        first.press("Close")
        first.page.locator("[data-row=check]").click()
        for p in paper:
            first.type_words(p)
            first.press("Check")
        first.wait("All phrases are right")
        first.finish()

        clean = self.device({29: l.node})
        self.from_paper(clean, address)
        file = self.new_daily_key(clean, l, 29, paper[0], paper[2])
        self.pays(clean, l)

        self.looks(first, 29)
        self.assertIn("The current daily key is missing", first.prompt())
        first.page.locator("#missing").click()
        first.choose("Restore a newer backup file")
        first.choose("Backup file")
        first.give("Backup file", file)
        first.press("Restore")
        self.assertNotIn("missing", first.wait("is back"))
        first.finish()
        self.pays(first, l)

    def test_the_rehearsal_on_a_test_network(self):
        """Papers bring the wallet back there too. But such a network may end, so the page does not count on it."""
        l, given = lab(SEPOLIA), Given(57, (SEPOLIA,))
        given.on(l)
        d = self.start(given, {SEPOLIA: l.node}, SEPOLIA)
        self.at(d, SEPOLIA, "keys")
        d.page.locator("[data-row=papers]").click()
        self.assertIn("That is enough for a trial", d.wait("Only active on Sepolia (test network)."))
        d.press("Close")
        clean = self.device({SEPOLIA: l.node})
        self.from_paper(clean, given.address, SEPOLIA)
        self.new_daily_key(clean, l, SEPOLIA, words(1), words(3))
        self.pays(clean, l)

    # ------------------------------------------------------------------------------ after it happened

    def test_the_device_is_gone(self):
        """With the backup file and its passphrase everything is back at once, the gas account too."""
        l, given = lab(), Given(50)
        given.on(l)
        d = self.start(given, {29: l.node})
        d.standing("Active")
        before = l.balance(given.gas)
        self.pays(d, l)
        self.assertGreater(l.balance(given.gas), before * 99 // 100)

    def test_somebody_has_the_device_and_the_passphrase(self):
        """Two networks in use and a third one that the address lists. The thief has the file and its passphrase. The owner has two sheets and a new device, and nobody else pays the gas."""
        given, chains = Given(51, (29, 8453, 10)), {29: lab(), 8453: lab(8453), 10: Lab(10)}
        nodes = {c: l.node for c, l in chains.items()}
        for c in (29, 8453):
            given.on(chains[c])
        thief, token = self.start(given, nodes), chains[29].deploy("Dollar", 6)
        self.pays(thief, chains[29], to=OTHER)
        token.send("mint", given.address, 5 * 10 ** 6)
        allow = W.call(token.address, 0, call("approve(address,uint256)", OTHER, 5 * 10 ** 6))  # all of it, which is the most that PQ0X allows
        a = W.Account(chains[29].chain, given.identity)
        a.submit(chains[29].payer, a.spend_request(keys.Daily(given.seed, 29), [allow]))      # and he lets an address of his take a token, for later

        mine = self.device(nodes)
        self.from_paper(mine, given.address)
        for c in (29, 8453):                                                                  # one sheet stops him on every network
            self.at(mine, c, "keys")
            mine.page.locator("[data-row=freeze]").click()
            mine.choose("Freeze now")
            self.signs(mine, words(2))
            if c == 29:                                                                       # the gas has to come from somewhere, and this device has no key yet
                mine.choose("Make a new daily key")
                mine.passphrase()
            self.does(mine, chains[c], "Freeze", f"Frozen on {PLACE[c]}")
            mine.finish()
        self.assertEqual(len(mine.js("Object.keys(me().data['daily keys'])")), 1)
        for c in (29, 8453):
            self.looks(thief, c)
            thief.standing("Frozen")

        self.new_daily_key(mine, chains[29], 29, words(2), words(3), again=2)
        mine.page.reload()
        mine.page.locator("nav [data-view=networks]").click()                                 # wherever the old key still works, the page says so from now on, before it has asked any network
        tags = {n: mine.page.locator("#content li", has_text=n).first.locator(".tag").inner_text() for n in (PLACE[8453], PLACE[10])}
        self.assertEqual(tags, {PLACE[8453]: "Old key", PLACE[10]: "Old key"})
        self.unlocked(mine)
        self.at(mine, 10)
        mine.standing("Old key")
        mine.press("Receive", where=mine.page.locator(".acts"))
        self.assertIn("You have set a new daily key on GenesisL1. Here the wallet would still start with the first one.", mine.wait("The old daily key works here."))
        mine.finish("Close")
        file = self.new_daily_key(mine, chains[8453], 8453, words(2), words(3), again=2)
        for c in (29, 8453):
            self.at(mine, c)
            mine.standing("Active")
            self.pays(mine, chains[c])
            self.looks(thief, c)
            thief.standing("Active")
            self.assertIn("The current daily key is missing", thief.prompt())

        self.at(mine, 29)                                                                     # the list of activity names the address, and the token forgets it
        mine.page.locator("[data-tab=activity]").click()
        mine.press("Load from the network", where=mine.page.locator(".tabs"))
        row = mine.page.locator(".log details", has_text="Permission")
        row.locator("summary").click()
        self.assertIn(OTHER, re.sub(r"\s", "", row.inner_text()))
        self.list_assets(mine, 29, given.address, {"kind": "erc20", "address": token.address, "name": "US Dollar", "symbol": "USD", "decimals": 6})
        mine.page.locator("[data-tab=assets]").click()
        mine.page.locator(".rows button", has_text="USD").click()
        mine.choose("Permissions")
        mine.fill("Spender", OTHER)
        mine.press("Look up")
        self.assertIn("5 USD", mine.wait("May take now"))
        mine.press("Allow nothing")
        self.get_to_the_review(mine, chains[29])
        mine.send()
        self.assertEqual(token.call("allowance", given.address, OTHER), 0)

        clean = self.device(nodes)                                                            # another device that gets the new file knows it as well
        self.from_file(clean, file)
        self.at(clean, 10)
        clean.standing("Old key")
        self.assertIn("Then set your new daily key here too.", clean.prompt())
        clean.page.locator("#open").click()
        self.does(clean, chains[10], "Activate", "Active on OP Mainnet")
        clean.finish()
        self.assertEqual(self.daily_there(chains[10], given), hx(given.identity.chains[10][0]))
        self.assertIn("The old daily key works here\nYou have set a new one on GenesisL1 and Base.", clean.prompt())
        self.new_daily_key(clean, chains[10], 10, words(1), words(2), again=2)
        chains[10].pay(given.address, COIN)
        self.at(clean, 10)
        clean.standing("Active")
        self.pays(clean, chains[10])

    def test_where_the_old_daily_key_still_works(self):
        """The same device after a new key on one network. On the other one the page names the old key until it is replaced, or until its owner says that it may stay."""
        given, one, two = Given(56, (29, 8453)), lab(), lab(8453)
        given.on(one), given.on(two)
        d = self.start(given, {29: one.node, 8453: two.node})
        self.new_daily_key(d, one, 29, words(1), words(2))
        self.at(d, 29)
        d.standing("Active")
        d.js("() => restoreWallet() && null")                                                 # a file from before the change does not make this device forget it
        d.choose("Backup file")
        d.give("Backup file", d.files / "given.json")
        d.press("Restore")
        self.assertNotIn("missing", d.wait("is back"))
        d.finish()
        d.standing("Active")
        self.pays(d, one)
        self.at(d, 8453)
        d.standing("Old key")
        self.assertIn("The old daily key works here\nYou have set a new one on GenesisL1.", d.prompt())
        d.page.locator("nav [data-view=networks]").click()
        self.assertRegex(d.page.locator("#content li", has_text="Base").first.inner_text(), r"Old key")
        self.at(d, 8453)
        d.page.locator("#older").click()
        d.wait("whoever has it and its passphrase can pay")
        d.choose("Keep the old one here")
        d.standing("Active")
        self.pays(d, two)
        self.new_daily_key(d, one, 29, words(1), words(2))                                    # and after the next theft it is named again
        self.at(d, 8453)
        d.page.locator("#older").click()
        d.choose("Set the new one here too")
        d.choose("Use daily key 3")
        self.signs(d, words(1), words(3))
        self.does(d, two, "Set these keys", "on Base")
        d.saves(lambda: d.press("Download backup"))
        d.standing("Active")
        self.assertNotIn("old daily key", d.prompt())
        self.pays(d, two)

    def test_the_passphrase_is_forgotten(self):
        """The device is here and does not open. Two sheets set a new daily key with a new passphrase. What was in the gas account stays there for ever."""
        l, given = lab(), Given(52)
        given.on(l)
        d = self.start(given, {29: l.node})
        d.standing("Active")
        d.pay("0.5")
        d.wait("Unlock ")
        d.press("I have forgotten it")
        d.wait("Nobody can look up a passphrase")
        d.passphrase()
        self.signs(d, words(1), words(2))
        self.does(d, l, "Set these keys", "on GenesisL1")
        file = d.saves(lambda: d.press("Download backup"))
        self.pays(d, l)
        self.assertEqual(l.balance(given.gas), COIN)
        clean = self.device({29: l.node})
        self.assertIn("On this device", self.from_file(clean, file))
        self.pays(clean, l)

    def test_the_passphrase_is_forgotten_before_a_new_network(self):
        """A network that the address does not list takes two sheets in any case, and a new daily key can start there."""
        l, other, given = lab(), Lab(10), Given(58)
        given.on(l)
        d = self.start(given, {29: l.node, 10: other.node})
        self.at(d, 10)
        d.standing("Not listed")
        d.page.locator("#open").click()
        d.press("Continue")
        d.wait("Unlock ")
        d.press("I have forgotten it")
        d.wait("A new daily key can take its place on OP Mainnet.")
        d.passphrase()
        self.signs(d, words(1), words(3))
        self.does(d, other, "Activate", "Active on OP Mainnet")
        d.finish()
        other.pay(given.address, COIN)
        self.at(d, 10)
        d.standing("Active")
        self.pays(d, other)
        self.at(d, 29)
        d.standing("Old key")

    def test_a_sheet_is_lost_or_read(self):
        """A new backup key from an offline device takes its place. On a network where the wallet is not active yet the old sheet still counts."""
        l, other, given = lab(), Lab(10), Given(53, (29, 10))
        given.on(l)
        d, off = self.start(given, {29: l.node, 10: other.node}), self.device(offline=True)
        off.offline_signing("New backup key")
        new = off.sheet.locator(".words li").all_inner_texts()
        off.press("I have written them down")
        off.type_words(new)
        off.press("Check")
        off.wait("Its public key")
        public = re.search(r"0x[0-9a-f]{64}", re.sub(r"\s", "", off.sheet.inner_text()))[0]
        self.at(d, 29, "keys")
        d.page.locator("[data-row=replace]").click()
        d.choose("Backup key 2")
        d.choose("I made it on an offline device")
        d.fill("Public key of the new backup key", public)
        d.press("Continue")
        self.assertIn("Needs 2 backup signatures and the new backup key.", d.wait("Needs "))
        self.signs(d, words(1), words(3), new)
        self.does(d, l, "Set these keys", "on GenesisL1")
        d.saves(lambda: d.press("Download backup"))

        def freezes(phrase, net, done=True):
            self.at(d, net, "keys")
            d.page.locator("[data-row=freeze]").click()
            d.choose("Freeze now")
            self.signs(d, phrase)
            if not done:
                d.wait("A good phrase, but not one that is needed here.")
                return d.press("Close")
            self.does(d, {29: l, 10: other}[net], "Freeze", f"Frozen on {PLACE[net]}")
            d.finish()
            d.page.locator("nav [data-view=wallet]").click()
            d.standing("Frozen")
        freezes(words(2), 29, False)
        freezes(new, 29)
        self.at(d, 10)
        d.page.locator("#open").click()
        self.does(d, other, "Activate", "Active on OP Mainnet")
        d.finish()
        freezes(new, 10, False)
        freezes(words(2), 10)

    def test_two_sheets_are_lost(self):
        """The daily key still pays, so everything goes to a new wallet: the tokens, what the gas account does not need any more, and the coins last."""
        l, given = lab(), Given(54)
        given.on(l)
        token = l.deploy("Dollar", 6)
        token.send("mint", given.address, 10 ** 9)
        new = checksum("0x" + "7a" * 20)
        d = self.start(given, {29: l.node})
        self.list_assets(d, 29, given.address, {"kind": "erc20", "address": token.address, "name": "US Dollar", "symbol": "USD", "decimals": 6})
        d.standing("Active")
        for asset in (token.address, "coin"):
            d.press("Send", where=d.page.locator(".acts"))
            d.sheet.get_by_label("Asset", exact=True).select_option(asset)
            d.sheet.locator("#to").fill(new)
            d.press("Max")
            d.page.locator("#review").click()
            self.get_to_the_review(d, l)
            d.send()
        self.assertEqual((token.call("balanceOf", given.address), token.call("balanceOf", new)), (0, 10 ** 9))
        self.assertEqual(l.balance(given.address), 0)
        self.assertGreater(l.balance(new), 4.99 * COIN)

    def test_before_the_first_activation(self):
        """Papers do not know the first daily keys. So it takes a copy of the backup file too. Its passphrase is not needed, and no browser wallet either."""
        l, given = lab(), Given(55)
        d = self.device({29: l.node})
        d.page.locator("#restore").click()
        d.accept()
        d.choose("From the network")
        d.fill("Address", given.address)
        d.press("Look up")
        d.wait("A wallet that was never activated needs its backup file.")
        d.press("Close")
        path = d.files / "old.json"
        path.write_text(json.dumps(given.data))
        self.from_file(d, path)
        d.standing("Not active yet")
        d.page.locator("#open").click()
        d.wait("Unlock ")
        d.press("I have forgotten it")
        d.wait("that one can pay now")
        d.passphrase()
        self.does(d, l, "Activate", "Active on GenesisL1")
        d.finish()
        self.new_daily_key(d, l, 29, words(2), words(3), again=2)
        l.pay(given.address, COIN)
        self.pays(d, l)


if __name__ == "__main__":
    unittest.main()
