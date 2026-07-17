import sqlite3
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


REQUIRED_TABLES = [
    "source_documents",
    "cpt_mentions",
    "guideline_chunks",
    "time_rules",
    "mdm_rules",
    "documentation_rules",
    "cpt_ranges",
    "icd_rules",
    "em_categories",
    "table_references",
    "build_log",
]


TABLE_MINIMUM_EXPECTED_ROWS = {
    "source_documents": 1,
    "cpt_mentions": 1,
    "guideline_chunks": 1,
    "time_rules": 1,
    "mdm_rules": 1,
    "documentation_rules": 1,
    "cpt_ranges": 1,
    "icd_rules": 1,
    "em_categories": 1,
    "table_references": 0,
    "build_log": 1,
}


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


def get_row_count(cursor, table_name):
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    return cursor.fetchone()[0]


def get_columns(cursor, table_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    return [row[1] for row in cursor.fetchall()]


def check_required_tables(cursor, report_lines):
    report_lines.append("REQUIRED TABLE CHECK")
    report_lines.append("-" * 60)

    all_good = True

    for table_name in REQUIRED_TABLES:
        if table_exists(cursor, table_name):
            report_lines.append(f"PASS: {table_name} exists")
        else:
            report_lines.append(f"FAIL: {table_name} is missing")
            all_good = False

    report_lines.append("")
    return all_good


def check_row_counts(cursor, report_lines):
    report_lines.append("ROW COUNT CHECK")
    report_lines.append("-" * 60)

    all_good = True

    for table_name, minimum_rows in TABLE_MINIMUM_EXPECTED_ROWS.items():
        if not table_exists(cursor, table_name):
            report_lines.append(f"SKIP: {table_name} missing")
            all_good = False
            continue

        row_count = get_row_count(cursor, table_name)

        if row_count >= minimum_rows:
            report_lines.append(f"PASS: {table_name} has {row_count} rows")
        else:
            report_lines.append(
                f"WARN: {table_name} has {row_count} rows; expected at least {minimum_rows}"
            )
            all_good = False

    report_lines.append("")
    return all_good


def check_common_required_columns(cursor, report_lines):
    report_lines.append("COMMON COLUMN CHECK")
    report_lines.append("-" * 60)

    all_good = True

    tables_that_should_have_source_info = [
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

    useful_columns = [
        "page_number",
        "source_file",
        "created_at",
    ]

    for table_name in tables_that_should_have_source_info:
        if not table_exists(cursor, table_name):
            report_lines.append(f"SKIP: {table_name} missing")
            continue

        columns = get_columns(cursor, table_name)

        for column in useful_columns:
            if column in columns:
                report_lines.append(f"PASS: {table_name}.{column} exists")
            else:
                report_lines.append(f"WARN: {table_name}.{column} is missing")
                all_good = False

    report_lines.append("")
    return all_good


def check_duplicate_patterns(cursor, report_lines):
    report_lines.append("DUPLICATE-LIKE RECORD CHECK")
    report_lines.append("-" * 60)

    duplicate_checks = {
        "cpt_ranges": ["source_document", "page_number", "start_code", "end_code", "range_text"],
        "icd_rules": ["source_document", "page_number", "matched_text", "category"],
        "em_categories": ["source_document", "page_number", "category_key", "category_name"],
        "table_references": ["source_document", "page_number", "matched_text", "reference_type"],
    }

    for table_name, columns in duplicate_checks.items():
        if not table_exists(cursor, table_name):
            report_lines.append(f"SKIP: {table_name} missing")
            continue

        existing_columns = get_columns(cursor, table_name)
        usable_columns = [col for col in columns if col in existing_columns]

        if len(usable_columns) < 2:
            report_lines.append(f"SKIP: {table_name} does not have enough columns for duplicate check")
            continue

        column_sql = ", ".join(usable_columns)

        cursor.execute(f"""
            SELECT {column_sql}, COUNT(*) AS duplicate_count
            FROM {table_name}
            GROUP BY {column_sql}
            HAVING COUNT(*) > 1
            LIMIT 10
        """)

        rows = cursor.fetchall()

        if rows:
            report_lines.append(f"WARN: Possible duplicates found in {table_name}")
            for row in rows:
                report_lines.append(f"  {row}")
        else:
            report_lines.append(f"PASS: No duplicate-like records found in {table_name}")

    report_lines.append("")


def check_page_number_health(cursor, report_lines):
    report_lines.append("PAGE NUMBER HEALTH CHECK")
    report_lines.append("-" * 60)

    tables = [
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

    for table_name in tables:
        if not table_exists(cursor, table_name):
            report_lines.append(f"SKIP: {table_name} missing")
            continue

        columns = get_columns(cursor, table_name)

        if "page_number" not in columns:
            report_lines.append(f"SKIP: {table_name} has no page_number column")
            continue

        cursor.execute(f"""
            SELECT COUNT(*)
            FROM {table_name}
            WHERE page_number IS NULL
        """)

        null_count = cursor.fetchone()[0]

        if null_count == 0:
            report_lines.append(f"PASS: {table_name} has no NULL page numbers")
        else:
            report_lines.append(f"WARN: {table_name} has {null_count} rows with NULL page numbers")

    report_lines.append("")


def main():
    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    report_lines = []
    report_lines.append("CODING KNOWLEDGE BASE INTEGRITY REPORT")
    report_lines.append("=" * 60)
    report_lines.append(f"Database: {DATABASE_PATH}")
    report_lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    report_lines.append("")

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    required_ok = check_required_tables(cursor, report_lines)
    rows_ok = check_row_counts(cursor, report_lines)
    columns_ok = check_common_required_columns(cursor, report_lines)
    check_duplicate_patterns(cursor, report_lines)
    check_page_number_health(cursor, report_lines)

    conn.close()

    overall_ok = required_ok and rows_ok and columns_ok

    report_lines.append("OVERALL RESULT")
    report_lines.append("-" * 60)

    if overall_ok:
        report_lines.append("PASS: Knowledge base passed core integrity checks.")
    else:
        report_lines.append("WARN: Knowledge base has warnings or missing items. Review the report above.")

    report_text = "\n".join(report_lines)

    report_path = REPORTS_DIR / f"kb_integrity_report_{timestamp()}.txt"
    report_path.write_text(report_text, encoding="utf-8")

    print(report_text)
    print()
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()