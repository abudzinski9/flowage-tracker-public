"""Tests for the status file (site/data/status.json) and the stale exit code, added 2026-12-10.

Uses a local bare "remote" and clones (no network): scripts/box_scrape.py runs with --file
(a saved Xcel response), so it never contacts Xcel or GitHub, and --file runs never fall back
to dispatching the real scrape workflow.
Run: python3 tests/test_status.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FIX = os.path.join(ROOT, "qa", "fixtures")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import box_scrape  # noqa: E402

fails = []
GIT_ID = ["-c", "user.name=test", "-c", "user.email=test@users.noreply.github.com"]


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" " + detail if detail else ""))
    if not ok:
        fails.append(name)


def g(cwd, *args):
    p = subprocess.run(["git"] + GIT_ID + list(args), cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), p.stderr))
    return p.stdout.strip()


def setup_bare():
    tmp = tempfile.mkdtemp()
    bare = os.path.join(tmp, "remote.git")
    g(tmp, "init", "-q", "--bare", bare)
    g(bare, "symbolic-ref", "HEAD", "refs/heads/main")
    seed = os.path.join(tmp, "seed")
    g(tmp, "clone", "-q", bare, seed)
    g(seed, "checkout", "-q", "-b", "main")
    for rel in g(ROOT, "ls-files").splitlines():
        if rel.startswith("media/"):
            continue
        dst = os.path.join(seed, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel), dst)
    g(seed, "add", "-A")
    g(seed, "commit", "-qm", "base")
    g(seed, "push", "-q", "origin", "main")
    box = os.path.join(tmp, "box")
    g(tmp, "clone", "-q", "-b", "main", bare, box)
    g(box, "config", "user.name", "test")
    g(box, "config", "user.email", "test@users.noreply.github.com")
    return tmp, bare, box


def run_box(box, fixture):
    env = dict(os.environ)
    env["FLOWAGE_SCRAPE_WORKTREE"] = box + "-worktree"
    env["FLOWAGE_SCRAPE_LOG"] = box + "-box-scrape.log"
    env.pop("GITHUB_ACTIONS", None)
    env.pop("FLOWAGE_TEST_BEFORE_PUSH", None)
    p = subprocess.run(["python3", "scripts/box_scrape.py", "--file", os.path.join(FIX, fixture), "--no-deploy"],
                       cwd=box, capture_output=True, text=True, env=env, timeout=120)
    return p.returncode, (p.stdout + p.stderr).strip().replace("\n", " / ")


def remote_status(bare):
    p = subprocess.run(["git", "show", "main:site/data/status.json"], cwd=bare, capture_output=True, text=True)
    return json.loads(p.stdout) if p.returncode == 0 else None


# ---- display string in CT (CST in winter, CDT in summer) ----
check("ct display, winter (CST)",
      box_scrape.ct_display(datetime(2026, 12, 10, 21, 17, tzinfo=timezone.utc)) == "Dec 10, 2026, 3:17 PM CT",
      box_scrape.ct_display(datetime(2026, 12, 10, 21, 17, tzinfo=timezone.utc)))
check("ct display, summer (CDT)",
      box_scrape.ct_display(datetime(2026, 7, 4, 14, 5, tzinfo=timezone.utc)) == "Jul 4, 2026, 9:05 AM CT",
      box_scrape.ct_display(datetime(2026, 7, 4, 14, 5, tzinfo=timezone.utc)))
check("ct display, midnight CT is 12:xx AM",
      box_scrape.ct_display(datetime(2026, 12, 10, 6, 3, tzinfo=timezone.utc)) == "Dec 10, 2026, 12:03 AM CT")

# ---- unchanged run still updates and pushes the status file ----
tmp, bare, box = setup_bare()
before = g(bare, "rev-parse", "main")
rc1, out1 = run_box(box, "xcel_aura_2026-12-07.json")   # fixture = the stored 2026-12-07 row, so the reading is unchanged
s1 = remote_status(bare)
after1 = g(bare, "rev-parse", "main")
files1 = g(bare, "diff", "--name-only", before, after1).splitlines() if before != after1 else []
check("unchanged reading: run pushed a status-only commit", before != after1 and files1 == ["site/data/status.json"],
      "files=%s" % files1)
check("status.json has last_checked, last_checked_ct, xcel_latest_date",
      bool(s1) and all(k in s1 for k in ("last_checked", "last_checked_ct", "xcel_latest_date", "checked_by")),
      json.dumps(s1))
check("status.json xcel_latest_date is the newest stored date 2026-12-08", bool(s1) and s1["xcel_latest_date"] == "2026-12-08", json.dumps(s1))
check("status.json checked_by is box", bool(s1) and s1["checked_by"] == "box")
# The fixture reading 2026-12-08 is long past 30 h ago -> stale -> exit 2 (not 1).
check("stale Xcel reading: exit 2 (stale, not failure)", rc1 == 2 and "STALE:" in out1, "exit=%d; %s" % (rc1, out1[-200:]))
check("status.json stale flag true when stale", bool(s1) and s1.get("stale") is True)

import time
time.sleep(1.1)
rc2, out2 = run_box(box, "xcel_aura_2026-12-07.json")
s2 = remote_status(bare)
after2 = g(bare, "rev-parse", "main")
files2 = g(bare, "diff", "--name-only", after1, after2).splitlines()
check("second unchanged run: another status-only commit, last_checked moved forward",
      after2 != after1 and files2 == ["site/data/status.json"] and s2["last_checked"] > s1["last_checked"],
      "files=%s %s -> %s" % (files2, s1 and s1["last_checked"], s2 and s2["last_checked"]))
n = g(bare, "rev-list", "--count", "%s..main" % before)
check("one commit per run", n == "2", "commits=%s" % n)

# guard: status.json is an allowed data path; other site files are not
check("guard allows site/data/status.json",
      any("site/data/status.json" == d or "site/data/status.json".startswith(d + "/") for d in box_scrape.DATA_PATHS))
shutil.rmtree(tmp)

# ---- scrape failure: exit 1, no status written ----
tmp, bare, box = setup_bare()
bad = os.path.join(tmp, "bad.json")
open(bad, "w").write("{}")
before = g(bare, "rev-parse", "main")
env = dict(os.environ)
env["FLOWAGE_SCRAPE_WORKTREE"] = box + "-worktree"
env["FLOWAGE_SCRAPE_LOG"] = box + "-box-scrape.log"
p = subprocess.run(["python3", "scripts/box_scrape.py", "--file", bad, "--no-deploy"], cwd=box,
                   capture_output=True, text=True, env=env, timeout=120)
check("scrape failure: exit 1 and nothing pushed", p.returncode == 1 and g(bare, "rev-parse", "main") == before,
      "exit=%d" % p.returncode)
shutil.rmtree(tmp)

print("\n%d failure(s)" % len(fails))
sys.exit(1 if fails else 0)
