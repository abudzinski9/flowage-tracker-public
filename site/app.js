// Flowage tracker site. Plain JS, no libraries. Reads data/readings.csv and data/history.csv.
(function () {
  "use strict";
  var RED = "#da2c3f", DEEP_RED = "#8f1d2c", BLUE = "#2f6db5", DEEP_BLUE = "#16355f";
  var DAY = 86400000;
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var YEAR_COLORS = ["#16355f", "#2f6db5", "#7fb0e6", "#8f1d2c", "#da2c3f", "#f08a95", "#5c1220", "#3a86c8", "#b3263a", "#26507f", "#c45a66", "#0f2744"];
  // Limits and targets from public documents (see HISTORY-SOURCES.md).
  var REFS = [
    { y: 1572.0, label: "Full pool 1572", color: DEEP_RED },
    { y: 1571.5, label: "Apr 20 refill target 1571.5", color: BLUE },
    { y: 1568.0, label: "Summer drawdown limit 1568", color: "#6b7280" }
  ];
  var SOURCE_NAMES = {
    xcel_hydro_page: "Xcel Energy daily log",
    wayback_xcel_old_page: "Xcel old page (Wayback copy)",
    tfftl_newsletter: "TFFTL newsletter"
  };

  var state = { live: [], hist: [], win: { elev: "all", flow: "all", usgs: "usgs_nwis_05357500" } };

  function sourceName(src) {
    if (SOURCE_NAMES[src]) return SOURCE_NAMES[src];
    var m = /^usgs_nwis_(\d+)$/.exec(src);
    return m ? "USGS gauge " + m[1] : src;
  }
  function toT(d) { var p = d.split("-"); return Date.UTC(+p[0], +p[1] - 1, +p[2]); }
  function fmtDate(t) { var d = new Date(t); return MONTHS[d.getUTCMonth()] + " " + d.getUTCDate() + ", " + d.getUTCFullYear(); }
  function isoDate(t) { return new Date(t).toISOString().slice(0, 10); }
  function el(id) { return document.getElementById(id); }
  function num(v) { return Math.round(v * 100) / 100; }

  function parseCsv(text) {
    var lines = text.replace(/\r/g, "").split("\n").filter(function (l) { return l.length; });
    var head = lines[0].split(",");
    return lines.slice(1).map(function (l) {
      var c = l.split(","), o = {};
      head.forEach(function (h, i) { o[h] = c[i]; });
      return o;
    });
  }
  function load(url) {
    return fetch(url, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(url + " " + r.status);
      return r.text();
    }).then(parseCsv);
  }

  // ---- point sets -------------------------------------------------------
  function pointsFor(series) {
    // Live rows win over history rows for the same date.
    var liveKey = { elevation_ft: "elevation_ft", outflow_cfs: "outflow_cfs" }[series];
    var out = [], liveDates = {};
    state.live.forEach(function (r) {
      if (r[liveKey] === "" || r[liveKey] === undefined) return;
      liveDates[r.date] = true;
      out.push({ t: toT(r.date), v: +r[liveKey], src: r.source, date: r.date });
    });
    state.hist.forEach(function (r) {
      if (r.series !== series || liveDates[r.date]) return;
      out.push({ t: toT(r.date), v: +r.value, src: r.source, date: r.date });
    });
    out.sort(function (a, b) { return a.t - b.t; });
    return out;
  }
  function usgsPoints(src) {
    var out = [];
    state.hist.forEach(function (r) {
      if (r.series === "usgs_river_flow_cfs" && r.source === src) out.push({ t: toT(r.date), v: +r.value, src: r.source, date: r.date });
    });
    out.sort(function (a, b) { return a.t - b.t; });
    return out;
  }
  function applyWindow(points, mode) {
    if (!points.length) return points;
    if (mode === "live") return points.filter(function (p) { return p.src === "xcel_hydro_page"; });
    if (mode === "year") {
      var max = points[points.length - 1].t;
      return points.filter(function (p) { return p.t >= max - 365 * DAY; });
    }
    return points;
  }

  // ---- generic SVG chart ------------------------------------------------
  function niceStep(span, n) {
    var raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
    return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag;
  }
  function svgEl(name, attrs, text) {
    var e = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function drawChart(svg, o) {
    // o: series [{label,color,points,line,maxGap,dots}], refs, xmode "time"|"doy", yfmt, info element id
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var W = Math.max(svg.parentNode.clientWidth, 280), H = Math.round(Math.min(Math.max(W * 0.68, 230), 330));
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.setAttribute("width", W); svg.setAttribute("height", H);
    var m = { l: 46, r: 10, t: 12, b: 26 }, iw = W - m.l - m.r, ih = H - m.t - m.b;
    var all = [];
    o.series.forEach(function (s) { all = all.concat(s.points); });
    svg.setAttribute("data-count", String(all.length));
    o.series.forEach(function (s, i) { svg.setAttribute("data-count-" + i, String(s.points.length)); });
    if (!all.length) {
      svg.appendChild(svgEl("text", { x: W / 2, y: H / 2, "text-anchor": "middle", fill: "#5b6575", "font-size": 14 }, "No readings in this window yet."));
      return;
    }
    var xs = all.map(function (p) { return o.xmode === "doy" ? p.x : p.t; });
    var xmin = Math.min.apply(null, xs), xmax = Math.max.apply(null, xs);
    if (o.xmode === "doy") { xmin = 0; xmax = 365; }
    else if (xmax - xmin < 14 * DAY) { var mid = (xmax + xmin) / 2; xmin = mid - 7 * DAY; xmax = mid + 7 * DAY; }
    var ymin = Infinity, ymax = -Infinity;
    all.forEach(function (p) { if (p.v < ymin) ymin = p.v; if (p.v > ymax) ymax = p.v; });
    (o.refs || []).forEach(function (r) { if (r.y < ymin) ymin = r.y; if (r.y > ymax) ymax = r.y; });
    if (o.yzero) ymin = 0;
    var pad = (ymax - ymin) * 0.08 || 1;
    ymax += pad; if (!o.yzero) ymin -= pad;
    var step = niceStep(ymax - ymin, 5);
    var y0 = Math.floor(ymin / step) * step, y1 = Math.ceil(ymax / step) * step;
    function X(x) { return m.l + (x - xmin) / (xmax - xmin) * iw; }
    function Y(v) { return m.t + ih - (v - y0) / (y1 - y0) * ih; }

    var g = svgEl("g", {}); svg.appendChild(g);
    // y grid + labels
    for (var v = y0; v <= y1 + step / 1000; v += step) {
      g.appendChild(svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: "#e6eaf0", "stroke-width": 1 }));
      var lab = step < 1 ? v.toFixed(1) : String(Math.round(v));
      if (o.yfmt) lab = o.yfmt(v);
      g.appendChild(svgEl("text", { x: m.l - 6, y: Y(v) + 4, "text-anchor": "end", "font-size": 11, fill: "#5b6575" }, lab));
    }
    // x ticks
    var ticks = [];
    if (o.xmode === "doy") {
      var cum = 0, days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
      for (var mi = 0; mi < 12; mi++) { ticks.push({ x: cum + days[mi] / 2, label: MONTHS[mi][0], minor: false }); cum += days[mi]; }
      cum = 0;
      for (mi = 0; mi < 12; mi++) { g.appendChild(svgEl("line", { x1: X(cum), x2: X(cum), y1: m.t, y2: m.t + ih, stroke: "#eef1f5" })); cum += days[mi]; }
    } else {
      var spanDays = (xmax - xmin) / DAY;
      var d0 = new Date(xmin), cur;
      if (spanDays > 3 * 365) {
        var every = spanDays > 60 * 365 ? 10 : spanDays > 25 * 365 ? 5 : spanDays > 8 * 365 ? 2 : 1;
        var yr = d0.getUTCFullYear() + 1; yr += (every - yr % every) % every;
        for (; Date.UTC(yr, 0, 1) <= xmax; yr += every) ticks.push({ x: Date.UTC(yr, 0, 1), label: String(yr) });
      } else if (spanDays > 60) {
        var eachM = spanDays > 540 ? 6 : spanDays > 240 ? 3 : 1;
        cur = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth() + 1, 1);
        while (cur <= xmax) {
          var cd = new Date(cur);
          if (cd.getUTCMonth() % eachM === 0) ticks.push({ x: cur, label: MONTHS[cd.getUTCMonth()] + (cd.getUTCMonth() === 0 || ticks.length === 0 ? " " + String(cd.getUTCFullYear()).slice(2) : "") });
          cur = Date.UTC(cd.getUTCFullYear(), cd.getUTCMonth() + 1, 1);
        }
      } else {
        var dstep = spanDays > 30 ? 10 : spanDays > 14 ? 5 : 2;
        for (cur = Math.ceil(xmin / DAY / dstep) * dstep * DAY; cur <= xmax; cur += dstep * DAY) { var dd = new Date(cur); ticks.push({ x: cur, label: MONTHS[dd.getUTCMonth()] + " " + dd.getUTCDate() }); }
      }
    }
    ticks.forEach(function (t) {
      g.appendChild(svgEl("text", { x: X(t.x), y: H - 8, "text-anchor": "middle", "font-size": 11, fill: "#5b6575" }, t.label));
    });
    // axes
    g.appendChild(svgEl("line", { x1: m.l, x2: W - m.r, y1: m.t + ih, y2: m.t + ih, stroke: "#9aa4b2" }));
    // reference lines
    (o.refs || []).forEach(function (r, i) {
      if (Y(r.y) < m.t - 1 || Y(r.y) > m.t + ih + 1) return;
      g.appendChild(svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(r.y), y2: Y(r.y), stroke: r.color, "stroke-width": 1.2, "stroke-dasharray": "2 4", "data-ref": r.label }));
      g.appendChild(svgEl("text", { x: W - m.r - 2, y: Y(r.y) + (i === 1 ? 11 : -3), "text-anchor": "end", "font-size": 10, fill: r.color }, r.label));
    });
    // series
    var flat = [];
    o.series.forEach(function (s) {
      var pts = s.points.map(function (p) { return { p: p, px: X(o.xmode === "doy" ? p.x : p.t), py: Y(p.v), color: p.color || s.color }; });
      if (s.line) {
        var d = "", prev = null;
        pts.forEach(function (q) {
          var gapOk = prev && (q.p.t - prev.p.t) <= (s.maxGap || 3) * DAY;
          d += (gapOk ? "L" : "M") + q.px.toFixed(1) + " " + q.py.toFixed(1);
          prev = q;
        });
        g.appendChild(svgEl("path", { d: d, fill: "none", stroke: s.color, "stroke-width": s.dots === false ? 1.2 : 1.8, "stroke-linejoin": "round" }));
      }
      if (s.dots !== false) {
        pts.forEach(function (q) {
          var shape = q.p.src === "xcel_hydro_page" ? "circle" : "rect";
          var e = shape === "circle" ? svgEl("circle", { cx: q.px, cy: q.py, r: 4, fill: q.color, stroke: "#fff", "stroke-width": 1 })
            : svgEl("rect", { x: q.px - 3.5, y: q.py - 3.5, width: 7, height: 7, rx: 1.5, fill: q.color, stroke: "#fff", "stroke-width": 1 });
          e.setAttribute("class", "pt");
          g.appendChild(e);
        });
      }
      pts.forEach(function (q) { flat.push(q); });
    });
    // tap / hover: nearest point
    var ring = svgEl("circle", { r: 8, fill: "none", stroke: RED, "stroke-width": 2, visibility: "hidden" });
    svg.appendChild(ring);
    var info = el(o.info);
    function pick(ev) {
      var rect = svg.getBoundingClientRect();
      var sx = (ev.clientX - rect.left) * (W / rect.width), sy = (ev.clientY - rect.top) * (H / rect.height);
      var best = null, bd = Infinity;
      for (var i = 0; i < flat.length; i++) {
        var dx = flat[i].px - sx, dy = flat[i].py - sy, dist = dx * dx + dy * dy * 0.25;
        if (dist < bd) { bd = dist; best = flat[i]; }
      }
      if (!best || Math.sqrt(bd) > 40) return;
      ring.setAttribute("cx", best.px); ring.setAttribute("cy", best.py); ring.setAttribute("visibility", "visible");
      if (info) info.textContent = fmtDate(best.p.t) + ": " + o.valueText(best.p.v) + " (source: " + sourceName(best.p.src) + ")";
    }
    svg.onpointerdown = pick;
    svg.onpointermove = function (ev) { if (ev.pointerType === "mouse") pick(ev); };
  }

  function scopeText(label, points, extra) {
    if (!points.length) return "Source scope: " + label + ". Window: no readings yet.";
    var live = points.filter(function (p) { return p.src === "xcel_hydro_page"; }).length;
    return "Source scope: " + label + ". Window: " + fmtDate(points[0].t) + " to " + fmtDate(points[points.length - 1].t) +
      ". " + points.length + " readings shown (" + live + " from the daily log, " + (points.length - live) + " from older sources)." + (extra || "");
  }
  function legend(id, items) {
    var box = el(id); box.innerHTML = "";
    items.forEach(function (it) {
      var s = document.createElement("span");
      var i = document.createElement("i"); i.style.background = it.color; if (it.square) i.className = "sq";
      s.appendChild(i); s.appendChild(document.createTextNode(it.text)); box.appendChild(s);
    });
  }
  function buttons(chartKey, options) {
    var box = document.querySelector('.win[data-chart="' + chartKey + '"]'); box.innerHTML = "";
    options.forEach(function (op) {
      var b = document.createElement("button"); b.type = "button"; b.textContent = op.text;
      b.setAttribute("aria-pressed", String(state.win[chartKey] === op.value));
      b.onclick = function () { state.win[chartKey] = op.value; renderAll(); };
      box.appendChild(b);
    });
  }

  // ---- sections ---------------------------------------------------------
  function renderTimeChart(key, series, label, unit, svgId) {
    var pts = applyWindow(pointsFor(series), state.win[key]);
    buttons(key, [{ text: "All history", value: "all" }, { text: "Last 12 months", value: "year" }, { text: "Daily log only", value: "live" }]);
    var xcel = pts.filter(function (p) { return p.src === "xcel_hydro_page"; });
    var old = pts.filter(function (p) { return p.src !== "xcel_hydro_page"; });
    drawChart(el(svgId), {
      xmode: "time", info: "info-" + key, valueText: function (v) { return num(v) + " " + unit; },
      refs: key === "elev" ? REFS : [],
      series: [
        { label: "Older sources", color: BLUE, points: old, line: false },
        { label: "Daily log", color: RED, points: xcel, line: true, maxGap: 3 }
      ].map(function (s) { return s; })
    });
    // line between consecutive points of the daily log only; older points are dots only (gaps are real)
    legend("legend-" + key, [{ color: RED, text: "Xcel daily log (dots joined when days are consecutive)" }, { color: BLUE, square: true, text: "Older sources (single readings, not joined)" }]);
    el("scope-" + key).textContent = scopeText(label, pts);
  }

  function renderSeason() {
    var pts = pointsFor("elevation_ft");
    var byYear = {};
    pts.forEach(function (p) {
      var d = new Date(p.t), yr = d.getUTCFullYear();
      var doy = Math.round((p.t - Date.UTC(yr, 0, 1)) / DAY);
      (byYear[yr] = byYear[yr] || []).push({ t: p.t, v: p.v, src: p.src, date: p.date, x: doy });
    });
    var years = Object.keys(byYear).sort();
    var colorOf = {}; years.forEach(function (y, i) { colorOf[y] = YEAR_COLORS[i % YEAR_COLORS.length]; });
    var series = years.map(function (y) { return { label: y, color: colorOf[y], points: byYear[y], line: false }; });
    drawChart(el("chart-season"), {
      xmode: "doy", info: "info-season", valueText: function (v) { return num(v) + " ft"; }, refs: [REFS[0]], series: series
    });
    legend("legend-season", years.map(function (y) { return { color: colorOf[y], text: y + " (" + byYear[y].length + ")" }; }));
    var yrsMore = years.length < 3 ? " Only " + years.length + " year" + (years.length === 1 ? "" : "s") + " of readings so far, so this fills in as days are logged." : "";
    el("scope-season").textContent = scopeText("lake level, all sources", pts, yrsMore);
  }

  function renderUsgs() {
    var src = state.win.usgs;
    buttons("usgs", [{ text: "Flowage gauge 1927 to 1961", value: "usgs_nwis_05357500" }, { text: "Butternut 1914 to 1938", value: "usgs_nwis_05358000" }]);
    var pts = usgsPoints(src);
    drawChart(el("chart-usgs"), {
      xmode: "time", info: "info-usgs", yzero: true, valueText: function (v) { return Math.round(v) + " cfs river flow"; },
      series: [{ label: src, color: DEEP_BLUE, points: pts, line: true, maxGap: 5, dots: false }]
    });
    var name = src === "usgs_nwis_05357500" ? "Flambeau River at Flambeau Flowage, WI" : "Flambeau River near Butternut, WI";
    el("scope-usgs").textContent = "Source scope: USGS daily mean river flow (cfs), " + name + " (gauge " + src.slice(-8) + "). Window: " +
      (pts.length ? fmtDate(pts[0].t) + " to " + fmtDate(pts[pts.length - 1].t) : "none") + ". " + pts.length + " daily values. This is river flow, not dam outflow.";
  }

  function gaugeSvg(level) {
    var lo = 1563, hi = 1573, top = 12, bot = 212, tx = 6, tw = 36;
    function Y(e) { return bot - (e - lo) / (hi - lo) * (bot - top); }
    var yl = Math.max(top, Math.min(bot, Y(level)));
    var s = '<svg viewBox="0 0 150 226" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Lake level gauge">' +
      '<defs><clipPath id="tube"><rect x="' + tx + '" y="' + top + '" width="' + tw + '" height="' + (bot - top) + '" rx="8"/></clipPath>' +
      '<linearGradient id="wg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5b9ae0"/><stop offset="1" stop-color="#16355f"/></linearGradient></defs>' +
      '<rect x="' + tx + '" y="' + top + '" width="' + tw + '" height="' + (bot - top) + '" rx="8" fill="#eef3fa" stroke="#9aa4b2"/>' +
      '<g clip-path="url(#tube)"><rect x="' + tx + '" y="' + yl + '" width="' + tw + '" height="' + (bot - yl) + '" fill="url(#wg)"/>' +
      '<g class="wave"><path d="M' + (tx - 24) + ' ' + yl + ' q6 -5 12 0 t12 0 t12 0 t12 0 t12 0 t12 0 t12 0 V' + (yl + 8) + ' H' + (tx - 24) + ' Z" fill="#7fb0e6" opacity=".75"/></g></g>';
    for (var e = 1564; e <= 1572; e += 2) {
      var y = Y(e), isFull = e === 1572, isLim = e === 1568;
      s += '<line x1="' + (tx + tw) + '" x2="' + (tx + tw + 6) + '" y1="' + y + '" y2="' + y + '" stroke="' + (isFull ? DEEP_RED : "#9aa4b2") + '" stroke-width="' + (isFull ? 2 : 1) + '"/>' +
        '<text x="' + (tx + tw + 9) + '" y="' + (y + 3.5) + '" font-size="10" fill="' + (isFull ? DEEP_RED : isLim ? "#4b5563" : "#5b6575") + '">' + e + (isFull ? " full pool" : isLim ? " summer limit" : "") + '</text>';
    }
    s += '<polygon points="' + (tx - 5) + ',' + (yl - 5) + ' ' + (tx + 2) + ',' + yl + ' ' + (tx - 5) + ',' + (yl + 5) + '" fill="' + RED + '"/>';
    return s + "</svg>";
  }

  function renderNow() {
    if (!state.live.length) {
      el("stamp").textContent = "No live reading logged yet";
      el("now-src").textContent = "Source scope: Xcel Energy hydro page. No readings in the daily log yet.";
      return;
    }
    var rows = state.live.slice().sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    var last = rows[rows.length - 1], prev = rows.length > 1 ? rows[rows.length - 2] : null;
    var elev = +last.elevation_ft, full = +last.full_pool_ft || 1572;
    el("now-elev").textContent = last.elevation_ft;
    el("now-flow").textContent = last.outflow_cfs;
    el("now-temp").textContent = last.water_temp_f === "" ? "n/a" : last.water_temp_f;
    var below = full - elev;
    el("now-below").textContent = below >= 0 ? num(below) + " ft below full pool (" + full + " ft)" : num(-below) + " ft above full pool (" + full + " ft)";
    el("now-change").textContent = prev
      ? (elev - +prev.elevation_ft >= 0 ? "Up " : "Down ") + num(Math.abs(elev - +prev.elevation_ft)) + " ft since " + fmtDate(toT(prev.date)) + "; outflow " + prev.outflow_cfs + " to " + last.outflow_cfs + " cfs"
      : "First daily reading. Changes show up after the second day.";
    el("gauge").innerHTML = gaugeSvg(elev);
    var saved = "";
    if (last.fetched_at) {
      saved = " · saved " + new Date(last.fetched_at).toLocaleString("en-US", { timeZone: "America/Chicago", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) + " CT";
    }
    var age = Math.floor((Date.now() - toT(last.date)) / DAY);
    el("stamp").textContent = "Last updated: Xcel reading for " + fmtDate(toT(last.date)) + saved + (age > 2 ? " · " + age + " days old" : "");
    el("now-src").textContent = "Source scope: Xcel Energy hydro page, Turtle-Flambeau Flowage, reading dated " + last.date + ". Xcel marks this data provisional.";
  }

  function renderAll() {
    renderNow();
    renderTimeChart("elev", "elevation_ft", "lake level (feet above sea level) at the Turtle-Flambeau dam", "ft", "chart-elev");
    renderTimeChart("flow", "outflow_cfs", "dam outflow / discharge (cfs)", "cfs", "chart-flow");
    renderSeason();
    renderUsgs();
  }

  Promise.all([load("data/readings.csv"), load("data/history.csv")]).then(function (res) {
    state.live = res[0]; state.hist = res[1];
    renderAll();
    var t; window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(renderAll, 150); });
    document.body.setAttribute("data-ready", "1");
  }).catch(function (err) {
    el("stamp").textContent = "Could not load data: " + err.message;
  });
})();
