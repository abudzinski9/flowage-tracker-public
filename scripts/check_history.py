"""Check data/history.csv and data/readings.csv. Prints row counts per source from the files.

Fails (exit 1) if: a row has no source or series; two rows share (date, series, source);
USGS river flow is in any series other than usgs_river_flow_cfs (or the other way round);
a value is not a number; a date is not YYYY-MM-DD.

Usage: python scripts/check_history.py
"""
import csv
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
problems = []


def date_ok(text):
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return True
    except ValueError:
        return False


rows = list(csv.DictReader(open(os.path.join(DATA, "history.csv"), newline="")))
seen = set()
by_source = Counter()
span = defaultdict(lambda: ["9999", "0000"])
for i, r in enumerate(rows, start=2):
    if not r["source"].strip() or not r["series"].strip():
        problems.append("line %d: empty source or series" % i)
    key = (r["date"], r["series"], r["source"])
    if key in seen:
        problems.append("line %d: duplicate %s" % (i, key))
    seen.add(key)
    if not date_ok(r["date"]):
        problems.append("line %d: bad date %r" % (i, r["date"]))
    try:
        float(r["value"])
    except ValueError:
        problems.append("line %d: value not a number %r" % (i, r["value"]))
    if r["source"].startswith("usgs") != (r["series"] == "usgs_river_flow_cfs"):
        problems.append("line %d: USGS rows and series usgs_river_flow_cfs must match (%s, %s)"
                        % (i, r["source"], r["series"]))
    if r["series"] == "outflow_cfs" and r["source"].startswith("usgs"):
        problems.append("line %d: river flow in the dam outflow series" % i)
    by_source[(r["source"], r["series"])] += 1
    s = span[r["source"]]
    s[0], s[1] = min(s[0], r["date"]), max(s[1], r["date"])

live = list(csv.DictReader(open(os.path.join(DATA, "readings.csv"), newline="")))
dates = [r["date"] for r in live]
if len(dates) != len(set(dates)):
    problems.append("readings.csv has duplicate dates")
for r in live:
    if not date_ok(r["date"]):
        problems.append("readings.csv bad date %r" % r["date"])

print("history.csv rows:", len(rows))
for (source, series), n in sorted(by_source.items()):
    print("  %-26s %-22s %6d rows" % (source, series, n))
print("date range by source:")
for source, (a, b) in sorted(span.items()):
    print("  %-26s %s to %s" % (source, a, b))
print("readings.csv rows (source xcel_hydro_page):", len(live),
      "| range:", (min(dates), max(dates)) if dates else None)
if problems:
    print("\nPROBLEMS:")
    for p in problems[:30]:
        print(" ", p)
    sys.exit(1)
print("\nOK: every row has a source and series, no duplicates, USGS kept separate")
