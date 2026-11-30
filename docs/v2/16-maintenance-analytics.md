# 16: Maintenance analytics, history, vendor work, glossary and HQ Console import

Branch: `feature/maintenance-analytics`. Decisions D-83 … D-87 in `docs/principles/09-decisions.md`.

## What changed

| Area | Change |
|---|---|
| Charts | New `static/js/charts.js` (ring, ranked bars, columns, sparkline, tooltip). Used by the handover dashboard, the maintenance dashboard and the vendors page. Colour tokens `--series-1..6`, `--series-other`, `--chart-single` in `styles/app.css`. |
| Maintenance dashboard `/maintenance` | KPI tiles (Needs maintenance, At vendor, Late, Returned · 30 days), sent vs returned per month, devices at each vendor, open devices by model / fault / company with an All / Needs maintenance / At vendor switch. |
| History tab | `/maintenance/devices` → **History**: sends and returns grouped by day, then by vendor, with fault, what the vendor did and days at the vendor. Period: 30 / 90 / 365 days / all. API `GET /api/maintenance/history`. |
| Vendor work | Receive drawer has one "what the vendor did" field per device. Stored in `maintenance_info.vendor_work` (migration `0017_vendor_work`); editable later on the case page. A failed receive now rolls back that device only (no returned date without the Returned operation). |
| Vendors page | Vendor chips + period filter scope KPIs, devices sent per month (stacked by vendor), models sent, fault reasons, turnaround distribution and a comparison table (median, 9 in 10 within, top fault, top model). API `GET /api/maintenance/vendors/analytics`. |
| Glossary | Needs maintenance / At vendor / Returned · Fault · Check in · Send to vendor / Receive from vendor · Status: Ready to deploy · Device history. |

## Import the old HQ Console data

Run on the server, from the project folder, with the portal's `.env` in place. Take a database backup first.

```powershell
# 1. Look first: prints the normalised models, fault categories and anything skipped
.venv\Scripts\python tools\import_hq_console.py --source "C:\Users\mohamed.khalid\Desktop\HQ Console\database\hq-console.db" --dry-run

# 2. Optional: a CSV for Snipe-IT's asset importer (one line per serial)
.venv\Scripts\python tools\import_hq_console.py --source "...\hq-console.db" --dry-run --snipeit-csv data\hq-console-assets.csv

# 3. Import into the portal database
.venv\Scripts\python tools\import_hq_console.py --source "...\hq-console.db"

# Undo (deletes only imported rows)
.venv\Scripts\python tools\import_hq_console.py --remove
```

- Model names come from `tools/hq_console_models.csv` (raw name or Mac A-number → one model name). Edit it and re-import (`--remove` first) to change a name. Please check the Mac rows: they were mapped from the A-number.
- Faults are mapped to the governed categories (مفصلة / تقفيل / housing → Hinge / body, Fan → Overheating, …); the original text is kept and shown.
- A serial with two open visits keeps only the newest one open (the older one is reported as skipped).
- After editing the model CSV, `python tools/import_hq_console.py --source "...\hq-console.db" --update-models` renames the already imported rows in place (no delete, vendor work typed since is kept). Model names carry no maker word ("Latitude 5440"), like Snipe-IT (D-89).
- Old deliveries become completed handovers: `python tools/import_hq_console_deliveries.py --source "...\hq-console.db" --dry-run`, then without `--dry-run`; `--remove` deletes only them (D-90).
- Mock prices for the spend charts: `python tools/seed_mock_costs.py` (dry run), `--apply`, `--remove` (clears only `cost_is_mock` rows). Real prices are typed when a device is received from the vendor (D-91).
- Imported cases have no Snipe-IT link, so "Set Maintenance" / "Ready to deploy" will fail on them until the device exists in Snipe-IT.

## Verified

- `pytest` (excluding the Playwright clipboard suite): 697 passed; the 2 remaining failures were already failing on the base commit (`test_device_history_cards_and_print_action` – PDF printing message text; `test_committed_visuals_match_generator`).
- Screens checked in light and dark at 1440 px with the real HQ Console data imported (107 visits, 97 devices).
