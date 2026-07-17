from pathlib import Path
import os
import sqlite3


PROJECT_DIR = str(Path(__file__).resolve().parent.parent)
DB_PATH = os.path.join(PROJECT_DIR, "database", "coding_knowledge_base.sqlite")


def print_rows(title, rows):
    print()
    print(title)
    print("=" * len(title))

    if not rows:
        print("No rows found.")
        return

    for row in rows:
        print(row)


def main():
    if not os.path.exists(DB_PATH):
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM source_documents")
    print(f"Source documents: {cur.fetchone()[0]}")

    cur.execute("SELECT COUNT(*) FROM cpt_mentions")
    print(f"CPT mentions: {cur.fetchone()[0]}")

    cur.execute("SELECT COUNT(*) FROM guideline_chunks")
    print(f"Guideline chunks: {cur.fetchone()[0]}")

    cur.execute("""
        SELECT page_number, cpt_code, context_type, substr(context, 1, 180)
        FROM cpt_mentions
        ORDER BY page_number, cpt_code
        LIMIT 20
    """)
    print_rows("Sample CPT Mentions", cur.fetchall())

    cur.execute("""
        SELECT page_number, chunk_id, chunk_type, word_count, substr(chunk_text, 1, 220)
        FROM guideline_chunks
        ORDER BY page_number, chunk_number_on_page
        LIMIT 20
    """)
    print_rows("Sample Guideline Chunks", cur.fetchall())

    print()
    print("Search examples")
    print("===============")

    search_terms = [
        "medical decision making",
        "documentation",
        "unlisted",
        "time",
    ]

    for term in search_terms:
        cur.execute("""
            SELECT page_number, chunk_id, chunk_type, substr(chunk_text, 1, 220)
            FROM guideline_chunks
            WHERE lower(chunk_text) LIKE ?
            ORDER BY page_number
            LIMIT 5
        """, (f"%{term.lower()}%",))

        rows = cur.fetchall()
        print_rows(f"Results for: {term}", rows)

    conn.close()


if __name__ == "__main__":
    main()