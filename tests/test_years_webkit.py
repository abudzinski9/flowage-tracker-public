"""WebKit + iPhone test for the year buttons on the lake-level, dam-outflow and water-temperature charts.
Run: python3 tests/test_years_webkit.py [url]   (default: local server on site/)
"""
import csv
import functools
import http.server
import os
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" | " + detail) if detail else ""))
    if not ok:
        failures.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def pressed_years(page, key):
    return page.eval_on_selector_all('.win[data-chart="%s"] .year-row button[aria-pressed="true"]' % key,
                                     "e=>e.map(x=>x.getAttribute('data-year'))")


def dot_dates(page, key):
    return page.eval_on_selector_all("#chart-%s .pt[data-date]" % key, "e=>e.map(x=>x.getAttribute('data-date'))")


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else None
    server = None
    if not url:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d/site/" % server.server_address[1]
    if not url.endswith("/"):
        url += "/"
    tag = "live" if "127.0.0.1" not in url else "local"
    with sync_playwright() as p:
        b = p.webkit.launch()
        ctx = b.new_context(**p.devices["iPhone 15 Pro"])
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector("body[data-ready]")
        check("years: no page errors", not errs, str(errs))
        for key in ("elev", "flow", "temp"):
            labels = page.eval_on_selector_all('.win[data-chart="%s"] .year-row button' % key, "e=>e.map(x=>x.textContent)")
            want_years = ["All years", "2015", "2016", "2017", "2019", "2020", "2025", "2026"]
            check("years: %s row is %s" % (key, " ".join(want_years)), labels == want_years, str(labels))
            scroll = page.eval_on_selector('.win[data-chart="%s"] .year-row' % key,
                                           "e=>({sw:e.scrollWidth,cw:e.clientWidth,ox:getComputedStyle(e).overflowX})")
            check("years: %s row can scroll sideways" % key, scroll["ox"] in ("auto", "scroll"), str(scroll))
            for y in ("2015", "2019", "2025", "2026"):
                page.click('.win[data-chart="%s"] .year-row button[data-year="%s"]' % (key, y))
                dates = dot_dates(page, key)
                scope = page.inner_text("#scope-" + key)
                check("years: %s tap %s -> only dots dated %s and window Jan 1-Dec 31 %s" % (key, y, y, y),
                      len(dates) > 0 and all(d.startswith(y) for d in dates) and ("Jan 1, %s to Dec 31, %s" % (y, y)) in scope,
                      "dots %s | %s" % (sorted(set(d[:4] for d in dates)), scope[:120]))
                check("years: %s tap %s -> only that year button is pressed" % (key, y), pressed_years(page, key) == [y], str(pressed_years(page, key)))
                check("years: %s tap %s -> From/To inputs show Jan 1 and Dec 31" % (key, y),
                      page.input_value("#range-%s-from" % key) == y + "-01-01" and page.input_value("#range-%s-to" % key) == y + "-12-31")
            # a quick-range button clears the year
            page.click('.win[data-chart="%s"] button[data-range="1m"]' % key)
            check("years: %s tapping 1M clears the year selection" % key, pressed_years(page, key) == [], str(pressed_years(page, key)))
            # custom dates that are not a whole year clear it; a whole year selects it
            page.click('.win[data-chart="%s"] button[data-range="custom"]' % key)
            page.eval_on_selector("#range-%s-from" % key, "e=>{e.value='2019-03-01';e.dispatchEvent(new Event('change',{bubbles:true}))}")
            page.wait_for_timeout(200)
            check("years: %s custom From 2019-03-01 clears the year selection" % key, pressed_years(page, key) == [], str(pressed_years(page, key)))
            page.eval_on_selector("#range-%s-from" % key, "e=>{e.value='2019-01-01';e.dispatchEvent(new Event('change',{bubbles:true}))}")
            page.eval_on_selector("#range-%s-to" % key, "e=>{e.value='2019-12-31';e.dispatchEvent(new Event('change',{bubbles:true}))}")
            page.wait_for_timeout(200)
            check("years: %s custom 2019-01-01..2019-12-31 selects 2019" % key, pressed_years(page, key) == ["2019"], str(pressed_years(page, key)))
            page.click('.win[data-chart="%s"] .year-row button[data-year="all"]' % key)
            check("years: %s All years shows all history" % key, pressed_years(page, key) == ["all"] and len(set(d[:4] for d in dot_dates(page, key))) > 1,
                  str(pressed_years(page, key)))
            sec = page.locator("section:has(#%s-h)" % key)
            page.click('.win[data-chart="%s"] .year-row button[data-year="2019"]' % key)
            sec.scroll_into_view_if_needed()
            sec.screenshot(path=os.path.join(ROOT, "media", "years-%s-2019-%s-webkit-iphone.png" % (tag, key)))
        b.close()
    if server:
        server.shutdown()
    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
