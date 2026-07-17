import sqlite3
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"


EXPECTED_TABLES = [
    "source_documents",
    "cpt_mentions",
    "guideline_chunks",
    "time_rules",
    "mdm_rules",
    "documentation_rules",
    "cpt_ranges",
    "icd_rules",
    "em_categories",
    "table_references",
    "kb_embeddings",
    "build_log",
]


def table_exists(cursor, table_name):
    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
    """, (table_name,))
    return cursor.fetchone() is not None


def count_rows(cursor, table_name):
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    return cursor.fetchone()[0]


def get_columns(cursor, table_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    return [row[1] for row in cursor.fetchall()]


def show_group_counts(cursor, table_name):
    columns = get_columns(cursor, table_name)

    group_column = None

    for possible_column in [
        "source_type",
        "category",
        "category_key",
        "reference_type",
        "rule_type",
        "chunk_type",
        "context_type",
        "embedding_model",
    ]:
        if possible_column in columns:
            group_column = possible_column
            break

    if not group_column:
        return

    cursor.execute(f"""
        SELECT {group_column}, COUNT(*) AS count
        FROM {table_name}
        GROUP BY {group_column}
        ORDER BY count DESC
    """)

    rows = cursor.fetchall()

    if not rows:
        return

    print(f"  {group_column} counts:")
    for value, count in rows:
        print(f"    {value}: {count}")
    print()


def show_sample_rows(cursor, table_name, limit=3):
    cursor.execute(f"SELECT * FROM {table_name} LIMIT {limit}")
    rows = cursor.fetchall()
    column_names = [description[0] for description in cursor.description]

    if not rows:
        print("  No rows found.")
        return

    for row_number, row in enumerate(rows, start=1):
        print(f"  Sample row {row_number}:")
        for column_name, value in zip(column_names, row):
            value_text = str(value)
            if column_name == "embedding_json":
                value_text = "[embedding vector hidden for readability]"
            elif len(value_text) > 250:
                value_text = value_text[:250] + "..."
            print(f"    {column_name}: {value_text}")
        print()


def main():
    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    print()
    print("CODING KNOWLEDGE BASE SUMMARY")
    print("=" * 60)
    print(f"Database: {DATABASE_PATH}")
    print()

    for table_name in EXPECTED_TABLES:
        print("-" * 60)
        print(f"Table: {table_name}")

        if not table_exists(cursor, table_name):
            print("  Status: MISSING")
            print()
            continue

        row_count = count_rows(cursor, table_name)
        print("  Status: FOUND")
        print(f"  Rows: {row_count}")

        show_group_counts(cursor, table_name)

    print("-" * 60)
    print()
    print("DETAILED SAMPLES")
    print("=" * 60)

    for table_name in EXPECTED_TABLES:
        if not table_exists(cursor, table_name):
            continue

        print()
        print("-" * 60)
        print(f"Sample data from: {table_name}")
        show_sample_rows(cursor, table_name, limit=3)

    conn.close()


if __name__ == "__main__":
    main()