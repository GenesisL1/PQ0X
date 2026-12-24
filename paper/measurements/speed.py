# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""How long keys, signatures, checks and scrypt take on this computer: in the wallet page's own JavaScript, one thread, in Chrome, and in the Python program.
Run it on a computer that does nothing else. Needs the wallet page, which tools/make_page.py makes, Playwright and Chrome or Chromium (the path in CHROME). Writes results/speed.json"""
import json, os, platform, statistics as st, time
from playwright.sync_api import sync_playwright
from meter import PQ0X, RESULTS
from pq0x import slh

ROUNDS = 50
page, = PQ0X.glob("PQ0X-v*-wallet.html")
out = {"page": {}, "program": {"keygen": [], "sign": [], "verify": []}}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROME"), args=["--no-sandbox", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
    q = b.new_page(); q.goto(page.as_uri()); q.wait_for_selector("#create")
    out["page"] = q.evaluate("""async rounds => {
      const c = core('0.15'), out = {keygen: [], sign: [], verify: [], scrypt: []}, rest = () => new Promise(r => setTimeout(r, 0)), time = async (list, f) => { const t = performance.now(), x = f(); list.push(performance.now() - t); await rest(); return x; };
      for (let i = -5; i < rounds; i++) {                                    // the first five warm the engine up
        const to = i < 0 ? {keygen: [], sign: [], verify: []} : out, k = await time(to.keygen, () => c.keygen(c.random(48))), m = c.random(32), s = await time(to.sign, () => c.sign(m, k.sk));
        if (!await time(to.verify, () => c.verify(m, s, k.pk))) throw new Error('not accepted');
      }
      for (let i = 0; i < 10; i++) await time(out.scrypt, () => c.scrypt(c.random(20), c.random(32), 1 << 17, 64));
      return out; }""", ROUNDS)
    out["chrome"] = b.version; b.close()
for _ in range(ROUNDS):
    def timed(name, f):
        t = time.perf_counter(); x = f(); out["program"][name].append(1000 * (time.perf_counter() - t)); return x
    pk, sk = timed("keygen", lambda: slh.keygen(os.urandom(48))); m = os.urandom(32)
    s = timed("sign", lambda: slh.sign(m, sk, workers=1)); assert timed("verify", lambda: slh.verify(m, s, pk))
out["python"] = platform.python_version()
out["processor"] = next((l.split(":")[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), platform.processor())
(RESULTS / "speed.json").write_text(json.dumps(out))
print(out["processor"], "| Chrome", out["chrome"], "| Python", out["python"])
for where in ("page", "program"):
    for k, v in out[where].items(): print(f"{where:8} {k:7} {len(v):3} times, median {st.median(v):8.1f} ms, {min(v):.1f} to {max(v):.1f}")
