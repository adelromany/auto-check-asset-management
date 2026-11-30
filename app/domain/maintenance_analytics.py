"""Pure maintenance analytics: history by day and per-vendor performance.

Input rows are the plain dicts built by ``MaintenanceRepository.history_rows``
(serial, model, company, vendor, vendor_id, reason, diagnosis_category,
vendor_work, sent_date, returned_date, state). No I/O here (ARC rules).
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Any, Iterable

from .model_names import canonical_model

NOT_SET = "Not set"
NO_VENDOR = "No vendor"
OTHER = "Other"

TURNAROUND_BUCKETS: tuple[tuple[str, int, int | None], ...] = (
    ("0–7 d", 0, 7),
    ("8–14 d", 8, 14),
    ("15–21 d", 15, 21),
    ("22–30 d", 22, 30),
    ("31+ d", 31, None),
)


def turnaround(row: dict[str, Any]) -> int | None:
    sent, returned = row.get("sent_date"), row.get("returned_date")
    if sent is None or returned is None:
        return None
    return max(0, (returned - sent).days)


def _model(row: dict[str, Any]) -> str:
    return canonical_model(row.get("model")) or "Unknown"


def _fault(row: dict[str, Any]) -> str:
    return (row.get("diagnosis_category") or "").strip() or NOT_SET


def _item(row: dict[str, Any], *, with_return: bool) -> dict[str, Any]:
    item = {
        "case_id": row["case_id"],
        "serial": row["serial"],
        "model": _model(row),
        "company": row.get("company") or "Unknown",
        "fault": row.get("reason") or row.get("diagnosis_category") or None,
    }
    if with_return:
        item["vendor_work"] = row.get("vendor_work")
        item["days_at_vendor"] = turnaround(row)
    return item


def build_history(
    rows: Iterable[dict[str, Any]],
    *,
    since: date | None = None,
    query: str | None = None,
) -> list[dict[str, Any]]:
    """Group sends and returns by day (newest first), then by vendor."""
    needle = (query or "").strip().casefold()
    days: dict[date, dict[str, dict[tuple[int | None, str], list]]] = defaultdict(
        lambda: {"sent": defaultdict(list), "returned": defaultdict(list)}
    )
    for row in rows:
        if needle and needle not in str(row.get("serial") or "").casefold() and needle not in str(
            _model(row)
        ).casefold():
            continue
        vendor_key = (row.get("vendor_id"), row.get("vendor") or NO_VENDOR)
        sent = row.get("sent_date")
        if sent is not None and (since is None or sent >= since):
            days[sent]["sent"][vendor_key].append(_item(row, with_return=False))
        returned = row.get("returned_date")
        if returned is not None and (since is None or returned >= since):
            days[returned]["returned"][vendor_key].append(_item(row, with_return=True))

    result = []
    for day in sorted(days, reverse=True):
        groups = []
        for kind in ("returned", "sent"):
            for (vendor_id, vendor), items in sorted(
                days[day][kind].items(), key=lambda entry: entry[0][1].casefold()
            ):
                items.sort(key=lambda item: item["serial"])
                groups.append(
                    {"kind": kind, "vendor_id": vendor_id, "vendor": vendor, "items": items}
                )
        result.append(
            {
                "day": day,
                "sent": sum(len(g["items"]) for g in groups if g["kind"] == "sent"),
                "returned": sum(len(g["items"]) for g in groups if g["kind"] == "returned"),
                "groups": groups,
            }
        )
    return result


def month_keys(today: date, months: int) -> list[str]:
    """The last ``months`` calendar months ending with today's, oldest first."""
    keys = []
    year, month = today.year, today.month
    for _ in range(months):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(keys))


def _top(counter: Counter, limit: int) -> list[dict[str, Any]]:
    ranked = sorted(counter.items(), key=lambda entry: (-entry[1], entry[0].casefold()))
    head = [{"name": name, "count": count} for name, count in ranked[:limit]]
    rest = sum(count for _, count in ranked[limit:])
    if rest:
        head.append({"name": OTHER, "count": rest})
    return head


def _stats(values: list[int]) -> dict[str, float | int | None]:
    if not values:
        return {"avg_days": None, "median_days": None, "p90_days": None}
    ordered = sorted(values)
    index = max(0, math.ceil(0.9 * len(ordered)) - 1)
    return {
        "avg_days": round(sum(ordered) / len(ordered), 1),
        "median_days": float(median(ordered)),
        "p90_days": ordered[min(index, len(ordered) - 1)],
    }


def _buckets(values: list[int]) -> list[dict[str, Any]]:
    result = []
    for label, low, high in TURNAROUND_BUCKETS:
        count = sum(1 for v in values if v >= low and (high is None or v <= high))
        result.append({"label": label, "count": count})
    return result


def _price(row: dict[str, Any]) -> Decimal | None:
    value = row.get("cost_after_tax")
    return None if value is None else Decimal(str(value))


def _before_tax(row: dict[str, Any]) -> Decimal:
    value = row.get("cost_before_tax")
    return Decimal("0") if value is None else Decimal(str(value))


def _cost_groups(
    pairs: list[tuple[str, Decimal]], limit: int | None = None
) -> list[dict[str, Any]]:
    """Total and average per name, biggest total first; the tail becomes Other."""
    totals: dict[str, list[Decimal]] = defaultdict(list)
    for name, price in pairs:
        totals[name].append(price)
    ranked = sorted(
        totals.items(), key=lambda entry: (-sum(entry[1]), entry[0].casefold())
    )
    if limit is not None and len(ranked) > limit:
        rest = [price for _, prices in ranked[limit:] for price in prices]
        ranked = ranked[:limit] + [(OTHER, rest)]
    return [
        {
            "name": name,
            "total": float(round(sum(prices), 2)),
            "avg": float(round(sum(prices) / len(prices), 2)),
        }
        for name, prices in ranked
    ]


def build_costs(
    scope: list[dict[str, Any]], keys: list[str], *, top: int = 6
) -> dict[str, Any]:
    """Spend figures of the rows in scope; money is EGP, after tax unless named."""
    priced = [row for row in scope if _price(row) is not None]
    total_after = sum((_price(row) for row in priced), Decimal("0"))
    monthly = [Decimal("0")] * len(keys)
    for row in priced:
        returned = row.get("returned_date")
        if returned is not None and returned.strftime("%Y-%m") in keys:
            monthly[keys.index(returned.strftime("%Y-%m"))] += _price(row)
    return {
        "total_before_tax": float(round(sum((_before_tax(row) for row in priced), Decimal("0")), 2)),
        "total_after_tax": float(round(total_after, 2)),
        "avg_after_tax_per_device": (
            float(round(total_after / len(priced), 2)) if priced else None
        ),
        "priced_devices": len(priced),
        "has_mock": any(row.get("cost_is_mock") for row in priced),
        "monthly_after_tax": [float(round(value, 2)) for value in monthly],
        "by_vendor": _cost_groups(
            [(row.get("vendor") or NO_VENDOR, _price(row)) for row in priced]
        ),
        "by_fault": _cost_groups([(_fault(row), _price(row)) for row in priced]),
        "by_model": _cost_groups([(_model(row), _price(row)) for row in priced], top),
    }


def vendor_analytics(
    rows: list[dict[str, Any]],
    *,
    vendors: list[dict[str, Any]],
    today: date,
    vendor_id: int | None = None,
    months: int = 12,
    overdue_by_vendor: dict[int, int] | None = None,
    top: int = 6,
) -> dict[str, Any]:
    """Per-vendor performance; ``vendor_id`` narrows everything but the comparison table."""
    keys = month_keys(today, months)
    window_start = date.fromisoformat(keys[0] + "-01")
    all_sent = [row for row in rows if row.get("sent_date") is not None]
    # The period scopes every figure except what is at a vendor right now.
    sent_rows = [row for row in all_sent if row["sent_date"] >= window_start]

    def scoped(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if vendor_id is None:
            return items
        return [row for row in items if row.get("vendor_id") == vendor_id]

    scope = scoped(sent_rows)
    names = {item["id"]: item["name"] for item in vendors}

    monthly: dict[tuple[int | None, str], list[int]] = {}
    for row in scope:
        key = row["sent_date"].strftime("%Y-%m")
        if key not in keys:
            continue
        series_key = (row.get("vendor_id"), row.get("vendor") or NO_VENDOR)
        series = monthly.setdefault(series_key, [0] * len(keys))
        series[keys.index(key)] += 1
    monthly_series = [
        {"vendor_id": vid, "vendor": name, "counts": counts}
        for (vid, name), counts in sorted(
            monthly.items(), key=lambda entry: (-sum(entry[1]), entry[0][1].casefold())
        )
    ]

    returned_monthly = [0] * len(keys)
    for row in scope:
        returned = row.get("returned_date")
        if returned is not None and returned.strftime("%Y-%m") in keys:
            returned_monthly[keys.index(returned.strftime("%Y-%m"))] += 1

    days = [d for d in (turnaround(row) for row in scope) if d is not None]
    at_vendor = [row for row in scoped(all_sent) if row.get("returned_date") is None]
    overdue = overdue_by_vendor or {}

    per_vendor = []
    by_vendor: dict[int | None, list[dict[str, Any]]] = defaultdict(list)
    open_by_vendor: Counter = Counter()
    for row in sent_rows:
        by_vendor[row.get("vendor_id")].append(row)
    for row in all_sent:
        if row.get("returned_date") is None:
            open_by_vendor[row.get("vendor_id")] += 1
            by_vendor.setdefault(row.get("vendor_id"), [])
    for vid, items in by_vendor.items():
        values = [d for d in (turnaround(row) for row in items) if d is not None]
        prices = [_price(row) for row in items if _price(row) is not None]
        faults = Counter(_fault(row) for row in items)
        models = Counter(_model(row) for row in items)
        per_vendor.append(
            {
                "id": vid,
                "name": names.get(vid) or (items[0].get("vendor") if items else None) or NO_VENDOR,
                "sent": len(items),
                "returned": len(values),
                "at_vendor_now": open_by_vendor.get(vid, 0),
                "overdue_now": overdue.get(vid, 0) if vid is not None else 0,
                "top_fault": faults.most_common(1)[0][0] if faults else None,
                "top_model": models.most_common(1)[0][0] if models else None,
                "spend_after_tax": float(round(sum(prices, Decimal("0")), 2)),
                "avg_after_tax": (
                    float(round(sum(prices, Decimal("0")) / len(prices), 2)) if prices else None
                ),
                **_stats(values),
            }
        )
    per_vendor.sort(key=lambda item: (-item["sent"], str(item["name"]).casefold()))

    return {
        "vendor_id": vendor_id,
        "months": keys,
        "monthly": monthly_series,
        "returned_monthly": returned_monthly,
        "totals": {
            "sent": len(scope),
            "returned": len(days),
            "at_vendor_now": len(at_vendor),
            "overdue_now": (
                sum(overdue.values()) if vendor_id is None else overdue.get(vendor_id, 0)
            ),
            **_stats(days),
        },
        "turnaround": _buckets(days),
        "models": _top(Counter(_model(row) for row in scope), top),
        "faults": _top(Counter(_fault(row) for row in scope), top),
        "per_vendor": per_vendor,
        "costs": build_costs(scope, keys, top=top),
    }
