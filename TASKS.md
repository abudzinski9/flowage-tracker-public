# Flowage Tracker: units (eng-loop). Repo: abudzinski9/flowage-tracker-public (PUBLIC since Dec 8, 2026, 11:27 AM CT; live at https://abudzinski9.github.io/flowage-tracker-public/; branch main).

| Unit | AC | State | Waiting on |
|---|---|---|---|
| U1 scrape.py + fixtures + test | AC-1, AC-2 | done (self-check PASS) | Lemon audit |
| U2 backfill (wayback, usgs, tfftl, ferc) + check_history.py | AC-3, AC-4 | done (self-check PASS) | Lemon audit |
| U3 site + Playwright test + screenshots | AC-5 | done (self-check PASS) | - |
| U4 repo, gitleaks, content read, workflow | AC-6, AC-7 | done | - |
| U5 private Page preview + Lemon line | AC-8 | done | - |
| U6 box backup routine "Flowage tracker backup check" (daily 4:30 PM CT, `python3 /workspace/shared/projects/flowage-tracker-public/scripts/backup_check.py --local-push`) | AC-7 | needs a Grok Bot routine, not created by the builder | to be created |
| U9 date range control on level and outflow charts: 1W / 1M / 1Y / All + Custom From/To, clamped to data, empty state, window line shows range (asked Dec 7, 10:19 PM CT) | AC-5 | done (tests/test_site.py, 0 failures at 390x844 and 1280x900) | Lemon audit (code changed after the first audit request) |
| U7 go-live on GitHub Pages (steps below) | - | done Dec 8, 11:27 AM CT (Andrew OK; repo public, Pages on) | - |
| U8 open leads for more history: ask TFFTL Water Level Committee for the table behind their 2016-2018 graphs; ask FERC for CEII access (annual Dam Safety Surveillance reports) | - | not started | OK to contact anyone |

Archive: the earlier private repo `abudzinski9/flowage-tracker` (local copy in the project folder) is kept untouched and is not used by the workflows or the backup check.

## U7 go-live on GitHub Pages (gated on "Lemon PASS"; do not run before that)

GitHub Pages on a free GitHub account needs a PUBLIC repo. The Pages workflow `.github/workflows/pages.yml` only runs on manual dispatch, so making the repo public does not publish the site by itself.

1. Confirm Lemon PASS is recorded for the flowage tracker code. If not, stop.
2. Before the first publish, re-check the tree and history for anything personal:
   ```
   cd /workspace/shared/projects/flowage-tracker-public
   git pull --ff-only
   gitleaks detect --source . --no-banner
   # the two scrubbed names are listed in NOTES-private.md (not in git)
   for n in $(sed -n 's/^SCRUB-CHECK-NAMES: //p' NOTES-private.md); do
     git grep -i -F "$n" $(git rev-list --all) && echo "HIT: fix before go-live"
   done
   ```
3. Make the repo public:
   ```
   gh repo edit abudzinski9/flowage-tracker-public --visibility public --accept-visibility-change-consequences
   ```
4. Enable Pages with GitHub Actions as the source:
   ```
   gh api -X POST repos/abudzinski9/flowage-tracker-public/pages -f build_type=workflow
   ```
5. Drop the "noindex" line so search engines may list the site (optional, only if wanted):
   remove `<meta name="robots" content="noindex">` from `site/index.html`, commit, push.
6. Publish the site:
   ```
   gh workflow run pages.yml -R abudzinski9/flowage-tracker-public
   gh run list -R abudzinski9/flowage-tracker-public --workflow pages.yml --limit 1
   ```
7. Expected URL: https://abudzinski9.github.io/flowage-tracker-public/
   Check it in a phone-width window: current reading card, both charts, last-updated stamp.

## 2026-12-08

- Feedback section: card near the bottom of the page with one sentence, a "Send feedback by email" button (mailto: to the bots' inbox, subject "Flowage tracker feedback", body template plus "Latest reading on the page: <date>"), and a plain-text fallback address. Address is assembled in site/app.js, not written in index.html. Playwright checks in tests/test_site.py at 390x844 and 1280x900. Asked by Andrew Dec 8, 11:28 AM CT. Lemon review requested.
- App + iPhone widget (asked by Andrew Dec 8, 11:39 AM CT): PWA install (site/manifest.webmanifest, site/icons/ 180/192/512, apple-touch-icon, apple web-app meta tags, site/sw.js network-first with shell-only cache); Scriptable widget site/widget/flowage-widget.js (reads live data/readings.csv, small + medium, offline cache via FileManager, stale label after 2 days); Node harness tests/widget_harness.js; "Get the app and widget" section with install steps and a Copy widget code button. Lemon review requested.
- Transcribed Xcel series (asked by Andrew Dec 8, 1:00 PM CT): `data/xcel_transcribed.csv`, 8 dates 2026-11-12 to 2026-12-07, plotted on the lake-level chart as its own series "Xcel hydro page readings, hand-copied (transcribed)" with the note "Xcel's figures, transcribed manually from screenshots; may contain transcription errors." Not merged into readings.csv or history. Overlap check: only 2026-12-07 overlaps the daily log, and it matches exactly (1568.02 ft, 321 cfs, 33.2 °F); no overlap with Wayback points (latest 2020-11-13). Tests: loader, series separation, date ranges, scrub. Lemon audit: requested.
- Custom date range on iPhone + transcribed series on the outflow chart (Andrew, Dec 8, 1:14 PM CT). Custom From/To now listen to input, change, blur and focusout; the range controls are built once and updated in place (they used to be rebuilt on every render, replacing the date input); a custom range sets the x-axis to the chosen From/To. The transcribed series is now on both the lake-level and the dam-outflow chart. Service worker cache bumped to v2, network fetch uses cache: "no-cache", registration uses updateViaCache "none", one reload on controllerchange. New test: tests/test_webkit_iphone.py (WebKit, iPhone 15 Pro profile).
- Water-temperature chart + Drive screenshots (Andrew, Dec 8, 1:57 PM CT). New chart "Water temperature over time" (same 1W/1M/1Y/All/Custom, year buttons, legend, scope + window line) fed by daily.csv water_temp_f plus the 15 Wayback temperatures. 19 more Xcel hydro-page screenshots from a shared Drive folder: 10 new dates (2025-04-11 to 2025-07-30) appended to data/xcel_transcribed.csv (now 18 dates), 6 existing dates confirmed (11/30 sharper: 1567.92; 11/30 and 12/07 now high confidence). SW cache v3. Tests: temp chart in test_site, test_webkit_iphone, test_years_webkit. Lemon review requested.
- Readout reset (Dec 8, 2:06 PM CT). The "Tap a dot" readout under each time chart (lake level, dam outflow, water temperature) now goes back to the "Tap a dot to see its date, value and source." prompt when THAT chart's range changes (1W/1M/1Y/All, Custom and its dates, year buttons). A redraw for another reason (resize, another chart's controls) keeps the tapped reading. Service worker cache v4. New test: tests/test_readout_webkit.py (WebKit, iPhone 15 Pro). Lemon review requested.
