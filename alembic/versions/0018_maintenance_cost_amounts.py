"""Maintenance price per visit (EGP), before and after tax, plus a mock flag."""
import sqlalchemy as sa
from alembic import op

revision = "0018_maintenance_cost_amounts"
down_revision = "0017_vendor_work"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("maintenance_info") as batch:
        batch.add_column(sa.Column("cost_before_tax", sa.Numeric(12, 2), nullable=True))
        batch.add_column(sa.Column("cost_after_tax", sa.Numeric(12, 2), nullable=True))
        batch.add_column(
            sa.Column("cost_is_mock", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    with op.batch_alter_table("maintenance_info") as batch:
        batch.drop_column("cost_is_mock")
        batch.drop_column("cost_after_tax")
        batch.drop_column("cost_before_tax")
