# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Print what everything costs in gas, measured on the in-memory chain: python3 tests/gas.py

The check of a signature takes more or less gas from one signature to the next, and nothing else does. So this takes the checks off
what a transaction used, and puts the mean of a check in their place. The mean follows from the exact distribution of the hash chain steps:
1,869.86 on average, 260,560 + 264.96 gas a step, 756,006 gas."""
import statistics

from lab import A, C, COIN, CREATOR, HOME, SHOP, Lab, N, W, backup, daily, keccak256, lab, set_fee, to_bytes

TO, TIMES, CHECK = "0x" + "9a" * 20, 3, 756_006


def signed(r, *numbers):
    for n in numbers:
        A.sign_with_backup(r, backup(n))
    return r


def checks(run):
    """The gas of every call to a signature checker inside this one."""
    found = []
    for c in run.children:
        found += [c.get_gas_used()] if c.msg.data_as_bytes[:4] == keccak256(b"verify(bytes,bytes32,bytes)")[:4] else checks(c)
    return found


def usual(l, a, r, used=None):
    """Without `used`: how much of a signed payment goes into the checks of its signatures, before it is sent. With `used`: what it would have taken with average signatures. used is (the first answer, the gas of the transaction)."""
    if used is None:
        return checks(l.node._run({"from": l.payer.address, "to": a.address, "data": "0x" + a.data(r).hex()}, 16_000_000))
    inside, gas = used
    return gas - sum(inside) + CHECK * len(inside)


class Table:
    def __init__(self):
        self.rows = {}

    def add(self, name, l, a, r):
        to, data = (HOME.kernel, a.open_data(r)) if r is None or r["kind"] == "open" else (a.address, a.data(r))
        inside = checks(l.node._run({"from": l.payer.address, "to": to, "data": "0x" + data.hex()}, 16_000_000))
        used = int((a.open(l.payer, r) if r is None or r["kind"] == "open" else a.submit(l.payer, r))["gasUsed"], 16)
        self.rows.setdefault(name, []).append((len(inside), used - sum(inside)))

    def lines(self):
        for name, values in self.rows.items():
            (n,), rest = {v[0] for v in values}, [v[1] for v in values]
            assert max(rest) - min(rest) < 1500, (name, rest)  # a few bytes of a signature are zero, which makes its calldata cheaper
            yield name, n, statistics.mean(rest), statistics.mean(rest) + n * CHECK


WL1 = N.networks()[8453]["wl1"]


def installing():
    """What it takes to install PQ0X, by who does it and what the first fee is."""
    code = lab().chain.code(lab().deploy("Picky").address)          # a token with 18 decimals
    for who, l in (("the creator, where the price is in wL1", Lab(8453, {WL1: code}, own=True)), ("the creator, where there is no wL1", Lab(8453, own=True)), ("the creator, on GenesisL1", Lab(29, own=True)), ("somebody else", lab())):
        yield who, l.install_gas["PQ0X"]


def fees():
    """What it takes to change the fee and who gets it, for the creator's account. The first change of all writes more than the next ones."""
    l = Lab(8453, {WL1: lab().chain.code(lab().deploy("Picky").address)}, own=True)
    send = lambda name, *args: int(C.send(l.chain, CREATOR, HOME.kernel, A.PQ0X.call(name, *args))["gasUsed"], 16)
    yield "the first change of the fee", send("setServiceFee", 20, WL1, COIN)
    yield "another one before it starts", send("setServiceFee", 20, WL1, 2 * COIN)
    l.later(86405)
    yield "a change after that", send("setServiceFee", 20, WL1, COIN)
    yield "another receiver, with a change on its way", send("setFeeReceiver", TO)
    l = Lab(8453, {WL1: lab().chain.code(lab().deploy("Picky").address)}, own=True)
    yield "the first other receiver", send("setFeeReceiver", TO)


def measure():
    t, b = Table(), [backup(n).public for n in (1, 2, 3)]
    for l, fee in ((lab(), ""), (Lab(1), ", with a service fee")):
        l.pay(TO, 1)
        token = l.deploy("Token", 0)
        token.send("mint", TO, 1)
        if fee:
            set_fee(l, SHOP, 50, token.address, 10 ** 6)
            l.later(86405)
            set_fee(l, SHOP, 50, token.address, 10 ** 6)                                # opens the account that gets the fee, too
            l.later(86405)
            l.pay(SHOP, 1)
            token.send("mint", SHOP, 1)
        checker = l.put(to_bytes(N.artifact("SLHDSA128sVerifier")["bytecode"]), b"\x21" * 32)
        for n in range(TIMES):
            key = [daily(l.id, k, b"gas%d" % n) for k in range(2)]
            a, g = (W.Account(l.chain, A.Identity(b, {l.id: (key[0].public, guarded)})) for guarded in (False, True))
            back = {"submitter": l.payer.address, "price": 10 ** 9}
            coins, tokens = [W.call(TO, 10 ** 6)], [W.token_call(token.address, TO, 10 ** 6)]
            if fee:
                a.open(l.payer)
            else:
                t.add("Open the account", l, a, None)
                g.open(l.payer)
                l.pay(g.address, 50 * COIN)
            l.pay(a.address, 50 * COIN)
            token.send("mint", a.address, 10 ** 9)
            a.submit(l.payer, a.spend_request(key[0], coins))  # the first payment writes the account's counter for the first time
            t.add("Send coins" + fee, l, a, a.spend_request(key[0], coins))
            t.add("Send a token" + fee, l, a, a.spend_request(key[0], tokens))
            if fee:
                t.add("Send a token, paying the price instead of the share", l, a, a.spend_request(key[0], tokens, fee_as_price=True))
                continue
            t.add("Send coins, the gas is paid back", l, a, a.spend_request(key[0], coins, **back))
            t.add("Send a token, the gas is paid back", l, a, a.spend_request(key[0], tokens, **back))
            g.submit(l.payer, signed(g.spend_request(key[0], coins), 1))
            t.add("Send coins from a guarded account", l, g, signed(g.spend_request(key[0], coins), 1))
            t.add("Send coins from a guarded account, the gas is paid back", l, g, signed(g.spend_request(key[0], coins, **back), 1))
            t.add("Freeze", l, a, signed(a.freeze_request(), 1))
            t.add("Unfreeze, all keys stay", l, a, signed(a.reset_request(), 1, 2))
            t.add("Set a new daily key", l, a, signed(a.reset_request(new_daily=key[1]), 1, 2))
            t.add("Replace the signature checker", l, a, signed(a.reset_request(checker=checker, daily=key[1]), 1, 2, 3))
            u = W.Account(l.chain, A.Identity(b, {1: (keccak256(b"%d" % n), False)}))
            t.add("Open on a chain that the address does not list", l, u, signed(u.open_request(key[0]), 1, 2))
    for guarded, level in ((False, ""), (True, " from a guarded account")):                 # the fee in the hands of a PQ0X account
        for n in range(TIMES):
            l, key = Lab(8453, {WL1: lab().chain.code(lab().deploy("Picky").address)}, own=True), daily(8453, 0, b"gas%d" % n)
            a = W.Account(l.chain, A.Identity(b, {8453: (key.public, guarded)}))
            a.open(l.payer)
            l.pay(a.address, 50 * COIN)
            C.send(l.chain, CREATOR, HOME.kernel, A.PQ0X.call("setFeeReceiver", a.address))
            does = lambda *call: signed(a.spend_request(key, [W.call(HOME.kernel, 0, A.PQ0X.call(*call))]), *([1] if guarded else []))
            a.submit(l.payer, signed(a.spend_request(key, [W.call(TO, 10 ** 6)]), *([1] if guarded else [])))
            t.add("Change the service fee" + level, l, a, does("setServiceFee", 20, WL1, COIN))
            t.add("Pass the service fee on" + level, l, a, does("setFeeReceiver", TO))
    return lab().install_gas["Deployer"], list(installing()), list(fees()), list(t.lines())


def main():
    reserve, install, setting, lines = measure()
    print(f"Reserve a chain: {reserve:,}")
    print("".join(f"Install PQ0X, {who}: {gas:,}\n" for who, gas in install) + "".join(f"The service fee, by the creator, {what}: {gas:,}\n" for what, gas in setting))
    print("| | Checks | Without them | With them, on average |\n|---|---:|---:|---:|")
    for name, n, rest, total in lines:
        print(f"| {name} | {n} | {rest:,.0f} | {total:,.0f} |")


if __name__ == "__main__":
    main()
