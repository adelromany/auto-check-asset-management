"""Import maintenance history from the old HQ Console (SQLite) into HQ Portal.

The old console kept free text (the same device written several ways, faults
mixed Arabic/English). This tool normalises it and writes portal maintenance
cases. It never talks to Snipe-IT; it can write a CSV for the Snipe-IT asset
importer instead (``--snipeit-csv``).

    python tools/import_hq_console.py --source "C:\\...\\HQ Console\\database\\hq-console.db" --dry-run
    python tools/import_hq_console.py --source ... --snipeit-csv data/hq-console-assets.csv
    python tools/import_hq_console.py --source ...            # writes to DATABASE_URL

Re-running is safe: every row carries ``ticket_ref = hqc:<table>:<id>`` and is
skipped when that reference already exists. Model names come from
``tools/hq_console_models.csv`` (edit it, then re-run on an empty portal or
use ``--update-models``). ``--update-models`` rewrites ``device_model`` of the
already imported rows in place (vendor work typed since is kept).
``--remove`` deletes only imported rows.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import shutil
import sqlite3
import sys
import tempfile
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

MODEL_MAP_PATH = Path(__file__).with_name("hq_console_models.csv")
SOURCE_TAG = "hqc"
IMPORT_ACTOR = "hq-console-import"
IMPORT_REASON = "Imported from HQ Console"

# Keyword -> governed diagnosis category. The earliest keyword in the text
# decides the category; the full original text is kept as the reason.
FAULT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("مفصلة", "Hinge / body"),
    ("تقفيل", "Hinge / body"),
    ("housing", "Hinge / body"),
    ("broken", "Hinge / body"),
    ("keyboard", "Keyboard"),
    ("screen", "Screen"),
    ("battery", "Battery"),
    ("no power", "Won't power on"),
    ("socket charger", "Charger / power"),
    ("charge", "Charger / power"),
    ("power", "Charger / power"),
    ("fan", "Overheating"),
    ("motherboard", "Motherboard"),
    ("hdmi", "Ports"),
    ("bios", "BIOS / boot"),
    ("boot", "BIOS / boot"),
    ("wi-fi", "Network"),
    ("wifi", "Network"),
    ("apple id", "OS / software"),
    ("قطع غيار", "Other"),
)
EMPTY_FAULTS = {"", "nothing", "none", "-"}


@dataclass
class SourceRow:
    ref: str
    serial: str
    raw_model: str
    company: str
    fault_text: str
    vendor: str | None
    sent: date | None
    returned: date | None
    created: datetime | None
    kind: str  # "win" or "mac"


@dataclass
class Plan:
    rows: list[dict] = field(default_factory=list)
    unknown_models: Counter = field(default_factory=Counter)
    skipped: list[str] = field(default_factory=list)


def classify_fault(text: str) -> str | None:
    cleaned = (text or "").strip()
    if cleaned.casefold() in EMPTY_FAULTS:
        return None
    lowered = cleaned.casefold()
    best: tuple[int, str] | None = None
    for keyword, category in FAULT_KEYWORDS:
        position = lowered.find(keyword.casefold())
        if position >= 0 and (best is None or position < best[0]):
            best = (position, category)
    return best[1] if best else "Other"


def load_model_map(path: Path = MODEL_MAP_PATH) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["raw"].strip().casefold(): row for row in csv.DictReader(handle)}


def normalise_model(raw: str, mac_number: str | None, mapping: dict) -> tuple[str, dict | None]:
    for key in (mac_number, raw):
        if key and key.strip().casefold() in mapping:
            entry = mapping[key.strip().casefold()]
            return entry["model"], entry
    return " ".join((raw or "Unknown").split()), None


def _date(value) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _datetime(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value)).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def read_source(path: Path) -> list[tuple[SourceRow, str | None]]:
    """Read both tables; copies the file (and its WAL) so the original stays untouched."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "source.db"
        shutil.copy2(path, copy)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(path) + suffix)
            if sidecar.exists():
                shutil.copy2(sidecar, Path(str(copy) + suffix))
        connection = sqlite3.connect(copy)
        connection.row_factory = sqlite3.Row
        try:
            result: list[tuple[SourceRow, str | None]] = []
            for row in connection.execute("SELECT * FROM win_maintenance ORDER BY id"):
                result.append((SourceRow(
                    ref=f"{SOURCE_TAG}:win:{row['id']}",
                    serial=(row["serial_number"] or "").strip(),
                    raw_model=row["device_type"] or "",
                    company=(row["company_name"] or "").strip(),
                    fault_text=(row["maintenance_reason"] or "").strip(),
                    vendor=(row["maintenance_company"] or "").strip() or None,
                    sent=_date(row["date_sent"]),
                    returned=_date(row["date_returned"]),
                    created=_datetime(row["created_at"]),
                    kind="win",
                ), None))
            for row in connection.execute("SELECT * FROM mac_maintenance ORDER BY id"):
                # In the Mac sheet "date_received" is the day the vendor got it.
                result.append((SourceRow(
                    ref=f"{SOURCE_TAG}:mac:{row['id']}",
                    serial=(row["serial_number"] or "").strip(),
                    raw_model=row["device_type"] or "",
                    company=(row["company"] or "").strip(),
                    fault_text=(row["issue_description"] or "").strip(),
                    vendor=(row["maintenance_company"] or "").strip() or None,
                    sent=_date(row["date_received"]),
                    returned=_date(row["date_returned"]),
                    created=_datetime(row["created_at"]),
                    kind="mac",
                ), (row["device_model"] or "").strip() or None))
            return result
        finally:
            connection.close()


def build_plan(source: list[tuple[SourceRow, str | None]], mapping: dict) -> Plan:
    plan = Plan()
    open_serials: set[str] = set()
    # Newest first, so only the latest open visit of a serial stays open.
    ordered = sorted(
        source,
        key=lambda item: (item[0].sent or date.min, item[0].ref),
        reverse=True,
    )
    for row, mac_number in ordered:
        if not row.serial:
            plan.skipped.append(f"{row.ref}: no serial")
            continue
        model, entry = normalise_model(row.raw_model, mac_number, mapping)
        if entry is None:
            plan.unknown_models[row.raw_model] += 1
        state = "returned" if row.returned else "at_vendor" if row.sent else "with_it"
        if state != "returned":
            key = row.serial.casefold()
            if key in open_serials:
                plan.skipped.append(f"{row.ref}: {row.serial} already has a newer open visit")
                continue
            open_serials.add(key)
        category = classify_fault(row.fault_text)
        plan.rows.append({
            "ref": row.ref,
            "serial": row.serial,
            "model": model,
            "manufacturer": entry["manufacturer"] if entry else "",
            "category_name": entry["category"] if entry else "Laptop",
            "raw_model": row.raw_model,
            "company": row.company or None,
            "vendor": row.vendor,
            "fault_category": category,
            "fault_text": row.fault_text if row.fault_text.casefold() not in EMPTY_FAULTS else None,
            "sent": row.sent,
            "returned": row.returned,
            "created": row.created,
            "state": state,
        })
    plan.rows.sort(key=lambda item: item["ref"])
    return plan


def write_snipeit_csv(plan: Plan, path: Path) -> int:
    """One line per serial, in the column names of Snipe-IT's asset importer."""
    seen: dict[str, dict] = {}
    for row in sorted(plan.rows, key=lambda item: item["sent"] or date.min):
        seen[row["serial"].casefold()] = row
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Serial Number", "Item Name", "Model Name", "Manufacturer", "Category", "Company", "Status"])
        for row in seen.values():
            status = "Maintenance" if row["state"] != "returned" else "Ready to deploy"
            writer.writerow([row["serial"], row["model"], row["model"], row["manufacturer"],
                             row["category_name"], row["company"] or "", status])
    return len(seen)


async def write_portal(plan: Plan, database_url: str) -> tuple[int, int]:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.db.models.handover import Event, Handover, HandoverStage
    from app.db.models.maintenance import MaintenanceInfo
    from app.domain.catalog import MAINTENANCE_OPERATIONS
    from app.domain.stages import StageStatus
    from app.repositories.maintenance import MaintenanceRepository

    engine = create_async_engine(database_url)
    sessions = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    created = existing = 0
    try:
        async with sessions() as session:
            refs = set((await session.execute(
                select(Handover.ticket_ref).where(Handover.ticket_ref.like(f"{SOURCE_TAG}:%"))
            )).scalars().all())
            repo = MaintenanceRepository(session)
            await repo.seed_defaults()
            for row in plan.rows:
                if row["ref"] in refs:
                    existing += 1
                    continue
                vendor = await repo.ensure_vendor(row["vendor"]) if row["vendor"] else None
                if row["fault_category"]:
                    await repo.ensure_diagnosis_category(row["fault_category"])
                start = row["sent"] or (row["created"].date() if row["created"] else date.today())
                stamp = datetime.combine(start, time(9, 0), tzinfo=timezone.utc)
                handover = Handover(
                    id=uuid.uuid4(), ticket_ref=row["ref"], kind="maintenance",
                    # A returned visit is closed; inserting it as open would
                    # collide with the serial's other visits on the unique index.
                    status="completed" if row["state"] == "returned" else "in_progress",
                    maintenance_state=row["state"], engineer_email=IMPORT_ACTOR,
                    engineer_name="HQ Console import", device_serial=row["serial"],
                    device_company=row["company"], device_model=row["model"],
                    device_category=row["category_name"], created_at=stamp, updated_at=stamp,
                )
                session.add(handover)
                info = MaintenanceInfo(
                    handover_id=handover.id, received_date=start,
                    diagnosis_category=row["fault_category"], reason_text=row["fault_text"],
                    destination_id=vendor.id if vendor else None,
                    sent_date=row["sent"], returned_date=row["returned"],
                )
                session.add(info)

                # Every maintenance operation gets a row (pending by default),
                # exactly like a case created in the portal, so the normal
                # actions (send, receive, statuses) work on imported cases.
                states: dict[str, tuple[str, str | None]] = {
                    operation.value: (StageStatus.PENDING.value, None)
                    for operation in MAINTENANCE_OPERATIONS
                }
                states["received"] = (StageStatus.PASSED.value, None)
                if row["fault_category"]:
                    states["diagnosis"] = (StageStatus.PASSED.value, None)
                elif row["returned"]:
                    states["diagnosis"] = (StageStatus.NOT_DONE.value, IMPORT_REASON)
                if row["sent"]:
                    states["sent_out"] = (StageStatus.PASSED.value, None)
                if row["returned"]:
                    states["returned"] = (StageStatus.PASSED.value, None)
                    for name in ("snipeit_status", "taken_back", "ready_status"):
                        states[name] = (StageStatus.NOT_DONE.value, IMPORT_REASON)
                for name, (status, reason) in states.items():
                    session.add(HandoverStage(
                        handover_id=handover.id, stage=name, status=status, reason=reason,
                        detail={"source": "hq-console", "ref": row["ref"]}, actor=IMPORT_ACTOR,
                    ))
                session.add(Event(
                    handover_id=handover.id, actor=IMPORT_ACTOR, type="imported",
                    detail={"source": "hq-console", "ref": row["ref"], "raw_model": row["raw_model"]},
                ))
                await session.flush()
                created += 1
            await session.commit()
    finally:
        await engine.dispose()
    return created, existing


async def update_models(plan: Plan, database_url: str) -> tuple[int, int]:
    """Re-apply the CSV model names to imported rows; returns (changed, unchanged)."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(database_url)
    changed = unchanged = 0
    try:
        async with engine.begin() as connection:
            for row in plan.rows:
                found = (await connection.execute(
                    text("SELECT id, device_model, device_category FROM handovers WHERE ticket_ref = :ref"),
                    {"ref": row["ref"]},
                )).first()
                if found is None:
                    continue
                if found[1] == row["model"] and found[2] == row["category_name"]:
                    unchanged += 1
                    continue
                await connection.execute(
                    text("UPDATE handovers SET device_model = :model, device_category = :category WHERE id = :id"),
                    {"model": row["model"], "category": row["category_name"], "id": found[0]},
                )
                changed += 1
    finally:
        await engine.dispose()
    return changed, unchanged


async def remove_imported(database_url: str) -> int:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            ids = [r[0] for r in (await connection.execute(
                text("SELECT id FROM handovers WHERE ticket_ref LIKE :tag AND kind = 'maintenance'"),
                {"tag": f"{SOURCE_TAG}:%"},
            )).all()]
            for table in ("handover_stages", "events", "documents", "agent_reports", "maintenance_info"):
                for value in ids:
                    await connection.execute(
                        text(f"DELETE FROM {table} WHERE handover_id = :id"), {"id": value}
                    )
            for value in ids:
                await connection.execute(text("DELETE FROM handovers WHERE id = :id"), {"id": value})
            return len(ids)
    finally:
        await engine.dispose()


def report(plan: Plan) -> None:
    states = Counter(row["state"] for row in plan.rows)
    print(f"Rows to import: {len(plan.rows)}  ({dict(states)})")
    print("Models after normalising:")
    for name, count in Counter(row["model"] for row in plan.rows).most_common():
        print(f"  {count:4d}  {name}")
    print("Fault categories:")
    for name, count in Counter(row["fault_category"] or "Not set" for row in plan.rows).most_common():
        print(f"  {count:4d}  {name}")
    print("Vendors:", dict(Counter(row["vendor"] or "No vendor" for row in plan.rows)))
    if plan.unknown_models:
        print("Models NOT in hq_console_models.csv (kept as written):")
        for name, count in plan.unknown_models.items():
            print(f"  {count:4d}  {name}")
    for line in plan.skipped:
        print("Skipped:", line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, help="Path to the HQ Console hq-console.db")
    parser.add_argument("--database-url", default=None, help="Portal DATABASE_URL (default: app config)")
    parser.add_argument("--dry-run", action="store_true", help="Only print what would be imported")
    parser.add_argument("--snipeit-csv", type=Path, help="Also write a Snipe-IT asset import CSV here")
    parser.add_argument("--update-models", action="store_true",
                        help="Re-read the model CSV and update device_model of imported rows in place")
    parser.add_argument("--remove", action="store_true", help="Delete previously imported rows")
    args = parser.parse_args(argv)

    if os.getenv("APP_ENV", "").strip().lower() == "production" and not args.dry_run:
        print("Note: APP_ENV=production. Take a database backup before importing.")
    from app import config

    url = args.database_url or config.DATABASE_URL
    if args.remove:
        print(f"Removed {asyncio.run(remove_imported(url))} imported cases.")
        return 0
    if not args.source or not args.source.exists():
        parser.error("--source must point to an existing hq-console.db")
    plan = build_plan(read_source(args.source), load_model_map())
    report(plan)
    if args.snipeit_csv:
        print(f"Snipe-IT CSV: {write_snipeit_csv(plan, args.snipeit_csv)} devices -> {args.snipeit_csv}")
    if args.update_models:
        if args.dry_run:
            return 0
        changed, unchanged = asyncio.run(update_models(plan, url))
        print(f"Updated {changed} imported cases ({unchanged} already had the right model).")
        return 0
    if args.dry_run:
        return 0
    created, existing = asyncio.run(write_portal(plan, url))
    print(f"Imported {created} cases ({existing} were already imported).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
