from pathlib import Path
import os
import sqlite3
import json
import requests
import shutil
from datetime import datetime

DB_PATH = str(Path(__file__).resolve().parent.parent / "database" / "coding_knowledge_base.sqlite")
BACKUP_DIR = str(Path(__file__).resolve().parent.parent / "database" / "backups")

OLLAMA_URL = "http://localhost:11434/api/embeddings"
EMBEDDING_MODEL = "nomic-embed-text"


def backup_database():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(
        BACKUP_DIR,
        f"coding_knowledge_base_before_full_embedding_rebuild_{timestamp}.sqlite"
    )
    shutil.copy2(DB_PATH, backup_path)
    return backup_path


def get_embedding(text):
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": EMBEDDING_MODEL,
            "prompt": text
        },
        timeout=120
    )
    response.raise_for_status()
    data = response.json()
    return data["embedding"]


def main():
    print()
    print("Full KB Embedding Rebuild")
    print("=" * 80)

    backup_path = backup_database()
    print("Database backup created:")
    print(f"  {backup_path}")
    print()

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("""
        SELECT id, source_table, source_id, source_type, text_for_embedding
        FROM kb_embeddings
        ORDER BY id
    """)
    existing_rows = cur.fetchall()

    print(f"Existing embedding rows found: {len(existing_rows)}")
    print("Deleting old embedding rows...")
    cur.execute("DELETE FROM kb_embeddings")
    con.commit()

    rebuilt = 0
    failed = 0

    for old_id, source_table, source_id, source_type, text_for_embedding in existing_rows:
        try:
            text = str(text_for_embedding or "").strip()

            if not text:
                print(f"SKIP empty text: {source_table} ID {source_id}")
                failed += 1
                continue

            embedding = get_embedding(text)
            embedding_json = json.dumps(embedding)
            embedding_dimension = len(embedding)

            cur.execute("""
                INSERT INTO kb_embeddings (
                    source_table,
                    source_id,
                    source_type,
                    embedding_model,
                    text_for_embedding,
                    embedding_json,
                    embedding_dimension,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                source_table,
                source_id,
                source_type,
                EMBEDDING_MODEL,
                text,
                embedding_json,
                embedding_dimension,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ))

            rebuilt += 1

            if rebuilt % 10 == 0:
                con.commit()
                print(f"Rebuilt embeddings: {rebuilt}/{len(existing_rows)}")

        except Exception as e:
            failed += 1
            print(f"FAILED: {source_table} ID {source_id}")
            print(f"  {e}")

    con.commit()

    cur.execute("SELECT COUNT(*) FROM kb_embeddings")
    total_embeddings = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM kb_embeddings
        WHERE embedding_json IS NULL OR TRIM(embedding_json) = ''
    """)
    missing_embeddings = cur.fetchone()[0]

    con.close()

    print()
    print("Embedding rebuild complete")
    print("=" * 80)
    print(f"Rebuilt:              {rebuilt}")
    print(f"Failed/skipped:       {failed}")
    print(f"Total embeddings now: {total_embeddings}")
    print(f"Missing embeddings:   {missing_embeddings}")
    print()
    print("Next commands:")
    print(r"python scripts\37_embedding_coverage_report.py")
    print(r"python scripts\40_semantic_kb_search.py")


if __name__ == "__main__":
    main()