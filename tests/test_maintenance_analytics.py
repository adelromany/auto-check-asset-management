"""Vendor work on return, maintenance history by day and vendor analytics."""

from __future__ import annotations

from datetime import date, timedelta

from tests.test_handovers_api import ApiHarness, api  # noqa: F401


async def _vendor(api: ApiHarness, name: str) -> int:
    response = await api.client.post("/api/maintenance/vendors", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _case(api: ApiHarness, serial: str) -> str:
    known = {asset["serial"] for asset in api.fake.assets.values()}
    if serial not in known:
        asset_id = max(api.fake.assets) + 1
        api.fake.assets[asset_id] = api.fake._asset(
            asset_id, f"A-{asset_id}", serial, assigned_to=None
        )
        api.fake.files[asset_id] = []
    response = await api.client.post("/api/maintenance/cases", json={"serial": serial})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _send(api: ApiHarness, ids: list[str], vendor_id: int, day: date) -> None:
    response = await api.client.post(
        "/api/maintenance/batches/send",
        json={"case_ids": ids, "vendor_id": vendor_id, "sent_date": day.isoformat()},
    )
    assert response.status_code == 200, response.text
    assert all(item["ok"] for item in response.json())


async def test_batch_receive_stores_vendor_work_per_device(api: ApiHarness) -> None:
    vendor_id = await _vendor(api, "Work Vendor")
    first = await _case(api, "SN-10")
    second = await _case(api, "SN-11")
    await _send(api, [first, second], vendor_id, date.today())

    received = await api.client.post(
        "/api/maintenance/batches/receive",
        json={
            "case_ids": [first, second],
            "returned_date": date.today().isoformat(),
            "vendor_work": {first: "  Replaced hinge  ", second: ""},
        },
    )
    assert received.status_code == 200, received.text

    one = (await api.client.get(f"/api/handovers/{first}")).json()
    two = (await api.client.get(f"/api/handovers/{second}")).json()
    assert one["maintenance"]["vendor_work"] == "Replaced hinge"
    assert two["maintenance"]["vendor_work"] is None


async def test_vendor_work_can_be_added_after_the_case_is_returned(api: ApiHarness) -> None:
    vendor_id = await _vendor(api, "Late Vendor")
    case_id = await _case(api, "SN-10")
    await _send(api, [case_id], vendor_id, date.today())
    await api.client.post(
        "/api/maintenance/batches/receive",
        json={"case_ids": [case_id], "returned_date": date.today().isoformat()},
    )

    saved = await api.client.post(
        f"/api/handovers/{case_id}/maintenance", json={"vendor_work": "New battery"}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["maintenance"]["vendor_work"] == "New battery"



async def test_vendor_work_is_limited_to_500_characters(api: ApiHarness) -> None:
    vendor_id = await _vendor(api, "Long Vendor")
    case_id = await _case(api, "SN-10")
    await _send(api, [case_id], vendor_id, date.today())
    response = await api.client.post(
        "/api/maintenance/batches/receive",
        json={
            "case_ids": [case_id],
            "returned_date": date.today().isoformat(),
            "vendor_work": {case_id: "x" * 501},
        },
    )
    assert response.status_code == 422


async def test_history_groups_sends_and_returns_by_day_and_vendor(api: ApiHarness) -> None:
    alpha = await _vendor(api, "Alpha Repairs")
    beta = await _vendor(api, "Beta Repairs")
    first = await _case(api, "SN-10")
    second = await _case(api, "SN-11")
    third = await _case(api, "SN-12")
    today = date.today()
    await _send(api, [first, second], alpha, today - timedelta(days=5))
    await _send(api, [third], beta, today - timedelta(days=5))
    await api.client.post(
        "/api/maintenance/batches/receive",
        json={
            "case_ids": [first],
            "returned_date": today.isoformat(),
            "vendor_work": {first: "Replaced keyboard"},
        },
    )

    response = await api.client.get("/api/maintenance/history?days=30")
    assert response.status_code == 200, response.text
    days = response.json()
    assert [d["day"] for d in days] == [today.isoformat(), (today - timedelta(days=5)).isoformat()]
    assert days[0]["returned"] == 1 and days[0]["sent"] == 0
    returned = days[0]["groups"][0]
    assert returned["kind"] == "returned" and returned["vendor"] == "Alpha Repairs"
    assert returned["items"][0]["vendor_work"] == "Replaced keyboard"
    assert returned["items"][0]["days_at_vendor"] == 5
    sent_groups = {(g["vendor"], len(g["items"])) for g in days[1]["groups"]}
    assert sent_groups == {("Alpha Repairs", 2), ("Beta Repairs", 1)}

    only_beta = (await api.client.get(f"/api/maintenance/history?days=30&vendor_id={beta}")).json()
    assert len(only_beta) == 1 and only_beta[0]["sent"] == 1

    searched = (await api.client.get("/api/maintenance/history?days=30&q=sn-11")).json()
    assert searched[0]["groups"][0]["items"][0]["serial"] == "SN-11"

    short = (await api.client.get("/api/maintenance/history?days=2")).json()
    assert [d["day"] for d in short] == [today.isoformat()]


async def test_vendor_analytics_reports_volume_models_faults_and_turnaround(api: ApiHarness) -> None:
    alpha = await _vendor(api, "Alpha Repairs")
    beta = await _vendor(api, "Beta Repairs")
    ids = [await _case(api, f"SN-1{n}") for n in range(3)]
    today = date.today()
    await _send(api, ids[:2], alpha, today - timedelta(days=10))
    await _send(api, ids[2:], beta, today)
    await api.client.post(
        "/api/maintenance/batches/receive",
        json={"case_ids": ids[:2], "returned_date": (today - timedelta(days=2)).isoformat()},
    )

    data = (await api.client.get("/api/maintenance/vendors/analytics")).json()
    assert data["totals"]["sent"] == 3
    assert data["totals"]["returned"] == 2
    assert data["totals"]["at_vendor_now"] == 1
    assert data["totals"]["median_days"] == 8
    assert len(data["months"]) == 12 and data["months"][-1] == today.strftime("%Y-%m")
    assert sum(sum(series["counts"]) for series in data["monthly"]) == 3
    assert sum(item["count"] for item in data["models"]) == 3
    assert sum(item["count"] for item in data["faults"]) == 3
    assert [b["count"] for b in data["turnaround"]][1] == 2  # 8 days -> "8–14 d"
    names = [row["name"] for row in data["per_vendor"]]
    assert names == ["Alpha Repairs", "Beta Repairs"]

    scoped = (await api.client.get(f"/api/maintenance/vendors/analytics?vendor_id={beta}")).json()
    assert scoped["totals"]["sent"] == 1
    assert scoped["totals"]["returned"] == 0
    assert len(scoped["per_vendor"]) == 2  # the comparison table keeps every vendor


async def test_failed_receive_leaves_no_return_date_or_vendor_work(api: ApiHarness) -> None:
    case_id = await _case(api, "SN-10")  # still with IT, never sent
    response = await api.client.post(
        "/api/maintenance/batches/receive",
        json={
            "case_ids": [case_id],
            "returned_date": date.today().isoformat(),
            "vendor_work": {case_id: "Should not be saved"},
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()[0]
    assert result["ok"] is False and result["returned"] is False
    detail = (await api.client.get(f"/api/handovers/{case_id}")).json()
    assert detail["maintenance"]["returned_date"] is None
    assert detail["maintenance"]["vendor_work"] is None
