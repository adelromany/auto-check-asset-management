/* Handover dashboard chart adapters over the shared charts.js helpers. */
"use strict";
(function () {
  var charts = window.charts;
  if (!charts) return;

  function shortDay(day) {
    var parts = String(day || "").split("-");
    if (parts.length !== 3) return String(day || "");
    var date = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
    return date.toLocaleDateString(undefined, { day: "numeric", month: "short" });
  }

  function numericDay(day) {
    var parts = String(day || "").split("-");
    if (parts.length !== 3) return String(day || "");
    return new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]))
      .toLocaleDateString(undefined, { day: "numeric", month: "numeric" });
  }

  function perDay(host, points) {
    if (!host) return;
    var list = Array.isArray(points) ? points : [];
    charts.columns(host, {
      labels: list.map(function (point) { return point.day; }),
      series: [
        { name: "Started", values: list.map(function (p) { return p.started || 0; }), color: "var(--series-other)" },
        { name: "Completed", values: list.map(function (p) { return p.completed || 0; }), color: "var(--chart-single)" },
      ],
      stacked: false,
      legend: true,
      ariaLabel: "Handovers started and completed per day",
      maxTicks: 6,
      tickLabel: function (day) { return numericDay(day); },
      title: function (day) { return shortDay(day); },
      emptyText: "No handovers in this period",
    });
  }

  window.dashboardCharts = { perDay: perDay, sparkline: charts.sparkline };
})();
