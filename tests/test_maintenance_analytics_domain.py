"""Unit tests for the pure maintenance analytics helpers."""

from __future__ import annotations

import uuid
from datetime import date

from app.domain.maintenance_analytics import _stats, build_history, month_keys, vendor_analytics


def _row(serial, *, vendor_id=1, vendor="V", sent=None, returned=None, model="M", fault=None):
    return {
        "case_id": uuid.uuid4(), "serial": serial, "model": model, "company": "C",
        "vendor_id": vendor_id, "vendor": vendor, "reason": fault, "diagnosis_category": fault,
        "vendor_work": None, "sent_date": sent, "returned_date": returned,
    }


def test_month_keys_cross_the_year_boundary() -> None:
    assert month_keys(date(2026, 2, 10), 4) == ["2025-11", "2025-12", "2026-01", "2026-02"]


def test_stats_use_nearest_rank_p90() -> None:
    stats = _stats(list(range(1, 11)))
    assert stats == {"avg_days": 5.5, "median_days": 5.5, "p90_days": 9}
    assert _stats([]) == {"avg_days": None, "median_days": None, "p90_days": None}


def test_history_skips_days_before_since() -> None:
    rows = [_row("A", sent=date(2026, 1, 1), returned=date(2026, 3, 1))]
    days = build_history(rows, since=date(2026, 2, 1))
    assert [d["day"] for d in days] == [date(2026, 3, 1)]
    assert days[0]["groups"][0]["items"][0]["days_at_vendor"] == 59


def test_analytics_folds_long_tails_into_other() -> None:
    rows = [_row(str(n), sent=date(2026, 1, 5), model=f"Model {n}") for n in range(9)]
    data = vendor_analytics(rows, vendors=[{"id": 1, "name": "V"}], today=date(2026, 1, 31))
    assert len(data["models"]) == 7
    assert data["models"][-1] == {"name": "Other", "count": 3}
    assert data["faults"] == [{"name": "Not set", "count": 9}]


def test_period_scopes_volume_but_not_what_is_at_a_vendor_now() -> None:
    old_open = _row("OLD", sent=date(2025, 1, 5))
    old_done = _row("DONE", sent=date(2025, 1, 5), returned=date(2025, 1, 20))
    recent = _row("NEW", sent=date(2026, 1, 5), returned=date(2026, 1, 9))
    data = vendor_analytics(
        [old_open, old_done, recent], vendors=[{"id": 1, "name": "V"}],
        today=date(2026, 1, 31), months=6,
    )
    assert data["totals"]["sent"] == 1
    assert data["totals"]["returned"] == 1
    assert data["totals"]["at_vendor_now"] == 1
    assert data["per_vendor"][0]["at_vendor_now"] == 1
    assert data["returned_monthly"][-1] == 1
