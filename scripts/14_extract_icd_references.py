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


ICD_PATTERNS = [
    re.compile(r"\bICD[-\s]?10[-\s]?CM\b", re.IGNORECASE),
    re.compile(r"\bICD[-\s]?10\b", re.IGNORECASE),
    re.compile(r"\bdiagnosis codes?\b", re.IGNORECASE),
    re.compile(r"\bdiagnoses\b", re.IGNORECASE),
    re.compile(r"\bdiagnostic coding\b", re.IGNORECASE),
    re.compile(r"\bmedical necessity\b", re.IGNORECASE),
]


ICD_CODE_PATTERN = re.compile(
    r"\b[A-TV-Z][0-9][0-9AB](?:\.[A-Z0-9]{1,4})?\b",
    re.IGNORECASE
)


CATEGORY_KEYWORDS = {
    "icd10_reference": [
        "icd-10",
        "icd 10",
        "icd-10-cm",
        "icd 10 cm",
    ],
    "diagnosis_code_guideline": [
        "diagnosis code",
        "diagnosis codes",
        "diagnostic coding",
    ],
    "medical_necessity": [
        "medical necessity",
        "medically necessary",
        "support medical necessity",
    ],
    "diagnosis_selection": [
        "select diagnosis",
        "reported diagnosis",
        "diagnoses reported",
        "primary diagnosis",
        "secondary diagnosis",
    ],
    "general_diagnosis_reference": [
        "diagnosis",
        "diagnoses",
    ],
}


def timestamp():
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


def get_context(text, start, end, window=400):
    left = max(0, start - window)
    right = min(len(text), end + window)
    return clean_text(text[left:right])


def classify_icd_reference(context):
    context_lower = context.lower()

    for category, keywords in CATEGORY_KEYWORDS.items():
        for keyword in keywords:
            if keyword in context_lower:
                return category

    return "general_icd_reference"


def find_text_files():
    return sorted(TEXT_DIR.rglob("*.txt"))


def extract_icd_references_from_file(path):
    text = path.read_text(encoding="utf-8", errors="ignore")
    page_number = extract_page_number(path.name)

    results = []

    for pattern in ICD_PATTERNS:
        for match in pattern.finditer(text):
            matched_text = clean_text(match.group(0))
            context = get_context(text, match.start(), match.end())
            category = classify_icd_reference(context)

            codes_found = sorted(set(ICD_CODE_PATTERN.findall(context)))
            codes_found_text = "; ".join(codes_found)

            results.append({
                "source_document": "em.pdf",
                "source_file": path.name,
                "page_number": page_number,
                "matched_text": matched_text,
                "icd_codes_found": codes_found_text,
                "category": category,
                "context": context,
                "extraction_method": "regex_icd_reference",
                "created_at": datetime.now().isoformat(timespec="seconds"),
            })

    return results


def deduplicate(results):
    seen = set()
    unique = []

    for item in results:
        key = (
            item["source_document"],
            item["page_number"],
            item["matched_text"],
            item["category"],
            item["context"][:150],
        )

        if key not in seen:
            seen.add(key)
            unique.append(item)

    return unique


def create_icd_rules_table(conn):
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS icd_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_document TEXT,
            source_file TEXT,
            page_number INTEGER,
            matched_text TEXT,
            icd_codes_found TEXT,
            category TEXT,
            context TEXT,
            extraction_method TEXT,
            created_at TEXT,
            UNIQUE(source_document, page_number, matched_text, category, context)
        )
    """)

    conn.commit()


def insert_icd_rules(conn, rows):
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for row in rows:
        try:
            cursor.execute("""
                INSERT INTO icd_rules (
                    source_document,
                    source_file,
                    page_number,
                    matched_text,
                    icd_codes_found,
                    category,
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
                row["icd_codes_found"],
                row["category"],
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
        "icd_codes_found",
        "category",
        "context",
        "extraction_method",
        "created_at",
    ]

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    run_timestamp = timestamp()

    output_csv = PARSED_RULES_DIR / f"icd_rules_{run_timestamp}.csv"
    report_csv = REPORTS_DIR / f"icd_rules_report_{run_timestamp}.csv"

    text_files = find_text_files()

    if not text_files:
        print(f"No text files found in: {TEXT_DIR}")
        return

    all_results = []

    for path in text_files:
        all_results.extend(extract_icd_references_from_file(path))

    unique_results = deduplicate(all_results)

    write_csv(output_csv, unique_results)
    write_csv(report_csv, unique_results)

    conn = sqlite3.connect(DATABASE_PATH)
    create_icd_rules_table(conn)
    inserted, skipped = insert_icd_rules(conn, unique_results)
    conn.close()

    print(f"Saved ICD rules: {output_csv}")
    print(f"Saved report:    {report_csv}")
    print()
    print(f"Text files scanned: {len(text_files)}")
    print(f"Total ICD references found: {len(unique_results)}")
    print(f"Inserted into SQLite: {inserted}")
    print(f"Skipped duplicates: {skipped}")
    print()

    for row in unique_results:
        print(f"Page {row['page_number']} | {row['category']}")
        print(f"  Match: {row['matched_text']}")
        if row["icd_codes_found"]:
            print(f"  ICD codes found: {row['icd_codes_found']}")
        print(f"  Context: {row['context'][:300]}...")
        print()


if __name__ == "__main__":
    main()