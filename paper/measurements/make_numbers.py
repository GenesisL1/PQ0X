# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Every number of the paper that comes out of a measurement, the table of the real networks, and the data of its figures, out of the files in results/.
usage: make_numbers.py FOLDER. It writes FOLDER/numbers.tex and FOLDER/data/*.csv
It works out the hashes of the contract, the number of the tests and the places where it is installed once more, from the source code around this folder, and stops if the results are about something else."""
import csv, json, pathlib, statistics as st, sys
from release import facts
here = pathlib.Path(__file__).resolve().parent / "results"; source = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else here.parents[2]; tex = pathlib.Path(sys.argv[1]); (tex / "data").mkdir(parents=True, exist_ok=True)
rows = [{k: int(v) for k, v in r.items()} for r in csv.DictReader(open(here / "signatures.csv"))]
assert [r["n"] for r in rows] == list(range(1000)) and all(sum(r[f"layer{i}"] for i in range(7)) == r["steps"] for r in rows)
S = [r["steps"] for r in rows]
exact = {int(k): v for k, v in json.load(open(here / "steps.json")).items()}
M = sum(k * v for k, v in exact.items()); assert abs(sum(exact.values()) - 1) < 1e-9 and round(M, 2) == 1869.86
out = {}
def put(name, value): assert name.isalpha() and name not in out; out[name] = value
def big(x): return f"{round(x):,}".replace(",", "{,}")
def fit(y):
    mx, my = st.mean(S), st.mean(y); b = sum((a - mx) * (c - my) for a, c in zip(S, y)) / sum((a - mx) ** 2 for a in S); a0 = my - b * mx
    res = [c - a0 - b * a for a, c in zip(S, y)]
    return a0, b, 1 - sum(e * e for e in res) / sum((c - my) ** 2 for c in y), st.stdev(res)
at = {}
for name, key in (("pq", "pq0x"), ("glaux", "glaux"), ("qloak", "qloak"), ("sobol", "sobol")):
    y = [r[key] for r in rows]; a, b, r2, se = fit(y); at[name] = a + b * M
    put(name + "A", big(a)); put(name + "B", f"{b:.2f}"); put(name + "Mean", big(at[name]))
    if name == "pq": put("pqR", f"{r2:.3f}"); put("pqRes", big(se)); put("pqMin", big(min(y))); put("pqMax", big(max(y)))
    put(name + "Sample", big(st.mean(y))); put(name + "Error", big(st.stdev(y) / len(y) ** .5))
    print(f"{name:6} {a:,.0f} + {b:.2f} S, R2 {r2:.4f}, rest {se:,.0f}, at {M:.2f}: {at[name]:,.0f}; sample mean {st.mean(y):,.0f}, sd {st.stdev(y):,.0f}, {min(y):,} to {max(y):,}")
least = 10 ** 9
for name in ("glaux", "qloak", "sobol"):
    put("less" + name.capitalize(), f"{100 * (1 - at['pq'] / at[name]):.1f}"); put("more" + name.capitalize(), f"{100 * (at[name] / at['pq'] - 1):.1f}")
    d = [r[name] - r["pq0x"] for r in rows]; assert min(d) > 0          # for every one of the signatures
    put("diff" + name.capitalize(), big(st.mean(d))); put("diffError" + name.capitalize(), big(st.stdev(d) / len(d) ** .5)); least = min(least, *d)
    d = [100 * (1 - r["pq0x"] / r[name]) for r in rows]; print(f"PQ0X takes {min(d):.1f}% to {max(d):.1f}% less than {name} for the same signature")
put("leastDiff", big(least))
# the same checks in a second EVM, our builds against the ones of the authors, and the contract with one check changed at a time
second, own = json.load(open(here / "second_evm.json")), json.load(open(here / "own_builds.json")); assert second["signatures"] == 1000 and len(set(second["gas for the call itself"].values())) == 1
(glaux_less, full), *_ = [(-int(k), v) for k, v in own["glaux"]["their gas minus ours"].items() if v > 100]; put("glauxOwn", str(glaux_less)); put("glauxOwnFull", str(full)); put("glauxOwnAll", str(own["glaux"]["inputs"])); put("qloakOwn", str(own["qloak"]["ours"] - own["qloak"]["theirs"]))
changed = list(csv.DictReader(open(here / "mutations.csv"))); quiet = [r["why it does not matter"] for r in changed if not r["noticed by"]]; assert all(quiet) and not any(r["why it does not matter"] for r in changed if r["noticed by"])
why = {name: sum(q.startswith(start) for q in quiet) for name, start in (("mutSecond", "a second check does the same"), ("mutNever", "cannot occur"), ("mutCost", "only the cost"), ("mutLater", "matters only under"))}; assert sum(why.values()) == len(quiet) and why.pop("mutLater") == 1
put("mutAll", big(len(changed))); put("mutMissed", str(len(quiet))); put("mutSeen", big(len(changed) - len(quiet)))
for name, n in why.items(): put(name, str(n))
release = json.load(open(here / "release.json")); put("testCount", str(release["tests"])); put("releaseName", release["version"].replace("-", "~"))
for name, what in (("creationHash", "PQ0X, the code that creates it"), ("checkerHash", "the checker, its code on chain")): value = release["Keccak-256"][what]; assert len(bytes.fromhex(value)) == 32; put(name, value)
now = facts(source); assert now == release, f"results/release.json is not about this source code: {now}"
for f in ("proofs.json", "present.json", "altered.json"): assert json.load(open(here / f))["src/PQ0X.sol"] == release["SHA-256"]["src/PQ0X.sol"], f"{f} is about another contract"
heard = json.load(open(here / "inputs.json")); assert (heard["signatures"], heard["changed by one bit"]) == (1000, 50); put("inputsHashes", big(heard["hashes"])); put("proofCount", str(json.load(open(here / "proofs.json"))["statements"]))
put("sampleMean", f"{st.mean(S):,.1f}".replace(",", "{,}")); put("sampleSd", f"{st.stdev(S):.1f}")
# whole transactions: what they take without the checks of signatures, and how many checks they need
ops = json.load(open(here / "operations.json")); CHECK = round(at["pq"]); put("reserve", big(ops["reserve"]))
for name, who in (("install", "the creator, where the price is in wL1"), ("installNoPrice", "the creator, where there is no wL1"), ("installNoFee", "somebody else")): put(name, big(ops["install, by"][who]))
for name, what in (("changeFee", "the first change of the fee"), ("nameReceiver", "the first other receiver")): put(name, big(ops["the service fee, by the creator"][what]))
receipts = json.load(open(here / "operations_receipts.json"))
NAMES = {"Open the account": "open", "Open on a chain that the address does not list": "unlisted", "Send coins": "coins", "Send a token": "token", "Send a token, the gas is paid back": "tokenBack", "Send coins, the gas is paid back": "coinsBack",
         "Send coins from a guarded account": "high", "Freeze": "freeze", "Unfreeze, all keys stay": "unfreeze", "Set a new daily key": "daily", "Replace the signature checker": "checker", "Change the service fee": "change", "Pass the service fee on": "pass"}
for long, name in NAMES.items():
    r = ops["rows"][long]; put(name + "Rest", big(r["rest"])); put(name + "Gas", big(r["rest"] + r["checks"] * CHECK))
    used = [x["gas used"] for x in receipts if x["operation"] == long]; assert len(used) == 3 and round(st.mean(x["rest"] for x in receipts if x["operation"] == long)) == round(r["rest"]); put(name + "Seen", big(st.mean(used)))
    print(f"{long}: {r['checks']} checks, {r['rest']:,.0f} + checks = {r['rest'] + r['checks'] * CHECK:,.0f}; observed {st.mean(used):,.0f} ({min(used):,} to {max(used):,})")
# exchanges of tokens
swaps = json.load(open(here / "swaps.json")); SWAPS = {"Uniswap v2, one pair": "swVtwo", "Uniswap v3, one pool": "swVthree", "Uniswap v3, one pool, the price as the fee": "swPrice", "Uniswap v3, one pool, level High": "swHigh", "Uniswap v4, one pool": "swVfour",
         "Uniswap v4, two pools": "swVfourTwo", "PancakeSwap v3, two pools": "swPancake", "Aerodrome, one concentrated pool": "swAero", "Aerodrome, a volatile pool and a concentrated one": "swAeroMixed", "Aerodrome, two concentrated pools": "swAeroTwo"}
assert set(SWAPS) == set(swaps)
for long, name in SWAPS.items():
    r = swaps[long]; used = [x["gas used"] for x in r["transactions"]]; assert len(used) == 3 and {x["route"] for x in r["transactions"]} == {r["route"]} and r["checks"] == (2 if name == "swHigh" else 1); put(name + "Rest", big(r["rest"])); put(name + "Seen", big(st.mean(used))); put(name + "Gas", big(r["rest"] + r["checks"] * CHECK))
    print(f"{long}: {r['rest']:,.0f} + checks = {r['rest'] + r['checks'] * CHECK:,.0f}; observed {st.mean(used):,.0f} ({min(used):,} to {max(used):,})")
own = [int(r["pq0x"]) for r in csv.DictReader(open(here / "signatures.csv"))]; put("pqFarBelow", str(sum(x < .95 * CHECK for x in own))); put("pqFarAbove", str(sum(x > 1.05 * CHECK for x in own)))
put("pqBelowMost", f"{100 * (1 - min(own) / CHECK):.0f}"); put("pqAboveMost", f"{100 * (max(own) / CHECK - 1):.0f}")
plain = ops["rows"]["Send a token, the gas is paid back"]["rest"]; more = [r["rest"] - plain for name, r in swaps.items() if r["checks"] == 1]; put("swLeastExtra", big(round(min(more), -3))); put("swMostExtra", big(round(max(more), -3)))
put("swHighExtra", big(round(swaps["Uniswap v3, one pool, level High"]["rest"] - swaps["Uniswap v3, one pool"]["rest"] + CHECK, -3))); put("swOneCheck", {9: "nine"}[len(more)])
coins = ops["rows"]["Send coins"]["rest"] + CHECK
put("coinsRound", big(round(coins, -4))); put("coinsBackRound", big(round(ops["rows"]["Send coins, the gas is paid back"]["rest"] + CHECK, -4))); put("backExtra", big(round(ops["rows"]["Send coins, the gas is paid back"]["rest"] - ops["rows"]["Send coins"]["rest"], -3)))
put("feeExtra", big(round(ops["rows"]["Send coins, with a service fee"]["rest"] - ops["rows"]["Send coins"]["rest"], -3)))
put("priceExtra", big(round(ops["rows"]["Send a token, paying the price instead of the share"]["rest"] - ops["rows"]["Send a token"]["rest"], -3)))
put("approveExtra", big(round(json.load(open(here / "approvals.json"))["the check"], -2)))
put("timesTransfer", f"{coins / 21000:.0f}"); put("coinsPrice", f"{coins * 56.25e-9:.3f}")
# the nodes of real networks: which tokens they had, and their gas less the gas of the same calls on a local chain
nodes = json.load(open(here / "networks.json"))["networks"]; COLUMNS = ("install", "open", "first payment", "coins with the share"); ORDER = [8453, 1, 56, 137, 42161, 10, 43114, 4663, 143, 5042, 29, 11155111]
nodes.sort(key=lambda x: ORDER.index(x["id"])); assert [x["id"] for x in nodes] == ORDER
WLONE = {"0xE6522A891702Cd2E8CC2A5182638c9DA1DD44B22", "0xb7eD2A9fcEeB07eA8a933a9227bA3d7D0C534b85", "0x48b14dC92A5EedC83270046FAfE4Ab0044e33F4E"}
count = lambda n: {1: "One", 2: "Two", 8: "Eight"}[n]
named = lambda x, long=True: {"Avalanche C-Chain": "Avalanche", "Sepolia (test network)": "Sepolia, with Ethereum's coming rules" if long else "Sepolia"}.get(x["name"], x["name"])
inarow = lambda names: ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
free = [x for x in nodes if x["id"] == 29]      # no service fee there, by the contract
kinds = {"nodesBoth": lambda t: len(t) == 2 and len(t & WLONE) == 1, "nodesWlone": lambda t: len(t) == 1 and t <= WLONE, "nodesUsdc": lambda t: len(t) == 1 and not t & WLONE}
for name, test in kinds.items():
    these = [named(x, False) for x in nodes if x not in free and test(set(x["tokens"]))]; put(name, inarow(these)); put(name + "Count", count(len(these)))
assert sum(len([x for x in nodes if x not in free and test(set(x["tokens"]))]) for test in kinds.values()) + len(free) == 12
groups = {}
for x in nodes: groups.setdefault(tuple(x["gas"][c] - x["gas on a local chain"][c] for c in COLUMNS), []).append(x)
same = groups[(0, 0, 0, 0)]; put("nodesSame", inarow([named(x) for x in same])); signed = lambda n: ("$-$" if n < 0 else "") + big(abs(n))
put("nodesRows", " ".join(" & ".join([count(len(g)) + " networks\\textsuperscript{a}" if g is same else ", ".join(named(x) + ("\\textsuperscript{b}" if x in free else "") for x in g), *map(signed, d)]) + r"\\" for d, g in sorted(groups.items(), key=lambda i: sum(map(abs, i[0])))))
print("nodes:", {tuple(d): [x["name"] for x in g] for d, g in groups.items()})
# the same calls on local chains with the contract as it is. Opening and installing have no signature in them, so there the difference is the contract's
present = {x["id"]: x for x in json.load(open(here / "present.json"))["networks"]}; assert set(present) == set(ORDER)
for name, what, which in (("newerInstall", "install", lambda x: x["id"] != 29), ("newerInstallFree", "install", lambda x: x["id"] == 29), ("newerOpen", "open", lambda x: True)):
    more, = {present[x["id"]]["gas on a local chain"][what] - x["gas on a local chain"][what] for x in nodes if which(x)}; put(name, big(more))
# where PQ0X is installed, and what that took. The gas on a local chain is the one of the same installation there: by the creator, with a price in wL1, and on GenesisL1 without a fee
home, listed = json.load(open(here / "installed.json")), json.load(open(source / "page/installations.json")); explorer = {x["id"]: x["explorer"] for x in json.load(open(source / "page/networks.json"))}
assert listed == {"creator": home["creator"], "networks": [{k: x[k] for k in ("id", "block", "transaction")} for x in home["networks"]]} and len(home["networks"]) == 12
by, NOTE, DATA, lines, more = ops["install, by"], {42161: "a", 4663: "a", 143: "b", 11155111: "c"}, "of it for publishing the data on Ethereum", [], []
for x in home["networks"]:
    extra = x["gas"] - x.get(DATA, 0) - by["somebody else" if x["id"] == 29 else "the creator, where the price is in wL1"]
    if x["id"] not in (29, 143, 11155111): more.append(extra)
    note = f"\\textsuperscript{{{NOTE[x['id']]}}}" if x["id"] in NOTE else ""; name = {11155111: "Sepolia"}.get(x["id"], x["name"])
    lines.append(f"{name} & {big(x['block'])} & \\href{{{explorer[x['id']]}/tx/{x['transaction']}}}{{\\code{{{x['transaction'][:10]}\\ldots {x['transaction'][-6:]}}}}} & {big(x['gas'])}{note} & {big(extra) if x['id'] not in (143, 11155111) else '--'}\\\\")
    print(f"installed: {x['name']}, {x['gas']:,} gas, {extra:,} more than on a local chain")
assert home["networks"][0]["id"] == 29 and home["networks"][0]["gas"] == by["somebody else"] and [x["id"] for x in home["networks"] if "passing the service fee on" not in x] == [29]
put("installedRows", " ".join(lines)); put("installedLeast", big(min(more))); put("installedMost", big(max(more))); put("installedData", " and ".join(big(x[DATA]) for x in home["networks"] if DATA in x))
put("creatorAddress", home["creator"]); put("kernelAddress", home["PQ0X"]); put("checkerAddress", home["the checker"]); put("kernelHash", home["Keccak-256 of the code"]["PQ0X"][2:])
sepolia, = [x["gas"] for x in home["networks"] if x["id"] == 11155111]; put("installedSepolia", f"{sepolia / by['the creator, where there is no wL1']:.1f}")
# the first account on GenesisL1 and its first payment, there and on a local chain
real, again = json.load(open(here / "genesisl1.json")), json.load(open(here / "replay.json"))["on a local chain, under the rules of"]
for name, x in zip(("openReal", "payReal"), real["transactions"]):
    assert {said[x["what"]] for said in again.values()} == {x["gas used"]}; put(name, big(x["gas used"])); put(name + "Link", f"\\href{{{explorer[29]}/tx/{x['transaction']}}}{{\\code{{{x['transaction'][:10]}\\ldots {x['transaction'][-6:]}}}}}")
assert {(said["paid back to the sender"], said["balance after the payment"]) for said in again.values()} == {(real["paid back to the sender"], real["balance after the payment"])} and len(again) == 3
# how long it takes, in seconds
speed = json.load(open(here / "speed.json"))
for name, where, what in (("signPage", "page", "sign"), ("signProgram", "program", "sign"), ("keyPage", "page", "keygen"), ("scryptPage", "page", "scrypt")): put(name, f"{st.median(speed[where][what]) / 1000:.1f}")
put("checkPage", f"{st.median(speed['page']['verify']):.1f}"); put("scryptMs", f"{st.median(speed['page']['scrypt']):.1f}"); print("speed", speed["processor"], speed["chrome"], speed["python"], {w: {k: round(st.median(v), 1) for k, v in speed[w].items()} for w in ("page", "program")})
(tex / "numbers.tex").write_text("% made by measurements/make_numbers.py\n" + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in out.items()))
# the figure: classes of 45 steps
W, LO, HI = 45, 1590, 2250; edges = list(range(LO, HI + 1, W))
share = lambda d: [sum(v for s, v in d if a <= s < a + W) for a in edges[:-1]]
sample, model = share([(s, 1 / len(S)) for s in S]), share(exact.items()); assert min(S) >= LO and max(S) < HI
(tex / "data/hist.csv").write_text("s,share\n" + "".join(f"{a},{v:.4f}\n" for a, v in zip(edges, sample + [0])))
(tex / "data/model.csv").write_text("s,model\n" + "".join(f"{a + W / 2:g},{v:.5f}\n" for a, v in zip(edges, model)))
(tex / "data/points.csv").write_text("s,pq,glaux,qloak,sobol\n" + "".join(f"{r['steps']}," + ",".join(f"{r[k] / 1000:.3f}" for k in ("pq0x", "glaux", "qloak", "sobol")) + "\n" for r in rows[::4]))
