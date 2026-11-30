"""What the vendor did to a device, recorded per device when it comes back."""
import sqlalchemy as sa
from alembic import op

revision = "0017_vendor_work"
down_revision = "0016_pending_user"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("maintenance_info") as batch:
        batch.add_column(sa.Column("vendor_work", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("maintenance_info") as batch:
        batch.drop_column("vendor_work")
