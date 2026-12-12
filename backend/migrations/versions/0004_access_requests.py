"""Store reviewed role requests."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "access_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("requester", sa.String(80), sa.ForeignKey("users.username"), nullable=False),
        sa.Column("requested_role", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reviewer", sa.String(80), sa.ForeignKey("users.username")),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_access_requests_requester", "access_requests", ["requester"])
    op.create_index("uq_pending_access_request", "access_requests", ["requester"], unique=True,
                    postgresql_where=sa.text("status = 'Pending'"))


def downgrade():
    op.drop_table("access_requests")
