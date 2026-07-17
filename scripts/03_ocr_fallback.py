from pathlib import Path
import os
import glob
import csv
from datetime import datetime

import fitz
import pandas as pd
import pytesseract
from PIL import Image


PROJECT_DIR = str(Path(__file__).resolve().parent.parent)
PDF_DIR = os.path.join(PROJECT_DIR, "pdfs")
REPORT_DIR = os.path.join(PROJECT_DIR, "output", "reports")
OCR_TEXT_DIR = os.path.join(PROJECT_DIR, "output", "extracted_text", "ocr")
OCR_IMAGE_DIR = os.path.join(PROJECT_DIR, "output", "extracted_text", "ocr_images")

os.makedirs(OCR_TEXT_DIR, exist_ok=True)
os.makedirs(OCR_IMAGE_DIR, exist_ok=True)

TESSERACT_EXE = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

if os.path.exists(TESSERACT_EXE):
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_EXE


def find_latest_inventory():
    files = glob.glob(os.path.join(REPORT_DIR, "*_page_inventory_*.csv"))

    if not files:
        raise FileNotFoundError("No page inventory CSV found in output\\reports.")

    return max(files, key=os.path.getmtime)


def render_page_to_image(pdf_path, page_number, image_path, zoom=3):
    doc = fitz.open(pdf_path)
    page = doc[page_number - 1]

    matrix = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=matrix, alpha=False)

    pix.save(image_path)
    doc.close()


def ocr_image(image_path):
    image = Image.open(image_path)

    text = pytesseract.image_to_string(
        image,
        config="--psm 6"
    )

    return text.strip()


def main():
    inventory_path = find_latest_inventory()
    print(f"Using inventory: {inventory_path}")

    df = pd.read_csv(inventory_path)

    ocr_pages = df[df["classification"] == "ocr_needed"].copy()

    if ocr_pages.empty:
        print("No OCR-needed pages found.")
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_rows = []

    for _, row in ocr_pages.iterrows():
        pdf_file = row["pdf_file"]
        page_number = int(row["page_number"])

        pdf_path = os.path.join(PDF_DIR, pdf_file)
        base_name = os.path.splitext(pdf_file)[0]

        print(f"OCR page {page_number} from {pdf_file}...")

        image_name = f"{base_name}_page_{page_number:04d}.png"
        image_path = os.path.join(OCR_IMAGE_DIR, image_name)

        text_name = f"{base_name}_page_{page_number:04d}_ocr.txt"
        text_path = os.path.join(OCR_TEXT_DIR, text_name)

        try:
            render_page_to_image(
                pdf_path=pdf_path,
                page_number=page_number,
                image_path=image_path,
                zoom=3,
            )

            ocr_text = ocr_image(image_path)

            with open(text_path, "w", encoding="utf-8") as f:
                f.write(ocr_text)

            report_rows.append({
                "pdf_file": pdf_file,
                "page_number": page_number,
                "ocr_text_length": len(ocr_text),
                "ocr_word_count": len(ocr_text.split()),
                "ocr_text_file": text_path,
                "ocr_image_file": image_path,
                "ocr_preview": ocr_text[:300].replace("\n", " "),
                "status": "success",
                "error": "",
            })

        except Exception as e:
            report_rows.append({
                "pdf_file": pdf_file,
                "page_number": page_number,
                "ocr_text_length": 0,
                "ocr_word_count": 0,
                "ocr_text_file": text_path,
                "ocr_image_file": image_path,
                "ocr_preview": "",
                "status": "failed",
                "error": str(e),
            })

    report_path = os.path.join(
        REPORT_DIR,
        f"ocr_report_{timestamp}.csv"
    )

    with open(report_path, "w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "pdf_file",
            "page_number",
            "ocr_text_length",
            "ocr_word_count",
            "ocr_text_file",
            "ocr_image_file",
            "ocr_preview",
            "status",
            "error",
        ]

        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(report_rows)

    print()
    print(f"OCR report saved: {report_path}")
    print("Done.")


if __name__ == "__main__":
    main()