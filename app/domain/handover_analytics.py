"""Pure handover analytics: what the deliveries tell us (D-92).

Input rows are plain dicts of handover cases (kind handover, not cancelled):
``status, created_at, closed_at, device_serial, device_model, device_category,
device_company, recipient_company, recipient_mode, engineer_name,
handover_reason, recipient_department, recipient_job_title, replaced_serial``.
No I/O here (ARC rules): the service reads the rows and passes the lookups.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from statistics import median
from typing import Any, Iterable

from .handover_rules import kind_label
from .maintenance_analytics import month_keys
from .model_names import canonical_model
from .timeutil import as_utc

try:  # Cairo week; fall back to UTC when the tz database is missing
    from zoneinfo import ZoneInfo

    _CAIRO = ZoneInfo("Africa/Cairo")
except Exception:  # pragma: no cover - depends on the host
    _CAIRO = timezone.utc

NOT_SET = "Not set"
OTHER = "Other"
UNKNOWN = "Unknown"

REASON_ORDER: tuple[str, ...] = ("new_hire", "replacement", "general", "intern", "other")
REASON_LABELS: dict[str, str] = {
    "new_hire": "New hire",
    "replacement": "Replacement",
    "general": "General",
    "intern": "Intern",
    "other": "Other",
}
# Week order used by the weekday chart: Saturday first, Friday last (Cairo week).
WEEKDAYS: tuple[str, ...] = ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri")
_WEEKDAY_INDEX = {5: 0, 6: 1, 0: 2, 1: 3, 2: 4, 3: 5, 4: 6}  # Python Monday=0
TIME_BUCKETS: tuple[tuple[str, float, float | None], ...] = (
    ("Under 1 h", 0, 1),
    ("1–4 h", 1, 4),
    ("4–24 h", 4, 24),
    ("1–3 days", 24, 72),
    ("Over 3 days", 72, None),
)

_MAKER_PREFIXES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ASUS", ("asus",)),
    ("Dell", ("dell", "latitude", "precision", "vostro", "optiplex", "inspiron", "xps", "pro")),
    ("Lenovo", ("lenovo", "thinkpad", "ideapad", "thinkcentre", "yoga", "legion")),
    ("HP", ("hp", "zbook", "elitebook", "probook", "prodesk", "elitedesk", "pavilion", "omen")),
    ("Apple", ("macbook", "iphone", "ipad", "imac", "mac", "airpods")),
)


def maker_of(model: str | None) -> str:
    """Maker of a canonical model name (Other when unknown)."""
    words = canonical_model(model).casefold().split(" ")
    first = words[0] if words and words[0] else ""
    for maker, prefixes in _MAKER_PREFIXES:
        if first in prefixes:
            return maker
    return OTHER


def company_label(row: dict[str, Any]) -> str:
    """Device company, falling back to the recipient's company."""
    for key in ("device_company", "recipient_company"):
        value = " ".join(str(row.get(key) or "").split())
        if value:
            return value
    return NOT_SET


def _clean(value: Any, default: str) -> str:
    return " ".join(str(value or "").split()) or default


def _event_time(row: dict[str, Any]) -> datetime | None:
    """When the case counts: its close time when completed, else its creation."""
    if row.get("status") == "completed" and row.get("closed_at") is not None:
        return as_utc(row["closed_at"])
    return as_utc(row.get("created_at"))


def hours_to_complete(row: dict[str, Any]) -> float | None:
    """Real hours from creation to close; None for imported rows (created == closed)."""
    if row.get("status") != "completed":
        return None
    created, closed = as_utc(row.get("created_at")), as_utc(row.get("closed_at"))
    if created is None or closed is None:
        return None
    hours = (closed - created).total_seconds() / 3600
    return hours if hours > 0 else None


def _ranked(counter: Counter, limit: int | None = None) -> list[dict[str, Any]]:
    """{name, count} biggest first; the tail becomes Other, Not set goes last."""
    not_set = counter.pop(NOT_SET, 0)
    other = counter.pop(OTHER, 0)
    ranked = sorted(counter.items(), key=lambda entry: (-entry[1], entry[0].casefold()))
    if limit is not None and len(ranked) > limit:
        other += sum(count for _, count in ranked[limit:])
        ranked = ranked[:limit]
    items = [{"name": name, "count": count} for name, count in ranked]
    if other:
        items.append({"name": OTHER, "count": other})
    if not_set:
        items.append({"name": NOT_SET, "count": not_set})
    return items


def _reason_name(row: dict[str, Any]) -> str:
    return REASON_LABELS.get(row.get("handover_reason") or "", NOT_SET)


def _share(part: int, whole: int) -> float | None:
    return round(part * 100 / whole, 1) if whole else None


def _replacements(
    rows: list[dict[str, Any]],
    device_models: dict[str, str],
    maintenance_serials: set[str],
    top: int,
) -> dict[str, Any]:
    replaced = [row for row in rows if row.get("handover_reason") == "replacement"]
    with_serial = [row for row in replaced if _clean(row.get("replaced_serial"), "")]
    models: Counter = Counter()
    in_maintenance = 0
    for row in with_serial:
        key = _clean(row.get("replaced_serial"), "").casefold()
        model = canonical_model(device_models.get(key)) or UNKNOWN
        models[model] += 1
        if key in maintenance_serials:
            in_maintenance += 1
    ranked = _ranked(models, top)
    return {
        "count": len(replaced),
        "with_serial": len(with_serial),
        "models": ranked,
        "with_maintenance": in_maintenance,
    }


def build_analytics(
    rows: Iterable[dict[str, Any]],
    *,
    today: date,
    months: int = 12,
    period_days: int | None = None,
    device_models: dict[str, str] | None = None,
    maintenance_serials: set[str] | None = None,
    top: int = 8,
) -> dict[str, Any]:
    """All figures of the handover analytics page for the rows given."""
    items = list(rows)
    completed = [row for row in items if row.get("status") == "completed"]
    ready = [row for row in items if row.get("status") == "ready"]
    durations = [h for h in (hours_to_complete(row) for row in completed) if h is not None]

    keys = month_keys(today, months)
    monthly: dict[str, list[int]] = {name: [0] * len(keys) for name in REASON_ORDER}
    monthly[NOT_SET] = [0] * len(keys)
    for row in completed:
        moment = _event_time(row)
        if moment is None:
            continue
        key = moment.strftime("%Y-%m")
        if key not in keys:
            continue
        reason = row.get("handover_reason")
        monthly[reason if reason in REASON_ORDER else NOT_SET][keys.index(key)] += 1
    monthly_series = [
        {"name": REASON_LABELS.get(name, name), "key": name, "counts": counts}
        for name, counts in monthly.items()
        if any(counts)
    ]

    if period_days is not None:
        span_days = period_days
    else:
        stamps = [m for m in (_event_time(row) for row in items) if m is not None]
        span_days = (today - min(stamps).date()).days + 1 if stamps else 0
    span_months = max(span_days / 30.44, 1.0)

    weekdays = [0] * 7
    for row in items:
        moment = _event_time(row)
        if moment is not None:
            weekdays[_WEEKDAY_INDEX[moment.astimezone(_CAIRO).weekday()]] += 1

    time_counts = []
    for label, low, high in TIME_BUCKETS:
        time_counts.append(
            {"label": label, "count": sum(1 for h in durations if h >= low and (high is None or h < high))}
        )

    return {
        "totals": {
            "handovers": len(items),
            "completed": len(completed),
            "ready_devices": len(ready),
            "not_complete": len(items) - len(completed) - len(ready),
            "completion_rate": _share(len(completed), len(items)),
            "median_hours_to_complete": round(median(durations), 1) if durations else None,
            "timed_cases": len(durations),
            "avg_per_month": round(len(items) / span_months, 1) if items else None,
            "replacements": sum(1 for row in items if row.get("handover_reason") == "replacement"),
            "replacements_share": _share(
                sum(1 for row in items if row.get("handover_reason") == "replacement"), len(items)
            ),
        },
        "months": keys,
        "monthly": monthly_series,
        "by_reason": _ranked(Counter(_reason_name(row) for row in items)),
        "by_category": _ranked(Counter(_clean(row.get("device_category"), NOT_SET) for row in items)),
        "by_maker": _ranked(Counter(maker_of(row.get("device_model")) for row in items)),
        "by_model": _ranked(
            Counter(canonical_model(row.get("device_model")) or UNKNOWN for row in items), top
        ),
        "by_department": _ranked(
            Counter(_clean(row.get("recipient_department"), NOT_SET) for row in items), top
        ),
        "by_job_title": _ranked(
            Counter(_clean(row.get("recipient_job_title"), NOT_SET) for row in items), top
        ),
        "by_company": _ranked(Counter(company_label(row) for row in items)),
        "by_engineer": _ranked(
            Counter(_clean(row.get("engineer_name"), UNKNOWN) for row in completed), top
        ),
        "by_type": _ranked(Counter(kind_label(row.get("recipient_mode")) for row in items)),
        "weekday_order": "Saturday to Friday",
        "by_weekday": [{"name": name, "count": weekdays[i]} for i, name in enumerate(WEEKDAYS)],
        "time_to_complete": time_counts,
        "replacements": _replacements(
            items, device_models or {}, maintenance_serials or set(), top
        ),
    }


def period_cutoff(now: datetime, days: int | None) -> datetime | None:
    """Start of a period of ``days`` days ending now (None means all time)."""
    return None if days is None else as_utc(now) - timedelta(days=days)


def in_period(row: dict[str, Any], cutoff: datetime | None) -> bool:
    """Same rule as the dashboard: completed by close time, the rest by creation time."""
    if cutoff is None:
        return True
    moment = _event_time(row)
    return moment is not None and moment >= cutoff


__all__ = [
    "REASON_LABELS",
    "build_analytics",
    "company_label",
    "hours_to_complete",
    "in_period",
    "maker_of",
    "period_cutoff",
]
