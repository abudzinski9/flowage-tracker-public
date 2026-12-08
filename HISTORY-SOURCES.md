# History sources: what was found and what was not (searched 2026-12-07)

Every point in `data/history.csv` has a `source` label. Row counts come from `python scripts/check_history.py`.
Rule: nothing is interpolated, smoothed or estimated. Graph images are not read off by eye.

## Found, and in the CSV

| Source label | What | Dates | How |
|---|---|---|---|
| `xcel_hydro_page` (data/readings.csv) | Xcel's live page: elevation, discharge, full pool, water temp | from 2026-12-07 | `scrape.py`, daily |
| `wayback_xcel_old_page` | Xcel's OLD hydro page (plain HTML table) as saved by the Wayback Machine. Elevation (ft), discharge (cfs), water temp (F) | 2015-10-14 to 2020-11-13, 15 distinct reading dates from 18 saved copies | `scripts/backfill_wayback.py` |
| `tfftl_newsletter` | One reading quoted in text in the Turtle Flambeau Flowage and Trude Lake Property Owners Association newsletter (Spring/Summer 2026): 1,567.88 ft and 577 cfs on 2026-03-05 | 2026-03-05 | `scripts/backfill_tfftl.py` (checks the numbers in the PDF) |
| `usgs_nwis_05357500` | USGS daily mean RIVER flow, Flambeau River at Flambeau Flowage, WI. Series `usgs_river_flow_cfs` (not dam outflow) | 1927-09-15 to 1961-09-29 | `scripts/backfill_usgs.py` |
| `usgs_nwis_05358000` | USGS daily mean RIVER flow, Flambeau River near Butternut, WI. Series `usgs_river_flow_cfs` | 1914-07-30 to 1938-11-13 | `scripts/backfill_usgs.py` |

URLs:
- Wayback index (CDX): https://web.archive.org/cdx/search/cdx?url=www.xcelenergy.com/energy_portfolio/electricity/hydro_level_and_discharge_rates (example copy: https://web.archive.org/web/20201112193759/https://www.xcelenergy.com/energy_portfolio/electricity/hydro_level_and_discharge_rates). Each copy used is in `source_detail`. Raw: the parsed table text of each copy is in `data/raw/wayback/`; the full saved pages are in `data/raw_full/` (not committed, they contain third-party script keys).
- USGS: https://waterdata.usgs.gov/monitoring-location/USGS-05357500 and https://waterdata.usgs.gov/monitoring-location/USGS-05358000, via https://waterservices.usgs.gov/nwis/dv/. Raw: `data/raw/usgs/`.
- TFFTL newsletter: https://tfftl.org/wp-content/uploads/2026/06/Final-Spring-Summer-2026-Driftwood-Newsletter.pdf. Excerpt: `data/raw/tfftl/`; full PDF in `data/raw_full/` (not committed, it names members).

## Found, but no data points (and why)

| Source | What it has | Why no points |
|---|---|---|
| Wayback copies of the new Xcel page (corporate.my.xcelenergy.com, wi.my.xcelenergy.com, my.xcelenergy.com), 20 copies 2020-2025 | The page shell | The numbers load with JavaScript after the page opens. The saved copies have no numbers (each checked by `backfill_wayback.py`; see `data/raw/wayback/captures_log.csv`). |
| Wayback copies of the old page from 2017-2018 (HTTP 301 redirects) | A redirect, no table | Nothing to read. |
| FERC eLibrary, project P-2390 (Big Falls; the Turtle-Flambeau Reservoir was added to this license) and docket UL96-17 | 135 filings about Turtle-Flambeau listed in `data/raw/ferc/filings_index.csv` (11 more left out of the list because their description names a person): dam safety inspections, emergency plans, a 2011 water quality report (read; no water-level data), dike design reports | The reports that could hold pool-level readings (annual Dam Safety Surveillance and Monitoring reports, e.g. accession 20110406-0423, 20130412-0313, 20140414-0162) are marked CEII (restricted) and are scanned images; the public cannot download them. Search: https://elibrary.ferc.gov/eLibrary/search . A request to FERC for CEII access could open them; not done. |
| TFFTL yearly elevation and discharge graphs, 2016-2018 | Weekly elevation and discharge as pictures. Pages: https://tfftl.org/tff-water-level-graph-2016/ , https://tfftl.org/tff-water-level-graph-2017/ , https://tfftl.org/tff-water-level-graphs-2018/ | Pictures only. Reading values off a graph would be an estimate. Their reference lines are used on the site (below). A request to TFFTL (Water Level Committee) for the table behind the graphs is the best lead for 2015-2019 weekly data. |
| WI DNR Turtle-Flambeau pages | https://dnr.wisconsin.gov/topic/lands/turtleflambeau/conditions only links to Xcel for water levels. The 2007 fishery plan gives the rules (below). | No level data. |
| USGS lake sites on the flowage (460344090124800, 460458090102700) | Water quality samples 2009-2010 only | No water level or flow series. |
| USGS Flambeau River near Bruce (05360500) | Daily flow 1951 to now | Far downstream (many other inputs). Not loaded. Could be added as another `usgs_river_flow_cfs` source. |
| USGS Flambeau River at Babbs Island (05358500) | Daily flow 1929-1975 | Downstream of Park Falls; not loaded to keep the site light. Easy to add in `backfill_usgs.py`. |

## Sourced reference lines used on the site
- Full pool 1572.0 ft: Xcel page and WI DNR 2007 fishery plan (https://dnr.wisconsin.gov/sites/default/files/topic/Watersheds/turtleFlambeauFlowageIron2007.pdf).
- Refill target 1571.5 ft by April 20: same DNR plan (MOU between CFIC and WI DNR).
- Maximum summer drawdown 1568.0 ft (4 ft): TFFTL elevation graph (https://tfftl.org/wp-content/uploads/2018/03/2017-TFF-Elevation-Year-Ending-101517.pdf) and the DNR plan ("not to exceed four feet"). The MOU allows up to 8 ft of winter drawdown (to about 1564.0 ft). These are limits, not a "normal range".

## Notes
- The reading date is the date Xcel prints ("Information last updated"), not the day the copy was saved. Xcel's Chippewa and Rest Lake numbers sit in the same record but are not stored.
- Xcel says its data is provisional and subject to revision.
