import subprocess
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent

PDF_DIR = PROJECT_ROOT / "pdfs"
OUTPUT_DIR = PROJECT_ROOT / "output" / "extracted_text" / "clean_pages"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"

TESSERACT_EXE = PROJECT_ROOT / "tools" / "tesseract" / "tesseract.exe"
POPPLER_BIN = PROJECT_ROOT / "tools" / "poppler" / "Library" / "bin"

TARGET_PDFS = [
    "endoscopies.pdf",
    "ear.pdf",
    "em3.pdf",
]


def run_command(command):
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
    )

    return completed.returncode, completed.stdout, completed.stderr


def check_requirements():
    problems = []

    if not TESSERACT_EXE.exists():
        problems.append(f"Tesseract not found: {TESSERACT_EXE}")

    pdftoppm = POPPLER_BIN / "pdftoppm.exe"
    if not pdftoppm.exists():
        problems.append(f"Poppler pdftoppm not found: {pdftoppm}")

    return problems


def ocr_pdf(pdf_path):
    pdf_base = pdf_path.stem
    temp_image_prefix = OUTPUT_DIR / f"{pdf_base}_ocr_page"

    report_lines = []
    report_lines.append(f"PDF: {pdf_path}")
    report_lines.append("")

    pdftoppm = POPPLER_BIN / "pdftoppm.exe"

    convert_command = [
        str(pdftoppm),
        "-r",
        "300",
        "-png",
        str(pdf_path),
        str(temp_image_prefix),
    ]

    report_lines.append("Running PDF to image conversion...")
    return_code, stdout, stderr = run_command(convert_command)

    if return_code != 0:
        report_lines.append("PDF image conversion failed.")
        report_lines.append(stderr)
        return 0, report_lines

    image_files = sorted(OUTPUT_DIR.glob(f"{pdf_base}_ocr_page-*.png"))

    report_lines.append(f"Images created: {len(image_files)}")
    report_lines.append("")

    pages_written = 0

    for index, image_path in enumerate(image_files, start=1):
        output_text_base = OUTPUT_DIR / f"{pdf_base}_page_{index:04d}_clean"

        ocr_command = [
            str(TESSERACT_EXE),
            str(image_path),
            str(output_text_base),
            "--psm",
            "6",
        ]

        return_code, stdout, stderr = run_command(ocr_command)

        text_path = output_text_base.with_suffix(".txt")

        if return_code == 0 and text_path.exists():
            text = text_path.read_text(encoding="utf-8", errors="ignore")
            text = text.replace("\u00a0", " ")
            text_path.write_text(text, encoding="utf-8")

            pages_written += 1
            report_lines.append(f"Page {index}: OCR saved -> {text_path}")
        else:
            report_lines.append(f"Page {index}: OCR failed")
            if stderr:
                report_lines.append(stderr)

    for image_path in image_files:
        try:
            image_path.unlink()
        except Exception:
            pass

    report_lines.append("")
    report_lines.append(f"Pages OCR'd: {pages_written}")

    return pages_written, report_lines


def main():
    print()
    print("Force OCR Selected PDFs")
    print("=" * 100)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    problems = check_requirements()

    if problems:
        print()
        print("Requirement problems found:")
        for problem in problems:
            print(f"- {problem}")
        return

    all_report_lines = []
    total_pages = 0

    for pdf_name in TARGET_PDFS:
        pdf_path = PDF_DIR / pdf_name

        print()
        print("=" * 100)
        print(f"Processing: {pdf_path}")
        print("=" * 100)

        if not pdf_path.exists():
            print(f"PDF not found: {pdf_path}")
            all_report_lines.append(f"PDF not found: {pdf_path}")
            continue

        pages_written, report_lines = ocr_pdf(pdf_path)
        total_pages += pages_written

        for line in report_lines:
            print(line)

        all_report_lines.extend(report_lines)
        all_report_lines.append("")
        all_report_lines.append("=" * 100)
        all_report_lines.append("")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"force_ocr_selected_pdfs_report_{timestamp}.txt"

    all_report_lines.append("")
    all_report_lines.append(f"Total pages OCR'd: {total_pages}")

    report_path.write_text("\n".join(all_report_lines), encoding="utf-8")

    print()
    print("=" * 100)
    print("Force OCR complete.")
    print(f"Total pages OCR'd: {total_pages}")
    print(f"Report saved: {report_path}")
    print("=" * 100)


if __name__ == "__main__":
    main()