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
ICD10_PATTERN = re.compile(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", re.IGNORECASE)

SECTION_HINTS = [
    "Guidelines",
    "Overview",
    "Classification",
    "Definitions",
    "Instructions",
    "Medical Decision Making",
    "Time",
    "Unlisted Service",
    "Special Report",
]


def extract_pdf_and_page(filename):
    match = re.match(r"(.+)_page_(\d+)_clean\.txt$", filename)
    if not match:
        return None, None

    return match.group(1), int(match.group(2))


def clean_spaces(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_into_chunks(text, max_words=140, overlap_words=25):
    words = text.split()

    if not words:
        return []

    chunks = []
    start = 0

    while start < len(words):
        end = min(start + max_words, len(words))
        chunk = " ".join(words[start:end])

        chunks.append(chunk)

        if end == len(words):
            break

        start = max(0, end - overlap_words)

    return chunks


def infer_chunk_type(chunk):
    lower = chunk.lower()

    if "medical decision making" in lower or "mdm" in lower:
        return "medical_decision_making"

    if "time" in lower or "minutes" in lower:
        return "time_guideline"

    if "unlisted" in lower or "special report" in lower:
        return "unlisted_service"

    if "documentation" in lower or "document" in lower:
        return "documentation_guideline"

    if "consultation" in lower:
        return "consultation_guideline"

    if "hospital inpatient" in lower or "observation" in lower:
        return "hospital_observation_guideline"

    if "office" in lower or "outpatient" in lower:
        return "office_outpatient_guideline"

    return "general_guideline"


def infer_section_title(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    for line in lines[:8]:
        for hint in SECTION_HINTS:
            if hint.lower() in line.lower():
                return line[:150]

    if lines:
        return lines[0][:150]

    return ""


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
            text = clean_spaces(f.read())

        section_title = infer_section_title(text)
        chunks = split_into_chunks(text)

        for i, chunk in enumerate(chunks, start=1):
            cpt_codes = sorted(set(CPT_PATTERN.findall(chunk)))
            icd_codes = sorted(set(ICD10_PATTERN.findall(chunk)))

            rows.append({
                "pdf_base": pdf_base,
                "page_number": page_number,
                "chunk_id": f"{pdf_base}_p{page_number:04d}_c{i:03d}",
                "chunk_number_on_page": i,
                "section_title": section_title,
                "chunk_type": infer_chunk_type(chunk),
                "word_count": len(chunk.split()),
                "cpt_codes": ", ".join(cpt_codes),
                "icd_codes": ", ".join(icd_codes),
                "chunk_text": chunk,
                "source_file": path,
            })

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_path = os.path.join(
        PARSED_RULES_DIR,
        f"guideline_chunks_{timestamp}.csv"
    )

    report_path = os.path.join(
        REPORT_DIR,
        f"guideline_chunks_report_{timestamp}.csv"
    )

    fieldnames = [
        "pdf_base",
        "page_number",
        "chunk_id",
        "chunk_number_on_page",
        "section_title",
        "chunk_type",
        "word_count",
        "cpt_codes",
        "icd_codes",
        "chunk_text",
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

    print(f"Saved guideline chunks: {output_path}")
    print(f"Saved report:           {report_path}")
    print()
    print(f"Total chunks created: {len(rows)}")

    print()
    print("Chunk type summary:")
    summary = {}
    for row in rows:
        summary[row["chunk_type"]] = summary.get(row["chunk_type"], 0) + 1

    for key, value in sorted(summary.items()):
        print(f"  {key}: {value}")

    print()
    print("Sample chunks:")
    for row in rows[:10]:
        print(f"{row['chunk_id']} | Page {row['page_number']} | {row['chunk_type']}")
        print(f"  {row['chunk_text'][:250]}")
        print()


if __name__ == "__main__":
    main()