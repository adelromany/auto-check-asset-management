"""The HQ Console importer: model normalisation, fault mapping and planning."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from tools.import_hq_console import (
    build_plan,
    classify_fault,
    load_model_map,
    normalise_model,
    read_source,
    write_snipeit_csv,
)


def test_fault_text_maps_to_the_earliest_governed_category() -> None:
    assert classify_fault("مفصلة - Keyboard") == "Hinge / body"
    assert classify_fault("Keyboard - مفصلة") == "Keyboard"
    assert classify_fault("No Power - No Screen Show") == "Won't power on"
    assert classify_fault("socket charger") == "Charger / power"
    assert classify_fault("Locked / Bios Password") == "BIOS / boot"
    assert classify_fault("Nothing") is None
    assert classify_fault("") is None
    assert classify_fault("something new") == "Other"


def test_models_written_differently_become_one_name() -> None:
    mapping = load_model_map()
    assert normalise_model("Dell latitude 5440", None, mapping)[0] == "Latitude 5440"
    assert normalise_model("Latitude 5440", None, mapping)[0] == "Latitude 5440"
    assert normalise_model("HP ZBOOK FIREFLY 15 G7", None, mapping)[0] == "ZBook Firefly 15 G7"
    # Mac rows are matched by their A-number first.
    assert normalise_model("Mac Pro M1", "A2442", mapping)[0] == "MacBook Pro 14 M1 Pro (A2442)"
    name, entry = normalise_model("Brand  New   Laptop", None, mapping)
    assert name == "Brand New Laptop" and entry is None


def _source(tmp_path: Path) -> Path:
    path = tmp_path / "hq-console.db"
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE win_maintenance (id INTEGER PRIMARY KEY, serial_number TEXT, device_type TEXT,
          maintenance_reason TEXT, status TEXT, date_sent TEXT, date_returned TEXT,
          turnaround_days INTEGER, company_name TEXT, created_at TEXT, updated_at TEXT,
          maintenance_company TEXT);
        CREATE TABLE mac_maintenance (id INTEGER PRIMARY KEY, device_type TEXT, device_model TEXT,
          serial_number TEXT, company TEXT, issue_description TEXT, status TEXT, date_received TEXT,
          date_returned TEXT, maintenance_company TEXT, created_at TEXT, updated_at TEXT);
        INSERT INTO win_maintenance VALUES
          (1,'AAA','Latitude 3520','مفصلة','Maintenance Completed','2026-08-01','2026-08-10',9,'B.tech','2026-08-01',NULL,'Power'),
          (2,'AAA','Latitude 3520 Core i7','Keyboard','In Maintenance','2026-09-01',NULL,NULL,'B.tech','2026-09-01',NULL,'Power'),
          (3,'BBB','Dell latitude 5440','','In Maintenance','2026-09-02',NULL,NULL,'Mylo','2026-09-02',NULL,'Power'),
          (4,'BBB','Latitude 5440','Screen','In Maintenance','2026-09-05',NULL,NULL,'Mylo','2026-09-05',NULL,'Power');
        INSERT INTO mac_maintenance VALUES
          (7,'Mac Air M1','A2337','CCC','Nexta','Screen Defected','Needs Maintenance',NULL,NULL,NULL,'2026-09-21',NULL);
        """
    )
    db.commit()
    db.close()
    return path


def test_plan_keeps_one_open_visit_per_serial(tmp_path: Path) -> None:
    plan = build_plan(read_source(_source(tmp_path)), load_model_map())
    by_ref = {row["ref"]: row for row in plan.rows}
    assert by_ref["hqc:win:1"]["state"] == "returned"
    assert by_ref["hqc:win:2"]["state"] == "at_vendor"
    assert by_ref["hqc:win:2"]["model"] == "Latitude 3520"
    # BBB has two open visits; only the newest one is imported.
    assert "hqc:win:4" in by_ref and "hqc:win:3" not in by_ref
    assert any("hqc:win:3" in line for line in plan.skipped)
    mac = by_ref["hqc:mac:7"]
    assert mac["state"] == "with_it" and mac["model"] == "MacBook Air 13 M1 (A2337)"
    assert mac["fault_category"] == "Screen" and mac["fault_text"] == "Screen Defected"


def test_snipeit_csv_has_one_line_per_serial(tmp_path: Path) -> None:
    plan = build_plan(read_source(_source(tmp_path)), load_model_map())
    target = tmp_path / "assets.csv"
    assert write_snipeit_csv(plan, target) == 3
    lines = target.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("Serial Number,Item Name,Model Name")
    assert any(line.startswith("AAA,Latitude 3520") and line.endswith("Maintenance") for line in lines)


def test_update_models_rewrites_imported_rows_in_place(tmp_path: Path) -> None:
    import asyncio
    import uuid

    from sqlalchemy import create_engine, text

    from tools.import_hq_console import update_models, write_portal

    plan = build_plan(read_source(_source(tmp_path)), load_model_map())
    url = f"sqlite+aiosqlite:///{tmp_path / 'portal.db'}"
    sync = create_engine(f"sqlite:///{tmp_path / 'portal.db'}")
    from app.db.base import Base
    import app.db.models  # noqa: F401

    Base.metadata.create_all(sync)
    asyncio.run(write_portal(plan, url))
    with sync.begin() as connection:
        connection.execute(text("UPDATE handovers SET device_model = 'Dell Latitude 3520' WHERE ticket_ref = 'hqc:win:1'"))
        connection.execute(text("UPDATE maintenance_info SET vendor_work = 'typed later' WHERE 1=1"))
    changed, _ = asyncio.run(update_models(plan, url))
    assert changed == 1
    with sync.begin() as connection:
        assert connection.execute(text("SELECT device_model FROM handovers WHERE ticket_ref='hqc:win:1'")).scalar() == "Latitude 3520"
        assert connection.execute(text("SELECT count(*) FROM maintenance_info WHERE vendor_work='typed later'")).scalar() == 4
    assert asyncio.run(update_models(plan, url)) == (0, 4)
