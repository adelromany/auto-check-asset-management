"""Maintenance prices: VAT, receive/edit API, analytics figures, mock tool."""

from __future__ import annotations

import asyncio
import uuid
from datetime import date
from decimal import Decimal

from app.domain.maintenance_analytics import vendor_analytics
from app.domain.maintenance_costs import after_tax
from tests.test_handovers_api import ApiHarness, api  # noqa: F401
from tests.test_maintenance_analytics import _case, _send, _vendor
from tools.seed_mock_costs import mock_price


def test_after_tax_rounds_to_two_decimals() -> None:
    assert after_tax(Decimal("1000"), "0.14") == Decimal("1140.00")
    assert after_tax(Decimal("333.33"), "0.14") == Decimal("380.00")
    assert after_tax(0, "0.14") == Decimal("0.00")


def _row(serial, *, vid, vendor, sent, returned, before=None, model="Latitude 5440",
         fault="Screen", mock=False, rate="0.14"):
    return {
        "case_id": uuid.uuid4(), "serial": serial, "model": model, "company": "C",
        "vendor_id": vid, "vendor": vendor, "reason": fault, "diagnosis_category": fault,
        "vendor_work": None, "sent_date": sent, "returned_date": returned,
        "cost_before_tax": None if before is None else Decimal(before),
        "cost_after_tax": None if before is None else after_tax(before, rate),
        "cost_is_mock": mock,
    }


def test_cost_figures_follow_period_vendor_and_return_month() -> None:
    rows = [
        _row("A", vid=1, vendor="V1", sent=date(2026, 1, 5), returned=date(2026, 1, 9), before="1000"),
        _row("B", vid=1, vendor="V1", sent=date(2026, 1, 6), returned=date(2026, 2, 2), before="2000",
             fault="Keyboard", model="Dell Latitude 5440", mock=True),
        _row("C", vid=2, vendor="V2", sent=date(2026, 2, 1), returned=date(2026, 2, 3), before="500",
             fault="Battery", model="MacBook Pro 14 M3 Pro (A2992)"),
        _row("D", vid=2, vendor="V2", sent=date(2026, 2, 1), returned=date(2026, 2, 5)),  # no price
        _row("OLD", vid=1, vendor="V1", sent=date(2024, 1, 5), returned=date(2024, 1, 9), before="9999"),
    ]
    vendors = [{"id": 1, "name": "V1"}, {"id": 2, "name": "V2"}]
    data = vendor_analytics(rows, vendors=vendors, today=date(2026, 2, 28), months=3)
    costs = data["costs"]
    assert data["months"] == ["2025-12", "2026-01", "2026-02"]
    assert costs["total_before_tax"] == 3500.0
    assert costs["total_after_tax"] == 3990.0
    assert costs["priced_devices"] == 3
    assert costs["avg_after_tax_per_device"] == 1330.0
    assert costs["has_mock"] is True
    assert costs["monthly_after_tax"] == [0.0, 1140.0, 2850.0]
    assert costs["by_vendor"] == [
        {"name": "V1", "total": 3420.0, "avg": 1710.0},
        {"name": "V2", "total": 570.0, "avg": 570.0},
    ]
    assert costs["by_fault"][0] == {"name": "Keyboard", "total": 2280.0, "avg": 2280.0}
    # Dell Latitude 5440 and Latitude 5440 are one model.
    assert costs["by_model"][0] == {"name": "Latitude 5440", "total": 3420.0, "avg": 1710.0}
    per_vendor = {item["name"]: item for item in data["per_vendor"]}
    assert per_vendor["V1"]["spend_after_tax"] == 3420.0 and per_vendor["V1"]["avg_after_tax"] == 1710.0

    scoped = vendor_analytics(rows, vendors=vendors, today=date(2026, 2, 28), months=3, vendor_id=2)
    assert scoped["costs"]["total_after_tax"] == 570.0
    assert scoped["costs"]["has_mock"] is False


def test_by_model_keeps_the_top_six_and_folds_the_rest() -> None:
    rows = [
        _row(f"S{n}", vid=1, vendor="V", sent=date(2026, 1, 5), returned=date(2026, 1, 9),
             before=str(100 * (n + 1)), model=f"Model {n}")
        for n in range(8)
    ]
    costs = vendor_analytics(rows, vendors=[{"id": 1, "name": "V"}], today=date(2026, 1, 31))["costs"]
    assert len(costs["by_model"]) == 7
    assert costs["by_model"][-1]["name"] == "Other"
    assert sum(item["total"] for item in costs["by_model"]) == costs["total_after_tax"]


def test_no_prices_gives_empty_figures() -> None:
    rows = [_row("A", vid=1, vendor="V", sent=date(2026, 1, 5), returned=date(2026, 1, 9))]
    costs = vendor_analytics(rows, vendors=[{"id": 1, "name": "V"}], today=date(2026, 1, 31))["costs"]
    assert costs["priced_devices"] == 0 and costs["avg_after_tax_per_device"] is None
    assert costs["by_vendor"] == [] and costs["has_mock"] is False


def test_mock_price_is_deterministic_banded_and_rounded() -> None:
    first = mock_price("ABC123", "Screen", "Latitude 5440", "2026-01-01")
    assert first == mock_price("abc123", "Screen", "Latitude 5440", "2026-01-01")
    assert Decimal(2500) <= first <= Decimal(6500) and first % 50 == 0
    mac = mock_price("ABC123", "Screen", "MacBook Pro 14 M3 Pro (A2992)", "2026-01-01")
    assert mac >= Decimal(2500) * Decimal("1.8") - 50 and mac % 50 == 0
    assert Decimal(400) <= mock_price("X1", "Charger / power", "Latitude", "") <= Decimal(1200)
    assert Decimal(700) <= mock_price("X1", None, "Latitude", "") <= Decimal(2000)


async def test_receive_stores_price_and_vat_and_can_edit(api: ApiHarness) -> None:
    vendor_id = await _vendor(api, "Price Vendor")
    first, second = await _case(api, "SN-10"), await _case(api, "SN-11")
    await _send(api, [first, second], vendor_id, date.today())
    received = await api.client.post(
        "/api/maintenance/batches/receive",
        json={
            "case_ids": [first, second], "returned_date": date.today().isoformat(),
            "cost_before_tax": {first: "1234.50"},
        },
    )
    assert received.status_code == 200, received.text
    one = (await api.client.get(f"/api/handovers/{first}")).json()["maintenance"]
    two = (await api.client.get(f"/api/handovers/{second}")).json()["maintenance"]
    assert one["cost_before_tax"] == 1234.5 and one["cost_after_tax"] == 1407.33
    assert one["cost_is_mock"] is False
    assert two["cost_before_tax"] is None and two["cost_after_tax"] is None

    edited = await api.client.post(f"/api/handovers/{second}/maintenance", json={"cost_before_tax": 1000})
    assert edited.status_code == 200, edited.text
    assert edited.json()["maintenance"]["cost_after_tax"] == 1140.0
    cleared = await api.client.post(f"/api/handovers/{second}/maintenance", json={"cost_before_tax": None})
    assert cleared.json()["maintenance"]["cost_after_tax"] is None

    analytics = (await api.client.get("/api/maintenance/vendors/analytics")).json()["costs"]
    assert analytics["priced_devices"] == 1 and analytics["total_after_tax"] == 1407.33
    cases = (await api.client.get("/api/maintenance/cases")).json()
    assert {item["serial"]: item["cost_after_tax"] for item in cases}["SN-10"] == 1407.33


async def test_prices_are_limited(api: ApiHarness) -> None:
    vendor_id = await _vendor(api, "Limit Vendor")
    case_id = await _case(api, "SN-10")
    await _send(api, [case_id], vendor_id, date.today())
    for bad in ("-1", "1000000.01"):
        response = await api.client.post(
            "/api/maintenance/batches/receive",
            json={"case_ids": [case_id], "returned_date": date.today().isoformat(),
                  "cost_before_tax": {case_id: bad}},
        )
        assert response.status_code == 422
    bad = await api.client.post(f"/api/handovers/{case_id}/maintenance", json={"cost_before_tax": -5})
    assert bad.status_code == 422


def test_seed_and_remove_touch_only_unpriced_and_mock_rows(tmp_path) -> None:
    from sqlalchemy import create_engine, text

    import app.db.models  # noqa: F401
    from app.db.base import Base
    from tools.seed_mock_costs import remove, seed

    path = tmp_path / "p.db"
    sync = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(sync)
    with sync.begin() as c:
        for n, (returned, real) in enumerate([("2026-02-01", None), ("2026-02-02", "500"), (None, None)]):
            hid = f"{n:032x}"
            c.execute(text("INSERT INTO handovers (id, kind, status, engineer_email, engineer_name, device_serial, device_model) "
                           "VALUES (:id,'maintenance','completed','e','e',:s,'Latitude 5440')"), {"id": hid, "s": f"S{n}"})
            c.execute(text("INSERT INTO maintenance_info (handover_id, returned_date, diagnosis_category, cost_before_tax, cost_after_tax, cost_is_mock) "
                           "VALUES (:id,:r,'Screen',:b,:a,0)"), {"id": hid, "r": returned, "b": real, "a": real and "570"})
    url = f"sqlite+aiosqlite:///{path}"
    count, _, _ = asyncio.run(seed(url, apply=False))
    assert count == 1
    with sync.connect() as c:
        assert c.execute(text("SELECT count(*) FROM maintenance_info WHERE cost_is_mock")).scalar() == 0
    assert asyncio.run(seed(url, apply=True))[0] == 1
    assert asyncio.run(seed(url, apply=True))[0] == 0  # idempotent
    with sync.connect() as c:
        assert c.execute(text("SELECT count(*) FROM maintenance_info WHERE cost_is_mock")).scalar() == 1
    assert asyncio.run(remove(url)) == 1
    with sync.connect() as c:
        assert c.execute(text("SELECT count(*) FROM maintenance_info WHERE cost_after_tax IS NOT NULL")).scalar() == 1  # the real one
