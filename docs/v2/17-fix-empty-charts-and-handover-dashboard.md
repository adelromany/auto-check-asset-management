# 17: Fix empty maintenance/vendor charts and give the handover dashboard the same chart design

Branch: `feature/maintenance-analytics` (continue on it). Owner report, 2026-11-30.

## Root cause of the empty screens (read first)

The running server on the owner's PC was started before commit `81a505b`, so it serves the NEW templates and JS from disk but the OLD Python API:
- `GET /api/maintenance/vendors/analytics` answers `405 Method Not Allowed` (old router only has `PATCH/DELETE /vendors/{id}`).
- `GET /api/maintenance/history` answers `404`.
- `GET /api/maintenance/cases` has no `fault` field, so "By fault" shows only "Not set".

A server restart (`data\restart-hq.cmd`) fixes those three. The parts below make the UI correct even so, and finish the handover dashboard.

## PART 1 — Fault chart must never be empty when text exists

1.1 `static/js/maintenance_dashboard.js` `renderOpen()`: group "By fault" by `item.fault || item.reason || "Not set"` (category first, then the free text the old dashboard stored). Trim and collapse spaces; group case-insensitively, show the first spelling seen.
1.2 Same fallback anywhere else a fault is grouped on the client.
1.3 Test: a JS-free test is enough — add an API test that `/api/maintenance/cases` rows carry both `fault` (category) and `reason` (text) for an imported-style case (category set + reason_text set).

## PART 2 — Vendors page must say why it is empty

2.1 `static/js/maintenance_vendors.js` `loadAnalytics()`: on failure, keep KPIs as "—" but write one clear message into every chart host and the comparison card via `charts.empty(host, "Vendor figures are unavailable (" + error.message + "). Restart the portal so it runs the latest version.")`. No toast spam: one toast at most.
2.2 Same message pattern in `maintenance_dashboard.js` for the monthly chart (already shows "Monthly figures are unavailable: …"; append the restart hint).
2.3 `static/js/maintenance_devices.js` History tab: on 404 show the same restart hint instead of the raw error.

## PART 3 — Handover dashboard (`/`) uses the maintenance chart design

Use only `static/js/charts.js` helpers (`ring`, `bars`, `columns`, `sparkline`) and existing tokens. Keep every existing `data-*` hook, filter, click target (`data-filter`, `data-company-filter`, `data-stage`) and endpoint (`/api/dashboard/handover`). No new colours.
3.1 KPI tiles: same look as `/maintenance` (`.maint-kpis` style: label on top, big value, one-line hint, sparkline under it). Keep the 3 tiles (Ready labs, Complete, Not complete) and their click behaviour; give "Ready labs" a sparkline too if the data has it, otherwise a hint line.
3.2 "Handovers per day": keep `charts.columns` (already done); add a `card-description` line ("Started vs completed, selected period").
3.3 "Ready labs": keep the ring (done); move the per-model list under it into `charts.bars` (clickable, `data-filter="ready"`).
3.4 "By company": replace the table with `charts.columns` grouped per company with series Ready / Done / Open / Waiting (stacked: false), legend shown; keep a visually hidden table (`sr-only`) with the same numbers for accessibility, and keep the click-to-filter behaviour on the legend or a small row of company chips.
3.5 "Missing parts": replace the old `.bar-list` with `charts.bars` (`showShare: true`), each row clickable with `data-filter="missing"` and `data-stage`. Add `itemAttrs(item)` support to `charts.bars` (like `legendAttrs` in `ring`) to set those attributes.
3.6 "By engineer": replace the table with `charts.bars` of open handovers per engineer plus the completed count in the value (e.g. "12 open · 8 done"), clickable with `data-filter="engineer"`.
3.7 Card headers everywhere on `/`: title + one `card-description` line, like `/maintenance`.
3.8 Word budget: `tests/test_case_board_visual.py::test_dashboard_and_registration_meet_word_budgets` must still pass (≤ 183 visible words at 1440 px). Hidden tables (`sr-only`) don't count if the test uses visible text; check, and cut descriptions if needed.

## Rules

- Edit `styles/app.css`, rebuild `static/css/app.css` with `npx tailwindcss -i ./styles/app.css -o ./static/css/app.css --minify`. Bump `?v=` on every changed script tag.
- `textContent` only, no `innerHTML`, no inline styles except chart widths/colours already used by `charts.js`.
- Light and dark must both work.

## Verify (all must pass before you stop)

1. `python -m pytest -q --ignore=tests/e2e --deselect tests/test_clipboard_playwright.py` — only the 2 known failures may remain (`test_device_history_cards_and_print_action`, `test_committed_visuals_match_generator`).
2. Run the app with the imported data (`data/handover.db` already contains it in the cloud copy; `.env` has `SSO_ENABLED=false`), seed demo handovers (`python tools/seed_demo_handovers.py --count 60`), and screenshot `/`, `/maintenance`, `/maintenance/vendors`, `/maintenance/devices#history` in light and dark at 1440 px with `/home/claude/shot.py`. Look at every image: no empty chart that has data, no overlap, no console errors.
3. Cross-check numbers: `/maintenance` "At vendor" = rows in the At vendor tab = vendors page "At vendor now" (All vendors) = sum of the "At vendors now" ring.
4. Update `docs/principles/09-decisions.md` (D-88: handover dashboard uses charts.js) and the asset rows in `docs/principles/03-graph-principles.md` if a script's job changed.
