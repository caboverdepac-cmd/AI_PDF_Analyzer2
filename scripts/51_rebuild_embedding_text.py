from pathlib import Path
import os
import sqlite3
import shutil
from datetime import datetime

DB_PATH = str(Path(__file__).resolve().parent.parent / "database" / "coding_knowledge_base.sqlite")
BACKUP_DIR = str(Path(__file__).resolve().parent.parent / "database" / "backups")

IMPORTANT_FIELDS = [
    "pdf_base",
    "page_number",
    "section_title",
    "chunk_type",
    "rule_type",
    "category",
    "code",
    "cpt_code",
    "cpt_codes",
    "icd_code",
    "icd_codes",
    "description",
    "title",
    "heading",
    "subheading",
    "source_file",
    "chunk_text",
    "rule_text",
    "text",
    "content",
]


def backup_database():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(
        BACKUP_DIR,
        f"coding_knowledge_base_before_embedding_text_rebuild_fixed_{timestamp}.sqlite"
    )
    shutil.copy2(DB_PATH, backup_path)
    return backup_path


def clean_value(value):
    if value is None:
        return ""
    value = str(value).replace("\r", " ").replace("\n", " ")
    value = " ".join(value.split())
    return value.strip()


def get_columns(cur, table_name):
    cur.execute(f"PRAGMA table_info({table_name})")
    return [row[1] for row in cur.fetchall()]


def fetch_source_row(cur, table_name, source_id):
    columns = get_columns(cur, table_name)
    if not columns:
        return None

    cur.execute(f"SELECT * FROM {table_name} WHERE id = ?", (source_id,))
    row = cur.fetchone()

    if row is None:
        return None

    return dict(zip(columns, row))


def build_enriched_text(source_table, source_type, row):
    parts = []

    parts.append(f"Source table: {source_table}")
    parts.append(f"Source type: {source_type}")

    for field in IMPORTANT_FIELDS:
        if field in row:
            value = clean_value(row.get(field))
            if value:
                label = field.replace("_", " ").title()
                parts.append(f"{label}: {value}")

    extra_parts = []

    for key, value in row.items():
        if key in IMPORTANT_FIELDS:
            continue
        if key in ["id", "document_id", "created_at"]:
            continue

        cleaned = clean_value(value)
        if cleaned:
            label = key.replace("_", " ").title()
            extra_parts.append(f"{label}: {cleaned}")

    if extra_parts:
        parts.append("Additional metadata:")
        parts.extend(extra_parts)

    return "\n".join(parts).strip()


def main():
    print()
    print("Rebuilding enriched embedding text")
    print("=" * 80)

    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    backup_path = backup_database()
    print("Database backup created:")
    print(f"  {backup_path}")
    print()

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
        SELECT id, source_table, source_id, source_type
        FROM kb_embeddings
        ORDER BY id
    """)

    embedding_rows = cur.fetchall()

    total = len(embedding_rows)
    updated = 0
    missing_sources = 0
    unchanged = 0

    print(f"Embedding rows found: {total}")
    print()

    for embedding_id, source_table, source_id, source_type in embedding_rows:
        row = fetch_source_row(cur, source_table, source_id)

        if row is None:
            print(f"Missing source row: embedding_id={embedding_id}, table={source_table}, source_id={source_id}")
            missing_sources += 1
            continue

        enriched_text = build_enriched_text(source_table, source_type, row)

        if not enriched_text:
            unchanged += 1
            continue

        cur.execute("""
            UPDATE kb_embeddings
            SET text_for_embedding = ?,
                created_at = ?
            WHERE id = ?
        """, (
            enriched_text,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            embedding_id
        ))

        updated += 1

    con.commit()

    cur.execute("SELECT COUNT(*) FROM kb_embeddings")
    total_embeddings = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM kb_embeddings
        WHERE text_for_embedding IS NULL OR TRIM(text_for_embedding) = ''
    """)
    empty_text_rows = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM kb_embeddings
        WHERE embedding_json IS NULL OR TRIM(embedding_json) = ''
    """)
    missing_embedding_json = cur.fetchone()[0]

    con.close()

    print()
    print("Embedding text rebuild complete")
    print("=" * 80)
    print(f"Total embedding rows:          {total_embeddings}")
    print(f"Updated text rows:             {updated}")
    print(f"Missing source rows:           {missing_sources}")
    print(f"Unchanged rows:                {unchanged}")
    print(f"Empty text_for_embedding rows: {empty_text_rows}")
    print(f"Missing embedding_json rows:   {missing_embedding_json}")
    print()
    print("IMPORTANT:")
    print("This script enriched text_for_embedding only.")
    print("It did not clear embedding_json because your database schema does not allow NULL embedding_json.")
    print()
    print("Next:")
    print(r"Run semantic search again first:")
    print(r"python scripts\40_semantic_kb_search.py")


if __name__ == "__main__":
    main()