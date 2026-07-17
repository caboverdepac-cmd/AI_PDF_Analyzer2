import re
import sqlite3
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
ICD_INPUT_PATH = PROJECT_ROOT / "input" / "icd10" / "icd10_2026.txt"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"


def normalize_icd_code(raw_code):
    raw_code = raw_code.strip().upper()

    if "." in raw_code:
        return raw_code

    if len(raw_code) > 3:
        return raw_code[:3] + "." + raw_code[3:]

    return raw_code


def get_chapter_from_code(code):
    first = code[0].upper()

    if first in ["A", "B"]:
        return "Certain infectious and parasitic diseases"
    if first == "C":
        return "Neoplasms"
    if first == "D":
        return "Neoplasms / Blood and immune disorders"
    if first == "E":
        return "Endocrine, nutritional and metabolic diseases"
    if first == "F":
        return "Mental, behavioral and neurodevelopmental disorders"
    if first == "G":
        return "Diseases of the nervous system"
    if first == "H":
        return "Diseases of the eye, adnexa, ear and mastoid process"
    if first == "I":
        return "Diseases of the circulatory system"
    if first == "J":
        return "Diseases of the respiratory system"
    if first == "K":
        return "Diseases of the digestive system"
    if first == "L":
        return "Diseases of the skin and subcutaneous tissue"
    if first == "M":
        return "Diseases of the musculoskeletal system and connective tissue"
    if first == "N":
        return "Diseases of the genitourinary system"
    if first == "O":
        return "Pregnancy, childbirth and the puerperium"
    if first == "P":
        return "Certain conditions originating in the perinatal period"
    if first == "Q":
        return "Congenital malformations and chromosomal abnormalities"
    if first == "R":
        return "Symptoms, signs and abnormal clinical findings"
    if first in ["S", "T"]:
        return "Injury, poisoning and certain other consequences of external causes"
    if first in ["V", "W", "X", "Y"]:
        return "External causes of morbidity"
    if first == "Z":
        return "Factors influencing health status and contact with health services"
    if first == "U":
        return "Codes for special purposes"

    return "Unknown"


def create_tables(conn):
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS icd10_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            raw_code TEXT NOT NULL,
            code TEXT NOT NULL,
            description TEXT NOT NULL,
            chapter TEXT,
            source_file TEXT,
            source_year TEXT,
            imported_at TEXT
        )
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_icd10_codes_code
        ON icd10_codes(code)
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_icd10_codes_description
        ON icd10_codes(description)
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_icd10_codes_chapter
        ON icd10_codes(chapter)
    """)

    conn.commit()


def parse_icd_file(path):
    rows = []

    pattern = re.compile(r"^([A-Z][A-Z0-9]{2,6})\s+(.+)$")

    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line_number, line in enumerate(f, start=1):
            clean = line.strip()

            if not clean:
                continue

            match = pattern.match(clean)

            if not match:
                continue

            raw_code = match.group(1).strip().upper()
            description = match.group(2).strip()

            normalized_code = normalize_icd_code(raw_code)
            chapter = get_chapter_from_code(raw_code)

            rows.append({
                "line_number": line_number,
                "raw_code": raw_code,
                "code": normalized_code,
                "description": description,
                "chapter": chapter,
            })

    return rows


def import_rows(conn, rows):
    cur = conn.cursor()

    cur.execute("DELETE FROM icd10_codes")

    imported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for row in rows:
        cur.execute("""
            INSERT INTO icd10_codes (
                raw_code,
                code,
                description,
                chapter,
                source_file,
                source_year,
                imported_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            row["raw_code"],
            row["code"],
            row["description"],
            row["chapter"],
            ICD_INPUT_PATH.name,
            "2026",
            imported_at,
        ))

    conn.commit()


def write_report(rows):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"icd10_import_report_{timestamp}.txt"

    chapter_counts = {}

    for row in rows:
        chapter = row["chapter"]
        chapter_counts[chapter] = chapter_counts.get(chapter, 0) + 1

    with report_path.open("w", encoding="utf-8") as f:
        f.write("ICD-10-CM Import Report\n")
        f.write("=" * 80 + "\n\n")
        f.write(f"Source file: {ICD_INPUT_PATH}\n")
        f.write(f"Database:    {DB_PATH}\n")
        f.write(f"Imported:    {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write(f"Total ICD rows imported: {len(rows)}\n\n")

        f.write("Chapter Counts\n")
        f.write("-" * 80 + "\n")

        for chapter, count in sorted(chapter_counts.items()):
            f.write(f"{chapter}: {count}\n")

        f.write("\nFirst 25 Imported Rows\n")
        f.write("-" * 80 + "\n")

        for row in rows[:25]:
            f.write(f"{row['code']}  {row['description']}\n")

    return report_path


def verify_import(conn):
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM icd10_codes")
    total = cur.fetchone()[0]

    cur.execute("""
        SELECT code, description
        FROM icd10_codes
        ORDER BY id
        LIMIT 10
    """)
    sample_rows = cur.fetchall()

    return total, sample_rows


def main():
    print()
    print("ICD-10-CM Text Import")
    print("=" * 80)
    print(f"Input file: {ICD_INPUT_PATH}")
    print(f"Database:   {DB_PATH}")
    print()

    if not ICD_INPUT_PATH.exists():
        print("ERROR: ICD input file not found.")
        print()
        print("Expected location:")
        print(ICD_INPUT_PATH)
        print()
        print("Create this folder if needed:")
        print(ICD_INPUT_PATH.parent)
        print()
        print("Then place icd10_2026.txt inside it.")
        return

    if not DB_PATH.exists():
        print("ERROR: Database not found.")
        print(DB_PATH)
        return

    rows = parse_icd_file(ICD_INPUT_PATH)

    if not rows:
        print("ERROR: No ICD rows were parsed from the file.")
        return

    print(f"Parsed ICD rows: {len(rows)}")
    print()

    conn = sqlite3.connect(DB_PATH)

    try:
        create_tables(conn)
        import_rows(conn, rows)
        total, sample_rows = verify_import(conn)
    finally:
        conn.close()

    report_path = write_report(rows)

    print("Import complete.")
    print("=" * 80)
    print(f"Rows imported into icd10_codes: {total}")
    print()
    print("Sample rows:")
    print("-" * 80)

    for code, description in sample_rows:
        print(f"{code:<10} {description}")

    print()
    print(f"Report saved:")
    print(report_path)
    print()


if __name__ == "__main__":
    main()