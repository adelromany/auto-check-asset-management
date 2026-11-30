"""Handover analytics (D-92): pure domain figures, the API and the 0019 backfill."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from app.domain.handover_analytics import build_analytics, hours_to_complete, maker_of
from tests.test_handovers_api import ApiHarness, api, _create  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


def _row(**values):
    base = {
        "status": "completed",
        "created_at": datetime(2026, 9, 1, 9, 0, tzinfo=timezone.utc),
        "closed_at": datetime(2026, 9, 1, 9, 0, tzinfo=timezone.utc),
        "device_serial": "S", "device_model": "Latitude 5440", "device_category": "Laptop",
        "device_company": None, "recipient_company": None, "recipient_mode": "snipeit",
        "engineer_name": "Ann", "handover_reason": None, "recipient_department": None,
        "recipient_job_title": None, "replaced_serial": None,
    }
    base.update(values)
    return base


def _utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def test_makers() -> None:
    assert [maker_of(m) for m in (
        "Latitude 5440", "Dell Pro 14", "ThinkPad T14", "EliteBook 840", "ProBook 450 G7", "ZBook Firefly",
        "MacBook Pro 14", "iPhone 15", "ASUS ProArt", "Kisonli Speakers", None,
    )] == ["Dell", "Dell", "Lenovo", "HP", "HP", "HP", "Apple", "Apple", "ASUS", "Other", "Other"]


def test_totals_groups_and_catch_alls_with_fixed_rows() -> None:
    rows = [
        _row(device_serial="A", handover_reason="new_hire", recipient_department="Tech", recipient_job_title="Dev",
             device_company="B.tech", created_at=_utc(2026, 9, 1, 8), closed_at=_utc(2026, 9, 1, 10)),   # 2 h, Tue
        _row(device_serial="B", handover_reason="replacement", replaced_serial="OLD-1", device_model="Dell Latitude 3520",
             recipient_company="Mylo", engineer_name="Bob", created_at=_utc(2026, 9, 2, 8), closed_at=_utc(2026, 9, 3, 9)),  # 25 h
        _row(device_serial="C", handover_reason="replacement", replaced_serial="old-2", device_model="MacBook Air M3",
             device_category="Laptop"),  # imported: created == closed
        _row(device_serial="D", status="ready", recipient_mode="none", device_model="Kisonli Speakers",
             device_category="Accessory", closed_at=None),
        _row(device_serial="E", status="in_progress", recipient_mode="pending_user", closed_at=None, device_model=""),
    ]
    out = build_analytics(
        rows, today=date(2026, 11, 30), months=3,
        device_models={"old-1": "Dell Latitude 5420", "old-2": ""},
        maintenance_serials={"old-1"},
    )
    totals = out["totals"]
    assert totals["handovers"] == 5 and totals["completed"] == 3 and totals["ready_devices"] == 1
    assert totals["not_complete"] == 1 and totals["completion_rate"] == 60.0
    assert totals["timed_cases"] == 2 and totals["median_hours_to_complete"] == 13.5
    assert totals["replacements"] == 2 and totals["replacements_share"] == 40.0
    assert out["months"] == ["2026-09", "2026-10", "2026-11"]
    assert {s["key"]: s["counts"] for s in out["monthly"]} == {
        "new_hire": [1, 0, 0], "replacement": [2, 0, 0],
    }
    assert out["by_reason"] == [
        {"name": "Replacement", "count": 2}, {"name": "New hire", "count": 1}, {"name": "Not set", "count": 2},
    ]
    assert sum(item["count"] for item in out["by_reason"]) == totals["handovers"]
    assert {"name": "Unknown", "count": 1} in out["by_model"]
    assert {"name": "Latitude 3520", "count": 1} in out["by_model"]
    assert {i["name"]: i["count"] for i in out["by_maker"]} == {"Dell": 2, "Apple": 1, "Other": 2}
    assert out["by_category"] == [{"name": "Laptop", "count": 4}, {"name": "Accessory", "count": 1}]
    assert out["by_department"] == [{"name": "Tech", "count": 1}, {"name": "Not set", "count": 4}]
    assert out["by_company"] == [{"name": "B.tech", "count": 1}, {"name": "Mylo", "count": 1}, {"name": "Not set", "count": 3}]
    assert out["by_engineer"] == [{"name": "Ann", "count": 2}, {"name": "Bob", "count": 1}]
    assert out["by_type"] == [
        {"name": "Device + user", "count": 3}, {"name": "Device only", "count": 1}, {"name": "User not ready", "count": 1},
    ]
    assert [i["count"] for i in out["by_weekday"]] == [0, 0, 0, 4, 0, 1, 0]  # Sat..Fri: four on Tue 1 Sep, one on Thu 3 Sep
    assert [b["count"] for b in out["time_to_complete"]] == [0, 1, 0, 1, 0]
    rep = out["replacements"]
    assert rep["count"] == 2 and rep["with_serial"] == 2 and rep["with_maintenance"] == 1
    assert {i["name"]: i["count"] for i in rep["models"]} == {"Latitude 5420": 1, "Unknown": 1}


def test_imported_rows_have_no_duration() -> None:
    assert hours_to_complete(_row()) is None
    assert hours_to_complete(_row(status="in_progress")) is None
    assert build_analytics([_row()], today=date(2026, 11, 30))["totals"]["median_hours_to_complete"] is None


def test_top_eight_then_other() -> None:
    rows = [_row(device_model=f"Latitude {5000 + n}") for n in range(10)]
    models = build_analytics(rows, today=date(2026, 11, 30))["by_model"]
    assert len(models) == 9 and models[-1] == {"name": "Other", "count": 2}


def test_empty_input_is_all_zero() -> None:
    out = build_analytics([], today=date(2026, 11, 30), months=2)
    assert out["totals"]["handovers"] == 0 and out["totals"]["avg_per_month"] is None
    assert out["by_reason"] == [] and out["monthly"] == []


async def test_api_stores_reason_and_serves_matching_analytics(api: ApiHarness) -> None:
    created = await _create(api, serial="SN-HA-1", handover_reason="replacement", replaced_serial=" OLD-9 ")
    assert created["handover_reason"] == "replacement" and created["replaced_serial"] == "OLD-9"
    other = await _create(api, serial="SN-HA-2", handover_reason="new_hire", replaced_serial="IGNORED")
    assert other["replaced_serial"] is None

    edited = await api.client.post(
        f"/api/handovers/{other['id']}/details",
        json={"recipient_department": " Tech  Ops ", "recipient_job_title": "Engineer"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["recipient_department"] == "Tech Ops" and edited.json()["handover_reason"] == "new_hire"
    bad = await api.client.post(f"/api/handovers/{other['id']}/details", json={"handover_reason": "nope"})
    assert bad.status_code == 422

    result = await api.client.get("/api/dashboard/handover/analytics?period=all")
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["totals"]["handovers"] == 2 and body["totals"]["completed"] == 0
    assert {i["name"]: i["count"] for i in body["by_reason"]} == {"Replacement": 1, "New hire": 1}
    assert body["by_department"][0] == {"name": "Tech Ops", "count": 1}
    assert body["replacements"]["count"] == 1 and body["replacements"]["models"] == [{"name": "Unknown", "count": 1}]

    tiles = (await api.client.get("/api/dashboard/handover?period=all")).json()["tiles"]
    assert body["totals"]["completed"] == tiles["complete"]
    assert sum(i["count"] for i in body["by_reason"]) == body["totals"]["handovers"]

    assert (await api.client.get("/api/dashboard/handover/analytics?period=bad")).status_code == 422
    scoped = (await api.client.get("/api/dashboard/handover/analytics?period=7d&company=Nobody")).json()
    assert scoped["totals"]["handovers"] == 0


def test_migration_0019_backfills_reason_fields_from_imported_events(tmp_path: Path) -> None:
    db = tmp_path / "reason.db"
    env = dict(os.environ, DATABASE_URL=f"sqlite+aiosqlite:///{db.as_posix()}")

    def alembic(*args: str) -> None:
        subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env, check=True, capture_output=True, timeout=120)

    alembic("upgrade", "0018_maintenance_cost_amounts")
    ids = [uuid.uuid4().hex for _ in range(3)]
    with sqlite3.connect(db) as c:
        for index, handover_id in enumerate(ids):
            c.execute(
                "INSERT INTO handovers (id, kind, status, engineer_email, engineer_name, device_serial, created_at, updated_at) "
                "VALUES (?, 'handover', 'completed', 'x@y.z', '', ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (handover_id, f"SN-{index}"),
            )
        details = [
            {"source": "hq-console", "delivery_type": "Replacement", "department": "Tech", "job_title": "Dev", "old_serial": "OLD"},
            {"source": "hq-console", "delivery_type": "New Hire"},
            {"source": "other", "delivery_type": "Intern"},
        ]
        for handover_id, detail in zip(ids, details):
            c.execute("INSERT INTO events (id, handover_id, actor, type, detail) VALUES (?, ?, 'a', 'imported', ?)",
                      (uuid.uuid4().hex, handover_id, json.dumps(detail)))
    alembic("upgrade", "0019_handover_reason_fields")
    with sqlite3.connect(db) as c:
        rows = c.execute(
            "SELECT device_serial, handover_reason, recipient_department, recipient_job_title, replaced_serial "
            "FROM handovers ORDER BY device_serial"
        ).fetchall()
    assert rows == [("SN-0", "replacement", "Tech", "Dev", "OLD"), ("SN-1", "new_hire", None, None, None), ("SN-2", None, None, None, None)]
    alembic("downgrade", "0018_maintenance_cost_amounts")
