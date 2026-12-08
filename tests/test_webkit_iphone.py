"""WebKit + iPhone test for the custom date range and the transcribed series.
Run: python3 tests/test_webkit_iphone.py [url]
Default url is a local server on site/. Pass the live URL to test the deployed site:
  python3 tests/test_webkit_iphone.py https://abudzinski9.github.io/flowage-tracker-public/
Needs: pip install playwright && python3 -m playwright install webkit (+ install-deps webkit).
The custom range is set the way an iPhone picker can deliver it: the value is set and only ONE event
('input', 'change' or 'blur') is dispatched.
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


def set_picker(page, sel, value, ev):
    page.eval_on_selector(sel, "(e,a)=>{e.value=a.v;e.dispatchEvent(new Event(a.ev,{bubbles:true}))}", {"v": value, "ev": ev})
    page.wait_for_timeout(250)


def x_ticks(page, key):
    return page.eval_on_selector_all("#chart-%s text" % key,
        "e=>e.map(x=>x.textContent).filter(t=>/^[A-Z][a-z]{2}( \\d+)?$/.test(t)).join('|')")


def transcribed_visible(page, key, dates):
    """Dots of the (merged) daily series whose date is one of the hand-copied dates."""
    return page.evaluate("""(a)=>{const k=a.k,dates=a.dates;const svg=document.getElementById('chart-'+k);const r=svg.getBoundingClientRect();
      const ms=[...svg.querySelectorAll('circle.pt[data-date]')].filter(c=>dates.indexOf(c.getAttribute('data-date'))!==-1);
      const inside=ms.filter(c=>{const b=c.getBoundingClientRect();return b.width>0&&b.left>=r.left-1&&b.right<=r.right+1&&b.top>=r.top-1&&b.bottom<=r.bottom+1});
      const xs=ms.map(c=>+c.getAttribute('cx'));
      return {markers:ms.length,inside:inside.length,spread:xs.length?Math.round(Math.max(...xs)-Math.min(...xs)):0}}""", {"k": key, "dates": dates})


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else None
    server = None
    if not url:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d/site/" % server.server_address[1]
    if not url.endswith("/"):
        url += "/"
    tr_rows = list(csv.DictReader(open(os.path.join(ROOT, "data", "xcel_transcribed.csv"), newline="")))
    tr_dates = [r["info_last_updated"] for r in tr_rows]
    newest = sorted(r["date"] for r in csv.DictReader(open(os.path.join(ROOT, "site", "data", "daily.csv"), newline="")))[-1]

    def window_dates(mode, key_has):
        """Hand-copied dates that fall inside the 1M / 1Y window ending at the newest daily-series date."""
        from datetime import datetime
        import calendar
        d = datetime.strptime(newest, "%Y-%m-%d")
        months = 1 if mode == "1m" else 12
        y, m = d.year, d.month - months
        while m <= 0:
            m += 12
            y -= 1
        start = d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1])).strftime("%Y-%m-%d")
        return [r["info_last_updated"] for r in tr_rows if start <= r["info_last_updated"] <= newest and r[key_has] != ""]
    os.makedirs(os.path.join(ROOT, "media"), exist_ok=True)
    tag = "live" if url.startswith("http") and "127.0.0.1" not in url else "local"
    with sync_playwright() as p:
        browser = p.webkit.launch()
        dev = p.devices["iPhone 15 Pro"]

        # ---- hand-copied dates visible on the default view and on 1M, both time charts ----
        ctx = browser.new_context(**dev)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector("body[data-ready]")
        check("webkit iphone: no page errors", not errors, str(errors))
        for key, col in (("elev", "elevation_ft"), ("flow", "discharge_cfs"), ("temp", "water_temp_f")):
            n_1y, n_1m = len(window_dates("1y", col)), len(window_dates("1m", col))
            check("webkit iphone: %s the 1Y/1M windows hold the 2026 hand-copied dates (>= 8)" % key, n_1m >= 8 and n_1y >= 8, "1Y %d 1M %d" % (n_1y, n_1m))
            v = transcribed_visible(page, key, tr_dates)
            check("webkit iphone: %s default view (1Y) has all %d hand-copied dates in that window inside the plot" % (key, n_1y),
                  v["markers"] == n_1y and v["inside"] == n_1y, str(v))
            page.click('.win[data-chart="%s"] button[data-range="1m"]' % key)
            v = transcribed_visible(page, key, tr_dates)
            check("webkit iphone: %s 1M has all %d hand-copied dates inside the plot and spread out" % (key, n_1m),
                  v["markers"] == n_1m and v["inside"] == n_1m and v["spread"] > 150, str(v))
            legend = page.inner_text("#legend-" + key)
            body = page.inner_text("body").lower()
            check("webkit iphone: %s one Xcel legend entry, no separate hand-copied series or note" % key,
                  legend.count("Xcel daily log") == 1 and "hand-copied" not in legend and "transcribed" not in body
                  and page.locator('[data-series="xcel_transcribed"]').count() == 0, legend.replace("\n", " | "))
            page.click('.win[data-chart="%s"] button[data-range="1y"]' % key)
        ctx.close()

        # ---- custom range, one event at a time ----
        for ev in ("change", "input", "blur"):
            ctx = browser.new_context(**dev)
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url, wait_until="networkidle")
            page.wait_for_selector("body[data-ready]")
            for key in ("elev", "flow", "temp"):
                page.click('.win[data-chart="%s"] button[data-range="custom"]' % key)
                before_ticks = x_ticks(page, key)
                before_tr = transcribed_visible(page, key, tr_dates)["markers"]
                set_picker(page, "#range-%s-from" % key, "2026-11-10", ev)
                set_picker(page, "#range-%s-to" % key, "2026-11-30", ev)
                after_ticks = x_ticks(page, key)
                after_tr = transcribed_visible(page, key, tr_dates)["markers"]
                scope = page.inner_text("#scope-" + key)
                want_tr = len([r for r in tr_rows if "2026-11-10" <= r["info_last_updated"] <= "2026-11-30"])
                check("webkit iphone [%s only] %s: plotted x-axis changes to the custom range" % (ev, key),
                      after_ticks != before_ticks and "Nov 13" in after_ticks, "%s -> %s" % (before_ticks, after_ticks))
                check("webkit iphone [%s only] %s: hand-copied dates drawn changes to the custom range (%d)" % (ev, key, want_tr),
                      after_tr == want_tr and before_tr == len(window_dates("1y", "elevation_ft")), "before %d after %d" % (before_tr, after_tr))
                check("webkit iphone [%s only] %s: window line shows the custom dates" % (ev, key),
                      "Nov 10, 2026 to Nov 30, 2026 (custom)" in scope, scope[:160])
                check("webkit iphone [%s only] %s: inputs keep the picked dates" % (ev, key),
                      page.input_value("#range-%s-from" % key) == "2026-11-10" and page.input_value("#range-%s-to" % key) == "2026-11-30")
                if ev == "change":
                    sec = page.locator("section:has(#%s-h)" % key)
                    sec.scroll_into_view_if_needed()
                    sec.screenshot(path=os.path.join(ROOT, "media", "custom-range-%s-%s-webkit-iphone.png" % (tag, key)))
            check("webkit iphone [%s only]: no page errors" % ev, not errors, str(errors))
            ctx.close()
        browser.close()
    if server:
        server.shutdown()
    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
