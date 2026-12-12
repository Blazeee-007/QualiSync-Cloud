"""Persist periodic reconciliation configuration."""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "reconciliation_schedules",
        sa.Column("id", sa.String(16), primary_key=True),
        sa.Column("owner", sa.String(80), sa.ForeignKey("users.username"), nullable=False),
        sa.Column("interval_minutes", sa.Integer(), nullable=False),
        sa.Column("next_run", sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table("reconciliation_schedules")
