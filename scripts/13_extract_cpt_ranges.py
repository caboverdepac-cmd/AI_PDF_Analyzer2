import os
import re
import csv
import sqlite3
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEXT_DIR = PROJECT_ROOT / "output" / "extracted_text"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"
PARSED_RULES_DIR = PROJECT_ROOT / "output" / "parsed_rules"
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)
PARSED_RULES_DIR.mkdir(parents=True, exist_ok=True)


CPT_RANGE_PATTERNS = [
    re.compile(r"\b(?P<start>\d{5})\s*(?:-|–|—|to|through)\s*(?P<end>\d{5})\b", re.IGNORECASE),
    re.compile(r"\bCPT\s+codes?\s+(?P<start>\d{5})\s*(?:-|–|—|to|through)\s*(?P<end>\d{5})\b", re.IGNORECASE),
    re.compile(r"\bcodes?\s+(?P<start>\d{5})\s*(?:-|–|—|to|through)\s*(?P<end>\d{5})\b", re.IGNORECASE),
]


CATEGORY_KEYWORDS = {
    "office_outpatient_new_patient": ["99202", "99203", "99204", "99205", "new patient"],
    "office_outpatient_established_patient": ["99211", "99212", "99213", "99214", "99215", "established patient"],
    "consultation": ["consultation", "consult"],
    "emergency_department": ["emergency department", "ed visit"],
    "hospital_inpatient": ["hospital inpatient", "inpatient"],
    "prolonged_services": ["prolonged service", "prolonged services"],
}


def get_timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def extract_page_number(filename):
    match = re.search(r"page[_\-\s]*(\d+)", filename, re.IGNORECASE)
    if match:
        return int(match.group(1))

    match = re.search(r"(\d+)", filename)
    if match:
        return int(match.group(1))

    return None


def clean_whitespace(text):
    return re.sub(r"\s+", " ", text).strip()


def get_context(text, start_index, end_index, window=300):
    left = max(0, start_index - window)
    right = min(len(text), end_index + window)
    return clean_whitespace(text[left:right])


def classify_range(start_code, end_code, context):
    context_lower = context.lower()
    code_text = f"{start_code}-{end_code}"

    if start_code == "99202" and end_code == "99205":
        return "office_outpatient_new_patient"

    if start_code == "99211" and end_code == "99215":
        return "office_outpatient_established_patient"

    for category, keywords in CATEGORY_KEYWORDS.items():
        for keyword in keywords:
            if keyword.lower() in context_lower or keyword in code_text:
                return category

    return "general_cpt_range"


def is_valid_cpt_range(start_code, end_code):
    try:
        start_num = int(start_code)
        end_num = int(end_code)
    except ValueError:
        return False

    if start_num > end_num:
        return False

    if start_num < 10000 or end_num > 99999:
        return False

    return True


def find_text_files():
    text_files = []

    for path in TEXT_DIR.rglob("*.txt"):
        text_files.append(path)

    return sorted(text_files)


def extract_cpt_ranges_from_file(path):
    results = []

    text = path.read_text(encoding="utf-8", errors="ignore")
    page_number = extract_page_number(path.name)
    source_file = path.name

    for pattern in CPT_RANGE_PATTERNS:
        for match in pattern.finditer(text):
            start_code = match.group("start")
            end_code = match.group("end")

            if not is_valid_cpt_range(start_code, end_code):
                continue

            range_text = clean_whitespace(match.group(0))
            context = get_context(text, match.start(), match.end())
            category = classify_range(start_code, end_code, context)

            results.append({
                "source_document": "em.pdf",
                "source_file": source_file,
                "page_number": page_number,
                "start_code": start_code,
                "end_code": end_code,
                "range_text": range_text,
                "category": category,
                "context": context,
                "extraction_method": "regex_cpt_range",
                "created_at": datetime.now().isoformat(timespec="seconds"),
            })

    return results


def deduplicate_results(results):
    seen = set()
    unique = []

    for item in results:
        key = (
            item["source_document"],
            item["page_number"],
            item["start_code"],
            item["end_code"],
            item["range_text"],
        )

        if key not in seen:
            seen.add(key)
            unique.append(item)

    return unique


def create_cpt_ranges_table(conn):
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cpt_ranges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_document TEXT,
            source_file TEXT,
            page_number INTEGER,
            start_code TEXT NOT NULL,
            end_code TEXT NOT NULL,
            range_text TEXT,
            category TEXT,
            context TEXT,
            extraction_method TEXT,
            created_at TEXT,
            UNIQUE(source_document, page_number, start_code, end_code, range_text)
        )
    """)

    conn.commit()


def insert_cpt_ranges(conn, results):
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for item in results:
        try:
            cursor.execute("""
                INSERT INTO cpt_ranges (
                    source_document,
                    source_file,
                    page_number,
                    start_code,
                    end_code,
                    range_text,
                    category,
                    context,
                    extraction_method,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                item["source_document"],
                item["source_file"],
                item["page_number"],
                item["start_code"],
                item["end_code"],
                item["range_text"],
                item["category"],
                item["context"],
                item["extraction_method"],
                item["created_at"],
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
        "start_code",
        "end_code",
        "range_text",
        "category",
        "context",
        "extraction_method",
        "created_at",
    ]

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    timestamp = get_timestamp()

    output_csv = PARSED_RULES_DIR / f"cpt_ranges_{timestamp}.csv"
    report_csv = REPORTS_DIR / f"cpt_ranges_report_{timestamp}.csv"

    text_files = find_text_files()

    if not text_files:
        print(f"No text files found in: {TEXT_DIR}")
        return

    all_results = []

    for path in text_files:
        file_results = extract_cpt_ranges_from_file(path)
        all_results.extend(file_results)

    unique_results = deduplicate_results(all_results)

    write_csv(output_csv, unique_results)
    write_csv(report_csv, unique_results)

    conn = sqlite3.connect(DATABASE_PATH)
    create_cpt_ranges_table(conn)
    inserted, skipped = insert_cpt_ranges(conn, unique_results)
    conn.close()

    print(f"Saved CPT ranges: {output_csv}")
    print(f"Saved report:     {report_csv}")
    print()
    print(f"Text files scanned: {len(text_files)}")
    print(f"Total CPT ranges found: {len(unique_results)}")
    print(f"Inserted into SQLite: {inserted}")
    print(f"Skipped duplicates: {skipped}")
    print()

    for item in unique_results:
        print(f"Page {item['page_number']} | {item['category']}")
        print(f"  {item['range_text']}")
        print(f"  Context: {item['context'][:250]}...")
        print()


if __name__ == "__main__":
    main()