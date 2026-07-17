import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"


def search_icd10(query, limit=25):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    query = query.strip()

    if not query:
        conn.close()
        return []

    like_query = f"%{query}%"

    cur.execute("""
        SELECT
            code,
            description,
            chapter
        FROM icd10_codes
        WHERE
            code LIKE ?
            OR raw_code LIKE ?
            OR description LIKE ?
        ORDER BY
            CASE
                WHEN code = ? THEN 1
                WHEN raw_code = ? THEN 2
                WHEN code LIKE ? THEN 3
                WHEN raw_code LIKE ? THEN 4
                WHEN description LIKE ? THEN 5
                ELSE 6
            END,
            code
        LIMIT ?
    """, (
        like_query,
        like_query,
        like_query,
        query.upper(),
        query.upper(),
        f"{query.upper()}%",
        f"{query.upper()}%",
        like_query,
        limit,
    ))

    rows = cur.fetchall()
    conn.close()
    return rows


def print_results(rows):
    if not rows:
        print()
        print("No ICD-10 matches found.")
        return

    print()
    print(f"Matches found: {len(rows)}")
    print("-" * 100)

    for code, description, chapter in rows:
        print(f"{code:<10} {description}")
        print(f"{'':<10} Chapter: {chapter}")
        print()


def main():
    print()
    print("Local ICD-10-CM Search")
    print("=" * 100)
    print(f"Database: {DB_PATH}")
    print()
    print("Type an ICD code or diagnosis phrase.")
    print("Examples:")
    print("  chronic rhinitis")
    print("  dysphagia")
    print("  J31.0")
    print()
    print("Type q to quit.")
    print()

    if not DB_PATH.exists():
        print("ERROR: Database not found.")
        print(DB_PATH)
        return

    while True:
        query = input("ICD search: ").strip()

        if query.lower() in ["q", "quit", "exit"]:
            print()
            print("Exiting ICD search.")
            break

        if not query:
            continue

        rows = search_icd10(query)
        print_results(rows)


if __name__ == "__main__":
    main()