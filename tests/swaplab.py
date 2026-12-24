# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Exchanges on a test chain for the wallet's swaps: Uniswap v2, v3 and v4 behind Uniswap's Universal Router 2.3.0 (the wallet uses 2.3.1, whose contracts are the same), PancakeSwap's v3 pools behind
the Universal Router that PancakeSwap runs on BNB Chain and Base, and Aerodrome's pools and concentrated pools behind the Universal Router that
Velodrome runs for Aerodrome on Base. All of them come from tests/swaps.json, which tools/swap_fixtures.py builds from the published sources.
Only the addresses differ from Base, so the page is told these.
"""
import functools
import json
import math

from lab import COIN, HELPERS, ROOT, SHOP, A, Helper, Interface, Lab, checksum, encode, keccak256, lab, set_fee, to_bytes

SWAPS = json.loads((ROOT / "tests" / "swaps.json").read_text())
MULTICALL = "0xcA11bde05977b3631167028862bE2a173976CA11"
WL1 = "0xE6522A891702Cd2E8CC2A5182638c9DA1DD44B22"
BASE = 8453
MAX_TICK = 887272
CLONE = lambda impl: keccak256(bytes.fromhex("3d602d80600a3d3981f3363d3d373d3d3d363d73") + to_bytes(impl) + bytes.fromhex("5af43d82803e903d91602b57fd5bf3"))


def runtime(name, *args, types=()):
    """The code that a contract leaves behind, for a place that has to be exactly where the real one is."""
    scratch = lab()
    return scratch.chain.code(scratch.put(to_bytes(SWAPS[name]["bytecode"]) + encode(types, args), keccak256(name.encode())))


@functools.lru_cache(None)
def multicall3():
    """Multicall3 with exactly the code that it has on the real networks, because the page uses no other. Its source gives all of that code but the hash of the compiler's notes at the end, which depends on the
    folder that its authors had it in. This is the hash that they got."""
    code, notes = runtime("Multicall3"), bytes.fromhex("a2646970667358221220")
    i = code.rindex(notes) + len(notes)
    return code[:i] + bytes.fromhex("bb2b5c71a328032f97c676ae39a1ec2148d3e5d6f73d95e9b17910152d61f162") + code[i + 32:]


@functools.lru_cache(None)
def chain():
    """A chain with the number of Base, with Multicall3 and a wL1 where they are on Base."""
    some = lab()
    return Lab(BASE, {MULTICALL: multicall3(), WL1: some.chain.code(some.deploy("Picky").address)})


class Exchanges:
    """Everything on one chain. `config` is what the page needs to know about it, in the form of page/networks.json."""

    def __init__(self, l):
        self.l = l
        self.weth = self.third("WETH9")
        self.usdc = l.deploy("Coin", "USD Coin", "USDC", 6)
        self.aero = l.deploy("Coin", "Aerodrome", "AERO", 18)
        self.cake = l.deploy("Coin", "PancakeSwap Token", "CAKE", 18)
        self.wl1 = Helper(l, WL1, Interface(HELPERS["Picky"]["abi"]))
        self.liquidity = l.deploy("Liquidity")
        # Uniswap
        self.v2 = self.third("UniswapV2Factory", l.payer.address, types=["address"])
        self.v3 = self.third("UniswapV3Factory")
        self.quoter = self.third("QuoterV2", self.v3.address, self.weth.address, types=["address", "address"])
        # Uniswap v4: the pool manager, the helper that Uniswap's own tests add liquidity with, and the quoter
        self.manager = self.third("PoolManager", l.payer.address, types=["address"])
        self.modify = self.third("PoolModifyLiquidityTest", self.manager.address, types=["address"])
        self.v4quoter = self.third("V4Quoter", self.manager.address, types=["address"])
        self.uni = self.third("UniversalRouter", (A.ZERO, self.weth.address, self.v2.address, self.v3.address, PAIR_HASH, POOL_HASH, self.manager.address, A.ZERO, A.ZERO, A.ZERO, A.ZERO),
                              types=["(address,address,address,address,bytes32,bytes32,address,address,address,address,address)"])
        # PancakeSwap: its v3 pools come from a deployer of their own, as on BNB Chain; its v2 pairs keep 0.25%
        self.pv2 = self.third("PancakeV2Factory", l.payer.address, types=["address"])
        self.pv2_hash = self.pv2.call("INIT_CODE_PAIR_HASH")
        self.pdeployer = self.third("PancakeV3PoolDeployer")
        self.pfactory = self.third("PancakeV3Factory", self.pdeployer.address, types=["address"])
        self.pdeployer.send("setFactoryAddress", self.pfactory.address)
        self.pquoter = self.third("PancakeQuoterV2", self.pdeployer.address, self.pfactory.address, self.weth.address, types=["address"] * 3)
        self.pancake = self.third("PancakeRouter", (A.ZERO, self.weth.address, self.pv2.address, self.pfactory.address, self.pdeployer.address, self.pv2_hash, PANCAKE_POOL_HASH, *[A.ZERO] * 8),
                                  types=["(address,address,address,address,address,bytes32,bytes32,address,address,address,address,address,address,address,address)"])
        # Aerodrome: pools, three factories of concentrated pools as on Base, the quoter of Base and the router
        pool = self.third("AerodromePool")
        self.pools = self.third("AerodromePoolFactory", pool.address, types=["address"])
        self.voter = l.deploy("Voter")
        self.cl = []
        for n in range(3):
            impl = self.third("CLPool", salt=b"%d" % n)
            self.cl.append((self.third("CLFactory", self.voter.address, self.voter.address, impl.address, types=["address", "address", "address"], salt=b"%d" % n), CLONE(impl.address)))
        (f1, h1), (f2, h2), (f3, h3) = self.cl
        self.mixed = self.third("MixedRouteQuoterV3", f3.address, f2.address, f1.address, self.pools.address, self.weth.address, types=["address"] * 5)
        self.aerodrome = self.third("VelodromeRouter", (A.ZERO, self.weth.address, self.v2.address, self.v3.address, PAIR_HASH, POOL_HASH, A.ZERO, self.pools.address, f1.address,
                                                        CLONE(pool.address), h1, f2.address, h2, f3.address, h3),
                                    types=["(address,address,address,address,bytes32,bytes32,address,address,address,bytes32,bytes32,address,bytes32,address,bytes32)"])

    def third(self, name, *args, types=(), salt=b""):
        art = SWAPS[name]
        at = self.l.put(to_bytes(art["bytecode"]) + encode(types, args), keccak256(name.encode() + salt + encode(types, args)))
        return Helper(self.l, at, Interface(art["abi"]))

    # ---- liquidity

    def fund(self, to, token, n):
        if token is self.weth:
            self.weth.send("deposit", value=n)
            self.weth.send("transfer", to, n)
        else:
            token.send("mint", to, n)

    def v3_pool(self, a, b, fee, price, much):
        """A pool of Uniswap v3 over the whole range, where 1 whole a is worth `price` whole b. `much` is how many whole a it holds."""
        self.v3.send("createPool", a.address, b.address, fee)
        at = self.v3.call("getPool", a.address, b.address, fee)
        p = Helper(self.l, at, Interface(UNI_POOL))
        p.send("initialize", self.sqrt_price(a, b, price))
        self.mint(p, {500: 10, 3000: 60, 10000: 200, 100: 1}[fee], a, much)
        return p

    def cl_pool(self, factory, a, b, spacing, price, much):
        """The same for a concentrated pool of Aerodrome, in one of the three factories."""
        f = self.cl[factory][0]
        f.send("createPool", a.address, b.address, spacing, self.sqrt_price(a, b, price))
        p = Helper(self.l, f.call("getPool", a.address, b.address, spacing), Interface(UNI_POOL))
        self.mint(p, spacing, a, much)
        return p

    def pancake_pool(self, a, b, fee, price, much):
        """The same for a v3 pool of PancakeSwap."""
        self.pfactory.send("createPool", a.address, b.address, fee)
        p = Helper(self.l, self.pfactory.call("getPool", a.address, b.address, fee), Interface(UNI_POOL))
        p.send("initialize", self.sqrt_price(a, b, price))
        self.mint(p, {100: 1, 500: 10, 2500: 50, 10000: 200}[fee], a, much)
        return p

    def v4_pool(self, a, b, fee, spacing, price, much):
        """A pool of Uniswap v4 without hooks over the whole range, where 1 whole a is worth `price` whole b. None is the coin itself. `much` is how many whole a it holds."""
        at = lambda t: A.ZERO if t is None else t.address
        places = lambda t: 18 if t is None else self.decimals(t)
        c0, c1 = sorted((at(a), at(b)), key=lambda x: int(x, 16))
        raw = price * 10 ** places(b) / 10 ** places(a)
        if at(a) != c0:
            raw = 1 / raw
        sqrt = int(math.sqrt(raw) * 2 ** 96)
        key = (c0, c1, fee, spacing, A.ZERO)
        self.manager.send("initialize", key, sqrt)
        units = much * 10 ** places(a)
        liquidity = int(units * sqrt / 2 ** 96 if at(a) == c0 else units / (sqrt / 2 ** 96))
        for t in (a, b):
            if t is not None:
                self.fund(self.l.payer.address, t, 10 ** 30 if t is not self.weth else 50_000 * COIN)
                t.send("approve", self.modify.address, 2 ** 256 - 1)
        coins = int((units if a is None else much * price * 10 ** 18) * 1.02) if None in (a, b) else 0
        top = MAX_TICK // spacing * spacing
        self.modify.send("modifyLiquidity", key, (-top, top, liquidity, bytes(32)), b"", value=coins)
        return key

    def mint(self, p, spacing, a, much):
        token0 = p.call("token0")
        top = MAX_TICK // spacing * spacing
        sqrt = p.call("slot0") / 2 ** 96                                          # sqrt of token1 per token0, in base units
        units = much * 10 ** self.decimals(a)
        liquidity = int(units * sqrt if checksum(token0) == a.address else units / sqrt)
        for t in (self.usdc, self.aero, self.weth, self.cake):
            self.fund(self.liquidity.address, t, 10 ** 30 if t is not self.weth else 50_000 * COIN)
        self.liquidity.send("add", p.address, -top, top, liquidity)

    def v2_pair(self, a, b, price, much, factory=None):
        factory = factory or self.v2
        factory.send("createPair", a.address, b.address)
        at = factory.call("getPair", a.address, b.address)
        self.fund(at, a, much * 10 ** self.decimals(a))
        self.fund(at, b, int(much * price * 10 ** self.decimals(b)))
        Helper(self.l, at, Interface(PAIR)).send("mint", self.l.payer.address)
        return at

    def aero_pool(self, a, b, stable, price, much):
        self.pools.send("createPool", a.address, b.address, stable)
        at = self.pools.call("getPool", a.address, b.address, stable)
        self.fund(at, a, much * 10 ** self.decimals(a))
        self.fund(at, b, int(much * price * 10 ** self.decimals(b)))
        Helper(self.l, at, Interface(PAIR)).send("mint", self.l.payer.address)
        return at

    def decimals(self, t):
        return 18 if t is self.weth else t.call("decimals")

    def sqrt_price(self, a, b, price):
        """sqrtPriceX96 where 1 whole a is worth `price` whole b."""
        raw = price * 10 ** self.decimals(b) / 10 ** self.decimals(a)               # b units per a unit
        if int(a.address, 16) > int(b.address, 16):
            raw = 1 / raw
        return int(math.sqrt(raw) * 2 ** 96)

    def config(self, uniswap=True, aerodrome=True, tiers=(500, 3000), spacings=(100, 200), v4=False, pancake=False):
        """What page/networks.json says about swaps on Base, with the addresses of this chain. Uniswap v4 and PancakeSwap only where a test asks for them, so that
        the others find the pools that they were written for."""
        venues = []
        if uniswap:
            venues.append({"name": "Uniswap", "kind": "uniswap", "router": self.uni.address, **({"v4": {"manager": self.manager.address, "quoter": self.v4quoter.address, "pools": [[500, 10], [3000, 60]]}} if v4 else {}),
                           "v3": {"factory": self.v3.address, "quoter": self.quoter.address, "fees": list(tiers)}, "v2": {"factory": self.v2.address, "hash": "0x" + PAIR_HASH.hex()}})
        if pancake:
            venues.append({"name": "PancakeSwap", "kind": "pancake", "router": self.pancake.address, "v3": {"quoter": self.pquoter.address, "fees": [500, 2500]},
                           "v2": {"factory": self.pv2.address, "hash": "0x" + self.pv2_hash.hex()}})
        if aerodrome:
            venues.append({"name": "Aerodrome", "kind": "aerodrome", "router": self.aerodrome.address, "quoter": self.mixed.address, "pools": self.pools.address,
                           "factories": [0, 1048576, 524288], "spacings": list(spacings)})
        return {"wrapped": self.weth.address, "tokens": [["USDC", self.usdc.address, 6], ["AERO", self.aero.address, 18], ["WETH", self.weth.address, 18], ["CAKE", self.cake.address, 18]], "venues": venues}


PAIR_HASH = bytes.fromhex("96e8ac4277198ff8b6f785478aa9a39f403cb768dd02cbee326c3e7da348845f")
POOL_HASH = bytes.fromhex("e34f199b19b2b4f47f68442619d555527d244f78a3297ea89325f843f87b8b54")
PANCAKE_POOL_HASH = bytes.fromhex("6ce8eb472fa82df5469c6ab6d485f17c3ad13c8cd7af59b3d4a8026c5ce0f7e2")
UNI_POOL = [{"type": "function", "name": n, "stateMutability": "nonpayable", "inputs": [{"name": f"a{i}", "type": t} for i, t in enumerate(ins)], "outputs": [{"name": f"o{i}", "type": t} for i, t in enumerate(outs)]}
            for n, ins, outs in (("initialize", ["uint160"], []), ("token0", [], ["address"]), ("token1", [], ["address"]),
                                 ("slot0", [], ["uint160"]), ("liquidity", [], ["uint128"]))]
PAIR = [{"type": "function", "name": "mint", "stateMutability": "nonpayable", "inputs": [{"name": "to", "type": "address"}], "outputs": [{"name": "l", "type": "uint256"}]},
        {"type": "function", "name": "getReserves", "stateMutability": "view", "inputs": [], "outputs": [{"name": "a", "type": "uint112"}, {"name": "b", "type": "uint112"}, {"name": "c", "type": "uint32"}]}]


@functools.lru_cache(None)
def exchanges():
    """One chain with all exchanges and some pools: ETH for 3,000 USDC at Uniswap v3 (0.05%) and Aerodrome (tick spacing 100, a little cheaper),
    AERO for 1.5 USDC in Aerodrome's pool and its newest factory, AERO for 0.0005 ETH in a pair of Uniswap v2. Uniswap v4 holds the coin itself: ETH for
    3,010 USDC (0.05%) and AERO for 0.00052 ETH (0.3%). PancakeSwap: ETH for 2,995 USDC (0.05%) and CAKE for 2 USDC (0.25%) in v3 pools, and CAKE for
    0.0007 ETH in a v2 pair. The service fee is 0.1% or 1 wL1, as the creator set it."""
    x = Exchanges(chain())
    set_fee(x.l, SHOP, 10, WL1, COIN)
    x.l.later(86400 + 5)
    x.v3_pool(x.weth, x.usdc, 500, 3000, 400)
    x.cl_pool(0, x.weth, x.usdc, 100, 3005, 200)
    x.aero_pool(x.aero, x.usdc, False, 1.5, 1_000_000)
    x.cl_pool(2, x.aero, x.usdc, 200, 1.49, 300_000)
    x.v2_pair(x.aero, x.weth, 0.0005, 400_000)
    x.v4_pool(None, x.usdc, 500, 10, 3010, 300)
    x.v4_pool(x.aero, None, 3000, 60, 0.00052, 400_000)
    x.pancake_pool(x.weth, x.usdc, 500, 2995, 200)
    x.pancake_pool(x.cake, x.usdc, 2500, 2.0, 500_000)
    x.v2_pair(x.cake, x.weth, 0.0007, 300_000, factory=x.pv2)
    return x
