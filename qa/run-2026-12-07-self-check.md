# QA run 2026-12-07: builder self-check (not Lemon's audit)

Under test: repo abudzinski9/flowage-tracker (private archive); this copy: abudzinski9/flowage-tracker-public, base commit 10b6387 (qa files and README status added after)
Verified how: git rev-parse HEAD (10b638743e9876a6a9031195b962b3099595fed9); scrape.py sha256 prefix 3f9477a39d2c0801
Cut: CUT-2026-12-07.md   AC_IDS: AC-1..AC-8
STATUS: PASS (self-check by the author; Lemon's audit of the scraper and data code is still open)

| AC | Result | Proof |
|---|---|---|
| AC-1 | PASS | Plain HTTP `scrape.py --dry-run` gave 1568.02 ft, 321 cfs, 2026-12-07; the Playwright browser page showed the same (qa/ac1-browser-compare.txt) |
| AC-2 | PASS | second `scrape.py` run: "unchanged"; tests/test_scrape.py 10 checks, 0 failures (5 fixtures) |
| AC-3 | PASS | scripts/check_history.py exit 0 (output below) |
| AC-4 | PASS | HISTORY-SOURCES.md lists URL and found / not found for Wayback, FERC, USGS, WI DNR (plus TFFTL) |
| AC-5 | PASS | tests/test_site.py 0 failures at 390x844 and 1280x900; media/site-390x844.png, media/site-1280x900.png |
| AC-6 | PASS | repo PRIVATE, Pages not enabled (API 404), gitleaks 0 leaks (allowlist for Xcel's public content key in .gitleaks.toml) |
| AC-7 | PASS | two workflow_dispatch runs succeeded; the first committed 1 change (a timestamp in meta.json), fixed; the second made no commit |
| AC-8 | PASS | Page written; line added under "Code to audit" in the audit inbox |

## Raw output
```
== AC-1
reading: 2026-12-07 elevation 1568.02 ft, outflow 321.0 cfs, full pool 1572.0 ft, water temp 33.2 F (Xcel published 2026-12-07T16:55:43.000Z)
dry run: nothing written

BROWSER (Playwright, expanded Turtle-Flambeau item):
Turtle-Flambeau Flowage Data
opens in a new window

Elevation (feet): 1568.02
Discharge (cfs): 321
Full pool (feet): 1572
Water Temp (degrees Fahrenheit): 33.2 F

Information last updated: 12/07/26

scrape.py --dry-run (plain HTTP):
== AC-2
reading: 2026-12-07 elevation 1568.02 ft, outflow 321.0 cfs, full pool 1572.0 ft, water temp 33.2 F (Xcel published 2026-12-07T16:55:43.000Z)
result: unchanged
reading: 2026-12-07 elevation 1568.02 ft, outflow 321.0 cfs, full pool 1572.0 ft, water temp 33.2 F (Xcel published 2026-12-07T16:55:43.000Z)
result: unchanged
PASS F1 normal page parses 2026-12-07
PASS F1 first save adds
PASS F1 second save is unchanged
PASS F1 one row after two saves
PASS F2 revised same date -> updated
PASS F2 still one row, new numbers [{'date': '2026-12-07', 'elevation_ft': '1567.9', 'outflow_cfs': '330', 'full_pool_ft': '1572', 'water_temp_f': '33.2', 'xcel_published_utc': '2026-12-07T16:55:43.000Z', 'source': 'xcel_hydro_page', 'fetched_at': 'T3'}]
PASS F5 next day adds a second row
PASS F5 rows sorted by date
PASS F3 missing Turtle item raises Turtle-Flambeau item not found
PASS F4 absurd elevation raises elevation 15.68 outside (1500.0, 1600.0)
PASS failed parses leave the file untouched

0 failure(s)
== AC-3
history.csv rows: 21354
  tfftl_newsletter           elevation_ft                1 rows
  tfftl_newsletter           outflow_cfs                 1 rows
  usgs_nwis_05357500         usgs_river_flow_cfs     12434 rows
  usgs_nwis_05358000         usgs_river_flow_cfs      8873 rows
  wayback_xcel_old_page      elevation_ft               15 rows
  wayback_xcel_old_page      outflow_cfs                15 rows
  wayback_xcel_old_page      water_temp_f               15 rows
date range by source:
  tfftl_newsletter           2026-03-05 to 2026-03-05
  usgs_nwis_05357500         1927-09-15 to 1961-09-29
  usgs_nwis_05358000         1914-07-30 to 1938-11-13
  wayback_xcel_old_page      2015-10-14 to 2020-11-13
readings.csv rows (source xcel_hydro_page): 1 | range: ('2026-12-07', '2026-12-07')

OK: every row has a source and series, no duplicates, USGS kept separate
== AC-5

== 390x844
PASS 390x844 no console errors | []
PASS 390x844 current elevation equals newest CSV row | 1568.02 vs 1568.02
PASS 390x844 current outflow equals newest CSV row
PASS 390x844 stamp shows the reading date | Last updated: Xcel reading for Dec 7, 2026 · saved Dec 7, 9:46 PM CT
PASS 390x844 elevation chart point counts match CSV | chart (16, 1) csv (16, 1)
PASS 390x844 flow chart point counts match CSV | chart (16, 1) csv (16, 1)
PASS 390x844 season chart count equals elevation points
PASS 390x844 USGS chart count equals CSV rows for usgs_nwis_05357500
PASS 390x844 USGS gauge switch updates count
PASS 390x844 daily-log-only window shows only log rows
PASS 390x844 elev chart has source scope + window line | Source scope: lake level (feet above sea level) at the Turtle-Flambeau dam. Wind
PASS 390x844 flow chart has source scope + window line | Source scope: dam outflow / discharge (cfs). Window: Oct 14, 2015 to Dec 7, 2026
PASS 390x844 season chart has source scope + window line | Source scope: lake level, all sources. Window: Oct 14, 2015 to Dec 7, 2026. 17 r
PASS 390x844 usgs chart has source scope + window line | Source scope: USGS daily mean river flow (cfs), Flambeau River near Butternut, W
PASS 390x844 now card has a source scope line
PASS 390x844 no horizontal scroll | [390, 390]
PASS 390x844 tap on a dot shows date, value and source | Oct 14, 2015: 1568.68 ft (source: Xcel old page (Wayback copy))

== 1280x900
PASS 1280x900 no console errors | []
PASS 1280x900 current elevation equals newest CSV row | 1568.02 vs 1568.02
PASS 1280x900 current outflow equals newest CSV row
PASS 1280x900 stamp shows the reading date | Last updated: Xcel reading for Dec 7, 2026 · saved Dec 7, 9:46 PM CT
PASS 1280x900 elevation chart point counts match CSV | chart (16, 1) csv (16, 1)
PASS 1280x900 flow chart point counts match CSV | chart (16, 1) csv (16, 1)
PASS 1280x900 season chart count equals elevation points
PASS 1280x900 USGS chart count equals CSV rows for usgs_nwis_05357500
PASS 1280x900 USGS gauge switch updates count
PASS 1280x900 daily-log-only window shows only log rows
PASS 1280x900 elev chart has source scope + window line | Source scope: lake level (feet above sea level) at the Turtle-Flambeau dam. Wind
PASS 1280x900 flow chart has source scope + window line | Source scope: dam outflow / discharge (cfs). Window: Oct 14, 2015 to Dec 7, 2026
PASS 1280x900 season chart has source scope + window line | Source scope: lake level, all sources. Window: Oct 14, 2015 to Dec 7, 2026. 17 r
PASS 1280x900 usgs chart has source scope + window line | Source scope: USGS daily mean river flow (cfs), Flambeau River near Butternut, W
PASS 1280x900 now card has a source scope line
PASS 1280x900 no horizontal scroll | [1280, 1280]
PASS 1280x900 tap on a dot shows date, value and source | Oct 14, 2015: 1568.68 ft (source: Xcel old page (Wayback copy))

0 failure(s)
== AC-6
{"isPrivate":true,"visibility":"PRIVATE"}
{"message":"Not Found","documentation_url":"https://docs.github.com/rest/pages/pages#get-a-apiname-pages-site","status":"404"}gh: Not Found (HTTP 404)
10:14PM INF no leaks found

```

```yaml
verdict: PASS
sha: 10b638743e9876a6a9031195b962b3099595fed9
block_failed: []
warn_failed: []
fixtures_cut: [xcel_aura_2026-12-07, xcel_revised_same_date, xcel_no_turtle, xcel_bad_elevation, xcel_next_day]
```
