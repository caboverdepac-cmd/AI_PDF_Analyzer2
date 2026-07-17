import json
import sqlite3
import time
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timedelta

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"

OLLAMA_URL = "http://localhost:11434/api/embeddings"
EMBEDDING_MODEL = "nomic-embed-text"

COMMIT_EVERY = 100
STATUS_EVERY = 100


def create_table(conn):
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS icd10_embeddings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            icd10_code_id INTEGER NOT NULL,
            code TEXT NOT NULL,
            description TEXT NOT NULL,
            embedding_model TEXT NOT NULL,
            text_for_embedding TEXT NOT NULL,
            embedding_json TEXT NOT NULL,
            embedding_dimension INTEGER,
            created_at TEXT,
            UNIQUE(icd10_code_id, embedding_model)
        )
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_icd10_embeddings_code
        ON icd10_embeddings(code)
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_icd10_embeddings_model
        ON icd10_embeddings(embedding_model)
    """)

    conn.commit()


def apply_sqlite_speed_settings(conn):
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA temp_store=MEMORY")
    cur.execute("PRAGMA cache_size=-200000")
    conn.commit()


def ollama_embed(text):
    payload = {
        "model": EMBEDDING_MODEL,
        "prompt": text
    }

    data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=120) as response:
        result = json.loads(response.read().decode("utf-8"))

    embedding = result.get("embedding")

    if not embedding:
        raise RuntimeError("No embedding returned from Ollama.")

    return embedding


def count_status(conn):
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM icd10_codes")
    total_icd = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM icd10_embeddings
        WHERE embedding_model = ?
    """, (EMBEDDING_MODEL,))
    total_embedded = cur.fetchone()[0]

    return total_icd, total_embedded


def get_pending_rows(conn):
    cur = conn.cursor()

    cur.execute("""
        SELECT
            c.id,
            c.code,
            c.description,
            c.chapter
        FROM icd10_codes c
        LEFT JOIN icd10_embeddings e
            ON e.icd10_code_id = c.id
            AND e.embedding_model = ?
        WHERE e.id IS NULL
        ORDER BY c.id
    """, (EMBEDDING_MODEL,))

    return cur.fetchall()


def make_embedding_text(code, description, chapter):
    return f"ICD-10-CM code {code}: {description}. Chapter: {chapter}."


def insert_batch(conn, batch):
    if not batch:
        return

    cur = conn.cursor()

    cur.executemany("""
        INSERT OR IGNORE INTO icd10_embeddings (
            icd10_code_id,
            code,
            description,
            embedding_model,
            text_for_embedding,
            embedding_json,
            embedding_dimension,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, batch)

    conn.commit()


def format_duration(seconds):
    seconds = int(seconds)

    if seconds < 60:
        return f"{seconds}s"

    return str(timedelta(seconds=seconds))


def write_report(total_icd, total_embedded, started_at, ended_at):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"icd10_embedding_report_{timestamp}.txt"

    with report_path.open("w", encoding="utf-8") as f:
        f.write("ICD-10-CM Embedding Build Report\n")
        f.write("=" * 80 + "\n\n")
        f.write(f"Database:        {DB_PATH}\n")
        f.write(f"Embedding model: {EMBEDDING_MODEL}\n")
        f.write(f"Started:         {started_at}\n")
        f.write(f"Ended:           {ended_at}\n\n")
        f.write(f"ICD rows:        {total_icd}\n")
        f.write(f"Embedded rows:   {total_embedded}\n")

        if total_icd:
            coverage = (total_embedded / total_icd) * 100
            f.write(f"Coverage:        {coverage:.2f}%\n")

    return report_path


def main():
    print()
    print("Build ICD-10-CM Embeddings - Optimized")
    print("=" * 80)
    print(f"Database:        {DB_PATH}")
    print(f"Embedding model: {EMBEDDING_MODEL}")
    print(f"Commit every:    {COMMIT_EVERY}")
    print()

    if not DB_PATH.exists():
        print("ERROR: Database not found.")
        print(DB_PATH)
        return

    started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    run_start = time.time()

    conn = sqlite3.connect(DB_PATH)

    try:
        create_table(conn)
        apply_sqlite_speed_settings(conn)

        total_icd, total_embedded_start = count_status(conn)

        print(f"ICD rows:      {total_icd}")
        print(f"Already done:  {total_embedded_start}")
        print(f"Remaining:     {total_icd - total_embedded_start}")
        print()

        pending_rows = get_pending_rows(conn)

        if not pending_rows:
            print("All ICD rows already have embeddings.")
            ended_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            report_path = write_report(total_icd, total_embedded_start, started_at, ended_at)
            print(f"Report saved: {report_path}")
            return

        print("Starting embedding build.")
        print("This version is resumable and optimized for fewer database commits.")
        print("Press Ctrl+C to stop safely.")
        print("-" * 80)

        batch = []
        processed_this_run = 0
        last_status_time = time.time()

        for row in pending_rows:
            icd10_code_id, code, description, chapter = row
            text_for_embedding = make_embedding_text(code, description, chapter)

            try:
                embedding = ollama_embed(text_for_embedding)

                batch.append((
                    icd10_code_id,
                    code,
                    description,
                    EMBEDDING_MODEL,
                    text_for_embedding,
                    json.dumps(embedding),
                    len(embedding),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))

                processed_this_run += 1

                if len(batch) >= COMMIT_EVERY:
                    insert_batch(conn, batch)
                    batch = []

                if processed_this_run % STATUS_EVERY == 0:
                    elapsed = time.time() - run_start
                    rate = processed_this_run / elapsed if elapsed > 0 else 0

                    total_embedded_now = total_embedded_start + processed_this_run
                    remaining_now = max(total_icd - total_embedded_now, 0)
                    eta_seconds = remaining_now / rate if rate > 0 else 0
                    coverage = (total_embedded_now / total_icd) * 100 if total_icd else 0

                    now = time.time()
                    since_last = now - last_status_time
                    last_status_time = now

                    print(
                        f"Processed this run: {processed_this_run} | "
                        f"Total embedded approx: {total_embedded_now}/{total_icd} "
                        f"({coverage:.2f}%) | "
                        f"Rate: {rate:.2f}/sec | "
                        f"ETA: {format_duration(eta_seconds)}"
                    )

            except KeyboardInterrupt:
                print()
                print("Interrupted by user. Saving current batch...")
                insert_batch(conn, batch)
                batch = []
                print("Progress saved.")
                break

            except urllib.error.URLError as e:
                print()
                print("ERROR: Could not connect to Ollama.")
                print("Make sure Ollama is running.")
                print(e)
                print("Saving current batch...")
                insert_batch(conn, batch)
                batch = []
                break

            except Exception as e:
                print()
                print(f"ERROR embedding {code} - {description}")
                print(e)
                print("Continuing after short pause...")
                time.sleep(2)

        insert_batch(conn, batch)

        total_icd, total_embedded_final = count_status(conn)

    finally:
        conn.close()

    ended_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    report_path = write_report(total_icd, total_embedded_final, started_at, ended_at)

    elapsed = time.time() - run_start

    print()
    print("Embedding build finished or paused.")
    print("=" * 80)
    print(f"ICD rows:      {total_icd}")
    print(f"Embedded rows: {total_embedded_final}")

    if total_icd:
        print(f"Coverage:      {(total_embedded_final / total_icd) * 100:.2f}%")

    print(f"Elapsed:       {format_duration(elapsed)}")
    print()
    print("Report saved:")
    print(report_path)
    print()


if __name__ == "__main__":
    main()