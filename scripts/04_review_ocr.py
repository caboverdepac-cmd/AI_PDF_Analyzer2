from pathlib import Path
import os
import glob
import re
import pandas as pd


PROJECT_DIR = str(Path(__file__).resolve().parent.parent)
OCR_TEXT_DIR = os.path.join(PROJECT_DIR, "output", "extracted_text", "ocr")
REPORT_DIR = os.path.join(PROJECT_DIR, "output", "reports")

CPT_PATTERN = re.compile(r"\b\d{5}\b")
ICD10_PATTERN = re.compile(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", re.IGNORECASE)

KEY_TERMS = [
    "evaluation",
    "management",
    "services",
    "guidelines",
    "patient",
    "physician",
    "medical",
    "decision making",
    "documentation",
    "time",
    "code",
    "codes",
]


def score_text_quality(text):
    if not text:
        return "empty"

    lower = text.lower()
    word_count = len(text.split())
    key_hits = sum(1 for term in KEY_TERMS if term in lower)

    if word_count < 25:
        return "poor"

    if key_hits >= 3 and word_count >= 100:
        return "good"

    if key_hits >= 1 and word_count >= 50:
        return "fair"

    return "poor"


def main():
    files = sorted(glob.glob(os.path.join(OCR_TEXT_DIR, "*_ocr.txt")))

    if not files:
        print(f"No OCR text files found in {OCR_TEXT_DIR}")
        return

    rows = []

    for path in files:
        filename = os.path.basename(path)

        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()

        cpt_codes = sorted(set(CPT_PATTERN.findall(text)))
        icd_codes = sorted(set(ICD10_PATTERN.findall(text)))

        rows.append({
            "file": filename,
            "text_length": len(text),
            "word_count": len(text.split()),
            "quality": score_text_quality(text),
            "cpt_count": len(cpt_codes),
            "icd_count": len(icd_codes),
            "sample_cpt_codes": ", ".join(cpt_codes[:10]),
            "sample_icd_codes": ", ".join(icd_codes[:10]),
            "preview": text[:300].replace("\n", " "),
        })

    df = pd.DataFrame(rows)

    output_path = os.path.join(REPORT_DIR, "ocr_quality_report.csv")
    df.to_csv(output_path, index=False, encoding="utf-8")

    print(f"Saved OCR quality report: {output_path}")
    print()
    print(df[["file", "word_count", "quality", "cpt_count", "icd_count", "preview"]].to_string(index=False))


if __name__ == "__main__":
    main()