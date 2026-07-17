import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"

INPUT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"
OUTPUT_DIR = PROJECT_ROOT / "output" / "enhanced_audits"

ICD_ENGINE_PATH = PROJECT_ROOT / "scripts" / "65_icd_recommendation_engine.py"


def normalize_text(text):
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_icd_code(code):
    code = code.strip().upper().replace(".", "")

    if len(code) > 3:
        return code[:3] + "." + code[3:]

    return code


def extract_all_icd_codes(note_text):
    matches = re.findall(
        r"\b([A-TV-Z][0-9][0-9A-Z](?:\.?[0-9A-Z]{1,4})?)\b",
        note_text.upper()
    )

    codes = []
    seen = set()

    for match in matches:
        code = normalize_icd_code(match)

        if code not in seen:
            seen.add(code)
            codes.append(code)

    return codes


def get_icd_record(conn, code):
    cur = conn.cursor()

    cur.execute("""
        SELECT code, description, chapter
        FROM icd10_codes
        WHERE code = ?
        LIMIT 1
    """, (code,))

    row = cur.fetchone()

    if row:
        return {
            "code": row[0],
            "description": row[1],
            "chapter": row[2],
        }

    return {
        "code": code,
        "description": "Code not found in ICD table",
        "chapter": None,
    }


def code_description_supported_by_note(note_text, description):
    note_norm = normalize_text(note_text)
    desc_norm = normalize_text(description)

    if not description or description == "Code not found in ICD table":
        return False, "No ICD description available for support check."

    words = [
        word for word in desc_norm.split()
        if len(word) >= 4
        and word not in {
            "other", "specified", "unspecified", "disorder", "disorders",
            "disease", "diseases", "with", "without", "left", "right",
            "bilateral", "tube", "primary", "secondary"
        }
    ]

    if not words:
        return False, "No useful support terms found in ICD description."

    matched_words = [word for word in words if word in note_norm]

    if len(matched_words) >= 2:
        return True, f"Supported by terms in note: {', '.join(matched_words)}"

    if len(matched_words) == 1 and matched_words[0] in note_norm:
        return True, f"Partially supported by term in note: {matched_words[0]}"

    return False, "No clear supporting terms found in note."


def run_icd_recommendation_engine():
    result = subprocess.run(
        [sys.executable, str(ICD_ENGINE_PATH)],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True
    )

    return result.stdout, result.stderr, result.returncode


def parse_recommended_icds_from_output(output_text):
    recommended = []
    in_final_section = False

    for line in output_text.splitlines():
        clean = line.strip()

        if clean.startswith("Final deduplicated ICD recommendations"):
            in_final_section = True
            continue

        if in_final_section:
            if not clean:
                continue

            if clean.startswith("-"):
                continue

            if clean.startswith("ICD recommendation complete"):
                break

            match = re.match(
                r"^([A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?)\s+(.+)$",
                clean
            )

            if match:
                code = normalize_icd_code(match.group(1))
                description = match.group(2).strip()
                recommended.append({
                    "code": code,
                    "description": description
                })

    return recommended


def classify_icds(note_text, documented_codes_with_desc, recommended_codes):
    documented_lookup = {
        item["code"]: item
        for item in documented_codes_with_desc
    }

    recommended_lookup = {
        item["code"]: item
        for item in recommended_codes
    }

    documented_set = set(documented_lookup.keys())
    recommended_set = set(recommended_lookup.keys())

    all_codes = sorted(documented_set | recommended_set)

    classified = []

    for code in all_codes:
        documented = code in documented_set
        recommended = code in recommended_set

        desc = None

        if documented:
            desc = documented_lookup[code]["description"]
        elif recommended:
            desc = recommended_lookup[code]["description"]

        if documented and recommended:
            category = "MATCHED"
            action = "No ICD issue identified."
            support_reason = "Code is both documented and recommended."
        elif recommended and not documented:
            category = "MISSING_RECOMMENDED"
            action = "Consider whether this ICD should be added if clinically supported."
            support_reason = "Recommended by ICD engine but not found in documented ICD list."
        else:
            supported, reason = code_description_supported_by_note(note_text, desc)

            if supported:
                category = "EXTRA_DOCUMENTED_REVIEW_SUPPORTED"
                action = "Documented ICD may be valid; review whether diagnosis extraction missed it."
                support_reason = reason
            else:
                category = "EXTRA_DOCUMENTED_REVIEW_UNSUPPORTED"
                action = "Review whether this ICD is supported by the note."
                support_reason = reason

        classified.append({
            "code": code,
            "description": desc,
            "documented": documented,
            "recommended": recommended,
            "category": category,
            "action": action,
            "support_reason": support_reason,
        })

    return classified


def determine_status(classified):
    hard_review = [
        item for item in classified
        if item["category"] in {
            "MISSING_RECOMMENDED",
            "EXTRA_DOCUMENTED_REVIEW_UNSUPPORTED"
        }
    ]

    soft_review = [
        item for item in classified
        if item["category"] == "EXTRA_DOCUMENTED_REVIEW_SUPPORTED"
    ]

    matched = [
        item for item in classified
        if item["category"] == "MATCHED"
    ]

    if hard_review:
        return "ICD_REVIEW_NEEDED"

    if soft_review:
        return "ICD_SOFT_REVIEW"

    if matched:
        return "ICD_PASS"

    return "NO_ICD_CODES_FOUND"


def write_report(
    note_path,
    documented_codes_with_desc,
    recommended_codes,
    classified,
    status,
    icd_engine_output
):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = OUTPUT_DIR / f"enhanced_coding_audit_{timestamp}.txt"

    with report_path.open("w", encoding="utf-8") as f:
        f.write("Enhanced Coding Audit Report\n")
        f.write("=" * 100 + "\n\n")
        f.write(f"Note file: {note_path}\n")
        f.write(f"Database:  {DB_PATH}\n")
        f.write(f"Created:   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        f.write("Final Audit Status\n")
        f.write("-" * 100 + "\n")
        f.write(f"{status}\n\n")

        f.write("Documented ICD Codes Found in Note\n")
        f.write("-" * 100 + "\n")

        if documented_codes_with_desc:
            for item in documented_codes_with_desc:
                f.write(f"{item['code']:<10} {item['description']}\n")
        else:
            f.write("No ICD codes found in note.\n")

        f.write("\nRecommended ICD Codes\n")
        f.write("-" * 100 + "\n")

        if recommended_codes:
            for item in recommended_codes:
                f.write(f"{item['code']:<10} {item['description']}\n")
        else:
            f.write("No recommended ICD codes generated.\n")

        f.write("\nICD Classification\n")
        f.write("-" * 100 + "\n\n")

        for item in classified:
            f.write(f"Code:         {item['code']}\n")
            f.write(f"Description:  {item['description']}\n")
            f.write(f"Documented:   {item['documented']}\n")
            f.write(f"Recommended:  {item['recommended']}\n")
            f.write(f"Category:     {item['category']}\n")
            f.write(f"Reason:       {item['support_reason']}\n")
            f.write(f"Action:       {item['action']}\n")
            f.write("\n" + "-" * 100 + "\n\n")

        f.write("\nRaw ICD Recommendation Engine Output\n")
        f.write("-" * 100 + "\n")
        f.write(icd_engine_output)

    return report_path


def main():
    print()
    print("Enhanced Coding Audit Engine")
    print("=" * 100)
    print(f"Input note: {INPUT_NOTE}")
    print(f"Database:   {DB_PATH}")
    print()

    if not DB_PATH.exists():
        print("ERROR: Database not found.")
        print(DB_PATH)
        return

    if not INPUT_NOTE.exists():
        print("ERROR: Input note not found.")
        print(INPUT_NOTE)
        return

    if not ICD_ENGINE_PATH.exists():
        print("ERROR: ICD recommendation engine not found.")
        print(ICD_ENGINE_PATH)
        return

    note_text = INPUT_NOTE.read_text(encoding="utf-8", errors="replace")
    documented_codes = extract_all_icd_codes(note_text)

    conn = sqlite3.connect(DB_PATH)

    try:
        documented_codes_with_desc = [
            get_icd_record(conn, code)
            for code in documented_codes
        ]
    finally:
        conn.close()

    print("Documented ICD codes found:")
    print("-" * 100)

    if documented_codes_with_desc:
        for item in documented_codes_with_desc:
            print(f"{item['code']:<10} {item['description']}")
    else:
        print("No ICD codes found.")

    print()
    print("Running ICD recommendation engine...")
    print("-" * 100)

    stdout, stderr, returncode = run_icd_recommendation_engine()

    if returncode != 0:
        print("ERROR: ICD recommendation engine failed.")
        print(stderr)
        return

    recommended_codes = parse_recommended_icds_from_output(stdout)

    print("Recommended ICD codes:")
    print("-" * 100)

    if recommended_codes:
        for item in recommended_codes:
            print(f"{item['code']:<10} {item['description']}")
    else:
        print("No recommended ICD codes parsed.")

    classified = classify_icds(
        note_text,
        documented_codes_with_desc,
        recommended_codes
    )

    status = determine_status(classified)

    print()
    print("ICD Classification")
    print("-" * 100)

    for item in classified:
        print(f"{item['code']:<10} {item['category']:<35} {item['description']}")

    print()
    print(f"Final status: {status}")

    report_path = write_report(
        INPUT_NOTE,
        documented_codes_with_desc,
        recommended_codes,
        classified,
        status,
        stdout
    )

    print()
    print("Enhanced audit complete.")
    print("=" * 100)
    print("Report saved:")
    print(report_path)
    print()


if __name__ == "__main__":
    main()