"""Read-only Entra ID join and authentication checks for agent reports."""

import pytest

from app.domain.entra_join import (
    evaluate_device_compliance,
    evaluate_entra_join,
)
from app.domain.stages import StageStatus


def _entra(**values):
    block = {
        "applicable": True,
        "collected": True,
        "azure_ad_joined": "YES",
        "domain_joined": "YES",
        "workplace_joined": "NO",
        "tenant_name": "Contoso",
        "tenant_id": "11111111-1111-1111-1111-111111111111",
        "device_id": "22222222-2222-2222-2222-222222222222",
        "device_auth_status": "SUCCESS",
        "azure_ad_prt": "YES",
    }
    block.update(values)
    return block


def _report(**values):
    return {
        "serial": "SN-1",
        "software_checks": [
            {"id": "forticlient", "name": "FortiClient", "installed": True},
            {"id": "intune", "name": "Intune", "installed": True},
        ],
        "windows_activation": {"status": "Licensed", "status_code": 1},
        "entra_join": _entra(**values),
    }


def test_hybrid_joined_device_passes_and_records_workplace_no() -> None:
    result = evaluate_entra_join(_report())

    assert result is not None
    assert result.status is StageStatus.PASSED
    assert result.message == "Entra ID join and authentication checks passed."
    assert result.detail["workplace_joined"] == "NO"
    assert result.detail["tenant_name"] == "Contoso"
    assert result.detail["failed_fields"] == []
    assert result.detail["read_only"] is True


def test_values_are_compared_without_case_or_surrounding_space() -> None:
    result = evaluate_entra_join(
        _report(
            azure_ad_joined=" yes ",
            domain_joined="Yes",
            device_auth_status=" success ",
            azure_ad_prt="yes",
        )
    )

    assert result is not None
    assert result.status is StageStatus.PASSED


@pytest.mark.parametrize(
    ("field", "value", "expected_line"),
    [
        ("azure_ad_joined", "NO", "AzureAdJoined=NO (expected YES)"),
        ("domain_joined", None, "DomainJoined=missing (expected YES)"),
        ("device_auth_status", "FAILED", "DeviceAuthStatus=FAILED (expected SUCCESS)"),
        ("azure_ad_prt", "NO", "AzureAdPrt=NO (expected YES)"),
    ],
)
def test_each_failed_field_is_named(field, value, expected_line) -> None:
    result = evaluate_entra_join(_report(**{field: value}))

    assert result is not None
    assert result.status is StageStatus.FAILED
    assert expected_line in result.message
    label = expected_line.split("=")[0]
    assert label in result.detail["failed_fields"]


def test_all_failed_fields_are_listed_together() -> None:
    result = evaluate_entra_join(
        _report(
            azure_ad_joined="NO",
            domain_joined="NO",
            device_auth_status="FAILED",
            azure_ad_prt="NO",
        )
    )

    assert result is not None
    assert result.detail["failed_fields"] == [
        "AzureAdJoined",
        "DomainJoined",
        "DeviceAuthStatus",
        "AzureAdPrt",
    ]
    assert result.message.count("expected") == 4


def test_agent_supplied_passed_flag_is_ignored() -> None:
    result = evaluate_entra_join(_report(azure_ad_prt="NO", passed=True))

    assert result is not None
    assert result.status is StageStatus.FAILED
    assert result.detail["passed"] is False


def test_no_readable_output_fails_with_the_recorded_error() -> None:
    result = evaluate_entra_join(
        {
            "entra_join": {
                "applicable": True,
                "collected": False,
                "error": "dsregcmd /status returned no readable output",
            }
        }
    )

    assert result is not None
    assert result.status is StageStatus.FAILED
    assert "could not be checked" in result.message
    assert "no readable output" in result.message
    assert result.detail["collected"] is False


def test_missing_or_malformed_block_is_not_evaluated() -> None:
    assert evaluate_entra_join({}) is None
    assert evaluate_entra_join({"entra_join": None}) is None
    assert evaluate_entra_join({"entra_join": "YES"}) is None


def test_non_windows_agent_marks_the_check_not_applicable() -> None:
    result = evaluate_entra_join(
        {"entra_join": {"applicable": False, "platform": "linux"}}
    )

    assert result is None


def test_device_compliance_keeps_software_behaviour_without_entra() -> None:
    report = {
        "software_checks": [
            {"id": "forticlient", "name": "FortiClient", "installed": True},
            {"id": "intune", "name": "Intune", "installed": True},
        ],
        "windows_activation": {"status": "Licensed", "status_code": 1},
    }

    result = evaluate_device_compliance(report, ["forticlient", "intune"])

    assert result.status is StageStatus.PASSED
    assert "entra_join" not in result.detail


def test_device_compliance_fails_when_entra_fails() -> None:
    result = evaluate_device_compliance(
        _report(azure_ad_prt="NO"), ["forticlient", "intune"]
    )

    assert result.status is StageStatus.FAILED
    assert "AzureAdPrt=NO (expected YES)" in result.message
    assert result.detail["entra_join"]["passed"] is False
    assert result.detail["activation_status"] == "Licensed"


def test_device_compliance_reports_software_and_entra_together() -> None:
    report = _report(domain_joined="NO", device_auth_status="FAILED")
    report["software_checks"] = [
        {"id": "forticlient", "name": "FortiClient", "installed": False},
        {"id": "intune", "name": "Intune", "installed": True},
    ]

    result = evaluate_device_compliance(report, ["forticlient", "intune"])

    assert result.status is StageStatus.FAILED
    assert "Missing required software: FortiClient." in result.message
    assert "DomainJoined=NO (expected YES)" in result.message
    assert "DeviceAuthStatus=FAILED (expected SUCCESS)" in result.message
    assert result.detail["missing_software"][0]["id"] == "forticlient"
    assert result.detail["entra_join"]["failed_fields"] == [
        "DomainJoined",
        "DeviceAuthStatus",
    ]
