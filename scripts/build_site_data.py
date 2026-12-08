"""Copy the data the site needs into site/data/ (so the site folder works on its own).

site/data/readings.csv  = data/readings.csv (unchanged)
site/data/history.csv   = data/history.csv without the long source_detail column
site/data/daily.csv     = data/readings.csv + data/xcel_transcribed.csv merged into ONE daily series.
                          Columns: the readings.csv columns + provenance (scraped | transcribed), plus an optional note column
                          (only written when a transcribed row has a note, e.g. "mean of two same-date screenshots"), not shown on the site.
                          Scraped wins when a date is in both. Low-confidence transcribed rows are rounded
                          (elevation to 0.1 ft, water temp to 1 F, round half up; discharge as read).
                          data/readings.csv itself is never changed (the scraper owns it).
site/data/xcel_transcribed.csv = data/xcel_transcribed.csv (unchanged copy, kept for re-checking)
site/data/meta.json     = counts (no timestamp, so unchanged data gives no commit)

Usage: python scripts/build_site_data.py
"""
import csv
import json
import os
import shutil
import sys
from decimal import Decimal, ROUND_HALF_UP


def round_half_up(value, places):
    q = Decimal(1).scaleb(-places)
    return str(Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP))


def build_daily(readings_path, transcribed_path, out_path):
    """Merge scraped readings and hand-copied (transcribed) Xcel readings into one daily series."""
    with open(readings_path, newline="") as f:
        reader = csv.DictReader(f)
        cols = list(reader.fieldnames)
        scraped = list(reader)
    merged = {}
    for r in scraped:
        row = dict(r)
        row["provenance"] = "scraped"
        merged[r["date"]] = row
    if os.path.exists(transcribed_path):
        for t in csv.DictReader(open(transcribed_path, newline="")):
            d = t["info_last_updated"]
            if d in merged:
                continue  # scraped wins
            elev, temp = t["elevation_ft"], t["water_temp_f"]
            if t.get("read_confidence") == "low":
                if elev != "":
                    elev = round_half_up(elev, 1)
                if temp != "":
                    temp = str(int(round_half_up(temp, 0)))
            row = {c: "" for c in cols}
            row.update({"date": d, "elevation_ft": elev, "outflow_cfs": t["discharge_cfs"],
                        "water_temp_f": temp, "source": "xcel_hydro_page", "provenance": "transcribed"})
            merged[d] = row
            if t.get("note"):
                row["note"] = t["note"]
    with open(out_path, "w", newline="") as f:
        extra = ["note"] if any("note" in r for r in merged.values()) else []
        w = csv.DictWriter(f, fieldnames=cols + ["provenance"] + extra, lineterminator="\n")
        w.writeheader()
        for d in sorted(merged):
            w.writerow(merged[d])
    return len(merged)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data")
SITE = os.path.join(ROOT, "site", "data")


def main():
    os.makedirs(SITE, exist_ok=True)
    shutil.copyfile(os.path.join(DATA, "readings.csv"), os.path.join(SITE, "readings.csv"))
    tr = os.path.join(DATA, "xcel_transcribed.csv")
    if os.path.exists(tr):
        shutil.copyfile(tr, os.path.join(SITE, "xcel_transcribed.csv"))
    n_daily = build_daily(os.path.join(DATA, "readings.csv"), tr, os.path.join(SITE, "daily.csv"))
    rows = list(csv.DictReader(open(os.path.join(DATA, "history.csv"), newline="")))
    with open(os.path.join(SITE, "history.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "source"])
        for r in rows:
            w.writerow([r["date"], r["series"], r["value"], r["source"]])
    live = list(csv.DictReader(open(os.path.join(DATA, "readings.csv"), newline="")))
    meta = {"history_rows": len(rows), "live_rows": len(live), "daily_rows": n_daily}
    json.dump(meta, open(os.path.join(SITE, "meta.json"), "w"))
    print("site data built:", meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
