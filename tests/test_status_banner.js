// Banner logic tests (node, no browser). Extracts the status functions from site/app.js.
const fs = require("fs");
const src = fs.readFileSync(__dirname + "/../site/app.js").toString();
const a = src.indexOf('  // ---- "No new data today"');
const b = src.indexOf('  // ---- feedback (mailto)');
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
eval(src.slice(a, b));
let fails = 0;
function check(name, ok, detail) { console.log((ok ? "PASS " : "FAIL ") + name + (ok ? "" : "  " + detail)); if (!ok) fails++; }
const stale = { last_checked: "2026-12-10T21:17:00Z", last_checked_ct: "Dec 10, 2026, 3:17 PM CT",
                xcel_latest_date: "2026-12-08" };
let r = dataStatusText(stale, "2026-12-10");
check("Xcel 12-08, today 12-10: no-new banner", r && r.noNew &&
  r.text === "No new data today. Xcel last posted Dec 8, 2026. Last checked Dec 10, 2026, 3:17 PM CT.", r && r.text);
r = dataStatusText(Object.assign({}, stale, { xcel_latest_date: "2026-12-10" }), "2026-12-10");
check("Xcel posted today: small 'Last checked' only", r && !r.noNew && r.text === "Last checked Dec 10, 2026, 3:17 PM CT", r && r.text);
// CT date boundary (winter, UTC-6): 2026-12-11T05:30Z is Dec 10 11:30 PM CT; 06:30Z is Dec 11 12:30 AM CT.
check("CT date just before midnight CT", ctDateOf(new Date("2026-12-11T04:30:00Z")) === "2026-12-10", ctDateOf(new Date("2026-12-11T04:30:00Z")));
check("CT date just after midnight CT", ctDateOf(new Date("2026-12-11T06:30:00Z")) === "2026-12-11", ctDateOf(new Date("2026-12-11T06:30:00Z")));
// summer (CDT, UTC-5): 04:30Z = 11:30 PM CDT same day; 05:30Z = 12:30 AM next day.
check("CT date boundary in summer (CDT)", ctDateOf(new Date("2026-07-11T04:30:00Z")) === "2026-07-10" && ctDateOf(new Date("2026-07-11T05:30:00Z")) === "2026-07-11");
r = dataStatusText(Object.assign({}, stale, { xcel_latest_date: "2026-12-10" }), ctDateOf(new Date("2026-12-11T04:30:00Z")));
check("10:30 PM CT Dec 10, Xcel 12-10: not 'no new'", r && !r.noNew, r && r.text);
r = dataStatusText(Object.assign({}, stale, { xcel_latest_date: "2026-12-10" }), ctDateOf(new Date("2026-12-11T06:30:00Z")));
check("12:30 AM CT Dec 11, Xcel 12-10: 'no new'", r && r.noNew, r && r.text);
r = dataStatusText({ xcel_latest_date: "2026-12-08", last_checked: "2026-12-10T21:17:00Z" }, "2026-12-10");
check("no display string: builds CT time from last_checked", r && /Last checked Dec 10, 2026, 3:17 PM CT\.$/.test(r.text), r && r.text);
check("missing status: nothing shown", dataStatusText(null, "2026-12-10") === null);
const html = fs.readFileSync(__dirname + "/../site/index.html", "utf8");
check("index.html has #data-status", html.includes('id="data-status"'));
const sw = fs.readFileSync(__dirname + "/../site/sw.js", "utf8");
check("service worker bumped to v7", sw.includes('flowage-shell-v7') && !sw.includes('flowage-shell-v6'));
check("status.json fetched with cache no-store and a cache-buster", src.includes('fetch("data/status.json?t=" + Date.now(), { cache: "no-store" })'));
console.log("\n" + fails + " failure(s)");
process.exit(fails ? 1 : 0);
