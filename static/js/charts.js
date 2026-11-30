/* HQ Portal charts: ring (donut), ranked bars and columns in plain SVG.
 *
 * No libraries (UIX-04). Colours come from CSS tokens (--series-1..6,
 * --series-other, --primary) so light and dark themes both work (UIX-02).
 * Every label is set with textContent (UIX-18). Every value shown in a
 * tooltip is also in a legend or label, so hover never gates data.
 */
"use strict";
(function () {
  var NS = "http://www.w3.org/2000/svg";
  var SLOTS = 6;
  var GREY_NAMES = { "Other": true, "Not set": true, "No vendor": true, "Unknown": true };

  function svgEl(tag, attrs) {
    var node = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, String(attrs[key])); });
    return node;
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  /** Colour for categorical slot i (0-based); grey for catch-all names. */
  function color(index, name) {
    if (name && GREY_NAMES[name]) return "var(--series-other)";
    return "var(--series-" + ((index % SLOTS) + 1) + ")";
  }

  function fmt(value) {
    if (value === null || value === undefined || isNaN(value)) return "—";
    return Number(value).toLocaleString();
  }

  /** "EGP 2,350" (whole pounds; prices are rounded to 50 or shown to the pound). */
  function money(value) {
    if (value === null || value === undefined || isNaN(value)) return "—";
    return "EGP " + Math.round(Number(value)).toLocaleString("en-US");
  }

  /** Short axis form of a money value: 1,200 -> "1.2k". */
  function moneyShort(value) {
    var n = Number(value) || 0;
    if (Math.abs(n) >= 1000) return (Math.round(n / 100) / 10).toLocaleString("en-US") + "k";
    return String(Math.round(n));
  }

  function pct(part, whole) {
    if (!whole) return "0%";
    var value = (part * 100) / whole;
    return (value < 1 && value > 0 ? "<1" : Math.round(value)) + "%";
  }

  // -- shared tooltip -------------------------------------------------------
  var tip = null;
  function tooltip() {
    if (tip) return tip;
    tip = el("div", "chart-tooltip");
    tip.setAttribute("role", "status");
    tip.hidden = true;
    document.body.appendChild(tip);
    return tip;
  }

  /** rows: [{value, label, color}] - value leads, label follows. */
  function showTip(event, title, rows) {
    var box = tooltip();
    box.textContent = "";
    if (title) box.appendChild(el("div", "chart-tooltip-title", title));
    rows.forEach(function (row) {
      var line = el("div", "chart-tooltip-row");
      var key = el("span", "chart-tooltip-key");
      key.style.background = row.color || "currentColor";
      line.appendChild(key);
      line.appendChild(el("strong", "chart-tooltip-value", row.value));
      line.appendChild(el("span", "chart-tooltip-label", row.label));
      box.appendChild(line);
    });
    box.hidden = false;
    var x, y;
    if (event && event.clientX !== undefined && event.type.indexOf("pointer") === 0) {
      x = event.clientX; y = event.clientY;
    } else {
      var rect = event.target.getBoundingClientRect();
      x = rect.left + rect.width / 2; y = rect.top;
    }
    var width = box.offsetWidth, height = box.offsetHeight;
    var left = Math.min(window.innerWidth - width - 8, Math.max(8, x + 14));
    var top = y - height - 12;
    if (top < 8) top = y + 16;
    box.style.left = left + "px";
    box.style.top = top + "px";
  }

  function hideTip() { if (tip) tip.hidden = true; }

  function bindTip(target, title, rows) {
    target.setAttribute("tabindex", "0");
    var show = function (event) { showTip(event, title, rows()); };
    target.addEventListener("pointermove", show);
    target.addEventListener("focus", show);
    target.addEventListener("pointerleave", hideTip);
    target.addEventListener("blur", hideTip);
  }

  function empty(host, message) {
    host.textContent = "";
    host.appendChild(el("div", "chart-empty", message || "No data yet"));
  }

  // -- ring (donut) ---------------------------------------------------------
  /**
   * ring(host, items, {centerLabel, onSelect, colors})
   * items: [{name, count}] already ranked; colours follow item order unless
   * opts.colors maps name -> colour (keeps entity colours stable).
   */
  function ring(host, items, opts) {
    opts = opts || {};
    var list = (items || []).filter(function (item) { return item.count > 0; });
    var total = list.reduce(function (sum, item) { return sum + item.count; }, 0);
    if (!total) return empty(host, opts.emptyText);
    host.textContent = "";
    host.classList.add("chart-ring-host");
    var wrap = el("div", "chart-ring");
    var size = 168, stroke = 20, radius = (size - stroke) / 2, circ = 2 * Math.PI * radius;
    var gap = list.length > 1 ? 2 : 0;
    var svg = svgEl("svg", {
      viewBox: "0 0 " + size + " " + size, class: "chart-ring-svg", role: "img",
      "aria-label": (opts.ariaLabel || "Share") + ": " + list.map(function (item) {
        return item.name + " " + item.count;
      }).join(", "),
    });
    svg.appendChild(svgEl("circle", {
      cx: size / 2, cy: size / 2, r: radius, class: "chart-ring-track", "stroke-width": stroke, fill: "none",
    }));
    var offset = 0;
    var arcs = [];
    list.forEach(function (item, index) {
      var share = item.count / total;
      var length = Math.max(0, share * circ - gap);
      var stroke_color = (opts.colors && opts.colors[item.name]) || color(index, item.name);
      var arc = svgEl("circle", {
        cx: size / 2, cy: size / 2, r: radius, fill: "none",
        stroke: stroke_color, "stroke-width": stroke,
        "stroke-dasharray": length + " " + (circ - length),
        "stroke-dashoffset": -offset,
        transform: "rotate(-90 " + size / 2 + " " + size / 2 + ")",
        class: "chart-ring-arc",
      });
      arc.setAttribute("aria-label", item.name + ": " + item.count);
      bindTip(arc, null, function () {
        return [{ value: fmt(item.count) + " · " + pct(item.count, total), label: item.name, color: stroke_color }];
      });
      if (opts.onSelect) arc.addEventListener("click", function () { opts.onSelect(item); });
      svg.appendChild(arc);
      arcs.push(arc);
      offset += share * circ;
    });
    var center = el("div", "chart-ring-center");
    center.appendChild(el("strong", "chart-ring-value", fmt(opts.centerValue !== undefined ? opts.centerValue : total)));
    center.appendChild(el("span", "chart-ring-caption", opts.centerLabel || "Total"));
    var figure = el("div", "chart-ring-figure");
    figure.appendChild(svg);
    figure.appendChild(center);
    wrap.appendChild(figure);

    var legend = el("ul", "chart-ring-legend");
    list.forEach(function (item, index) {
      var row = el("li", "chart-ring-legend-row");
      var swatch = el("span", "chart-swatch");
      swatch.style.background = (opts.colors && opts.colors[item.name]) || color(index, item.name);
      row.appendChild(swatch);
      var clickable = opts.onSelect || opts.legendAttrs;
      var name = clickable ? el("button", "chart-ring-name chart-link", item.name) : el("span", "chart-ring-name", item.name);
      if (clickable) name.type = "button";
      if (opts.onSelect) name.addEventListener("click", function () { opts.onSelect(item); });
      if (opts.legendAttrs) {
        var attrs = opts.legendAttrs(item) || {};
        Object.keys(attrs).forEach(function (key) { name.setAttribute(key, attrs[key]); });
      }
      row.appendChild(name);
      row.appendChild(el("span", "chart-ring-count mono", fmt(item.count)));
      row.appendChild(el("span", "chart-ring-pct mono", pct(item.count, total)));
      row.addEventListener("pointerenter", function () { wrap.setAttribute("data-focus", index); arcs[index].classList.add("is-active"); });
      row.addEventListener("pointerleave", function () { wrap.removeAttribute("data-focus"); arcs[index].classList.remove("is-active"); });
      legend.appendChild(row);
    });
    wrap.appendChild(legend);
    host.appendChild(wrap);
  }

  // -- ranked horizontal bars (meter list) ----------------------------------
  /**
   * bars(host, items, {color, href(item), onSelect(item), itemAttrs(item), unit,
   *                    showShare, valueText(item), keepZero})
   * itemAttrs makes each row a button carrying the returned attributes;
   * valueText replaces the number with a longer label; keepZero shows 0 rows.
   */
  function bars(host, items, opts) {
    opts = opts || {};
    var list = (items || []).filter(function (item) { return item.count > 0 || opts.keepZero; });
    if (!list.length) return empty(host, opts.emptyText);
    host.textContent = "";
    var max = Math.max.apply(null, list.map(function (item) { return item.count; }).concat([1]));
    var total = list.reduce(function (sum, item) { return sum + item.count; }, 0);
    var wrap = el("ul", "chart-bars");
    list.forEach(function (item, index) {
      var row = el("li", "chart-bar-row");
      var clickable = opts.href || opts.onSelect || opts.itemAttrs;
      var tag = opts.href ? "a" : clickable ? "button" : "div";
      var inner = el(tag, "chart-bar-inner" + (clickable ? " chart-bar-link" : "") + (opts.valueText ? " chart-bar-wide" : ""));
      if (opts.href) inner.href = opts.href(item);
      if (tag === "button") inner.type = "button";
      if (opts.onSelect) inner.addEventListener("click", function () { opts.onSelect(item); });
      if (opts.itemAttrs) {
        var attrs = opts.itemAttrs(item) || {};
        Object.keys(attrs).forEach(function (key) { inner.setAttribute(key, attrs[key]); });
      }
      inner.appendChild(el("span", "chart-bar-name", item.name));
      var track = el("span", "chart-bar-track");
      var fill = el("span", "chart-bar-fill");
      fill.style.width = Math.max(2, (item.count * 100) / max) + "%";
      fill.style.background = item.color || opts.color || (GREY_NAMES[item.name] ? "var(--series-other)" : "var(--chart-single)");
      track.appendChild(fill);
      inner.appendChild(track);
      var value = el("span", "chart-bar-value mono", opts.valueText ? opts.valueText(item) : fmt(item.count) + (opts.unit || ""));
      inner.appendChild(value);
      if (opts.showShare) inner.appendChild(el("span", "chart-bar-share mono", pct(item.count, total)));
      inner.title = item.name + ": " + (opts.valueText ? opts.valueText(item) : item.count);
      row.appendChild(inner);
      wrap.appendChild(row);
    });
    host.appendChild(wrap);
  }

  // -- columns (single, grouped or stacked) ---------------------------------
  /**
   * columns(host, {labels, series:[{name, values, color}], stacked, ariaLabel,
   *                tickLabel(label, i), title(label, i), height,
   *                hitAttrs(label, i), legendAttrs(series),
   *                format(value) for tooltips and legend, axisFormat(value) for the y axis})
   * hitAttrs / legendAttrs return attributes that make a column group or a
   * legend entry clickable (a button carrying those attributes).
   */
  function columns(host, spec) {
    var labels = spec.labels || [];
    var series = (spec.series || []).filter(function (s) { return s.values && s.values.length; });
    var stacked = spec.stacked !== false && series.length > 1;
    var totals = labels.map(function (_, i) {
      return series.reduce(function (sum, s) { return sum + (s.values[i] || 0); }, 0);
    });
    var max = stacked ? Math.max.apply(null, totals.concat([0])) : Math.max.apply(null, [0].concat.apply([], series.map(function (s) { return s.values; })));
    if (!labels.length || !max) return empty(host, spec.emptyText);

    function render() {
      host.textContent = "";
      var width = Math.max(280, host.clientWidth || 600);
      var height = spec.height || 220;
      var axisFormat = spec.axisFormat || fmt;
      var format = spec.format || fmt;
      var nice0 = niceMax(max);
      var widest = 1;
      for (var k = 0; k <= nice0.ticks; k += 1) widest = Math.max(widest, String(axisFormat((nice0.max * k) / nice0.ticks)).length);
      var left = Math.max(32, 14 + widest * 6), right = 8, top = 12, bottom = 26;
      var plotW = width - left - right, plotH = height - top - bottom;
      var nice = niceMax(max);
      var svg = svgEl("svg", {
        width: width, height: height, viewBox: "0 0 " + width + " " + height,
        class: "chart-columns-svg", role: "img", "aria-label": spec.ariaLabel || "Column chart",
      });
      var ticks = nice.ticks;
      for (var t = 0; t <= ticks; t += 1) {
        var v = (nice.max * t) / ticks;
        var y = top + plotH - (plotH * v) / nice.max;
        svg.appendChild(svgEl("line", { x1: left, y1: y, x2: width - right, y2: y, class: t === 0 ? "chart-baseline" : "chart-grid" }));
        var tick = svgEl("text", { x: left - 6, y: y + 3, class: "chart-axis", "text-anchor": "end" });
        tick.textContent = axisFormat(v);
        svg.appendChild(tick);
      }
      var band = plotW / labels.length;
      var groups = stacked || series.length === 1 ? 1 : series.length;
      var barW = Math.max(3, Math.min(24, (band * 0.66) / groups));
      var maxTicks = Math.max(1, Math.min(spec.maxTicks || Infinity, Math.floor(plotW / 56)));
      var every = Math.ceil(labels.length / maxTicks);

      labels.forEach(function (label, i) {
        var x0 = left + band * i + band / 2;
        var base = top + plotH;
        if (stacked || series.length === 1) {
          var acc = 0;
          var topIndex = -1;
          series.forEach(function (s, si) { if (s.values[i]) topIndex = si; });
          series.forEach(function (s, si) {
            var value = s.values[i] || 0;
            if (!value) return;
            var h = (value / nice.max) * plotH;
            var y = base - ((acc + value) / nice.max) * plotH;
            var gapPx = acc > 0 ? 2 : 0;
            svg.appendChild(columnPath(x0 - barW / 2, y, barW, Math.max(1, h - gapPx), si === topIndex, s.color || color(si, s.name)));
            acc += value;
          });
        } else {
          series.forEach(function (s, si) {
            var value = s.values[i] || 0;
            if (!value) return;
            var h = (value / nice.max) * plotH;
            var x = x0 - (barW * groups) / 2 + si * barW + (si ? 1 : 0);
            svg.appendChild(columnPath(x, base - h, barW - 1, h, true, s.color || color(si, s.name)));
          });
        }
        if (i % every === 0) {
          var text = svgEl("text", { x: x0, y: height - 8, class: "chart-axis", "text-anchor": "middle" });
          text.textContent = spec.tickLabel ? spec.tickLabel(label, i) : label;
          svg.appendChild(text);
        }
        var hit = svgEl("rect", { x: left + band * i, y: top, width: band, height: plotH, class: "chart-hit" });
        if (spec.hitAttrs) {
          var hitAttrs = spec.hitAttrs(label, i) || {};
          Object.keys(hitAttrs).forEach(function (key) { hit.setAttribute(key, hitAttrs[key]); });
          hit.classList.add("chart-hit-link");
        }
        hit.setAttribute("aria-label", (spec.title ? spec.title(label, i) : label) + ": " + series.map(function (s) {
          return s.name + " " + format(s.values[i] || 0);
        }).join(", "));
        bindTip(hit, spec.title ? spec.title(label, i) : label, function () {
          var rows = series.map(function (s, si) {
            return { value: format(s.values[i] || 0), label: s.name, color: s.color || color(si, s.name) };
          });
          if (stacked) rows.push({ value: format(totals[i]), label: "Total", color: "transparent" });
          return rows;
        });
        hit.addEventListener("pointerenter", function () { hit.classList.add("is-active"); });
        hit.addEventListener("pointerleave", function () { hit.classList.remove("is-active"); });
        svg.insertBefore(hit, svg.firstChild);
      });
      host.appendChild(svg);
      if (series.length > 1 || spec.legend) {
        var legend = el("div", "chart-legend");
        series.forEach(function (s, si) {
          var legendAttrs = spec.legendAttrs ? spec.legendAttrs(s) : null;
          var item = el(legendAttrs ? "button" : "span", "chart-legend-item" + (legendAttrs ? " chart-link" : ""));
          if (legendAttrs) {
            item.type = "button";
            Object.keys(legendAttrs).forEach(function (key) { item.setAttribute(key, legendAttrs[key]); });
          }
          var swatch = el("span", "chart-swatch");
          swatch.style.background = s.color || color(si, s.name);
          item.appendChild(swatch);
          item.appendChild(document.createTextNode(s.name + " " + format(s.values.reduce(function (a, b) { return a + b; }, 0))));
          legend.appendChild(item);
        });
        host.appendChild(legend);
      }
    }

    render();
    if (!host.__chartResize && window.ResizeObserver) {
      var lastWidth = host.clientWidth;
      host.__chartResize = new ResizeObserver(function () {
        if (Math.abs(host.clientWidth - lastWidth) > 8) { lastWidth = host.clientWidth; host.__chartRender(); }
      });
      host.__chartResize.observe(host);
    }
    host.__chartRender = render;
  }

  /** Column with a 4px rounded data-end and a square baseline. */
  function columnPath(x, y, w, h, roundTop, fill) {
    var r = roundTop ? Math.min(4, w / 2, h) : 0;
    var d = "M" + x + "," + (y + h) +
      " V" + (y + r) +
      (r ? " Q" + x + "," + y + " " + (x + r) + "," + y : "") +
      " H" + (x + w - r) +
      (r ? " Q" + (x + w) + "," + y + " " + (x + w) + "," + (y + r) : "") +
      " V" + (y + h) + " Z";
    return svgEl("path", { d: d, fill: fill, class: "chart-column" });
  }

  function niceMax(max) {
    if (max <= 4) return { max: Math.max(1, max), ticks: Math.max(1, max) };
    var raw = max / 4;
    var magnitude = Math.pow(10, Math.floor(Math.log10(raw)));
    var step = [1, 2, 2.5, 5, 10].map(function (m) { return m * magnitude; }).find(function (s) { return s >= raw; });
    return { max: step * Math.ceil(max / step), ticks: Math.ceil(max / step) };
  }

  // -- sparkline ------------------------------------------------------------
  function sparkline(host, values) {
    if (!host) return;
    host.textContent = "";
    var list = Array.isArray(values) ? values : [];
    var max = Math.max.apply(null, list.concat([0]));
    var width = 120, height = 28;
    var step = list.length > 1 ? width / (list.length - 1) : width;
    var svg = svgEl("svg", { viewBox: "0 0 " + width + " " + height, class: "spark-svg", "aria-hidden": "true", preserveAspectRatio: "none" });
    if (!max) {
      svg.appendChild(svgEl("line", { x1: 0, y1: height - 3, x2: width, y2: height - 3, class: "chart-spark-line" }));
    } else {
      var pts = list.map(function (value, index) {
        return [index * step, height - 3 - (value / max) * (height - 8)];
      });
      var line = pts.map(function (p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" ");
      svg.appendChild(svgEl("polygon", { points: "0," + height + " " + line + " " + width + "," + height, class: "chart-spark-area" }));
      svg.appendChild(svgEl("polyline", { points: line, class: "chart-spark-line" }));
    }
    host.appendChild(svg);
  }

  window.charts = {
    ring: ring, bars: bars, columns: columns, sparkline: sparkline,
    color: color, fmt: fmt, money: money, moneyShort: moneyShort, pct: pct, empty: empty,
  };
})();
