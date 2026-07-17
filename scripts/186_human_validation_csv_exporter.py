from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "186_human_validation_csv_exporter.py"
SCRIPT_NUMBER = 186
MODE = "READ_ONLY_PHASE_8_HUMAN_VALIDATION_CSV_EXPORT"

RC2_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

INPUT_184 = RC2_DIR / "training_validation_staging_package_184.json"

OUTPUT_CSV = RC2_DIR / "human_validation_staging_186.csv"
OUTPUT_JSON = RC2_DIR / "human_validation_csv_export_186.json"
OUTPUT_REPORT = RC2_DIR / "186_human_validation_csv_exporter_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"


CSV_COLUMNS = [
    "staging_record_id",
    "training_candidate_id",
    "source_review_packet_id",
    "category",
    "clinical_context",
    "evidence",
    "draft_expected_output",
    "human_validation_status",
    "human_validation_decision",
    "clinical_correctness",
    "evidence_support",
    "training_value",
    "clinical_safety",
    "human_validation_notes",
    "corrected_expected_output_if_needed",
    "human_validator_name_or_initials",
    "human_validation_date",
]


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def safe_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def get_records(payload: Any) -> List[Dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    records = payload.get("staging_package_records", [])
    if not isinstance(records, list):
        return []
    return [record for record in records if isinstance(record, dict)]


def build_csv_row(record: Dict[str, Any]) -> Dict[str, str]:
    return {
        "staging_record_id": safe_text(record.get("staging_record_id")),
        "training_candidate_id": safe_text(record.get("training_candidate_id")),
        "source_review_packet_id": safe_text(record.get("source_review_packet_id")),
        "category": safe_text(record.get("category")),
        "clinical_context": safe_text(record.get("clinical_context")),
        "evidence": safe_text(record.get("evidence")),
        "draft_expected_output": safe_text(record.get("draft_expected_output")),
        "human_validation_status": "NOT_REVIEWED",
        "human_validation_decision": "",
        "clinical_correctness": "",
        "evidence_support": "",
        "training_value": "",
        "clinical_safety": "",
        "human_validation_notes": "",
        "corrected_expected_output_if_needed": "",
        "human_validator_name_or_initials": "",
        "human_validation_date": "",
    }


def build_report(payload: Dict[str, Any]) -> str:
    summary = payload["summary"]
    safety = payload["safety"]

    lines: List[str] = []
    lines.append("Human Validation CSV Exporter 186")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {payload['generated']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {payload['status']}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 100)
    for key, value in safety.items():
        lines.append(f"{key.replace('_', ' ').title():45} {value}")

    lines.append("")
    lines.append("Review Instructions")
    lines.append("-" * 100)
    lines.append("Open the CSV and independently review each staged candidate.")
    lines.append("Allowed values:")
    lines.append("human_validation_status: COMPLETED or NOT_REVIEWED")
    lines.append("human_validation_decision: APPROVE_FOR_TRAINING_STAGING, REJECT, NEEDS_CORRECTION")
    lines.append("clinical_correctness: YES, PARTIAL, NO, UNABLE_TO_DETERMINE")
    lines.append("evidence_support: YES, PARTIAL, NO, NO_EVIDENCE_PROVIDED")
    lines.append("training_value: HIGH, MODERATE, LOW, NONE")
    lines.append("clinical_safety: NO_CONCERN, MINOR_CONCERN, MAJOR_CONCERN")

    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)
    for key, value in summary.items():
        lines.append(f"{key:45} {value}")

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_CSV))
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))

    return "\n".join(lines)


def main() -> None:
    payload_184 = load_json(INPUT_184)
    input_loaded = isinstance(payload_184, dict)

    records = get_records(payload_184)
    rows = [build_csv_row(record) for record in records]

    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    status = STATUS_PASSED if input_loaded and rows else STATUS_REVIEW_REQUIRED
    if not input_loaded:
        status = STATUS_FAILED

    summary = {
        "input_184_exists": input_loaded,
        "staging_records_loaded": len(records),
        "csv_rows_exported": len(rows),
        "completed_reviews": 0,
        "pending_reviews": len(rows),
        "eligible_for_direct_training": 0,
        "merge_status": "NOT_MERGED",
    }

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "phase": "Phase 8 - Continuous Learning",
        "summary": summary,
        "csv_columns": CSV_COLUMNS,
        "output_csv": str(OUTPUT_CSV),
        "safety": {
            "read_only": True,
            "rc1_artifacts_modified": False,
            "script_132_modified": False,
            "training_files_modified": False,
            "benchmark_files_modified": False,
            "production_files_modified": False,
            "merge_performed": False,
        },
    }

    OUTPUT_JSON.write_text(json.dumps(output_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    OUTPUT_REPORT.write_text(build_report(output_payload), encoding="utf-8")

    print("")
    print("Human Validation CSV Exporter 186")
    print("=" * 80)
    print(f"Status: {status}")
    print("Phase: Phase 8 - Continuous Learning")
    print(f"Staging records loaded: {len(records)}")
    print(f"CSV rows exported: {len(rows)}")
    print("Completed reviews: 0")
    print(f"Pending reviews: {len(rows)}")
    print("Eligible for direct training: 0")
    print("Merge status: NOT_MERGED")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_CSV}")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open CSV with:")
    print(f'notepad "{OUTPUT_CSV}"')
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
