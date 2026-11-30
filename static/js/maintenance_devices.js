/* Maintenance devices: add, filter, and batch send/receive. */
"use strict";
(function () {
  var portal = window.portal;
  if (!portal) return;

  var state = { items: [], tab: "with_it", selected: { with_it: {}, at_vendor: {}, history: {} }, history: null, historyRange: null, reasons: [], vendors: [], lookup: null };
  var addForm = portal.$("[data-maint-add-form]");
  var filterForm = portal.$("[data-device-filters]");

  function node(tag, cls, text) { return portal.el(tag, cls, text); }
  function all(selector, root) { return portal.$all(selector, root); }
  function selectedIds(tab) { return Object.keys(state.selected[tab] || {}); }

  function clearLookup() {
    state.lookup = null;
    var box = portal.$("[data-device-lookup]");
    box.textContent = "";
    box.removeAttribute("data-state");
  }

  function renderLookup(device) {
    var box = portal.$("[data-device-lookup]");
    box.textContent = "";
    box.setAttribute("data-state", "ok");
    var card = node("div", "maint-lookup-card");
    var head = node("div", "maint-lookup-head");
    head.appendChild(node("strong", "", device.model || "Unknown model"));
    if (device.company) head.appendChild(node("span", "badge badge-accent", device.company));
    card.appendChild(head);
    var status = node("span", "badge badge-outline", device.status || "No status");
    status.setAttribute("data-device-status", "");
    card.appendChild(status);
    card.appendChild(node("span", "maint-lookup-user", device.assigned_to || "No user"));
    box.appendChild(card);
  }

  function lookupSerial() {
    var serial = addForm.elements.serial.value.trim();
    clearLookup();
    if (serial.length < 3) return;
    portal.request("/api/maintenance/device-lookup?serial=" + encodeURIComponent(serial))
      .then(function (device) { state.lookup = device; renderLookup(device); })
      .catch(function () {
        var box = portal.$("[data-device-lookup]");
        box.textContent = "Not found";
        box.setAttribute("data-state", "miss");
      });
  }

  var lookupTimer = null;
  addForm.elements.serial.addEventListener("input", function () {
    window.clearTimeout(lookupTimer);
    clearLookup();
    lookupTimer = window.setTimeout(lookupSerial, 400);
  });
  addForm.elements.serial.addEventListener("keydown", function (event) {
    if (event.key === "Enter") {
      event.preventDefault();
      addForm.elements.reason_id.focus();
    }
  });

  function populateReasons() {
    return portal.request("/api/maintenance/reasons").then(function (items) {
      state.reasons = items || [];
      var select = addForm.elements.reason_id;
      select.textContent = "";
      var blank = node("option", "", "Select fault");
      blank.value = "";
      select.appendChild(blank);
      state.reasons.forEach(function (item) {
        var option = node("option", "", item.name);
        option.value = item.id;
        select.appendChild(option);
      });
    });
  }

  function populateVendors() {
    return portal.request("/api/maintenance/vendors").then(function (items) {
      state.vendors = items || [];
    });
  }

  function openVendorDrawer(onSaved, note) {
    var drawer = portal.drawerForm("Add vendor", {});
    var form = drawer.__form;
    if (note) form.appendChild(node("p", "muted", note));
    var inputs = {};
    [["Name", "name", 120], ["Contact", "contact_name", 120], ["Phone", "phone", 40], ["Email", "email", 200], ["Notes", "notes", 500]].forEach(function (row) {
      var input = portal.textInput(row[1], "", { maxlength: row[2], required: row[1] === "name" });
      inputs[row[1]] = input;
      form.appendChild(portal.field(row[0], input));
    });
    var error = node("p", "text-sm text-destructive", "");
    error.setAttribute("aria-live", "polite");
    form.appendChild(error);
    var actions = portal.formActions("Save"); form.appendChild(actions);
    form.addEventListener("submit", function (event) {
      event.preventDefault(); portal.setBusy(actions, true); error.textContent = "";
      var payload = {};
      Object.keys(inputs).forEach(function (key) { payload[key] = inputs[key].value.trim() || null; });
      portal.apiJson("/api/maintenance/vendors", { method: "POST", body: JSON.stringify(payload) })
        .then(function (created) {
          portal.closeDrawer();
          return populateVendors(created.id).then(function () { if (onSaved) onSaved(created); });
        })
        .catch(function (failure) { error.textContent = failure.message; portal.setBusy(actions, false); });
    });
  }

  function reasonIsOther() {
    var selected = state.reasons.find(function (item) { return String(item.id) === String(addForm.elements.reason_id.value); });
    return selected && selected.name.toLowerCase() === "other";
  }

  addForm.elements.reason_id.addEventListener("change", function () {
    var details = portal.$("[data-details-field]");
    details.classList.toggle("hidden", !reasonIsOther());
    addForm.elements.reason_text.required = reasonIsOther();
  });

  addForm.addEventListener("submit", function (event) {
    event.preventDefault();
    var serial = addForm.elements.serial.value.trim();
    var reasonId = addForm.elements.reason_id.value;
    var details = addForm.elements.reason_text.value.trim();
    if (!serial) return;
    if (!reasonId) { portal.toast("Select a fault.", "error"); return; }
    if (reasonIsOther() && !details) { portal.toast("Details are required for Other.", "error"); addForm.elements.reason_text.focus(); return; }
    var payload = { serial: serial, reason_id: Number(reasonId) };
    if (details) payload.reason_text = details;
    var button = addForm.querySelector("[data-primary]");
    portal.setBusy({ __primary: button }, true);
    portal.apiJson("/api/maintenance/cases", { method: "POST", body: JSON.stringify(payload) })
      .then(function () {
        addForm.reset();
        portal.$("[data-details-field]").classList.add("hidden");
        clearLookup();
        addForm.elements.serial.focus();
        portal.toast("Device added.", "success");
        return loadCases();
      })
      .catch(function (error) { portal.toast(error.message, "error"); })
      .then(function () { portal.setBusy({ __primary: button }, false); });
  });

  function stageStatus(item, stage) {
    var found = (item.stages || []).find(function (s) { return s.stage === stage; });
    return found ? found.status : "pending";
  }

  function actionButton(label, action, item) {
    var button = node("button", "btn btn-outline btn-sm", label);
    button.type = "button";
    button.setAttribute("data-row-action", action);
    button.setAttribute("data-case-id", item.case_id);
    return button;
  }

  function resultChip() {
    var chip = node("span", "badge badge-outline hidden", "");
    chip.setAttribute("data-row-result", "");
    return chip;
  }

  function renderWithIt(item) {
    var row = node("tr", "table-row");
    row.setAttribute("data-case-id", item.case_id);
    row.setAttribute("data-serial", item.serial);
    var checkCell = node("td", "table-cell");
    var check = node("input", "");
    check.type = "checkbox";
    check.setAttribute("data-select-case", item.case_id);
    check.setAttribute("aria-label", "Select " + item.serial);
    checkCell.appendChild(check); row.appendChild(checkCell);
    var serial = node("td", "table-cell");
    var link = node("a", "row-link mono", item.serial); link.href = "/devices/" + encodeURIComponent(item.serial);
    serial.appendChild(link);
    serial.appendChild(node("span", "badge badge-outline ml-2", item.snipeit_status || "No status"));
    row.appendChild(serial);
    row.appendChild(node("td", "table-cell", item.model || "—"));
    var company = node("td", "table-cell"); company.appendChild(node("span", "badge badge-accent", item.company || "Unknown")); row.appendChild(company);
    row.appendChild(node("td", "table-cell", item.reason || "—"));
    row.appendChild(node("td", "table-cell", String(item.days || 0) + "d"));
    row.appendChild(node("td", "table-cell", item.planned_vendor || item.vendor || "No vendor yet"));
    var actions = node("td", "table-cell maint-row-actions");
    var statusSlot = node("span", "");
    statusSlot.setAttribute("data-row-slot", "set-status");
    actions.appendChild(statusSlot);
    var takeBackSlot = node("span", "");
    takeBackSlot.setAttribute("data-row-slot", "take-back");
    actions.appendChild(takeBackSlot);
    renderRowActions(actions, item);
    if (item.open_handover) {
      var open = node("div", "stack-sm");
      var openLink = node("a", "link-quiet", "Open handover");
      openLink.href = "/handovers/" + item.open_handover.id;
      open.appendChild(openLink);
      var cancelSlot = node("span", "");
      portal.actionSlot(cancelSlot, {
        applicable: true, done: false, doneLabel: "", label: "Cancel handover",
        onClick: function () {
          return portal.apiJson("/api/handovers/" + item.open_handover.id + "/cancel", { method: "POST" })
            .then(function () { portal.actionSlot(cancelSlot, { applicable: false, done: true, doneLabel: "Handover cancelled", label: "", onClick: function () {} }); })
            .catch(function (error) {
              var result = actions.querySelector("[data-row-result]");
              result.textContent = error.message; result.className = "field-error";
              result.classList.remove("hidden"); throw error;
            });
        },
      });
      open.appendChild(cancelSlot);
      actions.appendChild(open);
    }
    actions.appendChild(resultChip());
    row.appendChild(actions);
    return row;
  }

  function renderAtVendor(item) {
    var row = node("tr", "table-row");
    row.setAttribute("data-case-id", item.case_id);
    row.setAttribute("data-serial", item.serial);
    var checkCell = node("td", "table-cell");
    var check = node("input", "");
    check.type = "checkbox"; check.setAttribute("data-select-case", item.case_id); check.setAttribute("aria-label", "Select " + item.serial);
    checkCell.appendChild(check); row.appendChild(checkCell);
    var serial = node("td", "table-cell"); var link = node("a", "row-link mono", item.serial); link.href = "/devices/" + encodeURIComponent(item.serial); serial.appendChild(link); row.appendChild(serial);
    row.appendChild(node("td", "table-cell", item.model || "—"));
    row.appendChild(node("td", "table-cell", item.company || "Unknown"));
    row.appendChild(node("td", "table-cell", item.vendor || "Not assigned"));
    row.appendChild(node("td", "table-cell mono", item.sent_date || "—"));
    row.appendChild(node("td", "table-cell", String(item.days || 0) + "d"));
    row.appendChild(node("td", "table-cell", item.reason || "—"));
    return row;
  }

  function filteredItems(tab) {
    var form = filterForm;
    var q = (form.elements.q.value || "").trim().toLowerCase();
    var company = form.elements.company.value;
    var model = form.elements.model.value;
    var vendor = form.elements.vendor.value;
    return state.items.filter(function (item) {
      if (item.state !== tab) return false;
      if (q && item.serial.toLowerCase().indexOf(q) < 0) return false;
      if (company && item.company !== company) return false;
      if (model && item.model !== model) return false;
      if (vendor && (item.vendor || "Not assigned") !== vendor) return false;
      return true;
    });
  }

  function updateFilterOptions() {
    var fields = ["company", "model", "vendor"];
    fields.forEach(function (name) {
      var select = filterForm.elements[name];
      var current = select.value;
      var values = {};
      state.items.forEach(function (item) {
        var value = name === "vendor" ? (item.vendor || "Not assigned") : item[name];
        if (value) values[value] = true;
      });
      (state.history || []).forEach(function (day) {
        day.groups.forEach(function (group) {
          group.items.forEach(function (item) {
            var value = name === "vendor" ? (group.vendor === "No vendor" ? "Not assigned" : group.vendor) : item[name];
            if (value) values[value] = true;
          });
        });
      });
      select.textContent = "";
      var all = node("option", "", (name === "company" ? "Company: all" : name === "model" ? "Model: all" : "Vendor: all")); all.value = ""; select.appendChild(all);
      Object.keys(values).sort().forEach(function (value) { var option = node("option", "", value); option.value = value; select.appendChild(option); });
      select.value = current;
    });
  }

  function renderTables() {
    ["with_it", "at_vendor"].forEach(function (tab) {
      var body = portal.$("[data-device-rows='" + tab + "']");
      body.textContent = "";
      var items = filteredItems(tab);
      if (!items.length) {
        var emptyRow = node("tr"); var empty = node("td", "table-cell", "No devices."); empty.colSpan = 8; emptyRow.appendChild(empty); body.appendChild(emptyRow);
      }
      items.forEach(function (item) { body.appendChild(tab === "with_it" ? renderWithIt(item) : renderAtVendor(item)); });
    });
    restoreChecks();
    updateSelection();
  }

  function restoreChecks() {
    all("[data-select-case]").forEach(function (check) {
      check.checked = !!state.selected[state.tab][check.getAttribute("data-select-case")];
    });
  }

  function updateSelection() {
    var ids = selectedIds(state.tab);
    var count = ids.length;
    var bar = portal.$("[data-selection-bar]");
    bar.classList.toggle("hidden", count === 0);
    portal.$("[data-selection-count]").textContent = count + " selected";
    portal.$("[data-batch-send]").textContent = "Send to vendor (" + count + ")";
    portal.$("[data-batch-receive]").textContent = "Receive from vendor (" + count + ")";
    portal.$("[data-batch-send]").classList.toggle("hidden", state.tab !== "with_it");
    portal.$("[data-batch-receive]").classList.toggle("hidden", state.tab !== "at_vendor");
  }

  function loadCases() {
    return Promise.all([
      portal.request("/api/maintenance/cases?state=with_it"),
      portal.request("/api/maintenance/cases?state=at_vendor")
    ]).then(function (lists) {
      state.items = (lists[0] || []).concat(lists[1] || []);
      updateFilterOptions();
      renderTables();
    }).catch(function (error) { portal.toast(error.message, "error"); });
  }

  document.addEventListener("change", function (event) {
    var check = event.target.closest ? event.target.closest("[data-select-case]") : null;
    if (check) {
      var id = check.getAttribute("data-select-case");
      if (check.checked) state.selected[state.tab][id] = true; else delete state.selected[state.tab][id];
      updateSelection(); return;
    }
    var allCheck = event.target.closest ? event.target.closest("[data-select-all]") : null;
    if (allCheck) {
      allCheck.checked = false;
      all("[data-select-case]").forEach(function (item) {
        if (item.checked !== allCheck.checked) { item.checked = allCheck.checked; item.dispatchEvent(new Event("change", { bubbles: true })); }
      });
    }
  });

  document.addEventListener("click", function (event) {
    var tab = event.target.closest ? event.target.closest("[data-device-tab]") : null;
    if (tab) {
      state.tab = tab.getAttribute("data-device-tab");
      all("[data-device-tab]").forEach(function (button) { button.setAttribute("aria-selected", button === tab ? "true" : "false"); });
      all("[data-device-table]").forEach(function (table) { table.classList.toggle("hidden", table.getAttribute("data-device-table") !== state.tab); });
      all("[data-history-only]").forEach(function (control) { control.classList.toggle("hidden", state.tab !== "history"); });
      if (window.history && window.history.replaceState) window.history.replaceState(null, "", state.tab === "with_it" ? window.location.pathname : "#" + state.tab);
      if (state.tab === "history") loadHistory();
      restoreChecks(); updateSelection(); return;
    }
  });

  function renderRowActions(actions, item) {
    var status = (item.stages || []).find(function (stage) { return stage.stage === "snipeit_status"; }) || {};
    var taken = (item.stages || []).find(function (stage) { return stage.stage === "taken_back"; }) || {};
    portal.actionSlot(actions.querySelector("[data-row-slot='set-status']"), {
      applicable: status.status !== "passed", done: status.status === "passed",
      doneLabel: "Maintenance", label: status.status === "failed" ? "Retry" : "Set Maintenance",
      onClick: function () { return performRowAction(item, "set-status", actions.closest("tr")); },
    });
    portal.actionSlot(actions.querySelector("[data-row-slot='take-back']"), {
      applicable: !!item.assigned_to && taken.status !== "passed", done: taken.status === "passed",
      doneLabel: "Checked in", label: taken.status === "failed" ? "Retry" : "Check in",
      onClick: function () { return performRowAction(item, "take-back", actions.closest("tr")); },
    });
  }

  function performRowAction(item, kind, row) {
    var chip = row.querySelector("[data-row-result]");
    chip.classList.add("hidden");
    return portal.request("/api/maintenance/cases/" + item.case_id + "/" + kind, { method: "POST" })
      .then(function (detail) {
        item.stages = detail.stages || [];
        item.snipeit_status = detail.snipeit_status_name;
        item.assigned_to = detail.device_holder_name || detail.recipient_snipeit_name;
        var statusBadge = row.querySelector("td:nth-child(2) .badge");
        if (statusBadge) statusBadge.textContent = item.snipeit_status || "No status";
        renderRowActions(row.querySelector(".maint-row-actions"), item);
        var stage = kind === "set-status" ? "snipeit_status" : "taken_back";
        var operation = (item.stages || []).find(function (entry) { return entry.stage === stage; });
        if (operation && (operation.status === "failed" || operation.status === "not_done")) {
          chip.textContent = operation.reason || "Failed";
          chip.className = "field-error";
          chip.classList.remove("hidden");
        }
      })
      .catch(function (error) {
        chip.textContent = error.message; chip.className = "field-error";
        chip.classList.remove("hidden");
        throw error;
      });
  }

  function today() {
    var date = new Date();
    return date.getFullYear() + "-" + String(date.getMonth() + 1).padStart(2, "0") + "-" + String(date.getDate()).padStart(2, "0");
  }

  function openSendDrawer() {
    var ids = selectedIds("with_it");
    if (!ids.length) return;
    if (!state.vendors.length) {
      openVendorDrawer(function () { portal.closeDrawer(); openSendDrawer(); }, "Add a vendor first");
      return;
    }
    var drawer = portal.drawerForm("Send to vendor", {});
    var form = drawer.__form;
    var vendor = portal.selectInput("vendor_id", [{ value: "", label: "Select vendor" }, { value: "__new__", label: "+ New vendor" }]);
    form.appendChild(portal.field("Vendor", vendor));
    var day = portal.textInput("sent_date", "", { type: "date", value: today(), required: true });
    form.appendChild(portal.field("Day", day));
    var actions = portal.formActions("Send"); form.appendChild(actions);
    state.vendors.forEach(function (item) { var option = node("option", "", item.name); option.value = item.id; vendor.appendChild(option); });
    vendor.addEventListener("change", function () {
      if (vendor.value !== "__new__") return;
      openVendorDrawer(function (created) {
        var option = node("option", "", created.name); option.value = created.id;
        vendor.insertBefore(option, vendor.querySelector('option[value="__new__"]'));
        vendor.value = String(created.id);
      });
    });
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var vendorId = vendor.value;
      if (!vendorId || vendorId === "__new__") { portal.toast("Select a vendor.", "error"); return; }
      portal.setBusy(actions, true);
      Promise.resolve().then(function () {
        return portal.apiJson("/api/maintenance/batches/send", { method: "POST", body: JSON.stringify({ case_ids: ids, vendor_id: Number(vendorId), sent_date: day.value }) });
      }).then(function (results) {
        (results || []).forEach(function (res) { if (res.ok) delete state.selected.with_it[res.case_id]; });
        state.history = null; showBatchResults("Send", results, ids, "send"); return loadCases();
      }).catch(function (error) { portal.toast(error.message, "error"); }).then(function () { portal.setBusy(actions, false); });
    });
  }

  function openReceiveDrawer() {
    var ids = selectedIds("at_vendor");
    if (!ids.length) return;
    var drawer = portal.drawerForm("Receive from vendor", {});
    var form = drawer.__form;
    var day = portal.textInput("returned_date", "", { type: "date", value: today(), required: true });
    form.appendChild(portal.field("Return date", day));
    form.appendChild(node("p", "field-hint", "Write what the vendor did and the price before tax for each device. Both are optional and can be added later from the device page."));
    var works = {};
    var prices = {};
    var vatRate = Number((portal.$("[data-vat-rate]") || document.body).getAttribute("data-vat-rate") || 0.14);
    var list = node("div", "maint-receive-list");
    ids.forEach(function (id) {
      var item = state.items.find(function (candidate) { return candidate.case_id === id; }) || { serial: id };
      var row = node("div", "maint-receive-item");
      var head = node("div", "maint-receive-head");
      head.appendChild(node("strong", "mono", item.serial));
      head.appendChild(node("span", "muted", [item.model, item.reason].filter(Boolean).join(" · ")));
      row.appendChild(head);
      var work = node("textarea", "input");
      work.name = "vendor_work_" + id;
      work.rows = 2;
      work.maxLength = 500;
      work.placeholder = "e.g. Replaced hinge and screen cable";
      work.setAttribute("aria-label", "What the vendor did to " + item.serial);
      works[id] = work;
      row.appendChild(work);
      var priceRow = node("div", "maint-receive-price");
      var price = node("input", "input");
      price.type = "number"; price.name = "cost_before_tax_" + id;
      price.min = "0"; price.max = "1000000"; price.step = "0.01"; price.inputMode = "decimal";
      price.setAttribute("aria-label", "Price before tax (EGP) for " + item.serial);
      var priceLabel = node("label", "field-hint", "Price before tax (EGP)");
      var afterTax = node("span", "field-hint mono", "After tax —");
      afterTax.setAttribute("aria-live", "polite");
      price.addEventListener("input", function () {
        var value = parseFloat(price.value);
        afterTax.textContent = isNaN(value) ? "After tax —" : "After tax EGP " + (Math.round(value * (1 + vatRate) * 100) / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      });
      priceRow.appendChild(priceLabel);
      priceRow.appendChild(price);
      priceRow.appendChild(afterTax);
      prices[id] = price;
      row.appendChild(priceRow);
      list.appendChild(row);
    });
    form.appendChild(list);
    var actions = portal.formActions("Receive " + ids.length); form.appendChild(actions);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      portal.setBusy(actions, true);
      var payloadWork = {};
      Object.keys(works).forEach(function (id) { var value = works[id].value.trim(); if (value) payloadWork[id] = value; });
      var payloadPrice = {};
      var invalid = false;
      Object.keys(prices).forEach(function (id) {
        var raw = prices[id].value.trim();
        if (!raw) return;
        var value = Number(raw);
        if (isNaN(value) || value < 0 || value > 1000000) invalid = true; else payloadPrice[id] = value;
      });
      if (invalid) { portal.toast("Prices must be between 0 and 1,000,000.", "error"); portal.setBusy(actions, false); return; }
      portal.apiJson("/api/maintenance/batches/receive", { method: "POST", body: JSON.stringify({ case_ids: ids, returned_date: day.value, vendor_work: payloadWork, cost_before_tax: payloadPrice }) })
        .then(function (results) {
          (results || []).forEach(function (res) { if (res.ok) delete state.selected.at_vendor[res.case_id]; });
          state.history = null; showBatchResults("Receive", results, ids, "receive"); return loadCases();
        })
        .catch(function (error) { portal.toast(error.message, "error"); })
        .then(function () { portal.setBusy(actions, false); });
    });
  }

  // -- history: sends and returns grouped by day ---------------------------
  function dayTitle(value) {
    var parts = String(value).split("-");
    var date = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
    return date.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  }

  function loadHistory() {
    var range = filterForm.elements.range.value;
    if (state.history && state.historyRange === range) { renderHistory(); return Promise.resolve(); }
    var box = portal.$("[data-history]");
    box.setAttribute("aria-busy", "true");
    if (!state.history) { box.textContent = ""; box.appendChild(node("div", "empty", "Loading…")); }
    return portal.request("/api/maintenance/history?days=" + encodeURIComponent(range))
      .then(function (days) { state.history = days || []; state.historyRange = range; updateFilterOptions(); renderHistory(); })
      .catch(function (error) {
        box.textContent = "";
        var missing = error.status === 404 || error.status === 405;
        box.appendChild(node("div", "empty", missing ? "History is unavailable. Restart the portal so it runs the latest version." : error.message));
      })
      .then(function () { box.removeAttribute("aria-busy"); });
  }

  function historyMatches(item, group) {
    var q = (filterForm.elements.q.value || "").trim().toLowerCase();
    var company = filterForm.elements.company.value;
    var model = filterForm.elements.model.value;
    var vendor = filterForm.elements.vendor.value;
    if (q && item.serial.toLowerCase().indexOf(q) < 0) return false;
    if (company && item.company !== company) return false;
    if (model && item.model !== model) return false;
    if (vendor && group.vendor !== vendor && !(vendor === "Not assigned" && group.vendor === "No vendor")) return false;
    return true;
  }

  function historyTable(group) {
    var returned = group.kind === "returned";
    var table = node("table", "table table-compact maint-history-table");
    var head = node("tr");
    (returned ? ["Serial", "Model", "Fault", "What the vendor did", "Days"] : ["Serial", "Model", "Company", "Fault"]).forEach(function (label) {
      head.appendChild(node("th", "table-head", label));
    });
    var thead = node("thead"); thead.appendChild(head); table.appendChild(thead);
    var body = node("tbody");
    group.items.forEach(function (item) {
      var row = node("tr", "table-row");
      var serial = node("td", "table-cell");
      var link = node("a", "row-link mono", item.serial);
      link.href = "/maintenance/" + item.case_id;
      serial.appendChild(link);
      row.appendChild(serial);
      row.appendChild(node("td", "table-cell", item.model));
      if (!returned) row.appendChild(node("td", "table-cell", item.company));
      row.appendChild(node("td", "table-cell", item.fault || "—"));
      if (returned) {
        row.appendChild(node("td", "table-cell" + (item.vendor_work ? "" : " muted"), item.vendor_work || "Not recorded"));
        row.appendChild(node("td", "table-cell mono", item.days_at_vendor == null ? "—" : item.days_at_vendor + "d"));
      }
      body.appendChild(row);
    });
    table.appendChild(body);
    return table;
  }

  function renderHistory() {
    var box = portal.$("[data-history]");
    box.textContent = "";
    var shown = 0;
    (state.history || []).forEach(function (day) {
      var groups = day.groups.map(function (group) {
        return { kind: group.kind, vendor: group.vendor, vendor_id: group.vendor_id,
          items: group.items.filter(function (item) { return historyMatches(item, group); }) };
      }).filter(function (group) { return group.items.length; });
      if (!groups.length) return;
      shown += 1;
      var section = node("section", "maint-history-day");
      var head = node("header", "maint-history-day-head");
      head.appendChild(node("h3", "maint-history-date", dayTitle(day.day)));
      var sent = groups.filter(function (g) { return g.kind === "sent"; }).reduce(function (n, g) { return n + g.items.length; }, 0);
      var back = groups.filter(function (g) { return g.kind === "returned"; }).reduce(function (n, g) { return n + g.items.length; }, 0);
      var counts = node("div", "maint-history-counts");
      if (back) counts.appendChild(node("span", "badge badge-success", back + " returned"));
      if (sent) counts.appendChild(node("span", "badge badge-accent", sent + " sent"));
      head.appendChild(counts);
      section.appendChild(head);
      groups.forEach(function (group) {
        var block = node("div", "maint-history-group");
        var title = node("div", "maint-history-group-head");
        title.appendChild(node("span", "maint-history-kind maint-history-kind-" + group.kind, group.kind === "returned" ? "Returned from" : "Sent to"));
        if (group.vendor_id) {
          var vendor = node("a", "maint-history-vendor", group.vendor);
          vendor.href = "/maintenance/vendors?vendor=" + group.vendor_id;
          title.appendChild(vendor);
        } else {
          title.appendChild(node("strong", "maint-history-vendor", group.vendor));
        }
        title.appendChild(node("span", "muted", group.items.length + (group.items.length === 1 ? " device" : " devices")));
        block.appendChild(title);
        var wrap = node("div", "table-wrap");
        wrap.appendChild(historyTable(group));
        block.appendChild(wrap);
        section.appendChild(block);
      });
      box.appendChild(section);
    });
    if (!shown) box.appendChild(node("div", "empty", "No devices were sent or returned in this period."));
  }

  function showBatchResults(title, results, ids, mode) {
    var drawer = portal.openDrawer(title + " results", node("div", "drawer-body stack-sm"));
    var body = drawer.querySelector(".drawer-body");
    results.forEach(function (result) {
      var item = state.items.find(function (candidate) { return candidate.case_id === result.case_id; });
      var row = node("div", "maint-result-row");
      row.appendChild(node("strong", "", item ? item.serial : result.case_id));
      if (mode === "send") {
        row.appendChild(node("span", result.ok ? "badge badge-success" : "badge badge-destructive", result.ok ? "✓ Sent" : "✕ " + (result.error || "Failed")));
      } else {
        if (result.returned === false) {
          row.appendChild(node("span", "badge badge-destructive", "✕ Not returned"));
          row.appendChild(node("span", "field-error", result.error || "Failed"));
          body.appendChild(row);
          return;
        }
        row.appendChild(node("span", "badge badge-success", "✓ Returned"));
        var ready = node("span", result.ok ? "badge badge-success" : "badge badge-warning", result.ok ? "✓ Ready to deploy" : "✕ Ready to deploy");
        row.appendChild(ready);
        if (!result.ok) {
          var retry = actionButton("Retry", "ready-status", { case_id: result.case_id });
          retry.addEventListener("click", function () {
            retry.disabled = true;
            portal.request("/api/maintenance/cases/" + result.case_id + "/ready-status", { method: "POST" }).then(function () {
              ready.textContent = "✓ Ready to deploy"; ready.className = "badge badge-success"; retry.remove();
            }).catch(function (error) { ready.textContent = error.message; retry.disabled = false; });
          });
          row.appendChild(retry);
        }
      }
      body.appendChild(row);
    });
  }

  portal.$("[data-batch-send]").addEventListener("click", openSendDrawer);
  portal.$("[data-batch-receive]").addEventListener("click", openReceiveDrawer);
  filterForm.addEventListener("submit", function (event) { event.preventDefault(); renderTables(); if (state.tab === "history") loadHistory(); });
  filterForm.addEventListener("change", function () { renderTables(); if (state.tab === "history") loadHistory(); });

  populateReasons();
  populateVendors();
  loadCases().then(function () {
    var wanted = (window.location.hash || "").replace("#", "");
    var tab = wanted && portal.$("[data-device-tab='" + wanted + "']");
    if (tab) tab.click();
  });
})();
