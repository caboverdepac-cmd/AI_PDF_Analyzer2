import re
import csv
import sqlite3
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEXT_DIR = PROJECT_ROOT / "output" / "extracted_text"
PARSED_RULES_DIR = PROJECT_ROOT / "output" / "parsed_rules"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"

PARSED_RULES_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


TABLE_REFERENCE_PATTERNS = [
    re.compile(r"\bTable\s+\d+(?:\.\d+)?\b", re.IGNORECASE),
    re.compile(r"\bsee\s+Table\s+\d+(?:\.\d+)?\b", re.IGNORECASE),
    re.compile(r"\bas\s+shown\s+in\s+Table\s+\d+(?:\.\d+)?\b", re.IGNORECASE),
    re.compile(r"\bthe\s+following\s+table\b", re.IGNORECASE),
    re.compile(r"\bLevels?\s+of\s+Medical\s+Decision\s+Making\b", re.IGNORECASE),
    re.compile(r"\bElements?\s+of\s+Medical\s+Decision\s+Making\b", re.IGNORECASE),
    re.compile(r"\bAmount\s+and/or\s+Complexity\s+of\s+Data\b", re.IGNORECASE),
    re.compile(r"\bRisk\s+of\s+Complications\b", re.IGNORECASE),
]


TABLE_LIKE_KEYWORDS = [
    "straightforward",
    "low",
    "moderate",
    "high",
    "minimal",
    "limited",
    "extensive",
    "number and complexity of problems addressed",
    "amount and/or complexity of data",
    "risk of complications",
    "morbidity",
    "mortality",
    "medical decision making",
]


def get_timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def clean_text(text):
    return re.sub(r"\s+", " ", text).strip()


def extract_page_number(filename):
    match = re.search(r"page[_\-\s]*(\d+)", filename, re.IGNORECASE)
    if match:
        return int(match.group(1))

    match = re.search(r"(\d+)", filename)
    if match:
        return int(match.group(1))

    return None


def get_context(text, start, end, window=600):
    left = max(0, start - window)
    right = min(len(text), end + window)
    return clean_text(text[left:right])


def score_table_likelihood(context):
    context_lower = context.lower()
    score = 0

    for keyword in TABLE_LIKE_KEYWORDS:
        if keyword in context_lower:
            score += 1

    if re.search(r"\b9920[2-5]\b", context):
        score += 1

    if re.search(r"\b9921[1-5]\b", context):
        score += 1

    if re.search(r"\b(minutes?|mins?)\b", context_lower):
        score += 1

    if re.search(r"\b(mdm|medical decision making)\b", context_lower):
        score += 1

    return score


def classify_table_reference(context):
    context_lower = context.lower()

    if "medical decision making" in context_lower or "mdm" in context_lower:
        return "mdm_table_reference"

    if "time" in context_lower or "minute" in context_lower:
        return "time_table_reference"

    if "risk of complications" in context_lower or "morbidity" in context_lower:
        return "risk_table_reference"

    if "amount and/or complexity of data" in context_lower:
        return "data_table_reference"

    if "cpt" in context_lower or re.search(r"\b99\d{3}\b", context):
        return "cpt_table_reference"

    return "general_table_reference"


def find_text_files():
    return sorted(TEXT_DIR.rglob("*.txt"))


def extract_table_references_from_file(path):
    text = path.read_text(encoding="utf-8", errors="ignore")
    page_number = extract_page_number(path.name)

    rows = []

    for pattern in TABLE_REFERENCE_PATTERNS:
        for match in pattern.finditer(text):
            matched_text = clean_text(match.group(0))
            context = get_context(text, match.start(), match.end())
            table_likelihood_score = score_table_likelihood(context)
            reference_type = classify_table_reference(context)

            rows.append({
                "source_document": "em.pdf",
                "source_file": path.name,
                "page_number": page_number,
                "matched_text": matched_text,
                "reference_type": reference_type,
                "table_likelihood_score": table_likelihood_score,
                "context": context,
                "extraction_method": "regex_table_reference",
                "created_at": datetime.now().isoformat(timespec="seconds"),
            })

    return rows


def deduplicate(rows):
    seen = set()
    unique = []

    for row in rows:
        key = (
            row["source_document"],
            row["page_number"],
            row["matched_text"],
            row["reference_type"],
            row["context"][:200],
        )

        if key not in seen:
            seen.add(key)
            unique.append(row)

    return unique


def create_table_references_table(conn):
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS table_references (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_document TEXT,
            source_file TEXT,
            page_number INTEGER,
            matched_text TEXT,
            reference_type TEXT,
            table_likelihood_score INTEGER,
            context TEXT,
            extraction_method TEXT,
            created_at TEXT,
            UNIQUE(source_document, page_number, matched_text, reference_type, context)
        )
    """)

    conn.commit()


def insert_table_references(conn, rows):
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for row in rows:
        try:
            cursor.execute("""
                INSERT INTO table_references (
                    source_document,
                    source_file,
                    page_number,
                    matched_text,
                    reference_type,
                    table_likelihood_score,
                    context,
                    extraction_method,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                row["source_document"],
                row["source_file"],
                row["page_number"],
                row["matched_text"],
                row["reference_type"],
                row["table_likelihood_score"],
                row["context"],
                row["extraction_method"],
                row["created_at"],
            ))
            inserted += 1
        except sqlite3.IntegrityError:
            skipped += 1

    conn.commit()
    return inserted, skipped


def write_csv(path, rows):
    fieldnames = [
        "source_document",
        "source_file",
        "page_number",
        "matched_text",
        "reference_type",
        "table_likelihood_score",
        "context",
        "extraction_method",
        "created_at",
    ]

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    run_timestamp = get_timestamp()

    output_csv = PARSED_RULES_DIR / f"table_references_{run_timestamp}.csv"
    report_csv = REPORTS_DIR / f"table_references_report_{run_timestamp}.csv"

    text_files = find_text_files()

    if not text_files:
        print(f"No text files found in: {TEXT_DIR}")
        return

    all_rows = []

    for path in text_files:
        all_rows.extend(extract_table_references_from_file(path))

    unique_rows = deduplicate(all_rows)

    write_csv(output_csv, unique_rows)
    write_csv(report_csv, unique_rows)

    conn = sqlite3.connect(DATABASE_PATH)
    create_table_references_table(conn)
    inserted, skipped = insert_table_references(conn, unique_rows)
    conn.close()

    print(f"Saved table references: {output_csv}")
    print(f"Saved report:           {report_csv}")
    print()
    print(f"Text files scanned: {len(text_files)}")
    print(f"Total table references found: {len(unique_rows)}")
    print(f"Inserted into SQLite: {inserted}")
    print(f"Skipped duplicates: {skipped}")
    print()

    for row in unique_rows:
        print(f"Page {row['page_number']} | {row['reference_type']} | score {row['table_likelihood_score']}")
        print(f"  Match: {row['matched_text']}")
        print(f"  Context: {row['context'][:350]}...")
        print()


if __name__ == "__main__":
    main()