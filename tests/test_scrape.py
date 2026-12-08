"""Fixture tests for scrape.py. Run: python tests/test_scrape.py"""
import csv, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import scrape

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "qa", "fixtures")
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" " + detail if detail else ""))
    if not ok:
        failures.append(name)


def load(name):
    with open(os.path.join(FIX, name)) as f:
        return scrape.parse_cms(scrape.unwrap(json.load(f)))


tmp = tempfile.mkdtemp()
csv_path = os.path.join(tmp, "readings.csv")
raw_dir = os.path.join(tmp, "raw")

r = load("xcel_aura_2026-12-07.json")
check("F1 normal page parses", (r["date"], r["elevation_ft"], r["outflow_cfs"], r["full_pool_ft"], r["water_temp_f"])
      == ("2026-12-07", 1568.02, 321.0, 1572.0, 33.2), str(r["date"]))
check("F1 first save adds", scrape.save_reading(r, csv_path, raw_dir, "T1") == "added")
check("F1 second save is unchanged", scrape.save_reading(r, csv_path, raw_dir, "T2") == "unchanged")
rows = list(csv.DictReader(open(csv_path)))
check("F1 one row after two saves", len(rows) == 1)

r2 = load("xcel_revised_same_date.json")
check("F2 revised same date -> updated", scrape.save_reading(r2, csv_path, raw_dir, "T3") == "updated")
rows = list(csv.DictReader(open(csv_path)))
check("F2 still one row, new numbers", len(rows) == 1 and rows[0]["elevation_ft"] == "1567.9"
      and rows[0]["outflow_cfs"] == "330", str(rows))

r5 = load("xcel_next_day.json")
check("F5 next day adds a second row", scrape.save_reading(r5, csv_path, raw_dir, "T4") == "added")
rows = list(csv.DictReader(open(csv_path)))
check("F5 rows sorted by date", [x["date"] for x in rows] == ["2026-12-07", "2026-12-08"])

before = open(csv_path).read()
try:
    load("xcel_no_turtle.json")
    check("F3 missing Turtle item raises", False)
except ValueError as e:
    check("F3 missing Turtle item raises", "not found" in str(e), str(e))
try:
    load("xcel_bad_elevation.json")
    check("F4 absurd elevation raises", False)
except ValueError as e:
    check("F4 absurd elevation raises", "outside" in str(e), str(e))
check("failed parses leave the file untouched", open(csv_path).read() == before)

print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
