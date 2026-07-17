import csv
from pathlib import Path
from datetime import datetime

import fitz
import pytesseract
from PIL import Image


PROJECT_DIR = Path(__file__).resolve().parent.parent
PDF_PATH = PROJECT_DIR / "pdfs" / "em2.pdf"

TESSERACT_EXE = PROJECT_DIR / "tools" / "tesseract" / "tesseract.exe"

OCR_TEXT_DIR = PROJECT_DIR / "output" / "extracted_text" / "ocr_pages"
CLEAN_TEXT_DIR = PROJECT_DIR / "output" / "extracted_text" / "clean_pages"
REPORT_DIR = PROJECT_DIR / "output" / "reports"

OCR_TEXT_DIR.mkdir(parents=True, exist_ok=True)
CLEAN_TEXT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def clean_text(text):
    if not text:
        return ""

    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    lines = []

    for line in text.split("\n"):
        line = line.strip()
        if line:
            lines.append(line)

    return "\n".join(lines).strip()


def verify_tesseract():
    if not TESSERACT_EXE.exists():
        raise FileNotFoundError(
            f"Tesseract was not found here:\n{TESSERACT_EXE}\n\n"
            "Expected project-local OCR path:\n"
            str(Path(__file__).resolve().parent.parent / "tools" / "tesseract" / "tesseract.exe")
        )

    pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_EXE)


def ocr_page(pdf_document, page_index, zoom=3.0):
    page = pdf_document[page_index]

    matrix = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=matrix, alpha=False)

    image = Image.frombytes(
        "RGB",
        [pix.width, pix.height],
        pix.samples
    )

    text = pytesseract.image_to_string(
        image,
        lang="eng",
        config="--oem 3 --psm 6"
    )

    return clean_text(text)


def main():
    print("\nForce OCR for em2.pdf")
    print("=" * 100)

    if not PDF_PATH.exists():
        raise FileNotFoundError(f"Missing PDF: {PDF_PATH}")

    verify_tesseract()

    print(f"PDF:        {PDF_PATH}")
    print(f"Tesseract:  {TESSERACT_EXE}")
    print(f"OCR dir:    {OCR_TEXT_DIR}")
    print(f"Clean dir:  {CLEAN_TEXT_DIR}")
    print("=" * 100)

    report_rows = []

    with fitz.open(PDF_PATH) as doc:
        page_count = len(doc)
        print(f"Pages: {page_count}")
        print("=" * 100)

        for page_index in range(page_count):
            page_number = page_index + 1

            print(f"OCR page {page_number} of {page_count}...")

            try:
                text = ocr_page(doc, page_index)
                status = "ocr_success"
            except Exception as e:
                text = ""
                status = f"ocr_failed: {e}"

            ocr_file = OCR_TEXT_DIR / f"em2_page_{page_number:04d}_ocr.txt"
            clean_file = CLEAN_TEXT_DIR / f"em2_page_{page_number:04d}_clean.txt"

            ocr_file.write_text(text, encoding="utf-8", errors="ignore")
            clean_file.write_text(text, encoding="utf-8", errors="ignore")

            report_rows.append({
                "page_number": page_number,
                "characters": len(text),
                "words": len(text.split()),
                "status": status,
                "ocr_file": str(ocr_file),
                "clean_file": str(clean_file)
            })

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"em2_force_ocr_report_{timestamp}.csv"

    with report_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "page_number",
                "characters",
                "words",
                "status",
                "ocr_file",
                "clean_file",
            ]
        )
        writer.writeheader()
        writer.writerows(report_rows)

    print("\nOCR complete.")
    print(f"Saved report: {report_path}")

    print("\nNext commands:")
    print(r"  Get-Content C:\AI_PDF_Analyzer\output\extracted_text\clean_pages\em2_page_0001_clean.txt -TotalCount 40")
    print(r"  Select-String -Path C:\AI_PDF_Analyzer\output\extracted_text\clean_pages\em2_page_*_clean.txt -Pattern ""prescription drug management"",""moderate"",""risk of morbidity"",""risk of mortality"",""independent historian""")
    print(r"  python scripts\48_search_em2_text.py")


if __name__ == "__main__":
    main()