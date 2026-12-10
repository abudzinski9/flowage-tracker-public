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

  // Range per chart: mode "all" | "1w" | "1m" | "1y" | "custom" (custom uses from/to, ISO dates).
  // range[key] stays null until the first render picks the default (1Y if it has data, else All).
  var state = { live: [], hist: [], yearPoints: {}, win: { usgs: "usgs_nwis_05357500" },
                range: { elev: null, flow: null, temp: null } };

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

  // Optional file: a missing file must not stop the other charts.
  function loadOptional(url) {
    return fetch(url, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) return [];
      return r.text().then(parseCsv);
    }).catch(function () { return []; });
  }

  function pointsFor(series) {
    // Live rows win over history rows for the same date.
    var liveKey = { elevation_ft: "elevation_ft", outflow_cfs: "outflow_cfs", water_temp_f: "water_temp_f" }[series];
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
  // ---- date ranges ------------------------------------------------------
  function isoOf(t) { return new Date(t).toISOString().slice(0, 10); }
  function shiftBack(t, mode) {
    var d = new Date(t), y = d.getUTCFullYear(), m = d.getUTCMonth(), day = d.getUTCDate();
    if (mode === "1w") return t - 7 * DAY;
    if (mode === "1m") return Date.UTC(y, m - 1, day);
    if (mode === "1y") return Date.UTC(y - 1, m, day);
    return t;
  }
  function dataSpan(points) {
    if (!points.length) return null;
    return { min: points[0].t, max: points[points.length - 1].t };
  }
  function clampDate(iso, span) {
    var t = toT(iso);
    if (span) { t = Math.max(span.min, Math.min(span.max, t)); }
    return isoOf(t);
  }
  // Returns {from, to} in ms for the chosen range (null = open end), or null for All.
  function rangeBounds(r, span) {
    if (!r || r.mode === "all") return null;
    if (r.mode === "custom") {
      return { from: r.from ? toT(r.from) : null, to: r.to ? toT(r.to) + DAY - 1 : null };
    }
    if (!span) return null;
    return { from: shiftBack(span.max, r.mode), to: span.max };
  }
  function inBounds(t, b) {
    if (!b) return true;
    return (b.from === null || t >= b.from) && (b.to === null || t <= b.to);
  }
  function applyRange(points, r) {
    var b = rangeBounds(r, dataSpan(points));
    return b ? points.filter(function (p) { return inBounds(p.t, b); }) : points;
  }
  function defaultRange(points) {
    var oneYear = { mode: "1y" };
    return applyRange(points, oneYear).length ? oneYear : { mode: "all" };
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
      var t1 = svgEl("text", { x: W / 2, y: H / 2 - 8, "text-anchor": "middle", fill: "#5b6575", "font-size": 15, "font-weight": "bold" }, o.emptyText || "No readings in this window yet.");
      svg.appendChild(t1);
      if (o.emptyText) svg.appendChild(svgEl("text", { x: W / 2, y: H / 2 + 14, "text-anchor": "middle", fill: "#5b6575", "font-size": 12 }, "Try a wider range or All."));
      return;
    }
    var xs = all.map(function (p) { return o.xmode === "doy" ? p.x : p.t; });
    var xmin = Math.min.apply(null, xs), xmax = Math.max.apply(null, xs);
    if (o.xmode === "doy") { xmin = 0; xmax = 365; }
    else if (o.xrange) {
      // custom range: the axis is the chosen From/To, so the plot visibly follows the picked dates
      if (o.xrange.from !== null) xmin = o.xrange.from;
      if (o.xrange.to !== null) xmax = o.xrange.to;
      if (xmax <= xmin) xmax = xmin + DAY;
    }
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
        if (s.dash) g.lastChild.setAttribute("stroke-dasharray", s.dash);
      }
      if (s.dots !== false) {
        pts.forEach(function (q) {
          var shape = q.p.src === "xcel_hydro_page" ? "circle" : "rect";
          var e = shape === "circle" ? svgEl("circle", { cx: q.px, cy: q.py, r: 4, fill: q.color, stroke: "#fff", "stroke-width": 1 })
            : svgEl("rect", { x: q.px - 3.5, y: q.py - 3.5, width: 7, height: 7, rx: 1.5, fill: q.color, stroke: "#fff", "stroke-width": 1 });
          e.setAttribute("class", "pt");
          if (q.p.date) e.setAttribute("data-date", q.p.date); // for tests: which day a dot is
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
      if (it.open) { i.className = "open"; i.style.borderColor = it.color; }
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
  var RANGE_BUTTONS = [{ text: "1W", value: "1w", title: "Last week" }, { text: "1M", value: "1m", title: "Last month" },
                       { text: "1Y", value: "1y", title: "Last year" }, { text: "All", value: "all", title: "All history" }];

  // The quick buttons and the From/To inputs are built once per chart and then only updated.
  // Rebuilding them on every render (box.innerHTML = "") replaced the date input while the iOS
  // picker was open, so a date chosen in the picker was lost and the chart did not change.
  function rangeControls(key, allPoints) {
    var box = document.querySelector('.win[data-chart="' + key + '"]');
    var r = state.range[key];
    var span = dataSpan(allPoints);
    if (box.getAttribute("data-built") === "1") { updateRangeControls(key, box, r, span); return; }
    box.setAttribute("data-built", "1");
    var row = document.createElement("div"); row.className = "range-row";
    row.setAttribute("role", "group"); row.setAttribute("aria-label", "Quick date range");
    RANGE_BUTTONS.forEach(function (op) {
      var b = document.createElement("button"); b.type = "button"; b.textContent = op.text;
      b.title = op.title; b.setAttribute("aria-label", op.title);
      b.setAttribute("data-range", op.value);
      b.setAttribute("aria-pressed", String(r.mode === op.value));
      b.onclick = function () { state.range[key] = { mode: op.value }; renderAll(); };
      row.appendChild(b);
    });
    var cb = document.createElement("button"); cb.type = "button"; cb.textContent = "Custom";
    cb.setAttribute("data-range", "custom");
    cb.setAttribute("aria-pressed", String(r.mode === "custom"));
    cb.onclick = function () {
      var r = state.range[key]; // current range, not the one from when the buttons were built
      var b = rangeBounds(r, span) || {};
      state.range[key] = { mode: "custom",
        from: r.from || isoOf(b.from !== null && b.from !== undefined ? b.from : (span ? span.min : Date.now())),
        to: r.to || isoOf(b.to !== null && b.to !== undefined ? b.to : (span ? span.max : Date.now())) };
      renderAll();
    };
    row.appendChild(cb);
    box.appendChild(row);
    // Year row: All + every year that has data in this chart. Built once with the other controls.
    if (!box.querySelector(".year-row")) {
      var yr = document.createElement("div"); yr.className = "year-row";
      yr.setAttribute("role", "group"); yr.setAttribute("aria-label", "Show one year");
      box.appendChild(yr);
    }

    {
      // Always built (hidden unless Custom is chosen) so switching to Custom never has to recreate the inputs.
      var cr = document.createElement("div"); cr.className = "custom-row";
      cr.hidden = r.mode !== "custom";
      var minIso = span ? isoOf(span.min) : "", maxIso = span ? isoOf(span.max) : "";
      [["from", "From"], ["to", "To"]].forEach(function (pair) {
        var lab = document.createElement("label"); lab.textContent = pair[1];
        var inp = document.createElement("input"); inp.type = "date";
        inp.id = "range-" + key + "-" + pair[0];
        inp.value = r[pair[0]] || "";
        if (minIso) inp.min = minIso;
        if (maxIso) inp.max = maxIso;
        // iOS Safari date pickers do not agree on which event carries the final value
        // (change while a wheel moves, blur/focusout when the picker is dismissed), so listen to all of them.
        ["input", "change", "blur", "focusout"].forEach(function (evName) {
          inp.addEventListener(evName, function (ev) { applyCustomDate(key, pair[0], inp, ev.type); });
        });
        lab.appendChild(inp); cr.appendChild(lab);
      });
      box.appendChild(cr);
    }
    updateRangeControls(key, box, r, span);
  }

  // Years (as strings) that have at least one point, ascending.
  function yearsWithData(points) {
    var seen = {};
    points.forEach(function (p) { seen[new Date(p.t).getUTCFullYear()] = true; });
    return Object.keys(seen).sort();
  }
  function yearOfRange(r) {
    // the year if the range is exactly Jan 1 - Dec 31 of one year, else null
    if (!r || r.mode !== "custom" || !r.from || !r.to) return null;
    var y = r.from.slice(0, 4);
    return (r.from === y + "-01-01" && r.to === y + "-12-31") ? y : null;
  }

  function updateRangeControls(key, box, r, span) {
    box.querySelectorAll("button[data-range]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(r.mode === b.getAttribute("data-range")));
    });
    var cr = box.querySelector(".custom-row");
    if (cr) cr.hidden = r.mode !== "custom";
    var yrow = box.querySelector(".year-row");
    if (yrow && span) {
      var years = yearsWithData(state.yearPoints[key] || []);
      var sig = years.join(",");
      if (yrow.getAttribute("data-years") !== sig) {
        yrow.innerHTML = "";
        yrow.setAttribute("data-years", sig);
        ["all"].concat(years).forEach(function (y) {
          var b = document.createElement("button"); b.type = "button";
          b.textContent = y === "all" ? "All years" : y;
          b.setAttribute("data-year", y);
          b.onclick = function () {
            if (y === "all") { state.range[key] = { mode: "all" }; }
            else { state.range[key] = { mode: "custom", from: y + "-01-01", to: y + "-12-31" }; }
            renderAll();
          };
          yrow.appendChild(b);
        });
      }
      var active = r.mode === "all" ? "all" : yearOfRange(r);
      yrow.querySelectorAll("button[data-year]").forEach(function (b) {
        b.setAttribute("aria-pressed", String(b.getAttribute("data-year") === active));
      });
    }
    ["from", "to"].forEach(function (which) {
      var inp = el("range-" + key + "-" + which);
      if (!inp) return;
      if (span) { inp.min = isoOf(span.min); inp.max = isoOf(span.max); }
      // do not overwrite the field the user is editing
      if (document.activeElement !== inp && r.mode === "custom") inp.value = r[which] || "";
    });
  }

  // Reads a date input (always YYYY-MM-DD) and applies it to the chart's custom range.
  function applyCustomDate(key, which, inp, evName) {
    var v = inp.value;
    if (v && !/^\d{4}-\d{2}-\d{2}$/.test(v)) return; // incomplete typing: wait
    var span = inp.min && inp.max ? { min: toT(inp.min), max: toT(inp.max) } : null;
    var cur = state.range[key] || { mode: "custom" };
    var next = { mode: "custom", from: cur.from || "", to: cur.to || "" };
    next[which] = v ? clampDate(v, span) : "";
    if (next.from && next.to && next.from > next.to) {
      if (which === "from") next.to = next.from; else next.from = next.to;
    }
    var same = cur.mode === "custom" && cur.from === next.from && cur.to === next.to;
    if (!same) {
      state.range[key] = next;
      renderAll();
    }
    // Show the applied (possibly clamped) dates in both inputs. Not while the user is still editing
    // this field (input event), so typing is not interrupted; change/blur commit it.
    ["from", "to"].forEach(function (w) {
      var i = el("range-" + key + "-" + w);
      if (!i) return;
      if (document.activeElement === i && evName === "input") return;
      i.value = next[w] || "";
    });
  }

  function rangeLabel(r, span) {
    var names = { "1w": "last week", "1m": "last month", "1y": "last year" };
    var b = rangeBounds(r, span);
    if (!b) return span ? fmtDate(span.min) + " to " + fmtDate(span.max) + " (all history)" : "no readings yet";
    var from = b.from !== null ? b.from : (span ? span.min : null);
    var to = b.to !== null ? b.to : (span ? span.max : null);
    var txt = (from !== null ? fmtDate(from) : "?") + " to " + (to !== null ? fmtDate(to) : "?");
    if (names[r.mode]) txt += " (" + names[r.mode] + ")";
    if (r.mode === "custom") txt += " (custom)";
    return txt;
  }

  var INFO_PROMPT = "Tap a dot to see its date, value and source.";
  var lastRangeSig = {};
  // The "Tap a dot" readout under a chart is cleared when THAT chart's range changes
  // (quick buttons, Custom and its From/To dates, year buttons). Redraws for other reasons
  // (resize, another chart's controls) keep what the user tapped.
  function resetReadoutIfRangeChanged(key, r) {
    var sig = JSON.stringify(r);
    if (lastRangeSig[key] !== undefined && lastRangeSig[key] !== sig) {
      var info = el("info-" + key);
      if (info) info.textContent = INFO_PROMPT;
    }
    lastRangeSig[key] = sig;
  }

  function renderTimeChart(key, series, label, unit, svgId) {
    var allPoints = pointsFor(series);
    if (!state.range[key]) state.range[key] = defaultRange(allPoints);
    var r = state.range[key];
    var span = dataSpan(allPoints);
    var pts = applyRange(allPoints, r);
    resetReadoutIfRangeChanged(key, r);
    state.yearPoints[key] = allPoints;
    rangeControls(key, allPoints);
    var xcel = pts.filter(function (p) { return p.src === "xcel_hydro_page"; });
    var old = pts.filter(function (p) { return p.src !== "xcel_hydro_page"; });
    var svg = el(svgId);
    var chartSeries = [
        { label: "Older sources", color: BLUE, points: old, line: false },
        { label: "Daily log", color: RED, points: xcel, line: true, maxGap: 7 }
      ];
    drawChart(svg, {
      xmode: "time", info: "info-" + key, valueText: function (v) { return num(v) + " " + unit; },
      refs: key === "elev" ? REFS : [],
      emptyText: "No readings in this date range.",
      series: chartSeries,
      xrange: r.mode === "custom" ? rangeBounds(r, span) : null
    });
    // line between consecutive points of the daily log only; older points are dots only (gaps are real)
    var legendItems = [{ color: RED, text: "Xcel daily log (dots joined when readings are up to 7 days apart)" }, { color: BLUE, square: true, text: "Older sources (single readings, not joined)" }];
    legend("legend-" + key, legendItems);
    var chosen = rangeLabel(r, span);
    var live = pts.filter(function (p) { return p.src === "xcel_hydro_page"; }).length;
    var txt = "Source scope: " + label + ". Window: " + chosen + ".";
    if (!pts.length) {
      var near = "";
      if (allPoints.length) {
        var b = rangeBounds(r, span);
        var before = b && b.from !== null ? allPoints.filter(function (p) { return p.t < b.from; }) : [];
        var after = b && b.to !== null ? allPoints.filter(function (p) { return p.t > b.to; }) : [];
        var bits = [];
        if (before.length) bits.push("before it: " + fmtDate(before[before.length - 1].t));
        if (after.length) bits.push("after it: " + fmtDate(after[0].t));
        if (bits.length) near = " Nearest reading " + bits.join(", ") + ".";
        else near = " The data runs " + fmtDate(allPoints[0].t) + " to " + fmtDate(allPoints[allPoints.length - 1].t) + ".";
      }
      txt += " 0 readings in this range." + near + " Try a wider range or All.";
    } else {
      txt += " " + pts.length + (pts.length === 1 ? " reading shown (" : " readings shown (") + live + " from the daily log, " + (pts.length - live) + " from older sources).";
    }
    el("scope-" + key).textContent = txt;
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

  // ---- "No new data today" + last checked (site/data/status.json, written by every scrape run) ----
  // status.json: last_checked (UTC), last_checked_ct, checked_by, xcel_latest_date, stale.
  // Rule (Andrew, Dec 10, 2026): when Xcel's newest reading date is older than today in
  // America/Chicago, say "No new data today. Xcel last posted <date>. Last checked <time CT>."
  // Otherwise show a small "Last checked <time CT>".
  function ctDateOf(d) {
    // YYYY-MM-DD of an instant in America/Chicago.
    return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Chicago", year: "numeric", month: "2-digit", day: "2-digit" }).format(d);
  }
  function fmtIsoDate(iso) {
    var p = String(iso || "").split("-");
    if (p.length !== 3) return String(iso || "");
    return MONTHS[+p[1] - 1] + " " + (+p[2]) + ", " + p[0];
  }
  function checkedCtText(status) {
    if (status && status.last_checked_ct) return status.last_checked_ct;
    if (status && status.last_checked) {
      var d = new Date(status.last_checked);
      if (!isNaN(d.getTime())) {
        return d.toLocaleString("en-US", { timeZone: "America/Chicago", month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" }) + " CT";
      }
    }
    return "";
  }
  function dataStatusText(status, todayCt) {
    // Returns { text, noNew } or null when there is no status.
    if (!status || !status.xcel_latest_date) return null;
    var checked = checkedCtText(status);
    if (status.xcel_latest_date < todayCt) {
      return { text: "No new data today. Xcel last posted " + fmtIsoDate(status.xcel_latest_date) + "." +
                     (checked ? " Last checked " + checked + "." : " Last checked: not recorded yet."), noNew: true };
    }
    return checked ? { text: "Last checked " + checked, noNew: false } : null;
  }
  function renderDataStatus(status, now) {
    var box = el("data-status");
    if (!box) return;
    var r = dataStatusText(status, ctDateOf(now || new Date()));
    if (!r) { box.hidden = true; box.textContent = ""; return; }
    box.textContent = r.text;
    box.className = "data-status" + (r.noNew ? " no-new" : "");
    box.hidden = false;
  }
  function loadDataStatus() {
    // Network first, never from the HTTP cache (GitHub Pages sends max-age=600).
    return fetch("data/status.json?t=" + Date.now(), { cache: "no-store" }).then(function (r) {
      if (!r.ok) return null;
      return r.json();
    }).catch(function () { return null; });
  }
  function refreshDataStatus() {
    loadDataStatus().then(function (status) { renderDataStatus(status); });
  }

  // ---- feedback (mailto) -------------------------------------------------
  // The address is put together here so it is not written as one string in the HTML.
  function feedbackAddress() {
    return ["abu", "dzin", "ski"].join("") + "@" + ["mail", "grokbot", "com"].join(".");
  }
  function latestLiveRow() {
    if (!state.live.length) return null;
    return state.live.slice().sort(function (a, b) { return a.date < b.date ? -1 : 1; })[state.live.length - 1];
  }
  function setupFeedback() {
    var link = el("feedback-link");
    if (!link) return;
    var addr = feedbackAddress();
    var body = "What I was looking at:\n\nWhat's wrong or what I'd like to see:\n\n";
    var last = latestLiveRow();
    if (last) body += "Latest reading on the page: " + fmtDate(toT(last.date)) + "\n";
    link.setAttribute("href", "mailto:" + addr + "?subject=" + encodeURIComponent("Flowage tracker feedback") +
      "&body=" + encodeURIComponent(body));
    el("feedback-addr").textContent = addr;
    el("feedback-fallback").hidden = false;
  }

  function renderAll() {
    renderNow();
    renderTimeChart("elev", "elevation_ft", "lake level (feet above sea level) at the Turtle-Flambeau dam", "ft", "chart-elev");
    renderTimeChart("flow", "outflow_cfs", "dam outflow / discharge (cfs)", "cfs", "chart-flow");
    renderTimeChart("temp", "water_temp_f", "water temperature (degrees Fahrenheit) at the Turtle-Flambeau dam", "\u00b0F", "chart-temp");
    renderSeason();
    renderUsgs();
  }

  // ---- copy widget code ---------------------------------------------------
  // iPhone Safari only allows copying straight after a tap, so the script is downloaded ahead of time
  // and copied inside the click handler. If the download is not done yet, the click downloads it first.
  var widgetCode = null;
  function setupCopyWidget() {
    var btn = el("copy-widget"), status = el("copy-status");
    if (!btn) return;
    var url = btn.getAttribute("data-script");
    function getCode() {
      return fetch(url, { cache: "no-cache" }).then(function (r) {
        if (!r.ok) throw new Error("script " + r.status);
        return r.text();
      }).then(function (code) { widgetCode = code; return code; });
    }
    getCode().catch(function () { /* try again on click */ });
    function copied() { status.textContent = "Copied. Now paste it into a new script in Scriptable."; }
    function notCopied() { status.textContent = "Could not copy. Open the widget script link and copy the code from there."; }
    btn.addEventListener("click", function () {
      if (!navigator.clipboard || !navigator.clipboard.writeText) { notCopied(); return; }
      if (widgetCode !== null) {
        navigator.clipboard.writeText(widgetCode).then(copied, notCopied);
      } else {
        getCode().then(function (code) { return navigator.clipboard.writeText(code); }).then(copied, notCopied);
      }
    });
  }

  // ---- offline shell (service worker) -------------------------------------
  function registerServiceWorker() {
    if (!("serviceWorker" in navigator)) return;
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("sw.js", { updateViaCache: "none" }).catch(function () { /* offline shell is optional */ });
    });
    // When a new service worker takes over a page that an older one controlled, reload once so the new
    // app.js is used. Pages that had no controller yet (first visit) are not reloaded.
    var hadController = !!navigator.serviceWorker.controller, reloaded = false;
    navigator.serviceWorker.addEventListener("controllerchange", function () {
      if (!hadController || reloaded) return;
      reloaded = true;
      window.location.reload();
    });
  }

  setupCopyWidget();
  registerServiceWorker();
  refreshDataStatus();
  // Re-check when the page comes back to the foreground (iPhone home-screen app) and every 15 min.
  document.addEventListener("visibilitychange", function () { if (!document.hidden) refreshDataStatus(); });
  setInterval(refreshDataStatus, 15 * 60 * 1000);
  setupFeedback(); // works even before (or without) the data; the date line is added after the load
  // data/daily.csv = scraped readings + hand-copied Xcel readings merged into one daily series (built by scripts/build_site_data.py).
  // If it is missing, fall back to the scraped-only readings.csv.
  Promise.all([loadOptional("data/daily.csv"), load("data/history.csv"), load("data/readings.csv")]).then(function (res) {
    state.live = res[0].length ? res[0] : res[2]; state.hist = res[1];
    renderAll();
    setupFeedback();
    var t; window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(renderAll, 150); });
    document.body.setAttribute("data-ready", "1");
  }).catch(function (err) {
    el("stamp").textContent = "Could not load data: " + err.message;
    setupFeedback();
  });
})();
