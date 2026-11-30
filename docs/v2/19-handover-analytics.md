# 19: Handover analytics page (everything we can learn from deliveries)

Branch `feature/maintenance-analytics`, continue on it. Owner request, 2026-11-30: "analyse every piece of information we can extract from handovers: device types, delivery type, …".

The handover dashboard `/` has a strict visible-word budget (`tests/test_case_board_visual.py`, ≤ 183 words), so the analysis lives on a NEW page `/handovers/analytics`, reached from a rail item "Analytics" under the Handover group (and the mobile bottom bar if it has room) and a link "Analytics →" in the `/` dashboard header. Same chart library (`static/js/charts.js`), same look as `/maintenance/vendors` (filters row on top, KPI tiles, cards with title + one description line).

## PART 1 — Store the facts we want to analyse

Today job title, department and delivery type of imported deliveries live only in the `imported` event detail (see `tools/import_hq_console_deliveries.py`). Make them real columns so they can be grouped and filled for new handovers too.
1.1 Migration `0019_handover_reason_fields`: add to `handovers` nullable `handover_reason String(40)` (values: `new_hire`, `replacement`, `general`, `intern`, `other`), `recipient_department String(120)`, `recipient_job_title String(160)`, `replaced_serial String(100)`.
1.2 Backfill inside the migration (portable SQL or a small Python loop in `upgrade()`; must work on SQLite and PostgreSQL): for handovers that have an `events` row with `type='imported'` and detail source `hq-console`, copy `delivery_type` → `handover_reason` (map "New Hire"→new_hire, "Replacement"→replacement, "General"→general, "Intern"→intern), `department`, `job_title`, `old_serial` → `replaced_serial`. Check the exact detail key names in the importer first.
1.3 Update `tools/import_hq_console_deliveries.py` to also write the new columns directly.
1.4 Registration drawer (built in `static/js/shell.js`, API in `app/routers/handovers.py` / DTO `HandoverCreate`): add an optional "Reason" select (New hire / Replacement / General / Intern / Other) and, when Replacement, an optional "Replaced serial" input. Also allow editing Reason / Department / Job title on the handover case page (small "Details" fact block with an Edit drawer, like vendor work on the maintenance case page). Keep the registration drawer within its 80-word budget test.

## PART 2 — Analytics API (pure domain + service)

2.1 `app/domain/handover_analytics.py` (pure, no app imports except domain): input = plain row dicts of handovers (kind='handover', not cancelled). Output dict:
- `totals`: handovers, completed, ready_devices (outcome ready), not_complete, completion_rate, median_hours_to_complete, avg_per_month, replacements_share.
- `monthly`: months (last N, like maintenance) × series by reason (completed handovers by closed/created month).
- `by_reason`, `by_category` (Laptop/Phone/Accessory/…), `by_maker` (derive from canonical model: Latitude/Precision/Vostro/OptiPlex/Pro → Dell; ThinkPad/IdeaPad → Lenovo; ZBook/EliteBook/ProBook → HP; MacBook/iPhone/iPad → Apple; ASUS…→ ASUS; else Other), `by_model` (top 8 + Other, use `app/domain/model_names.canonical_model`), `by_department` (top 8 + Other, "Not set" grey), `by_job_title` (top 8 + Other), `by_company` (device_company, falling back to recipient_company, "Not set"), `by_engineer` (completed per engineer, top 8), `by_type` (recipient_mode label: Device only / Device + user / User not ready), `by_weekday` (Sun…Sat, Cairo week order Sat→Fri is fine; state it), `time_to_complete` buckets (<1 h, 1–4 h, 4–24 h, 1–3 d, >3 d; only cases where both timestamps are real, i.e. NOT imported rows whose created=closed), `replacements`: count, top replaced models (look up `replaced_serial` in other handovers/maintenance cases of the portal to find its model; "Unknown" when not found), and how many replaced devices have a maintenance history in the portal.
- Every list item `{name, count}`; catch-alls named "Other" / "Not set" so charts paint them grey.
2.2 Service + route `GET /api/dashboard/handover/analytics?period=7d|30d|90d|12m|all&company=<name|all>` (reuse the period/company parsing of `/api/dashboard/handover`). DTO in `app/dto/dashboard.py`.
2.3 Unit tests for the domain (fixed rows → exact numbers) and an API test.

## PART 3 — The page

3.1 `templates/handover_analytics.html` + `static/js/handover_analytics.js`; route in `app/routers/pages.py` (`active_nav='handover_analytics'`); rail item "Analytics" with a simple chart icon (inline SVG like the others).
3.2 Layout (charts.js only, `--series-*` tokens, light + dark):
- Filters row: period segmented (7 days / 30 days / 90 days / 12 months / All, default 12 months) + company chips (from data).
- KPI tiles: Handovers, Completed (with completion rate hint), Replacements (share), Typical time to complete (median; hint "imported history excluded"), Avg per month.
- Row: "Handovers per month by reason" (`charts.columns` stacked, colour by reason fixed order) | "Reason" ring.
- Row: "Device models" bars | "Makers" ring | "Device category" ring.
- Row: "Departments" bars | "Job titles" bars.
- Row: "Companies" ring | "Handover type" ring | "Engineers" bars.
- Row: "Weekday" columns | "Time to complete" columns.
- Card "Replacements": replaced models bars + one line "N of M replaced devices had a maintenance case in the portal".
- Each bar/ring item that maps to a handovers list filter links to `/handovers?...` when such a filter exists (model, company, outcome); otherwise not clickable.
3.3 Empty/failed states use `charts.empty` with a clear message.
3.4 `docs/principles`: D-92 in 09-decisions, route/asset/module rows in 03-graph-principles (graph consistency test must pass), UIX-20 destinations note in 07.

## Verify

1. `alembic upgrade head` on `data/handover.db` (cloud dev copy has the 64 imported deliveries) and check the backfill filled `handover_reason` for them (SQL count by reason must equal the source: Replacement/General/New Hire/Intern among imported rows).
2. Full tests: `timeout 900 /home/claude/venv/bin/python -m pytest -q --ignore=tests/e2e --deselect tests/test_clipboard_playwright.py -p no:cacheprovider` → only the 2 known failures. Then `git checkout -- docs/review`.
3. Restart uvicorn, screenshots light + dark 1440 and 390 px of `/handovers/analytics` (period All), plus `/` (budget still OK). Look at every image: every card populated from the real imported data, no overlap/truncation, no console errors.
4. Cross-check: analytics "Completed" (All, all companies) = `/api/dashboard/handover?period=all` tiles.complete; sum of `by_reason` = Handovers total.
