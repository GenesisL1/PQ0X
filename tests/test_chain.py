# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Installing: the creator's first transaction, then PQ0X by anyone."""
import unittest

from lab import A, C, COIN, CREATOR, DEPLOYER_CODE, HOME, N, Node, W, backup, checksum, daily, keccak256, lab, to_bytes


class Installing(unittest.TestCase):
    def start(self, chain=29, **options):
        node = Node(chain, **options)
        c, payer = C.Chain(request=node), C.Payer(node.rich.to_bytes())
        C.send(c, payer, CREATOR.address, value=COIN)
        return node, c, payer

    def test_from_nothing_to_installed(self):
        node, chain, payer = self.start()
        self.assertFalse(any(HOME.installed(chain).values()))
        # a transaction to an address without code would succeed and do nothing
        a, before = W.Account(chain, A.Identity([backup(n).public for n in (1, 2, 3)], {29: (daily(29).public, False)})), chain.balance(payer.address)
        b = W.Account(chain, A.Identity([backup(n).public for n in (1, 2, 3)], {1: (daily(29).public, False)}))
        for attempt in (lambda: a.open(payer), lambda: b.open_request(daily(29)), lambda: a.message_request(daily(29), bytes(32))):
            with self.assertRaisesRegex(W.WalletError, f"not installed on this chain. Only its creator {CREATOR.address}"):
                attempt()
        with self.assertRaisesRegex(W.WalletError, f"only the creator {CREATOR.address}"):
            HOME.install(chain, payer)
        self.assertEqual(chain.balance(payer.address), before)
        receipt = HOME.create_deployer(chain, CREATOR)
        self.assertEqual(int(receipt["gasUsed"], 16), N.GAS["Deployer"])
        self.assertEqual(chain.code(HOME.deployer), DEPLOYER_CODE)
        self.assertIsNone(HOME.create_deployer(chain, CREATOR))  # a second time does nothing
        self.assertEqual(int(chain.rpc("eth_getTransactionCount", CREATOR.address, "latest"), 16), 1)
        done = HOME.install(chain, payer)
        self.assertEqual(list(done), ["PQ0X"])
        self.assertAlmostEqual(int(done["PQ0X"]["gasUsed"], 16), N.GAS["PQ0X"] - 51_604, delta=400)  # there is no fee to set on this chain. The creator's address decides a few bytes
        self.assertEqual(HOME.installed(chain), {"Deployer": True, "PQ0X": True})
        self.assertIs(HOME.state(chain, "SLHDSA128sVerifier"), True)
        self.assertEqual(HOME.install(chain, payer), {})

    def test_the_creator_can_do_it_all(self):
        _, chain, _ = self.start()
        self.assertEqual(list(HOME.install(chain, CREATOR)), ["Deployer", "PQ0X"])
        self.assertTrue(all(s is True for s in HOME.installed(chain).values()))

    def test_any_other_first_transaction_spoils_the_chain(self):
        _, chain, _ = self.start()
        C.send(chain, CREATOR, "0x" + "12" * 20, value=1)
        with self.assertRaisesRegex(W.WalletError, "has already sent another transaction on this chain"):
            HOME.create_deployer(chain, CREATOR)
        self.assertEqual(int(chain.rpc("eth_getTransactionCount", CREATOR.address, "latest"), 16), 1)
        # also if it created the right contract as the second one
        C.send(chain, CREATOR, None, N.DEPLOYER_INIT)
        self.assertFalse(chain.code(HOME.deployer))

    def test_a_waiting_transaction_of_the_creator_is_noticed(self):
        node, _, _ = self.start()

        def busy(method, params):
            return {"result": "0x1"} if method == "eth_getTransactionCount" and params[1] == "pending" else node(method, params)
        with self.assertRaisesRegex(W.WalletError, "still waiting"):
            HOME.create_deployer(C.Chain(request=busy), CREATOR)

    def test_too_little_money_does_not_cost_the_first_transaction(self):
        node = Node(29)
        chain = C.Chain(request=node)
        with self.assertRaisesRegex(C.RpcError, "needs"):
            HOME.create_deployer(chain, CREATOR)
        self.assertIsNone(HOME.obstacle(chain))

    def test_a_node_that_is_a_block_behind(self):
        node, _, _ = self.start()
        late = {"calls": 0}

        def slow(method, params):
            if method == "eth_getCode" and node(method, params)["result"] != "0x" and late["calls"] < 3:
                late["calls"] += 1
                return {"result": "0x"}
            return node(method, params)
        self.assertTrue(HOME.create_deployer(C.Chain(request=slow), CREATOR))
        self.assertEqual(late["calls"], 3)

    def test_an_estimate_from_a_node_that_lags(self):
        """It does not know the deployer yet and takes the installation for a payment."""
        node, _, payer = self.start()

        def low(method, params):
            return {"result": hex(250_000)} if method == "eth_estimateGas" and "to" in params[0] else node(method, params)
        self.assertEqual(list(HOME.install(C.Chain(request=low), CREATOR)), ["Deployer", "PQ0X"])

    def test_the_rules_of_a_chain_are_noticed(self):
        """Ethereum's Glamsterdam upgrade makes new storage and new code much dearer. A small piece of code shows which rules apply."""
        node, chain, _ = self.start()
        self.assertEqual(int(chain.rpc("eth_call", {"data": N.PROBE}, "latest"), 16), 22_108)
        self.assertIs(N.expected_gas(chain), N.GAS)
        for answer, table in ({"result": hex(110_108)}, N.GAS_NEXT), ({"error": {"code": -32000, "message": "no"}}, N.GAS), ({"result": "0x"}, N.GAS):
            self.assertIs(N.expected_gas(C.Chain(request=lambda *_, answer=answer: answer)), table)

    def test_the_quoted_gas_is_what_the_transactions_offer(self):
        """Some networks charge all of it, and the first transaction offers more than twice what it uses."""
        for table in (N.GAS, N.GAS_NEXT):
            for name, gas in table.items():
                self.assertEqual(N.gas_limit(name, gas, gas), N.gas_limit(name, gas))
                self.assertGreaterEqual(N.gas_limit(name, gas, 3 * gas), 3 * gas * 11 // 10)                         # unless the node knows better
        self.assertEqual((N.gas_limit("Deployer", N.GAS["Deployer"]), N.gas_limit("PQ0X", N.GAS["PQ0X"])), (150_000, 5_028_975))
        node, _, payer = self.start()
        offered = []

        def watch(method, params):
            answer = node(method, params)
            if method == "eth_sendRawTransaction":
                offered.append(int(node("eth_getTransactionByHash", [answer["result"]])["result"]["gas"], 16))
            return {"result": hex(4_400_000 if "to" in params[0] else 69_000)} if method == "eth_estimateGas" else answer
        HOME.install(C.Chain(request=watch), CREATOR)
        self.assertEqual(offered, [150_000, 5_028_975])

    def test_other_code_at_a_known_address(self):
        _, chain, _ = self.start(codes={HOME.deployer: b"\x60\x00\x60\x00\xf3"})
        with self.assertRaisesRegex(W.WalletError, "other code"):
            HOME.create_deployer(chain, CREATOR)
        with self.assertRaisesRegex(W.WalletError, "other code at Deployer"):
            HOME.install(chain, CREATOR)
        _, chain, _ = self.start(codes={HOME.kernel: b"\x60\x01"})
        with self.assertRaisesRegex(W.WalletError, "other code at PQ0X"):
            HOME.install(chain, CREATOR)

    def test_a_node_that_knows_the_latest_block_only(self):
        node, _, payer = self.start()

        def latest(method, params):
            return {"error": {"code": -32602, "message": "only the latest block is supported"}} if "pending" in params else node(method, params)
        chain = C.Chain(request=latest)
        self.assertIsNone(HOME.obstacle(chain))
        HOME.create_deployer(chain, CREATOR)
        HOME.create_kernel(chain, payer)
        self.assertIs(HOME.state(chain, "PQ0X"), True)

    def test_every_address_follows_from_the_creator(self):
        for secret in (b"\x31" * 32, b"\x32" * 32):
            h = N.Installation(C.Payer(secret).address)
            self.assertEqual(h.deployer, checksum(keccak256(C._rlp([to_bytes(h.creator), 0]))[12:]))
            self.assertEqual(h.kernel, checksum(keccak256(b"\xff", to_bytes(h.deployer), bytes(32), keccak256(h.init))[12:]))
            self.assertEqual(h.checker, checksum(keccak256(C._rlp([to_bytes(h.kernel), 1]))[12:]))
            self.assertNotEqual(h.kernel, HOME.kernel)
        self.assertEqual(N.DEPLOYER_HASH, keccak256(DEPLOYER_CODE))
        self.assertTrue(N.DEPLOYER_INIT.endswith(DEPLOYER_CODE))

    def test_a_second_installation_beside_the_first(self):
        """Another creator's PQ0X has other addresses and does not touch this one."""
        l, other = lab(), C.Payer(b"\x33" * 32)
        h = N.Installation(other.address)
        l.pay(other.address, COIN)
        h.install(l.chain, other)
        i = [A.Identity([backup(n).public for n in (1, 2, 3)], {29: (daily(29).public, False)}, c) for c in (None, other.address)]
        self.assertNotEqual(i[0].address, i[1].address)
        a = W.Account(l.chain, i[1])
        a.open(l.payer)
        l.pay(a.address, COIN)
        a.submit(l.payer, a.spend_request(daily(29), [W.call("0x" + "53" * 20, 5)]))
        self.assertEqual(l.balance("0x" + "53" * 20), 5)

    def test_the_contract_knows_itself(self):
        l = lab()

        def ask(name):
            return A.PQ0X.result(name, l.chain.call(HOME.kernel, A.PQ0X.call(name)))
        self.assertEqual((ask("VERSION"), ask("SELF"), ask("CHECKER"), ask("DEPLOYER_HASH")), ("0.15", HOME.kernel, HOME.checker, N.DEPLOYER_HASH))

    def test_other_code_gets_another_address(self):
        """Whoever changes one byte of PQ0X does not get it to the address that wallets look at."""
        l, init = lab(), bytearray(HOME.init)
        init[-1] ^= 1
        at = l.put(bytes(init), bytes(32))
        self.assertTrue(l.chain.code(at))
        self.assertNotEqual(at, HOME.kernel)

    def test_a_lookalike_deployer_is_not_enough(self):
        """Other code at the deployer's address that installs contracts just as well."""
        node, chain, payer = self.start(codes={HOME.deployer: DEPLOYER_CODE + b"\0"})
        C.send(chain, payer, HOME.deployer, bytes(32) + to_bytes(N.artifact("SLHDSA128sVerifier")["bytecode"]))
        with self.assertRaises(C.RpcError):
            C.send(chain, payer, HOME.deployer, bytes(32) + HOME.init)

    def test_a_chain_with_id_zero_is_refused(self):
        _, chain, _ = self.start(0)
        HOME.install(chain, CREATOR)
        with self.assertRaises(C.RpcError) as e:
            chain.call(HOME.kernel, A.PQ0X.call("accountRoot", (b"\1" * 32, False), [b"\1" * 32, b"\2" * 32, b"\3" * 32], (0, []), 5))
        self.assertEqual(A.PQ0X.error(e.exception.data)[0], "InvalidProof")

    def test_the_contract_exists_only_where_a_deployer_puts_it(self):
        l = lab()
        with self.assertRaises(C.RpcError) as e:
            l.chain.rpc("eth_call", {"from": l.payer.address, "data": "0x" + HOME.init.hex()}, "latest")
        self.assertEqual(A.PQ0X.error(e.exception.data)[0], "InvalidBootstrap")


class Payer(unittest.TestCase):
    def test_an_empty_paying_account_is_told_so(self):
        poor = C.Payer(b"\x07" * 32)
        with self.assertRaisesRegex(C.RpcError, r"needs 0\.0\d+ coins for this and has 0$"):
            C.send(lab().chain, poor, "0x" + "12" * 20, value=1)

    def test_a_transaction_that_would_fail_is_not_sent(self):
        l = lab()
        sent = len(l.node.sent)
        with self.assertRaises(C.RpcError):
            C.send(l.chain, l.payer, HOME.kernel, A.PQ0X.call("status")[:3])
        self.assertEqual(len(l.node.sent), sent)

    def test_small_amounts_are_not_called_nothing(self):
        for wei, down, up in ((0, "0", "0"), (1, "0.000000000000000001", "0.000000000000000001"), (4_705_123_456_789, "0.000004705", "0.000004706"), (10 ** 18, "1", "1"), (1_402_720_481_250_000_000, "1.402", "1.403"),
                              (12_345_678 * 10 ** 18 + 5, "12,345,678", "12,345,679"), (999_950 * 10 ** 15, "999.9", "1,000"), (10 ** 16, "0.01", "0.01")):
            self.assertEqual((C.coins(wei), C.coins(wei, up=True)), (down, up))

    def test_a_lost_answer_is_not_a_failed_payment(self):
        """The node took the transaction and the line went dead. Who then believed in a failure would pay twice."""
        l, to = lab(), "0x" + "13" * 20
        broken = {"eth_sendRawTransaction": 1, "eth_getTransactionReceipt": 2}

        def lossy(method, params):
            answer = l.node(method, params)
            if broken.get(method):
                broken[method] -= 1
                raise C.NoAnswer("the node did not give a usable answer: timed out")
            return answer
        sent = len(l.node.sent)
        C.send(C.Chain(request=lossy), l.payer, to, value=7)
        self.assertEqual((l.balance(to), len(l.node.sent) - sent, sum(broken.values())), (7, 1, 0))
        chain = C.Chain(request=lambda m, p: {"result": None} if m == "eth_getTransactionReceipt" else l.node(m, p))
        chain.wait.__func__.__defaults__, saved = (.2,), chain.wait.__func__.__defaults__
        try:
            with self.assertRaisesRegex(C.RpcError, r"transaction 0x[0-9a-f]{64} was sent, .* or you may pay twice"):
                C.send(chain, l.payer, to, value=7)
        finally:
            chain.wait.__func__.__defaults__ = saved

    def test_a_node_that_has_the_transaction_already(self):
        """Of several machines behind one address the first took it, and the answer came from one that was asked again. The same bytes are the same transaction, so that is no failure. Other errors still are."""
        l, to, sent = lab(), "0x" + "15" * 20, []

        def twice(method, params):
            answer = l.node(method, params)
            return {"error": {"code": -32000, "message": words}} if method == "eth_sendRawTransaction" else answer
        for words in ("already known", "tx already in mempool", "Known transaction: 0x12", "already imported", "tx already exists in cache"):
            sent.append(C.send(C.Chain(request=twice), l.payer, to, value=7)["transactionHash"])
        self.assertEqual((l.balance(to), len(set(sent))), (35, 5))
        for words in ("unknown transaction type", "nonce too low", "replacement transaction underpriced"):
            with self.assertRaisesRegex(C.RpcError, words):
                C.send(C.Chain(request=twice), l.payer, to, value=7)

    def test_a_transaction_costs_no_more_than_was_agreed(self):
        l, to = lab(), "0x" + "14" * 20
        chain, gwei = C.Chain(request=l.node), 10 ** 9
        chain.fees = lambda: (3 * gwei, 5 * gwei, gwei)
        for agreed, offered in ((4 * gwei, 4 * gwei), (9 * gwei, 5 * gwei)):
            receipt = C.send(chain, l.payer, to, value=1, gas=30_000, most=30_000 * agreed)
            self.assertEqual(int(l.chain.rpc("eth_getTransactionByHash", receipt["transactionHash"])["maxFeePerGas"], 16), offered)
        sent, now = len(l.node.sent), l.chain.fees()[0]
        with self.assertRaisesRegex(C.RpcError, "went up after you had agreed, so nothing was sent"):
            C.send(l.chain, l.payer, to, value=1, gas=30_000, most=30_000 * now - 1)
        self.assertEqual(len(l.node.sent), sent)

    def test_errors_of_a_node_are_passed_on(self):
        def broken(method, params):
            return {"error": {"code": -32603, "message": "internal error"}}
        with self.assertRaisesRegex(C.RpcError, "internal error"):
            C.Chain(request=broken).id()
        with self.assertRaisesRegex(C.NoAnswer, "usable answer"):
            C.Chain("http://127.0.0.1:9").id()


if __name__ == "__main__":
    unittest.main()
