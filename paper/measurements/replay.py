# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The first account that was opened on GenesisL1 and its first payment once more, on a local chain with the same number and with the same data. Both have to take the same gas there,
and the account has to be left with the same balance. The two transactions are in results/genesisl1.json, as the explorer gl1x.com shows them.
usage: ANVIL=/path/to/anvil replay.py. Writes results/replay.json. Takes a few seconds"""
import datetime, json, os, subprocess, sys, time, urllib.request
from meter import N, RESULTS

real = json.load(open(RESULTS / "genesisl1.json", encoding="utf-8")); at = N.Installation(real["creator"]); PORT, said = 28545, {}


def ask(method, *params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    answer = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}", body, {"Content-Type": "application/json"}), timeout=60))
    if "error" in answer: sys.exit(f"{method}: {answer['error']}")
    return answer["result"]


def send(who, to, data, value=0, limit=20_000_000, most=2 * real["base fee"], tip=0, when=None):
    """The chain takes the transaction from this account without its key."""
    ask("anvil_impersonateAccount", who); ask("anvil_setBalance", who, hex(10 ** 21)); ask("anvil_setNextBlockBaseFeePerGas", hex(real["base fee"]))
    number = ask("eth_sendTransaction", {"from": who, **({"to": to} if to else {}), "data": data, "value": hex(value), "gas": hex(limit), "maxFeePerGas": hex(most), "maxPriorityFeePerGas": hex(tip)})
    if when: ask("evm_setNextBlockTimestamp", int(datetime.datetime.fromisoformat(when.replace("Z", "+00:00")).timestamp()))
    ask("evm_mine"); receipt = ask("eth_getTransactionReceipt", number)
    if receipt["status"] != "0x1": sys.exit("It failed here")
    return int(receipt["gasUsed"], 16), receipt["logs"]


for rules in ("shanghai", "cancun", "osaka"):
    chain = subprocess.Popen([os.environ["ANVIL"], "--chain-id", str(real["chain"]), "--hardfork", rules, "--port", str(PORT), "--silent", "--no-mining", "--timestamp", "1798100000", "--gas-limit", "100000000"])
    try:
        for _ in range(100):
            try: ask("eth_chainId"); break
            except OSError: time.sleep(.1)
        send(real["creator"], None, "0x" + N.DEPLOYER_INIT.hex()); send(real["creator"], at.deployer, "0x" + bytes(32).hex() + at.init.hex()); seen = {}
        for x in real["transactions"]:
            if x["to"] == real["account"]:
                ask("anvil_setBalance", real["account"], hex(real["balance before the payment"])); ask("anvil_setBalance", real["receiver of the payment"], hex(10 ** 18))    # it had coins. Coins for an empty address take 25,000 gas more
            seen[x["what"]], logs = send(x["from"], x["to"], x["data"], x["value"], x["gas limit"], x["maxFeePerGas"], x["maxPriorityFeePerGas"], x["time"])
            assert seen[x["what"]] == x["gas used"], f"{x['what']}: {seen[x['what']]:,} here, {x['gas used']:,} on GenesisL1"
        back, left = int(logs[-1]["data"], 16), int(ask("eth_getBalance", real["account"], "latest"), 16)
        assert (back, left) == (real["paid back to the sender"], real["balance after the payment"]), (back, left)
        said[rules] = {**seen, "paid back to the sender": back, "balance after the payment": left}; print(rules, said[rules])
    finally: chain.kill(); chain.wait()
(RESULTS / "replay.json").write_text(json.dumps({"on a local chain, under the rules of": said}, indent=1) + "\n", encoding="utf-8")
