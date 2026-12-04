"""Correlate real nested tool start and return events."""
from alembic import op
import sqlalchemy as sa

revision = "002_call_links"
down_revision = "001_ownership"


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("run_events")}
    for name in ("call_id", "parent_call_id"):
        if name not in columns:
            op.add_column("run_events", sa.Column(name, sa.String(128), nullable=True))


def downgrade():
    with op.batch_alter_table("run_events") as batch:
        batch.drop_column("parent_call_id")
        batch.drop_column("call_id")
