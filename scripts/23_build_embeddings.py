import json
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)

OLLAMA_MODEL = "nomic-embed-text"
OLLAMA_EMBEDDING_URL = "http://localhost:11434/api/embeddings"


SOURCE_TABLES = [
    ("guideline_chunks", "id", "chunk_text", "guideline_chunk"),
    ("time_rules", "id", "rule_text", "time_rule"),
    ("mdm_rules", "id", "rule_text", "mdm_rule"),
    ("documentation_rules", "id", "rule_text", "documentation_rule"),
    ("cpt_ranges", "id", "context", "cpt_range"),
    ("icd_rules", "id", "context", "icd_rule"),
    ("em_categories", "id", "context", "em_category"),
    ("table_references", "id", "context", "table_reference"),
]


def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def table_exists(cursor, table_name):
    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
    """, (table_name,))
    return cursor.fetchone() is not None


def column_exists(cursor, table_name, column_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = [row[1] for row in cursor.fetchall()]
    return column_name in columns


def create_embeddings_table(conn):
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS kb_embeddings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_table TEXT NOT NULL,
            source_id INTEGER NOT NULL,
            source_type TEXT NOT NULL,
            embedding_model TEXT NOT NULL,
            text_for_embedding TEXT NOT NULL,
            embedding_json TEXT NOT NULL,
            embedding_dimension INTEGER,
            created_at TEXT,
            UNIQUE(source_table, source_id, embedding_model)
        )
    """)

    conn.commit()


def get_rows_to_embed(cursor):
    rows = []

    for table_name, id_column, text_column, source_type in SOURCE_TABLES:
        if not table_exists(cursor, table_name):
            print(f"Skipping missing table: {table_name}")
            continue

        if not column_exists(cursor, table_name, id_column):
            print(f"Skipping {table_name}: missing column {id_column}")
            continue

        if not column_exists(cursor, table_name, text_column):
            print(f"Skipping {table_name}: missing column {text_column}")
            continue

        cursor.execute(f"""
            SELECT {id_column}, {text_column}
            FROM {table_name}
            WHERE {text_column} IS NOT NULL
            AND TRIM({text_column}) != ''
        """)

        table_rows = cursor.fetchall()
        print(f"{table_name}: {len(table_rows)} candidate rows")

        for source_id, text_value in table_rows:
            rows.append({
                "source_table": table_name,
                "source_id": source_id,
                "source_type": source_type,
                "text_for_embedding": str(text_value).strip(),
            })

    return rows


def already_embedded(cursor, source_table, source_id):
    cursor.execute("""
        SELECT id
        FROM kb_embeddings
        WHERE source_table = ?
        AND source_id = ?
        AND embedding_model = ?
    """, (source_table, source_id, OLLAMA_MODEL))

    return cursor.fetchone() is not None


def get_ollama_embedding(text):
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": text,
    }

    data = json.dumps(payload).encode("utf-8")

    request = urllib.request.Request(
        OLLAMA_EMBEDDING_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            response_text = response.read().decode("utf-8")
            result = json.loads(response_text)
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not connect to Ollama. Make sure Ollama is running. Error: {error}")

    if "embedding" not in result:
        raise RuntimeError(f"Ollama response did not include embedding: {result}")

    return result["embedding"]


def insert_embedding(conn, row, embedding):
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR IGNORE INTO kb_embeddings (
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
        row["source_table"],
        row["source_id"],
        row["source_type"],
        OLLAMA_MODEL,
        row["text_for_embedding"],
        json.dumps(embedding),
        len(embedding),
        datetime.now().isoformat(timespec="seconds"),
    ))

    conn.commit()
    return cursor.rowcount


def main():
    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    create_embeddings_table(conn)

    rows = get_rows_to_embed(cursor)

    print()
    print(f"Total candidate rows for embedding: {len(rows)}")
    print()

    created = 0
    skipped = 0
    errors = 0

    report_lines = []
    report_lines.append("KB EMBEDDING BUILD REPORT")
    report_lines.append("=" * 60)
    report_lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    report_lines.append(f"Database: {DATABASE_PATH}")
    report_lines.append(f"Model: {OLLAMA_MODEL}")
    report_lines.append(f"Candidate rows: {len(rows)}")
    report_lines.append("")

    for index, row in enumerate(rows, start=1):
        if already_embedded(cursor, row["source_table"], row["source_id"]):
            skipped += 1
            continue

        try:
            print(f"Embedding {index}/{len(rows)}: {row['source_table']} id {row['source_id']}")
            embedding = get_ollama_embedding(row["text_for_embedding"])
            inserted = insert_embedding(conn, row, embedding)

            if inserted:
                created += 1
            else:
                skipped += 1

        except Exception as error:
            errors += 1
            message = f"ERROR: {row['source_table']} id {row['source_id']}: {error}"
            print(message)
            report_lines.append(message)

    cursor.execute("SELECT COUNT(*) FROM kb_embeddings")
    total_embeddings = cursor.fetchone()[0]

    conn.close()

    report_lines.append("")
    report_lines.append(f"New embeddings created: {created}")
    report_lines.append(f"Skipped existing embeddings: {skipped}")
    report_lines.append(f"Errors: {errors}")
    report_lines.append(f"Total embeddings in database: {total_embeddings}")

    if errors == 0 and total_embeddings > 0:
        report_lines.append("OVERALL RESULT: PASS")
    else:
        report_lines.append("OVERALL RESULT: WARN")

    report_text = "\n".join(report_lines)

    report_path = REPORTS_DIR / f"kb_embedding_build_report_{timestamp()}.txt"
    report_path.write_text(report_text, encoding="utf-8")

    print()
    print(report_text)
    print()
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()