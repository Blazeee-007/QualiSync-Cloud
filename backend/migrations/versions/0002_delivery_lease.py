"""Keep confirmed work recoverable until the worker commits."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("outbox", sa.Column("lease_until", sa.DateTime(timezone=True)))
    op.execute("""
        INSERT INTO outbox (transaction_id, available)
        SELECT id, CURRENT_TIMESTAMP FROM transactions
        WHERE status IN ('Queued', 'Retrying', 'Replayed')
        ON CONFLICT (transaction_id) DO NOTHING
    """)


def downgrade():
    op.drop_column("outbox", "lease_until")
