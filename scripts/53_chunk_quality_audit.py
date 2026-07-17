import sqlite3
import csv
import re
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).resolve().parent.parent / "database" / "coding_knowledge_base.sqlite"
REPORT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
CSV_REPORT = REPORT_DIR / f"chunk_quality_audit_{TIMESTAMP}.csv"
TXT_REPORT = REPORT_DIR / f"chunk_quality_audit_{TIMESTAMP}.txt"

TARGET_TABLES = [
    "guideline_chunks",
    "documentation_rules",
    "mdm_rules",
    "time_rules",
    "em_categories",
    "cpt_mentions",
    "cpt_ranges",
    "icd_rules",
    "table_references",
]

TEXT_COLUMNS_CANDIDATES = [
    "chunk_text",
    "text",
    "content",
    "rule_text",
    "description",
    "table_text",
    "raw_text",
    "extracted_text",
]

SECTION_COLUMNS_CANDIDATES = [
    "section_title",
    "section",
    "heading",
    "category",
    "rule_type",
    "chunk_type",
]

PAGE_COLUMNS_CANDIDATES = [
    "page_number",
    "page",
    "start_page",
]

PDF_COLUMNS_CANDIDATES = [
    "pdf_base",
    "pdf",
    "source_pdf",
    "document_name",
    "source_document",
]

CHUNK_ID_COLUMNS_CANDIDATES = [
    "chunk_id",
    "id",
]

MDM_TERMS = [
    "medical decision making",
    "mdm",
    "number and complexity of problems",
    "amount and/or complexity of data",
    "amount and complexity of data",
    "data to be reviewed and analyzed",
    "risk of complications",
    "morbidity or mortality",
    "straightforward mdm",
    "low mdm",
    "moderate mdm",
    "high mdm",
]

CPT_TERMS = [
    "99202",
    "99203",
    "99204",
    "99205",
    "99212",
    "99213",
    "99214",
    "99215",
]

SPLIT_ENDINGS = [
    "and",
    "or",
    "of",
    "the",
    "with",
    "for",
    "to",
    "by",
    "including",
    "include",
    "includes",
    "reviewed",
    "analyzed",
    "complexity",
    "risk",
]


def get_columns(cur, table):
    cur.execute(f"PRAGMA table_info({table})")
    return [row[1] for row in cur.fetchall()]


def table_exists(cur, table):
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    )
    return cur.fetchone() is not None


def pick_column(columns, candidates):
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def safe_get(row, col, default=""):
    if col and col in row.keys():
        value = row[col]
        return "" if value is None else str(value)
    return default


def word_count(text):
    return len(re.findall(r"\b\w+\b", text or ""))


def normalize_space(text):
    return re.sub(r"\s+", " ", text or "").strip()


def has_any(text, terms):
    lower = (text or "").lower()
    return any(term.lower() in lower for term in terms)


def find_terms(text, terms):
    lower = (text or "").lower()
    return [term for term in terms if term.lower() in lower]


def suspicious_flags(text, wc, section_title):
    flags = []
    clean = normalize_space(text)
    lower = clean.lower()

    if wc < 20:
        flags.append("very_short_chunk")
    elif wc < 40:
        flags.append("short_chunk")

    if wc > 450:
        flags.append("very_long_chunk")

    if clean and lower.split()[-1].strip(".,;:") in SPLIT_ENDINGS:
        flags.append("ends_like_split_sentence")

    if clean and not re.search(r"[.!?)]$", clean):
        flags.append("no_terminal_punctuation")

    if has_any(clean, MDM_TERMS):
        flags.append("contains_mdm_term")

    if has_any(clean, CPT_TERMS):
        flags.append("contains_e_m_cpt_code")

    found_mdm = find_terms(clean, MDM_TERMS)
    if found_mdm and "risk of complications" not in lower and "morbidity or mortality" not in lower:
        if (
            "medical decision making" in lower
            or "number and complexity" in lower
            or "amount and/or complexity" in lower
            or "amount and complexity" in lower
        ):
            flags.append("possible_mdm_split_missing_risk_component")

    if "risk of complications" in lower or "morbidity or mortality" in lower:
        flags.append("contains_mdm_risk_component")

    if section_title and has_any(section_title, ["medical decision making", "mdm"]):
        flags.append("mdm_section_title")

    return flags


def load_rows_from_table(cur, table):
    if not table_exists(cur, table):
        return []

    columns = get_columns(cur, table)
    if not columns:
        return []

    text_col = pick_column(columns, TEXT_COLUMNS_CANDIDATES)
    if not text_col:
        return []

    section_col = pick_column(columns, SECTION_COLUMNS_CANDIDATES)
    page_col = pick_column(columns, PAGE_COLUMNS_CANDIDATES)
    pdf_col = pick_column(columns, PDF_COLUMNS_CANDIDATES)
    chunk_id_col = pick_column(columns, CHUNK_ID_COLUMNS_CANDIDATES)

    select_cols = list(dict.fromkeys(
        [c for c in [chunk_id_col, pdf_col, page_col, section_col, text_col] if c]
    ))

    sql = f"SELECT {', '.join(select_cols)} FROM {table}"
    cur.execute(sql)

    rows = []
    for raw in cur.fetchall():
        text = safe_get(raw, text_col)
        section_title = safe_get(raw, section_col)
        pdf = safe_get(raw, pdf_col, table)
        page = safe_get(raw, page_col)
        chunk_id = safe_get(raw, chunk_id_col)

        wc = word_count(text)
        flags = suspicious_flags(text, wc, section_title)

        rows.append({
            "source_table": table,
            "chunk_id": chunk_id,
            "pdf": pdf,
            "page": page,
            "chunk_type": table,
            "section_title": section_title,
            "word_count": wc,
            "flags": "; ".join(flags),
            "matched_mdm_terms": "; ".join(find_terms(text + " " + section_title, MDM_TERMS)),
            "matched_cpt_terms": "; ".join(find_terms(text + " " + section_title, CPT_TERMS)),
            "preview": normalize_space(text)[:300],
            "full_text": normalize_space(text),
        })

    return rows


def sort_key(row):
    pdf = row.get("pdf", "")
    try:
        page = int(row.get("page", "") or 0)
    except ValueError:
        page = 0

    try:
        chunk_id_num = int(row.get("chunk_id", "") or 0)
    except ValueError:
        chunk_id_num = 0

    return (pdf, page, row.get("source_table", ""), chunk_id_num)


def write_csv(rows):
    fieldnames = [
        "source_table",
        "chunk_id",
        "pdf",
        "page",
        "chunk_type",
        "section_title",
        "word_count",
        "flags",
        "matched_mdm_terms",
        "matched_cpt_terms",
        "preview",
    ]

    with CSV_REPORT.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def write_txt(rows):
    flagged = [r for r in rows if r["flags"]]
    mdm_rows = [r for r in rows if "contains_mdm_term" in r["flags"] or "mdm_section_title" in r["flags"]]
    risk_rows = [r for r in rows if "contains_mdm_risk_component" in r["flags"]]
    possible_split = [r for r in rows if "possible_mdm_split_missing_risk_component" in r["flags"]]
    short_rows = [r for r in rows if "very_short_chunk" in r["flags"] or "short_chunk" in r["flags"]]

    with TXT_REPORT.open("w", encoding="utf-8") as f:
        f.write("Chunk Quality Audit\n")
        f.write("=" * 100 + "\n\n")

        f.write(f"Database: {DB_PATH}\n")
        f.write(f"Total audited rows: {len(rows)}\n")
        f.write(f"Flagged rows: {len(flagged)}\n")
        f.write(f"MDM-related rows: {len(mdm_rows)}\n")
        f.write(f"Rows containing risk component: {len(risk_rows)}\n")
        f.write(f"Possible MDM split rows missing risk component: {len(possible_split)}\n")
        f.write(f"Short or very short rows: {len(short_rows)}\n\n")

        f.write("Most Important Finding Targets\n")
        f.write("-" * 100 + "\n")
        if possible_split:
            f.write("Possible split MDM chunks were found. These may explain why RAG retrieves problems/data but misses risk.\n\n")
        else:
            f.write("No obvious split MDM chunks missing risk were found by keyword logic.\n\n")

        f.write("Possible MDM Split Rows\n")
        f.write("-" * 100 + "\n")
        for row in possible_split[:50]:
            f.write(
                f"\nTable: {row['source_table']} | ID: {row['chunk_id']} | PDF: {row['pdf']} | "
                f"Page: {row['page']} | Words: {row['word_count']}\n"
            )
            f.write(f"Section: {row['section_title']}\n")
            f.write(f"Flags: {row['flags']}\n")
            f.write(f"Preview: {row['preview']}\n")

        f.write("\n\nRows Containing MDM Risk Component\n")
        f.write("-" * 100 + "\n")
        for row in risk_rows[:50]:
            f.write(
                f"\nTable: {row['source_table']} | ID: {row['chunk_id']} | PDF: {row['pdf']} | "
                f"Page: {row['page']} | Words: {row['word_count']}\n"
            )
            f.write(f"Section: {row['section_title']}\n")
            f.write(f"Flags: {row['flags']}\n")
            f.write(f"Preview: {row['preview']}\n")

        f.write("\n\nAll MDM-Related Rows\n")
        f.write("-" * 100 + "\n")
        for row in mdm_rows[:100]:
            f.write(
                f"\nTable: {row['source_table']} | ID: {row['chunk_id']} | PDF: {row['pdf']} | "
                f"Page: {row['page']} | Words: {row['word_count']}\n"
            )
            f.write(f"Section: {row['section_title']}\n")
            f.write(f"Matched MDM Terms: {row['matched_mdm_terms']}\n")
            f.write(f"Flags: {row['flags']}\n")
            f.write(f"Preview: {row['preview']}\n")

        f.write("\n\nSuspicious Short Chunks\n")
        f.write("-" * 100 + "\n")
        for row in short_rows[:100]:
            f.write(
                f"\nTable: {row['source_table']} | ID: {row['chunk_id']} | PDF: {row['pdf']} | "
                f"Page: {row['page']} | Words: {row['word_count']}\n"
            )
            f.write(f"Section: {row['section_title']}\n")
            f.write(f"Flags: {row['flags']}\n")
            f.write(f"Preview: {row['preview']}\n")


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    all_rows = []
    for table in TARGET_TABLES:
        all_rows.extend(load_rows_from_table(cur, table))

    con.close()

    all_rows = sorted(all_rows, key=sort_key)

    write_csv(all_rows)
    write_txt(all_rows)

    flagged = [r for r in all_rows if r["flags"]]
    possible_split = [r for r in all_rows if "possible_mdm_split_missing_risk_component" in r["flags"]]
    risk_rows = [r for r in all_rows if "contains_mdm_risk_component" in r["flags"]]

    print()
    print("Chunk Quality Audit Complete")
    print("=" * 80)
    print(f"Audited rows: {len(all_rows)}")
    print(f"Flagged rows: {len(flagged)}")
    print(f"Possible MDM split rows missing risk component: {len(possible_split)}")
    print(f"Rows containing MDM risk component: {len(risk_rows)}")
    print()
    print(f"CSV report: {CSV_REPORT}")
    print(f"TXT report: {TXT_REPORT}")
    print()

    if possible_split and risk_rows:
        print("Interpretation:")
        print("Possible MDM split detected. The risk component exists somewhere, but may be in a neighboring or separate chunk.")
    elif possible_split and not risk_rows:
        print("Interpretation:")
        print("MDM chunks were found, but no obvious risk-component row was found. Search the OCR text directly next.")
    elif risk_rows:
        print("Interpretation:")
        print("Risk component exists in the database. Retrieval may need neighbor expansion or reranking.")
    else:
        print("Interpretation:")
        print("No obvious MDM split detected by keyword audit.")


if __name__ == "__main__":
    main()