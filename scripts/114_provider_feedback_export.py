import re
import sys
from pathlib import Path
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews"
OUTPUT_DIR = PROJECT_ROOT / "output" / "provider_feedback"


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def find_latest_sentence_engine_report():
    candidates = list(INPUT_DIR.glob("executive_provider_review_sentence_engine_*.txt"))
    if not candidates:
        raise FileNotFoundError("No sentence-engine executive provider review found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def extract_header_value(text: str, label: str):
    pattern = rf"^{re.escape(label)}:\s*(.+)$"
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def extract_section(block: str, heading: str):
    pattern = rf"{re.escape(heading)}\n(?P<body>.*?)(?=\n[A-Z][A-Z /-]+\n|\nEVIDENCE SOURCES\n|\Z)"
    match = re.search(pattern, block, flags=re.DOTALL)
    return match.group("body").strip() if match else ""


def get_em_code(coding_text: str):
    match = re.search(r"E/M:\s*(\d{5})", coding_text or "")
    return match.group(1) if match else ""


def parse_items(report_text: str):
    parts = re.split(r"\nReview Item\s+\d+\n", report_text)
    items = []

    for part in parts[1:]:
        patient_match = re.search(r"^Patient:\s*(.+)$", part, flags=re.MULTILINE)
        if not patient_match:
            continue

        current_coding = extract_section(part, "CURRENT CODING")
        recommended_coding = extract_section(part, "RECOMMENDED CODING")

        item = {
            "patient": patient_match.group(1).strip(),
            "dob": extract_header_value(part, "DOB"),
            "dos": extract_header_value(part, "DOS"),
            "encounter_id": extract_header_value(part, "Encounter ID"),
            "note_id": extract_header_value(part, "Note ID"),
            "finding": extract_section(part, "AUDIT FINDING"),
            "documented_em": get_em_code(current_coding),
            "recommended_em": get_em_code(recommended_coding),
            "provider_recommendation": extract_section(part, "PROVIDER RECOMMENDATION"),
            "clinical_summary": extract_section(part, "CLINICAL SUMMARY"),
            "supporting_evidence": extract_section(part, "SUPPORTING EVIDENCE"),
            "coding_interpretation": extract_section(part, "CODING INTERPRETATION"),
            "defensibility": extract_section(part, "DEFENSIBILITY DISCUSSION"),
            "technical_sources": extract_section(part, "EVIDENCE SOURCES"),
        }

        items.append(item)

    return items


def classify_action(finding: str):
    lower = finding.lower()

    if "undercoding" in lower:
        return "Review possible E/M increase"

    if "overcoding" in lower or "compliance" in lower:
        return "Review possible E/M reduction"

    if "modifier" in lower:
        return "Review modifier -25 support"

    return "No E/M change recommended"


def clean_multiline(text: str):
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def add_metadata_sheet(wb, report_path: Path, report_text: str, item_count: int):
    ws = wb.create_sheet("Metadata")

    rows = [
        ["Field", "Value"],
        ["Created", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["Source Report", str(report_path)],
        ["Run ID", extract_header_value(report_text, "Run ID")],
        ["Batch ID", extract_header_value(report_text, "Batch ID")],
        ["Source File", extract_header_value(report_text, "Source File")],
        ["Review Items", item_count],
        ["Purpose", "Provider feedback export for validation of AI_PDF_Analyzer coding recommendations."],
    ]

    for row in rows:
        ws.append(row)

    style_header_row(ws, 1)
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 120

    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def style_header_row(ws, row_num):
    fill = PatternFill("solid", fgColor="111827")
    font = Font(color="FFFFFF", bold=True)
    thin = Side(style="thin", color="D1D5DB")

    for cell in ws[row_num]:
        cell.fill = fill
        cell.font = font
        cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def apply_table_style(ws):
    thin = Side(style="thin", color="D1D5DB")

    for row in ws.iter_rows():
        for cell in row:
            cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def add_validation(ws, start_row, end_row):
    response_validation = DataValidation(
        type="list",
        formula1='"AGREE,DISAGREE,NEEDS_REVIEW"',
        allow_blank=True,
    )
    response_validation.error = "Choose AGREE, DISAGREE, or NEEDS_REVIEW."
    response_validation.errorTitle = "Invalid Provider Response"

    final_validation = DataValidation(
        type="list",
        formula1='"ACCEPT_RECOMMENDATION,KEEP_ORIGINAL,CHANGE_TO_OTHER,NEEDS_CODING_REVIEW"',
        allow_blank=True,
    )
    final_validation.error = "Choose a final decision from the dropdown."
    final_validation.errorTitle = "Invalid Final Decision"

    ws.add_data_validation(response_validation)
    ws.add_data_validation(final_validation)

    response_validation.add(f"J{start_row}:J{end_row}")
    final_validation.add(f"L{start_row}:L{end_row}")


def create_feedback_sheet(wb, items):
    ws = wb.active
    ws.title = "Provider Feedback"

    headers = [
        "Patient",
        "DOB",
        "DOS",
        "Encounter ID",
        "Note ID",
        "Finding",
        "Documented E/M",
        "Recommended E/M",
        "Provider Recommendation",
        "Provider Response",
        "Provider Notes",
        "Final Decision",
        "Review Date",
        "Reviewer",
    ]

    ws.append(headers)

    for item in items:
        ws.append([
            item["patient"],
            item["dob"],
            item["dos"],
            item["encounter_id"],
            item["note_id"],
            item["finding"],
            item["documented_em"],
            item["recommended_em"],
            item["provider_recommendation"],
            "",
            "",
            "",
            "",
            "",
        ])

    style_header_row(ws, 1)
    apply_table_style(ws)

    widths = {
        "A": 24,
        "B": 13,
        "C": 13,
        "D": 16,
        "E": 14,
        "F": 28,
        "G": 14,
        "H": 16,
        "I": 42,
        "J": 18,
        "K": 42,
        "L": 24,
        "M": 14,
        "N": 18,
    }

    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    for row in range(2, ws.max_row + 1):
        ws.row_dimensions[row].height = 54

    if ws.max_row >= 2:
        add_validation(ws, 2, ws.max_row)


def create_evidence_sheet(wb, items):
    ws = wb.create_sheet("Evidence Detail")

    headers = [
        "Patient",
        "DOS",
        "Encounter ID",
        "Note ID",
        "Clinical Summary",
        "Supporting Evidence",
        "Coding Interpretation",
        "Defensibility Discussion",
        "Technical Sources",
    ]

    ws.append(headers)

    for item in items:
        ws.append([
            item["patient"],
            item["dos"],
            item["encounter_id"],
            item["note_id"],
            clean_multiline(item["clinical_summary"]),
            clean_multiline(item["supporting_evidence"]),
            clean_multiline(item["coding_interpretation"]),
            clean_multiline(item["defensibility"]),
            clean_multiline(item["technical_sources"]),
        ])

    style_header_row(ws, 1)
    apply_table_style(ws)

    widths = {
        "A": 24,
        "B": 13,
        "C": 16,
        "D": 14,
        "E": 55,
        "F": 42,
        "G": 55,
        "H": 55,
        "I": 70,
    }

    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    for row in range(2, ws.max_row + 1):
        ws.row_dimensions[row].height = 110


def create_summary_sheet(wb, items):
    ws = wb.create_sheet("Summary")

    counts = {
        "Potential Undercoding": 0,
        "Overcoding / Compliance Review": 0,
        "Modifier Review": 0,
        "Other": 0,
    }

    for item in items:
        finding = item["finding"].lower()
        if "undercoding" in finding:
            counts["Potential Undercoding"] += 1
        elif "overcoding" in finding or "compliance" in finding:
            counts["Overcoding / Compliance Review"] += 1
        elif "modifier" in finding:
            counts["Modifier Review"] += 1
        else:
            counts["Other"] += 1

    ws.append(["Metric", "Count"])
    ws.append(["Total Review Items", len(items)])
    ws.append(["Potential Undercoding", counts["Potential Undercoding"]])
    ws.append(["Overcoding / Compliance Review", counts["Overcoding / Compliance Review"]])
    ws.append(["Modifier Review", counts["Modifier Review"]])
    ws.append(["Other", counts["Other"]])
    ws.append([])
    ws.append(["Provider Response Options", "Meaning"])
    ws.append(["AGREE", "Provider agrees with recommendation"])
    ws.append(["DISAGREE", "Provider disagrees with recommendation"])
    ws.append(["NEEDS_REVIEW", "Provider needs more review before final decision"])

    style_header_row(ws, 1)
    style_header_row(ws, 8)

    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 52

    apply_table_style(ws)


def build_workbook(report_path: Path, output_path: Path):
    report_text = read_text(report_path)
    items = parse_items(report_text)

    wb = Workbook()

    create_feedback_sheet(wb, items)
    create_evidence_sheet(wb, items)
    create_summary_sheet(wb, items)
    add_metadata_sheet(wb, report_path, report_text, len(items))

    wb.save(output_path)

    return len(items)


def main():
    ensure_dirs()

    if len(sys.argv) >= 2:
        report_path = Path(sys.argv[1])
    else:
        report_path = find_latest_sentence_engine_report()

    if not report_path.exists():
        print(f"ERROR: Input report not found: {report_path}")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"provider_feedback_export_{timestamp}.xlsx"

    item_count = build_workbook(report_path, output_path)

    print("Provider Feedback Export")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {report_path}")
    print(f"Output: {output_path}")
    print(f"Rows:   {item_count}")
    print("")
    print("Open workbook with:")
    print(f'explorer "{OUTPUT_DIR}"')


if __name__ == "__main__":
    main()
