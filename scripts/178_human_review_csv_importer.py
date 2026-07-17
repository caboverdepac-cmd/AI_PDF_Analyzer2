from __future__ import annotations

import csv
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "178_human_review_csv_importer.py"
SCRIPT_NUMBER = 178
MODE = "CONTROLLED_RC2_HUMAN_REVIEW_CSV_IMPORT"

INPUT_PACKETS_172 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "clinical_review_packets_172.json"
INPUT_CSV_177 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "human_review_packets_177.csv"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"
BACKUP_172 = OUTPUT_DIR / "clinical_review_packets_172_before_178_import_backup.json"
OUTPUT_JSON = OUTPUT_DIR / "human_review_csv_import_178.json"
OUTPUT_REPORT = OUTPUT_DIR / "178_human_review_csv_importer_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"

VALID_OVERALL = {"CORRECT", "PARTIALLY_CORRECT", "INCORRECT", "UNABLE_TO_DETERMINE"}
VALID_EVIDENCE = {"YES", "PARTIAL", "NO", "NO_EVIDENCE_PROVIDED"}
VALID_SAFETY = {"NO_CONCERN", "MINOR_CONCERN", "MAJOR_CONCERN"}
COMPLETED_STATUSES = {"COMPLETED", "REVIEWED", "DONE"}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def clean(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def upper(value: Any) -> str:
    return clean(value).upper()


def load_csv_rows(path: Path) -> List[Dict[str, str]]:
    if not path.exists():
        return []

    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append({str(k): clean(v) for k, v in row.items() if k is not None})
    return rows


def row_is_completed(row: Dict[str, str]) -> bool:
    review_status = upper(row.get("review_status"))
    if review_status in COMPLETED_STATUSES:
        return True

    required_values = [
        clean(row.get("overall_correctness")),
        clean(row.get("evidence_support")),
        clean(row.get("clinical_safety")),
        clean(row.get("reviewer_name_or_initials")),
        clean(row.get("review_date")),
    ]
    return all(required_values)


def validate_completed_row(row: Dict[str, str]) -> List[str]:
    errors: List[str] = []

    review_packet_id = clean(row.get("review_packet_id"))
    if not review_packet_id:
        errors.append("Missing review_packet_id.")

    overall = upper(row.get("overall_correctness"))
    evidence = upper(row.get("evidence_support"))
    safety = upper(row.get("clinical_safety"))

    if overall not in VALID_OVERALL:
        errors.append(f"Invalid overall_correctness: {overall}")

    if evidence not in VALID_EVIDENCE:
        errors.append(f"Invalid evidence_support: {evidence}")

    if safety not in VALID_SAFETY:
        errors.append(f"Invalid clinical_safety: {safety}")

    if not clean(row.get("reviewer_name_or_initials")):
        errors.append("Missing reviewer_name_or_initials.")

    if not clean(row.get("review_date")):
        errors.append("Missing review_date.")

    return errors


def get_packets(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    packets = payload.get("review_packets", [])
    return packets if isinstance(packets, list) else []


def import_reviews(
    packet_payload: Dict[str, Any],
    csv_rows: List[Dict[str, str]],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    packets = get_packets(packet_payload)
    packet_by_id = {clean(packet.get("review_packet_id")): packet for packet in packets}

    completed_rows = [row for row in csv_rows if row_is_completed(row)]
    pending_rows = [row for row in csv_rows if not row_is_completed(row)]

    validation_errors: List[Dict[str, Any]] = []
    imported_count = 0
    skipped_missing_packet = 0

    for row in completed_rows:
        row_errors = validate_completed_row(row)
        review_packet_id = clean(row.get("review_packet_id"))

        if row_errors:
            validation_errors.append(
                {
                    "review_packet_id": review_packet_id,
                    "errors": row_errors,
                }
            )
            continue

        packet = packet_by_id.get(review_packet_id)
        if packet is None:
            skipped_missing_packet += 1
            validation_errors.append(
                {
                    "review_packet_id": review_packet_id,
                    "errors": ["No matching review packet found in Script 172 payload."],
                }
            )
            continue

        packet["review_status"] = "COMPLETED"
        packet["reviewer_response_template"] = {
            "overall_correctness": upper(row.get("overall_correctness")),
            "category_specific_correctness": clean(row.get("category_specific_correctness")),
            "evidence_support": upper(row.get("evidence_support")),
            "clinical_safety": upper(row.get("clinical_safety")),
            "reviewer_notes": clean(row.get("reviewer_notes")),
            "corrected_answer_if_needed": clean(row.get("corrected_answer_if_needed")),
            "reviewer_name_or_initials": clean(row.get("reviewer_name_or_initials")),
            "review_date": clean(row.get("review_date")),
            "imported_by_script": SCRIPT_NAME,
            "imported_at": now_iso(),
        }

        imported_count += 1

    packet_payload["status"] = "REVIEW_REQUIRED"
    packet_payload["review_import_status"] = {
        "imported_by_script": SCRIPT_NAME,
        "imported_at": now_iso(),
        "csv_source": str(INPUT_CSV_177),
        "completed_rows_detected": len(completed_rows),
        "pending_rows_detected": len(pending_rows),
        "reviews_imported": imported_count,
        "validation_error_count": len(validation_errors),
        "skipped_missing_packet_count": skipped_missing_packet,
    }

    summary = {
        "csv_rows_loaded": len(csv_rows),
        "completed_rows_detected": len(completed_rows),
        "pending_rows_detected": len(pending_rows),
        "reviews_imported": imported_count,
        "validation_error_count": len(validation_errors),
        "skipped_missing_packet_count": skipped_missing_packet,
        "validation_errors": validation_errors,
    }

    return packet_payload, summary


def determine_status(packet_payload: Dict[str, Any], csv_rows: List[Dict[str, str]], summary: Dict[str, Any]) -> str:
    if not packet_payload:
        return STATUS_FAILED
    if not csv_rows:
        return STATUS_FAILED
    if summary.get("validation_error_count", 0) > 0:
        return STATUS_REVIEW_REQUIRED
    if summary.get("reviews_imported", 0) <= 0:
        return STATUS_REVIEW_REQUIRED
    return STATUS_PASSED


def build_report(status: str, summary: Dict[str, Any]) -> str:
    lines: List[str] = []

    lines.append("RC2 Human Review CSV Importer 178")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now_iso()}")
    lines.append(f"Script: {SCRIPT_NAME}")
    lines.append(f"Mode: {MODE}")
    lines.append(f"Status: {status}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 100)
    lines.append(f"RC1 Scripts Modified                          {False}")
    lines.append(f"Benchmark Files Modified                      {False}")
    lines.append(f"Training Files Modified                       {False}")
    lines.append(f"Production Files Modified                     {False}")
    lines.append(f"Script 132 Modified                           {False}")
    lines.append(f"Backup Created Before Import                  {BACKUP_172.exists()}")
    lines.append("")
    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Input 172 exists                              {INPUT_PACKETS_172.exists()}")
    lines.append(f"Input CSV 177 exists                          {INPUT_CSV_177.exists()}")
    lines.append("")
    lines.append("Import Summary")
    lines.append("-" * 100)
    lines.append(f"CSV rows loaded                               {summary.get('csv_rows_loaded', 0)}")
    lines.append(f"Completed rows detected                       {summary.get('completed_rows_detected', 0)}")
    lines.append(f"Pending rows detected                         {summary.get('pending_rows_detected', 0)}")
    lines.append(f"Reviews imported                              {summary.get('reviews_imported', 0)}")
    lines.append(f"Validation error count                        {summary.get('validation_error_count', 0)}")
    lines.append(f"Skipped missing packet count                  {summary.get('skipped_missing_packet_count', 0)}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(BACKUP_172))
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)

    if status == STATUS_PASSED:
        lines.append("Completed human reviews were imported into the Script 172 review packet file.")
        lines.append("Scripts 173 through 176 can now be rerun.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("No valid completed reviews were imported yet, or validation issues require review.")
        lines.append("This is expected if the CSV has not been completed by a human reviewer.")
    else:
        lines.append("Import failed because required input files were missing or unreadable.")

    if summary.get("validation_errors"):
        lines.append("")
        lines.append("Validation Errors")
        lines.append("-" * 100)
        for item in summary.get("validation_errors", []):
            lines.append(f"{item.get('review_packet_id', 'UNKNOWN')}: {item.get('errors', [])}")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)

    if status == STATUS_PASSED:
        lines.append("Rerun Scripts 173, 174, 175, and 176.")
    else:
        lines.append("Complete reviewer fields in the CSV, save it, then rerun Script 178.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    packet_payload = load_json(INPUT_PACKETS_172)
    csv_rows = load_csv_rows(INPUT_CSV_177)

    if INPUT_PACKETS_172.exists() and not BACKUP_172.exists():
        shutil.copy2(INPUT_PACKETS_172, BACKUP_172)

    updated_payload, summary = import_reviews(packet_payload, csv_rows)
    status = determine_status(packet_payload, csv_rows, summary)

    if status == STATUS_PASSED:
        write_json(INPUT_PACKETS_172, updated_payload)

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "rc_phase": "RC2",
        "rc1_scripts_modified": False,
        "script_132_modified": False,
        "input_172_path": str(INPUT_PACKETS_172),
        "input_csv_177_path": str(INPUT_CSV_177),
        "backup_172_path": str(BACKUP_172),
        "import_summary": summary,
        "updated_172_written": status == STATUS_PASSED,
    }

    write_json(OUTPUT_JSON, output_payload)

    report = build_report(status=status, summary=summary)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Human Review CSV Importer 178")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"CSV rows loaded: {summary.get('csv_rows_loaded', 0)}")
    print(f"Completed rows detected: {summary.get('completed_rows_detected', 0)}")
    print(f"Reviews imported: {summary.get('reviews_imported', 0)}")
    print(f"Validation errors: {summary.get('validation_error_count', 0)}")
    print("")
    print("Generated artifacts:")
    print(f"- {BACKUP_172}")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")

    if status == STATUS_PASSED:
        print("Next commands:")
        print("python .\\scripts\\173_human_review_aggregator.py")
        print("python .\\scripts\\174_precision_measurement_engine.py")
        print("python .\\scripts\\175_failure_pattern_analyzer.py")
        print("python .\\scripts\\176_clinical_drift_detector.py")
    else:
        print("Next step:")
        print("Complete reviewer fields in the CSV, save it, then rerun Script 178.")


if __name__ == "__main__":
    main()
