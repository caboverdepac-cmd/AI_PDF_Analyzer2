from pathlib import Path
import os
import glob
import re
import csv
from datetime import datetime


PROJECT_DIR = str(Path(__file__).resolve().parent.parent)
OCR_TEXT_DIR = os.path.join(PROJECT_DIR, "output", "extracted_text", "ocr")
CLEAN_TEXT_DIR = os.path.join(PROJECT_DIR, "output", "extracted_text", "clean_pages")
REPORT_DIR = os.path.join(PROJECT_DIR, "output", "reports")

os.makedirs(CLEAN_TEXT_DIR, exist_ok=True)
os.makedirs(REPORT_DIR, exist_ok=True)

CPT_PATTERN = re.compile(r"\b\d{5}\b")
ICD10_PATTERN = re.compile(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", re.IGNORECASE)


def clean_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()
    return text


def extract_pdf_and_page(filename):
    match = re.match(r"(.+)_page_(\d+)_ocr\.txt$", filename)
    if not match:
        return None, None

    pdf_base = match.group(1)
    page_number = int(match.group(2))
    return pdf_base, page_number


def main():
    files = sorted(glob.glob(os.path.join(OCR_TEXT_DIR, "*_ocr.txt")))

    if not files:
        print(f"No OCR files found in {OCR_TEXT_DIR}")
        return

    rows = []

    for path in files:
        filename = os.path.basename(path)
        pdf_base, page_number = extract_pdf_and_page(filename)

        if pdf_base is None:
            print(f"Skipping unrecognized file name: {filename}")
            continue

        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            raw_text = f.read()

        cleaned = clean_text(raw_text)

        clean_filename = f"{pdf_base}_page_{page_number:04d}_clean.txt"
        clean_path = os.path.join(CLEAN_TEXT_DIR, clean_filename)

        with open(clean_path, "w", encoding="utf-8") as f:
            f.write(cleaned)

        cpt_codes = sorted(set(CPT_PATTERN.findall(cleaned)))
        icd_codes = sorted(set(ICD10_PATTERN.findall(cleaned)))

        rows.append({
            "pdf_base": pdf_base,
            "page_number": page_number,
            "clean_text_file": clean_path,
            "text_length": len(cleaned),
            "word_count": len(cleaned.split()),
            "cpt_count": len(cpt_codes),
            "icd_count": len(icd_codes),
            "sample_cpt_codes": ", ".join(cpt_codes[:20]),
            "sample_icd_codes": ", ".join(icd_codes[:20]),
            "preview": cleaned[:500].replace("\n", " "),
        })

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    index_path = os.path.join(REPORT_DIR, f"clean_text_index_{timestamp}.csv")

    with open(index_path, "w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "pdf_base",
            "page_number",
            "clean_text_file",
            "text_length",
            "word_count",
            "cpt_count",
            "icd_count",
            "sample_cpt_codes",
            "sample_icd_codes",
            "preview",
        ]

        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Saved clean text index: {index_path}")
    print()
    print("Clean pages created:")
    for row in rows:
        print(f"  Page {row['page_number']}: {row['clean_text_file']}")


if __name__ == "__main__":
    main()