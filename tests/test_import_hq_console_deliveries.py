"""The HQ Console deliveries importer: old deliveries become completed handovers."""

from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tools.import_hq_console import load_model_map
from tools.import_hq_console_deliveries import (
    build_plan,
    read_source,
    remove_imported,
    write_portal,
)


def _source(tmp_path: Path) -> Path:
    path = tmp_path / "hq-console.db"
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE deliveries (id INTEGER PRIMARY KEY, delivery_type TEXT NOT NULL, date TEXT NOT NULL,
          employee_name TEXT NOT NULL, emp_code TEXT, job_title TEXT, department TEXT, device_type TEXT,
          serial_number TEXT, old_serial TEXT, new_serial TEXT, delivered_by TEXT, notes TEXT,
          created_at TEXT, updated_at TEXT);
        INSERT INTO deliveries VALUES
          (1,'New Hire','2026-07-02','Mina Barsoum','30949','Engineer','Tech','Dell latitude 5440','SN-1',NULL,NULL,'Adel R Farid','box',NULL,NULL),
          (2,'Replacement','2026-06-24','Reda Mohamed','31821','Controller','Finance','Latitude 3520 I7','SN-2','OLD-2','SN-2',NULL,NULL,NULL,NULL),
          (3,'General','2026-08-01','No Serial','1',NULL,NULL,'iPhone 11','  ',NULL,NULL,'X',NULL,NULL,NULL),
          (4,'Replacement','2026-09-03','Mina Barsoum','30949','Engineer','Tech','Brand New Laptop','SN-1',NULL,NULL,'Adel R Farid',NULL,NULL,NULL);
        """
    )
    db.commit()
    db.close()
    return path


def test_plan_normalises_models_and_skips_rows_without_a_serial(tmp_path: Path) -> None:
    plan = build_plan(read_source(_source(tmp_path)), load_model_map())
    assert [r["ref"] for r in plan.rows] == ["hqc:delivery:2", "hqc:delivery:1", "hqc:delivery:4"]
    models = {r["ref"]: r["model"] for r in plan.rows}
    assert models["hqc:delivery:1"] == "Latitude 5440"
    assert models["hqc:delivery:2"] == "Latitude 3520"
    assert models["hqc:delivery:4"] == "Brand New Laptop"
    assert plan.unknown_models == {"Brand New Laptop": 1}
    assert len(plan.skipped) == 1 and "hqc:delivery:3" in plan.skipped[0]


def test_import_makes_complete_handovers_idempotently_and_removes_cleanly(tmp_path: Path) -> None:
    import app.db.models  # noqa: F401
    from app.db.base import Base
    from app.routers.http_errors import handover_detail
    from app.services.handovers import HandoverService

    sync = create_engine(f"sqlite:///{tmp_path / 'portal.db'}")
    Base.metadata.create_all(sync)
    url = f"sqlite+aiosqlite:///{tmp_path / 'portal.db'}"
    plan = build_plan(read_source(_source(tmp_path)), load_model_map())

    assert asyncio.run(write_portal(plan, url)) == (3, 0)
    assert asyncio.run(write_portal(plan, url)) == (0, 3)

    with sync.connect() as c:
        rows = c.execute(text("SELECT status, kind, recipient_mode, device_model, closed_at, created_at, engineer_name, recipient_snipeit_name, recipient_employee_code "
                              "FROM handovers ORDER BY ticket_ref")).all()
        assert {r[0] for r in rows} == {"completed"} and {r[1] for r in rows} == {"handover"}
        assert rows[0][3] == "Latitude 5440" and rows[0][6] == "Adel R Farid"
        assert rows[0][7] == "Mina Barsoum" and rows[0][8] == "30949" and rows[0][2] == "snipeit"
        assert rows[1][6] == "HQ Console import"  # no delivered_by
        assert str(rows[1][5]).startswith("2026-06-24 09:00")
        facts = c.execute(text("SELECT ticket_ref, handover_reason, recipient_department, recipient_job_title, replaced_serial "
                               "FROM handovers ORDER BY ticket_ref")).all()
        assert facts[0] == ("hqc:delivery:1", "new_hire", "Tech", "Engineer", None)
        assert facts[1] == ("hqc:delivery:2", "replacement", "Finance", "Controller", "OLD-2")
        assert facts[2][1] == "replacement"
        detail = c.execute(text("SELECT detail FROM events WHERE type='imported' ORDER BY id LIMIT 1")).scalar()
        assert "New Hire" in detail or "Replacement" in detail

    async def outcomes() -> list[tuple[str, str, int]]:
        engine = create_async_engine(url)
        sessions = async_sessionmaker(bind=engine, expire_on_commit=False)
        result = []
        async with sessions() as session:
            service = HandoverService(session)
            for ref in ("hqc:delivery:1", "hqc:delivery:2", "hqc:delivery:4"):
                row = (await session.execute(text("SELECT id FROM handovers WHERE ticket_ref=:r"), {"r": ref})).scalar()
                import uuid

                view = await service.view(await service.get(uuid.UUID(str(row)), with_details=True))
                body = handover_detail(view)
                result.append((body.outcome, body.status, len(body.missing)))
        await engine.dispose()
        return result

    assert asyncio.run(outcomes()) == [("complete", "completed", 0)] * 3

    assert asyncio.run(remove_imported(url)) == 3
    with sync.connect() as c:
        for table in ("handovers", "handover_stages", "events"):
            assert c.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0
