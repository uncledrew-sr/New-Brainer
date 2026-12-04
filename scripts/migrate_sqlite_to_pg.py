"""Migrate data from local SQLite new_brainer.db to Cloud SQL PostgreSQL."""
import os
import sqlite3
import sys
from sqlalchemy import create_engine, text

def migrate(sqlite_path: str, pg_url: str):
    if not os.path.exists(sqlite_path):
        print(f"SQLite file {sqlite_path} does not exist.")
        return

    print(f"Connecting to SQLite: {sqlite_path}")
    sq_conn = sqlite3.connect(sqlite_path)
    sq_conn.row_factory = sqlite3.Row
    sq_cursor = sq_conn.cursor()

    print(f"Connecting to PostgreSQL...")
    pg_engine = create_engine(pg_url)

    # Tables in dependency order
    tables = [
        "profiles",
        "sources",
        "evidence",
        "runs",
        "run_events",
        "memories",
        "memory_evidence",
        "decisions",
        "user_sessions"
    ]

    with pg_engine.begin() as pg_conn:
        for table in tables:
            sq_cursor.execute(f"SELECT * FROM {table}")
            rows = sq_cursor.fetchall()
            if not rows:
                print(f"Table {table}: 0 rows, skipping.")
                continue

            columns = [col[0] for col in sq_cursor.description]
            col_names = ", ".join(columns)
            param_placeholders = ", ".join(f":{c}" for c in columns)

            insert_stmt = text(f"""
                INSERT INTO {table} ({col_names})
                VALUES ({param_placeholders})
                ON CONFLICT DO NOTHING
            """)

            row_dicts = [dict(r) for r in rows]
            # Convert boolean integer values if necessary
            for r in row_dicts:
                for k, v in r.items():
                    if isinstance(v, int) and k in ("allow_save", "enabled"):
                        r[k] = bool(v)

            pg_conn.execute(insert_stmt, row_dicts)
            print(f"Migrated {len(rows)} rows to table {table}.")

        # Reset sequences for auto-increment tables in PostgreSQL
        seq_tables = ["run_events", "decisions"]
        for st in seq_tables:
            pg_conn.execute(text(f"""
                SELECT setval(pg_get_serial_sequence('{st}', 'id'), coalesce(max(id), 0) + 1, false)
                FROM {st}
            """))
            print(f"Reset sequence for table {st}.")

    print("Data migration completed successfully.")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python migrate_sqlite_to_pg.py <sqlite_path> <pg_url>")
        sys.exit(1)
    migrate(sys.argv[1], sys.argv[2])
