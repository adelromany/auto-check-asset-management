"""One name per device model (D-89).

Snipe-IT names models without the maker ("Latitude 5440"), so the portal
follows it: a leading Dell / HP / Lenovo is dropped when a known product
family follows, and the family word gets its usual spelling. Pure, no I/O.
"""

from __future__ import annotations

import re

MAKERS: tuple[str, ...] = ("dell", "hp", "lenovo")
FAMILIES: dict[str, str] = {
    key.casefold(): key
    for key in (
        "Latitude", "Precision", "Vostro", "OptiPlex", "ZBook", "EliteBook",
        "ProBook", "ThinkPad", "IdeaPad",
    )
}


def canonical_model(name: str | None) -> str:
    """Return the Snipe-IT style name of ``name`` (empty input gives an empty string)."""
    text = re.sub(r"\s+", " ", (name or "").strip())
    if not text:
        return ""
    words = text.split(" ")
    if len(words) > 1 and words[0].casefold() in MAKERS and words[1].casefold() in FAMILIES:
        words = words[1:]
    if words[0].casefold() in FAMILIES:
        words[0] = FAMILIES[words[0].casefold()]
    return " ".join(words)
