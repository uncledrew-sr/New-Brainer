"""Add domains column to profiles table."""
from alembic import op
import sqlalchemy as sa

revision = "004_profile_domains"
down_revision = "003_user_sessions"


def upgrade():
    cols = [c["name"] for c in sa.inspect(op.get_bind()).get_columns("profiles")]
    if "domains" not in cols:
        op.add_column("profiles", sa.Column("domains", sa.Text(), nullable=False, server_default='["tech"]'))


def downgrade():
    op.drop_column("profiles", "domains")
