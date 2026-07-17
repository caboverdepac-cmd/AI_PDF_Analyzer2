import sqlite3
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"


def main():

    if not DATABASE_PATH.exists():
        print("Database not found")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type='table'
        ORDER BY name
    """)

    tables = [row[0] for row in cursor.fetchall()]

    print()
    print("TABLES")
    print("=" * 60)

    for table in tables:
        print(table)

    print()

    if "kb_embeddings" not in tables:
        print("kb_embeddings table NOT FOUND")
        conn.close()
        return

    cursor.execute("""
        SELECT COUNT(*)
        FROM kb_embeddings
    """)

    count = cursor.fetchone()[0]

    print(f"kb_embeddings rows: {count}")
    print()

    cursor.execute("""
        SELECT
            source_table,
            source_type,
            embedding_dimension
        FROM kb_embeddings
        LIMIT 5
    """)

    rows = cursor.fetchall()

    for row in rows:
        print(row)

    conn.close()


if __name__ == "__main__":
    main()