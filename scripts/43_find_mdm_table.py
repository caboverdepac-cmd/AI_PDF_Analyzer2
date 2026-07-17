import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "database" / "coding_knowledge_base.sqlite"

SEARCH_TERMS = [
    "prescription drug management",
    "chronic illness with exacerbation",
    "independent historian",
    "moderate",
    "high",
    "low",
    "straightforward"
]

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

for term in SEARCH_TERMS:

    print("\n")
    print("=" * 100)
    print(f"SEARCH TERM: {term}")
    print("=" * 100)

    cur.execute("""
        SELECT
            id,
            page_number,
            chunk_type,
            chunk_text
        FROM guideline_chunks
        WHERE LOWER(chunk_text) LIKE ?
        LIMIT 20
    """, (f"%{term.lower()}%",))

    rows = cur.fetchall()

    if not rows:
        print("No matches.")
        continue

    for row in rows:
        print("\n" + "-" * 100)
        print(f"ID: {row['id']}")
        print(f"PAGE: {row['page_number']}")
        print(f"TYPE: {row['chunk_type']}")
        print()
        print(row["chunk_text"])

conn.close()