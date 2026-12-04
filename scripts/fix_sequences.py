import os
import sys
from sqlalchemy import create_engine, text

def main(pg_url: str):
    print("Connecting to PostgreSQL...")
    engine = create_engine(pg_url)
    with engine.begin() as conn:
        for st in ["run_events", "decisions"]:
            res = conn.execute(text(f"""
                SELECT setval(pg_get_serial_sequence('{st}', 'id'), coalesce(max(id), 0) + 1, false)
                FROM {st}
            """))
            val = res.scalar()
            print(f"Sequence for {st} set to next: {val}")

        # Check if demo-user has memories. If not, copy from smoke-user for immediate UI visibility
        demo_mem_count = conn.execute(text("SELECT count(*) FROM memories WHERE owner_id = 'demo-user'")).scalar()
        print(f"demo-user memory count: {demo_mem_count}")
        if demo_mem_count == 0:
            print("Copying smoke-user memory to demo-user for web UI demo experience...")
            conn.execute(text("""
                INSERT INTO memories (id, owner_id, topic_key, query_text, title, summary, source_run_id, user_decision, saved_at)
                SELECT 'demo-memory-1', 'demo-user', topic_key, query_text, title, summary, source_run_id, user_decision, saved_at
                FROM memories WHERE owner_id = 'smoke-user'
                ON CONFLICT DO NOTHING
            """))
            conn.execute(text("""
                INSERT INTO evidence (id, owner_id, source_id, run_id, url, title, excerpt, recorded_at)
                SELECT 'demo-evidence-1', 'demo-user', 'vercel-ai-demo-user', NULL, url, title, excerpt, recorded_at
                FROM evidence WHERE owner_id = 'smoke-user'
                LIMIT 1
                ON CONFLICT DO NOTHING
            """))
            conn.execute(text("""
                INSERT INTO memory_evidence (owner_id, memory_id, evidence_id)
                VALUES ('demo-user', 'demo-memory-1', 'demo-evidence-1')
                ON CONFLICT DO NOTHING
            """))
            print("demo-user memory and evidence copied.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python fix_sequences.py <pg_url>")
        sys.exit(1)
    main(sys.argv[1])
