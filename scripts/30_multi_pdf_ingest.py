import sqlite3
import hashlib
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = PROJECT_ROOT / "pdfs"
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"


def now_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def file_sha256(path):
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def ensure_source_documents_columns(conn):
    cur = conn.cursor()

    cur.execute("PRAGMA table_info(source_documents)")
    existing_columns = {row[1] for row in cur.fetchall()}

    columns_to_add = {
        "file_path": "TEXT",
        "file_name": "TEXT",
        "file_hash": "TEXT",
        "file_size_bytes": "INTEGER",
        "ingest_status": "TEXT",
        "ingested_at": "TEXT",
        "last_seen_at": "TEXT",
        "notes": "TEXT",
    }

    for column, col_type in columns_to_add.items():
        if column not in existing_columns:
            cur.execute(f"ALTER TABLE source_documents ADD COLUMN {column} {col_type}")

    conn.commit()


def find_preferred_document(conn, pdf_path, file_hash):
    cur = conn.cursor()
    pdf_base = pdf_path.stem
    file_path_text = str(pdf_path)

    # Prefer the original legacy row first because pdf_base has a UNIQUE constraint.
    cur.execute("""
        SELECT id
        FROM source_documents
        WHERE pdf_base = ?
        LIMIT 1
    """, (pdf_base,))
    row = cur.fetchone()
    if row:
        return row[0], "legacy_pdf_base"

    cur.execute("""
        SELECT id
        FROM source_documents
        WHERE file_hash = ?
        LIMIT 1
    """, (file_hash,))
    row = cur.fetchone()
    if row:
        return row[0], "existing_hash"

    cur.execute("""
        SELECT id
        FROM source_documents
        WHERE file_path = ?
        LIMIT 1
    """, (file_path_text,))
    row = cur.fetchone()
    if row:
        return row[0], "existing_path"

    return None, None


def delete_duplicate_rows_for_same_pdf(conn, keep_id, pdf_path, file_hash):
    cur = conn.cursor()
    pdf_base = pdf_path.stem
    file_path_text = str(pdf_path)

    cur.execute("""
        DELETE FROM source_documents
        WHERE id != ?
          AND (
                file_hash = ?
                OR file_path = ?
                OR pdf_base = ?
              )
    """, (keep_id, file_hash, file_path_text, pdf_base))


def register_or_update_pdf(conn, pdf_path):
    cur = conn.cursor()

    file_hash = file_sha256(pdf_path)
    file_path_text = str(pdf_path)
    file_name = pdf_path.name
    pdf_base = pdf_path.stem
    file_size = pdf_path.stat().st_size
    timestamp = now_timestamp()

    existing_id, match_type = find_preferred_document(conn, pdf_path, file_hash)

    if existing_id:
        # Delete duplicate rows BEFORE updating to avoid UNIQUE pdf_base conflicts.
        delete_duplicate_rows_for_same_pdf(conn, existing_id, pdf_path, file_hash)

        cur.execute("""
            UPDATE source_documents
            SET pdf_base = ?,
                file_path = ?,
                file_name = ?,
                file_hash = ?,
                file_size_bytes = ?,
                ingest_status = CASE
                    WHEN ingest_status IS NULL THEN 'registered_existing_document'
                    ELSE ingest_status
                END,
                ingested_at = COALESCE(ingested_at, ?),
                last_seen_at = ?,
                notes = CASE
                    WHEN notes IS NULL THEN ?
                    ELSE notes
                END
            WHERE id = ?
        """, (
            pdf_base,
            file_path_text,
            file_name,
            file_hash,
            file_size,
            timestamp,
            timestamp,
            "Updated by 30_multi_pdf_ingest.py",
            existing_id,
        ))

        return {
            "document_id": existing_id,
            "file_name": file_name,
            "status": f"updated_{match_type}",
            "file_hash": file_hash,
            "file_size_bytes": file_size,
        }

    cur.execute("""
        INSERT INTO source_documents (
            pdf_base,
            created_at,
            file_path,
            file_name,
            file_hash,
            file_size_bytes,
            ingest_status,
            ingested_at,
            last_seen_at,
            notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        pdf_base,
        datetime.now().isoformat(timespec="seconds"),
        file_path_text,
        file_name,
        file_hash,
        file_size,
        "registered_pending_processing",
        timestamp,
        timestamp,
        "Registered by 30_multi_pdf_ingest.py",
    ))

    new_id = cur.lastrowid

    return {
        "document_id": new_id,
        "file_name": file_name,
        "status": "registered_pending_processing",
        "file_hash": file_hash,
        "file_size_bytes": file_size,
    }


def write_report(results):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"multi_pdf_ingest_report_{timestamp}.csv"

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("document_id,file_name,status,file_size_bytes,file_hash\n")
        for row in results:
            f.write(
                f"{row['document_id']},"
                f"\"{row['file_name']}\","
                f"\"{row['status']}\","
                f"{row['file_size_bytes']},"
                f"\"{row['file_hash']}\"\n"
            )

    return report_path


def main():
    print()
    print("Multi-PDF Ingest")
    print("=" * 60)

    if not PDF_DIR.exists():
        print(f"PDF directory not found: {PDF_DIR}")
        return

    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    pdf_files = sorted(PDF_DIR.glob("*.pdf"))

    if not pdf_files:
        print(f"No PDF files found in: {PDF_DIR}")
        return

    print(f"PDF directory: {PDF_DIR}")
    print(f"Database:      {DB_PATH}")
    print(f"PDFs found:    {len(pdf_files)}")
    print()

    conn = sqlite3.connect(DB_PATH)

    try:
        ensure_source_documents_columns(conn)

        results = []

        for pdf_path in pdf_files:
            print(f"Checking: {pdf_path.name}")
            result = register_or_update_pdf(conn, pdf_path)
            results.append(result)
            print(f"  Document ID: {result['document_id']}")
            print(f"  Status:      {result['status']}")

        conn.commit()

        report_path = write_report(results)

        print()
        print("Ingest Summary")
        print("=" * 60)

        summary = {}
        for row in results:
            summary[row["status"]] = summary.get(row["status"], 0) + 1

        for status, count in summary.items():
            print(f"{status}: {count}")

        print()
        print(f"Saved report: {report_path}")
        print()
        print("Next recommended step:")
        print("  python scripts\\20_kb_run_status.py")

    finally:
        conn.close()


if __name__ == "__main__":
    main()