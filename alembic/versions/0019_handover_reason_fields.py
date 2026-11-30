"""Handover reason, recipient department / job title and replaced serial (D-92).

The imported HQ Console deliveries kept these facts only in the ``imported``
event; they become real columns so the analytics page can group by them.
"""
import sqlalchemy as sa
from alembic import op

revision = "0019_handover_reason_fields"
down_revision = "0018_maintenance_cost_amounts"
branch_labels = None
depends_on = None

REASONS = {
    "new hire": "new_hire",
    "replacement": "replacement",
    "general": "general",
    "intern": "intern",
}


def upgrade() -> None:
    with op.batch_alter_table("handovers") as batch:
        batch.add_column(sa.Column("handover_reason", sa.String(40), nullable=True))
        batch.add_column(sa.Column("recipient_department", sa.String(120), nullable=True))
        batch.add_column(sa.Column("recipient_job_title", sa.String(160), nullable=True))
        batch.add_column(sa.Column("replaced_serial", sa.String(100), nullable=True))

    bind = op.get_bind()
    events = sa.table("events", sa.column("handover_id", sa.Uuid()), sa.column("type", sa.String()), sa.column("detail", sa.JSON()))
    handovers = sa.table(
        "handovers",
        sa.column("id", sa.Uuid()),
        sa.column("handover_reason", sa.String()),
        sa.column("recipient_department", sa.String()),
        sa.column("recipient_job_title", sa.String()),
        sa.column("replaced_serial", sa.String()),
    )
    rows = bind.execute(
        sa.select(events.c.handover_id, events.c.detail).where(events.c.type == "imported")
    ).all()
    for handover_id, detail in rows:
        if not isinstance(detail, dict) or detail.get("source") != "hq-console":
            continue

        def clean(key: str, limit: int) -> str | None:
            value = " ".join(str(detail.get(key) or "").split())
            return value[:limit] or None

        raw = " ".join(str(detail.get("delivery_type") or "").split()).casefold()
        values = {
            "handover_reason": REASONS.get(raw) or ("other" if raw else None),
            "recipient_department": clean("department", 120),
            "recipient_job_title": clean("job_title", 160),
            "replaced_serial": clean("old_serial", 100),
        }
        bind.execute(sa.update(handovers).where(handovers.c.id == handover_id).values(**values))


def downgrade() -> None:
    with op.batch_alter_table("handovers") as batch:
        batch.drop_column("replaced_serial")
        batch.drop_column("recipient_job_title")
        batch.drop_column("recipient_department")
        batch.drop_column("handover_reason")
