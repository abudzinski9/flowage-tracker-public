# Flowage Tracker

**What it is:** a small site and a daily data logger for the Turtle-Flambeau Flowage (Wisconsin). It saves Xcel Energy's posted lake level (elevation, ft) and dam outflow (cfs) once a day, adds older history where any could be found (every point labelled with its source), and shows it all on a phone-friendly page: current reading with a lake gauge, level over time, outflow over time, same-time-of-year comparison, and a "last updated" stamp.

**Requested:** Dec 7, 2026, 9:42 PM CT: a public-facing website that tracks the Turtle-Flambeau Flowage water level and dam flow rates that Xcel Energy posts daily, with historical data where it can be found.

Source page: https://corporate.my.xcelenergy.com/s/energy/sources/hydro.

**Status (updated 2026-12-08):** first build done Dec 7, 2026, 10:20 PM CT and self-checked (qa/run-2026-12-07-self-check.md: PASS). This repo (`abudzinski9/flowage-tracker-public`) is PUBLIC, and the site is live on GitHub Pages at https://abudzinski9.github.io/flowage-tracker-public/ (go-live Dec 8, 2026, 11:27 AM CT, after Lemon's audit passed; steps in `TASKS.md`, unit U7). `abudzinski9/flowage-tracker` is the private archive of earlier work. Scraping (Dec 8, 2026, 9:05 PM CT): the box routine is now the primary scraper (`scripts/box_scrape.py`, about noon and 6 PM CT since Dec 11, 2026; before that 3:17 PM and 9:17 PM CT); the GitHub cron in `scrape.yml` is the backup (cron 18:30 and 00:30 UTC, 12:30 PM and 6:30 PM CST, since Dec 11, 2026), recommitted in 1e68689 to re-register a schedule that had never fired. Both upsert by date, one row per date. See "Schedule" below. See `CUT-2026-12-07.md` (acceptance checks), `TASKS.md` (units), `HISTORY-SOURCES.md` (what history was and was not found), `qa/` (check results).

## How to run (Windows, VS Code, Python 3.9+; scraper and checks use only the standard library)
```
python scrape.py                      # get today's reading from Xcel, update data/readings.csv
python scrape.py --dry-run            # print only
python tests/test_scrape.py           # fixture tests for the scraper

python scripts/backfill_wayback.py    # history: Wayback copies of Xcel's old page
python scripts/backfill_usgs.py       # history: USGS river flow (own series)
python scripts/backfill_tfftl.py      # history: one number from a 2026 association newsletter (needs pdftotext + the PDF, see the script)
python scripts/backfill_ferc.py       # FERC search (needs Playwright; finds no data points, see HISTORY-SOURCES.md)
python scripts/combine_history.py     # -> data/history.csv
python scripts/check_history.py       # row counts per source, labelling checks

python scripts/build_site_data.py     # copy data into site/data/
python -m http.server 8000            # then open http://localhost:8000/site/
python tests/test_site.py             # site test (needs: pip install playwright, playwright install chromium)
```

## Where the data comes from
- **Live (daily):** Xcel Energy hydro page. The numbers are not in the page HTML. The page asks Salesforce for a CMS item (content key `MCHDURTK7LIJAZLJCZSBVANJ5M54`) and fills them in with JavaScript. `scrape.py` makes the same request with plain HTTP (no browser), reads Turtle-Flambeau's elevation, discharge, full pool and water temp, and the "Information last updated" date. A direct public CMS URL is the backup path inside the script.
- **History:** Wayback Machine copies of Xcel's old page (2015-2020), USGS river-flow gauges (1914-1961), one newsletter quote. Details, URLs and the "not found" list: `HISTORY-SOURCES.md`.
- **Hand-copied Xcel readings, blended into the daily series** (Andrew, Dec 8, 1:24 PM CT: "just blend the data as the same source"). `data/xcel_transcribed.csv` holds Xcel's own published hydro-page figures for earlier days, copied by hand from screenshots. `scripts/build_site_data.py` merges it with `data/readings.csv` into `site/data/daily.csv`, which the site charts read as ONE Xcel daily series (same dots, same line, one legend entry). Rules: a date that is in both files keeps the scraped value (so 2026-12-07 is scraped); low-confidence hand-copied rows (none at the moment; the rule is covered by a fixture test) are rounded half up, elevation to 0.1 ft and water temperature to the nearest 1 °F (38.5 becomes 39), discharge as read. `daily.csv` has a `provenance` column (`scraped` or `transcribed`) that is not shown anywhere on the site. `data/readings.csv` is never edited by this step (the scraper owns it), and the iPhone widget still reads `site/data/readings.csv`, scraped rows only. `data/xcel_transcribed.csv` keeps its original values and `read_confidence` so it can be re-checked.
- Xcel says its data is provisional and can be revised. If the same date is read again with new numbers, the newest numbers replace the row.

## Files
- `data/readings.csv`: live log, one row per date. `date, elevation_ft, outflow_cfs, full_pool_ft, water_temp_f, xcel_published_utc, source, fetched_at`.
- `data/xcel_transcribed.csv`: hand-copied Xcel hydro-page readings (original values + `read_confidence`). Merged into `site/data/daily.csv` at build time; see above.
- `site/data/daily.csv`: the site's daily series = scraped readings + hand-copied Xcel readings, with a hidden `provenance` column.
- `data/history.csv`: all backfill points, long format. `date, series, value, unit, source, source_detail`. Series: `elevation_ft`, `outflow_cfs`, `water_temp_f`, and `usgs_river_flow_cfs` (river flow at a USGS gauge; not the same as dam outflow, never mixed in).
- `data/raw/`: raw downloads or excerpts for each source. `data/raw_full/` (not in git) holds full saved pages and PDFs.
- `site/`: the static site (plain HTML/JS/CSS, no libraries). `media/`: test screenshots.

## Date ranges on the level and outflow charts (added Dec 7, 2026, 10:19 PM CT)
- Quick buttons **1W / 1M / 1Y / All** and a **Custom** button that opens native From / To date pickers (phone-friendly).
- 1W, 1M and 1Y count back from the newest reading in that chart. The date inputs are limited to the data's first and last dates, and a typed date outside that is pulled back in. If From is after To, the other end moves to match.
- Each chart opens on 1Y if the last year has readings, otherwise on All. Today that is 1Y.
- The window line under each chart shows the chosen range, e.g. "Window: Jan 1, 2019 to Jan 1, 2021 (custom). 9 readings shown ...".
- A range with no readings shows "No readings in this date range." in the chart, and the window line gives the nearest reading before and after it. Nothing is filled in.
- The same-time-of-year chart and the old USGS river-flow section have no range control.

## Water temperature chart and more hand-copied readings (added Dec 8, 2026)
- New chart "Water temperature over time" under the dam-outflow chart, same look and controls as the other two: 1W / 1M / 1Y / All / Custom, year buttons, the legend, and the "Source scope ... Window ..." line. It plots every dated temperature reading: the scraped daily log, the hand-copied Xcel readings (one merged daily series, no provenance shown) and the 15 temperatures from the Wayback copies of Xcel's old page (2015-2020, shown as separate single dots). Values are degrees Fahrenheit.
- 10 more Xcel hydro-page readings (2025-04-11 to 2025-07-30) were added to `data/xcel_transcribed.csv` from full-resolution screenshots, so it now has 18 dates (2025-04-11 to 2026-12-07). The same screenshots also confirmed 2026-11-24, 11-30 (elevation 1567.92, was read as 1567.90 from a low-res image) and 12-02 to 12-07, so only 2026-11-18 is still low confidence. Screenshots without a readable "Information last updated" date are skipped. The raw screenshots stay on the box only.
- 2026-09-22: two screenshots of that date differed (1568.09 ft / 307 cfs / 56.6 F and 1568.05 / 306 / 56.9). The row is their mean, 1568.07 ft / 307 cfs / 56.8 F (flow and temperature rounded half up). `data/xcel_transcribed.csv` and `site/data/daily.csv` carry a `note` column saying "mean of two same-date screenshots"; it is not shown on the site. Service worker cache is now v6.
- 111 more Xcel hydro-page dates (2025-08-01 to 2026-11-11, filling most of the gap between 2025-07 and 2026-11) were added to `data/xcel_transcribed.csv` from a shared folder of 149 full-resolution screenshots (transcribed by a reader of the site). It now has 129 dates, 2025-04-11 to 2026-12-07; every date is read_confidence high, and 2026-11-18 was upgraded from low because a sharp screenshot has the same numbers. Where several screenshots show the same date, one is used; 19 extra files were identical and 1 pair differed (2026-09-22; the screenshot taken that day was kept). Values are stored as the page shows them (three have extra decimals: 1571.322 ft, 54.31 F, 54.66 F). The daily series is still one line on the level, outflow and temperature charts; dots more than 7 days apart are not joined. The screenshots, the per-file log and the issues list stay on the box only (`data/raw_local/`, gitignored). Service worker cache is now v5.

## Readout under the charts (Dec 8, 2026)
- Tapping a dot shows its date, value and source under that chart. When the chart's range changes (1W / 1M / 1Y / All / Custom or a year button) the readout goes back to "Tap a dot to see its date, value and source." so it never shows a reading from the old window. Test: `tests/test_readout_webkit.py`.

## Year buttons (added Dec 8, 2026)
- Under the 1W / 1M / 1Y / All / Custom row on the lake-level, dam-outflow and water-temperature charts there is a row of year buttons: **All years** plus every year that has data in that chart (2015, 2016, 2017, 2019, 2020, 2025, 2026). The row scrolls sideways on a phone.
- Tapping a year sets the chart's custom range to Jan 1 - Dec 31 of that year. Tapping All years shows all history. A year button is shown as selected only while the range is exactly that year (or All years while the range is All), so using 1W/1M/1Y/All or typing other custom dates clears it.
- The old USGS river-flow section (1914-1961) has no year row; it keeps its gauge buttons.

## Schedule (same pattern as the Spotify logger)
- **Primary (since Dec 8, 2026, 9 PM CT): box routine** at about noon and 6 PM CT (12:00 PM and 6:00 PM CT; changed Dec 11, 2026, before that 3:17 PM and 9:17 PM CT) running `python3 /workspace/shared/projects/flowage-tracker-public/scripts/box_scrape.py`. It always scrapes (no 20-hour skip), upserts by date into `data/readings.csv`, rebuilds `site/data/`, commits and pushes only the data files (`data/readings.csv`, `data/raw/xcel/`, `site/data/`). Since Dec 9, 2026 it does this from a dedicated clean git worktree (a separate checkout beside the repo, `../flowage-tracker-public-scrape-worktree`) reset to freshly fetched `origin/main`: the scraped row is upserted by date on top of the remote data (every other remote date stays; no rebase and no `-X theirs`), it commits on top of `origin/main`, and before pushing it checks that `origin/main..HEAD` is exactly one commit touching only data paths, otherwise it stops with exit 1. The main working copy's branch and files are never changed, so stray local commits there are never pushed. A rejected push refetches, re-applies the row and retries. The GitHub backup `scrape.yml` runs this same script. It dispatches the pages workflow when data was pushed or the live site's `data/readings.csv` differs from the repo. If the push keeps failing it dispatches the GitHub scrape workflow instead. Log: `box-scrape.log` (gitignored).
- **Backup: `.github/workflows/scrape.yml`** on GitHub, cron 18:30 and 00:30 UTC (12:30 PM and 6:30 PM CST in winter; 30 min after each box run, changed Dec 11, 2026, before that 17:47, 21:17 and 03:17 UTC) and manual dispatch. Since Dec 9, 2026 it runs the same `scripts/box_scrape.py` (same `scrape.py` upsert by date, same clean-worktree publish and data-only guard): one row per date, and no commit when nothing changed. If it pushes data it dispatches the pages workflow. It uses no secrets.
- GitHub's scheduler had never started a run (0 schedule-event runs from the repo's creation on Dec 7, 2026, 10:20 PM CT through Dec 8). `scrape.yml` was recommitted on Dec 8 to re-register the schedule.
- Older box backup: `scripts/backup_check.py --local-push` (skips when a scrape succeeded in the last 20 hours). Replaced as the daily job by `scripts/box_scrape.py`.
- Test that both paths on the same date leave one row: `python3 tests/test_two_scrapers_one_row.py`.

## Rules
Public data only in git. No keys, no personal, finance, betting or SpaceX data. Nothing hosted until the code audit passes.
