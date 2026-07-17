from pathlib import Path
import os
import re
import csv
import json
from datetime import datetime

import fitz
import pdfplumber


PROJECT_DIR = str(Path(__file__).resolve().parent.parent)
PDF_DIR = os.path.join(PROJECT_DIR, "pdfs")
OUTPUT_DIR = os.path.join(PROJECT_DIR, "output")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")

os.makedirs(REPORT_DIR, exist_ok=True)

CPT_PATTERN = re.compile(r"\b\d{5}\b")
ICD10_PATTERN = re.compile(
    r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b",
    re.IGNORECASE,
)

GUIDELINE_TERMS = [
    "documentation",
    "document",
    "requires",
    "requirement",
    "must",
    "should",
    "do not report",
    "separately report",
    "add-on code",
    "time",
    "minutes",
    "medical decision making",
    "mdm",
    "prolonged service",
    "total time",
]

COMMON_MEDICAL_CODING_WORDS = [
    "the",
    "and",
    "of",
    "to",
    "in",
    "for",
    "with",
    "evaluation",
    "management",
    "service",
    "services",
    "code",
    "codes",
    "patient",
    "physician",
    "medical",
    "documentation",
    "history",
    "examination",
]


def clean_text(text):
    if not text:
        return ""
    return text.replace("\x00", "").strip()


def looks_garbled(text):
    """
    Detects PDFs that technically have extractable text but the text layer is
    unusable because of bad font encoding.

    Example garbled text:
    (YDOXDWLRQDQG0DQDJHPHQW

    which should have been:
    Evaluation and Management
    """

    if not text:
        return True

    stripped = text.strip()

    if len(stripped) < 75:
        return False

    lower_text = stripped.lower()
    words = stripped.split()

    common_hits = sum(
        1 for word in COMMON_MEDICAL_CODING_WORDS
        if word in lower_text
    )

    long_words = re.findall(r"\b[a-zA-Z0-9]{18,}\b", stripped)
    long_word_ratio = len(long_words) / max(len(words), 1)

    normal_space_ratio = stripped.count(" ") / max(len(stripped), 1)

    alpha_chars = sum(1 for ch in stripped if ch.isalpha())
    total_chars = max(len(stripped), 1)
    alpha_ratio = alpha_chars / total_chars

    # Very few common English/coding terms despite a long text body
    if common_hits == 0 and len(stripped) > 200:
        return True

    # Many extremely long unbroken strings usually indicate bad extraction
    if long_word_ratio > 0.20:
        return True

    # Very low spaces but lots of letters means words may be smashed together
    if normal_space_ratio < 0.03 and alpha_ratio > 0.60 and len(stripped) > 200:
        return True

    return False


def classify_page(
    text,
    text_length,
    word_count,
    cpt_count,
    icd_count,
    table_count,
    table_rows,
    guideline_hits,
):
    if text_length < 75:
        return "ocr_needed"

    if looks_garbled(text):
        return "ocr_needed"

    table_score = 0
    narrative_score = 0

    if table_count > 0:
        table_score += 3

    if table_rows >= 3:
        table_score += 3

    if cpt_count >= 3 or icd_count >= 3:
        table_score += 2

    if word_count >= 100:
        narrative_score += 2

    if guideline_hits >= 3:
        narrative_score += 3

    if word_count >= 250:
        narrative_score += 2

    if table_score >= 4 and narrative_score >= 4:
        return "mixed"

    if table_score >= 4:
        return "table"

    if narrative_score >= 3:
        return "narrative"

    return "unknown"


def analyze_pdf(pdf_path, pdf_file):
    print(f"Analyzing {pdf_file}...")

    doc = fitz.open(pdf_path)

    table_data = {}

    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            page_number = i + 1

            try:
                tables = page.extract_tables()
            except Exception:
                tables = []

            table_count = len(tables) if tables else 0
            row_count = 0

            if tables:
                for table in tables:
                    if table:
                        row_count += len(table)

            table_data[page_number] = {
                "table_count": table_count,
                "table_rows": row_count,
            }

    rows = []

    for page_index in range(len(doc)):
        page_number = page_index + 1
        page = doc[page_index]

        text = clean_text(page.get_text("text"))
        words = text.split()

        cpt_matches = CPT_PATTERN.findall(text)
        icd_matches = ICD10_PATTERN.findall(text)

        lower_text = text.lower()
        guideline_hits = sum(
            1 for term in GUIDELINE_TERMS
            if term in lower_text
        )

        tdata = table_data.get(
            page_number,
            {"table_count": 0, "table_rows": 0},
        )

        is_garbled = looks_garbled(text)

        classification = classify_page(
            text=text,
            text_length=len(text),
            word_count=len(words),
            cpt_count=len(cpt_matches),
            icd_count=len(icd_matches),
            table_count=tdata["table_count"],
            table_rows=tdata["table_rows"],
            guideline_hits=guideline_hits,
        )

        rows.append({
            "pdf_file": pdf_file,
            "page_number": page_number,
            "classification": classification,
            "is_garbled": is_garbled,
            "text_length": len(text),
            "word_count": len(words),
            "table_count": tdata["table_count"],
            "table_rows": tdata["table_rows"],
            "cpt_count": len(cpt_matches),
            "icd_count": len(icd_matches),
            "guideline_hits": guideline_hits,
            "sample_cpt_codes": ", ".join(sorted(set(cpt_matches))[:10]),
            "sample_icd_codes": ", ".join(sorted(set(icd_matches))[:10]),
            "text_preview": text[:300].replace("\n", " "),
        })

    doc.close()
    return rows


def main():
    pdf_files = [
        f for f in os.listdir(PDF_DIR)
        if f.lower().endswith(".pdf")
    ]

    if not pdf_files:
        print(f"No PDFs found in {PDF_DIR}")
        return

    for pdf_file in pdf_files:
        pdf_path = os.path.join(PDF_DIR, pdf_file)
        rows = analyze_pdf(pdf_path, pdf_file)

        base_name = os.path.splitext(pdf_file)[0]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        csv_path = os.path.join(
            REPORT_DIR,
            f"{base_name}_page_inventory_{timestamp}.csv",
        )

        json_path = os.path.join(
            REPORT_DIR,
            f"{base_name}_page_inventory_{timestamp}.json",
        )

        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2, ensure_ascii=False)

        print(f"Saved CSV:  {csv_path}")
        print(f"Saved JSON: {json_path}")

        summary = {}
        for row in rows:
            summary[row["classification"]] = (
                summary.get(row["classification"], 0) + 1
            )

        print("Summary:")
        for key, value in sorted(summary.items()):
            print(f"  {key}: {value}")


if __name__ == "__main__":
    main()