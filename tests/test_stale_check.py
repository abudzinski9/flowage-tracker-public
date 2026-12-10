"""Tests for scripts/stale_check.py (stale-data check, added 2026-12-10)."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCRIPT = os.path.join(ROOT, "scripts", "stale_check.py")
HEADER = "date,elevation_ft,outflow_cfs,full_pool_ft,water_temp_f,xcel_published_utc,source,fetched_at\n"
fails = 0


def run(csv_text, now):
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write(csv_text)
    p = subprocess.run([sys.executable, SCRIPT, "--readings", f.name, "--now", now],
                       capture_output=True, text=True)
    os.unlink(f.name)
    return p.returncode, (p.stdout + p.stderr).strip()


def check(name, ok, detail=""):
    global fails
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  " + detail))
    if not ok:
        fails += 1


dec8 = HEADER + (
    "2026-12-07,1568.02,321,1572,33.2,2026-12-07T16:55:43.000Z,xcel_hydro_page,2026-12-08T03:46:29Z\n"
    "2026-12-08,1568.04,321,1572,32.8,2026-12-08T16:40:33.000Z,xcel_hydro_page,2026-12-08T17:25:52Z\n")

# Xcel published Dec 8 10:40 AM CT. 30 h later = Dec 9 4:40 PM CT (22:40 UTC).
code, out = run(dec8, "2026-12-09T21:31:28Z")  # box run Dec 9 3:31 PM CT
check("28.8 h after Xcel published: fresh, exit 0", code == 0 and out.startswith("fresh:"), out)
code, out = run(dec8, "2026-12-09T22:41:00Z")
check("just over 30 h: stale, exit 1", code == 1 and out.startswith("STALE:"), out)
code, out = run(dec8, "2026-12-10T03:25:23Z")  # box run Dec 9 9:25 PM CT
check("Dec 9 9:25 PM CT box run: stale, exit 1", code == 1 and "2026-12-08" in out, out)
code, out = run(dec8, "2026-12-10T20:50:00Z")  # now, Dec 10 2:50 PM CT
check("Dec 10 afternoon: stale, exit 1", code == 1 and out.startswith("STALE:"), out)

# A new Dec 10 row makes it fresh again. Rows out of order: newest date wins.
dec10 = dec8 + "2026-12-10,1568.05,320,1572,32.5,2026-12-10T16:45:00.000Z,xcel_hydro_page,2026-12-10T21:20:00Z\n"
code, out = run(dec10, "2026-12-10T21:25:00Z")
check("new Dec 10 row: fresh, exit 0", code == 0 and "2026-12-10" in out, out)

# No published timestamp: noon CT on the date is used (Dec 8 12:00 PM CT = 18:00 UTC).
nopub = HEADER + "2026-12-08,1568.04,321,1572,32.8,,xcel_hydro_page,\n"
code, out = run(nopub, "2026-12-09T23:59:00Z")
check("no published time, 30.0 h after noon CT: fresh", code == 0, out)
code, out = run(nopub, "2026-12-10T00:01:00Z")
check("no published time, just over 30 h after noon CT: stale", code == 1, out)

code, out = run(HEADER, "2026-12-10T20:50:00Z")
check("empty readings file: exit 1, STALE", code == 1 and out.startswith("STALE:"), out)

# The workflow runs the check after the scrape step, even if the scrape failed.
wf = open(os.path.join(ROOT, ".github", "workflows", "scrape.yml")).read()
i_scrape = wf.find("python3 scripts/box_scrape.py")
i_stale = wf.find("python3 scripts/stale_check.py")
check("scrape.yml runs stale_check.py after the scrape step", 0 < i_scrape < i_stale)
check("stale step has if: always()", "if: always()" in wf[i_scrape:i_stale])

print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
