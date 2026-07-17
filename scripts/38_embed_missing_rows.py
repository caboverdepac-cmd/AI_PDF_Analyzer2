import sqlite3
import json
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"

EMBED_MODEL = "nomic-embed-text"
OLLAMA_EMBED_URL = "http://localhost:11434/api/embeddings"


TEXT_COLUMNS_BY_TABLE = {
    "cpt_mentions": ["cpt_code", "context_type", "context"],
    "guideline_chunks": ["section_title", "chunk_type", "chunk_text"],
    "time_rules": ["rule_type", "rule_text"],
    "mdm_rules": ["rule_type", "rule_text"],
    "documentation_rules": ["rule_type", "rule_text"],
    "cpt_ranges": ["range_text", "description", "context"],
    "icd_rules": ["rule_type", "rule_text"],
    "em_categories": ["category", "code_range", "description", "context"],
    "table_references": ["table_name", "table_title", "context"],
}


SOURCE_TYPE_BY_TABLE = {
    "cpt_mentions": "cpt_mention",
    "guideline_chunks": "guideline_chunk",
    "time_rules": "time_rule",
    "mdm_rules": "mdm_rule",
    "documentation_rules": "documentation_rule",
    "cpt_ranges": "cpt_range",
    "icd_rules": "icd_rule",
    "em_categories": "em_category",
    "table_references": "table_reference",
}


def table_exists(conn, table_name):
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    return cur.fetchone() is not None


def table_columns(conn, table_name):
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({table_name})")
    return [row[1] for row in cur.fetchall()]


def ensure_kb_embeddings_table(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS kb_embeddings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_table TEXT NOT NULL,
            source_id INTEGER NOT NULL,
            source_type TEXT NOT NULL,
            embedding_model TEXT NOT NULL,
            text_for_embedding TEXT NOT NULL,
            embedding_json TEXT NOT NULL,
            embedding_dimension INTEGER,
            created_at TEXT
        )
    """)
    conn.commit()


def get_missing_rows(conn, table_name):
    cur = conn.cursor()

    cur.execute(f"""
        SELECT s.*
        FROM {table_name} s
        LEFT JOIN kb_embeddings e
          ON e.source_table = ?
         AND e.source_id = s.id
        WHERE e.id IS NULL
        ORDER BY s.id
    """, (table_name,))

    columns = table_columns(conn, table_name)
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def build_text_for_embedding(table_name, row):
    columns = TEXT_COLUMNS_BY_TABLE.get(table_name, [])
    parts = []

    for col in columns:
        value = row.get(col)
        if value is not None and str(value).strip():
            parts.append(f"{col}: {str(value).strip()}")

    if not parts:
        for key, value in row.items():
            if key in {"id", "document_id", "created_at"}:
                continue
            if value is not None and str(value).strip():
                parts.append(f"{key}: {str(value).strip()}")

    return "\n".join(parts).strip()


def embed_text(text):
    payload = {
        "model": EMBED_MODEL,
        "prompt": text,
    }

    request_data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_EMBED_URL,
        data=request_data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            response_text = response.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Could not connect to Ollama at {OLLAMA_EMBED_URL}: {e}")

    try:
        data = json.loads(response_text)
    except json.JSONDecodeError:
        raise RuntimeError(f"Could not parse Ollama response: {response_text[:500]}")

    embedding = data.get("embedding")

    if not isinstance(embedding, list):
        raise RuntimeError(f"Ollama response did not contain embedding list: {response_text[:500]}")

    return embedding


def insert_embedding(conn, table_name, row_id, source_type, text, embedding):
    cur = conn.cursor()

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
        table_name,
        row_id,
        source_type,
        EMBED_MODEL,
        text,
        json.dumps(embedding),
        len(embedding),
        datetime.now().isoformat(timespec="seconds"),
    ))


def write_report(results):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"embed_missing_rows_{timestamp}.txt"

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("EMBED MISSING ROWS REPORT\n")
        f.write("=" * 80 + "\n")
        f.write(f"Generated: {datetime.now().isoformat(timespec='seconds')}\n")
        f.write(f"Model: {EMBED_MODEL}\n")
        f.write(f"Ollama URL: {OLLAMA_EMBED_URL}\n\n")

        for row in results:
            f.write(
                f"{row['table']} | id={row['id']} | "
                f"{row['status']} | {row['message']}\n"
            )

        f.write("\n")
        f.write(f"Total attempted: {len(results)}\n")
        f.write(f"Inserted: {sum(1 for r in results if r['status'] == 'inserted')}\n")
        f.write(f"Failed: {sum(1 for r in results if r['status'] == 'failed')}\n")

    return report_path


def main():
    print()
    print("Embed Missing KB Rows")
    print("=" * 80)

    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        ensure_kb_embeddings_table(conn)
        results = []

        for table_name in TEXT_COLUMNS_BY_TABLE.keys():
            if not table_exists(conn, table_name):
                continue

            missing_rows = get_missing_rows(conn, table_name)

            if not missing_rows:
                print(f"{table_name}: no missing embeddings")
                continue

            print(f"{table_name}: {len(missing_rows)} missing embeddings")

            source_type = SOURCE_TYPE_BY_TABLE.get(table_name, table_name)

            for row in missing_rows:
                row_id = row["id"]
                text = build_text_for_embedding(table_name, row)

                if not text:
                    results.append({
                        "table": table_name,
                        "id": row_id,
                        "status": "failed",
                        "message": "No text available for embedding.",
                    })
                    print(f"  ID {row_id}: failed - no text")
                    continue

                try:
                    embedding = embed_text(text)
                    insert_embedding(conn, table_name, row_id, source_type, text, embedding)
                    conn.commit()

                    results.append({
                        "table": table_name,
                        "id": row_id,
                        "status": "inserted",
                        "message": f"dimension={len(embedding)}",
                    })

                    print(f"  ID {row_id}: inserted dimension={len(embedding)}")

                except Exception as e:
                    results.append({
                        "table": table_name,
                        "id": row_id,
                        "status": "failed",
                        "message": str(e),
                    })

                    print(f"  ID {row_id}: failed - {e}")

        report_path = write_report(results)

        print()
        print("=" * 80)
        print(f"Total attempted: {len(results)}")
        print(f"Inserted:        {sum(1 for r in results if r['status'] == 'inserted')}")
        print(f"Failed:          {sum(1 for r in results if r['status'] == 'failed')}")
        print()
        print(f"Saved report: {report_path}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()