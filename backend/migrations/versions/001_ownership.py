"""Adopt existing databases and enforce owner-scoped references."""
from alembic import op
import sqlalchemy as sa
from app.models import Base

revision = "001_ownership"
down_revision = None


def upgrade():
    connection = op.get_bind()
    if "profiles" not in sa.inspect(connection).get_table_names():
        Base.metadata.create_all(connection)
        return
    owners = {"evidence": ("sources", "source_id"), "run_events": ("runs", "run_id"), "decisions": ("runs", "run_id"), "memory_evidence": ("memories", "memory_id")}
    for table, (parent, key) in owners.items():
        op.add_column(table, sa.Column("owner_id", sa.String(128), nullable=True))
        connection.execute(sa.text(f"UPDATE {table} SET owner_id = (SELECT owner_id FROM {parent} WHERE {parent}.id = {table}.{key})"))
        if connection.scalar(sa.text(f"SELECT count(*) FROM {table} WHERE owner_id IS NULL")):
            raise RuntimeError(f"Ownership backfill failed for {table}; preserve and repair orphan records")
    for table in ("sources", "runs", "evidence", "memories"):
        with op.batch_alter_table(table) as batch:
            batch.create_unique_constraint(f"uq_{table}_owner_id", ["owner_id", "id"])
    for table in ("evidence", "run_events", "memories", "memory_evidence", "decisions"):
        model = Base.metadata.tables[table]
        for constraint in model.foreign_key_constraints:
            columns = [column.name for column in constraint.columns]
            if "owner_id" not in columns or len(columns) != 2:
                continue
            targets = [element.target_fullname.split(".") for element in constraint.elements]
            parent = targets[0][0]
            condition = " AND ".join(f"p.{target[1]} = c.{column}" for target, column in zip(targets, columns))
            nullable_key = columns[1]
            invalid = connection.scalar(sa.text(f"SELECT count(*) FROM {table} c WHERE c.{nullable_key} IS NOT NULL AND NOT EXISTS (SELECT 1 FROM {parent} p WHERE {condition})"))
            if invalid:
                raise RuntimeError(f"Cross-owner references in {table}; migration stopped")
            with op.batch_alter_table(table) as batch:
                batch.create_foreign_key(f"fk_{table}_{nullable_key}_owner", parent, columns, [t[1] for t in targets])
        if table in owners:
            with op.batch_alter_table(table) as batch:
                batch.alter_column("owner_id", existing_type=sa.String(128), nullable=False)


def downgrade():
    raise RuntimeError("Ownership migration requires a reviewed database backup for downgrade")
