# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Asking for a payment, the list of activity with its fees and its files, what the network has taken, and what a removed wallet leaves. Needs the same browser as test_page.py."""
import json
import re
import unittest

from lab import A, COIN, HELPERS, C, Helper, Interface, W, backup, hx, keys, lab, set_fee, to_bytes
from test_page import TO, setUpModule, tearDownModule  # noqa: F401, the browser of that module
from test_wallet import OTHER, SCAN, SHOP, WL1, Given, Owner, brief, oracle


def dollar(token, decimals, name="US Dollar", symbol="USD"):
    return {"kind": "erc20", "address": token.address, "name": name, "symbol": symbol, "decimals": decimals}


class Activity(Owner):
    def pays(self, d, much, to=TO, asset=None, options=None):
        """A payment from the form to the end."""
        self.form(d, much, to, asset, options)
        d.page.locator("#review").click()
        d.send()

    def loaded(self, d):
        """Let the activity list read the network."""
        d.page.locator("[data-tab=activity]").click()
        d.press("Load from the network", where=d.page.locator(".tabs"))
        d.page.locator("#toast", has_text=re.compile("events found|No other events")).wait_for()

    def moved(self, lines, tx):
        """What went where in a transaction, in the words of a file: [(what, base units, to, how the page knows it)]."""
        return [(x["what"], int(x["base units"]), x["to"], x["comes from"]) for x in lines if x["transaction"] == tx and x["base units"]]

    # --------------------------------------------------------------------- tokens with the same name

    def test_whoever_asks_for_a_token_sees_which_one_it_is(self):
        """Two contracts call themselves USD. The lists tell them apart, and above the code stands the whole contract, also for a token whose name is there once."""
        l, given = lab(), Given(30)
        given.on(l, COIN, 0)
        six, eighteen, two = (l.deploy("Dollar", n) for n in (6, 18, 2))
        d = self.start(given, {29: l.node})
        self.list_assets(d, 29, given.address, dollar(six, 6), dollar(eighteen, 18, symbol="usd"), dollar(two, 2, "Euro", "EUR"))
        d.standing("Active")
        d.still()
        rows = d.page.locator("[role=tabpanel] .rows li").all_inner_texts()
        self.assertEqual([brief(t.address) in x for t, x in zip((six, eighteen, two), rows[1:])], [True, True, False])
        names = ["L1", f"USD, {brief(six.address)}", f"usd, {brief(eighteen.address)}", "EUR"]
        for button in ("Send", "Receive"):
            d.press(button, where=d.page.locator(".acts"))
            self.assertEqual(d.sheet.get_by_label("Asset", exact=True).locator("option").all_inner_texts(), names)
            if button == "Send":
                d.press("Close")
        d.press("Request")
        d.fill("Amount", "100")
        seen = set()
        for t, n in ((six, 6), (eighteen, 18), (two, 2)):
            d.sheet.get_by_label("Asset", exact=True).select_option(t.address)
            shown = re.sub(r"\s", "", d.sheet.locator(".bigcode").inner_text())
            self.assertIn(t.address, shown)
            self.assertEqual(d.js(SCAN), f"ethereum:{t.address}@29/transfer?address={given.address}&uint256={100 * 10 ** n}")
            seen.add(shown)
        self.assertEqual(len(seen), 3)

    # ----------------------------------------------------------------- payments and service fees

    def test_a_payment_to_the_one_who_gets_the_fee(self):
        """Tokens and coins for the account that also gets the service fee. The payment is a payment and the fee is a fee: on the screen, in both files, and for another browser that reads the network."""
        (l, _), given = self.shop(25), Given(31, (8453,))
        given.on(l, 20 * COIN)
        six = l.deploy("Dollar", 6)
        six.send("mint", given.address, 10 ** 10)
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, dollar(six, 6))
        self.unlocked(d)
        unit, sent, fee = 10 ** 6, lambda n, to: ("sent", n, to, "log"), lambda n: ("service fee", n, SHOP, "log")
        should = []
        self.pays(d, "100", SHOP, six.address)
        should.append([fee(unit // 4), sent(100 * unit, SHOP)])
        self.pays(d, "2", SHOP)
        should.append([("sent", 2 * COIN, SHOP, "request"), ("service fee", COIN // 200, SHOP, "fee in force")])
        for much, to in (("0.25", SHOP), ("100", TO), ("0.25", SHOP)):                       # the first one is as much as the fee of the second one
            self.form(d, much, to, six.address)
            d.press("Add to batch")
        d.press("Review", where=d.page.locator("#content .under"))
        d.press("Continue")
        d.send()
        should.append([fee(625), sent(unit // 4, SHOP), fee(unit // 4), sent(100 * unit, TO), fee(625), sent(unit // 4, SHOP)])
        hashes = [hx(x) for x in l.node.sent[-3:]]
        d.page.wait_for_function("() => activityOf(here(), me().address)[0].moves?.length === 6")
        d.page.locator("[data-tab=activity]").click()
        row = d.page.locator(".log details").nth(2)
        row.locator("summary").click()
        self.assertIn("0.25 USD", row.locator(".facts > div", has_text="Service fee").inner_text())
        self.assertIn(brief(six.address), row.locator(".facts > div", has_text="Service fee").inner_text())
        fresh = self.start(given, {8453: l.node}, 8453)
        self.loaded(fresh)
        for browser in (d, fresh):
            lines = self.exported(browser)[1]
            for tx, want in zip(hashes, should):
                self.assertEqual([x for x in self.moved(lines, tx) if x[0] != "gas paid back"], want)
                self.assertEqual([x[2] for x in self.moved(lines, tx) if x[0] == "gas paid back"], [given.gas])
        self.assertEqual((six.call("balanceOf", SHOP), l.balance(SHOP)), (100 * unit + 2 * (unit // 4) + 2 * (unit // 4) + 2 * 625, 2 * COIN + COIN // 200))

    def test_a_price_for_the_one_who_gets_it(self):
        """The fee is 0.5 wL1, and the payment sends 0.5 wL1 to the same address. These are two movements, and one of them is the fee."""
        some = lab()
        (l, _), given = self.shop(25, COIN // 2, codes={WL1: some.chain.code(some.deploy("Dollar", 18).address)}), Given(32, (8453,))
        wl1 = Helper(l, WL1, Interface(HELPERS["Dollar"]["abi"]))
        given.on(l)
        wl1.send("mint", given.address, 10 * COIN)
        d = self.start(given, {8453: l.node}, 8453)
        self.list_assets(d, 8453, given.address, {"kind": "erc20", "address": WL1, "name": "Wrapped L1", "symbol": "wL1", "decimals": 18})
        d.standing("Active")
        self.unlocked(d)
        self.pays(d, "0.5", SHOP, WL1, ("As the price",))
        fresh = self.start(given, {8453: l.node}, 8453)
        self.loaded(fresh)
        d.page.wait_for_function("() => activityOf(here(), me().address)[0].moves?.length === 2")
        for browser in (d, fresh):
            got = [x[:3] for x in self.moved(self.exported(browser)[1], hx(l.node.sent[-1])) if x[0] != "gas paid back"]
            self.assertEqual(got, [("service fee", COIN // 2, SHOP), ("sent", COIN // 2, SHOP)])

    def test_the_fee_of_that_day(self):
        """The share of coins leaves no trace, so it is worked out from the fee at that block. If no node can say it any more, the list has the most that was signed, and says so.
        Nothing then confirms that it arrived either, so it does not count as paid."""
        (l, _), given = self.shop(20), Given(33, (8453,))
        given.on(l)
        d = self.start(given, {8453: l.node}, 8453)
        d.standing("Active")
        self.unlocked(d)
        self.pays(d, "1")
        tx, earned = hx(l.node.sent[-1]), l.balance(SHOP)
        set_fee(l, OTHER, 50)
        l.later(86_405)
        for keeps in (None, 0):
            l.node.keeps = keeps
            fresh = self.start(given, {8453: l.node}, 8453)
            self.loaded(fresh)
            lines = self.exported(fresh)[1]
            if keeps is None:
                self.assertIn(("service fee", 2 * COIN // 1000, SHOP, "fee in force"), self.moved(lines, tx))
            else:
                fee = [(x["base units"], x["to"], x["comes from"], x["fee signed at most"], x["fee worked out"], x["fee delivered"]) for x in lines if x["transaction"] == tx and x["what"] == "service fee"]
                self.assertEqual(fee, [("", "", "highest fee signed", "0.002", "0.002", "not confirmed")])
        self.assertEqual(earned, 2 * COIN // 1000)

    def test_fees_among_other_movements(self):
        """Cases that no test token makes: a token that takes something off on the way, entries that do not say what was signed, and a payment that another contract has passed on."""
        l, given = lab(), Given(34)
        d = self.start(given, {29: l.node})
        token, tax = "0x" + "a1" * 20, "0x" + "b2" * 20
        out = lambda log, to, n, t=token: {"kind": "out", "title": "Sent", "log": log, "to": to, "amount": str(n), "token": t, "decimals": 6, "unit": "USD"}
        cases = {
            "taxed": ({"sends": [[token, TO, "1000000"]]}, [out(1, SHOP, 2450), out(2, tax, 50), out(3, TO, 980000), out(4, tax, 20000)], [1]),
            "taxed, to the same address": ({"sends": [[token, SHOP, "1000000"]]}, [out(1, SHOP, 2450), out(2, tax, 50), out(3, SHOP, 980000), out(4, tax, 20000)], [1]),
            "nothing was signed for it": ({"sends": []}, [out(1, SHOP, 2500), out(2, TO, 1000000)], []),
            "not said, to the same address": ({"token": token, "to": SHOP, "amount": "1000000"}, [out(1, SHOP, 2500), out(2, SHOP, 1000000)], [1]),
            "not said, without a fee": ({"token": token, "to": SHOP, "amount": "1000000"}, [out(1, SHOP, 1000000)], []),
            "not said, a batch": ({"lines": ["a", "b"]}, [out(1, SHOP, 2500), out(2, TO, 1000000), out(3, SHOP, 5000), out(4, SHOP, 2000000)], [1, 3]),
        }
        for name, (entry, moves, fees) in cases.items():
            got = d.js("""([x, shop]) => { const f = facts(); f.fee = {now: {to: shop, rate: 25, price: 0n}, coming: {to: shop, rate: 25, price: 0n}, start: 0};
                return movedIn(here(), {kind: "send", status: "done", ...x}).filter(m => m.title === "Service fee").map(m => m.log); }""", [{**entry, "moves": moves}, SHOP])
            self.assertEqual(got, fees, name)

    # ------------------------------------------------------------------------- what the network took

    def test_the_fee_for_data_is_part_of_the_network_fee(self):
        """A rollup charges for data and for its operator besides the gas, and its receipt says how much. The list has all of it, and who paid it."""
        data, constant, scalar = 10 ** 15, 5 * 10 ** 12, 2
        (l, _), given = self.shop(codes=oracle(data, 3 * 10 ** 14)), Given(35, (8453,))
        given.on(l)
        l.node.more = {"l1Fee": hex(data), "l1FeeScalar": "0.684", "operatorFeeScalar": hex(scalar), "operatorFeeConstant": hex(constant)}
        d = self.start(given, {8453: l.node}, 8453)
        d.standing("Active")
        self.unlocked(d)
        self.form(d, "0.5")
        d.page.locator("#review").click()
        seen = self.review(d)
        self.assertEqual((seen["Data fee"], seen["Operator fee"]), ("about 0.001 ETH", "about 0.0003 ETH"))
        d.press("Send")
        shown = " ".join(d.wait("Sent on Base").split())
        d.finish()
        r = l.node.eth_getTransactionReceipt(hx(l.node.sent[-1]))
        gas, price = int(r["gasUsed"], 16), int(r["effectiveGasPrice"], 16)
        operator = gas * scalar * 100 + constant
        everything = gas * price + data + operator
        self.assertEqual(C.cost(r), (everything, data, operator, False))
        self.assertIn(f"{C.coins(everything)} ETH {C.coins(data)} of it for data {C.coins(operator)} of it for the operator", shown)
        fresh = self.start(given, {8453: l.node}, 8453)
        self.loaded(fresh)
        exact = lambda n: f"{n // COIN}.{n % COIN:018d}".rstrip("0")
        for browser in (d, fresh):
            line = next(x for x in self.exported(browser)[1] if x["network fee"])
            self.assertEqual([line[k] for k in ("gas", "network fee", "of it for data", "of it for the operator", "network fee lacks", "network fee paid by")], [str(gas), exact(everything), exact(data), exact(operator), "", given.gas])
            row = browser.page.locator(".log details").first
            row.locator("summary").click()
            self.assertIn("paid by the gas account" if browser is d else "paid by", row.inner_text())
        self.assertEqual(C.cost({"gasUsed": "0x5208", "effectiveGasPrice": "0x2"}), (42000, 0, 0, False))

    def test_a_transaction_that_fails_has_a_price(self):
        """It has moved nothing and has cost its gas. What goes from the gas account into the wallet is in the list too, although no log says so."""
        (l, _), given = self.shop(), Given(42, (8453,))
        given.on(l, 5 * COIN, COIN)
        d = self.start(given, {8453: l.node}, 8453)
        d.standing("Active")
        self.unlocked(d)
        l.node.more = {"status": "0x0"}
        self.form(d, "0.5")
        d.page.locator("#review").click()
        d.wait("Network fee")
        d.press("Send")
        d.page.locator("#toast, dialog[open] .bad", has_text="failed on chain").first.wait_for()
        d.press("Close")
        l.node.more = {}
        r = l.node.eth_getTransactionReceipt(hx(l.node.sent[-1]))
        lines = self.exported(d)[1]
        self.assertEqual([(x["what"], x["status"], x["network fee paid by"]) for x in lines], [("sent", "failed", given.gas)])
        self.assertEqual(round(float(lines[0]["network fee"]) * COIN / int(r["effectiveGasPrice"], 16)), int(r["gasUsed"], 16))
        self.assertEqual(self.moved(lines, lines[0]["transaction"]), [])

        d.page.locator("[data-tab=assets]").click()
        d.page.locator(".under .rows button", has_text="Gas account").click()
        shown = d.wait("It pays the network, and your PQ0X account pays it back with every payment")
        self.assertIn(f"Gas account\n{given.gas}\nPays for\nPQ0X account\n{brief(given.address)}\n", re.sub(r"(0x\w{19})\s+", r"\1", shown))
        self.assertIn("all but about 20,000 gas and the fee for data", shown)
        before = l.balance(given.address)
        d.choose("Move it to the PQ0X account")
        d.press("Move")
        d.wait("Moved")
        d.finish()
        line = next(x for x in self.exported(d)[1] if x["what"] == "from the gas account" and x["base units"])
        self.assertEqual((int(line["base units"]), line["from"], line["to"]), (l.balance(given.address) - before, given.gas, given.address))

    def test_a_network_that_charges_all_that_is_offered(self):
        """Monad does, and others may change to it. The Fees page counts it, and the page also learns it from what its own transactions have cost."""
        (l, _), given, monad = self.shop(), Given(43, (8453,)), lab(143)
        given.on(l)
        d = self.start(given, {8453: l.node, 143: monad.node}, 8453)
        d.standing("Active")
        self.unlocked(d)
        self.form(d, "0.1")
        d.page.locator("#review").click()
        d.wait("Network fee")
        real = l.node.eth_getTransactionReceipt
        l.node.eth_getTransactionReceipt = lambda tx: (r := real(tx)) and {**r, "gasUsed": l.node.eth_getTransactionByHash(tx)["gas"]}
        d.press("Send")
        d.wait("Sent on Base")
        d.finish()
        self.assertEqual(d.js("() => [chargesAll(here()), chargesAll(netOf(143)), chargesAll(netOf(1))]"), [True, True, False])
        d.page.locator("#more").click()
        d.choose("Fees")
        box = d.page.locator(".bill")
        for net, more in (("8453", "148,000"), ("143", "153,000")):                                 # on Monad reading costs more, so a payment does too, and the reserve is a part of it
            d.page.get_by_label("Network", exact=True).select_option(net)
            box.get_by_text(f"about {more} gas more. This network charges that too").wait_for()
            self.assertIn("and the reserve", box.inner_text())
        l.node.eth_getTransactionReceipt = real
        d.page.locator("nav [data-view=wallet]").click()
        self.pays(d, "0.1")
        self.assertEqual(d.js("() => chargesAll(here())"), False)

    def test_an_address_that_somebody_only_watches(self):
        """Nobody here knows who signs for it. So what went out was sent, and not "not by you"."""
        l = lab()
        token = l.deploy("Dollar", 6)
        token.send("mint", l.payer.address, 10 ** 9)
        token.send("transfer", OTHER, 10 ** 6)
        d = self.device({29: l.node})
        d.js("a => watchNow(a)", l.payer.address)
        self.loaded(d)
        row = d.page.locator(".log details").first
        self.assertIn("Sent", row.inner_text())
        row.locator("summary").click()
        self.assertIn("A token contract says so, and anybody can make one up.", row.inner_text())
        self.assertNotIn("Not sent by you", d.page.locator(".log").inner_text())

    def test_many_payments_of_another_device(self):
        """The page reads some of them at a time, and says how many it has not read yet. A node that fails in the middle costs nothing but another look."""
        (l, _), given = self.shop(), Given(36, (8453,))
        a, key = given.on(l, 10 * COIN), keys.Daily(given.seed, 8453)
        for n in range(1, 6):
            a.submit(l.payer, a.spend_request(key, [W.call(TO, n * 10 ** 15)]))
        hashes = [hx(x) for x in l.node.sent[-5:]]
        d = self.start(given, {8453: l.node}, 8453)
        real, bad = l.node.eth_getTransactionByHash, set(hashes[1:3])
        l.node.eth_getTransactionByHash = lambda tx: (_ for _ in ()).throw(C.RpcError({"code": -32005, "message": "too many requests"})) if tx in bad else real(tx)
        self.loaded(d)
        d.page.locator(".log .quiet", has_text="2 payments are not read yet.").wait_for()
        lines = self.exported(d)[1]
        self.assertEqual(sorted(x["transaction"] for x in lines if x["details"] == "not read yet, so what it sent can be missing"), sorted(bad))
        bad.clear()
        self.loaded(d)
        d.page.locator(".log .quiet", has_text="Blocks 0 to").wait_for()
        lines = self.exported(d)[1]
        self.assertEqual(sorted(int(x["base units"]) for x in lines if x["what"] == "sent" and x["base units"]), [n * 10 ** 15 for n in range(1, 6)])
        self.assertEqual((len([x for x in lines if x["network fee"]]), {x["network fee paid by"] for x in lines if x["network fee"]}), (5, {l.payer.address}))

    # ------------------------------------------------------------------------- nothing stays behind

    def test_a_removed_wallet_leaves_nothing(self):
        """Its keys, names, assets and activity go, on every network, and an answer that comes later does not bring them back. Another wallet in the same browser keeps its own."""
        l, gone, stays = lab(), Given(37, (29, 8453)), Given(38)
        for g in (gone, stays):
            g.on(l, COIN, COIN)
        token = l.deploy("Dollar", 6)
        d = self.start(stays, {29: l.node})
        path = d.files / "gone.json"
        path.write_text(json.dumps({**gone.data, "name": "Secret plans"}))
        d.page.locator("#standing").wait_for()
        d.js("() => restoreWallet() && null")
        d.choose("Backup file")
        d.give("Backup file", path)
        d.press("Restore")
        d.wait("is back")
        d.finish()
        for g in (gone, stays):
            for net in (29, 8453):
                self.list_assets(d, net, g.address, dollar(token, 6))
        self.unlocked(d)
        self.pays(d, "0.1")
        d.js("() => { window.late = remember(me().address, here(), {kind: 'send', title: 'Sent', hash: '0x1'}); addToBatch([call(me().address, 1n)]); }")
        mine = [gone.address[2:].lower(), gone.gas[2:].lower(), "secret plans"]
        kept = lambda: d.js("() => JSON.stringify(Object.entries(localStorage))").lower()
        self.assertTrue(all(x in kept() for x in mine))
        d.page.locator("nav [data-view=keys]").click()
        d.page.locator("[data-row=remove]").click()
        self.assertIn("its assets and its activity", d.wait("Coins stay where they are."))
        d.sheet.locator("input[type=checkbox]").check()
        d.press("Remove")
        d.page.locator("dialog[open]").first.wait_for(state="detached")
        d.js("() => late({status: 'done'})")
        self.assertEqual([x in kept() for x in mine], [False] * 3)
        self.assertEqual((d.js("() => me().address"), d.js("() => state.batch.length")), (stays.address, 0))
        self.assertEqual(d.js("a => [29, 8453].map(n => assetsOf(netOf(n), a).length)", stays.address), [1, 1])

        d.js("a => { store.save(d => { d.watch.push({address: a, name: 'Somebody'}); d.assets['29:' + a.toLowerCase()] = [{kind: 'erc20'}]; }); }", OTHER)     # a watched address goes in the same way
        d.js("() => walletsSheet() && null")
        d.sheet.get_by_label("Forget Somebody").click()
        self.assertNotIn(OTHER[2:].lower(), kept())
        d.press("Close")
        d.page.locator("#more").click()
        d.choose("Erase everything")
        self.assertIn("Savings", d.wait("This deletes all that this page keeps in this browser"))
        self.assertTrue(d.sheet.get_by_role("button", name="Erase", exact=True).is_disabled())
        d.sheet.locator("input[type=checkbox]").check()
        with d.page.expect_navigation():
            d.press("Erase")
        d.page.locator("#create").wait_for()
        for view in ("networks", "contracts", "keys", "fees", "stats", "guide", "wallet"):    # and a page that somebody only reads writes nothing
            d.js("v => go(v)", view)
            d.still()
        self.assertEqual(d.js("() => Object.keys(localStorage)"), [])

    def test_a_name_that_looks_like_a_formula(self):
        """Anybody can call a token =HYPERLINK(...). In the file for a spreadsheet it stays a word, and numbers stay numbers."""
        d = self.device()
        for text, cell in (("=1+1", "'=1+1"), ("-2+3", "'-2+3"), ("+1", "'+1"), ("@SUM(A1)", "'@SUM(A1)"), ("\t=1", "'\t=1"), ("\uff1d1+1", "'\uff1d1+1"), ("-5", "-5"), ("-0.25", "-0.25"), ("12", "12"), ('a"b', 'a""b'), ("USD", "USD"), ("", "")):
            self.assertEqual(d.js("t => csvCell(t)", text), f'"{cell}"')

    # ------------------------------------------------------------------------------------ counting

    def test_numbers_after_a_change_of_keys(self):
        """The counter of payments starts again with every change of keys, and the level can be another one than on the first day. Both are said, and the files have both."""
        (l, _), one, two = self.shop(), Given(39, (8453,)), Given(40, (8453,), guarded=True)
        a = one.on(l)
        two.on(l)
        d = self.start(one, {8453: l.node}, 8453)
        d.standing("Active")
        self.unlocked(d)
        stand = lambda: (d.page.locator("#standing").click(), d.sheet.locator(".facts > div", has_text="Payments").first.inner_text().split("\n")[-1], d.press("Close"))[1]
        for _ in range(2):
            self.pays(d, "0.1")
        d.page.wait_for_function("() => facts().status?.nonce === 2")
        self.assertEqual(stand(), "2")
        r = a.reset_request(guarded=True)
        for n in (1, 3):
            A.sign_with_backup(r, backup(n))
        a.submit(l.payer, r)
        d.js("async () => { facts().time = 0; await look(here(), {all: true}); }")
        self.assertEqual(stand(), "0 since the keys were changed last")

        d.page.locator("#more").click()
        d.choose("Stats")
        d.page.locator(".tally tr", has_text="Base").get_by_text("ETH").first.wait_for()
        d.press("Base", where=d.page.locator(".tally"))
        fact = lambda name: d.sheet.locator(".facts > div", has=d.page.get_by_text(name, exact=True)).first.inner_text().split("\n")[-1]
        d.wait("With funds")
        self.assertEqual([fact(x) for x in ("Wallets", "Security level High", "Frozen")], ["2", "2", "0"])
        rows = {x["account"]: x for x in json.loads(d.saves(lambda: d.press("JSON")).read_text())}
        self.assertEqual([[rows[g.address][k] for k in ("security level", "frozen", "changes of keys", "payments since the last change")] for g in (one, two)], [["High", False, 1, 0], ["High", False, 0, 0]])
        head = d.saves(lambda: d.press("CSV")).read_text().splitlines()[0]
        self.assertEqual(head, ",".join(f'"{x}"' for x in next(iter(rows.values()))))

    # --------------------------------------------------------------------- a login before the activation

    def test_a_login_before_the_activation(self):
        """The page asks to activate first. Many websites ask the account itself, as ERC-1271 says, and there is none yet. After the activation they get their answer."""
        l, given = lab(), Given(41)
        d = self.start(given, {29: l.node})
        d.standing("Not active yet")
        self.unlocked(d)
        text = "example.com wants you to sign in with your Ethereum account"

        def signed():
            d.sheet.get_by_label("Message").fill(text)
            d.press("Continue")
            d.press("Sign")
            d.wait("Signed")
            s = to_bytes(d.sheet.locator(".out.few").inner_text())
            d.finish()
            return s

        def website(signature):
            """What a website does that knows ERC-1271 only, such as the library siwe with ethers."""
            if not l.chain.code(given.address):
                return False
            return l.chain.call(given.address, A.PQ0X.call("isValidSignature", A.message_hash(text), signature))[:4].hex() == "1626ba7e"

        d.press("Sign", where=d.page.locator(".acts"))
        shown = d.wait("Activate your wallet first.")
        self.assertIn("only websites that know ERC-6492 can check your signature", shown)
        d.press("Sign all the same")
        early = signed()
        self.assertEqual((early[-32:].hex(), website(early)), ("6492" * 16, False))
        d.press("Sign", where=d.page.locator(".acts"))
        d.press("Activate")
        self.assertEqual(d.gas_account(), given.gas)
        l.pay(given.gas, COIN)
        d.wait("goes live")
        d.send("Activate")
        d.standing("Active")
        self.assertFalse(website(early))                                                      # such a website refuses the early one for good
        d.press("Sign", where=d.page.locator(".acts"))
        self.assertTrue(website(signed()))


if __name__ == "__main__":
    unittest.main()
