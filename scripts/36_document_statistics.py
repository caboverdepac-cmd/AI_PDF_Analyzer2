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


def count_rows_for_pdf_base(conn, table_name, pdf_base):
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

    total = 0
    cur = conn.cursor()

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
            ingest_status,
            last_seen_at
        FROM source_documents
        ORDER BY id
    """)
    return cur.fetchall()


def write_report(rows):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"document_statistics_{timestamp}.txt"

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("DOCUMENT STATISTICS\n")
        f.write("=" * 100 + "\n")
        f.write(f"Generated: {datetime.now().isoformat(timespec='seconds')}\n\n")

        f.write(
            f"{'ID':<5}"
            f"{'PDF':<20}"
            f"{'KB Rows':<10}"
            f"{'Chunks':<10}"
            f"{'MDM':<10}"
            f"{'Time':<10}"
            f"{'Docs':<10}"
            f"{'Embeds':<10}"
            f"{'Status':<30}\n"
        )

        f.write("-" * 100 + "\n")

        for row in rows:
            f.write(
                f"{row['id']:<5}"
                f"{row['pdf_base']:<20}"
                f"{row['kb_rows']:<10}"
                f"{row['chunks']:<10}"
                f"{row['mdm']:<10}"
                f"{row['time_rules']:<10}"
                f"{row['documentation']:<10}"
                f"{row['embeddings']:<10}"
                f"{row['status']:<30}\n"
            )

        f.write("\n")
        f.write(f"Documents: {len(rows)}\n")
        f.write(f"Total KB rows: {sum(row['kb_rows'] for row in rows)}\n")
        f.write(f"Total embeddings: {sum(row['embeddings'] for row in rows)}\n")

    return report_path


def main():
    print()
    print("Document Statistics")
    print("=" * 100)

    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        documents = get_documents(conn)

        if not documents:
            print("No documents found.")
            return

        rows = []

        for document_id, pdf_base, file_name, status, last_seen in documents:
            pdf_base = pdf_base or ""

            chunks = count_rows_for_pdf_base(conn, "guideline_chunks", pdf_base)
            mdm = count_rows_for_pdf_base(conn, "mdm_rules", pdf_base)
            time_rules = count_rows_for_pdf_base(conn, "time_rules", pdf_base)
            documentation = count_rows_for_pdf_base(conn, "documentation_rules", pdf_base)

            kb_rows = sum(
                count_rows_for_pdf_base(conn, table_name, pdf_base)
                for table_name in KB_TABLES
            )

            embeddings = count_embeddings_for_pdf_base(conn, pdf_base)

            rows.append({
                "id": document_id,
                "pdf_base": pdf_base,
                "status": status or "unknown",
                "kb_rows": kb_rows,
                "chunks": chunks,
                "mdm": mdm,
                "time_rules": time_rules,
                "documentation": documentation,
                "embeddings": embeddings,
            })

        print()
        print(
            f"{'ID':<5}"
            f"{'PDF':<20}"
            f"{'KB Rows':<10}"
            f"{'Chunks':<10}"
            f"{'MDM':<10}"
            f"{'Time':<10}"
            f"{'Docs':<10}"
            f"{'Embeds':<10}"
            f"{'Status':<30}"
        )
        print("-" * 100)

        for row in rows:
            print(
                f"{row['id']:<5}"
                f"{row['pdf_base']:<20}"
                f"{row['kb_rows']:<10}"
                f"{row['chunks']:<10}"
                f"{row['mdm']:<10}"
                f"{row['time_rules']:<10}"
                f"{row['documentation']:<10}"
                f"{row['embeddings']:<10}"
                f"{row['status']:<30}"
            )

        print()
        print("=" * 100)
        print(f"Documents:        {len(rows)}")
        print(f"Total KB rows:    {sum(row['kb_rows'] for row in rows)}")
        print(f"Total embeddings: {sum(row['embeddings'] for row in rows)}")

        report_path = write_report(rows)

        print()
        print(f"Saved report: {report_path}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()