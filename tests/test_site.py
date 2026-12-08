"""Playwright test for the site (AC-5). Run: python tests/test_site.py
Starts its own local server on a free port, tests at 390x844 and 1280x900, saves screenshots in media/.
Needs: pip install playwright && playwright install chromium
"""
import csv
import functools
import http.server
import os
import re
import sys
import threading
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
            page.click("#elev-h ~ .win >> text=Daily log only")
            check(name + " daily-log-only window shows only log rows", int(page.locator("#chart-elev").get_attribute("data-count")) == n_live_rows)
            page.click("#elev-h ~ .win >> text=All history")
            for key in ("elev", "flow", "season", "usgs"):
                text = page.inner_text("#scope-" + key)
                check(name + " %s chart has source scope + window line" % key, "Source scope:" in text and "Window:" in text, text[:80])
            check(name + " now card has a source scope line", "Source scope:" in page.inner_text("#now-src"))
            scroll = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
            check(name + " no horizontal scroll", scroll[0] <= scroll[1], str(scroll))
            # tap a dot: info line changes
            box = page.locator("#chart-elev circle.pt, #chart-elev rect.pt").first.bounding_box()
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            info = page.inner_text("#info-elev")
            check(name + " tap on a dot shows date, value and source", re.search(r"\d{4}: [\d.]+ ft \(source: ", info) is not None, info)
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=os.path.join(ROOT, "media", "site-%s.png" % name), full_page=True)
            page.close()
        browser.close()
    server.shutdown()
    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
