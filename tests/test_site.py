"""Playwright test for the site (AC-5). Run: python tests/test_site.py
Starts its own local server on a free port, tests at 390x844 and 1280x900, saves screenshots in media/.
Needs: pip install playwright && playwright install chromium
"""
import csv
import functools
import json
import struct
import http.server
import os
import re
import sys
import threading
from urllib.parse import parse_qs, unquote
from datetime import datetime

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" | " + detail) if detail else ""))
    if not ok:
        failures.append(name)


def expected_counts():
    live = list(csv.DictReader(open(os.path.join(ROOT, "site", "data", "readings.csv"), newline="")))
    hist = list(csv.DictReader(open(os.path.join(ROOT, "site", "data", "history.csv"), newline="")))
    out = {}
    for series, key in (("elevation_ft", "elevation_ft"), ("outflow_cfs", "outflow_cfs")):
        live_dates = {r["date"] for r in live if r[key] != ""}
        n_live = len(live_dates)
        n_old = len([r for r in hist if r["series"] == series and r["date"] not in live_dates])
        out[series] = (n_old, n_live)
    out["usgs"] = {}
    for r in hist:
        if r["series"] == "usgs_river_flow_cfs":
            out["usgs"][r["source"]] = out["usgs"].get(r["source"], 0) + 1
    newest = sorted(live, key=lambda r: r["date"])[-1]
    return out, newest, len(live)


from datetime import timedelta


def series_dates(series):
    """Dates (ISO) the site plots for a series: live rows plus history rows on other dates."""
    live = list(csv.DictReader(open(os.path.join(ROOT, "site", "data", "readings.csv"), newline="")))
    hist = list(csv.DictReader(open(os.path.join(ROOT, "site", "data", "history.csv"), newline="")))
    live_dates = {r["date"] for r in live if r[series] != ""}
    dates = set(live_dates)
    for r in hist:
        if r["series"] == series and r["date"] not in live_dates:
            dates.add(r["date"])
    return sorted(dates)


def shift_back(d, mode):
    if mode == "1w":
        return d - timedelta(days=7)
    months = 1 if mode == "1m" else 12
    y, m = d.year, d.month - months
    while m <= 0:
        m += 12
        y -= 1
    import calendar
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def expected_quick(series, mode):
    dates = series_dates(series)
    if mode == "all" or not dates:
        return len(dates)
    newest = datetime.strptime(dates[-1], "%Y-%m-%d")
    start = shift_back(newest, mode).strftime("%Y-%m-%d")
    return len([x for x in dates if start <= x <= dates[-1]])


def expected_custom(series, a, b):
    return len([x for x in series_dates(series) if a <= x <= b])


def pressed(page, key):
    out = []
    for btn in page.query_selector_all('.win[data-chart="%s"] button[aria-pressed="true"]' % key):
        out.append(btn.get_attribute("data-range"))
    return out


def count(page, key):
    return int(page.locator("#chart-" + key).get_attribute("data-count"))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    handler = functools.partial(Quiet, directory=ROOT)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/site/" % port
    exp, newest, n_live_rows = expected_counts()
    os.makedirs(os.path.join(ROOT, "media"), exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, vp, scale in (("390x844", {"width": 390, "height": 844}, 2), ("1280x900", {"width": 1280, "height": 900}, 1)):
            print("\n== %s" % name)
            page = browser.new_page(viewport=vp, device_scale_factor=scale)
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url, wait_until="networkidle")
            page.wait_for_selector("body[data-ready]")
            check(name + " no console errors", not errors, str(errors))
            check(name + " current elevation equals newest CSV row", page.inner_text("#now-elev") == newest["elevation_ft"],
                  "%s vs %s" % (page.inner_text("#now-elev"), newest["elevation_ft"]))
            check(name + " current outflow equals newest CSV row", page.inner_text("#now-flow") == newest["outflow_cfs"])
            d = datetime.strptime(newest["date"], "%Y-%m-%d")
            stamp = page.inner_text("#stamp")
            # ---- date ranges (1W / 1M / 1Y / All / Custom) ----
            for key, series in (("elev", "elevation_ft"), ("flow", "outflow_cfs")):
                labels = [b.inner_text() for b in page.query_selector_all('.win[data-chart="%s"] button' % key)]
                check(name + " %s range buttons are 1W 1M 1Y All Custom" % key, labels == ["1W", "1M", "1Y", "All", "Custom"], str(labels))
                want_default = "1y" if expected_quick(series, "1y") else "all"
                check(name + " %s default range is 1Y if it has data, else All" % key, pressed(page, key) == [want_default], str(pressed(page, key)))
                for mode in ("1w", "1m", "1y", "all"):
                    page.click('.win[data-chart="%s"] button[data-range="%s"]' % (key, mode))
                    got, want = count(page, key), expected_quick(series, mode)
                    check(name + " %s %s point count matches CSV" % (key, mode.upper()), got == want, "chart %d csv %d" % (got, want))
                    scope = page.inner_text("#scope-" + key)
                    check(name + " %s %s window line names the range" % (key, mode.upper()), "Window:" in scope and (got > 0 or "0 readings in this range" in scope), scope[:140])
                    check(name + " %s %s is the only pressed button" % (key, mode.upper()), pressed(page, key) == [mode], str(pressed(page, key)))
                page.click('.win[data-chart="%s"] button[data-range="custom"]' % key)
                check(name + " %s Custom shows From and To date inputs" % key,
                      page.locator("#range-%s-from" % key).is_visible() and page.locator("#range-%s-to" % key).is_visible())
                dates = series_dates(series)
                check(name + " %s date inputs are limited to the data range" % key,
                      page.get_attribute("#range-%s-from" % key, "min") == dates[0] and page.get_attribute("#range-%s-from" % key, "max") == dates[-1],
                      "%s..%s" % (page.get_attribute("#range-%s-from" % key, "min"), page.get_attribute("#range-%s-from" % key, "max")))
                # custom range with data: 2019-01-01 to 2021-01-01
                page.fill("#range-%s-from" % key, "2019-01-01")
                page.fill("#range-%s-to" % key, "2021-01-01")
                got, want = count(page, key), expected_custom(series, "2019-01-01", "2021-01-01")
                check(name + " %s custom 2019-01-01..2021-01-01 point count matches CSV" % key, got == want and want > 0, "chart %d csv %d" % (got, want))
                scope = page.inner_text("#scope-" + key)
                check(name + " %s custom window line shows the chosen dates" % key, "Jan 1, 2019 to Jan 1, 2021 (custom)" in scope, scope[:160])
                # custom range with no data: 2021-01-01 to 2025-12-31
                page.fill("#range-%s-from" % key, "2021-01-01")
                page.fill("#range-%s-to" % key, "2025-12-31")
                got, want = count(page, key), expected_custom(series, "2021-01-01", "2025-12-31")
                svg_text = page.locator("#chart-" + key).text_content()
                check(name + " %s empty custom range: 0 points and empty-state message" % key,
                      got == 0 and want == 0 and "No readings in this date range." in svg_text, "chart %d csv %d" % (got, want))
                scope = page.inner_text("#scope-" + key)
                check(name + " %s empty custom range: window line says 0 readings" % key, "0 readings in this range" in scope and "(custom)" in scope, scope[:200])
                page.locator("#" + key + "-h").scroll_into_view_if_needed()
                page.screenshot(path=os.path.join(ROOT, "media", "range-empty-%s-%s.png" % (key, name)))
                # clamp: a From date before the data starts is pulled to the first data date
                page.fill("#range-%s-from" % key, "2000-01-01")
                check(name + " %s From before data is clamped to first data date" % key, page.input_value("#range-%s-from" % key) == dates[0],
                      page.input_value("#range-%s-from" % key))
                page.click('.win[data-chart="%s"] button[data-range="all"]' % key)
            check(name + " stamp shows the reading date", ("%s %d, %d" % (d.strftime("%b"), d.day, d.year)) in stamp, stamp)
            n_old, n_live = exp["elevation_ft"]
            svg = page.locator("#chart-elev")
            got = (int(svg.get_attribute("data-count-0")), int(svg.get_attribute("data-count-1")))
            check(name + " elevation chart point counts match CSV", got == (n_old, n_live), "chart %s csv %s" % (got, (n_old, n_live)))
            n_old, n_live = exp["outflow_cfs"]
            svg = page.locator("#chart-flow")
            got = (int(svg.get_attribute("data-count-0")), int(svg.get_attribute("data-count-1")))
            check(name + " flow chart point counts match CSV", got == (n_old, n_live), "chart %s csv %s" % (got, (n_old, n_live)))
            total = sum(exp["elevation_ft"])
            check(name + " season chart count equals elevation points", int(page.locator("#chart-season").get_attribute("data-count")) == total)
            src = "usgs_nwis_05357500"
            check(name + " USGS chart count equals CSV rows for " + src, int(page.locator("#chart-usgs").get_attribute("data-count")) == exp["usgs"][src])
            page.click("text=Butternut 1914")
            src = "usgs_nwis_05358000"
            check(name + " USGS gauge switch updates count", int(page.locator("#chart-usgs").get_attribute("data-count")) == exp["usgs"][src])
            for key in ("elev", "flow", "season", "usgs"):
                text = page.inner_text("#scope-" + key)
                check(name + " %s chart has source scope + window line" % key, "Source scope:" in text and "Window:" in text, text[:80])
            check(name + " now card has a source scope line", "Source scope:" in page.inner_text("#now-src"))
            scroll = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
            check(name + " no horizontal scroll", scroll[0] <= scroll[1], str(scroll))
            # tap a dot: info line changes
            box = page.locator("#chart-elev circle.pt, #chart-elev rect.pt").first.bounding_box()
            page.locator("#chart-elev circle.pt, #chart-elev rect.pt").first.scroll_into_view_if_needed()
            box = page.locator("#chart-elev circle.pt, #chart-elev rect.pt").first.bounding_box()
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            info = page.inner_text("#info-elev")
            check(name + " tap on a dot shows date, value and source", re.search(r"\d{4}: [\d.]+ ft \(source: ", info) is not None, info)
            # ---- feedback section (mailto) ----
            fb = page.locator("#feedback")
            check(name + " feedback section exists and is visible", fb.count() == 1 and fb.is_visible())
            check(name + " feedback heading is Feedback", page.inner_text("#feedback h2").strip() == "Feedback", page.inner_text("#feedback h2"))
            btn = page.locator("#feedback-link")
            check(name + " feedback button is visible", btn.is_visible() and btn.inner_text().strip() != "", btn.inner_text())
            href = btn.get_attribute("href") or ""
            check(name + " feedback button href is a mailto link", href.startswith("mailto:"), href)
            to, _, query = href[len("mailto:"):].partition("?")
            q = parse_qs(query, keep_blank_values=True)
            want_body = ("What I was looking at:\n\nWhat's wrong or what I'd like to see:\n\n"
                         "Latest reading on the page: %s %d, %d\n" % (d.strftime("%b"), d.day, d.year))
            want_addr = "abudzinski@mail.grokbot.com"  # written out here so a wrong split in app.js cannot pass
            check(name + " mailto address decodes to the bot inbox", unquote(to) == want_addr, unquote(to))
            check(name + " mailto subject decodes to 'Flowage tracker feedback'", q.get("subject") == ["Flowage tracker feedback"], str(q.get("subject")))
            check(name + " mailto body decodes to the template plus latest reading date", q.get("body") == [want_body], repr(q.get("body")))
            fb_text = fb.inner_text()
            check(name + " feedback fallback shows the address as plain text",
                  page.locator("#feedback-fallback").is_visible() and want_addr in fb_text, fb_text.replace("\n", " | "))
            raw_html = open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8").read()
            check(name + " index.html has no literal feedback address", want_addr not in raw_html.lower())
            vw = vp["width"]
            over = page.evaluate("""() => {
              const vw = document.documentElement.clientWidth, bad = [];
              document.querySelectorAll("#feedback, #feedback *").forEach(e => {
                const r = e.getBoundingClientRect();
                if (r.width && (r.right > vw + 0.5 || r.left < -0.5)) bad.push(e.id || e.className || e.tagName);
              });
              const f = document.getElementById("feedback");
              return {bad: bad, secScroll: [f.scrollWidth, f.clientWidth], page: [document.documentElement.scrollWidth, window.innerWidth]};
            }""")
            check(name + " feedback section has no horizontal overflow",
                  not over["bad"] and over["secScroll"][0] <= over["secScroll"][1] and over["page"][0] <= over["page"][1], str(over))
            # ---- get the app and widget (PWA + Scriptable) ----
            ga = page.locator("#get-app")
            check(name + " get-app section exists and is visible", ga.count() == 1 and ga.is_visible())
            check(name + " get-app heading", page.inner_text("#get-app h2").strip() == "Get the app and widget", page.inner_text("#get-app h2"))
            sums = [x.inner_text().strip() for x in page.query_selector_all("#get-app summary")]
            check(name + " get-app has two collapsed step blocks (app, widget)",
                  len(sums) == 2 and page.locator("#get-app details[open]").count() == 0, str(sums))
            for d in page.query_selector_all("#get-app summary"):
                d.click()
            steps = [li.inner_text().strip() for li in page.query_selector_all("#get-app li")]
            check(name + " get-app steps open and are numbered lists", len(steps) == 8 and page.locator("#get-app ol.steps").count() == 2, "%d steps" % len(steps))
            base = url  # http://127.0.0.1:port/site/
            links = page.evaluate("[document.getElementById('widget-script-link').href]")
            check(name + " widget script links point at widget/flowage-widget.js",
                  all(l == base + "widget/flowage-widget.js" for l in links), str(links))
            btn_script = page.get_attribute("#copy-widget", "data-script")
            check(name + " copy button points at widget/flowage-widget.js",
                  btn_script == "widget/flowage-widget.js" and page.locator("#copy-widget").is_visible(), str(btn_script))
            try:
                page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base.rstrip("/").rsplit("/site", 1)[0])
            except Exception as e:
                print("note: clipboard permissions not granted: %s" % e)
            page.click("#copy-widget")
            page.wait_for_function("document.getElementById('copy-status').textContent.length > 0")
            status = page.inner_text("#copy-status")
            try:
                clip = page.evaluate("navigator.clipboard.readText()")
            except Exception as e:
                clip = "(clipboard read failed: %s)" % e
            script_text = open(os.path.join(ROOT, "site", "widget", "flowage-widget.js"), encoding="utf-8").read()
            check(name + " copy button copies the widget script text", clip == script_text and status.startswith("Copied."),
                  "status: %s | clipboard %d chars, script %d chars" % (status, len(clip), len(script_text)))
            over = page.evaluate("""() => {
              const vw = document.documentElement.clientWidth, bad = [];
              document.querySelectorAll("#get-app, #get-app *").forEach(e => {
                const r = e.getBoundingClientRect();
                if (r.width && (r.right > vw + 0.5 || r.left < -0.5)) bad.push(e.id || e.className || e.tagName);
              });
              const g = document.getElementById("get-app");
              return {bad: bad, secScroll: [g.scrollWidth, g.clientWidth], page: [document.documentElement.scrollWidth, window.innerWidth]};
            }""")
            check(name + " get-app section (open) has no horizontal overflow",
                  not over["bad"] and over["secScroll"][0] <= over["secScroll"][1] and over["page"][0] <= over["page"][1], str(over))
            ga.scroll_into_view_if_needed()
            page.screenshot(path=os.path.join(ROOT, "media", "app-widget-local-%s.png" % name))
            # ---- PWA: manifest, icons, apple tags ----
            man_href = page.get_attribute('link[rel="manifest"]', "href")
            resp = page.request.get(base + man_href)
            check(name + " manifest loads (200)", resp.status == 200, "%s %s" % (man_href, resp.status))
            try:
                man = json.loads(resp.text())
            except Exception as e:
                man = {}
                check(name + " manifest parses as JSON", False, str(e))
            else:
                check(name + " manifest parses as JSON", True)
            man_url = base + man_href
            from urllib.parse import urljoin
            start = urljoin(man_url, man.get("start_url", ""))
            scope = urljoin(man_url, man.get("scope", ""))
            check(name + " manifest start_url and scope resolve to the site folder", start == base and scope == base, "%s | %s" % (start, scope))
            check(name + " manifest display standalone, has name and short_name",
                  man.get("display") == "standalone" and bool(man.get("name")) and bool(man.get("short_name")),
                  "%s | %s | %s" % (man.get("display"), man.get("name"), man.get("short_name")))
            icon_sizes = []
            for ic in man.get("icons", []):
                ir = page.request.get(urljoin(man_url, ic["src"]))
                w = h = None
                if ir.status == 200:
                    b = ir.body()
                    if b[:8] == b"\x89PNG\r\n\x1a\n":
                        w, h = struct.unpack(">II", b[16:24])
                icon_sizes.append((ic["sizes"], ir.status, "%sx%s" % (w, h)))
            check(name + " manifest icons 180/192/512 return 200 and are PNGs of that size",
                  sorted(x[0] for x in icon_sizes) == ["180x180", "192x192", "512x512"] and all(x[1] == 200 and x[0] == x[2] for x in icon_sizes),
                  str(icon_sizes))
            apple = page.get_attribute('link[rel="apple-touch-icon"]', "href")
            ar = page.request.get(base + apple) if apple else None
            check(name + " apple-touch-icon is set and returns 200", bool(apple) and ar.status == 200, "%s %s" % (apple, ar.status if ar else None))
            metas = page.evaluate("""() => ({
              capable: (document.querySelector('meta[name="apple-mobile-web-app-capable"]') || {}).content,
              bar: (document.querySelector('meta[name="apple-mobile-web-app-status-bar-style"]') || {}).content,
              title: (document.querySelector('meta[name="apple-mobile-web-app-title"]') || {}).content,
              theme: (document.querySelector('meta[name="theme-color"]') || {}).content
            })""")
            check(name + " apple web-app meta tags (capable, status bar, title) and theme-color",
                  metas["capable"] == "yes" and bool(metas["bar"]) and metas["title"] == "Flowage" and metas["theme"] == man.get("theme_color"), str(metas))
            sw = page.request.get(base + "sw.js")
            check(name + " service worker file is served", sw.status == 200, str(sw.status))
            # ---- transcribed Xcel series (separate series on the level chart) ----
            tr_rows = list(csv.DictReader(open(os.path.join(ROOT, "site", "data", "xcel_transcribed.csv"), newline="")))
            tr_dates = [r["info_last_updated"] for r in tr_rows]
            check(name + " transcribed CSV columns are date, elevation, discharge, temp, confidence",
                  list(tr_rows[0].keys()) == ["info_last_updated", "elevation_ft", "discharge_cfs", "water_temp_f", "read_confidence"], str(list(tr_rows[0].keys())))
            check(name + " transcribed dates are ISO, sorted and unique",
                  all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) for d in tr_dates) and tr_dates == sorted(set(tr_dates)), str(tr_dates))
            check(name + " transcribed confidence is high or low", all(r["read_confidence"] in ("high", "low") for r in tr_rows))
            n_low = len([r for r in tr_rows if r["read_confidence"] == "low"])
            page.click('.win[data-chart="elev"] button[data-range="all"]')
            svg = page.locator("#chart-elev")
            marks = page.locator('#chart-elev circle[data-series="xcel_transcribed"]')
            check(name + " transcribed series is drawn on the level chart (all points)",
                  svg.get_attribute("data-count-transcribed") == str(len(tr_rows)) and marks.count() == len(tr_rows),
                  "attr %s markers %d csv %d" % (svg.get_attribute("data-count-transcribed"), marks.count(), len(tr_rows)))
            check(name + " transcribed low-confidence markers are marked low",
                  page.locator('#chart-elev circle[data-series="xcel_transcribed"][data-confidence="low"]').count() == n_low, str(n_low))
            open_ok = page.eval_on_selector_all('#chart-elev circle[data-series="xcel_transcribed"]',
                                                "els => els.length > 0 && els.every(e => e.getAttribute('fill') === '#fff')")
            dash_ok = page.eval_on_selector_all('#chart-elev path[stroke-dasharray="5 4"]', "els => els.length === 1")
            check(name + " transcribed markers are open circles and its line is dashed", open_ok and dash_ok)
            legend = page.inner_text("#legend-elev")
            note = page.inner_text("#transcribed-note-elev")
            check(name + " legend has the transcribed series", "Xcel hydro page readings, hand-copied (transcribed)" in legend, legend.replace("\n", " | "))
            check(name + " note says transcribed manually and may contain transcription errors",
                  "transcribed manually from screenshots" in note and "may contain transcription errors" in note, note)
            # series separation: the main series counts still equal readings.csv + history.csv
            n_old, n_live = exp["elevation_ft"]
            got = (int(svg.get_attribute("data-count-0")), int(svg.get_attribute("data-count-1")))
            check(name + " main elevation series (older, daily log) unchanged by the transcribed series", got == (n_old, n_live), "chart %s csv %s" % (got, (n_old, n_live)))
            check(name + " flow chart has the transcribed series too (discharge)",
                  page.locator('#chart-flow circle[data-series="xcel_transcribed"]').count() == len(tr_rows)
                  and page.locator("#chart-flow").get_attribute("data-count-transcribed") == str(len(tr_rows)))
            same_file = open(os.path.join(ROOT, "data", "readings.csv"), "rb").read() == open(os.path.join(ROOT, "site", "data", "readings.csv"), "rb").read()
            live_dates = [r["date"] for r in csv.DictReader(open(os.path.join(ROOT, "data", "readings.csv"), newline=""))]
            check(name + " readings.csv unchanged in site copy and has no transcribed column",
                  same_file and "read_confidence" not in open(os.path.join(ROOT, "data", "readings.csv")).readline(), str(live_dates))
            # date range control works with the transcribed series
            for mode in ("1w", "1m", "1y", "all"):
                page.click('.win[data-chart="elev"] button[data-range="%s"]' % mode)
                shown = int(svg.get_attribute("data-count-transcribed"))
                if mode == "all":
                    want = len(tr_rows)
                else:
                    newest_iso = series_dates("elevation_ft")[-1]
                    start = shift_back(datetime.strptime(newest_iso, "%Y-%m-%d"), mode).strftime("%Y-%m-%d")
                    want = len([d for d in tr_dates if start <= d <= newest_iso])
                check(name + " transcribed series follows the %s range" % mode.upper(), shown == want, "chart %d expected %d" % (shown, want))
            page.click('.win[data-chart="elev"] button[data-range="custom"]')
            page.fill("#range-elev-from", "2026-11-20")
            page.fill("#range-elev-to", "2026-12-03")
            shown = int(svg.get_attribute("data-count-transcribed"))
            want = len([d for d in tr_dates if "2026-11-20" <= d <= "2026-12-03"])
            check(name + " transcribed series follows a custom range 2026-11-20..2026-12-03", shown == want and want > 0, "chart %d expected %d" % (shown, want))
            page.click('.win[data-chart="elev"] button[data-range="1m"]')
            # tap a low-confidence transcribed marker: info line names the source and the low-res note
            low = page.locator('#chart-elev circle[data-series="xcel_transcribed"][data-confidence="low"]').first
            low.scroll_into_view_if_needed()
            bb = low.bounding_box()
            page.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
            info = page.inner_text("#info-elev")
            check(name + " tap on a low-confidence transcribed marker shows source and low-res note",
                  "hand-copied (transcribed)" in info and "low-res screenshot; decimals uncertain" in info, info)
            page.locator("#elev-h").scroll_into_view_if_needed()
            page.locator("section:has(#elev-h)").screenshot(path=os.path.join(ROOT, "media", "transcribed-%s.png" % name))
            page.click('.win[data-chart="elev"] button[data-range="1y"]')

            fb.scroll_into_view_if_needed()
            page.screenshot(path=os.path.join(ROOT, "media", "feedback-%s.png" % name))
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=os.path.join(ROOT, "media", "site-%s.png" % name), full_page=True)
            page.close()
        browser.close()
    server.shutdown()
    # ---- scrub: no sender name, no personal email in tracked files ----
    import subprocess
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    bad_name, bad_mail = [], []
    for f in tracked:
        try:
            txt = open(os.path.join(ROOT, f), encoding="utf-8").read()
        except (UnicodeDecodeError, IsADirectoryError):
            continue
        if re.search("sc" + "ott", txt, re.I):
            bad_name.append(f)
        for m in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", txt):
            if not m.lower().startswith("abudzinski@mail.grokbot.com") and not m.lower().endswith("@usgs.gov") and "noreply.github.com" not in m.lower() and "users.noreply" not in m.lower():
                bad_mail.append(f + ": " + m)
    check("scrub: no sender name in tracked files", not bad_name, str(bad_name))
    check("scrub: no personal email address in tracked files", not bad_mail, str(bad_mail))
    ign = open(os.path.join(ROOT, ".gitignore")).read()
    check("scrub: raw transcription folder is gitignored and untracked",
          "data/raw_local/" in ign and not any(f.startswith("data/raw_local/") for f in tracked))
    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
