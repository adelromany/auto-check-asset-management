"""Import the old HQ Console deliveries as COMPLETED handovers into HQ Portal.

Each ``deliveries`` row becomes one finished handover (device given to an
employee): every handover operation is stored as passed, so the portal shows
the case as Complete. It never talks to Snipe-IT and never writes an open case.

    python tools/import_hq_console_deliveries.py --source "...\\hq-console.db" --dry-run
    python tools/import_hq_console_deliveries.py --source ...        # writes to DATABASE_URL
    python tools/import_hq_console_deliveries.py --remove            # deletes imported deliveries only

Re-running is safe: every row carries ``ticket_ref = hqc:delivery:<id>`` and is
skipped when that reference already exists. Rows without a serial are skipped
and listed. Model names come from ``tools/hq_console_models.csv`` (same file
and rules as ``tools/import_hq_console.py``).
"""

from __future__ import annotations

import argparse
import asyncio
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

from tools.import_hq_console import (  # noqa: E402
    IMPORT_ACTOR,
    SOURCE_TAG,
    load_model_map,
    normalise_model,
)

REF_PREFIX = f"{SOURCE_TAG}:delivery:"
REASONS = {"new hire": "new_hire", "replacement": "replacement", "general": "general", "intern": "intern"}


def reason_of(delivery_type: str | None) -> str | None:
    """Map the old free-text delivery type to a ``handover_reason`` value."""
    text = " ".join((delivery_type or "").split()).casefold()
    return REASONS.get(text) or ("other" if text else None)


FALLBACK_ENGINEER = "HQ Console import"


@dataclass
class Plan:
    rows: list[dict] = field(default_factory=list)
    unknown_models: Counter = field(default_factory=Counter)
    skipped: list[str] = field(default_factory=list)


def _clean(value) -> str | None:
    text = " ".join(str(value).split()) if value is not None else ""
    return text or None


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def read_source(path: Path) -> list[dict]:
    """Read ``deliveries`` from a temp copy (with its WAL); the original stays untouched."""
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
            return [dict(row) for row in connection.execute("SELECT * FROM deliveries ORDER BY id")]
        finally:
            connection.close()


def build_plan(source: list[dict], mapping: dict) -> Plan:
    plan = Plan()
    for row in sorted(source, key=lambda item: (str(item.get("date") or ""), item["id"])):
        ref = f"{REF_PREFIX}{row['id']}"
        serial = _clean(row.get("serial_number"))
        if not serial:
            plan.skipped.append(f"{ref}: no serial ({_clean(row.get('employee_name')) or 'no name'}, {row.get('date')})")
            continue
        day = _day(row.get("date"))
        if day is None:
            plan.skipped.append(f"{ref}: no valid date")
            continue
        raw_model = _clean(row.get("device_type")) or "Unknown"
        model, entry = normalise_model(raw_model, None, mapping)
        if entry is None:
            from app.domain.model_names import canonical_model

            model = canonical_model(model) or "Unknown"
            plan.unknown_models[raw_model] += 1
        plan.rows.append({
            "ref": ref,
            "serial": serial,
            "model": model,
            "category": entry["category"] if entry else "Laptop",
            "raw_model": raw_model,
            "date": day,
            "employee": _clean(row.get("employee_name")),
            "emp_code": _clean(row.get("emp_code")),
            "engineer": _clean(row.get("delivered_by")) or FALLBACK_ENGINEER,
            "extra": {
                "delivery_type": _clean(row.get("delivery_type")),
                "job_title": _clean(row.get("job_title")),
                "department": _clean(row.get("department")),
                "notes": _clean(row.get("notes")),
                "old_serial": _clean(row.get("old_serial")),
                "new_serial": _clean(row.get("new_serial")),
                "delivered_by": _clean(row.get("delivered_by")),
            },
        })
    return plan


async def write_portal(plan: Plan, database_url: str) -> tuple[int, int]:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.db.models.handover import Event, Handover, HandoverStage
    from app.domain.catalog import HANDOVER_OPERATIONS
    from app.domain.stages import StageStatus

    engine = create_async_engine(database_url)
    sessions = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    created = existing = 0
    try:
        async with sessions() as session:
            refs = set((await session.execute(
                select(Handover.ticket_ref).where(Handover.ticket_ref.like(f"{REF_PREFIX}%"))
            )).scalars().all())
            for row in plan.rows:
                if row["ref"] in refs:
                    existing += 1
                    continue
                stamp = datetime.combine(row["date"], time(9, 0), tzinfo=timezone.utc)
                handover = Handover(
                    id=uuid.uuid4(), ticket_ref=row["ref"], kind="handover",
                    # Always finished: an open row could collide with the serial's real open case.
                    status="completed", engineer_email=IMPORT_ACTOR, engineer_name=row["engineer"],
                    device_serial=row["serial"], device_model=row["model"],
                    device_category=row["category"], recipient_mode="snipeit",
                    recipient_snipeit_name=row["employee"], recipient_employee_code=row["emp_code"],
                    recipient_confirmed_by=IMPORT_ACTOR, recipient_confirmed_at=stamp,
                    handover_reason=reason_of(row["extra"]["delivery_type"]),
                    recipient_department=(row["extra"]["department"] or None) and row["extra"]["department"][:120],
                    recipient_job_title=(row["extra"]["job_title"] or None) and row["extra"]["job_title"][:160],
                    replaced_serial=(row["extra"]["old_serial"] or None) and row["extra"]["old_serial"][:100],
                    created_at=stamp, updated_at=stamp, closed_at=stamp,
                )
                session.add(handover)
                detail = {"source": "hq-console", "ref": row["ref"]}
                for operation in HANDOVER_OPERATIONS:
                    session.add(HandoverStage(
                        handover_id=handover.id, stage=operation.value,
                        status=StageStatus.PASSED.value, detail=dict(detail),
                        actor=IMPORT_ACTOR, updated_at=stamp,
                    ))
                session.add(Event(
                    handover_id=handover.id, actor=IMPORT_ACTOR, type="imported",
                    detail={**detail, "raw_model": row["raw_model"], "recipient": row["employee"],
                            "employee_code": row["emp_code"],
                            **{key: value for key, value in row["extra"].items() if value}},
                ))
                await session.flush()
                created += 1
            await session.commit()
    finally:
        await engine.dispose()
    return created, existing


async def remove_imported(database_url: str) -> int:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            ids = [r[0] for r in (await connection.execute(
                text("SELECT id FROM handovers WHERE ticket_ref LIKE :tag"), {"tag": f"{REF_PREFIX}%"}
            )).all()]
            for table in ("handover_stages", "events", "documents", "agent_reports", "maintenance_info"):
                for value in ids:
                    await connection.execute(text(f"DELETE FROM {table} WHERE handover_id = :id"), {"id": value})
            for value in ids:
                await connection.execute(text("DELETE FROM handovers WHERE id = :id"), {"id": value})
            return len(ids)
    finally:
        await engine.dispose()


def report(plan: Plan) -> None:
    print(f"Deliveries to import: {len(plan.rows)}")
    if plan.rows:
        print(f"Dates: {min(r['date'] for r in plan.rows)} .. {max(r['date'] for r in plan.rows)}")
    print("Delivery types:", dict(Counter(r["extra"]["delivery_type"] or "—" for r in plan.rows)))
    print("Models after normalising:")
    for name, count in Counter(row["model"] for row in plan.rows).most_common():
        print(f"  {count:4d}  {name}")
    if plan.unknown_models:
        print("Models NOT in hq_console_models.csv (kept as written):")
        for name, count in plan.unknown_models.items():
            print(f"  {count:4d}  {name}")
    print(f"Skipped: {len(plan.skipped)}")
    for line in plan.skipped:
        print("  Skipped:", line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, help="Path to the HQ Console hq-console.db")
    parser.add_argument("--database-url", default=None, help="Portal DATABASE_URL (default: app config)")
    parser.add_argument("--dry-run", action="store_true", help="Only print what would be imported")
    parser.add_argument("--remove", action="store_true", help="Delete previously imported deliveries")
    args = parser.parse_args(argv)

    if os.getenv("APP_ENV", "").strip().lower() == "production" and not args.dry_run:
        print("Note: APP_ENV=production. Take a database backup before importing.")
    from app import config

    url = args.database_url or config.DATABASE_URL
    if args.remove:
        print(f"Removed {asyncio.run(remove_imported(url))} imported deliveries.")
        return 0
    if not args.source or not args.source.exists():
        parser.error("--source must point to an existing hq-console.db")
    plan = build_plan(read_source(args.source), load_model_map())
    report(plan)
    if args.dry_run:
        return 0
    created, existing = asyncio.run(write_portal(plan, url))
    print(f"Imported {created} deliveries as completed handovers ({existing} were already imported).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
