"use strict";
(function () {
  var portal = window.portal;
  var charts = window.charts;
  var grid = portal.$("[data-vendor-grid]");
  var analytics = portal.$("[data-vendor-analytics]");
  var showInactive = portal.$("[data-show-inactive]");
  var monthsSelect = portal.$("[data-vendor-months]");
  var vendors = [];
  var data = null;
  var initial = new URLSearchParams(window.location.search).get("vendor");
  var selected = initial ? Number(initial) : null;

  function text(value) {
    return value === null || value === undefined || value === "" ? "—" : String(value);
  }

  function days(value) {
    return value === null || value === undefined ? "—" : (Math.round(value * 10) / 10) + " d";
  }

  // Vendor colours follow the vendor id, never its rank or the filter.
  function vendorColor(id, name) {
    var ordered = vendors.map(function (v) { return v.id; }).sort(function (a, b) { return a - b; });
    var index = ordered.indexOf(id);
    return index < 0 ? "var(--series-other)" : charts.color(index, name);
  }

  function monthLabel(key) {
    var parts = key.split("-");
    return new Date(Number(parts[0]), Number(parts[1]) - 1, 1).toLocaleDateString(undefined, { month: "short" });
  }
  function monthTitle(key) {
    var parts = key.split("-");
    return new Date(Number(parts[0]), Number(parts[1]) - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });
  }

  function renderChips() {
    var host = portal.$("[data-vendor-chips]");
    host.textContent = "";
    var list = [{ id: null, name: "All vendors" }].concat(vendors.filter(function (v) { return v.is_active || v.total_sent; }));
    list.forEach(function (vendor) {
      var chip = portal.el("button", "chip" + (selected === vendor.id ? " chip-active" : ""), vendor.name);
      chip.type = "button";
      chip.setAttribute("aria-pressed", selected === vendor.id ? "true" : "false");
      chip.addEventListener("click", function () { select(vendor.id); });
      host.appendChild(chip);
    });
  }

  function select(id) {
    selected = id;
    var url = new URL(window.location.href);
    if (id === null) url.searchParams.delete("vendor"); else url.searchParams.set("vendor", id);
    window.history.replaceState(null, "", url.pathname + url.search + url.hash);
    renderChips();
    loadAnalytics();
  }

  function setKpi(name, value, note) {
    var node = portal.$('[data-vkpi="' + name + '"]');
    if (node) node.textContent = value;
    if (note !== undefined) {
      var hint = portal.$('[data-vkpi-note="' + name + '"]');
      if (hint) hint.textContent = note;
    }
  }

  function renderKpis() {
    var t = data.totals;
    setKpi("sent", charts.fmt(t.sent));
    setKpi("returned", charts.fmt(t.returned), t.sent ? charts.pct(t.returned, t.sent) + " of sent" : "Back from the vendor");
    setKpi("at_vendor_now", charts.fmt(t.at_vendor_now));
    setKpi("overdue_now", charts.fmt(t.overdue_now));
    var c = data.costs || {};
    setKpi("spend", c.priced_devices ? charts.fmt(Math.round(c.total_after_tax)) : "—",
      c.priced_devices ? "EGP · avg per device " + charts.fmt(Math.round(c.avg_after_tax_per_device)) : "No prices yet");
    portal.$all("[data-mock-badge]").forEach(function (badge) { badge.hidden = !c.has_mock; });
    setKpi("median_days", days(t.median_days), t.median_days == null ? "No returns yet" :
      "Average " + days(t.avg_days) + " · 9 in 10 within " + days(t.p90_days));
  }

  function renderCharts() {
    var scopeName = selected === null ? "All vendors, stacked by vendor" :
      ((vendors.find(function (v) { return v.id === selected; }) || {}).name || "Vendor");
    portal.$("[data-vendor-scope-note]").textContent = scopeName;
    var series = data.monthly.map(function (item) {
      return { name: item.vendor, values: item.counts, color: selected === null ? vendorColor(item.vendor_id, item.vendor) : "var(--chart-single)" };
    });
    charts.columns(portal.$('[data-chart="vendor-monthly"]'), {
      labels: data.months, series: series, stacked: true,
      ariaLabel: "Devices sent per month", height: 330, tickLabel: monthLabel, title: monthTitle,
      emptyText: "Nothing sent in this period",
    });
    charts.ring(portal.$('[data-chart="vendor-models"]'), data.models, {
      centerLabel: "Devices", ariaLabel: "Models sent", emptyText: "Nothing sent yet",
    });
    charts.bars(portal.$('[data-chart="vendor-faults"]'), data.faults, { showShare: true, emptyText: "Nothing sent yet" });
    var costs = data.costs || {};
    charts.columns(portal.$('[data-chart="vendor-spend"]'), {
      labels: data.months,
      series: [{ name: "Spend (after tax)", values: costs.monthly_after_tax || [], color: "var(--chart-single)" }],
      ariaLabel: "Spend per month, after tax", height: 220, tickLabel: monthLabel, title: monthTitle,
      format: charts.money, axisFormat: charts.moneyShort, emptyText: "No prices recorded in this period",
    });
    charts.bars(portal.$('[data-chart="vendor-price"]'), (costs.by_fault || []).map(function (item) {
      return { name: item.name, count: item.avg, total: item.total };
    }).sort(function (a, b) { return b.count - a.count; }), {
      valueText: function (item) { return charts.money(item.count); }, emptyText: "No prices recorded in this period",
    });
    charts.columns(portal.$('[data-chart="vendor-turnaround"]'), {
      labels: data.turnaround.map(function (b) { return b.label; }),
      series: [{ name: "Returned devices", values: data.turnaround.map(function (b) { return b.count; }), color: "var(--chart-single)" }],
      ariaLabel: "Returned devices by days at the vendor", height: 200,
      emptyText: "No devices returned yet",
    });
  }

  function renderComparison() {
    analytics.textContent = "";
    var rows = data.per_vendor;
    if (!rows.length) {
      analytics.appendChild(portal.el("p", "vendor-no-activity", "No devices have been sent to a vendor yet."));
      return;
    }
    var maxSent = Math.max.apply(null, rows.map(function (item) { return item.sent; }).concat([1]));
    var wrap = portal.el("div", "vendor-analysis-table-wrap");
    var table = portal.el("table", "table vendor-analysis-table");
    var head = portal.el("thead");
    var header = portal.el("tr");
    ["Vendor", "Sent", "Returned", "At vendor", "Overdue", "Median", "9 in 10 within", "Spend", "Top fault", "Top model"].forEach(function (label) {
      header.appendChild(portal.el("th", "table-head", label));
    });
    head.appendChild(header);
    table.appendChild(head);
    var body = portal.el("tbody");
    rows.forEach(function (item) {
      var row = portal.el("tr", "table-row");
      if (item.id !== null && item.id === selected) row.setAttribute("data-selected", "true");
      var nameCell = portal.el("td", "table-cell");
      var swatch = portal.el("span", "chart-swatch");
      swatch.style.background = vendorColor(item.id, item.name);
      nameCell.appendChild(swatch);
      if (item.id !== null) {
        var pick = portal.el("button", "row-link vendor-analysis-link", item.name);
        pick.type = "button";
        pick.addEventListener("click", function () { select(item.id === selected ? null : item.id); });
        nameCell.appendChild(pick);
      } else {
        nameCell.appendChild(portal.el("span", "", item.name));
      }
      row.appendChild(nameCell);
      var sentCell = portal.el("td", "table-cell");
      var line = portal.el("div", "vendor-volume-line");
      var track = portal.el("span", "vendor-volume-track");
      var fill = portal.el("span", "vendor-volume-fill");
      fill.style.width = Math.round(item.sent * 100 / maxSent) + "%";
      track.appendChild(fill);
      line.appendChild(track);
      line.appendChild(portal.el("strong", "mono", String(item.sent)));
      sentCell.appendChild(line);
      row.appendChild(sentCell);
      row.appendChild(portal.el("td", "table-cell mono", String(item.returned)));
      row.appendChild(portal.el("td", "table-cell mono", String(item.at_vendor_now)));
      row.appendChild(portal.el("td", "table-cell mono" + (item.overdue_now ? " text-destructive font-semibold" : ""), String(item.overdue_now)));
      row.appendChild(portal.el("td", "table-cell mono", days(item.median_days)));
      row.appendChild(portal.el("td", "table-cell mono", days(item.p90_days)));
      var spend = portal.el("td", "table-cell mono");
      if (item.spend_after_tax) {
        spend.appendChild(portal.el("strong", "", charts.money(item.spend_after_tax)));
        spend.appendChild(portal.el("div", "muted", "avg " + charts.money(item.avg_after_tax)));
      } else {
        spend.textContent = "—";
      }
      row.appendChild(spend);
      row.appendChild(portal.el("td", "table-cell", text(item.top_fault)));
      row.appendChild(portal.el("td", "table-cell", text(item.top_model)));
      body.appendChild(row);
    });
    table.appendChild(body);
    wrap.appendChild(table);
    analytics.appendChild(wrap);
  }

  function loadAnalytics() {
    var query = "?months=" + encodeURIComponent(monthsSelect.value) + (selected === null ? "" : "&vendor_id=" + selected);
    document.body.setAttribute("aria-busy", "true");
    return portal.request("/api/maintenance/vendors/analytics" + query).then(function (result) {
      data = result;
      renderKpis();
      renderCharts();
      renderComparison();
    }, showUnavailable).catch(function (error) { portal.toast(error.message, "error"); })
      .then(function () { document.body.removeAttribute("aria-busy"); });
  }

  // KPIs stay as a dash; every chart host says why it is empty (one toast at most).
  function showUnavailable(error) {
    data = null;
    ["sent", "returned", "at_vendor_now", "overdue_now", "spend", "median_days"].forEach(function (name) { setKpi(name, "—"); });
    var message = "Vendor figures are unavailable (" + error.message + "). Restart the portal so it runs the latest version.";
    ["vendor-monthly", "vendor-models", "vendor-faults", "vendor-spend", "vendor-price", "vendor-turnaround"].forEach(function (name) {
      var node = portal.$('[data-chart="' + name + '"]');
      if (node) charts.empty(node, message);
    });
    charts.empty(analytics, message);
    portal.toast("Vendor figures are unavailable.", "error");
  }

  function load() {
    var path = "/api/maintenance/vendors" + (showInactive.checked ? "?include_inactive=true" : "");
    return portal.request("/api/maintenance/vendors?include_inactive=true").then(function (all) {
      vendors = all || [];
      if (selected !== null && !vendors.some(function (v) { return v.id === selected; })) selected = null;
      renderChips();
      loadAnalytics();
      return portal.request(path);
    }).then(function (items) {
      grid.textContent = "";
      if (!items || !items.length) {
        var state = portal.el("div", "vendor-empty");
        state.appendChild(portal.el("p", "muted", "No vendor contacts yet."));
        grid.appendChild(state);
        return;
      }
      items.forEach(renderVendor);
    }).catch(function (error) { portal.toast(error.message, "error"); });
  }

  function renderVendor(item) {
    var card = portal.el("article", "card vendor-card");
    card.id = "vendor-" + item.id;
    var head = portal.el("div", "card-header row-between");
    head.appendChild(portal.el("h3", "card-title", item.name));
    if (!item.is_active) head.appendChild(portal.el("span", "badge", "Inactive"));
    card.appendChild(head);
    var body = portal.el("div", "card-content stack-sm");
    var contact = portal.el("div", "vendor-contact");
    if (item.contact_name) contact.appendChild(portal.el("strong", "", item.contact_name));
    if (item.phone) {
      var phone = portal.el("a", "", item.phone);
      phone.href = "tel:" + item.phone;
      contact.appendChild(phone);
    }
    if (item.email) {
      var email = portal.el("a", "", item.email);
      email.href = "mailto:" + item.email;
      contact.appendChild(email);
    }
    if (!contact.childNodes.length) contact.appendChild(portal.el("span", "muted", "No contact details"));
    body.appendChild(contact);
    if (item.notes) body.appendChild(portal.el("p", "muted vendor-notes", item.notes));
    var actions = portal.el("div", "row-actions");
    var edit = portal.el("button", "btn btn-outline btn-sm", "Edit");
    edit.type = "button";
    edit.addEventListener("click", function () { openForm(item); });
    actions.appendChild(edit);
    var toggle = portal.el("button", "btn btn-outline btn-sm", item.is_active ? "Deactivate" : "Activate");
    toggle.type = "button";
    toggle.addEventListener("click", function () {
      portal.apiJson("/api/maintenance/vendors/" + item.id, { method: "PATCH", body: JSON.stringify({ is_active: !item.is_active }) })
        .then(load).catch(function (error) { portal.toast(error.message, "error"); });
    });
    actions.appendChild(toggle);
    if (item.can_delete) {
      var remove = portal.el("button", "btn btn-ghost btn-sm", "Delete");
      remove.type = "button";
      remove.addEventListener("click", function () {
        portal.apiJson("/api/maintenance/vendors/" + item.id, { method: "DELETE" })
          .then(load).catch(function (error) { portal.toast(error.message, "error"); });
      });
      actions.appendChild(remove);
    }
    body.appendChild(actions);
    card.appendChild(body);
    grid.appendChild(card);
  }

  function openForm(item) {
    var drawer = portal.drawerForm(item ? "Edit vendor" : "Add vendor", {});
    var form = drawer.__form;
    var fields = [
      ["Name", "name", 120], ["Contact", "contact_name", 120],
      ["Phone", "phone", 40], ["Email", "email", 200], ["Notes", "notes", 500]
    ];
    var inputs = {};
    fields.forEach(function (field) {
      var control = portal.textInput(field[1], "", { value: item ? (item[field[1]] || "") : "", maxlength: field[2], required: field[1] === "name" });
      inputs[field[1]] = control;
      form.appendChild(portal.field(field[0], control));
    });
    var error = portal.el("p", "field-error", "");
    error.setAttribute("aria-live", "polite");
    form.appendChild(error);
    var actions = portal.formActions("Save");
    form.appendChild(actions);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      error.textContent = "";
      portal.setBusy(actions, true);
      var payload = {};
      Object.keys(inputs).forEach(function (key) { payload[key] = inputs[key].value.trim() || null; });
      var path = "/api/maintenance/vendors" + (item ? "/" + item.id : "");
      portal.apiJson(path, { method: item ? "PATCH" : "POST", body: JSON.stringify(payload) })
        .then(function () { portal.closeDrawer(); return load(); })
        .catch(function (err) { error.textContent = err.message; portal.setBusy(actions, false); });
    });
  }

  portal.$("[data-add-vendor]").addEventListener("click", function () { openForm(null); });
  showInactive.addEventListener("change", load);
  monthsSelect.addEventListener("change", loadAnalytics);
  load();
}());
