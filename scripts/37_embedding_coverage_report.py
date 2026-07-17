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


def get_total_rows(conn, table_name):
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM {table_name}")
    return cur.fetchone()[0]


def get_embedded_rows(conn, table_name):
    if not table_exists(conn, "kb_embeddings"):
        return 0

    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(DISTINCT source_id)
        FROM kb_embeddings
        WHERE source_table = ?
    """, (table_name,))
    return cur.fetchone()[0]


def get_missing_ids(conn, table_name):
    if not table_exists(conn, "kb_embeddings"):
        return []

    if not table_has_column(conn, table_name, "id"):
        return []

    cur = conn.cursor()
    cur.execute(f"""
        SELECT s.id
        FROM {table_name} s
        LEFT JOIN kb_embeddings e
          ON e.source_table = ?
         AND e.source_id = s.id
        WHERE e.id IS NULL
        ORDER BY s.id
    """, (table_name,))
    return [row[0] for row in cur.fetchall()]


def pct(numerator, denominator):
    if denominator == 0:
        return 100.0
    return round((numerator / denominator) * 100, 2)


def write_report(rows):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"embedding_coverage_report_{timestamp}.txt"

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("EMBEDDING COVERAGE REPORT\n")
        f.write("=" * 90 + "\n")
        f.write(f"Generated: {datetime.now().isoformat(timespec='seconds')}\n\n")

        f.write(f"{'Table':<28}{'Rows':<10}{'Embedded':<12}{'Missing':<10}{'Coverage':<10}\n")
        f.write("-" * 90 + "\n")

        for row in rows:
            f.write(
                f"{row['table']:<28}"
                f"{row['rows']:<10}"
                f"{row['embedded']:<12}"
                f"{row['missing']:<10}"
                f"{row['coverage']:<10}%\n"
            )

            if row["missing_ids"]:
                f.write(f"  Missing IDs: {row['missing_ids']}\n")

        f.write("\n")
        f.write(f"Total rows: {sum(r['rows'] for r in rows)}\n")
        f.write(f"Total embedded: {sum(r['embedded'] for r in rows)}\n")
        f.write(f"Total missing: {sum(r['missing'] for r in rows)}\n")

    return report_path


def main():
    print()
    print("Embedding Coverage Report")
    print("=" * 90)

    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        rows = []

        print()
        print(f"{'Table':<28}{'Rows':<10}{'Embedded':<12}{'Missing':<10}{'Coverage':<10}")
        print("-" * 90)

        for table_name in KB_TABLES:
            if not table_exists(conn, table_name):
                continue

            total = get_total_rows(conn, table_name)
            embedded = get_embedded_rows(conn, table_name)
            missing = total - embedded
            coverage = pct(embedded, total)
            missing_ids = get_missing_ids(conn, table_name)

            row = {
                "table": table_name,
                "rows": total,
                "embedded": embedded,
                "missing": missing,
                "coverage": coverage,
                "missing_ids": missing_ids,
            }
            rows.append(row)

            print(
                f"{table_name:<28}"
                f"{total:<10}"
                f"{embedded:<12}"
                f"{missing:<10}"
                f"{coverage:<10}%"
            )

            if missing_ids:
                print(f"  Missing IDs: {missing_ids}")

        total_rows = sum(r["rows"] for r in rows)
        total_embedded = sum(r["embedded"] for r in rows)
        total_missing = sum(r["missing"] for r in rows)
        total_coverage = pct(total_embedded, total_rows)

        print()
        print("=" * 90)
        print(f"Total rows:      {total_rows}")
        print(f"Total embedded:  {total_embedded}")
        print(f"Total missing:   {total_missing}")
        print(f"Coverage:        {total_coverage}%")

        if total_missing == 0:
            print("OVERALL RESULT:  PASS")
        else:
            print("OVERALL RESULT:  REVIEW NEEDED")

        report_path = write_report(rows)

        print()
        print(f"Saved report: {report_path}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()