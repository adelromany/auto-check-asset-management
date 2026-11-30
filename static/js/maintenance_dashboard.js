/* Maintenance dashboard: KPI tiles and charts from two JSON reads. */
"use strict";
(function () {
  var portal = window.portal;
  var charts = window.charts;
  if (!portal || !charts) return;
  var root = portal.$("[data-maint-dashboard]");
  if (!root) return;
  var lateDays = Number(root.getAttribute("data-late-days") || 14);
  var state = { scope: "all", cases: [], analytics: null };

  function host(name) { return portal.$('[data-chart="' + name + '"]'); }
  function setKpi(name, value) {
    var node = portal.$('[data-kpi-value="' + name + '"]');
    if (node) node.textContent = String(value);
  }

  function monthLabel(key) {
    var parts = key.split("-");
    return new Date(Number(parts[0]), Number(parts[1]) - 1, 1).toLocaleDateString(undefined, { month: "short" });
  }
  function monthTitle(key) {
    var parts = key.split("-");
    return new Date(Number(parts[0]), Number(parts[1]) - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });
  }

  function faultOf(item) { return item.fault || item.reason || ""; }

  // Groups case-insensitively after trimming and collapsing spaces; the first
  // spelling seen is the label.
  function countBy(items, key, limit) {
    var counts = {};
    var labels = {};
    items.forEach(function (item) {
      var raw = (typeof key === "function" ? key(item) : item[key]) || "";
      var name = String(raw).replace(/\s+/g, " ").trim() || "Not set";
      var id = name.toLowerCase();
      if (!labels[id]) labels[id] = name;
      counts[id] = (counts[id] || 0) + 1;
    });
    var ranked = Object.keys(counts).map(function (id) { return { name: labels[id], count: counts[id] }; })
      .sort(function (a, b) { return b.count - a.count || a.name.localeCompare(b.name); });
    if (limit && ranked.length > limit) {
      var rest = ranked.slice(limit).reduce(function (sum, item) { return sum + item.count; }, 0);
      ranked = ranked.slice(0, limit).concat([{ name: "Other", count: rest }]);
    }
    return ranked;
  }

  // Vendor colours follow the vendor (sorted by id), never its rank.
  function vendorColors(vendors) {
    var map = {};
    vendors.slice().sort(function (a, b) { return a.id - b.id; }).forEach(function (vendor, index) {
      map[vendor.name] = charts.color(index, vendor.name);
    });
    return map;
  }

  function renderOpen() {
    var open = state.cases.filter(function (item) {
      return state.scope === "all" ? item.state !== "returned" : item.state === state.scope;
    });
    var link = function (param) {
      return function (item) {
        if (item.name === "Other" || item.name === "Not set") return;
        window.location.href = "/maintenance?" + param + "=" + encodeURIComponent(item.name) + "#devices";
      };
    };
    charts.ring(host("open-models"), countBy(open, "model", 5), {
      centerLabel: "Devices", ariaLabel: "Open devices by model", emptyText: "No open devices", onSelect: link("model"),
    });
    charts.bars(host("open-faults"), countBy(open, faultOf, 7), { emptyText: "No open devices", showShare: true });
    charts.ring(host("open-companies"), countBy(open, "company", 5), {
      centerLabel: "Devices", ariaLabel: "Open devices by company", emptyText: "No open devices", onSelect: link("company"),
    });
  }

  function renderVendorsAndKpis() {
    var analytics = state.analytics;
    var atVendor = state.cases.filter(function (item) { return item.state === "at_vendor"; });
    setKpi("late", atVendor.filter(function (item) { return (item.days || 0) > lateDays; }).length);
    var since = new Date(); since.setDate(since.getDate() - 30);
    var returned30 = state.cases.filter(function (item) {
      return item.returned_date && new Date(item.returned_date) >= since;
    }).length;
    setKpi("returned30", returned30);
    var spend = state.cases.filter(function (item) {
      return item.returned_date && new Date(item.returned_date) >= since && item.cost_after_tax !== null && item.cost_after_tax !== undefined;
    });
    setKpi("spend30", spend.length ? charts.money(spend.reduce(function (sum, item) { return sum + item.cost_after_tax; }, 0)) : "—");
    portal.$all("[data-mock-badge]").forEach(function (badge) {
      badge.hidden = !spend.some(function (item) { return item.cost_is_mock; });
    });
    var colors = analytics ? vendorColors(analytics.per_vendor.filter(function (v) { return v.id !== null; })) : {};
    charts.ring(host("maint-vendors"), countBy(atVendor, function (item) { return item.vendor || "No vendor"; }), {
      centerLabel: "At vendors", ariaLabel: "Devices at each vendor", emptyText: "Nothing at a vendor", colors: colors,
      onSelect: function (item) {
        if (!analytics) return;
        var vendor = analytics.per_vendor.find(function (v) { return v.name === item.name; });
        if (vendor && vendor.id) window.location.href = "/maintenance/vendors?vendor=" + vendor.id;
      },
    });
    if (!analytics) return;
    var sent = analytics.months.map(function (_, i) {
      return analytics.monthly.reduce(function (sum, series) { return sum + series.counts[i]; }, 0);
    });
    charts.columns(host("maint-monthly"), {
      labels: analytics.months,
      series: [
        { name: "Sent", values: sent, color: "var(--series-other)" },
        { name: "Returned", values: analytics.returned_monthly, color: "var(--chart-single)" },
      ],
      stacked: false,
      ariaLabel: "Devices sent to and returned from vendors per month",
      tickLabel: monthLabel, title: monthTitle, emptyText: "No vendor visits yet",
    });
    charts.sparkline(portal.$('[data-spark="returned"]'), analytics.returned_monthly);
  }

  function load() {
    // Each read draws its own charts, so one failing endpoint never blanks the page.
    var cases = portal.request("/api/maintenance/cases").then(function (items) {
      state.cases = items || [];
      setKpi("with_it", state.cases.filter(function (item) { return item.state === "with_it"; }).length);
      setKpi("at_vendor", state.cases.filter(function (item) { return item.state === "at_vendor"; }).length);
      renderOpen();
    });
    var analytics = portal.request("/api/maintenance/vendors/analytics").then(function (result) {
      state.analytics = result;
    }).catch(function (error) {
      state.analytics = null;
      charts.empty(host("maint-monthly"), "Monthly figures are unavailable: " + error.message + ". Restart the portal so it runs the latest version.");
    });
    return Promise.all([cases, analytics]).then(renderVendorsAndKpis)
      .catch(function (error) { portal.toast(error.message, "error"); });
  }

  portal.$all("[data-open-scope]").forEach(function (button) {
    button.addEventListener("click", function () {
      state.scope = button.getAttribute("data-open-scope");
      portal.$all("[data-open-scope]").forEach(function (other) {
        other.setAttribute("aria-pressed", other === button ? "true" : "false");
      });
      renderOpen();
    });
  });
  document.addEventListener("portal:refreshed", function () { portal.applyBarWidths && portal.applyBarWidths(); });
  load();
})();
