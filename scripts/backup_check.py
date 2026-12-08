"""Box-side backup for the GitHub scrape workflow (same idea as the Spotify logger backup).

1. Ask GitHub for the last runs of workflow scrape.yml.
2. If one succeeded in the last MAX_AGE_HOURS, do nothing.
3. Otherwise dispatch the workflow and wait for it.
4. With --local-push, if that still fails, scrape on the box and push the data files.

Needs the box's signed-in `gh`. Prints one line and appends it to backup-check.log.
Usage: python scripts/backup_check.py [--local-push] [--dry-run]
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

REPO = "abudzinski9/flowage-tracker-public"
WORKFLOW = "scrape.yml"
MAX_AGE_HOURS = 20
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LOG = os.path.join(ROOT, "backup-check.log")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, **kw)


def last_runs():
    p = run(["gh", "run", "list", "-R", REPO, "--workflow", WORKFLOW, "--limit", "5",
             "--json", "conclusion,status,createdAt,databaseId"])
    if p.returncode != 0:
        raise RuntimeError("gh run list failed: " + p.stderr.strip()[:200])
    return json.loads(p.stdout)


def age_hours(created_at):
    t = datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - t).total_seconds() / 3600


def say(text):
    line = "%s | %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S %Z"), text)
    print(line)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def local_push():
    steps = [["git", "pull", "--rebase", "--autostash"], ["python3", "scrape.py"],
             ["python3", "scripts/build_site_data.py"],
             ["git", "add", "data/readings.csv", "data/raw/xcel", "site/data"]]
    for s in steps:
        p = run(s)
        if p.returncode != 0:
            return "local step failed (%s): %s" % (" ".join(s), (p.stdout + p.stderr).strip()[-200:])
    if run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        return "local scrape ok, no changes"
    run(["git", "commit", "-m", "reading (box backup): %s" % datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")])
    p = run(["git", "push"])
    return "local scrape pushed" if p.returncode == 0 else "push failed: " + p.stderr.strip()[-200:]


def main():
    dry = "--dry-run" in sys.argv
    try:
        runs = last_runs()
    except Exception as err:
        say("FAIL cannot read runs: %s" % err)
        return 1
    ok = [r for r in runs if r["conclusion"] == "success"]
    if ok and age_hours(ok[0]["createdAt"]) < MAX_AGE_HOURS:
        say("ok: last success %.1f h ago, no action" % age_hours(ok[0]["createdAt"]))
        return 0
    say("no success in %d h (last: %s)" % (MAX_AGE_HOURS, ok[0]["createdAt"] if ok else "never"))
    if dry:
        say("dry run: would dispatch %s" % WORKFLOW)
        return 0
    p = run(["gh", "workflow", "run", WORKFLOW, "-R", REPO])
    if p.returncode == 0:
        for _ in range(12):
            time.sleep(15)
            newest = last_runs()[0]
            if newest["status"] == "completed":
                if newest["conclusion"] == "success":
                    say("dispatched, run %s succeeded" % newest["databaseId"])
                    return 0
                break
        say("dispatched but did not succeed")
    else:
        say("dispatch failed: %s" % p.stderr.strip()[:200])
    if "--local-push" in sys.argv:
        say(local_push())
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
