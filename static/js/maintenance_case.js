/* Compact maintenance case actions. */
"use strict";
(function () {
  var portal = window.portal;
  if (!portal) return;
  var caseId = document.body.getAttribute("data-case-id");
  var base = "/api/handovers/" + caseId;
  var scanInput = portal.$("[data-maint-scan]");
  if (scanInput) scanInput.addEventListener("change", function () {
    var file = scanInput.files && scanInput.files[0];
    if (!file) return;
    var status = portal.$("[data-maint-document-status]");
    var list = portal.$("[data-maint-document-list]");
    var data = new FormData();
    data.append("file", file);
    status.textContent = "Uploading " + file.name + "...";
    portal.request(base + "/document", { method: "POST", body: data })
      .then(function (document) {
        status.textContent = "Scan uploaded.";
        list.textContent = "";
        var link = portal.el("a", "link-quiet", "Download " + document.original_name);
        link.href = base + "/document";
        list.appendChild(link);
        scanInput.value = "";
      })
      .catch(function (error) { status.textContent = error.message; });
  });
  function stage(detail, name) {
    return (detail.stages || []).find(function (item) { return item.stage === name; }) || {};
  }

  function perform(action) {
    var result = portal.$("[data-maint-result]");
    result.textContent = "";
    return portal.request("/api/maintenance/cases/" + caseId + "/" + action, { method: "POST" })
      .then(function (detail) {
        renderActions(detail);
        var name = action === "set-status" ? "snipeit_status" : action === "take-back" ? "taken_back" : "ready_status";
        var operation = stage(detail, name);
        if (operation.status === "failed" || operation.status === "not_done") {
          result.textContent = operation.reason || "Failed";
          throw new Error(result.textContent);
        }
      })
      .catch(function (error) { result.textContent = error.message; });
  }

  function renderActions(detail) {
    var status = stage(detail, "snipeit_status");
    var taken = stage(detail, "taken_back");
    var ready = stage(detail, "ready_status");
    var holder = detail.device_holder_name || detail.recipient_snipeit_name;
    var definitions = {
      "set-status": {
        applicable: status.status !== "passed", done: status.status === "passed",
        doneLabel: "Maintenance", label: status.status === "failed" ? "Retry" : "Set Maintenance",
        onClick: function () { return perform("set-status"); },
      },
      "take-back": {
        applicable: !!holder && taken.status !== "passed", done: taken.status === "passed",
        doneLabel: "Checked in", label: taken.status === "failed" ? "Retry" : "Check in",
        onClick: function () { return perform("take-back"); },
      },
      "ready-status": {
        applicable: ready.status === "failed" || ready.status === "not_done",
        done: ready.status === "passed", doneLabel: "Ready to deploy", label: "Retry Ready to deploy",
        onClick: function () { return perform("ready-status"); },
      },
    };
    Object.keys(definitions).forEach(function (action) {
      portal.actionSlot(portal.$("[data-maint-action-slot='" + action + "']"), definitions[action]);
    });
    var menuHost = portal.$("[data-case-menu]");
    menuHost.textContent = "";
    menuHost.appendChild(portal.caseMenu(detail.id, detail.status, detail.maintenance_state));
  }

  var editWork = portal.$("[data-edit-vendor-work]");
  if (editWork) editWork.addEventListener("click", function () {
    var shown = portal.$("[data-vendor-work]");
    var drawer = portal.drawerForm("What the vendor did", {});
    var form = drawer.__form;
    var work = portal.el("textarea", "input");
    work.name = "vendor_work"; work.rows = 4; work.maxLength = 500;
    work.value = editWork.textContent.trim() === "Edit" ? shown.textContent : "";
    form.appendChild(portal.field("Vendor work", work));
    var error = portal.el("p", "field-error", "");
    error.setAttribute("aria-live", "polite");
    form.appendChild(error);
    var actions = portal.formActions("Save");
    form.appendChild(actions);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      portal.setBusy(actions, true);
      portal.apiJson(base + "/maintenance", { method: "POST", body: JSON.stringify({ vendor_work: work.value.trim() || null }) })
        .then(function (detail) {
          var saved = detail.maintenance && detail.maintenance.vendor_work;
          shown.textContent = saved || "Not recorded";
          editWork.textContent = saved ? "Edit" : "Add";
          portal.closeDrawer();
          portal.toast("Vendor work saved.", "success");
        })
        .catch(function (err) { error.textContent = err.message; portal.setBusy(actions, false); });
    });
  });

  var editPrice = portal.$("[data-edit-price]");
  if (editPrice) editPrice.addEventListener("click", function () {
    var shown = portal.$("[data-case-price]");
    var rate = Number(editPrice.parentNode.getAttribute("data-vat-rate") || 0.14);
    var current = shown.getAttribute("data-value");
    var drawer = portal.drawerForm("Price", {});
    var form = drawer.__form;
    var price = portal.textInput("cost_before_tax", "", { type: "number", value: current || "" });
    price.min = "0"; price.max = "1000000"; price.step = "0.01"; price.inputMode = "decimal";
    form.appendChild(portal.field("Price before tax (EGP)", price));
    var after = portal.el("p", "field-hint", "");
    after.setAttribute("aria-live", "polite");
    function showAfter() {
      var value = parseFloat(price.value);
      after.textContent = isNaN(value) ? "After tax: —" : "After tax: EGP " + (Math.round(value * (1 + rate) * 100) / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }
    price.addEventListener("input", showAfter);
    showAfter();
    form.appendChild(after);
    var error = portal.el("p", "field-error", "");
    error.setAttribute("aria-live", "polite");
    form.appendChild(error);
    var actions = portal.formActions("Save");
    form.appendChild(actions);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var value = price.value.trim() === "" ? null : Number(price.value);
      if (value !== null && (isNaN(value) || value < 0 || value > 1000000)) { error.textContent = "Enter a price between 0 and 1,000,000."; return; }
      portal.setBusy(actions, true);
      portal.apiJson(base + "/maintenance", { method: "POST", body: JSON.stringify({ cost_before_tax: value }) })
        .then(function (detail) {
          var info = detail.maintenance || {};
          var has = info.cost_before_tax !== null && info.cost_before_tax !== undefined;
          function two(n) { return Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
          shown.textContent = has ? "EGP " + two(info.cost_before_tax) + " before tax · EGP " + two(info.cost_after_tax) + " after tax" : "Not recorded";
          if (has) shown.setAttribute("data-value", String(info.cost_before_tax)); else shown.removeAttribute("data-value");
          portal.$("[data-case-price-mock]").hidden = !info.cost_is_mock;
          editPrice.textContent = has ? "Edit" : "Add";
          portal.closeDrawer();
          portal.toast("Price saved.", "success");
        })
        .catch(function (err) { error.textContent = err.message; portal.setBusy(actions, false); });
    });
  });

  portal.request(base).then(renderActions).catch(function (error) {
    portal.$("[data-maint-result]").textContent = error.message;
  });
})();
