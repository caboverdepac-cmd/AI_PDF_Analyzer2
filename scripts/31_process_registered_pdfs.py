import sqlite3
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"


KB_TABLES = [
    "cpt_mentions",
    "guideline_chunks",
    "time_rules",
    "mdm_rules",
    "documentation_rules",
    "cpt_ranges",
    "icd_rules",
    "em_categories",
    "table_references",
]


def table_exists(conn, table_name):
    cur = conn.cursor()
    cur.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name = ?
    """, (table_name,))
    return cur.fetchone() is not None


def table_has_column(conn, table_name, column_name):
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({table_name})")
    columns = {row[1] for row in cur.fetchall()}
    return column_name in columns


def get_registered_documents(conn):
    cur = conn.cursor()
    cur.execute("""
        SELECT
            id,
            pdf_base,
            file_path,
            file_name,
            file_hash,
            ingest_status
        FROM source_documents
        ORDER BY id
    """)
    return cur.fetchall()


def count_rows_for_pdf_base(conn, table_name, pdf_base):
    if not table_exists(conn, table_name):
        return None

    if not table_has_column(conn, table_name, "pdf_base"):
        return None

    cur = conn.cursor()
    cur.execute(f"""
        SELECT COUNT(*)
        FROM {table_name}
        WHERE pdf_base = ?
    """, (pdf_base,))
    return cur.fetchone()[0]


def update_document_status(conn, document_id, status, note):
    cur = conn.cursor()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cur.execute("""
        UPDATE source_documents
        SET ingest_status = ?,
            last_seen_at = ?,
            notes = ?
        WHERE id = ?
    """, (status, timestamp, note, document_id))


def write_report(results):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"registered_pdf_processing_report_{timestamp}.csv"

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("document_id,pdf_base,file_name,status,total_kb_rows,details\n")

        for row in results:
            safe_details = row["details"].replace('"', '""')
            f.write(
                f"{row['document_id']},"
                f"\"{row['pdf_base']}\","
                f"\"{row['file_name']}\","
                f"\"{row['status']}\","
                f"{row['total_kb_rows']},"
                f"\"{safe_details}\"\n"
            )

    return report_path


def main():
    print()
    print("Registered PDF Processing Check")
    print("=" * 60)

    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        documents = get_registered_documents(conn)

        if not documents:
            print("No registered documents found.")
            return

        results = []

        for document in documents:
            document_id, pdf_base, file_path, file_name, file_hash, ingest_status = document

            if not pdf_base:
                status = "missing_pdf_base"
                details = "Document has no pdf_base value."
                total_kb_rows = 0
                update_document_status(conn, document_id, status, details)

                results.append({
                    "document_id": document_id,
                    "pdf_base": "",
                    "file_name": file_name or "",
                    "status": status,
                    "total_kb_rows": total_kb_rows,
                    "details": details,
                })
                continue

            table_counts = {}
            total_kb_rows = 0

            for table_name in KB_TABLES:
                count = count_rows_for_pdf_base(conn, table_name, pdf_base)
                if count is not None:
                    table_counts[table_name] = count
                    total_kb_rows += count

            if total_kb_rows > 0:
                status = "kb_ready_existing_outputs"
                details = "; ".join(
                    f"{table_name}={count}"
                    for table_name, count in table_counts.items()
                )
            else:
                status = "registered_pending_processing"
                details = "No existing KB rows found for this pdf_base."

            update_document_status(conn, document_id, status, details)

            results.append({
                "document_id": document_id,
                "pdf_base": pdf_base,
                "file_name": file_name or "",
                "status": status,
                "total_kb_rows": total_kb_rows,
                "details": details,
            })

            print(f"Document ID: {document_id}")
            print(f"PDF base:    {pdf_base}")
            print(f"File name:   {file_name}")
            print(f"Status:      {status}")
            print(f"KB rows:     {total_kb_rows}")
            print()

        conn.commit()

        report_path = write_report(results)

        print("Processing Summary")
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
        print("  python scripts\\19_validate_kb_integrity.py")

    finally:
        conn.close()


if __name__ == "__main__":
    main()