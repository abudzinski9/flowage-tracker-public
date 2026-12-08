"""Copy the data the site needs into site/data/ (so the site folder works on its own).

site/data/readings.csv  = data/readings.csv (unchanged)
site/data/history.csv   = data/history.csv without the long source_detail column
site/data/xcel_transcribed.csv = data/xcel_transcribed.csv (unchanged; separate series)
site/data/meta.json     = counts (no timestamp, so unchanged data gives no commit)

Usage: python scripts/build_site_data.py
"""
import csv
import json
import os
import shutil
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data")
SITE = os.path.join(ROOT, "site", "data")


def main():
    os.makedirs(SITE, exist_ok=True)
    shutil.copyfile(os.path.join(DATA, "readings.csv"), os.path.join(SITE, "readings.csv"))
    tr = os.path.join(DATA, "xcel_transcribed.csv")
    if os.path.exists(tr):
        shutil.copyfile(tr, os.path.join(SITE, "xcel_transcribed.csv"))
    rows = list(csv.DictReader(open(os.path.join(DATA, "history.csv"), newline="")))
    with open(os.path.join(SITE, "history.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "source"])
        for r in rows:
            w.writerow([r["date"], r["series"], r["value"], r["source"]])
    live = list(csv.DictReader(open(os.path.join(DATA, "readings.csv"), newline="")))
    meta = {"history_rows": len(rows), "live_rows": len(live)}
    json.dump(meta, open(os.path.join(SITE, "meta.json"), "w"))
    print("site data built:", meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
