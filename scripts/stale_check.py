"""Stale-data check for the Turtle-Flambeau Flowage tracker.

Fails loudly (exit 1, a line starting with STALE) when Xcel's newest reading is older than
--max-age-hours (default 30). Added 2026-12-10 after Dec 9 went by with no new reading and
nobody was told: every scrape run succeeded with "no changes".

Age is measured from xcel_published_utc of the newest row in data/readings.csv (when Xcel
published it, usually about 10:40 AM CT). If that is missing, from 12:00 noon America/Chicago
on Xcel's "last updated" date.
It is NOT measured from fetched_at: fetched_at is only written when a row is added or changed.

Usage: python3 scripts/stale_check.py [--max-age-hours 30] [--readings PATH] [--now ISO_UTC]
Exit code 0 = fresh. 1 = stale, or the readings file cannot be read.
"""
import csv
import os
import sys
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
READINGS = os.path.join(ROOT, "data", "readings.csv")
CENTRAL = ZoneInfo("America/Chicago")
DEFAULT_MAX_AGE_HOURS = 30.0


def arg_value(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return default


def parse_utc(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def newest_reading(path):
    with open(path, newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("date") or "").strip()]
    if not rows:
        raise ValueError("no rows in %s" % path)
    return max(rows, key=lambda r: r["date"])


def reading_time(row):
    """When Xcel published the newest reading (xcel_published_utc), else noon CT on its date."""
    published = parse_utc(row.get("xcel_published_utc"))
    if published:
        return published
    d = datetime.strptime(row["date"].strip(), "%Y-%m-%d").date()
    return datetime.combine(d, time(12, 0), tzinfo=CENTRAL).astimezone(timezone.utc)


def check(path=READINGS, max_age_hours=DEFAULT_MAX_AGE_HOURS, now=None):
    """Returns (is_stale, message)."""
    now = now or datetime.now(timezone.utc)
    row = newest_reading(path)
    t = reading_time(row)
    age_h = (now - t).total_seconds() / 3600
    stamp = t.astimezone(CENTRAL).strftime("%b %d %I:%M %p CT")
    if age_h > max_age_hours:
        return True, ("STALE: newest Xcel reading is %s (published %s), %.1f h old, "
                      "limit %.0f h. Xcel may not have posted, or the scraper may be missing it."
                      % (row["date"], stamp, age_h, max_age_hours))
    return False, ("fresh: newest Xcel reading is %s (published %s), %.1f h old, limit %.0f h"
                   % (row["date"], stamp, age_h, max_age_hours))


def main():
    path = arg_value("--readings", READINGS)
    max_age = float(arg_value("--max-age-hours", DEFAULT_MAX_AGE_HOURS))
    now = parse_utc(arg_value("--now"))
    try:
        stale, msg = check(path, max_age, now)
    except Exception as err:
        print("STALE: cannot check readings: %s" % err)
        return 1
    print(msg)
    if stale and os.environ.get("GITHUB_ACTIONS") == "true":
        print("::error title=Flowage data stale::%s" % msg)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
