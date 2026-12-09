"""Primary scraper for the Turtle-Flambeau Flowage tracker. Runs on the box.

Since 2026-12-08 (Kiwi's change of plan) the box routine is the primary scraper and the
GitHub cron in .github/workflows/scrape.yml is only the backup. Unlike backup_check.py,
this script always scrapes; there is no 20-hour skip.

Steps:
1. git pull --rebase --autostash (tracked changes only), so we start from GitHub's main.
2. python3 scrape.py: upsert by date into data/readings.csv (one row per date, shared
   with the GitHub scrape), then python3 scripts/build_site_data.py.
3. Commit and push only the data files (data/readings.csv, data/raw/xcel/, site/data/),
   and only when something changed. Normal push; on a rejected push, rebase and retry.
   If both pushes fail, it dispatches the GitHub scrape workflow instead.
4. Dispatch the pages workflow so the live site redeploys: always when data was pushed,
   and also when the live site's data/readings.csv differs from the repo copy.

Usage: python3 scripts/box_scrape.py [--dry-run] [--no-deploy]
Exit code 0 = ok. 1 = something failed (the log line starts with FAIL).
Prints one line per step and appends them to box-scrape.log (gitignored).
"""
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

REPO = "abudzinski9/flowage-tracker-public"
SCRAPE_WORKFLOW = "scrape.yml"
PAGES_WORKFLOW = "pages.yml"
LIVE_READINGS = "https://abudzinski9.github.io/flowage-tracker-public/data/readings.csv"
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LOG = os.path.join(ROOT, "box-scrape.log")
DATA_PATHS = ["data/readings.csv", "data/raw/xcel", "site/data"]


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, **kw)


def say(text):
    line = "%s | %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S %Z"), text)
    print(line)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def sync():
    """Rebase local commits onto GitHub's main. Tracked local edits are autostashed.
    On a conflict in the data files the local (box-scraped) version wins: during a rebase
    "theirs" is the commit being replayed."""
    p = run(["git", "pull", "--rebase", "--autostash", "-X", "theirs", "origin", "main"])
    if p.returncode != 0:
        run(["git", "rebase", "--abort"])
    return p.returncode == 0, (p.stdout + p.stderr).strip()[-200:]


def ahead_of_origin():
    run(["git", "fetch", "-q", "origin", "main"])
    return run(["git", "rev-list", "origin/main..HEAD"]).stdout.strip() != ""


def commit_and_push():
    """Commit the data files if they changed, then push anything not on origin/main.
    Returns (status, detail). status: 'pushed', 'no changes' or 'push failed'."""
    run(["git", "add", "--"] + DATA_PATHS)
    if run(["git", "diff", "--cached", "--quiet", "--"] + DATA_PATHS).returncode != 0:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        p = run(["git", "commit", "-m", "reading (box primary): %s" % stamp, "--"] + DATA_PATHS)
        if p.returncode != 0:
            return "push failed", "commit failed: " + (p.stdout + p.stderr).strip()[-200:]
    detail = ""
    for _ in range(3):
        ok, msg = sync()
        if not ok:
            return "push failed", "rebase failed: " + msg
        if not ahead_of_origin():
            return "no changes", ""
        p = run(["git", "push", "origin", "HEAD:main"])
        if p.returncode == 0:
            return "pushed", run(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()
        detail = (p.stdout + p.stderr).strip()[-200:]
        time.sleep(5)
    return "push failed", detail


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


def live_matches_repo():
    try:
        req = urllib.request.Request(LIVE_READINGS + "?t=%d" % int(time.time()),
                                     headers={"Cache-Control": "no-cache"})
        live = urllib.request.urlopen(req, timeout=30).read()
    except Exception as err:
        return None, "cannot read live data: %s" % err
    with open(os.path.join(ROOT, "site", "data", "readings.csv"), "rb") as f:
        repo = f.read()
    same = hashlib.sha256(live).digest() == hashlib.sha256(repo).digest()
    return same, ""


def main():
    dry = "--dry-run" in sys.argv
    ok, msg = sync()
    if not ok:
        say("FAIL git pull --rebase: %s" % msg)
        return 1
    p = run(["python3", "scrape.py"] + (["--dry-run"] if dry else []))
    out = (p.stdout + p.stderr).strip().replace("\n", " / ")
    if p.returncode != 0:
        say("FAIL scrape: %s" % out[-300:])
        return 1
    say("scrape: %s" % out[-300:])
    if dry:
        say("dry run: no build, commit, push or deploy")
        return 0
    p = run(["python3", "scripts/build_site_data.py"])
    if p.returncode != 0:
        say("FAIL build_site_data: %s" % (p.stdout + p.stderr).strip()[-300:])
        return 1
    status, detail = commit_and_push()
    if status == "push failed":
        say("FAIL push: %s; falling back to the GitHub scrape workflow" % detail)
        say(dispatch(SCRAPE_WORKFLOW))
        return 1
    say("%s%s" % (status, (" " + detail) if detail else ""))
    if "--no-deploy" in sys.argv:
        return 0
    same, msg = live_matches_repo()
    if status == "pushed" or same is False:
        say("deploy: " + dispatch(PAGES_WORKFLOW))
    elif same is None:
        say("deploy: skipped, " + msg)
    else:
        say("deploy: not needed, live site data matches the repo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
