from pathlib import Path
import os
import glob
import sqlite3
import pandas as pd
from datetime import datetime


PROJECT_DIR = str(Path(__file__).resolve().parent.parent)
DATABASE_DIR = os.path.join(PROJECT_DIR, "database")
PARSED_RULES_DIR = os.path.join(PROJECT_DIR, "output", "parsed_rules")
REPORT_DIR = os.path.join(PROJECT_DIR, "output", "reports")

os.makedirs(DATABASE_DIR, exist_ok=True)
os.makedirs(REPORT_DIR, exist_ok=True)

DB_PATH = os.path.join(DATABASE_DIR, "coding_knowledge_base.sqlite")


def latest_file(pattern):
    files = glob.glob(pattern)
    if not files:
        return None
    return max(files, key=os.path.getmtime)


def create_tables(conn):
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS source_documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pdf_base TEXT UNIQUE,
        created_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS cpt_mentions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER,
        pdf_base TEXT,
        page_number INTEGER,
        cpt_code TEXT,
        context_type TEXT,
        context TEXT,
        source_file TEXT,
        created_at TEXT,
        FOREIGN KEY(document_id) REFERENCES source_documents(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS guideline_chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER,
        pdf_base TEXT,
        page_number INTEGER,
        chunk_id TEXT UNIQUE,
        chunk_number_on_page INTEGER,
        section_title TEXT,
        chunk_type TEXT,
        word_count INTEGER,
        cpt_codes TEXT,
        icd_codes TEXT,
        chunk_text TEXT,
        source_file TEXT,
        created_at TEXT,
        FOREIGN KEY(document_id) REFERENCES source_documents(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS time_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER,
        pdf_base TEXT,
        page_number INTEGER,
        rule_type TEXT,
        rule_text TEXT,
        context TEXT,
        cpt_codes TEXT,
        cpt_ranges TEXT,
        minute_mentions TEXT,
        source_file TEXT,
        created_at TEXT,
        FOREIGN KEY(document_id) REFERENCES source_documents(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS mdm_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER,
        pdf_base TEXT,
        page_number INTEGER,
        rule_type TEXT,
        rule_text TEXT,
        context TEXT,
        cpt_codes TEXT,
        source_file TEXT,
        created_at TEXT,
        FOREIGN KEY(document_id) REFERENCES source_documents(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS documentation_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER,
        pdf_base TEXT,
        page_number INTEGER,
        rule_type TEXT,
        rule_text TEXT,
        context TEXT,
        cpt_codes TEXT,
        source_file TEXT,
        created_at TEXT,
        FOREIGN KEY(document_id) REFERENCES source_documents(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS build_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_time TEXT,
        event_type TEXT,
        message TEXT
    )
    """)

    conn.commit()


def clear_loaded_tables(conn):
    tables = [
        "cpt_mentions",
        "guideline_chunks",
        "time_rules",
        "mdm_rules",
        "documentation_rules",
    ]

    for table in tables:
        conn.execute(f"DELETE FROM {table}")

    conn.commit()


def log_event(conn, event_type, message):
    conn.execute(
        "INSERT INTO build_log (event_time, event_type, message) VALUES (?, ?, ?)",
        (datetime.now().isoformat(timespec="seconds"), event_type, message),
    )
    conn.commit()


def get_or_create_document(conn, pdf_base):
    cur = conn.cursor()

    cur.execute(
        "SELECT id FROM source_documents WHERE pdf_base = ?",
        (pdf_base,),
    )
    row = cur.fetchone()

    if row:
        return row[0]

    cur.execute(
        "INSERT INTO source_documents (pdf_base, created_at) VALUES (?, ?)",
        (pdf_base, datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()

    return cur.lastrowid


def load_cpt_mentions(conn, csv_path):
    if not csv_path:
        log_event(conn, "warning", "No CPT mentions CSV found.")
        return 0

    df = pd.read_csv(csv_path).fillna("")
    count = 0

    for _, row in df.iterrows():
        pdf_base = row["pdf_base"]
        document_id = get_or_create_document(conn, pdf_base)

        conn.execute("""
            INSERT INTO cpt_mentions (
                document_id,
                pdf_base,
                page_number,
                cpt_code,
                context_type,
                context,
                source_file,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            document_id,
            pdf_base,
            int(row["page_number"]),
            row["cpt_code"],
            row["context_type"],
            row["context"],
            row["source_file"],
            datetime.now().isoformat(timespec="seconds"),
        ))

        count += 1

    conn.commit()
    log_event(conn, "load", f"Loaded {count} CPT mentions from {csv_path}")
    return count


def load_guideline_chunks(conn, csv_path):
    if not csv_path:
        log_event(conn, "warning", "No guideline chunks CSV found.")
        return 0

    df = pd.read_csv(csv_path).fillna("")
    count = 0

    for _, row in df.iterrows():
        pdf_base = row["pdf_base"]
        document_id = get_or_create_document(conn, pdf_base)

        conn.execute("""
            INSERT OR REPLACE INTO guideline_chunks (
                document_id,
                pdf_base,
                page_number,
                chunk_id,
                chunk_number_on_page,
                section_title,
                chunk_type,
                word_count,
                cpt_codes,
                icd_codes,
                chunk_text,
                source_file,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            document_id,
            pdf_base,
            int(row["page_number"]),
            row["chunk_id"],
            int(row["chunk_number_on_page"]),
            row["section_title"],
            row["chunk_type"],
            int(row["word_count"]),
            row["cpt_codes"],
            row["icd_codes"],
            row["chunk_text"],
            row["source_file"],
            datetime.now().isoformat(timespec="seconds"),
        ))

        count += 1

    conn.commit()
    log_event(conn, "load", f"Loaded {count} guideline chunks from {csv_path}")
    return count


def load_time_rules(conn, csv_path):
    if not csv_path:
        log_event(conn, "warning", "No time rules CSV found.")
        return 0

    df = pd.read_csv(csv_path).fillna("")
    count = 0

    for _, row in df.iterrows():
        pdf_base = row["pdf_base"]
        document_id = get_or_create_document(conn, pdf_base)

        conn.execute("""
            INSERT INTO time_rules (
                document_id,
                pdf_base,
                page_number,
                rule_type,
                rule_text,
                context,
                cpt_codes,
                cpt_ranges,
                minute_mentions,
                source_file,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            document_id,
            pdf_base,
            int(row["page_number"]),
            row["rule_type"],
            row["rule_text"],
            row["context"],
            row["cpt_codes"],
            row["cpt_ranges"],
            row["minute_mentions"],
            row["source_file"],
            datetime.now().isoformat(timespec="seconds"),
        ))

        count += 1

    conn.commit()
    log_event(conn, "load", f"Loaded {count} time rules from {csv_path}")
    return count


def load_mdm_rules(conn, csv_path):
    if not csv_path:
        log_event(conn, "warning", "No MDM rules CSV found.")
        return 0

    df = pd.read_csv(csv_path).fillna("")
    count = 0

    for _, row in df.iterrows():
        pdf_base = row["pdf_base"]
        document_id = get_or_create_document(conn, pdf_base)

        conn.execute("""
            INSERT INTO mdm_rules (
                document_id,
                pdf_base,
                page_number,
                rule_type,
                rule_text,
                context,
                cpt_codes,
                source_file,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            document_id,
            pdf_base,
            int(row["page_number"]),
            row["rule_type"],
            row["rule_text"],
            row["context"],
            row["cpt_codes"],
            row["source_file"],
            datetime.now().isoformat(timespec="seconds"),
        ))

        count += 1

    conn.commit()
    log_event(conn, "load", f"Loaded {count} MDM rules from {csv_path}")
    return count


def load_documentation_rules(conn, csv_path):
    if not csv_path:
        log_event(conn, "warning", "No documentation rules CSV found.")
        return 0

    df = pd.read_csv(csv_path).fillna("")
    count = 0

    for _, row in df.iterrows():
        pdf_base = row["pdf_base"]
        document_id = get_or_create_document(conn, pdf_base)

        conn.execute("""
            INSERT INTO documentation_rules (
                document_id,
                pdf_base,
                page_number,
                rule_type,
                rule_text,
                context,
                cpt_codes,
                source_file,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            document_id,
            pdf_base,
            int(row["page_number"]),
            row["rule_type"],
            row["rule_text"],
            row["context"],
            row["cpt_codes"],
            row["source_file"],
            datetime.now().isoformat(timespec="seconds"),
        ))

        count += 1

    conn.commit()
    log_event(conn, "load", f"Loaded {count} documentation rules from {csv_path}")
    return count


def write_build_report(
    cpt_csv,
    chunk_csv,
    time_csv,
    mdm_csv,
    documentation_csv,
    cpt_count,
    chunk_count,
    time_count,
    mdm_count,
    documentation_count,
):
    report_path = os.path.join(REPORT_DIR, "sqlite_build_report.txt")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("SQLite Knowledge Base Build Report\n")
        f.write("=================================\n\n")
        f.write(f"Database: {DB_PATH}\n\n")
        f.write(f"CPT source CSV: {cpt_csv}\n")
        f.write(f"Guideline source CSV: {chunk_csv}\n")
        f.write(f"Time rules CSV: {time_csv}\n")
        f.write(f"MDM rules CSV: {mdm_csv}\n")
        f.write(f"Documentation rules CSV: {documentation_csv}\n\n")
        f.write(f"CPT mentions loaded: {cpt_count}\n")
        f.write(f"Guideline chunks loaded: {chunk_count}\n")
        f.write(f"Time rules loaded: {time_count}\n")
        f.write(f"MDM rules loaded: {mdm_count}\n")
        f.write(f"Documentation rules loaded: {documentation_count}\n")
        f.write(f"Build time: {datetime.now().isoformat(timespec='seconds')}\n")

    print(f"Saved build report: {report_path}")


def main():
    cpt_csv = latest_file(os.path.join(PARSED_RULES_DIR, "cpt_mentions_*.csv"))
    chunk_csv = latest_file(os.path.join(PARSED_RULES_DIR, "guideline_chunks_*.csv"))
    time_csv = latest_file(os.path.join(PARSED_RULES_DIR, "time_rules_*.csv"))
    mdm_csv = latest_file(os.path.join(PARSED_RULES_DIR, "mdm_rules_*.csv"))
    documentation_csv = latest_file(os.path.join(PARSED_RULES_DIR, "documentation_rules_*.csv"))

    print(f"Using CPT mentions CSV:       {cpt_csv}")
    print(f"Using guideline chunks CSV:   {chunk_csv}")
    print(f"Using time rules CSV:         {time_csv}")
    print(f"Using MDM rules CSV:          {mdm_csv}")
    print(f"Using documentation CSV:      {documentation_csv}")

    conn = sqlite3.connect(DB_PATH)

    create_tables(conn)
    clear_loaded_tables(conn)

    cpt_count = load_cpt_mentions(conn, cpt_csv)
    chunk_count = load_guideline_chunks(conn, chunk_csv)
    time_count = load_time_rules(conn, time_csv)
    mdm_count = load_mdm_rules(conn, mdm_csv)
    documentation_count = load_documentation_rules(conn, documentation_csv)

    log_event(conn, "build_complete", "SQLite knowledge base build completed.")

    conn.close()

    print()
    print(f"Database created/updated: {DB_PATH}")
    print(f"CPT mentions loaded: {cpt_count}")
    print(f"Guideline chunks loaded: {chunk_count}")
    print(f"Time rules loaded: {time_count}")
    print(f"MDM rules loaded: {mdm_count}")
    print(f"Documentation rules loaded: {documentation_count}")

    write_build_report(
        cpt_csv,
        chunk_csv,
        time_csv,
        mdm_csv,
        documentation_csv,
        cpt_count,
        chunk_count,
        time_count,
        mdm_count,
        documentation_count,
    )


if __name__ == "__main__":
    main()