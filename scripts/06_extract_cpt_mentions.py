from pathlib import Path
import os
import glob
import re
import csv
from datetime import datetime


PROJECT_DIR = str(Path(__file__).resolve().parent.parent)
CLEAN_TEXT_DIR = os.path.join(PROJECT_DIR, "output", "extracted_text", "clean_pages")
PARSED_RULES_DIR = os.path.join(PROJECT_DIR, "output", "parsed_rules")
REPORT_DIR = os.path.join(PROJECT_DIR, "output", "reports")

os.makedirs(PARSED_RULES_DIR, exist_ok=True)
os.makedirs(REPORT_DIR, exist_ok=True)

CPT_PATTERN = re.compile(r"\b\d{5}\b")


def extract_pdf_and_page(filename):
    match = re.match(r"(.+)_page_(\d+)_clean\.txt$", filename)
    if not match:
        return None, None

    pdf_base = match.group(1)
    page_number = int(match.group(2))
    return pdf_base, page_number


def get_context(text, start, end, window=250):
    left = max(0, start - window)
    right = min(len(text), end + window)

    context = text[left:right]
    context = context.replace("\n", " ")
    context = re.sub(r"\s+", " ", context).strip()

    return context


def classify_context(context):
    lower = context.lower()

    if "do not report" in lower:
        return "do_not_report"

    if "unlisted" in lower:
        return "unlisted_service"

    if "prolonged" in lower:
        return "prolonged_service"

    if "time" in lower or "minutes" in lower:
        return "time_related"

    if "medical decision making" in lower or "mdm" in lower:
        return "mdm_related"

    if "split or shared" in lower:
        return "split_shared_visit"

    if "consultation" in lower:
        return "consultation_related"

    if "emergency department" in lower:
        return "emergency_department"

    if "hospital inpatient" in lower or "observation" in lower:
        return "hospital_observation"

    if "office" in lower or "outpatient" in lower:
        return "office_outpatient"

    return "general_cpt_mention"


def main():
    files = sorted(glob.glob(os.path.join(CLEAN_TEXT_DIR, "*_clean.txt")))

    if not files:
        print(f"No clean text files found in {CLEAN_TEXT_DIR}")
        return

    rows = []

    for path in files:
        filename = os.path.basename(path)
        pdf_base, page_number = extract_pdf_and_page(filename)

        if pdf_base is None:
            print(f"Skipping unrecognized file name: {filename}")
            continue

        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()

        for match in CPT_PATTERN.finditer(text):
            code = match.group(0)
            context = get_context(text, match.start(), match.end())
            context_type = classify_context(context)

            rows.append({
                "pdf_base": pdf_base,
                "page_number": page_number,
                "cpt_code": code,
                "context_type": context_type,
                "context": context,
                "source_file": path,
            })

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_path = os.path.join(
        PARSED_RULES_DIR,
        f"cpt_mentions_{timestamp}.csv"
    )

    report_path = os.path.join(
        REPORT_DIR,
        f"cpt_mentions_report_{timestamp}.csv"
    )

    fieldnames = [
        "pdf_base",
        "page_number",
        "cpt_code",
        "context_type",
        "context",
        "source_file",
    ]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    with open(report_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Saved CPT mentions: {output_path}")
    print(f"Saved report:       {report_path}")
    print()
    print(f"Total CPT mentions found: {len(rows)}")

    if rows:
        print()
        print("Sample results:")
        for row in rows[:20]:
            print(
                f"Page {row['page_number']} | "
                f"CPT {row['cpt_code']} | "
                f"{row['context_type']}"
            )
            print(f"  {row['context'][:250]}")
            print()


if __name__ == "__main__":
    main()