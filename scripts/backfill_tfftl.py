"""Backfill: one reading quoted in text by the Turtle Flambeau Flowage and Trude Lake
Property Owners Association (TFFTL) Driftwood newsletter, Spring/Summer 2026.

The newsletter says: "as of March 5, 2026: The pool was at 1,567.88 with a flow of 577
cubic feet per second". We read the PDF, check the numbers are in the text, and write them.
The TFFTL year graphs (2016-2018) are pictures only, so they are NOT read off (that would
be an estimate).

Usage: python scripts/backfill_tfftl.py
Needs: pdftotext (poppler).
The full PDF lives in data/raw_full/tfftl/ (not committed: it names association members).
The quoted passage is saved in data/raw/tfftl/driftwood-2026-excerpt.txt (committed).
To run again, download the PDF from the URL below into data/raw_full/tfftl/ first.
"""
import csv
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
PDF = os.path.join(ROOT, "data", "raw_full", "tfftl", "Driftwood-Spring-Summer-2026.pdf")
EXCERPT = os.path.join(ROOT, "data", "raw", "tfftl", "driftwood-2026-excerpt.txt")
OUT = os.path.join(ROOT, "data", "history_tfftl.csv")
URL = "https://tfftl.org/wp-content/uploads/2026/06/Final-Spring-Summer-2026-Driftwood-Newsletter.pdf"


def main():
    text = subprocess.run(["pdftotext", "-layout", PDF, "-"], capture_output=True, text=True).stdout
    flat = re.sub(r"\s+", " ", text)
    m = re.search(r"as of March 5, 2026.{0,200}?pool was at ([0-9,]+\.[0-9]+) with a flow of ([0-9]+)", flat)
    if not m:
        print("quote not found in PDF; nothing written")
        return 1
    elevation, flow = float(m.group(1).replace(",", "")), float(m.group(2))
    os.makedirs(os.path.dirname(EXCERPT), exist_ok=True)
    with open(EXCERPT, "w") as f:  # only the numbers sentence (the PDF text runs two columns together)
        f.write("Source: %s\nWater Level Committee update, as quoted: \"as of March 5, 2026: The pool was at %s with a flow of %s cubic feet per second (cfs)\"\n"
                % (URL, m.group(1), m.group(2)))
    detail = "TFFTL Driftwood newsletter Spring/Summer 2026, Water Level Committee update: " + URL
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "unit", "source", "source_detail"])
        w.writerow(["2026-03-05", "elevation_ft", elevation, "ft", "tfftl_newsletter", detail])
        w.writerow(["2026-03-05", "outflow_cfs", flow, "cfs", "tfftl_newsletter", detail])
    print("wrote 2 rows: 2026-03-05 elevation %s ft, outflow %s cfs" % (elevation, flow))
    return 0


if __name__ == "__main__":
    sys.exit(main())
