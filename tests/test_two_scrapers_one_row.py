"""The box primary scraper (scripts/box_scrape.py) and the GitHub scrape workflow
(.github/workflows/scrape.yml) both run scrape.py, which upserts by date. This test runs
both, in both orders, on the same date in a throwaway git repo and checks that
data/readings.csv and site/data/daily.csv end with exactly one row for that date.

scrape.py runs with --file (a saved Xcel response), so the test needs no network.
Run: python3 tests/test_two_scrapers_one_row.py
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FIX = os.path.join(ROOT, "qa", "fixtures")
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" " + detail if detail else ""))
    if not ok:
        failures.append(name)


def workflow_scrape_command():
    """The scrape command the GitHub workflow runs, read from scrape.yml."""
    text = open(os.path.join(ROOT, ".github", "workflows", "scrape.yml")).read()
    m = re.search(r"run:\s*(python3 scrape\.py)\s*$", text, re.M)
    return m.group(1) if m else None


def box_scrape_command():
    """The scrape command scripts/box_scrape.py runs, read from its source."""
    text = open(os.path.join(ROOT, "scripts", "box_scrape.py")).read()
    m = re.search(r'run\(\["python3", "(scrape\.py)"\]', text)
    return "python3 " + m.group(1) if m else None


def make_repo():
    tmp = tempfile.mkdtemp()
    for rel in ["scrape.py", "scripts/build_site_data.py", "data/readings.csv",
                "data/history.csv", "data/xcel_transcribed.csv"]:
        dst = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel), dst)
    os.makedirs(os.path.join(tmp, "data", "raw", "xcel"), exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
    return tmp


def run_path(repo, command, fixture):
    cmd = command.split() + ["--file", os.path.join(FIX, fixture)]
    p = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    b = subprocess.run(["python3", "scripts/build_site_data.py"], cwd=repo, capture_output=True, text=True)
    return p.returncode == 0 and b.returncode == 0, (p.stdout + p.stderr).strip().replace("\n", " / ")


def rows_for(repo, rel, date):
    with open(os.path.join(repo, rel), newline="") as f:
        return [r for r in csv.DictReader(f) if r["date"] == date]


gh = workflow_scrape_command()
box = box_scrape_command()
check("workflow runs scrape.py", gh == "python3 scrape.py", str(gh))
check("box primary runs scrape.py", box == "python3 scrape.py", str(box))

for first_name, first, second_name, second in [("GitHub", gh, "box", box), ("box", box, "GitHub", gh)]:
    repo = make_repo()
    ok1, out1 = run_path(repo, first, "xcel_next_day.json")
    ok2, out2 = run_path(repo, second, "xcel_next_day.json")
    import json
    sys.path.insert(0, ROOT)
    import scrape  # noqa: E402  (the copied one is identical)
    with open(os.path.join(FIX, "xcel_next_day.json")) as f:
        date = scrape.parse_cms(scrape.unwrap(json.load(f)))["date"]
    r = rows_for(repo, "data/readings.csv", date)
    d = rows_for(repo, "site/data/daily.csv", date)
    check("%s then %s, same date %s: one row in readings.csv" % (first_name, second_name, date),
          ok1 and ok2 and len(r) == 1, "rows=%d; %s; %s" % (len(r), out1[-80:], out2[-80:]))
    check("%s then %s, same date %s: one row in daily.csv" % (first_name, second_name, date),
          len(d) == 1, "rows=%d" % len(d))
    # Xcel revises that date; the other path picks up the revision: still one row, new numbers.
    ok3, out3 = run_path(repo, first, "xcel_revised_same_date.json")
    with open(os.path.join(FIX, "xcel_revised_same_date.json")) as f:
        rev = scrape.parse_cms(scrape.unwrap(json.load(f)))
    if rev["date"] == date:
        r = rows_for(repo, "data/readings.csv", date)
        check("%s revision on %s: still one row" % (first_name, date), ok3 and len(r) == 1, "rows=%d" % len(r))
    shutil.rmtree(repo)

# A file that already has two rows for one date gets collapsed to one.
repo = make_repo()
path = os.path.join(repo, "data", "readings.csv")
lines = open(path, newline="").read().splitlines(True)
dup = [l for l in lines if l.startswith("2026-12-08")]
with open(path, "a", newline="") as f:
    f.writelines(dup)
before = len(rows_for(repo, "data/readings.csv", "2026-12-08"))
ok, out = run_path(repo, box, "xcel_next_day.json")
after = len(rows_for(repo, "data/readings.csv", "2026-12-08"))
check("duplicate rows for 2026-12-08 collapse to one", before == 2 and after == 1,
      "before=%d after=%d" % (before, after))
shutil.rmtree(repo)

print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
