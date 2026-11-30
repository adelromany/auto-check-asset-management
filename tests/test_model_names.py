"""One name per model: Snipe-IT style, without the maker (D-89)."""

import pytest

from app.domain.model_names import canonical_model


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Dell Latitude 5440", "Latitude 5440"),
        ("Latitude 5440", "Latitude 5440"),
        ("  dell   latitude  5440 ", "Latitude 5440"),
        ("HP ZBook Firefly 15 G7", "ZBook Firefly 15 G7"),
        ("HP ZBOOK Firefly 15 G7", "ZBook Firefly 15 G7"),
        ("HP EliteBook 830 G8", "EliteBook 830 G8"),
        ("Lenovo ThinkPad E14 Gen 7", "ThinkPad E14 Gen 7"),
        ("Probook 450 G7", "ProBook 450 G7"),
        ("Dell Pro 14", "Dell Pro 14"),
        ("MacBook Pro 14 M4 Pro (A3401)", "MacBook Pro 14 M4 Pro (A3401)"),
        ("Unknown", "Unknown"),
        ("", ""),
        (None, ""),
    ],
)
def test_canonical_model(raw, expected) -> None:
    assert canonical_model(raw) == expected
