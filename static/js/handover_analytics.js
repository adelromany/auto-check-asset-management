/* Handover analytics (D-92): every chart comes from /api/dashboard/handover/analytics. */
"use strict";
(function () {
  var portal = window.portal;
  var charts = window.charts;
  var PERIODS = ["7d", "30d", "90d", "12m", "all"];
  var CATCH_ALL = { "Other": true, "Not set": true, "Unknown": true };
  var REASON_COLORS = {
    "New hire": "var(--series-1)", "Replacement": "var(--series-2)", "General": "var(--series-3)",
    "Intern": "var(--series-4)", "Other": "var(--series-other)", "Not set": "var(--series-other)",
  };
  var CHART_NAMES = ["ha-monthly", "ha-reason", "ha-models", "ha-makers", "ha-category", "ha-departments",
    "ha-titles", "ha-companies", "ha-types", "ha-engineers", "ha-weekday", "ha-time", "ha-replacements"];
  var params = new URLSearchParams(window.location.search);
  var period = PERIODS.indexOf(params.get("period")) >= 0 ? params.get("period") : "12m";
  var company = params.get("company") || "all";
  var data = null;

  function chart(name) { return portal.$('[data-chart="' + name + '"]'); }

  function monthLabel(key) {
    var p = key.split("-");
    return new Date(Number(p[0]), Number(p[1]) - 1, 1).toLocaleDateString(undefined, { month: "short" });
  }
  function monthTitle(key) {
    var p = key.split("-");
    return new Date(Number(p[0]), Number(p[1]) - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });
  }

  function duration(hours) {
    if (hours === null || hours === undefined) return "—";
    if (hours < 1) return Math.max(1, Math.round(hours * 60)) + " min";
    if (hours < 48) return (Math.round(hours * 10) / 10) + " h";
    return (Math.round(hours / 24 * 10) / 10) + " days";
  }

  function percent(value) {
    return value === null || value === undefined ? "—" : (Math.round(value * 10) / 10) + "%";
  }

  function go(path, query) {
    var q = new URLSearchParams(query);
    window.location.href = path + "?" + q.toString();
  }

  function setKpi(name, value, note) {
    var node = portal.$('[data-hkpi="' + name + '"]');
    if (node) node.textContent = value;
    if (note !== undefined) {
      var hint = portal.$('[data-hkpi-note="' + name + '"]');
      if (hint) hint.textContent = note;
    }
  }

  function renderChips() {
    var host = portal.$("[data-ha-chips]");
    host.textContent = "";
    var list = [{ name: "all", label: "All companies" }].concat((data ? data.companies : []).map(function (item) {
      return { name: item.name, label: item.name };
    }));
    list.forEach(function (item) {
      var active = company.toLowerCase() === item.name.toLowerCase();
      var chip = portal.el("button", "chip" + (active ? " chip-active" : ""), item.label);
      chip.type = "button";
      chip.setAttribute("aria-pressed", active ? "true" : "false");
      chip.addEventListener("click", function () { company = item.name; remember(); load(); });
      host.appendChild(chip);
    });
  }

  function renderPeriods() {
    portal.$all("[data-ha-periods] [data-period]").forEach(function (button) {
      button.setAttribute("aria-pressed", button.getAttribute("data-period") === period ? "true" : "false");
    });
  }

  function remember() {
    var url = new URL(window.location.href);
    if (period === "12m") url.searchParams.delete("period"); else url.searchParams.set("period", period);
    if (company === "all") url.searchParams.delete("company"); else url.searchParams.set("company", company);
    window.history.replaceState(null, "", url.pathname + url.search);
  }

  function renderKpis() {
    var t = data.totals;
    setKpi("handovers", charts.fmt(t.handovers),
      t.ready_devices ? charts.fmt(t.ready_devices) + " ready, " + charts.fmt(t.not_complete) + " not complete" : charts.fmt(t.not_complete) + " not complete");
    setKpi("completed", charts.fmt(t.completed), t.handovers ? percent(t.completion_rate) + " of handovers" : "No handovers yet");
    setKpi("replacements", charts.fmt(t.replacements), t.handovers ? percent(t.replacements_share) + " of handovers" : "No handovers yet");
    setKpi("median", duration(t.median_hours_to_complete),
      t.timed_cases ? "Imported history excluded · " + charts.fmt(t.timed_cases) + " timed" : "Imported history excluded");
    setKpi("avg_per_month", t.avg_per_month === null ? "—" : charts.fmt(t.avg_per_month));
  }

  function mapped(items, names) {
    return items.map(function (item) { return { name: item.name, count: item.count }; });
  }

  function link(item, build) {
    if (!item || CATCH_ALL[item.name]) return;
    build(item);
  }

  function renderCharts() {
    var empty = data.totals.handovers === 0 ? "No handovers in this period" : null;
    var series = data.monthly.map(function (item) {
      return { name: item.name, values: item.counts, color: REASON_COLORS[item.name] || "var(--series-other)" };
    });
    charts.columns(chart("ha-monthly"), {
      labels: data.months, series: series, stacked: true, ariaLabel: "Completed handovers per month by reason",
      height: 300, tickLabel: monthLabel, title: monthTitle, emptyText: empty || "Nothing completed in this period",
    });
    charts.ring(chart("ha-reason"), data.by_reason, {
      centerLabel: "Handovers", ariaLabel: "Reason", colors: REASON_COLORS, emptyText: empty || "No handovers yet",
    });
    charts.bars(chart("ha-models"), data.by_model, {
      onSelect: function (item) { link(item, function (i) { go("/handovers", { q: i.name }); }); },
      emptyText: empty || "No devices yet",
    });
    charts.ring(chart("ha-makers"), data.by_maker, { centerLabel: "Devices", ariaLabel: "Makers", emptyText: empty || "No devices yet" });
    charts.ring(chart("ha-category"), data.by_category, { centerLabel: "Devices", ariaLabel: "Device category", emptyText: empty || "No devices yet" });
    charts.bars(chart("ha-departments"), data.by_department, { showShare: true, emptyText: empty || "No departments recorded" });
    charts.bars(chart("ha-titles"), data.by_job_title, { showShare: true, emptyText: empty || "No job titles recorded" });
    charts.ring(chart("ha-companies"), data.by_company, {
      centerLabel: "Handovers", ariaLabel: "Companies", emptyText: empty || "No handovers yet",
      onSelect: function (item) { link(item, function (i) { go("/handovers", { company: i.name }); }); },
    });
    charts.ring(chart("ha-types"), data.by_type, { centerLabel: "Handovers", ariaLabel: "Handover type", emptyText: empty || "No handovers yet" });
    charts.bars(chart("ha-engineers"), data.by_engineer, { emptyText: empty || "Nothing completed yet" });
    charts.columns(chart("ha-weekday"), {
      labels: data.by_weekday.map(function (d) { return d.name; }),
      series: [{ name: "Handovers", values: data.by_weekday.map(function (d) { return d.count; }), color: "var(--chart-single)" }],
      ariaLabel: "Handovers by weekday, " + data.weekday_order, height: 200, emptyText: empty || "No handovers yet",
    });
    portal.$("[data-ha-time-note]").textContent = data.totals.timed_cases
      ? "Start to finish, " + charts.fmt(data.totals.timed_cases) + " cases with real times"
      : "Start to finish, imported history excluded";
    charts.columns(chart("ha-time"), {
      labels: data.time_to_complete.map(function (b) { return b.label; }),
      series: [{ name: "Completed handovers", values: data.time_to_complete.map(function (b) { return b.count; }), color: "var(--chart-single)" }],
      ariaLabel: "Completed handovers by time to complete", height: 200,
      emptyText: "No timed handovers yet. Imported history has no start time.",
    });
    var r = data.replacements;
    portal.$("[data-ha-replacement-note]").textContent = r.with_serial
      ? r.with_maintenance + " of " + r.with_serial + " replaced devices had a maintenance case in the portal"
      : "Models that were replaced";
    charts.bars(chart("ha-replacements"), r.models, {
      emptyText: r.count ? "No replaced serial recorded for these replacements" : "No replacements in this period",
      onSelect: function (item) { link(item, function (i) { go("/handovers", { q: i.name }); }); },
    });
  }

  function showUnavailable(error) {
    data = null;
    ["handovers", "completed", "replacements", "median", "avg_per_month"].forEach(function (name) { setKpi(name, "—"); });
    var message = "Analytics are unavailable (" + error.message + "). Restart the portal so it runs the latest version.";
    CHART_NAMES.forEach(function (name) { var node = chart(name); if (node) charts.empty(node, message); });
    portal.toast("Analytics are unavailable.", "error");
  }

  function load() {
    renderPeriods();
    document.body.setAttribute("aria-busy", "true");
    var query = "?period=" + encodeURIComponent(period) + "&company=" + encodeURIComponent(company);
    return portal.request("/api/dashboard/handover/analytics" + query).then(function (result) {
      data = result;
      if (company !== "all" && !data.companies.some(function (c) { return c.name.toLowerCase() === company.toLowerCase(); })) {
        company = "all";
      }
      renderChips();
      renderKpis();
      renderCharts();
    }, showUnavailable).catch(function (error) { portal.toast(error.message, "error"); })
      .then(function () { document.body.removeAttribute("aria-busy"); });
  }

  portal.$all("[data-ha-periods] [data-period]").forEach(function (button) {
    button.addEventListener("click", function () { period = button.getAttribute("data-period"); remember(); load(); });
  });
  renderChips();
  load();
}());
