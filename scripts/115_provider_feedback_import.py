import csv
import json
import sys
from pathlib import Path
from datetime import datetime

from openpyxl import load_workbook


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "output" / "provider_feedback"
OUTPUT_DIR = PROJECT_ROOT / "analytics" / "provider_feedback"


REQUIRED_COLUMNS = [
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


VALID_PROVIDER_RESPONSES = {
    "",
    "AGREE",
    "DISAGREE",
    "NEEDS_REVIEW",
}


VALID_FINAL_DECISIONS = {
    "",
    "ACCEPT_RECOMMENDATION",
    "KEEP_ORIGINAL",
    "CHANGE_TO_OTHER",
    "NEEDS_CODING_REVIEW",
}


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def find_latest_feedback_workbook():
    candidates = list(INPUT_DIR.glob("provider_feedback_export_*.xlsx"))
    if not candidates:
        raise FileNotFoundError("No provider feedback export workbook found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def normalize_value(value):
    if value is None:
        return ""
    return str(value).strip()


def read_feedback_sheet(workbook_path: Path):
    wb = load_workbook(workbook_path, data_only=True)

    if "Provider Feedback" not in wb.sheetnames:
        raise ValueError("Workbook is missing required sheet: Provider Feedback")

    ws = wb["Provider Feedback"]

    headers = [normalize_value(cell.value) for cell in ws[1]]
    missing = [col for col in REQUIRED_COLUMNS if col not in headers]

    if missing:
        raise ValueError(f"Provider Feedback sheet is missing columns: {missing}")

    col_index = {header: headers.index(header) + 1 for header in REQUIRED_COLUMNS}

    records = []

    for row_num in range(2, ws.max_row + 1):
        patient = normalize_value(ws.cell(row=row_num, column=col_index["Patient"]).value)

        if not patient:
            continue

        record = {
            "row_number": row_num,
            "patient": patient,
            "dob": normalize_value(ws.cell(row=row_num, column=col_index["DOB"]).value),
            "dos": normalize_value(ws.cell(row=row_num, column=col_index["DOS"]).value),
            "encounter_id": normalize_value(ws.cell(row=row_num, column=col_index["Encounter ID"]).value),
            "note_id": normalize_value(ws.cell(row=row_num, column=col_index["Note ID"]).value),
            "finding": normalize_value(ws.cell(row=row_num, column=col_index["Finding"]).value),
            "documented_em": normalize_value(ws.cell(row=row_num, column=col_index["Documented E/M"]).value),
            "recommended_em": normalize_value(ws.cell(row=row_num, column=col_index["Recommended E/M"]).value),
            "provider_recommendation": normalize_value(ws.cell(row=row_num, column=col_index["Provider Recommendation"]).value),
            "provider_response": normalize_value(ws.cell(row=row_num, column=col_index["Provider Response"]).value).upper(),
            "provider_notes": normalize_value(ws.cell(row=row_num, column=col_index["Provider Notes"]).value),
            "final_decision": normalize_value(ws.cell(row=row_num, column=col_index["Final Decision"]).value).upper(),
            "review_date": normalize_value(ws.cell(row=row_num, column=col_index["Review Date"]).value),
            "reviewer": normalize_value(ws.cell(row=row_num, column=col_index["Reviewer"]).value),
        }

        records.append(record)

    return records


def validate_records(records):
    warnings = []
    completed = 0

    for record in records:
        response = record["provider_response"]
        final_decision = record["final_decision"]

        if response not in VALID_PROVIDER_RESPONSES:
            warnings.append({
                "row_number": record["row_number"],
                "patient": record["patient"],
                "field": "Provider Response",
                "value": response,
                "message": "Invalid provider response.",
            })

        if final_decision not in VALID_FINAL_DECISIONS:
            warnings.append({
                "row_number": record["row_number"],
                "patient": record["patient"],
                "field": "Final Decision",
                "value": final_decision,
                "message": "Invalid final decision.",
            })

        if response:
            completed += 1

    return {
        "total_records": len(records),
        "completed_reviews": completed,
        "pending_reviews": len(records) - completed,
        "warnings": warnings,
    }


def summarize_records(records):
    summary = {
        "total_records": len(records),
        "agree": 0,
        "disagree": 0,
        "needs_review": 0,
        "pending": 0,
        "accept_recommendation": 0,
        "keep_original": 0,
        "change_to_other": 0,
        "needs_coding_review": 0,
    }

    for record in records:
        response = record["provider_response"]
        decision = record["final_decision"]

        if response == "AGREE":
            summary["agree"] += 1
        elif response == "DISAGREE":
            summary["disagree"] += 1
        elif response == "NEEDS_REVIEW":
            summary["needs_review"] += 1
        else:
            summary["pending"] += 1

        if decision == "ACCEPT_RECOMMENDATION":
            summary["accept_recommendation"] += 1
        elif decision == "KEEP_ORIGINAL":
            summary["keep_original"] += 1
        elif decision == "CHANGE_TO_OTHER":
            summary["change_to_other"] += 1
        elif decision == "NEEDS_CODING_REVIEW":
            summary["needs_coding_review"] += 1

    reviewed = summary["agree"] + summary["disagree"] + summary["needs_review"]

    if reviewed:
        summary["agreement_rate_percent"] = round((summary["agree"] / reviewed) * 100, 1)
        summary["disagreement_rate_percent"] = round((summary["disagree"] / reviewed) * 100, 1)
        summary["needs_review_rate_percent"] = round((summary["needs_review"] / reviewed) * 100, 1)
    else:
        summary["agreement_rate_percent"] = None
        summary["disagreement_rate_percent"] = None
        summary["needs_review_rate_percent"] = None

    return summary


def write_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def write_csv(path: Path, records):
    fieldnames = [
        "row_number",
        "patient",
        "dob",
        "dos",
        "encounter_id",
        "note_id",
        "finding",
        "documented_em",
        "recommended_em",
        "provider_recommendation",
        "provider_response",
        "provider_notes",
        "final_decision",
        "review_date",
        "reviewer",
    ]

    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for record in records:
            writer.writerow(record)


def build_report(workbook_path: Path, records, validation, summary):
    lines = []
    lines.append("Provider Feedback Import Report")
    lines.append("=" * 100)
    lines.append(f"Generated:              {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Source Workbook:        {workbook_path}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Total Records:          {summary['total_records']}")
    lines.append(f"Completed Reviews:      {validation['completed_reviews']}")
    lines.append(f"Pending Reviews:        {validation['pending_reviews']}")
    lines.append(f"Agree:                  {summary['agree']}")
    lines.append(f"Disagree:               {summary['disagree']}")
    lines.append(f"Needs Review:           {summary['needs_review']}")
    lines.append(f"Agreement Rate:         {summary['agreement_rate_percent']}")
    lines.append("")
    lines.append("Final Decision Counts")
    lines.append("-" * 100)
    lines.append(f"Accept Recommendation:  {summary['accept_recommendation']}")
    lines.append(f"Keep Original:          {summary['keep_original']}")
    lines.append(f"Change To Other:        {summary['change_to_other']}")
    lines.append(f"Needs Coding Review:    {summary['needs_coding_review']}")
    lines.append("")
    lines.append("Validation Warnings")
    lines.append("-" * 100)

    if not validation["warnings"]:
        lines.append("None")
    else:
        for warning in validation["warnings"]:
            lines.append(
                f"Row {warning['row_number']} | {warning['patient']} | "
                f"{warning['field']} = {warning['value']} | {warning['message']}"
            )

    lines.append("")
    lines.append("Imported Records")
    lines.append("-" * 100)

    for record in records:
        lines.append(
            f"{record['patient']} | DOS {record['dos']} | "
            f"{record['documented_em']} -> {record['recommended_em']} | "
            f"Response: {record['provider_response'] or 'PENDING'} | "
            f"Final: {record['final_decision'] or 'PENDING'}"
        )

    return "\n".join(lines) + "\n"


def main():
    ensure_dirs()

    if len(sys.argv) >= 2:
        workbook_path = Path(sys.argv[1])
    else:
        workbook_path = find_latest_feedback_workbook()

    if not workbook_path.exists():
        print(f"ERROR: Feedback workbook not found: {workbook_path}")
        sys.exit(1)

    records = read_feedback_sheet(workbook_path)
    validation = validate_records(records)
    summary = summarize_records(records)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_path = OUTPUT_DIR / f"provider_feedback_import_{timestamp}.json"
    csv_path = OUTPUT_DIR / f"provider_feedback_import_{timestamp}.csv"
    report_path = OUTPUT_DIR / f"provider_feedback_import_report_{timestamp}.txt"

    payload = {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source_workbook": str(workbook_path),
        "summary": summary,
        "validation": validation,
        "records": records,
    }

    write_json(json_path, payload)
    write_csv(csv_path, records)
    report_path.write_text(build_report(workbook_path, records, validation, summary), encoding="utf-8")

    print("Provider Feedback Import")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {workbook_path}")
    print(f"JSON:   {json_path}")
    print(f"CSV:    {csv_path}")
    print(f"Report: {report_path}")
    print("")
    print(f"Records:           {summary['total_records']}")
    print(f"Completed Reviews: {validation['completed_reviews']}")
    print(f"Pending Reviews:   {validation['pending_reviews']}")
    print("")
    print("Open report with:")
    print(f'notepad "{report_path}"')


if __name__ == "__main__":
    main()
