"""Read-only Entra ID join and authentication compliance rules.

The Windows agent collects the values from ``dsregcmd /status`` and the
server re-checks them here. Nothing in this module performs I/O or changes
the device: it only decides PASS or FAIL from the reported fields.
"""

from __future__ import annotations

from typing import Any

from .software_rules import EvaluationResult, evaluate_software
from .stages import StageStatus

# (display label, payload key, required value)
EXPECTED_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("AzureAdJoined", "azure_ad_joined", "YES"),
    ("DomainJoined", "domain_joined", "YES"),
    ("DeviceAuthStatus", "device_auth_status", "SUCCESS"),
    ("AzureAdPrt", "azure_ad_prt", "YES"),
)

# Collected for the report but not part of the pass/fail rule.
RECORDED_FIELDS: tuple[tuple[str, str], ...] = (
    ("WorkplaceJoined", "workplace_joined"),
    ("TenantName", "tenant_name"),
    ("TenantId", "tenant_id"),
    ("DeviceId", "device_id"),
)

_FIELD_KEYS = tuple(key for _, key, _ in EXPECTED_FIELDS) + tuple(
    key for _, key in RECORDED_FIELDS
)


def evaluate_entra_join(report: dict[str, Any]) -> EvaluationResult | None:
    """Evaluate a reported ``entra_join`` block.

    Returns ``None`` when the report has no block at all (older agents), or
    when a non-Windows agent marks it not applicable; those reports keep their
    previous behaviour. The agent's own ``passed`` flag is ignored; the
    reported values are authoritative.
    """
    raw = report.get("entra_join")
    if not isinstance(raw, dict):
        return None
    if raw.get("applicable") is False:
        return None

    fields = {key: _text(raw.get(key)) for key in _FIELD_KEYS}
    has_any_value = any(value for value in fields.values())
    collected = raw.get("collected") is True or has_any_value

    failed: list[str] = []
    for label, key, expected in EXPECTED_FIELDS:
        actual = fields[key] or ""
        if actual.upper() != expected:
            failed.append(label)

    passed = collected and not failed
    summary = _summary(
        collected=collected,
        failed=failed,
        fields=fields,
        error=_text(raw.get("error")),
    )

    detail = {
        **fields,
        "applicable": True,
        "collected": collected,
        "passed": passed,
        "failed_fields": failed,
        "summary": summary,
        "read_only": True,
    }
    if raw.get("error"):
        detail["error"] = _text(raw.get("error"))

    return EvaluationResult(
        StageStatus.PASSED if passed else StageStatus.FAILED,
        summary,
        detail,
    )


def evaluate_device_compliance(
    report: dict[str, Any], required_ids: list[str] | tuple[str, ...]
) -> EvaluationResult:
    """Combine the software check with the Entra join check.

    When a report carries no Entra block (old or non-Windows agents) the
    software result is returned unchanged, so existing behaviour is kept.
    """
    software = evaluate_software(report, required_ids)
    entra = evaluate_entra_join(report)
    if entra is None:
        return software

    detail = {**software.detail, "entra_join": entra.detail}
    failures: list[str] = []
    if software.status is StageStatus.FAILED:
        failures.append(software.message)
    if entra.status is StageStatus.FAILED:
        failures.append(entra.message)
    if failures:
        return EvaluationResult(StageStatus.FAILED, " ".join(failures), detail)
    return EvaluationResult(StageStatus.PASSED, software.message, detail)


def _summary(
    *,
    collected: bool,
    failed: list[str],
    fields: dict[str, str | None],
    error: str | None,
) -> str:
    if not collected:
        reason = error or "dsregcmd /status returned no readable output"
        return f"Entra ID join could not be checked: {reason}."
    if failed:
        expected = {label: value for label, _, value in EXPECTED_FIELDS}
        keys = {label: key for label, key, _ in EXPECTED_FIELDS}
        misses = ", ".join(
            f"{label}={fields[keys[label]] or 'missing'} (expected {expected[label]})"
            for label in failed
        )
        return f"Entra ID join check failed: {misses}."
    return "Entra ID join and authentication checks passed."


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
