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


EM_CATEGORY_PATTERNS = {
    "office_or_other_outpatient_services": [
        r"\bOffice or Other Outpatient Services\b",
        r"\bOffice/Outpatient Services\b",
        r"\bOffice Outpatient Services\b",
    ],
    "hospital_inpatient_and_observation_care_services": [
        r"\bHospital Inpatient and Observation Care Services\b",
        r"\bHospital Inpatient Services\b",
        r"\bObservation Care Services\b",
    ],
    "consultations": [
        r"\bConsultations\b",
        r"\bConsultation Services\b",
    ],
    "emergency_department_services": [
        r"\bEmergency Department Services\b",
    ],
    "nursing_facility_services": [
        r"\bNursing Facility Services\b",
    ],
    "home_or_residence_services": [
        r"\bHome or Residence Services\b",
        r"\bHome Services\b",
        r"\bResidence Services\b",
    ],
    "prolonged_services": [
        r"\bProlonged Service With or Without Direct Patient Contact\b",
        r"\bProlonged Services\b",
        r"\bProlonged Service\b",
    ],
}


KNOWN_CATEGORY_CPT_RANGES = {
    "office_or_other_outpatient_services": "99202-99215",
    "hospital_inpatient_and_observation_care_services": "99221-99239",
    "consultations": "99242-99255",
    "emergency_department_services": "99281-99285",
    "nursing_facility_services": "99304-99316",
    "home_or_residence_services": "99341-99350",
    "prolonged_services": "99417-99418, 99446-99449, 99451",
}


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


def get_context(text, start, end, window=450):
    left = max(0, start - window)
    right = min(len(text), end + window)
    return clean_text(text[left:right])


def find_text_files():
    return sorted(TEXT_DIR.rglob("*.txt"))


def extract_categories_from_file(path):
    text = path.read_text(encoding="utf-8", errors="ignore")
    page_number = extract_page_number(path.name)

    results = []

    for category_key, patterns in EM_CATEGORY_PATTERNS.items():
        for pattern_text in patterns:
            pattern = re.compile(pattern_text, re.IGNORECASE)

            for match in pattern.finditer(text):
                matched_text = clean_text(match.group(0))
                context = get_context(text, match.start(), match.end())
                cpt_range_hint = KNOWN_CATEGORY_CPT_RANGES.get(category_key, "")

                results.append({
                    "source_document": "em.pdf",
                    "source_file": path.name,
                    "page_number": page_number,
                    "category_key": category_key,
                    "category_name": matched_text,
                    "cpt_range_hint": cpt_range_hint,
                    "context": context,
                    "extraction_method": "regex_em_category",
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                })

    return results


def deduplicate(rows):
    seen = set()
    unique = []

    for row in rows:
        key = (
            row["source_document"],
            row["page_number"],
            row["category_key"],
            row["category_name"],
        )

        if key not in seen:
            seen.add(key)
            unique.append(row)

    return unique


def create_em_categories_table(conn):
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS em_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_document TEXT,
            source_file TEXT,
            page_number INTEGER,
            category_key TEXT NOT NULL,
            category_name TEXT NOT NULL,
            cpt_range_hint TEXT,
            context TEXT,
            extraction_method TEXT,
            created_at TEXT,
            UNIQUE(source_document, page_number, category_key, category_name)
        )
    """)

    conn.commit()


def insert_em_categories(conn, rows):
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for row in rows:
        try:
            cursor.execute("""
                INSERT INTO em_categories (
                    source_document,
                    source_file,
                    page_number,
                    category_key,
                    category_name,
                    cpt_range_hint,
                    context,
                    extraction_method,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                row["source_document"],
                row["source_file"],
                row["page_number"],
                row["category_key"],
                row["category_name"],
                row["cpt_range_hint"],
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
        "category_key",
        "category_name",
        "cpt_range_hint",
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

    output_csv = PARSED_RULES_DIR / f"em_categories_{run_timestamp}.csv"
    report_csv = REPORTS_DIR / f"em_categories_report_{run_timestamp}.csv"

    text_files = find_text_files()

    if not text_files:
        print(f"No text files found in: {TEXT_DIR}")
        return

    all_rows = []

    for path in text_files:
        all_rows.extend(extract_categories_from_file(path))

    unique_rows = deduplicate(all_rows)

    write_csv(output_csv, unique_rows)
    write_csv(report_csv, unique_rows)

    conn = sqlite3.connect(DATABASE_PATH)
    create_em_categories_table(conn)
    inserted, skipped = insert_em_categories(conn, unique_rows)
    conn.close()

    print(f"Saved E/M categories: {output_csv}")
    print(f"Saved report:         {report_csv}")
    print()
    print(f"Text files scanned: {len(text_files)}")
    print(f"Total E/M categories found: {len(unique_rows)}")
    print(f"Inserted into SQLite: {inserted}")
    print(f"Skipped duplicates: {skipped}")
    print()

    for row in unique_rows:
        print(f"Page {row['page_number']} | {row['category_key']}")
        print(f"  Category: {row['category_name']}")
        print(f"  CPT range hint: {row['cpt_range_hint']}")
        print(f"  Context: {row['context'][:300]}...")
        print()


if __name__ == "__main__":
    main()