"""Request and response models for the maintenance API (Phase 06)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.maintenance_costs import MAX_PRICE


class MaintenanceCaseCreate(BaseModel):
    serial: str = Field(min_length=1, max_length=100)
    reason_id: int | None = None
    reason_text: str | None = Field(default=None, max_length=300)
    planned_vendor_id: int | None = None

    @field_validator("serial")
    @classmethod
    def _clean_serial(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("serial must not be blank")
        return cleaned

    @field_validator("reason_text")
    @classmethod
    def _clean_reason_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MaintenanceDeviceLookup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_id: int
    asset_tag: str | None = None
    serial: str
    model: str | None = None
    company: str | None = None
    status: str | None = None
    assigned_to: str | None = None


class MaintenanceBatchSend(BaseModel):
    case_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    vendor_id: int
    sent_date: date


class MaintenanceBatchReceive(BaseModel):
    case_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    returned_date: date
    # What the vendor did, per device in the batch (optional, keyed by case id).
    vendor_work: dict[uuid.UUID, str] = Field(default_factory=dict)
    # Optional price before tax (EGP) per device, keyed by case id.
    cost_before_tax: dict[uuid.UUID, Decimal] = Field(default_factory=dict)

    @field_validator("cost_before_tax")
    @classmethod
    def _check_prices(cls, value: dict[uuid.UUID, Decimal]) -> dict[uuid.UUID, Decimal]:
        for price in value.values():
            if price < 0 or price > MAX_PRICE:
                raise ValueError("price must be between 0 and 1,000,000")
        return value

    @field_validator("vendor_work")
    @classmethod
    def _clean_vendor_work(cls, value: dict[uuid.UUID, str]) -> dict[uuid.UUID, str]:
        cleaned: dict[uuid.UUID, str] = {}
        for case_id, text in value.items():
            item = (text or "").strip()
            if len(item) > 500:
                raise ValueError("vendor work must be 500 characters or fewer")
            if item:
                cleaned[case_id] = item
        return cleaned


class MaintenanceBatchResult(BaseModel):
    case_id: uuid.UUID
    ok: bool
    # Receive only: whether the return itself was recorded (the Snipe-IT
    # "Ready to deploy" status can still fail afterwards and be retried).
    returned: bool | None = None
    error: str | None = None


class MaintenanceVendorCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    contact_name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("name must be at least 2 characters")
        return cleaned

    @field_validator("email")
    @classmethod
    def _email_has_at(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        if cleaned and "@" not in cleaned:
            raise ValueError("email must contain @")
        return cleaned or None


class MaintenanceVendor(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    contact_name: str | None = None
    phone: str | None = None
    email: str | None = None
    notes: str | None = None
    is_active: bool
    at_vendor_now: int = 0
    total_sent: int = 0
    returned_total: int = 0
    overdue_now: int = 0
    avg_days: float | None = None
    can_delete: bool = True


class MaintenanceVendorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    contact_name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("name must be at least 2 characters")
        return cleaned

    @field_validator("email")
    @classmethod
    def _optional_email_has_at(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        if cleaned and "@" not in cleaned:
            raise ValueError("email must contain @")
        return cleaned or None


class MaintenanceReason(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class MaintenanceHistoryItem(BaseModel):
    case_id: uuid.UUID
    serial: str
    model: str
    company: str
    fault: str | None = None
    vendor_work: str | None = None
    days_at_vendor: int | None = None


class MaintenanceHistoryGroup(BaseModel):
    kind: str  # "sent" or "returned"
    vendor_id: int | None = None
    vendor: str
    items: list[MaintenanceHistoryItem]


class MaintenanceHistoryDay(BaseModel):
    day: date
    sent: int
    returned: int
    groups: list[MaintenanceHistoryGroup]


class NamedCount(BaseModel):
    name: str
    count: int


class BucketCount(BaseModel):
    label: str
    count: int


class VendorMonthlySeries(BaseModel):
    vendor_id: int | None = None
    vendor: str
    counts: list[int]


class TurnaroundStats(BaseModel):
    avg_days: float | None = None
    median_days: float | None = None
    p90_days: int | None = None


class VendorAnalyticsTotals(TurnaroundStats):
    sent: int
    returned: int
    at_vendor_now: int
    overdue_now: int


class VendorComparisonRow(TurnaroundStats):
    id: int | None = None
    name: str
    sent: int
    returned: int
    at_vendor_now: int
    overdue_now: int
    top_fault: str | None = None
    top_model: str | None = None
    spend_after_tax: float = 0
    avg_after_tax: float | None = None


class CostGroup(BaseModel):
    name: str
    total: float
    avg: float


class CostSummary(BaseModel):
    total_before_tax: float = 0
    total_after_tax: float = 0
    avg_after_tax_per_device: float | None = None
    priced_devices: int = 0
    has_mock: bool = False
    monthly_after_tax: list[float] = Field(default_factory=list)
    by_vendor: list[CostGroup] = Field(default_factory=list)
    by_fault: list[CostGroup] = Field(default_factory=list)
    by_model: list[CostGroup] = Field(default_factory=list)


class VendorAnalytics(BaseModel):
    vendor_id: int | None = None
    months: list[str]
    monthly: list[VendorMonthlySeries]
    returned_monthly: list[int]
    totals: VendorAnalyticsTotals
    turnaround: list[BucketCount]
    models: list[NamedCount]
    faults: list[NamedCount]
    per_vendor: list[VendorComparisonRow]
    costs: CostSummary = Field(default_factory=CostSummary)
