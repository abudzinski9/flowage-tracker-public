"""Backfill: Turtle-Flambeau readings from Wayback Machine snapshots of Xcel's hydro pages.

Old Xcel page (2015-2020) was plain HTML with a table, so the numbers are in the
saved copy. The new Salesforce page (2024+) loads its numbers with JavaScript, so
its saved copies have no numbers. We try both and log what each capture gave.

Usage: python scripts/backfill_wayback.py
Writes: data/raw_full/wayback/<page>_<timestamp>.html  (full raw downloads; NOT committed:
                the saved pages carry third-party script keys, so git ignores raw_full/)
        data/raw/wayback/<page>_<timestamp>.txt  (the Turtle-Flambeau table text from each copy; committed)
        data/history_wayback.csv           (one row per series per reading date)
        data/raw/wayback/captures_log.csv  (every capture tried and the outcome)
"""
import csv
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
RAW = os.path.join(ROOT, "data", "raw", "wayback")
FULL = os.path.join(ROOT, "data", "raw_full", "wayback")
OUT = os.path.join(ROOT, "data", "history_wayback.csv")
LOG = os.path.join(RAW, "captures_log.csv")
UA = {"User-Agent": "Mozilla/5.0 (flowage-tracker; personal project)"}

# (label, url given to the CDX index)
PAGES = [
    ("old_xcel_page", "www.xcelenergy.com/energy_portfolio/electricity/hydro_level_and_discharge_rates"),
    ("new_xcel_page", "corporate.my.xcelenergy.com/s/energy/sources/hydro"),
    ("wi_xcel_page", "wi.my.xcelenergy.com/s/energy-portfolio/hydro"),
    ("my_xcel_page", "my.xcelenergy.com/s/energy-portfolio/hydro"),
    ("old_xcel_page_b", "www.xcelenergy.com/energy_portfolio/electricity/hydro_level_and_discharge_rates?target=_blank"),
]
FIELDS = ["date", "series", "value", "unit", "source", "source_detail"]


def get(url, tries=3, timeout=90):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            data = urllib.request.urlopen(req, timeout=timeout).read()
            if data.lstrip()[:20].lower().startswith(b"<html><head><meta charset") and b"Temporarily Offline" in data[:3000]:
                raise RuntimeError("archive.org temporarily offline")
            return data
        except Exception as err:
            last = err
            time.sleep(4 * (i + 1))
    raise RuntimeError("failed %s: %s" % (url, last))


def cdx(url):
    q = urllib.parse.urlencode({"url": url, "output": "json", "fl": "timestamp,original,statuscode",
                                "filter": "statuscode:200", "limit": "500"})
    rows = json.loads(get("https://web.archive.org/cdx/search/cdx?" + q))
    return rows[1:]  # first row is the header


def number(text):
    m = re.search(r"[0-9][0-9,]*\.?[0-9]*", text or "")
    return float(m.group(0).replace(",", "")) if m else None


def parse_old_table(page):
    """Return dict with date, elevation, discharge, full_pool, temp for Turtle-Flambeau, or None."""
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I)
    header = None
    turtle = None
    for row in rows:
        cells = [html.unescape(re.sub(r"<[^>]+>", " ", c)).strip() for c in
                 re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
        cells = [re.sub(r"\s+", " ", c) for c in cells]
        if cells and cells[0].lower() == "location":
            header = cells
        elif cells and "turtle" in cells[0].lower():
            turtle = cells
    if not header or not turtle:
        return None
    col = {}
    for i, h in enumerate(header):
        h = h.lower()
        if "elevation" in h:
            col["elevation"] = i
        elif "discharge" in h:
            col["discharge"] = i
        elif "full pool" in h:
            col["full_pool"] = i
        elif "temperature" in h:
            col["temp"] = i
    get_col = lambda name: number(turtle[col[name]]) if name in col and col[name] < len(turtle) else None
    m = re.search(r"last updated:?\s*(\d{1,2})/(\d{1,2})/(\d{2,4})", html.unescape(re.sub(r"<[^>]+>", " ", page)), re.I)
    if not m:
        return None
    month, day, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    year += 2000 if year < 100 else 0
    date = "%04d-%02d-%02d" % (year, month, day)
    datetime.strptime(date, "%Y-%m-%d")
    return {"date": date, "elevation": get_col("elevation"), "discharge": get_col("discharge"),
            "full_pool": get_col("full_pool"), "temp": get_col("temp")}


def main():
    os.makedirs(RAW, exist_ok=True)
    os.makedirs(FULL, exist_ok=True)
    log_rows, points = [], {}
    for label, url in PAGES:
        try:
            captures = cdx(url)
        except Exception as err:
            print("CDX failed for %s: %s" % (url, err))
            log_rows.append([label, url, "", "", "cdx_failed: %s" % err])
            continue
        print("%s: %d captures with HTTP 200" % (label, len(captures)))
        for ts, original, status in captures:
            path = os.path.join(FULL, "%s_%s.html" % (label, ts))
            try:
                if not os.path.exists(path):
                    data = get("https://web.archive.org/web/%sid_/%s" % (ts, original))
                    with open(path, "wb") as f:
                        f.write(data)
                page = open(path, "rb").read().decode("utf-8", "replace")
                reading = parse_old_table(page)
            except Exception as err:
                log_rows.append([label, original, ts, "", "download_failed: %s" % err])
                continue
            if not reading or reading["elevation"] is None and reading["discharge"] is None:
                log_rows.append([label, original, ts, "", "no Turtle-Flambeau numbers in this copy"])
                continue
            detail = "https://web.archive.org/web/%s/%s" % (ts, original)
            with open(os.path.join(RAW, "%s_%s.txt" % (label, ts)), "w") as f:
                f.write("copy: %s\nTurtle-Flambeau row as parsed: %s\n" % (detail, json.dumps(reading)))
            log_rows.append([label, original, ts, reading["date"], "ok"])
            for series, key, unit in (("elevation_ft", "elevation", "ft"), ("outflow_cfs", "discharge", "cfs"),
                                      ("water_temp_f", "temp", "F")):
                if reading[key] is not None:
                    points[(reading["date"], series)] = [reading["date"], series, reading[key], unit,
                                                         "wayback_xcel_old_page", detail]
    with open(LOG, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["page", "original_url", "capture_ts", "reading_date", "outcome"])
        w.writerows(log_rows)
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for key in sorted(points):
            w.writerow(points[key])
    print("wrote %d points to %s; %d captures logged" % (len(points), OUT, len(log_rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
