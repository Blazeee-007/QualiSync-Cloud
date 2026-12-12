"""Store W3C trace context for asynchronous requests."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("outbox", sa.Column("traceparent", sa.String(55)))


def downgrade():
    op.drop_column("outbox", "traceparent")
