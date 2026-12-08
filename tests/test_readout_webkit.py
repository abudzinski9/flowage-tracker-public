"""WebKit + iPhone test: the "Tap a dot" readout under each time chart resets when that chart's
range changes (1W/1M/1Y/All, Custom dates, year buttons) and is kept otherwise.
Run: python3 tests/test_readout_webkit.py [url]   (default: local server on site/)
"""
import functools
import http.server
import os
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PROMPT = "Tap a dot to see its date, value and source."
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" | " + detail) if detail else ""))
    if not ok:
        failures.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def tap_dot(page, key):
    """Tap the first visible dot of the chart; return (readout text, its date)."""
    page.click('.win[data-chart="%s"] button[data-range="all"]' % key)
    dot = page.locator("#chart-%s .pt[data-date]" % key).last
    dot.scroll_into_view_if_needed()
    b = dot.bounding_box()
    page.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    page.wait_for_timeout(150)
    return page.inner_text("#info-" + key), dot.get_attribute("data-date")


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else None
    server = None
    if not url:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d/site/" % server.server_address[1]
    if not url.endswith("/"):
        url += "/"
    with sync_playwright() as p:
        b = p.webkit.launch()
        ctx = b.new_context(**p.devices["iPhone 15 Pro"])
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector("body[data-ready]")
        check("readout: no page errors", not errs, str(errs))
        for key in ("elev", "flow", "temp"):
            # one change per case, each starting from a freshly tapped dot
            cases = [
                ("quick 1W", lambda: page.click('.win[data-chart="%s"] button[data-range="1w"]' % key)),
                ("quick 1M", lambda: page.click('.win[data-chart="%s"] button[data-range="1m"]' % key)),
                ("quick 1Y", lambda: page.click('.win[data-chart="%s"] button[data-range="1y"]' % key)),
                ("year 2019", lambda: page.click('.win[data-chart="%s"] .year-row button[data-year="2019"]' % key)),
                ("All years", lambda: page.click('.win[data-chart="%s"] .year-row button[data-year="all"]' % key)),
                ("custom dates", lambda: (
                    page.click('.win[data-chart="%s"] button[data-range="custom"]' % key),
                    page.eval_on_selector("#range-%s-from" % key, "e=>{e.value='2019-01-01';e.dispatchEvent(new Event('change',{bubbles:true}))}"),
                    page.eval_on_selector("#range-%s-to" % key, "e=>{e.value='2020-12-31';e.dispatchEvent(new Event('blur',{bubbles:true}))}"),
                )),
            ]
            for label, action in cases:
                if label == "All years":  # start from one year so that "All years" is a real change
                    page.click('.win[data-chart="%s"] .year-row button[data-year="2019"]' % key)
                    text, date = tap_dot_in_view(page, key)
                else:
                    text, date = tap_dot(page, key)
                check("readout: %s tapping a dot shows its date (%s)" % (key, label), text != PROMPT and "source:" in text, text)
                action()
                page.wait_for_timeout(250)
                after = page.inner_text("#info-" + key)
                check("readout: %s %s resets the readout to the 'Tap a dot' prompt" % (key, label),
                      after == PROMPT and date not in after, after)
            # All button after a tap
            text, date = tap_dot(page, key)
            page.click('.win[data-chart="%s"] button[data-range="1m"]' % key)
            page.wait_for_timeout(150)
            text, date = tap_dot_in_view(page, key)
            page.click('.win[data-chart="%s"] button[data-range="all"]' % key)
            page.wait_for_timeout(250)
            check("readout: %s quick All resets the readout" % key, page.inner_text("#info-" + key) == PROMPT, page.inner_text("#info-" + key))
        # a change on ANOTHER chart, and a resize, must not clear this chart's readout
        text, date = tap_dot(page, "elev")
        page.click('.win[data-chart="flow"] button[data-range="1m"]')
        page.set_viewport_size({"width": 390, "height": 700})
        page.wait_for_timeout(400)
        check("readout: elev keeps its tapped reading when another chart's range changes or the window resizes",
              page.inner_text("#info-elev") == text and "source:" in text, page.inner_text("#info-elev"))
        b.close()
    if server:
        server.shutdown()
    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


def tap_dot_in_view(page, key):
    dot = page.locator("#chart-%s .pt[data-date]" % key).last
    dot.scroll_into_view_if_needed()
    bb = dot.bounding_box()
    page.touchscreen.tap(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
    page.wait_for_timeout(150)
    return page.inner_text("#info-" + key), dot.get_attribute("data-date")


if __name__ == "__main__":
    sys.exit(main())
