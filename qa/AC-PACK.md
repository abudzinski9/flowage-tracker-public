# AC pack for CUT-2026-12-08 (Flowage Tracker); AC-1 to AC-8 carry over from CUT-2026-12-07 (see CUT-2026-12-07.md)
AC-6 is superseded: since Andrew's Dec 8 go-live the repo is public and Pages is on (CUT-2026-12-08 AC-8: 0 leaks, public data only).
| AC | Steps | Expected | Severity |
|---|---|---|---|
| AC-1 | `python scrape.py --dry-run`; compare with `qa/ac1-browser-compare.txt` (Playwright run) | elevation, discharge, date equal the browser values | BLOCK |
| AC-2 | `python scrape.py` twice; `python tests/test_scrape.py` | 2nd run "unchanged"; all fixtures PASS (qa/fixtures/*) | BLOCK |
| AC-3 | `python scripts/check_history.py` | exit 0, counts per source, USGS only in usgs_river_flow_cfs | BLOCK |
| AC-4 | read `HISTORY-SOURCES.md` | URL + found/not found + reason for Wayback, FERC, USGS, WI DNR | BLOCK |
| AC-5 | `python tests/test_site.py` | 0 failures at 390x844 and 1280x900; screenshots in media/ | BLOCK |
| AC-6 | `gh repo view abudzinski9/flowage-tracker-public --json visibility`; `gitleaks detect`; read `git ls-files` | PRIVATE; 0 leaks; public data only; Pages off | BLOCK |
| AC-7 | read workflow + README schedule section; optional `workflow_dispatch` run | routine described; run adds 0 or 1 rows | WARN |
| AC-8 | Page link; line in the audit inbox | present | WARN |
Golden fixtures: qa/fixtures/xcel_aura_2026-12-07.json (real response), xcel_revised_same_date.json, xcel_no_turtle.json, xcel_bad_elevation.json, xcel_next_day.json.
| AC-9 (12-08) | compare `python3 scrape.py --dry-run` date with the live readings.csv | newest Xcel date has a live row within one run of posting | BLOCK |
| AC-10 (12-08) | read CUT-2026-12-08.md | public repo, box primary, 129 transcribed dates stated | WARN |
