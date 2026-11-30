# 18: Maintenance costs (mock data + charts), one model name, wording, and old deliveries as handovers

Branch `feature/maintenance-analytics`, continue on it. Owner request, 2026-11-30. Do the parts in order; run the related tests after each part.

Source DB for imports (copy of the old HQ Console, has the `deliveries` table):
`/mnt/user-data/uploads/auto-check-asset-management/data/_xfer/hq-console-full.db`
Dev DB: `data/handover.db` (already has the 107 imported maintenance visits, tagged `ticket_ref LIKE 'hqc:%'`).

## PART 1 — One name per model ("Dell Latitude 5440" = "Latitude 5440")

Snipe-IT names models without the maker ("Latitude 5440"), so the portal follows Snipe-IT.
1.1 `tools/hq_console_models.csv`: change the `model` column to Snipe-IT style: drop a leading maker word (Dell, HP, Lenovo). Keep "MacBook …" names as they are. Examples: `Latitude 5440`, `Latitude 3520`, `ZBook Firefly 15 G7`, `EliteBook 830 G8`, `ThinkPad E14 Gen 7`, `Pro 14` → use `Dell Pro 14` (Dell's model is literally named "Dell Pro"; keep it).
1.2 Add rows for every `deliveries.device_type` (list: `SELECT device_type, count(*) FROM deliveries GROUP BY 1`). Merge spellings of the same model (e.g. `Latitude 3520 I7` → `Latitude 3520`, `Dell 5430` → `Latitude 5430`, `Macbook Pro M4 Pro 14"` → `MacBook Pro 14 M4 Pro (A3401)`, `IPHONE 15` → `iPhone 15`, `Mac Pro I7` and `MacBook Pro 15Inch Intel Core I7` → `MacBook Pro 15 Intel (A1990)`). Keep the `category` column right (Laptop / Phone / Accessory).
1.3 `app/domain/model_names.py` (new, pure): `canonical_model(name) -> str` = collapse spaces, strip a leading `Dell `/`HP `/`Lenovo ` when the rest starts with a known family (Latitude, Precision, Vostro, OptiPlex, ZBook, EliteBook, ProBook, ThinkPad, IdeaPad), fix case for those family words. Use it wherever models are grouped or counted: maintenance analytics (`app/domain/maintenance_analytics.py`), `/api/maintenance/cases` rows (`model`), the dashboard services that group by model, and `static/js/maintenance_dashboard.js` grouping (server already canonical is enough; no JS copy needed). Unit tests for the examples above.
1.4 Importer: add `--update-models` to `tools/import_hq_console.py`: re-read the CSV and update `handovers.device_model` of already-imported rows (`ticket_ref LIKE 'hqc:%'`) in place. Do not delete/re-import (keeps any vendor work typed since).

## PART 2 — Wording

2.1 "Choose signed scan" → "Upload scan" (templates/handover_case.html and any JS that sets that label).
2.2 Handover type options: "▣ Lab only" → "▣ Device only", "👤 Lab + user" → "👤 Device + user" (templates/handover_case.html, static/js/shell.js, `kind_label` in app/domain/handover_rules.py, `kind_label` default in app/dto/handover.py). "◷ User not ready" stays.
2.3 For consistency the outcome "Ready lab" / "Ready labs" becomes "Ready device" / "Ready devices" everywhere on screen (templates/handovers.html, handover_case.html, case.html, partials/labels.html, static/js/dashboard.js, static/js/handover-case.js, app/services/device_history.py card text and `device_place`). API values (`ready`, `none`, `lab` place kind) stay unchanged.
2.4 Update tests that assert the old words; add D-89 to `docs/principles/09-decisions.md` and extend the glossary line in UIX-06.

## PART 3 — Maintenance costs

3.1 Migration `0018_maintenance_cost_amounts`: add to `maintenance_info` `cost_before_tax NUMERIC(12,2) NULL`, `cost_after_tax NUMERIC(12,2) NULL`, `cost_is_mock BOOLEAN NOT NULL DEFAULT false`. Currency is EGP; VAT 14% (config `MAINT_VAT_RATE=0.14`, env override). Keep the old free-text `cost` column untouched.
3.2 Receive drawer (`static/js/maintenance_devices.js`): per device add an optional "Price before tax (EGP)" number input next to "What the vendor did"; show the after-tax value live (×1.14). `MaintenanceBatchReceive` gets `cost_before_tax: dict[uuid, Decimal]` (≥0, ≤1,000,000); service stores both amounts (after tax computed server-side, rounded to 2 decimals) and sets `cost_is_mock=false`. Case page: show "Price" fact (before / after tax) and allow editing it like vendor work.
3.3 Mock data tool `tools/seed_mock_costs.py` (`--apply`, `--remove`, default dry run): for every RETURNED maintenance visit with no cost, set a realistic deterministic price (seeded by serial) by fault category, before tax, EGP: Hinge/body 900–1,800; Keyboard 1,200–2,500; Screen 2,500–6,500; Battery 1,800–3,500; Charger/power 400–1,200; Won't power on / Motherboard 3,500–9,000; Overheating 500–1,200; Ports 600–1,500; BIOS/boot or OS/software 300–800; Not set/Other 700–2,000. MacBook models ×1.8. Round to 50. Fill `cost_after_tax`, set `cost_is_mock=true`. `--remove` clears only rows with `cost_is_mock=true`.
3.4 Analytics (`app/domain/maintenance_analytics.py` + DTO): add `costs`: `total_before_tax`, `total_after_tax`, `avg_after_tax_per_device`, `priced_devices`, `has_mock`, `monthly_after_tax` (list aligned with `months`, by returned month), `by_vendor` [{name, total, avg}], `by_fault` [{name, total, avg}], `by_model` (top 6 + Other) [{name, total, avg}]. Period/vendor scoping exactly like the other figures. Tests with fixed numbers.
3.5 Charts (charts.js only, existing tokens):
   - Vendors page: new KPI tile "Spend (after tax)" with "Avg per device" hint; a card "Spend per month" (`charts.columns`, single series, values formatted as EGP with thousands separators in tooltip/axis); card "Average price by fault" (`charts.bars` with `valueText` "EGP 2,350"); a "Spend" column in the Compare vendors table (total and average).
   - Maintenance dashboard: KPI tile "Spend · 30 days" (after tax).
   - When `has_mock` is true show a small `badge` "Mock prices" in those card headers so nobody mistakes them for real invoices.
3.6 Keep the visible-word budget tests passing (handover dashboard is not touched by this part).

## PART 4 — Old deliveries become completed handovers

4.1 New tool `tools/import_hq_console_deliveries.py` (same style and safety as `tools/import_hq_console.py`: `--source`, `--dry-run`, `--remove`; reads a temp copy incl. WAL; idempotent via `ticket_ref = 'hqc:delivery:<id>'`). Reuse `load_model_map()` from PART 1 for `device_type`.
4.2 Each `deliveries` row → one `handovers` row, `kind='handover'`, **status `completed`**:
   - `device_serial` = `serial_number` (skip rows with no serial; report them), `device_model` = normalised name, `device_category` from the CSV.
   - recipient: `recipient_mode='snipeit'`, `recipient_snipeit_name` = `employee_name`, `recipient_employee_code` = `emp_code`; job title / department / delivery_type / notes / old_serial / new_serial go into an `imported` event `detail` and, if the handover model has a notes-like field, there too.
   - engineer: `engineer_name` = `delivered_by` or "HQ Console import", `engineer_email` = "hq-console-import".
   - `created_at` = `updated_at` = `closed_at` = `date` 09:00 UTC.
   - Every operation in `HANDOVER_OPERATIONS` gets a stage row with status `passed` and `detail={"source":"hq-console","ref":...}` so `case_outcome(...)` returns COMPLETE. Verify with the real service code (`HandoverService.view` / the `/api/handovers/{id}` outcome is `complete`) in a test, not by assumption.
   - If the project has handover types (see commits "add handover types"), map `delivery_type` (New Hire / Replacement / General / Intern) to the closest type; otherwise keep it only in the event detail.
   - The unique index on open handovers per serial is not a problem because every row is `completed`; still sort by date and never write an open row.
4.3 Tests: build a tiny source DB in tmp (like `tests/test_import_hq_console.py`) and assert outcome complete, model normalised, idempotent re-run, `--remove`.
4.4 Docs: D-90 in 09-decisions, add both new tools to the asset rows in 03-graph-principles, short usage lines in `docs/v2/16-maintenance-analytics.md`.

## Apply to the dev DB and verify

1. `alembic upgrade head`; `python tools/import_hq_console.py --source <src> --update-models`; `python tools/import_hq_console_deliveries.py --source <src>`; `python tools/seed_mock_costs.py --apply`.
2. Full tests: `timeout 900 /home/claude/venv/bin/python -m pytest -q --ignore=tests/e2e --deselect tests/test_clipboard_playwright.py -p no:cacheprovider` → only the 2 known failures (`test_device_history_cards_and_print_action`, `test_committed_visuals_match_generator`). Then `git checkout -- docs/review`.
3. Restart uvicorn; screenshots light + dark at 1440 of `/`, `/handovers`, a handover case page of an imported delivery, `/maintenance`, `/maintenance/vendors`, `/maintenance/devices#history`, `/devices`. Look at each: no "Dell Latitude 5440" next to "Latitude 5440" anywhere; spend charts populated with the "Mock prices" badge; the 92 (minus skipped) deliveries appear as Complete handovers dated Jun–Sep 2026; no console errors.
4. Cross-check: handovers dashboard "Complete" with period "All" increases by the number of imported deliveries; vendors page total spend = sum of `cost_after_tax` in SQL.
