"""Backfill: USGS daily mean river flow (cfs) on the Flambeau River.

This is RIVER flow at a USGS gauge. It is NOT the dam outflow that Xcel reports,
so it goes in its own series: usgs_river_flow_cfs. The site code is in `source`.

Gauges (all on the Flambeau River; found with the USGS NWIS site service):
  05357500  Flambeau River at Flambeau Flowage, WI   1927-09-15 to 1961-09-29
  05358000  Flambeau River near Butternut, WI        1914-07-30 to 1938-11-13

Usage: python scripts/backfill_usgs.py
Writes: data/raw/usgs/<site>_dv.rdb (raw download), data/history_usgs.csv
"""
import csv
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
RAW = os.path.join(ROOT, "data", "raw", "usgs")
OUT = os.path.join(ROOT, "data", "history_usgs.csv")
SITES = {"05357500": "Flambeau River at Flambeau Flowage, WI",
         "05358000": "Flambeau River near Butternut, WI"}
FIELDS = ["date", "series", "value", "unit", "source", "source_detail"]
URL = ("https://waterservices.usgs.gov/nwis/dv/?format=rdb&sites=%s&parameterCd=00060"
       "&statCd=00003&startDT=1900-01-01&endDT=2026-12-31")
UA = {"User-Agent": "flowage-tracker (personal project)"}


def main():
    os.makedirs(RAW, exist_ok=True)
    out_rows = []
    for site, name in SITES.items():
        data = urllib.request.urlopen(urllib.request.Request(URL % site, headers=UA), timeout=120).read().decode()
        with open(os.path.join(RAW, "%s_dv.rdb" % site), "w") as f:
            f.write(data)
        lines = [l for l in data.splitlines() if l and not l.startswith("#")]
        header = lines[0].split("\t")
        value_col = [i for i, h in enumerate(header) if h.endswith("_00060_00003")][0]
        code_col = value_col + 1
        count = 0
        for line in lines[2:]:  # line 1 is the column-width row
            cells = line.split("\t")
            if len(cells) <= code_col or cells[value_col].strip() == "":
                continue  # blank value (ice, missing): skip, never fill
            try:
                value = float(cells[value_col])
            except ValueError:
                continue
            out_rows.append([cells[2], "usgs_river_flow_cfs", cells[value_col], "cfs",
                             "usgs_nwis_%s" % site,
                             "%s; daily mean; qualifier %s" % (name, cells[code_col])])
            count += 1
        print("%s %s: %d daily values" % (site, name, count))
    out_rows.sort(key=lambda r: (r[4], r[0]))
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        w.writerows(out_rows)
    print("wrote %d rows to %s" % (len(out_rows), OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
