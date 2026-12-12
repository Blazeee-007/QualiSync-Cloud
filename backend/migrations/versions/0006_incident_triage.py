"""Persist incident assignment and analyst findings."""

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("incidents", sa.Column("assignee", sa.String(80)))
    op.create_foreign_key("fk_incidents_assignee", "incidents", "users", ["assignee"], ["username"])
    op.add_column("incidents", sa.Column("root_cause", sa.Text()))


def downgrade():
    op.drop_column("incidents", "root_cause")
    op.drop_constraint("fk_incidents_assignee", "incidents", type_="foreignkey")
    op.drop_column("incidents", "assignee")
