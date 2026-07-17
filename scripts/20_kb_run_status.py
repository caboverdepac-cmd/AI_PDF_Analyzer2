import sqlite3
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
OUTPUT_DIR = PROJECT_ROOT / "output"
REPORTS_DIR = OUTPUT_DIR / "reports"
PARSED_RULES_DIR = OUTPUT_DIR / "parsed_rules"
EXTRACTED_TEXT_DIR = OUTPUT_DIR / "extracted_text"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


TABLES = [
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


def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def count_files(folder, pattern="*"):
    if not folder.exists():
        return 0
    return len(list(folder.rglob(pattern)))


def table_exists(cursor, table_name):
    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
    """, (table_name,))
    return cursor.fetchone() is not None


def table_row_count(cursor, table_name):
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    return cursor.fetchone()[0]


def collect_database_status(lines):
    lines.append("DATABASE STATUS")
    lines.append("-" * 60)

    if not DATABASE_PATH.exists():
        lines.append(f"Database missing: {DATABASE_PATH}")
        lines.append("")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    for table in TABLES:
        if table_exists(cursor, table):
            count = table_row_count(cursor, table)
            lines.append(f"{table}: {count} rows")
        else:
            lines.append(f"{table}: MISSING")

    conn.close()
    lines.append("")


def collect_output_status(lines):
    lines.append("OUTPUT FILE STATUS")
    lines.append("-" * 60)

    lines.append(f"Parsed rule CSV files: {count_files(PARSED_RULES_DIR, '*.csv')}")
    lines.append(f"Report CSV files: {count_files(REPORTS_DIR, '*.csv')}")
    lines.append(f"Report TXT files: {count_files(REPORTS_DIR, '*.txt')}")
    lines.append(f"Extracted text TXT files: {count_files(EXTRACTED_TEXT_DIR, '*.txt')}")
    lines.append("")


def collect_recent_files(lines, folder, label, limit=10):
    lines.append(label)
    lines.append("-" * 60)

    if not folder.exists():
        lines.append(f"Missing folder: {folder}")
        lines.append("")
        return

    files = sorted(
        [path for path in folder.rglob("*") if path.is_file()],
        key=lambda path: path.stat().st_mtime,
        reverse=True
    )

    if not files:
        lines.append("No files found.")
        lines.append("")
        return

    for path in files[:limit]:
        modified = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
        relative_path = path.relative_to(PROJECT_ROOT)
        lines.append(f"{modified} | {relative_path}")

    lines.append("")


def main():
    lines = []

    lines.append("CODING KNOWLEDGE BASE RUN STATUS")
    lines.append("=" * 60)
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Project root: {PROJECT_ROOT}")
    lines.append("")

    collect_database_status(lines)
    collect_output_status(lines)
    collect_recent_files(lines, PARSED_RULES_DIR, "RECENT PARSED RULE FILES")
    collect_recent_files(lines, REPORTS_DIR, "RECENT REPORT FILES")

    report_text = "\n".join(lines)

    report_path = REPORTS_DIR / f"kb_run_status_{timestamp()}.txt"
    report_path.write_text(report_text, encoding="utf-8")

    print(report_text)
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()