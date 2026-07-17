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

DOCUMENTATION_TERMS = [
    "documentation",
    "document",
    "documented",
    "records",
    "medical records",
    "support care",
    "standards of care",
    "requirements",
    "requirement",
    "must be obtained",
    "reviewed",
    "analyzed",
]


def extract_pdf_and_page(filename):
    match = re.match(r"(.+)_page_(\d+)_clean\.txt$", filename)
    if not match:
        return None, None

    return match.group(1), int(match.group(2))


def split_sentences(text):
    text = text.replace("\n", " ")
    text = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def is_documentation_sentence(sentence):
    lower = sentence.lower()
    return any(term in lower for term in DOCUMENTATION_TERMS)


def classify_documentation_rule(sentence):
    lower = sentence.lower()

    if "do not establish documentation requirements" in lower:
        return "not_documentation_requirement"

    if "standards of care" in lower:
        return "standard_of_care_statement"

    if "support care" in lower:
        return "purpose_of_documentation"

    if "medical records" in lower:
        return "medical_record_review"

    if "must be obtained" in lower or "ordered" in lower or "reviewed" in lower or "analyzed" in lower:
        return "data_documentation"

    if "special report" in lower:
        return "special_report_documentation"

    return "general_documentation_guideline"


def get_nearby_context(sentences, index, window=1):
    start = max(0, index - window)
    end = min(len(sentences), index + window + 1)
    return " ".join(sentences[start:end])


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

        sentences = split_sentences(text)

        for i, sentence in enumerate(sentences):
            if not is_documentation_sentence(sentence):
                continue

            context = get_nearby_context(sentences, i, window=1)
            cpt_codes = sorted(set(CPT_PATTERN.findall(context)))

            rows.append({
                "pdf_base": pdf_base,
                "page_number": page_number,
                "rule_type": classify_documentation_rule(sentence),
                "rule_text": sentence,
                "context": context,
                "cpt_codes": ", ".join(cpt_codes),
                "source_file": path,
            })

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(PARSED_RULES_DIR, f"documentation_rules_{timestamp}.csv")
    report_path = os.path.join(REPORT_DIR, f"documentation_rules_report_{timestamp}.csv")

    fieldnames = [
        "pdf_base",
        "page_number",
        "rule_type",
        "rule_text",
        "context",
        "cpt_codes",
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

    print(f"Saved documentation rules: {output_path}")
    print(f"Saved report:              {report_path}")
    print()
    print(f"Total documentation rules found: {len(rows)}")

    for row in rows[:25]:
        print()
        print(f"Page {row['page_number']} | {row['rule_type']}")
        print(f"  {row['rule_text']}")


if __name__ == "__main__":
    main()