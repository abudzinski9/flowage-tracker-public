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
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FIX = os.path.join(ROOT, "qa", "fixtures")
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" " + detail if detail else ""))
    if not ok:
        failures.append(name)


def workflow_uses_box_scrape():
    """Since 2026-12-09 scrape.yml runs scripts/box_scrape.py (one publisher for both paths)."""
    text = open(os.path.join(ROOT, ".github", "workflows", "scrape.yml")).read()
    return re.search(r"^\s*python3 scripts/box_scrape\.py\b", text, re.M) is not None


def box_uses_scrape_upsert():
    """box_scrape.py imports scrape and upserts with scrape.save_reading."""
    text = open(os.path.join(ROOT, "scripts", "box_scrape.py")).read()
    return re.search(r"^import scrape\b", text, re.M) is not None and "scrape.save_reading(" in text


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


gh = "python3 scrape.py" if workflow_uses_box_scrape() else None
box = "python3 scrape.py" if box_uses_scrape_upsert() else None
check("workflow runs scripts/box_scrape.py, which uses scrape.py", gh == "python3 scrape.py", str(gh))
check("box primary uses scrape.save_reading (scrape.py upsert)", box == "python3 scrape.py", str(box))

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


# ---------------------------------------------------------------------------
# 2026-12-09: Lemon MED-1 / MED-2. scripts/box_scrape.py (also run by scrape.yml) publishes
# from a dedicated clean git worktree checked out at freshly fetched origin/main:
# the scraped row is upserted by date on top of the remote data, and before the push a guard
# checks that origin/main..HEAD is exactly one commit, parent origin/main, data paths only.
# Fixtures: a local bare "remote" plus clones, no network (saved Xcel responses via --file).
import importlib.util

GIT_ID = ["-c", "user.name=test", "-c", "user.email=test@users.noreply.github.com"]


def g(cwd, *args, check=True):
    p = subprocess.run(["git"] + GIT_ID + list(args), cwd=cwd, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), p.stderr))
    return p.stdout.strip()


def fixture_for(date):
    """Saved Xcel response whose Turtle-Flambeau 'last updated' date is `date` (YYYY-MM-DD).
    Built from qa/fixtures/xcel_next_day.json by changing only that date."""
    s = open(os.path.join(FIX, "xcel_next_day.json")).read()
    old = ("Water Temp (degrees Fahrenheit): 33.2 F&lt;/li&gt;\\n&lt;/ul&gt;\\n&lt;p&gt;"
           "Information last updated: 12/08/26")
    assert s.count(old) == 1
    new = old.replace("12/08/26", "%s/%s/%s" % (date[5:7], date[8:10], date[2:4]))
    path = os.path.join(tempfile.mkdtemp(), "xcel_%s.json" % date)
    open(path, "w").write(s.replace(old, new))
    return path


def readings_of(git_dir, rev="main"):
    text = g(git_dir, "show", "%s:data/readings.csv" % rev)
    import io
    return list(csv.DictReader(io.StringIO(text)))


def add_remote_row(other, date):
    g(other, "pull", "-q", "--ff-only", "origin", "main")
    with open(os.path.join(other, "data", "readings.csv"), "a", newline="") as f:
        f.write("%s,1568.05,320,1572,32.5,%sT16:40:00.000Z,xcel_hydro_page,%sT17:00:00Z\n" % (date, date, date))
    subprocess.run(["python3", "scripts/build_site_data.py"], cwd=other, check=True, capture_output=True)
    g(other, "add", "-A")
    g(other, "commit", "-qm", "other clone: remote day %s" % date)


def setup_bare():
    """bare remote + seed (pushes the repo's code and data) + box clone + other clone."""
    tmp = tempfile.mkdtemp()
    bare = os.path.join(tmp, "remote.git")
    g(tmp, "init", "-q", "--bare", bare)
    g(bare, "symbolic-ref", "HEAD", "refs/heads/main")
    seed = os.path.join(tmp, "seed")
    g(tmp, "clone", "-q", bare, seed)
    g(seed, "checkout", "-q", "-b", "main")
    files = g(ROOT, "ls-files").splitlines()
    for rel in files:
        if rel.startswith("media/"):
            continue
        dst = os.path.join(seed, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel), dst)
    g(seed, "add", "-A")
    g(seed, "commit", "-qm", "base")
    g(seed, "push", "-q", "origin", "main")
    clones = {}
    for name in ("box", "other"):
        d = os.path.join(tmp, name)
        g(tmp, "clone", "-q", "-b", "main", bare, d)
        g(d, "config", "user.name", "test")
        g(d, "config", "user.email", "test@users.noreply.github.com")
        clones[name] = d
    return tmp, bare, clones["box"], clones["other"]


def run_box(box, fixture, extra_env=None, args=()):
    env = dict(os.environ)
    env["FLOWAGE_SCRAPE_WORKTREE"] = box + "-worktree"
    env["FLOWAGE_SCRAPE_LOG"] = box + "-box-scrape.log"
    env.pop("GITHUB_ACTIONS", None)
    env.pop("FLOWAGE_TEST_BEFORE_PUSH", None)
    env.update(extra_env or {})
    p = subprocess.run(["python3", "scripts/box_scrape.py", "--file", fixture, "--no-deploy"] + list(args),
                       cwd=box, capture_output=True, text=True, env=env, timeout=120)
    return p.returncode, (p.stdout + p.stderr).strip().replace("\n", " / ")


def dates(rows):
    return [r["date"] for r in rows]


# (a) a date that exists only on the remote survives a box scrape that adds another date
tmp, bare, box, other = setup_bare()
add_remote_row(other, "2026-12-10")
g(other, "push", "-q", "origin", "main")
rc, out = run_box(box, fixture_for("2026-12-11"))
remote = readings_of(bare)
# Since 2026-12-10 exit 2 = published ok but Xcel's newest reading is stale (> 30 h).
OK_EXITS = (0, 2)
check("(a) remote-only 2026-12-10 survives a box scrape adding 2026-12-11",
      rc in OK_EXITS and "2026-12-10" in dates(remote) and "2026-12-11" in dates(remote),
      "exit=%d remote dates=%s; %s" % (rc, dates(remote), out[-160:]))
ahead = g(bare, "rev-list", "--count", "main~1..main")
files = g(bare, "diff", "--name-only", "main~1", "main").splitlines()
data_only = all(f == "data/readings.csv" or f.startswith("data/raw/xcel/") or f.startswith("site/data/")
                for f in files)
check("(a) pushed commit is one commit on top of the previous remote main, data paths only",
      ahead == "1" and data_only and "pushed" in out, "files=%s" % files)

# (b) a stray unrelated local commit in the main working copy is NOT pushed
tmp, bare, box, other = setup_bare()
with open(os.path.join(box, "site", "app.js"), "a") as f:
    f.write("\n// stray local change\n")
g(box, "commit", "-qam", "stray local commit")
stray = g(box, "rev-parse", "HEAD")
add_remote_row(other, "2026-12-10")
g(other, "push", "-q", "origin", "main")
rc, out = run_box(box, fixture_for("2026-12-11"))
remote_commits = g(bare, "log", "--format=%H", "main").split()
files = g(bare, "diff", "--name-only", "main~1", "main").splitlines()
check("(b) stray local commit in the main working copy is not pushed",
      rc in OK_EXITS and stray not in remote_commits and "site/app.js" not in files
      and g(box, "rev-parse", "HEAD") == stray,
      "exit=%d remote files=%s" % (rc, files))
check("(b) remote-only 2026-12-10 still there with the stray commit present",
      "2026-12-10" in dates(readings_of(bare)) and "2026-12-11" in dates(readings_of(bare)))
shutil.rmtree(tmp)

# (c) the guard aborts if non-data paths, or more than one commit, would be pushed
spec = importlib.util.spec_from_file_location("box_scrape_under_test", os.path.join(ROOT, "scripts", "box_scrape.py"))
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)
tmp, bare, box, other = setup_bare()
wt = box + "-worktree"
os.environ["FLOWAGE_SCRAPE_WORKTREE"] = wt
bs.WORKTREE = wt
bs.ROOT = box
before = g(bare, "rev-parse", "main")
for mode in ("nondata", "two", "ok"):
    bs.fetch_origin_main()
    bs.prepare_worktree()
    if mode == "nondata":
        with open(os.path.join(wt, "site", "app.js"), "a") as f:
            f.write("\n// stray\n")
        g(wt, "add", "site/app.js")
        g(wt, "commit", "-qm", "non-data")
    else:
        with open(os.path.join(wt, "data", "readings.csv"), "a") as f:
            f.write("2026-12-20,1,1,1,1,,x,\n")
        g(wt, "commit", "-qam", "d1")
        if mode == "two":
            with open(os.path.join(wt, "data", "readings.csv"), "a") as f:
                f.write("2026-12-21,1,1,1,1,,x,\n")
            g(wt, "commit", "-qam", "d2")
    try:
        bs.guard_before_push(wt)
        verdict = "ok"
    except bs.GuardError as err:
        verdict = str(err)
    if mode == "ok":
        check("(c) guard lets one data-only commit on origin/main through", verdict == "ok", verdict)
    else:
        check("(c) guard aborts: %s" % ("non-data path" if mode == "nondata" else "two commits ahead"),
              verdict.startswith("guard:"), verdict)
check("(c) guard probes pushed nothing", g(bare, "rev-parse", "main") == before)
os.environ.pop("FLOWAGE_SCRAPE_WORKTREE", None)

# (c2) end to end: a non-data change made in the worktree just before the push -> exit 1, nothing pushed
hook = os.path.join(tmp, "nondat_hook.sh")
with open(hook, "w") as f:
    f.write("#!/bin/sh\necho '// stray' >> site/app.js\ngit add site/app.js\n"
            "git -c user.name=t -c user.email=t@t commit -q --amend --no-edit\n")
os.chmod(hook, 0o755)
before = g(bare, "rev-parse", "main")
rc, out = run_box(box, fixture_for("2026-12-14"), {"FLOWAGE_TEST_BEFORE_PUSH": hook})
check("(c) end to end: non-data path in the worktree commit -> exit 1, nothing pushed",
      rc == 1 and "FAIL guard" in out and g(bare, "rev-parse", "main") == before,
      "exit=%d; %s" % (rc, out[-160:]))

# push race: another clone pushes a new day right before our push -> refetch, re-apply, retry
race = os.path.join(tmp, "race_hook.sh")
flag = os.path.join(tmp, "race_done")
with open(race, "w") as f:
    f.write("#!/bin/sh\nif [ ! -f %s ]; then\n  touch %s\n  git -C %s push -q origin main\nfi\n"
            % (flag, flag, other))
os.chmod(race, 0o755)
add_remote_row(other, "2026-12-13")  # committed in other, pushed by the hook
rc, out = run_box(box, fixture_for("2026-12-12"), {"FLOWAGE_TEST_BEFORE_PUSH": race})
remote = dates(readings_of(bare))
check("push race: rejected push refetches and re-applies; remote 2026-12-13 and scraped 2026-12-12 both kept",
      rc == 0 and os.path.exists(flag) and "2026-12-13" in remote and "2026-12-12" in remote,
      "exit=%d remote dates=%s" % (rc, remote))

# (d) no duplicate dates on the remote, in readings.csv and daily.csv
import io
daily = list(csv.DictReader(io.StringIO(g(bare, "show", "main:site/data/daily.csv"))))
check("(d) no duplicate dates in remote readings.csv", len(remote) == len(set(remote)), str(remote))
dd = dates(daily)
check("(d) no duplicate dates in remote daily.csv", len(dd) == len(set(dd)), "rows=%d" % len(dd))

# unchanged reading: since 2026-12-10 the status file is committed every run (one small commit per run)
time.sleep(1.1)  # so last_checked (second precision) differs from the previous run
before = g(bare, "rev-parse", "main")
rc, out = run_box(box, fixture_for("2026-12-12"))
files = g(bare, "diff", "--name-only", before, "main").splitlines()
check("same reading again: exit 0 or 2, only site/data/status.json committed",
      rc in OK_EXITS and g(bare, "rev-parse", "main") != before and files == ["site/data/status.json"],
      "exit=%d files=%s" % (rc, files))

# no -X theirs / -X ours anywhere in the two scraper paths
for rel in ("scripts/box_scrape.py", ".github/workflows/scrape.yml"):
    text = open(os.path.join(ROOT, rel)).read()
    code = "\n".join(l for l in text.splitlines() if not l.strip().startswith("#"))
    check("no '-X theirs' / '-X ours' in %s code" % rel,
          '"-X"' not in code and "-X theirs" not in code.replace("no -X theirs/ours", "")
          and "-X ours" not in code.replace("no -X theirs/ours", ""))
shutil.rmtree(tmp)

print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
