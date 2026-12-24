#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Everything that a release has to pass, with nothing left out.

    python3 tools/release.py              compile the contracts, build the pages and the website again, compare, and run all tests
    python3 tools/release.py --jobs 2     the same, with the files of the tests in two processes side by side
    python3 tools/release.py --versions   only say what would take part

A test that is skipped, for example because there is no browser or no anvil, is a failure here. The result goes to docs/TESTED.md, with
the version of everything that took part. This needs the packages of requirements-test.txt. tests/nist.py is separate, because it needs 69 MB of NIST's files.
"""
import argparse
import concurrent.futures
import datetime
import hashlib
import importlib.metadata
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tools")]
import build  # noqa: E402
from pq0x import PROTOCOL, __version__  # noqa: E402


def versions():
    """[(what, its version)], and what is not the one that requirements-test.txt names."""
    out, wrong = [("Python", platform.python_version()), ("System", f"{platform.system()} {platform.machine()}")], []
    for line in (ROOT / "requirements-test.txt").read_text().split():
        name, want = line.split("==")
        try:
            have = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            have = "missing"
        out.append((name, have))
        if have != want:
            wrong.append(f"{name} is {have}, and requirements-test.txt names {want}")
    out.append(("solc", build.VERSION))
    anvil = os.environ.get("ANVIL") or shutil.which("anvil")
    said = subprocess.run([anvil, "--version"], capture_output=True, text=True).stdout if anvil else ""
    out.append(("anvil", (re.search(r"\d+\.\d+\.\d+\S*", said) or ["missing"])[0]))
    if not said:
        wrong.append("there is no anvil. Set ANVIL to its path")
    try:
        import test_page
        test_page.setUpModule()
        out.append(("Chromium", test_page.BROWSER["browser"].version))
        test_page.tearDownModule()
    except (unittest.SkipTest, ImportError) as e:
        out.append(("Chromium", "missing"))
        wrong.append(str(e))
    return out, wrong


def one_file(name):
    """Run the tests of one file. The last line that this prints says what came out."""
    since, tests = time.time(), unittest.defaultTestLoader.discover(str(ROOT / "tests"), f"{name}.py")
    want, result = tests.countTestCases(), unittest.TextTestRunner(verbosity=1).run(tests)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    sys.stderr.flush()
    print(json.dumps({"tests": result.testsRun, "failed": failed, "skipped": [f"{test.id()}: {why}" for test, why in result.skipped], "good": result.wasSuccessful() and result.testsRun == want, "seconds": time.time() - since}))


def every_file(jobs):
    """{name: what came out of its tests}, for every file of tests. The ones that took longest the last time go first."""
    names, last = sorted(f.stem for f in (ROOT / "tests").glob("test_*.py")), ROOT / "docs" / "TESTED.md"
    took = {n: int(s) for n, s in re.findall(r"`tests/(\w+)\.py` \| \d+ \| (\d+)", last.read_text(encoding="utf-8"))} if last.exists() else {}

    def run(name):
        done = subprocess.run([sys.executable, "-W", "ignore", __file__, "--file", name], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        lines = done.stdout.split("\n")
        at = max((i for i, x in enumerate(lines) if x.startswith('{"tests": ')), default=None)
        out = {"tests": 0, "failed": 1, "skipped": [], "good": False, "seconds": 0} if at is None else json.loads(lines.pop(at))      # without that line it did not get to its end
        print(f"\n{name}, {out['seconds']:.0f} s\n" + "\n".join(lines), flush=True)
        return name, out
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        return dict(pool.map(run, sorted(names, key=lambda n: -took.get(n, 0))))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--versions", action="store_true", help="only say what would take part")
    p.add_argument("--jobs", type=int, default=1, help="how many files of tests run at the same time")
    p.add_argument("--file", help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.file:
        return one_file(a.file)
    only = a.versions
    took, wrong = versions()
    for name, v in took:
        print(f"{name:12} {v}")
    if wrong:
        sys.exit("\n".join(["This is no complete environment:", *wrong]))
    if only:
        return
    with tempfile.TemporaryDirectory() as folder:
        creator = "0x" + "11" * 20
        written = [] if any(ROOT.glob("PQ0X-v*-wallet.html")) else [["tools/make_page.py"]]           # the public source code comes without the pages
        for command in (["tools/build.py", "--check"], *written, ["tools/make_page.py", "--check"], ["tools/make_site.py", "--creator", creator, "--to", folder], ["tools/make_site.py", "--to", folder, "--check"]):
            print("\n$ python3 " + " ".join(command), flush=True)
            if subprocess.run([sys.executable, *command], cwd=ROOT).returncode:
                sys.exit("This has to work first.")
    files = every_file(max(1, a.jobs))
    left_out, tests, failed = [x for r in files.values() for x in r["skipped"]], sum(r["tests"] for r in files.values()), sum(r["failed"] for r in files.values())
    good = all(r["good"] and r["tests"] for r in files.values()) and not left_out and not failed
    print(f"\n{tests} tests, {failed} failed, {len(left_out)} skipped")
    pages = [(f, hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(ROOT.glob("PQ0X-v*.html"))]
    (ROOT / "docs" / "TESTED.md").write_text(
        f"# What was tested\n\nWritten by `tools/release.py` on {datetime.date.today():%d %B %Y} for PQ0X {__version__}, contract version {PROTOCOL}. **{tests} tests, {failed} failed, {len(left_out)} skipped.**"
        " The contracts, the pages and the website were built again before that and are the same, byte for byte.\n\nAll of this is the work of the author of the code, and no audit. [What else was checked](SECURITY.md#what-was-checked).\n\n"
        "| Took part | Version |\n|---|---|\n" + "".join(f"| {a} | {b} |\n" for a, b in took)
        + "\n| Tests in | Number | Seconds |\n|---|---:|---:|\n" + "".join(f"| `tests/{n}.py` | {r['tests']} | {r['seconds']:.0f} |\n" for n, r in sorted(files.items()))
        + "\n| Page | SHA-256 |\n|---|---|\n" + "".join(f"| `{f.name}` | `{h}` |\n" for f, h in pages), encoding="utf-8")
    if left_out:
        print("Skipped, so this is no release:\n" + "\n".join(left_out))
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
