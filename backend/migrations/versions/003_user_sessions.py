"""Add user_sessions table for authenticated sessions."""
from alembic import op
import sqlalchemy as sa

revision = "003_user_sessions"
down_revision = "002_call_links"


def upgrade():
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "user_sessions" not in tables:
        op.create_table(
            "user_sessions",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("owner_id", sa.String(128), sa.ForeignKey("profiles.owner_id"), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
            sa.Column("user_agent", sa.String(256), nullable=True),
        )


def downgrade():
    op.drop_table("user_sessions")
