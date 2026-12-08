// Turtle-Flambeau Flowage widget for Scriptable (free iOS app).
// Shows the newest daily reading from the tracker site: lake level (ft), water temp (F),
// change since the prior reading, and the reading date. Medium size also shows outflow (cfs)
// and the feet below full pool. Small and medium sizes are supported.
// If the download fails, the last saved copy is shown with an "Offline" label.
// If the newest reading is more than 2 days old, a "Stale" label is shown (same rule as the site).

var SITE_URL = "https://abudzinski9.github.io/flowage-tracker-public/";
var DATA_URL = SITE_URL + "data/readings.csv";
var CACHE_NAME = "flowage-widget-readings.csv";
var FULL_POOL_FALLBACK_FT = 1572; // used only if the CSV row has no full_pool_ft
var STALE_AFTER_DAYS = 2;
var REFRESH_HOURS = 3;
var DAY = 24 * 60 * 60 * 1000;
var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// ---- data ---------------------------------------------------------------
function parseCsv(text) {
  var lines = String(text || "").replace(/\r/g, "").split("\n").filter(function (l) { return l.trim().length; });
  if (lines.length < 2) return [];
  var head = lines[0].split(",").map(function (h) { return h.trim(); });
  var rows = [];
  for (var i = 1; i < lines.length; i++) {
    var cells = lines[i].split(","), row = {};
    head.forEach(function (h, j) { row[h] = (cells[j] === undefined ? "" : cells[j].trim()); });
    if (/^\d{4}-\d{2}-\d{2}$/.test(row.date) && isFinite(parseFloat(row.elevation_ft)) && row.elevation_ft !== "") rows.push(row);
  }
  rows.sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; });
  return rows;
}

function cacheFile() {
  var fm = FileManager.local();
  return { fm: fm, path: fm.joinPath(fm.documentsDirectory(), CACHE_NAME) };
}

function saveCache(text) {
  try { var c = cacheFile(); c.fm.writeString(c.path, text); } catch (e) { /* cache is optional */ }
}

function readCache() {
  try {
    var c = cacheFile();
    return c.fm.fileExists(c.path) ? c.fm.readString(c.path) : null;
  } catch (e) { return null; }
}

// Returns {rows, offline}. Tries the network first; falls back to the saved copy.
async function getReadings() {
  try {
    var req = new Request(DATA_URL);
    req.timeoutInterval = 20;
    var text = await req.loadString();
    var rows = parseCsv(text);
    if (!rows.length) throw new Error("no readings in downloaded file");
    saveCache(text);
    return { rows: rows, offline: false };
  } catch (e) {
    var cached = readCache();
    return { rows: cached ? parseCsv(cached) : [], offline: true };
  }
}

// ---- formatting ---------------------------------------------------------
function dateMs(iso) { var p = iso.split("-"); return Date.UTC(+p[0], +p[1] - 1, +p[2]); }
function fmtDate(iso) { var d = new Date(dateMs(iso)); return MONTHS[d.getUTCMonth()] + " " + d.getUTCDate() + ", " + d.getUTCFullYear(); }
// "Dec 7", or "Dec 31, 2025" if that reading is from another year than the newest one.
function fmtShortDate(iso, newestIso) {
  var d = new Date(dateMs(iso));
  var out = MONTHS[d.getUTCMonth()] + " " + d.getUTCDate();
  if (newestIso && newestIso.slice(0, 4) !== iso.slice(0, 4)) out += ", " + d.getUTCFullYear();
  return out;
}
function num2(v) { return (Math.round(v * 100) / 100).toFixed(2); }

function ageDays(iso, now) { return Math.floor((now.getTime() - dateMs(iso)) / DAY); }

// Builds the lines the widget shows. Pure: no Scriptable calls, easy to test.
function buildModel(result, now) {
  var rows = result.rows;
  var m = { offline: result.offline, stale: false, hasData: rows.length > 0, notes: [] };
  if (!rows.length) {
    m.notes.push("Offline");
    m.notes.push("No saved reading yet");
    return m;
  }
  var last = rows[rows.length - 1], prev = rows.length > 1 ? rows[rows.length - 2] : null;
  var elev = parseFloat(last.elevation_ft);
  m.elev = last.elevation_ft;
  m.temp = last.water_temp_f === "" || last.water_temp_f === undefined ? "n/a" : last.water_temp_f;
  m.flow = last.outflow_cfs === "" || last.outflow_cfs === undefined ? "n/a" : last.outflow_cfs;
  m.date = fmtDate(last.date);
  if (prev) {
    var diff = Math.round((elev - parseFloat(prev.elevation_ft)) * 100) / 100;
    m.change = (diff > 0 ? "+" : diff < 0 ? "-" : "") + num2(Math.abs(diff)) + " ft since " + fmtShortDate(prev.date, last.date);
  } else {
    m.change = "No earlier reading";
  }
  var full = parseFloat(last.full_pool_ft);
  if (!isFinite(full)) full = FULL_POOL_FALLBACK_FT;
  var below = Math.round((full - elev) * 100) / 100;
  m.fullPool = num2(full).replace(/\.00$/, "");
  m.below = below >= 0 ? num2(below) + " ft below full pool (" + m.fullPool + " ft)"
                       : num2(-below) + " ft above full pool (" + m.fullPool + " ft)";
  // Shorter form for the medium widget's right column.
  m.belowShort = below >= 0 ? num2(below) + " ft below full pool " + m.fullPool
                            : num2(-below) + " ft above full pool " + m.fullPool;
  var age = ageDays(last.date, now);
  if (age > STALE_AFTER_DAYS) { m.stale = true; m.notes.push("Stale: reading is " + age + " days old"); }
  if (result.offline) m.notes.push("Offline: saved copy");
  return m;
}

// ---- widget drawing -----------------------------------------------------
function colors() {
  return {
    bg: new Color("#16355f"),
    ink: Color.white(),
    soft: new Color("#ffffff", 0.8),
    red: new Color("#f08a95"),
    warn: new Color("#ffd166")
  };
}

function addLine(parent, text, font, color) {
  var t = parent.addText(text);
  t.font = font;
  t.textColor = color;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  return t;
}

function drawWidget(m, family) {
  var c = colors();
  var w = new ListWidget();
  w.backgroundColor = c.bg;
  w.url = SITE_URL;
  w.refreshAfterDate = new Date(Date.now() + REFRESH_HOURS * 60 * 60 * 1000);
  w.setPadding(12, 14, 12, 14);
  var medium = family === "medium" || family === "large" || family === "extraLarge";

  addLine(w, "Turtle-Flambeau", Font.semiboldSystemFont(11), c.soft);
  w.addSpacer(4);

  if (!m.hasData) {
    addLine(w, m.notes[0], Font.boldSystemFont(16), c.warn);
    addLine(w, m.notes[1], Font.systemFont(12), c.soft);
    return w;
  }

  if (!medium) {
    addLine(w, m.elev + " ft", Font.boldSystemFont(26), c.ink);
    addLine(w, "Water " + (m.temp === "n/a" ? "temp n/a" : m.temp + " °F"), Font.systemFont(13), c.ink);
    w.addSpacer();
    addLine(w, m.change, Font.systemFont(11), c.soft);
    addLine(w, m.date, Font.systemFont(11), c.soft);
  } else {
    var row = w.addStack();
    row.layoutHorizontally();
    row.centerAlignContent();
    var left = row.addStack();
    left.layoutVertically();
    addLine(left, m.elev + " ft", Font.boldSystemFont(34), c.ink);
    addLine(left, m.change, Font.systemFont(12), c.soft);
    row.addSpacer();
    var right = row.addStack();
    right.layoutVertically();
    addLine(right, "Water " + (m.temp === "n/a" ? "temp n/a" : m.temp + " °F"), Font.systemFont(14), c.ink);
    addLine(right, "Outflow " + (m.flow === "n/a" ? "n/a" : m.flow + " cfs"), Font.systemFont(14), c.ink);
    addLine(right, m.belowShort, Font.systemFont(12), c.soft);
    w.addSpacer();
    addLine(w, m.date, Font.systemFont(11), c.soft);
  }
  m.notes.forEach(function (n) { addLine(w, n, Font.semiboldSystemFont(11), c.warn); });
  return w;
}

async function main() {
  var result = await getReadings();
  var model = buildModel(result, new Date());
  var family = config.widgetFamily || "small";
  var widget = drawWidget(model, family);
  if (config.runsInWidget) {
    Script.setWidget(widget);
  } else {
    // Run inside the Scriptable app: show a medium preview.
    await drawWidget(model, "medium").presentMedium();
  }
  Script.complete();
}

main();
