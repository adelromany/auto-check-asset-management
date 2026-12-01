"""Configuration defaults used by the V2 workflows."""

from app import config


def test_maintenance_and_ready_status_defaults() -> None:
    assert config.SNIPEIT_STATUS_MAINTENANCE == "Maintenance"
    assert config.SNIPEIT_STATUS_READY == "Ready to deploy"


def test_snipeit_url_accepts_origin_and_pasted_endpoint() -> None:
    normalize = config._normalize_snipeit_url
    assert normalize("https://assets.btechlabs.io") == "https://assets.btechlabs.io"
    assert normalize("https://assets.btechlabs.io/") == "https://assets.btechlabs.io"
    assert (
        normalize("https://assets.btechlabs.io/api/v1/hardware")
        == "https://assets.btechlabs.io"
    )
    assert normalize("https://assets.btechlabs.io/api/v1") == "https://assets.btechlabs.io"
    # A Snipe-IT install hosted under a sub-path keeps that prefix.
    assert (
        normalize("https://example.test/snipeit/api/v1/hardware")
        == "https://example.test/snipeit"
    )
