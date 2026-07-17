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

    conditions = []
    params = []

    conditions.append(f"{prefix}source_file = ?")
    params.append(pdf_base)

    conditions.append(f"{prefix}source_file = ?")
    params.append(f"{pdf_base}.pdf")

    conditions.append(f"{prefix}source_file LIKE ?")
    params.append(f"%{pdf_base}.pdf%")

    conditions.append(f"{prefix}source_file LIKE ?")
    params.append(f"%{pdf_base}_page_%")

    conditions.append(f"{prefix}source_file LIKE ?")
    params.append(f"%\\{pdf_base}_page_%")

    conditions.append(f"{prefix}source_file LIKE ?")
    params.append(f"%/{pdf_base}_page_%")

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

        sql = f"""
            SELECT COUNT(*)
            FROM kb_embeddings e
            JOIN {table_name} s
              ON e.source_table = ?
             AND e.source_id = s.id
            WHERE {where_sql}
        """

        cur.execute(sql, [table_name] + params)
        total += cur.fetchone()[0]

    return total


def get_total_embeddings(conn):
    if not table_exists(conn, "kb_embeddings"):
        return 0

    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM kb_embeddings")
    return cur.fetchone()[0]


def get_documents(conn):
    cur = conn.cursor()
    cur.execute("""
        SELECT
            id,
            pdf_base,
            file_name,
            file_path,
            file_hash,
            file_size_bytes,
            ingest_status,
            ingested_at,
            last_seen_at
        FROM source_documents
        ORDER BY id
    """)
    return cur.fetchall()


def write_csv_report(rows):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = REPORT_DIR / f"kb_document_dashboard_{timestamp}.csv"

    with open(csv_path, "w", encoding="utf-8") as f:
        f.write(
            "document_id,pdf_base,file_name,status,kb_rows,embedding_rows,"
            "file_size_bytes,last_seen_at,file_hash,file_path\n"
        )

        for row in rows:
            f.write(
                f"{row['document_id']},"
                f"\"{row['pdf_base']}\","
                f"\"{row['file_name']}\","
                f"\"{row['status']}\","
                f"{row['kb_rows']},"
                f"{row['embedding_rows']},"
                f"{row['file_size_bytes']},"
                f"\"{row['last_seen_at']}\","
                f"\"{row['file_hash']}\","
                f"\"{row['file_path']}\"\n"
            )

    return csv_path


def print_dashboard(rows):
    print()
    print("KB Document Dashboard")
    print("=" * 100)
    print(f"{'ID':<5} {'PDF':<18} {'Status':<30} {'KB Rows':<8} {'Embeds':<8} {'Last Seen':<20}")
    print("-" * 100)

    for row in rows:
        print(
            f"{row['document_id']:<5} "
            f"{row['pdf_base']:<18} "
            f"{row['status']:<30} "
            f"{row['kb_rows']:<8} "
            f"{row['embedding_rows']:<8} "
            f"{row['last_seen_at']:<20}"
        )

    print("-" * 100)


def main():
    print()
    print("Building KB Document Dashboard")
    print("=" * 60)

    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        documents = get_documents(conn)
        rows = []

        for document in documents:
            (
                document_id,
                pdf_base,
                file_name,
                file_path,
                file_hash,
                file_size_bytes,
                ingest_status,
                ingested_at,
                last_seen_at,
            ) = document

            pdf_base = pdf_base or ""
            file_name = file_name or ""
            file_path = file_path or ""
            file_hash = file_hash or ""
            file_size_bytes = file_size_bytes or 0
            ingest_status = ingest_status or "unknown"
            last_seen_at = last_seen_at or ""

            kb_rows = sum(count_kb_rows_for_pdf_base(conn, table, pdf_base) for table in KB_TABLES)
            embedding_rows = count_embeddings_for_pdf_base(conn, pdf_base)

            rows.append({
                "document_id": document_id,
                "pdf_base": pdf_base,
                "file_name": file_name,
                "file_path": file_path,
                "file_hash": file_hash,
                "file_size_bytes": file_size_bytes,
                "status": ingest_status,
                "last_seen_at": last_seen_at,
                "kb_rows": kb_rows,
                "embedding_rows": embedding_rows,
            })

        print_dashboard(rows)

        csv_path = write_csv_report(rows)

        total_kb_rows = sum(row["kb_rows"] for row in rows)
        total_embedding_rows = sum(row["embedding_rows"] for row in rows)
        actual_embedding_rows = get_total_embeddings(conn)

        print()
        print("Dashboard Totals")
        print("=" * 60)
        print(f"Document-linked KB rows:        {total_kb_rows}")
        print(f"Document-linked embeddings:     {total_embedding_rows}")
        print(f"Actual kb_embeddings rows:      {actual_embedding_rows}")

        if total_embedding_rows == actual_embedding_rows:
            print("Embedding linkage check:        PASS")
        else:
            print("Embedding linkage check:        REVIEW NEEDED")

        print()
        print(f"Saved CSV dashboard: {csv_path}")
        print()

    finally:
        conn.close()


if __name__ == "__main__":
    main()