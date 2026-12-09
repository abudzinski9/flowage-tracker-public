"""Daily scraper: Turtle-Flambeau Flowage level and dam outflow from Xcel Energy.

The Xcel hydro page is a Salesforce site. The numbers are not in the page HTML.
The page loads them from a CMS item (content key MCHDURTK7LIJAZLJCZSBVANJ5M54)
through an "aura" web request. We make that same request with plain HTTP.
No browser is needed.

Usage:
    python scrape.py              # fetch and append/update data/readings.csv
    python scrape.py --dry-run    # fetch and print only, write nothing
    python scrape.py --file qa/fixtures/xcel_aura_2026-12-07.json   # parse a saved response

Exit code 0 = ok (row added, updated, or unchanged). 1 = fetch or parse failed
(nothing was written).
"""
import csv
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
READINGS_CSV = os.path.join(HERE, "data", "readings.csv")
RAW_DIR = os.path.join(HERE, "data", "raw", "xcel")

PAGE_URL = "https://corporate.my.xcelenergy.com/s/energy/sources/hydro"
AURA_URL = "https://corporate.my.xcelenergy.com/s/sfsites/aura?r=1&aura.ApexAction.execute=1"
CONTENT_KEY = "MCHDURTK7LIJAZLJCZSBVANJ5M54"
# Direct public CMS URL (backup). Its id can change when Xcel republishes the item.
DIRECT_URL = ("https://corporate.my.xcelenergy.com/cms/delivery/v51.0/0DB8b000000ChzDGAS/"
              "contents/20Y8b0000004cT7EAI?oid=00D1U0000011ttVUAQ")
# Salesforce build id. It changes when Salesforce releases an update. We read the
# current one from the page and use this value only if that fails.
FALLBACK_FWUID = "ZjkyMTR4bndvTWpXNFdfN1kxVEkxdzdQNGVGdW05cG5QWGMteGxFREp0ZFExNS4zLjE2MDEx"
USER_AGENT = "Mozilla/5.0 (flowage-tracker; personal project)"

FIELDS = ["date", "elevation_ft", "outflow_cfs", "full_pool_ft", "water_temp_f",
          "xcel_published_utc", "source", "fetched_at"]
SOURCE = "xcel_hydro_page"

# Plausible limits. A value outside these means the page changed; we refuse it.
ELEVATION_RANGE = (1500.0, 1600.0)
OUTFLOW_RANGE = (0.0, 5000.0)


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8")


def get_fwuid():
    """Read the Salesforce build id from the page. Fall back to the saved one."""
    try:
        page = http_get(PAGE_URL)
        m = re.search(r"/auraFW/javascript/([A-Za-z0-9_\-]+)/aura_prod\.js", page)
        if m:
            return m.group(1)
    except Exception as err:
        print("note: could not read fwuid from page (%s); using saved one" % err)
    return FALLBACK_FWUID


def fetch_aura():
    message = {"actions": [{
        "id": "1;a",
        "descriptor": "aura://ApexActionController/ACTION$execute",
        "callingDescriptor": "UNKNOWN",
        "params": {"namespace": "", "classname": "CMSBuilderContent",
                   "method": "getContentByContentKey",
                   "params": {"contentKey": CONTENT_KEY, "contentItemType": "XEGAccordion"},
                   "cacheable": True, "isContinuation": False}}]}
    context = {"mode": "PROD", "fwuid": get_fwuid(), "app": "siteforce:communityApp",
               "loaded": {}, "dn": [], "globals": {}, "uad": True}
    body = urllib.parse.urlencode({
        "message": json.dumps(message), "aura.context": json.dumps(context),
        "aura.pageURI": "/s/energy/sources/hydro", "aura.token": "undefined"}).encode()
    req = urllib.request.Request(AURA_URL, body, {"User-Agent": USER_AGENT})
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
    data = json.loads(text)
    action = data["actions"][0]
    if action.get("state") != "SUCCESS":
        raise RuntimeError("aura action state %s: %s" % (action.get("state"), action.get("error")))
    return action["returnValue"]["returnValue"]


def fetch_direct():
    return json.loads(http_get(DIRECT_URL))


def unwrap(data):
    """A saved aura response, or a returnValue, or a direct CMS response -> the CMS dict."""
    if "actions" in data:
        return data["actions"][0]["returnValue"]["returnValue"]
    return data


def parse_cms(cms):
    """Return the Turtle-Flambeau reading as a dict. Raise ValueError if it is not there."""
    items = cms.get("items") or []
    if not items:
        raise ValueError("no items in response")
    nodes = items[0]["contentNodes"]
    text = None
    for key, node in nodes.items():
        m = re.fullmatch(r"Item(\d+)Title", key)
        if m and "turtle" in node.get("value", "").lower():
            text = nodes.get("Item%sText" % m.group(1), {}).get("value")
    if not text:
        raise ValueError("Turtle-Flambeau item not found")
    text = html.unescape(text)  # the value is HTML that was itself escaped once
    plain = html.unescape(re.sub(r"<[^>]+>", " ", text))

    def number(label):
        m = re.search(label + r"[^:]*:\s*([0-9][0-9,]*\.?[0-9]*)", plain)
        return float(m.group(1).replace(",", "")) if m else None

    elevation = number(r"Elevation \(feet\)")
    outflow = number(r"Discharge \(cfs\)")
    full_pool = number(r"Full pool \(feet\)")
    temp = number(r"Water Temp \(degrees Fahrenheit\)")
    m = re.search(r"last updated:\s*(\d{1,2})/(\d{1,2})/(\d{2,4})", plain, re.I)
    if not m:
        raise ValueError("no 'last updated' date in text")
    month, day, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if year < 100:
        year += 2000
    date = "%04d-%02d-%02d" % (year, month, day)
    datetime.strptime(date, "%Y-%m-%d")  # raises ValueError on a bad date

    if elevation is None or outflow is None:
        raise ValueError("elevation or discharge missing: %r" % plain)
    if not ELEVATION_RANGE[0] <= elevation <= ELEVATION_RANGE[1]:
        raise ValueError("elevation %s outside %s" % (elevation, ELEVATION_RANGE))
    if not OUTFLOW_RANGE[0] <= outflow <= OUTFLOW_RANGE[1]:
        raise ValueError("outflow %s outside %s" % (outflow, OUTFLOW_RANGE))
    return {"date": date, "elevation_ft": elevation, "outflow_cfs": outflow,
            "full_pool_ft": full_pool, "water_temp_f": temp,
            "xcel_published_utc": items[0].get("publishedDate", ""),
            "raw_text": plain.strip()}


def fmt(value):
    if value is None:
        return ""
    return ("%.2f" % value).rstrip("0").rstrip(".") if isinstance(value, float) else str(value)


def read_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write_rows(path, rows):
    """Write to a temp file, then replace. A crash never leaves a half file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def save_reading(reading, path=READINGS_CSV, raw_dir=RAW_DIR, now=None):
    """Add or update the row for reading['date']. Returns 'added', 'updated' or 'unchanged'."""
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new_row = {"date": reading["date"], "elevation_ft": fmt(reading["elevation_ft"]),
               "outflow_cfs": fmt(reading["outflow_cfs"]),
               "full_pool_ft": fmt(reading["full_pool_ft"]),
               "water_temp_f": fmt(reading["water_temp_f"]),
               "xcel_published_utc": reading["xcel_published_utc"],
               "source": SOURCE, "fetched_at": now}
    rows = read_rows(path)
    # Upsert by date: at most one row per date. If the file ever holds several rows for one
    # date (it should not), keep the last one and drop the others.
    deduped = {}
    for r in rows:
        deduped[r["date"]] = r
    had_duplicates = len(deduped) != len(rows)
    rows = list(deduped.values())
    existing = deduped.get(new_row["date"])
    keys = ["elevation_ft", "outflow_cfs", "full_pool_ft", "water_temp_f"]
    if existing is not None and all(existing[k] == new_row[k] for k in keys):
        if not had_duplicates:
            return "unchanged"
        result = "deduplicated"
    elif existing is not None:
        # Same date, new numbers: Xcel revised it. Keep the newest, in the same place.
        rows = [new_row if r["date"] == new_row["date"] else r for r in rows]
        result = "updated"
    else:
        rows.append(new_row)
        result = "added"
    rows.sort(key=lambda r: r["date"])
    write_rows(path, rows)
    os.makedirs(raw_dir, exist_ok=True)
    with open(os.path.join(raw_dir, reading["date"] + ".txt"), "w") as f:
        f.write(reading["raw_text"] + "\nxcel_published_utc: %s\nfetched_at: %s\n"
                % (reading["xcel_published_utc"], now))
    return result


def main():
    args = sys.argv[1:]
    dry = "--dry-run" in args
    try:
        if "--file" in args:
            with open(args[args.index("--file") + 1]) as f:
                cms = unwrap(json.load(f))
        else:
            try:
                cms = fetch_aura()
                parse_cms(cms)
            except Exception as err:
                print("aura request failed (%s); trying direct CMS url" % err)
                cms = fetch_direct()
        reading = parse_cms(cms)
    except Exception as err:
        print("SCRAPE FAILED: %s" % err)
        return 1
    print("reading: %s elevation %s ft, outflow %s cfs, full pool %s ft, water temp %s F (Xcel published %s)"
          % (reading["date"], reading["elevation_ft"], reading["outflow_cfs"],
             reading["full_pool_ft"], reading["water_temp_f"], reading["xcel_published_utc"]))
    if dry:
        print("dry run: nothing written")
        return 0
    print("result: " + save_reading(reading))
    return 0


if __name__ == "__main__":
    sys.exit(main())
