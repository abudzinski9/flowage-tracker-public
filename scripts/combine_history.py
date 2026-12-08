"""Combine the per-source history files into data/history.csv.

Inputs: data/history_wayback.csv, history_usgs.csv, history_tfftl.csv, history_ferc.csv
Output: data/history.csv with columns date, series, value, unit, source, source_detail

Rules: rows are copied as they are. Nothing is filled in, averaged or estimated.
If two rows share (date, series, source) the script stops with an error.
The daily scraper rows live in data/readings.csv, not here.

Usage: python scripts/combine_history.py
"""
import csv
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
FIELDS = ["date", "series", "value", "unit", "source", "source_detail"]


def main():
    rows, seen = [], {}
    for path in sorted(glob.glob(os.path.join(DATA, "history_*.csv"))):
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                key = (r["date"], r["series"], r["source"])
                if key in seen:
                    print("DUPLICATE %s in %s and %s" % (key, seen[key], os.path.basename(path)))
                    return 1
                seen[key] = os.path.basename(path)
                rows.append({k: r[k] for k in FIELDS})
    rows.sort(key=lambda r: (r["series"], r["date"], r["source"]))
    out = os.path.join(DATA, "history.csv")
    with open(out + ".tmp", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    os.replace(out + ".tmp", out)
    print("wrote %d rows to data/history.csv" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
