"""Track SLA notification delivery for the current incident occurrence."""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("incidents", sa.Column("sla_notified_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("incidents", "sla_notified_at")
