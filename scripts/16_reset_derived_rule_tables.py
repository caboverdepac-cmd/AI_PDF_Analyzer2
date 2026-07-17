import sqlite3
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"


TABLES_TO_RESET = [
    "cpt_ranges",
    "icd_rules",
]


def main():
    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    print("This script will delete and recreate selected derived rule tables.")
    print()
    print("Database:")
    print(f"  {DATABASE_PATH}")
    print()
    print("Tables to reset:")
    for table in TABLES_TO_RESET:
        print(f"  - {table}")
    print()

    confirmation = input("Type RESET to continue: ").strip()

    if confirmation != "RESET":
        print("Cancelled. No tables were changed.")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    for table in TABLES_TO_RESET:
        cursor.execute(f"DROP TABLE IF EXISTS {table}")
        print(f"Dropped table if it existed: {table}")

    conn.commit()
    conn.close()

    print()
    print("Reset complete.")
    print()
    print("Next, rerun:")
    print("  python scripts\\13_extract_cpt_ranges.py")
    print("  python scripts\\14_extract_icd_references.py")
    print("  python scripts\\15_query_kb_summary.py")


if __name__ == "__main__":
    main()