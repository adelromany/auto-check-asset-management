"""Put realistic MOCK prices on returned maintenance visits (EGP, before tax).

The owner has no invoices yet, so the spend charts need believable numbers.
The price depends on the fault category (and is x1.8 for a MacBook), is
deterministic (seeded by serial) and rounded to 50. Rows are flagged
``cost_is_mock = true`` so the screens show a "Mock prices" badge and
``--remove`` can clear exactly these and nothing real.

    python tools/seed_mock_costs.py              # dry run: print what would be set
    python tools/seed_mock_costs.py --apply      # write prices to DATABASE_URL
    python tools/seed_mock_costs.py --remove     # clear mock prices only
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Price range before tax, EGP, per fault category (name casefolded).
RANGES: dict[str, tuple[int, int]] = {
    "hinge / body": (900, 1800),
    "keyboard": (1200, 2500),
    "screen": (2500, 6500),
    "battery": (1800, 3500),
    "charger / power": (400, 1200),
    "won't power on": (3500, 9000),
    "motherboard": (3500, 9000),
    "overheating": (500, 1200),
    "ports": (600, 1500),
    "bios / boot": (300, 800),
    "os / software": (300, 800),
}
DEFAULT_RANGE = (700, 2000)  # Not set, Other and anything unlisted
MAC_FACTOR = Decimal("1.8")


def mock_price(serial: str, fault: str | None, model: str | None, salt: str = "") -> Decimal:
    """A deterministic price before tax: same inputs, same number, rounded to 50."""
    low, high = RANGES.get((fault or "").strip().casefold(), DEFAULT_RANGE)
    digest = hashlib.sha256(f"{serial.strip().casefold()}|{salt}".encode()).digest()
    raw = Decimal(low + int.from_bytes(digest[:4], "big") % (high - low + 1))
    if (model or "").strip().casefold().startswith("macbook"):
        raw *= MAC_FACTOR
    return (raw / 50).quantize(Decimal("1")) * 50


async def _rows(connection, only_unpriced: bool):
    from sqlalchemy import text

    sql = (
        "SELECT h.id, h.device_serial, h.device_model, m.diagnosis_category, m.returned_date "
        "FROM handovers h JOIN maintenance_info m ON m.handover_id = h.id "
        "WHERE h.kind = 'maintenance' AND h.status != 'cancelled' AND m.returned_date IS NOT NULL"
    )
    if only_unpriced:
        sql += " AND m.cost_before_tax IS NULL AND m.cost_after_tax IS NULL"
    return (await connection.execute(text(sql + " ORDER BY h.device_serial, m.returned_date"))).all()


async def seed(database_url: str, *, apply: bool) -> tuple[int, Decimal, Counter]:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from app import config
    from app.domain.maintenance_costs import after_tax

    engine = create_async_engine(database_url)
    count, total, faults = 0, Decimal("0"), Counter()
    try:
        async with engine.begin() as connection:
            for case_id, serial, model, fault, returned in await _rows(connection, True):
                before = mock_price(serial, fault, model, salt=str(returned))
                after = after_tax(before, config.MAINT_VAT_RATE)
                count += 1
                total += after
                faults[fault or "Not set"] += 1
                if apply:
                    await connection.execute(
                        text(
                            "UPDATE maintenance_info SET cost_before_tax = :before, "
                            "cost_after_tax = :after, cost_is_mock = :mock WHERE handover_id = :id"
                        ),
                        {"before": str(before), "after": str(after), "mock": True, "id": case_id},
                    )
    finally:
        await engine.dispose()
    return count, total, faults


async def remove(database_url: str) -> int:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            result = await connection.execute(
                text(
                    "UPDATE maintenance_info SET cost_before_tax = NULL, cost_after_tax = NULL, "
                    "cost_is_mock = :off WHERE cost_is_mock = :on"
                ),
                {"off": False, "on": True},
            )
            return result.rowcount or 0
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--database-url", default=None, help="Portal DATABASE_URL (default: app config)")
    parser.add_argument("--apply", action="store_true", help="Write the mock prices")
    parser.add_argument("--remove", action="store_true", help="Clear mock prices (cost_is_mock = true only)")
    args = parser.parse_args(argv)
    from app import config

    url = args.database_url or config.DATABASE_URL
    if args.remove:
        print(f"Cleared mock prices on {asyncio.run(remove(url))} visits.")
        return 0
    count, total, faults = asyncio.run(seed(url, apply=args.apply))
    verb = "Set" if args.apply else "Would set"
    print(f"{verb} mock prices on {count} returned visits without a price "
          f"(total after {config.MAINT_VAT_RATE:.0%} VAT: EGP {total:,.2f}).")
    for name, number in faults.most_common():
        print(f"  {number:4d}  {name}")
    if not args.apply:
        print("Dry run. Use --apply to write.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
