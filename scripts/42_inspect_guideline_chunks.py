import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "database" / "coding_knowledge_base.sqlite"

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

print("\nGUIDELINE_CHUNKS COLUMNS")
print("=" * 80)

cur.execute("PRAGMA table_info(guideline_chunks)")

columns = cur.fetchall()

for col in columns:
    print(
        f"{col['cid']:2d} | "
        f"{col['name']:<25} | "
        f"{col['type']}"
    )

print("\n")
print("FIRST 25 ROWS")
print("=" * 80)

cur.execute("SELECT * FROM guideline_chunks LIMIT 25")

rows = cur.fetchall()

for row in rows:
    print("\n" + "-" * 80)

    row_dict = dict(row)

    for key, value in row_dict.items():
        print(f"{key}: {value}")

conn.close()