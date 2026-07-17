import re
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEAN_TEXT_DIR = PROJECT_ROOT / "output" / "extracted_text"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


BATCH_TARGETS = [25, 100, 250, 500, 1000, 3025]


def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def extract_page_number(path):
    match = re.search(r"page[_\-\s]*(\d+)", path.name, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def find_clean_text_files():
    return sorted(CLEAN_TEXT_DIR.rglob("*.txt"))


def main():
    files = find_clean_text_files()

    page_numbers = []
    total_chars = 0
    empty_files = []

    for file in files:
        text = file.read_text(encoding="utf-8", errors="ignore")
        total_chars += len(text)

        if len(text.strip()) == 0:
            empty_files.append(file)

        page_number = extract_page_number(file)
        if page_number is not None:
            page_numbers.append(page_number)

    lines = []
    lines.append("SCALE READINESS CHECK")
    lines.append("=" * 60)
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Project root: {PROJECT_ROOT}")
    lines.append("")
    lines.append(f"Clean text files found: {len(files)}")
    lines.append(f"Total characters across clean text: {total_chars}")
    lines.append(f"Empty clean text files: {len(empty_files)}")
    lines.append("")

    if page_numbers:
        lines.append(f"Lowest detected page number: {min(page_numbers)}")
        lines.append(f"Highest detected page number: {max(page_numbers)}")
    else:
        lines.append("No page numbers detected from filenames.")

    lines.append("")
    lines.append("BATCH READINESS")
    lines.append("-" * 60)

    for target in BATCH_TARGETS:
        if len(files) >= target:
            lines.append(f"READY: {target}-page batch")
        else:
            lines.append(f"NOT READY: {target}-page batch; only {len(files)} clean text files available")

    lines.append("")

    if empty_files:
        lines.append("EMPTY FILES")
        lines.append("-" * 60)
        for file in empty_files[:20]:
            lines.append(str(file))
        lines.append("")

    report_text = "\n".join(lines)
    report_path = REPORTS_DIR / f"scale_readiness_check_{timestamp()}.txt"
    report_path.write_text(report_text, encoding="utf-8")

    print(report_text)
    print()
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()