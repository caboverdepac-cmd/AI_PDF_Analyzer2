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
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    return cur.fetchone() is not None


def table_has_column(conn, table_name, column_name):
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({table_name})")
    return column_name in {row[1] for row in cur.fetchall()}


def source_file_conditions(alias, pdf_base):
    prefix = f"{alias}." if alias else ""

    conditions = [
        f"{prefix}source_file = ?",
        f"{prefix}source_file = ?",
        f"{prefix}source_file LIKE ?",
        f"{prefix}source_file LIKE ?",
        f"{prefix}source_file LIKE ?",
        f"{prefix}source_file LIKE ?",
    ]

    params = [
        pdf_base,
        f"{pdf_base}.pdf",
        f"%{pdf_base}.pdf%",
        f"%{pdf_base}_page_%",
        f"%\\{pdf_base}_page_%",
        f"%/{pdf_base}_page_%",
    ]

    return conditions, params


def document_conditions(conn, table_name, alias, pdf_base):
    prefix = f"{alias}." if alias else ""

    conditions = []
    params = []

    if table_has_column(conn, table_name, "pdf_base"):
        conditions.append(f"{prefix}pdf_base = ?")
        params.append(pdf_base)

    if table_has_column(conn, table_name, "source_file"):
        sf_conditions, sf_params = source_file_conditions(alias, pdf_base)
        conditions.extend(sf_conditions)
        params.extend(sf_params)

    if not conditions:
        return None, []

    return "(" + " OR ".join(conditions) + ")", params


def count_kb_rows_for_pdf_base(conn, table_name, pdf_base):
    if not table_exists(conn, table_name):
        return 0

    where_sql, params = document_conditions(conn, table_name, "", pdf_base)

    if not where_sql:
        return 0

    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM {table_name} WHERE {where_sql}", params)
    return cur.fetchone()[0]


def count_embeddings_for_pdf_base(conn, pdf_base):
    if not table_exists(conn, "kb_embeddings"):
        return 0

    cur = conn.cursor()
    total = 0

    for table_name in KB_TABLES:
        if not table_exists(conn, table_name):
            continue

        if not table_has_column(conn, table_name, "id"):
            continue

        where_sql, params = document_conditions(conn, table_name, "s", pdf_base)

        if not where_sql:
            continue

        cur.execute(f"""
            SELECT COUNT(*)
            FROM kb_embeddings e
            JOIN {table_name} s
              ON e.source_table = ?
             AND e.source_id = s.id
            WHERE {where_sql}
        """, [table_name] + params)

        total += cur.fetchone()[0]

    return total


def get_documents(conn):
    cur = conn.cursor()
    cur.execute("""
        SELECT
            id,
            pdf_base,
            file_name,
            file_path,
            ingest_status,
            last_seen_at
        FROM source_documents
        ORDER BY id
    """)
    return cur.fetchall()


def determine_action(file_path, kb_rows, embeds):
    if file_path and not Path(file_path).exists():
        return "PDF MISSING"

    if kb_rows == 0:
        return "FULL REPROCESS"

    if embeds < kb_rows:
        return "REBUILD EMBEDDINGS"

    if embeds > kb_rows:
        return "REVIEW EXTRA EMBEDDINGS"

    return "READY"


def write_report(rows):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_file = REPORT_DIR / f"document_reprocessing_plan_{timestamp}.txt"

    with open(report_file, "w", encoding="utf-8") as f:
        f.write("DOCUMENT REPROCESSING PLAN\n")
        f.write("=" * 100 + "\n")
        f.write(f"Generated: {datetime.now().isoformat(timespec='seconds')}\n\n")

        f.write(
            f"{'ID':<5}"
            f"{'PDF':<20}"
            f"{'KB Rows':<10}"
            f"{'Embeds':<10}"
            f"{'Action':<25}"
            f"{'Status':<30}\n"
        )
        f.write("-" * 100 + "\n")

        for row in rows:
            f.write(
                f"{row['id']:<5}"
                f"{row['pdf_base']:<20}"
                f"{row['kb_rows']:<10}"
                f"{row['embeds']:<10}"
                f"{row['action']:<25}"
                f"{row['status']:<30}\n"
            )

    return report_file


def main():
    print()
    print("Document Reprocessing Plan")
    print("=" * 100)

    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        docs = get_documents(conn)
        rows = []

        print()
        print(
            f"{'ID':<5}"
            f"{'PDF':<20}"
            f"{'KB Rows':<10}"
            f"{'Embeds':<10}"
            f"{'Action':<25}"
            f"{'Status':<30}"
        )
        print("-" * 100)

        for doc_id, pdf_base, file_name, file_path, ingest_status, last_seen in docs:
            pdf_base = pdf_base or ""
            ingest_status = ingest_status or "unknown"

            kb_rows = sum(
                count_kb_rows_for_pdf_base(conn, table_name, pdf_base)
                for table_name in KB_TABLES
            )

            embeds = count_embeddings_for_pdf_base(conn, pdf_base)
            action = determine_action(file_path, kb_rows, embeds)

            row = {
                "id": doc_id,
                "pdf_base": pdf_base,
                "kb_rows": kb_rows,
                "embeds": embeds,
                "action": action,
                "status": ingest_status,
            }

            rows.append(row)

            print(
                f"{doc_id:<5}"
                f"{pdf_base:<20}"
                f"{kb_rows:<10}"
                f"{embeds:<10}"
                f"{action:<25}"
                f"{ingest_status:<30}"
            )

        report_file = write_report(rows)

        print()
        print(f"Saved report: {report_file}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()