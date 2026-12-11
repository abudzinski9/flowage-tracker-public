"""Primary scraper for the Turtle-Flambeau Flowage tracker. Runs on the box.

Since 2026-12-08 (Kiwi's change of plan) the box routine is the primary scraper and the
GitHub cron in .github/workflows/scrape.yml is only the backup. The GitHub backup runs
this same script (with --label "reading"), so both paths publish data the same way.
This script always scrapes; there is no 20-hour skip.

Steps:
1. Get today's reading from Xcel once (scrape.py's fetch and parse). Nothing is written
   to the main working copy.
2. Publish it from a dedicated clean git worktree (outside the repo, see WORKTREE):
   a. fetch origin main and reset the worktree to exactly origin/main;
   b. upsert the scraped reading by date into the worktree's data/readings.csv with
      scrape.save_reading (the scraped value wins for its own date; every other remote
      date stays as it is on origin/main). No merge or rebase, so no -X theirs/ours;
   c. rebuild site/data/ with the worktree's scripts/build_site_data.py;
   d. commit only the data files (data/readings.csv, data/raw/xcel, site/data);
   e. guard: before pushing, origin/main..HEAD must be exactly one commit whose parent is
      origin/main and whose diff touches only the data files; otherwise abort (exit 1);
   f. normal push of the worktree HEAD to main. If the push is rejected (someone pushed
      in between), go back to (a): refetch, re-apply the reading, retry (3 attempts).
   Nothing is committed when the data did not change.
   The main working copy's branch, index and files are never changed, so stray local
   commits or edits there are never pushed.
3. Dispatch the pages workflow so the live site redeploys: when data was pushed, and also
   when the live site's data/readings.csv differs from origin/main's copy.
   If publishing keeps failing, dispatch the GitHub scrape workflow instead (box only;
   never with --file, which is a test run).

Status file (added 2026-12-10, Andrew: show "No new data today" and the last checked time):
Every run that got a reading from Xcel writes site/data/status.json in the same commit as the
data (even when the reading itself is unchanged), so each run makes one small commit:
  last_checked (UTC ISO), last_checked_ct (display string), checked_by (box | github),
  xcel_latest_date, xcel_published_utc, stale (newest Xcel reading older than 30 h), stale_hours.
The site reads the deployed site/data/status.json (same origin, network first). Pages is
dispatched whenever something was pushed, so a status-only commit is deployed too.
Stale check: after publishing and deploying, the run applies scripts/stale_check.py (PR #1,
30 h) to the published data/readings.csv. Stale -> exit 2 (the status file was still written
and deployed). A real failure (scrape, guard, push) -> exit 1.

Usage: python3 scripts/box_scrape.py [--dry-run] [--no-deploy] [--label TEXT] [--no-fallback]
       [--file SAVED_XCEL_RESPONSE.json]   (tests: saved Xcel response instead of the network)
Test hooks (environment): FLOWAGE_SCRAPE_WORKTREE (worktree path),
       FLOWAGE_TEST_BEFORE_PUSH (a shell command run in the worktree just before each push),
       FLOWAGE_SCRAPE_LOG (log file path).
Exit code 0 = ok, fresh. 1 = something failed (the log line starts with FAIL).
2 = ok, but Xcel's newest reading is stale (the log line starts with STALE).
Prints one line per step and appends them to box-scrape.log (gitignored).
In GitHub Actions it also writes changed=true/false to $GITHUB_OUTPUT.
"""
import csv
import hashlib
import io
import json
import re
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
import scrape  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stale_check  # noqa: E402

REPO = "abudzinski9/flowage-tracker-public"
SCRAPE_WORKFLOW = "scrape.yml"
PAGES_WORKFLOW = "pages.yml"
LIVE_READINGS = "https://abudzinski9.github.io/flowage-tracker-public/data/readings.csv"
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LOG = os.environ.get("FLOWAGE_SCRAPE_LOG") or os.path.join(ROOT, "box-scrape.log")
DATA_PATHS = ["data/readings.csv", "data/raw/xcel", "site/data"]  # site/data includes status.json
STATUS_FILE = "site/data/status.json"
EXIT_STALE = 2
ATTEMPTS = 3
WORKTREE_MARKER = ".flowage-scrape-worktree"


def default_worktree():
    if os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_TEMP"):
        return os.path.join(os.environ["RUNNER_TEMP"], "flowage-scrape-worktree")
    # A sibling of the repo, outside it, so it can never show up in git status.
    return os.path.join(os.path.dirname(ROOT), "flowage-tracker-public-scrape-worktree")


WORKTREE = os.environ.get("FLOWAGE_SCRAPE_WORKTREE") or default_worktree()


class GuardError(Exception):
    pass


def run(cmd, cwd=ROOT, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, **kw)


def git(args, cwd=None):
    return run(["git"] + args, cwd=cwd or ROOT)  # ROOT read at call time (tests repoint it)


def say(text):
    line = "%s | %s" % (datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"), text)
    print(line)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def arg_value(name):
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


# ---------------------------------------------------------------- reading

def get_reading(saved_file=None):
    """Today's reading from Xcel (or a saved response). Returns (reading, text)."""
    if saved_file:
        with open(saved_file) as f:
            cms = scrape.unwrap(json.load(f))
    else:
        try:
            cms = scrape.fetch_aura()
            scrape.parse_cms(cms)
        except Exception as err:
            print("aura request failed (%s); trying direct CMS url" % err)
            cms = scrape.fetch_direct()
    reading = scrape.parse_cms(cms)
    text = ("reading: %s elevation %s ft, outflow %s cfs, full pool %s ft, water temp %s F "
            "(Xcel published %s)" % (reading["date"], reading["elevation_ft"],
                                     reading["outflow_cfs"], reading["full_pool_ft"],
                                     reading["water_temp_f"], reading["xcel_published_utc"]))
    return reading, text


# ---------------------------------------------------------------- worktree

def fetch_origin_main():
    p = git(["fetch", "-q", "origin", "main"])
    return p.returncode == 0, (p.stdout + p.stderr).strip()[-200:]


def _is_registered_worktree(path):
    out = git(["worktree", "list", "--porcelain"]).stdout
    want = os.path.realpath(path)
    return any(os.path.realpath(l[9:]) == want for l in out.splitlines() if l.startswith("worktree "))


def prepare_worktree():
    """Make WORKTREE a clean checkout of exactly origin/main (detached)."""
    wt = WORKTREE
    if os.path.realpath(wt) == os.path.realpath(ROOT) or os.path.realpath(wt).startswith(
            os.path.realpath(ROOT) + os.sep):
        raise GuardError("worktree path must be outside the repo: %s" % wt)
    git(["worktree", "prune"])
    if not _is_registered_worktree(wt):
        if os.path.exists(wt):
            if os.listdir(wt) and not os.path.exists(os.path.join(wt, WORKTREE_MARKER)):
                raise GuardError("worktree path exists and is not ours: %s" % wt)
            shutil.rmtree(wt)
        p = git(["worktree", "add", "--detach", wt, "origin/main"])
        if p.returncode != 0:
            raise GuardError("git worktree add failed: " + (p.stdout + p.stderr).strip()[-200:])
        open(os.path.join(wt, WORKTREE_MARKER), "w").close()
    for cmd in (["checkout", "-q", "--detach", "--force", "origin/main"],
                ["reset", "-q", "--hard", "origin/main"],
                ["clean", "-q", "-fdx", "-e", WORKTREE_MARKER]):
        p = git(cmd, cwd=wt)
        if p.returncode != 0:
            raise GuardError("git %s failed: %s" % (cmd[0], (p.stdout + p.stderr).strip()[-200:]))
    head = git(["rev-parse", "HEAD"], cwd=wt).stdout.strip()
    origin = git(["rev-parse", "origin/main"], cwd=wt).stdout.strip()
    if not head or head != origin:
        raise GuardError("worktree HEAD %s is not origin/main %s" % (head[:7], origin[:7]))
    return wt


def build_site_data(wt):
    p = run(["python3", os.path.join(wt, "scripts", "build_site_data.py")], cwd=wt)
    return p.returncode == 0, (p.stdout + p.stderr).strip()[-300:]


def guard_before_push(wt):
    """origin/main..HEAD must be exactly one commit, its parent origin/main, data paths only.
    Returns the list of changed files. Raises GuardError otherwise."""
    origin = git(["rev-parse", "origin/main"], cwd=wt).stdout.strip()
    commits = git(["rev-list", "origin/main..HEAD"], cwd=wt).stdout.split()
    if len(commits) != 1:
        raise GuardError("guard: %d commits ahead of origin/main, expected exactly 1" % len(commits))
    parents = git(["rev-list", "--parents", "-n", "1", "HEAD"], cwd=wt).stdout.split()[1:]
    if parents != [origin]:
        raise GuardError("guard: the commit's parent is not origin/main")
    files = git(["diff", "--name-only", "origin/main..HEAD"], cwd=wt).stdout.splitlines()
    bad = [f for f in files if not any(f == d or f.startswith(d + "/") for d in DATA_PATHS)]
    if bad:
        raise GuardError("guard: non-data paths would be pushed: %s" % ", ".join(bad))
    if not files:
        raise GuardError("guard: the commit changes no files")
    return files


def _dates(csv_text):
    return [r["date"] for r in csv.DictReader(io.StringIO(csv_text))]


def check_no_remote_date_lost(wt, scraped_date):
    """Every date in origin/main's readings.csv is still in the worktree's readings.csv."""
    remote = git(["show", "origin/main:data/readings.csv"], cwd=wt).stdout
    with open(os.path.join(wt, "data", "readings.csv"), newline="") as f:
        local = f.read()
    lost = sorted(set(_dates(remote)) - set(_dates(local)))
    dates = _dates(local)
    dups = sorted({d for d in dates if dates.count(d) > 1})
    if lost:
        raise GuardError("remote dates would be lost: %s" % ", ".join(lost))
    if dups:
        raise GuardError("duplicate dates in readings.csv: %s" % ", ".join(dups))
    return True


def publish(reading, label):
    """Apply the reading on top of fresh origin/main in the clean worktree and push.
    Returns (status, detail). status: 'pushed', 'no changes' or 'push failed'."""
    detail = ""
    for attempt in range(1, ATTEMPTS + 1):
        ok, msg = fetch_origin_main()
        if not ok:
            detail = "git fetch failed: " + msg
            time.sleep(5)
            continue
        wt = prepare_worktree()
        base = git(["rev-parse", "origin/main"], cwd=wt).stdout.strip()
        result = scrape.save_reading(reading, path=os.path.join(wt, "data", "readings.csv"),
                                     raw_dir=os.path.join(wt, "data", "raw", "xcel"))
        ok, msg = build_site_data(wt)
        if not ok:
            return "push failed", "build_site_data: " + msg
        check_no_remote_date_lost(wt, reading["date"])
        write_status(wt, reading)
        git(["add", "--"] + DATA_PATHS, cwd=wt)
        if git(["diff", "--cached", "--quiet", "--"] + DATA_PATHS, cwd=wt).returncode == 0:
            return "no changes", "upsert result: %s" % result
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        p = git(["commit", "-q", "-m", "%s: %s" % (label, stamp), "--"] + DATA_PATHS, cwd=wt)
        if p.returncode != 0:
            return "push failed", "commit failed: " + (p.stdout + p.stderr).strip()[-200:]
        hook = os.environ.get("FLOWAGE_TEST_BEFORE_PUSH")
        if hook:
            subprocess.run(hook, shell=True, cwd=wt)
        files = guard_before_push(wt)
        p = git(["push", "origin", "HEAD:main"], cwd=wt)
        if p.returncode == 0:
            sha = git(["rev-parse", "--short", "HEAD"], cwd=wt).stdout.strip()
            return "pushed", "%s on top of %s (upsert result: %s; files: %s)" % (
                sha, base[:7], result, ", ".join(files))
        detail = "attempt %d: push rejected: %s" % (attempt, (p.stdout + p.stderr).strip()[-200:])
        time.sleep(5)
    return "push failed", detail

# ---------------------------------------------------------------- status file

def ct_display(dt):
    """'Dec 10, 2026, 3:17 PM CT' (America/Chicago)."""
    c = dt.astimezone(stale_check.CENTRAL)
    hour = c.strftime("%I").lstrip("0") or "12"
    return "%s %d, %d, %s:%s %s CT" % (c.strftime("%b"), c.day, c.year, hour,
                                      c.strftime("%M"), c.strftime("%p"))


def write_status(wt, reading, now=None):
    """Write site/data/status.json in the worktree. Returns the status dict."""
    now = now or datetime.now(timezone.utc)
    readings = os.path.join(wt, "data", "readings.csv")
    stale, msg = stale_check.check(readings, stale_check.DEFAULT_MAX_AGE_HOURS, now)
    # The newest date in the published file (never older than what Xcel showed this run).
    newest = stale_check.newest_reading(readings)
    latest = max(reading["date"], newest["date"])
    published = (newest.get("xcel_published_utc") or "") if newest["date"] == latest \
        else reading.get("xcel_published_utc", "")
    hours = None
    m = re.search(r"([0-9]+\.[0-9]) h old", msg)
    if m:
        hours = float(m.group(1))
    on_github = os.environ.get("GITHUB_ACTIONS") == "true"
    status = {
        "last_checked": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "last_checked_ct": ct_display(now),
        "checked_by": "github" if on_github else "box",
        "xcel_latest_date": latest,
        "xcel_published_utc": published,
        "stale": bool(stale),
        "stale_hours": hours,
    }
    path = os.path.join(wt, STATUS_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(status, f, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return status


# ---------------------------------------------------------------- deploy

def latest_run_id(workflow):
    p = run(["gh", "run", "list", "-R", REPO, "--workflow", workflow, "--limit", "1",
             "--json", "databaseId"])
    try:
        return json.loads(p.stdout)[0]["databaseId"]
    except Exception:
        return None


def dispatch(workflow, wait_seconds=240):
    """Dispatch a workflow and wait for the new run to finish. Returns a text result."""
    before = latest_run_id(workflow)
    p = run(["gh", "workflow", "run", workflow, "-R", REPO, "--ref", "main"])
    if p.returncode != 0:
        return "dispatch %s failed: %s" % (workflow, p.stderr.strip()[:200])
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        time.sleep(10)
        p = run(["gh", "run", "list", "-R", REPO, "--workflow", workflow, "--limit", "3",
                 "--json", "databaseId,status,conclusion,event"])
        try:
            runs = json.loads(p.stdout)
        except Exception:
            continue
        new = [r for r in runs if before is None or r["databaseId"] > before]
        if new and new[0]["status"] == "completed":
            return "%s run %s %s" % (workflow, new[0]["databaseId"], new[0]["conclusion"])
    return "%s dispatched, not finished after %d s" % (workflow, wait_seconds)


def live_matches_origin():
    """Compare the live site's data/readings.csv with origin/main's copy."""
    try:
        req = urllib.request.Request(LIVE_READINGS + "?t=%d" % int(time.time()),
                                     headers={"Cache-Control": "no-cache"})
        live = urllib.request.urlopen(req, timeout=30).read()
    except Exception as err:
        return None, "cannot read live data: %s" % err
    p = subprocess.run(["git", "show", "origin/main:site/data/readings.csv"], cwd=ROOT,
                       capture_output=True)
    if p.returncode != 0:
        return None, "cannot read origin/main:site/data/readings.csv"
    same = hashlib.sha256(live).digest() == hashlib.sha256(p.stdout).digest()
    return same, ""


def set_output(changed):
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write("changed=%s\n" % ("true" if changed else "false"))


# ---------------------------------------------------------------- main

def main():
    dry = "--dry-run" in sys.argv
    on_github = os.environ.get("GITHUB_ACTIONS") == "true"
    label = arg_value("--label") or ("reading" if on_github else "reading (box primary)")
    try:
        reading, text = get_reading(arg_value("--file"))
    except Exception as err:
        say("FAIL scrape: %s" % err)
        return 1
    say("scrape: %s" % text)
    if dry:
        say("dry run: no build, commit, push or deploy")
        return 0
    try:
        status, detail = publish(reading, label)
    except GuardError as err:
        say("FAIL guard: %s; nothing pushed" % err)
        set_output(False)
        return 1
    if status == "push failed":
        say("FAIL push: %s" % detail)
        set_output(False)
        fixture = arg_value("--file") is not None
        if not on_github and not fixture and "--no-fallback" not in sys.argv:
            say("falling back to the GitHub scrape workflow: " + dispatch(SCRAPE_WORKFLOW))
        return 1
    say("%s%s" % (status, (" " + detail) if detail else ""))
    set_output(status == "pushed")
    if "--no-deploy" in sys.argv or on_github:
        # On GitHub, scrape.yml's own next step dispatches pages when changed=true.
        pass
    else:
        same, msg = live_matches_origin()
        if status == "pushed" or same is False:
            say("deploy: " + dispatch(PAGES_WORKFLOW))
        elif same is None:
            say("deploy: skipped, " + msg)
        else:
            say("deploy: not needed, live site data matches the repo")
    # Stale check last: the status file is already published (and Pages dispatched) by now.
    return stale_exit()


def stale_exit():
    """Apply the stale check (scripts/stale_check.py) to origin/main's data/readings.csv.
    Returns 0 when fresh, EXIT_STALE (2) only when the data is really stale, and 1 (failure) when
    the check itself cannot run: fetch failed, origin/main unreadable, or the readings unparsable."""
    ok, detail = fetch_origin_main()
    if not ok:
        say("FAIL stale check: cannot fetch origin/main: %s" % detail)
        return 1
    try:
        p = subprocess.run(["git", "show", "origin/main:data/readings.csv"], cwd=ROOT, capture_output=True)
        if p.returncode != 0:
            raise RuntimeError("cannot read origin/main:data/readings.csv")
        import tempfile
        with tempfile.NamedTemporaryFile("wb", suffix=".csv", delete=False) as f:
            f.write(p.stdout)
        try:
            stale, msg = stale_check.check(f.name)
        finally:
            os.unlink(f.name)
    except Exception as err:
        say("FAIL stale check: cannot check readings: %s" % err)
        return 1
    say(msg)
    return EXIT_STALE if stale else 0


if __name__ == "__main__":
    sys.exit(main())
