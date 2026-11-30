"""Pydantic response models for the operations dashboard (Phase 7)."""

from __future__ import annotations

from datetime import date, datetime
import uuid

from pydantic import BaseModel, Field

from app.dto.handover import HandoverSummary, MissingStepOut


class StageCountsOut(BaseModel):
    """One row of the per-stage matrix."""

    passed: int = 0
    pending: int = 0
    failed: int = 0
    not_done: int = 0


class EngineerCountOut(BaseModel):
    email: str
    name: str = ""
    total: int
    completed: int


class MissingStepCountOut(BaseModel):
    stage: str
    count: int


class DashboardSummaryOut(BaseModel):
    """Everything the KPI tiles and the "what is missing" panel need."""

    created_from: datetime | None = None
    created_to: datetime | None = None
    total: int = 0
    completed: int = 0
    by_status: dict[str, int] = Field(default_factory=dict)
    stages: dict[str, StageCountsOut] = Field(default_factory=dict)
    average_time_to_complete_seconds: float | None = None
    by_engineer: list[EngineerCountOut] = Field(default_factory=list)
    top_missing_steps: list[MissingStepCountOut] = Field(default_factory=list)


class StageProgressOut(BaseModel):
    """The compact stage indicator shown in the handover table."""

    stage: str
    status: str


class HandoverRowOut(BaseModel):
    handover: HandoverSummary
    stages: list[StageProgressOut]
    missing_steps: list[MissingStepOut]


class HandoverRowListOut(BaseModel):
    items: list[HandoverRowOut]
    total: int
    page: int
    page_size: int


class ReadyCompanyOut(BaseModel):
    company: str
    count: int


class ReadyGroupOut(BaseModel):
    total: int = 0
    by_company: list[ReadyCompanyOut] = Field(default_factory=list)


class HandoverOutcomeDashboardOut(BaseModel):
    """Handover-only dashboard totals, separated from maintenance."""

    ready: ReadyGroupOut
    complete: dict[str, int]
    not_complete: dict[str, int]


class MaintenanceGroupOut(BaseModel):
    name: str
    count: int


class MaintenanceSectionOut(BaseModel):
    total: int = 0
    by_model: list[MaintenanceGroupOut] = Field(default_factory=list)
    by_company: list[MaintenanceGroupOut] = Field(default_factory=list)
    by_vendor: list[MaintenanceGroupOut] = Field(default_factory=list)
    avg_days: float = 0


class MaintenanceDeviceOut(BaseModel):
    case_id: uuid.UUID
    serial: str
    model: str
    company: str
    vendor: str | None = None
    vendor_id: int | None = None
    state: str
    days: int = 0
    reason: str | None = None


class MaintenanceDashboardOut(BaseModel):
    needs: MaintenanceSectionOut
    in_maintenance: MaintenanceSectionOut
    devices: list[MaintenanceDeviceOut] = Field(default_factory=list)


class MaintenanceCaseOut(BaseModel):
    case_id: uuid.UUID
    serial: str
    model: str
    company: str
    vendor: str | None = None
    vendor_id: int | None = None
    planned_vendor: str | None = None
    assigned_to: str | None = None
    snipeit_status: str | None = None
    state: str
    days: int = 0
    reason: str | None = None
    fault: str | None = None
    cost_after_tax: float | None = None
    cost_is_mock: bool = False
    received_date: date | None = None
    sent_date: date | None = None
    returned_date: date | None = None
    stages: list[dict] = Field(default_factory=list)
    open_handover: dict | None = None


# -- Round 2: full handover operations dashboard -----------------------------


class HandoverTilesOut(BaseModel):
    ready: int = 0
    complete: int = 0
    not_complete: int = 0
    waiting_user: int = 0
    stalled: int = 0
    warnings: int = 0
    avg_hours_to_complete: float | None = None
    median_hours_to_complete: float | None = None
    within_24h_percent: float | None = None


class HandoverCompanyRowOut(BaseModel):
    company: str
    ready: int = 0
    complete: int = 0
    not_complete: int = 0
    waiting_user: int = 0


class ReadyModelCompanyOut(BaseModel):
    company: str
    count: int


class ReadyModelOut(BaseModel):
    model: str
    total: int
    by_company: list[ReadyModelCompanyOut] = Field(default_factory=list)


class HandoverPerDayOut(BaseModel):
    day: date
    started: int = 0
    completed: int = 0


class HandoverMissingPartOut(BaseModel):
    stage: str
    title: str
    count: int


class HandoverEngineerOut(BaseModel):
    name: str
    open: int = 0
    completed_in_period: int = 0


class HandoverAttentionOut(BaseModel):
    id: uuid.UUID
    serial: str
    model: str | None = None
    company: str | None = None
    recipient: str | None = None
    reason: str
    age_hours: float = 0
    filter: str = "attention"
    stage: str | None = None


class HandoverActivityOut(BaseModel):
    time: datetime
    text: str
    case_id: uuid.UUID
    serial: str
    engineer: str | None = None


class HandoverDashboardOut(BaseModel):
    """Everything the handover dashboard renders, in one JSON document."""

    period: str = "30d"
    company: str = "all"
    tiles: HandoverTilesOut = Field(default_factory=HandoverTilesOut)
    by_company: list[HandoverCompanyRowOut] = Field(default_factory=list)
    ready_by_model: list[ReadyModelOut] = Field(default_factory=list)
    per_day: list[HandoverPerDayOut] = Field(default_factory=list)
    missing_parts: list[HandoverMissingPartOut] = Field(default_factory=list)
    by_engineer: list[HandoverEngineerOut] = Field(default_factory=list)
    attention: list[HandoverAttentionOut] = Field(default_factory=list)
    activity: list[HandoverActivityOut] = Field(default_factory=list)


class HandoverCaseListOut(BaseModel):
    """The bottom panel: cases for the clicked tile, bar, cell or part."""

    filter: str
    items: list[HandoverSummary] = Field(default_factory=list)
    total: int = 0


class CountItemOut(BaseModel):
    name: str
    count: int


class AnalyticsTotalsOut(BaseModel):
    handovers: int = 0
    completed: int = 0
    ready_devices: int = 0
    not_complete: int = 0
    completion_rate: float | None = None
    median_hours_to_complete: float | None = None
    timed_cases: int = 0
    avg_per_month: float | None = None
    replacements: int = 0
    replacements_share: float | None = None


class AnalyticsMonthlySeriesOut(BaseModel):
    name: str
    key: str
    counts: list[int]


class AnalyticsBucketOut(BaseModel):
    label: str
    count: int


class AnalyticsReplacementsOut(BaseModel):
    count: int = 0
    with_serial: int = 0
    models: list[CountItemOut] = Field(default_factory=list)
    with_maintenance: int = 0


class HandoverAnalyticsOut(BaseModel):
    """Everything the handover analytics page draws (D-92)."""

    period: str = "12m"
    company: str = "all"
    companies: list[CountItemOut] = Field(default_factory=list)
    totals: AnalyticsTotalsOut = Field(default_factory=AnalyticsTotalsOut)
    months: list[str] = Field(default_factory=list)
    monthly: list[AnalyticsMonthlySeriesOut] = Field(default_factory=list)
    by_reason: list[CountItemOut] = Field(default_factory=list)
    by_category: list[CountItemOut] = Field(default_factory=list)
    by_maker: list[CountItemOut] = Field(default_factory=list)
    by_model: list[CountItemOut] = Field(default_factory=list)
    by_department: list[CountItemOut] = Field(default_factory=list)
    by_job_title: list[CountItemOut] = Field(default_factory=list)
    by_company: list[CountItemOut] = Field(default_factory=list)
    by_engineer: list[CountItemOut] = Field(default_factory=list)
    by_type: list[CountItemOut] = Field(default_factory=list)
    weekday_order: str = "Saturday to Friday"
    by_weekday: list[CountItemOut] = Field(default_factory=list)
    time_to_complete: list[AnalyticsBucketOut] = Field(default_factory=list)
    replacements: AnalyticsReplacementsOut = Field(default_factory=AnalyticsReplacementsOut)
