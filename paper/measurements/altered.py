# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""One of the altered contracts of results/mutations.csv again: makes it out of the source code around this folder, compiles it, and runs the test that noticed it. The exact changes are in results/altered.json.
usage: SOLC_0_8_26=/path/to/solc-0.8.26 python3 altered.py FOLDER NUMBER [NUMBER ...]
FOLDER is a new folder for the copies of the source code, NUMBER a row of the list, from 1 to 335. A change that no test noticed is only made and compiled, and the reason is shown."""
import csv, hashlib, json, os, pathlib, re, shutil, subprocess, sys

here, release, to = pathlib.Path(__file__).resolve().parent / "results", pathlib.Path(__file__).resolve().parents[2], pathlib.Path(sys.argv[1]).resolve()
rows, table = list(csv.DictReader(open(here / "mutations.csv", encoding="utf-8"))), json.load(open(here / "altered.json", encoding="utf-8"))
source = (release / "src/PQ0X.sol").read_bytes()
if hashlib.sha256(source).hexdigest() != table["src/PQ0X.sol"]:
    sys.exit("The source code has another src/PQ0X.sol than the one that was altered.")
where = {}                                               # in which file and class a test is
for f in sorted((release / "tests").glob("test_*.py")):
    of = None
    for line in f.read_text(encoding="utf-8").split("\n"):
        if m := re.match(r"class (\w+)", line):
            of = m[1]
        elif m := re.match(r"    def (test_\w+)", line):
            where.setdefault(m[1], f"{f.stem}.{of}.{m[1]}")
wrong = 0
for n in map(int, sys.argv[2:]):
    row = rows[n - 1]
    text, folder = source.decode("ascii"), to / str(n)
    for a, b, new in sorted(table["changes"][row["change"]], reverse=True):
        text = text[:a] + new + text[b:]
    shutil.copytree(release, folder, ignore=shutil.ignore_patterns(".git", "__pycache__", ".work", "signatures.bin"))
    (folder / "src/PQ0X.sol").write_text(text, encoding="ascii")
    subprocess.run([sys.executable, "tools/build.py"], cwd=folder, check=True, capture_output=True)
    print(f"{n}  {row['change']}")
    if not row["noticed by"]:
        print(f"    No test noticed it, {row['why it does not matter']}")
        continue
    noticed = subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", where[row["noticed by"]]], cwd=folder / "tests", capture_output=True).returncode != 0
    wrong += not noticed
    print(f"    {'Noticed' if noticed else 'NOT NOTICED'} by {where[row['noticed by']]}")
sys.exit(1 if wrong else 0)
