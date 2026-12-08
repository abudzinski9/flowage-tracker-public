// Node harness for site/widget/flowage-widget.js.
// Mocks the Scriptable APIs the widget uses (Request, ListWidget, Font, Color, FileManager, config, Script)
// and runs the real script file. It checks the logic and the text the widget would show.
// It does NOT test real iOS rendering (fonts, sizes, layout on a phone).
// Run: node tests/widget_harness.js
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const ROOT = path.resolve(__dirname, "..");
const SCRIPT = path.join(ROOT, "site", "widget", "flowage-widget.js");
const SITE_URL = "https://abudzinski9.github.io/flowage-tracker-public/";
const DATA_URL = SITE_URL + "data/readings.csv";
const HEADER = "date,elevation_ft,outflow_cfs,full_pool_ft,water_temp_f,xcel_published_utc,source,fetched_at";

let failures = 0, passes = 0;
function check(name, ok, detail) {
  console.log((ok ? "PASS " : "FAIL ") + name + (detail ? " | " + detail : ""));
  ok ? passes++ : failures++;
}

// ---- Scriptable mocks ---------------------------------------------------
function makeEnv(opts) {
  const files = Object.assign({}, opts.cacheFiles || {});
  const fetched = [];
  const log = { presented: null, previewed: null, completed: false, requests: fetched };

  class TextEl { constructor(text) { this.kind = "text"; this.text = String(text); } }
  class SpacerEl { constructor(len) { this.kind = "spacer"; this.length = len; } }
  class Stack {
    constructor(kind) { this.kind = kind || "stack"; this.children = []; this.direction = "vertical"; }
    addText(t) { const e = new TextEl(t); this.children.push(e); return e; }
    addSpacer(len) { this.children.push(new SpacerEl(len)); return this.children[this.children.length - 1]; }
    addStack() { const s = new Stack(); this.children.push(s); return s; }
    layoutHorizontally() { this.direction = "horizontal"; }
    layoutVertically() { this.direction = "vertical"; }
    centerAlignContent() { this.align = "center"; }
    setPadding() {}
    async presentMedium() { log.previewed = this; }
    async presentSmall() { log.previewed = this; }
  }
  class ListWidget extends Stack { constructor() { super("widget"); } }

  class Request {
    constructor(url) { this.url = url; }
    async loadString() {
      fetched.push(this.url);
      if (opts.fetchFails) throw new Error("The request timed out.");
      return opts.csv;
    }
  }
  const Font = {};
  for (const f of ["systemFont", "boldSystemFont", "semiboldSystemFont", "mediumSystemFont"]) {
    Font[f] = (size) => ({ name: f, size });
  }
  class Color { constructor(hex, alpha) { this.hex = hex; this.alpha = alpha === undefined ? 1 : alpha; } }
  Color.white = () => new Color("#ffffff");
  const FileManager = {
    local: () => ({
      documentsDirectory: () => "/docs",
      joinPath: (a, b) => a.replace(/\/$/, "") + "/" + b,
      fileExists: (p) => Object.prototype.hasOwnProperty.call(files, p),
      readString: (p) => { if (!(p in files)) throw new Error("no file " + p); return files[p]; },
      writeString: (p, s) => { files[p] = String(s); }
    })
  };
  const config = { widgetFamily: opts.family, runsInWidget: opts.runsInWidget !== false };
  const Script = {
    setWidget: (w) => { log.presented = w; },
    complete: () => { log.completed = true; }
  };

  const sandbox = {
    Request, ListWidget, Font, Color, FileManager, config, Script,
    console, Date, Math, String, Error, Promise, isFinite, parseFloat
  };
  sandbox.globalThis = sandbox;
  return { sandbox, log, files };
}

function texts(node, out) {
  out = out || [];
  for (const ch of node.children) {
    if (ch.kind === "text") out.push(ch.text);
    else if (ch.children) texts(ch, out);
  }
  return out;
}

async function run(opts) {
  const env = makeEnv(opts);
  const code = fs.readFileSync(SCRIPT, "utf8");
  vm.runInNewContext(code, env.sandbox, { filename: SCRIPT });
  // main() is async: wait until Script.complete() or a short timeout.
  const start = Date.now();
  while (!env.log.completed && Date.now() - start < 5000) await new Promise((r) => setTimeout(r, 10));
  return env;
}

// ---- expected values from the CSV (computed here, not copied from the widget) ----
function rowsOf(csv) {
  const lines = csv.replace(/\r/g, "").split("\n").filter((l) => l.trim());
  const head = lines[0].split(",");
  return lines.slice(1).map((l) => { const c = l.split(","), o = {}; head.forEach((h, i) => (o[h] = c[i])); return o; })
    .sort((a, b) => (a.date < b.date ? -1 : 1));
}
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function longDate(iso) { const [y, m, d] = iso.split("-").map(Number); return `${MON[m - 1]} ${d}, ${y}`; }
function shortDate(iso) { const [, m, d] = iso.split("-").map(Number); return `${MON[m - 1]} ${d}`; }
function signed(diff) { const r = Math.round(diff * 100) / 100; return (r > 0 ? "+" : r < 0 ? "-" : "") + Math.abs(r).toFixed(2); }

async function main() {
  // (a) live readings from the live site, fallback to the local copy if offline
  let liveCsv, liveSrc;
  try {
    const res = await fetch(DATA_URL, { cache: "no-store" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    liveCsv = await res.text();
    liveSrc = "live site";
  } catch (e) {
    liveCsv = fs.readFileSync(path.join(ROOT, "site", "data", "readings.csv"), "utf8");
    liveSrc = "local copy (live fetch failed: " + e.message + ")";
  }
  console.log("Live data source: " + liveSrc);
  const live = rowsOf(liveCsv);
  const last = live[live.length - 1], prev = live.length > 1 ? live[live.length - 2] : null;
  const expChange = prev ? signed(+last.elevation_ft - +prev.elevation_ft) + " ft since " + shortDate(prev.date) : "No earlier reading";
  const full = +last.full_pool_ft;
  const below = Math.round((full - +last.elevation_ft) * 100) / 100;
  const expBelow = (below >= 0 ? below.toFixed(2) + " ft below" : (-below).toFixed(2) + " ft above") + " full pool " + full;
  const liveAge = Math.floor((Date.now() - Date.UTC(...last.date.split("-").map((v, i) => (i === 1 ? +v - 1 : +v)))) / 86400000);
  console.log("Live newest row: " + JSON.stringify(last));
  console.log("Live prior row:  " + (prev ? JSON.stringify(prev) : "(none)"));

  for (const family of ["small", "medium"]) {
    console.log("\n== (a) live data, " + family);
    const env = await run({ csv: liveCsv, family });
    const w = env.log.presented;
    check(family + " widget was set with Script.setWidget", !!w && env.log.completed);
    const t = w ? texts(w) : [];
    console.log("   rendered: " + JSON.stringify(t));
    check(family + " fetches the live site data/readings.csv", env.log.requests.length === 1 && env.log.requests[0] === DATA_URL, env.log.requests.join(","));
    check(family + " shows elevation in ft", t.includes(last.elevation_ft + " ft"), last.elevation_ft + " ft");
    check(family + " shows water temp in °F", t.some((x) => x.includes(last.water_temp_f + " °F")), last.water_temp_f);
    check(family + " shows change since prior reading", t.includes(expChange), expChange);
    check(family + " shows reading date", t.includes(longDate(last.date)), longDate(last.date));
    if (family === "medium") {
      check("medium shows outflow in cfs", t.some((x) => x.includes(last.outflow_cfs + " cfs")), last.outflow_cfs);
      check("medium shows feet below full pool", t.includes(expBelow), expBelow);
    } else {
      check("small does not show outflow", !t.some((x) => x.includes("cfs")));
    }
    check(family + " no Offline or Stale label on fresh live data",
      liveAge > 2 ? t.some((x) => x.startsWith("Stale")) : !t.some((x) => /Offline|Stale/.test(x)), "age days " + liveAge + ": " + t.filter((x) => /Offline|Stale/.test(x)).join(","));
    check(family + " tap opens the site (widget.url)", w && w.url === SITE_URL, w && w.url);
    const ahead = w && w.refreshAfterDate ? (w.refreshAfterDate.getTime() - Date.now()) / 3600000 : NaN;
    check(family + " refreshAfterDate is a few hours ahead", ahead > 0.5 && ahead <= 6, ahead.toFixed(2) + " h");
    const saved = env.files["/docs/flowage-widget-readings.csv"];
    check(family + " saves the downloaded CSV for offline use", saved === liveCsv);
  }

  // (b) stale fixture: newest reading dated 2026-11-30
  const staleCsv = [HEADER,
    "2026-11-29,1568.10,300,1572,35.0,,,",
    "2026-11-30,1568.05,310,1572,34.5,,,"].join("\n") + "\n";
  const staleAge = Math.floor((Date.now() - Date.UTC(2026, 10, 30)) / 86400000);
  for (const family of ["small", "medium"]) {
    console.log("\n== (b) stale fixture, " + family);
    const env = await run({ csv: staleCsv, family });
    const t = texts(env.log.presented);
    console.log("   rendered: " + JSON.stringify(t));
    check(family + " stale: shows a clear Stale label with the age", t.includes("Stale: reading is " + staleAge + " days old"), t.filter((x) => /Stale/.test(x)).join(","));
    check(family + " stale: still shows the reading", t.includes("1568.05 ft") && t.includes("Nov 30, 2026"));
    check(family + " stale: change since prior", t.includes("-0.05 ft since Nov 29"), t.join(" / "));
    check(family + " stale: no Offline label (download worked)", !t.some((x) => /Offline/.test(x)));
  }
  // boundary: exactly 2 days old is not stale, 3 days is (same rule as the site)
  const today = new Date();
  const iso = (daysAgo) => new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - daysAgo)).toISOString().slice(0, 10);
  for (const [ago, wantStale] of [[2, false], [3, true]]) {
    const csv = [HEADER, iso(ago + 1) + ",1568.00,300,1572,33,,,\n" + iso(ago) + ",1568.00,300,1572,33,,,"].join("\n") + "\n";
    const env = await run({ csv, family: "small" });
    const t = texts(env.log.presented);
    check("stale boundary: reading " + ago + " days old is " + (wantStale ? "" : "not ") + "labelled Stale",
      t.some((x) => x.startsWith("Stale")) === wantStale, t.join(" / "));
  }

  // (c) fetch failure with a cache
  for (const family of ["small", "medium"]) {
    console.log("\n== (c) fetch failure with cache, " + family);
    const env = await run({ fetchFails: true, family, cacheFiles: { "/docs/flowage-widget-readings.csv": liveCsv } });
    const t = texts(env.log.presented);
    console.log("   rendered: " + JSON.stringify(t));
    check(family + " offline with cache: shows Offline: saved copy", t.includes("Offline: saved copy"));
    check(family + " offline with cache: shows cached elevation, temp, change, date",
      t.includes(last.elevation_ft + " ft") && t.some((x) => x.includes(last.water_temp_f + " °F")) && t.includes(expChange) && t.includes(longDate(last.date)));
  }

  // (d) fetch failure without a cache
  for (const family of ["small", "medium"]) {
    console.log("\n== (d) fetch failure without cache, " + family);
    const env = await run({ fetchFails: true, family });
    const t = texts(env.log.presented);
    console.log("   rendered: " + JSON.stringify(t));
    check(family + " offline without cache: shows Offline and No saved reading yet", t.includes("Offline") && t.includes("No saved reading yet"));
    check(family + " offline without cache: shows no numbers", !t.some((x) => /\d/.test(x)), t.join(" / "));
    check(family + " offline without cache: tap still opens the site", env.log.presented.url === SITE_URL);
  }

  // (e) single-row CSV
  const oneCsv = [HEADER, "2026-12-07,1568.02,321,1572,33.2,,,"].join("\n") + "\n";
  for (const family of ["small", "medium"]) {
    console.log("\n== (e) single-row CSV, " + family);
    const env = await run({ csv: oneCsv, family });
    const t = texts(env.log.presented);
    console.log("   rendered: " + JSON.stringify(t));
    check(family + " single row: says No earlier reading", t.includes("No earlier reading"));
    check(family + " single row: shows elevation, temp, date", t.includes("1568.02 ft") && t.some((x) => x.includes("33.2 °F")) && t.includes("Dec 7, 2026"));
  }

  // preview inside the Scriptable app (not in a widget)
  const env = await run({ csv: liveCsv, family: undefined, runsInWidget: false });
  check("run in the Scriptable app shows a medium preview", !!env.log.previewed && env.log.completed);

  console.log("\n" + passes + " PASS, " + failures + " FAIL");
  process.exit(failures ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(1); });
