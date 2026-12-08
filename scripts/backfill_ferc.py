"""Backfill attempt: FERC eLibrary filings for the Turtle-Flambeau Reservoir (project P-2390, Big Falls).

Result when this was written (2026-12-07): no daily water-level or outflow data in any
PUBLIC filing. The reservoir filings are dam-safety, emergency-plan and water-quality
reports. The annual "Dam Safety Surveillance and Monitoring" reports are labelled CEII
(restricted), so the public cannot download them. This script lists the filings so
the search is repeatable. It writes no data points.

The eLibrary site is a JavaScript app, so this needs a browser (Playwright).
    pip install playwright && playwright install chromium

Usage: python scripts/backfill_ferc.py
Writes: data/raw/ferc/filings_index.csv, data/history_ferc.csv (header only)
"""
import csv
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
RAW = os.path.join(ROOT, "data", "raw", "ferc")
OUT = os.path.join(ROOT, "data", "history_ferc.csv")
QUERIES = ["turtle flambeau reservoir elevation", "turtle flambeau water level", "turtle flambeau annual report",
           "turtle flambeau reservoir operations", "turtle flambeau drawdown",
           "turtle flambeau reservoir water level compliance", "P-2390 reservoir elevation report",
           "Big Falls turtle flambeau annual operations report"]
FIELDS = ["date", "series", "value", "unit", "source", "source_detail"]


def main():
    from playwright.sync_api import sync_playwright
    os.makedirs(RAW, exist_ok=True)
    hits = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        latest = []

        def on_response(r):
            if "Search/AdvancedSearch" in r.url:
                try:
                    latest.append(json.loads(r.text()))
                except Exception:
                    pass
        page.on("response", on_response)
        for text in QUERIES:
            latest.clear()
            q = "searchText=%s&dateType=filed_date&startDate=1990-01-01&endDate=2026-12-31" % text
            page.goto("https://elibrary.ferc.gov/eLibrary/search?q=" + urllib.parse.quote(q, safe=""),
                      wait_until="networkidle", timeout=90000)
            page.wait_for_timeout(3000)
            if not latest:
                print("no result for query:", text)
                continue
            for h in latest[-1]["searchHits"]:
                kinds = [c.get("documentType") for c in h.get("classTypes", [])]
                hits[h["acesssionNumber"]] = [h["filedDate"], h["description"], "; ".join(k for k in kinds if k)]
        browser.close()
    keep = {k: v for k, v in hits.items() if re.search(r"turtle|2390|UL96-17", v[1], re.I)}
    # Some descriptions name individual people (staff memos, approvals of named engineers).
    # Leave those rows out of the committed index; the filings are still on eLibrary.
    person = re.compile(r"\b(Mr|Ms|Mrs|Dr)\.|\bMemo\b|\bfrom [A-Z][a-z]+ [A-Z][a-z]+|\bapproving [A-Z][a-z]+ [A-Z]\.? [A-Z][a-z]+", re.I)
    dropped = [k for k, v in keep.items() if person.search(v[1])]
    keep = {k: v for k, v in keep.items() if k not in dropped}
    with open(os.path.join(RAW, "filings_index.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["accession", "filed", "description", "type"])
        for k in sorted(keep):
            w.writerow([k] + keep[k])
    with open(OUT, "w", newline="") as f:
        csv.writer(f).writerow(FIELDS)
    print("%d filings seen, %d about Turtle-Flambeau / P-2390 written to filings_index.csv (%d left out: names a person); 0 data points"
          % (len(hits), len(keep), len(dropped)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
