"""Maintenance prices: VAT arithmetic shared by the service and the mock tool.

Money is EGP with two decimals. Pure, no I/O.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
MAX_PRICE = Decimal("1000000")


def money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def after_tax(before_tax: Decimal | int | float | str, vat_rate: Decimal | float | str) -> Decimal:
    """The price including VAT, rounded to 2 decimals (half up)."""
    return money(Decimal(str(before_tax)) * (Decimal("1") + Decimal(str(vat_rate))))
