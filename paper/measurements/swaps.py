# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The gas of swaps as the wallet page makes them, through the exchanges' own contracts on a local chain with the number of Base. The page finds the route and makes the
calls, and the wallet program signs and sends them. The sender is paid back for the gas, as in the page. Each row is the mean of three transactions by different accounts,
each one after a first swap of the same kind by the same account, which writes the counter and the balances for the first time. Every account begins with the same pools,
and all three have to take the same way through them: the way of each transaction is kept with its receipt. As in operations.py the checks of signatures are counted apart,
because they vary from one signature to the next. Needs the wallet page, which tools/make_page.py makes, and Chrome or Chromium in CHROME. Writes results/swaps.json. Takes about five minutes."""
import json, os, statistics, sys, unittest
from meter import RESULTS
os.environ.setdefault("PQ0X_CHROME", os.environ.get("CHROME", ""))
import gas, test_page, test_swap                  # in tests/
from lab import A, COIN, W, backup, daily
from swaplab import BASE

USD = 10 ** 6
# name, what the page may choose from, what is paid, what comes, how much, more
ROWS = [("Uniswap v2, one pair", dict(aerodrome=False, tiers=()), "aero", None, 1000 * COIN, {}),
        ("Uniswap v3, one pool", dict(aerodrome=False), "usdc", None, 3000 * USD, {}),
        ("Uniswap v3, one pool, the price as the fee", dict(aerodrome=False), "usdc", None, 3000 * USD, {"price": True}),
        ("Uniswap v3, one pool, level High", dict(aerodrome=False), "usdc", None, 3000 * USD, {"high": True}),
        ("Uniswap v4, one pool", dict(aerodrome=False, v4=True, tiers=()), None, "usdc", COIN // 2, {}),
        ("Uniswap v4, two pools", dict(aerodrome=False, v4=True, tiers=()), "aero", "usdc", 1000 * COIN, {}),
        ("PancakeSwap v3, two pools", dict(uniswap=False, aerodrome=False, pancake=True), None, "cake", COIN // 2, {}),
        ("Aerodrome, one concentrated pool", dict(uniswap=False), None, "usdc", COIN // 2, {}),
        ("Aerodrome, a volatile pool and a concentrated one", dict(uniswap=False), "aero", None, 1000 * COIN, {}),       # what the page chooses among all pools
        ("Aerodrome, two concentrated pools", dict(uniswap=False), "aero", None, 1000 * COIN, {"only": "cl"})]             # the same without the pools of Aerodrome's first kind
MAKE = """async ([cfg, pay, get, n, until, only]) => {
  const net = D.networks.find(x => x.id === 8453); net.swap = cfg;
  const side = s => s ? {native: false, address: s[0], symbol: s[1], decimals: s[2], name: s[1]} : coinSide(net), from = side(pay), to = side(get);
  const all = waysOf;
  if (only) waysOf = (...v) => all(...v).filter(w => w.type === only);
  const route = await findRoute(net, from, to, BigInt(n)).finally(() => { waysOf = all; });
  return {route: route.venue.name + ": " + route.hops.map(x => x.type + " " + x.param).join(", "),
    calls: swapCalls(net, route, from, to, BigInt(n), route.out * 995n / 1000n, until).map(c => [c.target, String(c.value), hx(bytes(c.data))])};
}"""


class Measure(test_swap.Swaps):
    def side(self, name):
        t = {"usdc": (self.x.usdc, "USDC", 6), "aero": (self.x.aero, "AERO", 18), "cake": (self.x.cake, "CAKE", 18)}.get(name)
        return t and [t[0].address, t[1], t[2]]

    def measure(self):
        d, out, l = self.device({BASE: self.l.node}), {}, self.l
        for row, (name, config, pay, get, much, more) in enumerate(ROWS):
            seen, before = [], l.node.b.take_snapshot()
            for n in range(3):
                l.node.b.revert_to_snapshot(before)                              # every account begins with the same pools
                key, high = daily(BASE, 0, b"swaps %d %d" % (row, n)), bool(more.get("high"))
                a = W.Account(l.chain, A.Identity([backup(i).public for i in (1, 2, 3)], {BASE: (key.public, high)}))
                a.open(l.payer)
                l.pay(a.address, 50 * COIN)
                for t, k in ((self.x.usdc, 10 ** 5 * USD), (self.x.aero, 10 ** 5 * COIN), (self.x.wl1, 100 * COIN)):
                    t.send("mint", a.address, k)
                for measured in (False, True):
                    until = l.chain.now() + 3600
                    made = d.js(MAKE, [{**self.x.config(**config), "hubs": [self.x.weth.address, self.x.usdc.address]}, self.side(pay), self.side(get), str(much), until, more.get("only")])
                    r = a.payment([W.call(t, int(v), data) for t, v, data in made["calls"]], submitter=l.payer.address, price=10 ** 9, deadline=until, fee_as_price=bool(more.get("price")))
                    a.sign(r, key)
                    if high:
                        A.sign_with_backup(r, backup(1))
                    inside = gas.checks(l.node._run({"from": l.payer.address, "to": a.address, "data": "0x" + a.data(r).hex()}, 30_000_000))
                    receipt = a.submit(l.payer, r)
                    if measured:
                        seen.append({"transaction": receipt["transactionHash"], "route": made["route"], "calldata bytes": len(a.data(r)), "gas used": int(receipt["gasUsed"], 16), "checks": inside, "rest": int(receipt["gasUsed"], 16) - sum(inside)})
            l.node.b.revert_to_snapshot(before)
            rest, (route,) = [x["rest"] for x in seen], {x["route"] for x in seen}     # one way for all three
            out[name] = {"route": route, "checks": len(seen[0]["checks"]), "rest": statistics.mean(rest), "transactions": seen}
            print(f"{name}: {route}; {len(seen[0]['checks'])} checks, {statistics.mean(rest):,.0f} gas besides them ({min(rest):,} to {max(rest):,}); used {', '.join(format(x['gas used'], ',') for x in seen)}", flush=True)
        (RESULTS / "swaps.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    test_page.setUpModule()
    try:
        ok = unittest.TextTestRunner().run(Measure("measure")).wasSuccessful()
    finally:
        test_page.tearDownModule()
    sys.exit(not ok)
