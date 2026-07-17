import csv
import json
from datetime import datetime
from pathlib import Path


SCRIPT_NAME = "187_human_validation_csv_importer.py"
SCRIPT_LABEL = "Human Validation CSV Importer 187"
PHASE = "Phase 8 - Continuous Learning"
MODE = "READ_ONLY_HUMAN_VALIDATION_CSV_IMPORT"

ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = ROOT / "analytics" / "rc2_production_evaluation"

INPUT_CSV = ANALYTICS_DIR / "human_validation_staging_186.csv"

OUTPUT_JSON = ANALYTICS_DIR / "human_validation_import_results_187.json"
OUTPUT_JSONL = ANALYTICS_DIR / "human_validation_import_results_187.jsonl"
OUTPUT_REPORT = ANALYTICS_DIR / "187_human_validation_csv_importer_report.txt"

ID_COLUMNS = ["validation_record_id", "staging_record_id", "review_packet_id", "training_candidate_id"]

CANONICAL_MAP = {
    "review_status": ["review_status", "human_validation_status"],
    "validation_decision": ["validation_decision", "human_validation_decision"],
    "overall_correctness": ["overall_correctness", "clinical_correctness"],
    "category_specific_correctness": ["category_specific_correctness", "clinical_correctness"],
    "evidence_support": ["evidence_support"],
    "training_value": ["training_value"],
    "clinical_safety": ["clinical_safety"],
    "reviewer_notes": ["reviewer_notes", "human_validation_notes"],
    "corrected_answer_if_needed": ["corrected_answer_if_needed", "corrected_expected_output_if_needed"],
    "reviewer_name_or_initials": ["reviewer_name_or_initials", "human_validator_name_or_initials"],
    "review_date": ["review_date", "human_validation_date"],
}

COMPLETED_STATUSES = {
    "APPROVED",
    "REJECTED",
    "CORRECTION_REQUIRED",
    "UNABLE_TO_DETERMINE",
    "COMPLETED",
    "REVIEWED",
    "VALIDATED",
}

APPROVED_VALUES = {"APPROVED", "YES", "TRUE", "CORRECT", "SUPPORTED", "SAFE", "HIGH", "USEFUL"}
REJECTED_VALUES = {"REJECTED", "NO", "FALSE", "INCORRECT", "UNSUPPORTED", "UNSAFE", "LOW", "NOT_USEFUL"}
CORRECTION_VALUES = {"CORRECTION_REQUIRED", "NEEDS_CORRECTION", "PARTIAL", "PARTIALLY_CORRECT"}
UNABLE_VALUES = {"UNABLE_TO_DETERMINE", "UNKNOWN", "UNCLEAR", "INSUFFICIENT"}


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def normalize(value):
    if value is None:
        return ""
    return str(value).strip()


def normalize_upper(value):
    return normalize(value).upper()


def first_present_value(row, names):
    for name in names:
        if name in row:
            value = normalize(row.get(name))
            if value:
                return value
    return ""


def first_present_column(fieldnames, names):
    for name in names:
        if name in fieldnames:
            return name
    return ""


def load_csv(path):
    if not path.exists():
        return [], [], {}, [f"Missing input CSV: {path}"]

    rows = []
    messages = []

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames or []

            id_column = first_present_column(fieldnames, ID_COLUMNS)
            if not id_column:
                return [], fieldnames, {}, [f"Missing required ID column. Expected one of: {ID_COLUMNS}"]

            column_map = {"record_id": id_column}
            for canonical_name, possible_names in CANONICAL_MAP.items():
                column_map[canonical_name] = first_present_column(fieldnames, possible_names)

            missing_mapped = [
                key for key, value in column_map.items()
                if key != "record_id" and not value
            ]

            if missing_mapped:
                messages.append(f"Columns not found and treated as blank: {missing_mapped}")

            for index, row in enumerate(reader, start=2):
                cleaned = {key: normalize(value) for key, value in row.items()}
                cleaned["_csv_row_number"] = index
                cleaned["_id_column_used"] = id_column
                cleaned["_validation_record_id"] = cleaned.get(id_column, "")

                canonical = {}
                for canonical_name, possible_names in CANONICAL_MAP.items():
                    canonical[canonical_name] = first_present_value(cleaned, possible_names)

                cleaned["_canonical"] = canonical
                rows.append(cleaned)

            return rows, fieldnames, column_map, messages

    except Exception as exc:
        return [], [], {}, [f"Failed to read CSV: {exc}"]


def classify_row(row):
    canonical = row.get("_canonical", {})

    review_status = normalize_upper(canonical.get("review_status"))
    validation_decision = normalize_upper(canonical.get("validation_decision"))
    overall_correctness = normalize_upper(canonical.get("overall_correctness"))
    category_correctness = normalize_upper(canonical.get("category_specific_correctness"))
    evidence_support = normalize_upper(canonical.get("evidence_support"))
    training_value = normalize_upper(canonical.get("training_value"))
    clinical_safety = normalize_upper(canonical.get("clinical_safety"))

    decision_values = {
        review_status,
        validation_decision,
        overall_correctness,
        category_correctness,
        evidence_support,
        training_value,
        clinical_safety,
    }

    is_completed = (
        review_status in COMPLETED_STATUSES
        or validation_decision in COMPLETED_STATUSES
        or bool(validation_decision)
    )

    is_approved = (
        review_status == "APPROVED"
        or validation_decision == "APPROVED"
    )

    is_rejected = (
        review_status == "REJECTED"
        or validation_decision == "REJECTED"
    )

    is_correction_required = (
        review_status in CORRECTION_VALUES
        or validation_decision in CORRECTION_VALUES
    )

    is_unable = (
        review_status in UNABLE_VALUES
        or validation_decision in UNABLE_VALUES
    )

    eligibility_reasons = []

    if not is_completed:
        eligibility_reasons.append("Human validation is not completed.")

    if not is_approved:
        eligibility_reasons.append("Human validation decision is not APPROVED.")

    if overall_correctness not in APPROVED_VALUES:
        eligibility_reasons.append("Clinical correctness is not approved/correct.")

    if category_correctness not in APPROVED_VALUES:
        eligibility_reasons.append("Category-specific correctness is not approved/correct.")

    if evidence_support not in APPROVED_VALUES:
        eligibility_reasons.append("Evidence support is not approved/supported.")

    if clinical_safety not in APPROVED_VALUES:
        eligibility_reasons.append("Clinical safety is not approved/safe.")

    if training_value and training_value not in APPROVED_VALUES:
        eligibility_reasons.append("Training value is not approved/useful.")

    eligible_for_direct_training = len(eligibility_reasons) == 0

    return {
        "review_status_normalized": review_status,
        "validation_decision_normalized": validation_decision,
        "decision_values_detected": sorted([value for value in decision_values if value]),
        "is_completed": is_completed,
        "is_approved": is_approved,
        "is_rejected": is_rejected,
        "is_correction_required": is_correction_required,
        "is_unable_to_determine": is_unable,
        "eligible_for_direct_training": eligible_for_direct_training,
        "eligibility_reasons": eligibility_reasons,
    }


def build_import_results(rows):
    imported_records = []

    counters = {
        "total_csv_rows": 0,
        "completed_reviews": 0,
        "pending_reviews": 0,
        "approved_reviews": 0,
        "rejected_reviews": 0,
        "correction_required_reviews": 0,
        "unable_to_determine_reviews": 0,
        "eligible_for_direct_training": 0,
    }

    for row in rows:
        canonical = row.get("_canonical", {})
        classification = classify_row(row)

        counters["total_csv_rows"] += 1

        if classification["is_completed"]:
            counters["completed_reviews"] += 1
        else:
            counters["pending_reviews"] += 1

        if classification["is_approved"]:
            counters["approved_reviews"] += 1

        if classification["is_rejected"]:
            counters["rejected_reviews"] += 1

        if classification["is_correction_required"]:
            counters["correction_required_reviews"] += 1

        if classification["is_unable_to_determine"]:
            counters["unable_to_determine_reviews"] += 1

        if classification["eligible_for_direct_training"]:
            counters["eligible_for_direct_training"] += 1

        imported_records.append({
            "validation_record_id": row.get("_validation_record_id", ""),
            "id_column_used": row.get("_id_column_used", ""),
            "csv_row_number": row.get("_csv_row_number"),
            "canonical_review_fields": canonical,
            "source_row": row,
            "classification": classification,
            "source_csv": str(INPUT_CSV),
            "merge_status": "NOT_MERGED",
        })

    return imported_records, counters


def determine_status(messages, counters):
    blocking_errors = [
        item for item in messages
        if item.startswith("Missing input CSV")
        or item.startswith("Missing required ID column")
        or item.startswith("Failed to read CSV")
    ]

    if blocking_errors:
        return "FAILED"

    if counters["completed_reviews"] == 0:
        return "REVIEW_REQUIRED"

    return "PASSED"


def write_json(path, payload):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_report(path, payload):
    summary = payload["summary"]
    safety = payload["safety"]
    counters = payload["counters"]
    messages = payload["messages"]

    lines = []
    lines.append(SCRIPT_LABEL)
    lines.append("=" * 80)
    lines.append("")
    lines.append(f"Generated: {payload['generated_at']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Phase:     {PHASE}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {summary['status']}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 80)
    for key, value in safety.items():
        lines.append(f"{key:<45} {value}")
    lines.append("")
    lines.append("Input")
    lines.append("-" * 80)
    lines.append(f"Input CSV                                     {INPUT_CSV}")
    lines.append(f"Input CSV exists                              {INPUT_CSV.exists()}")
    lines.append(f"Detected columns                              {payload['detected_columns']}")
    lines.append("")
    lines.append("Column Mapping")
    lines.append("-" * 80)
    for key, value in payload["column_map"].items():
        lines.append(f"{key:<45} {value}")
    lines.append("")
    lines.append("Import Summary")
    lines.append("-" * 80)
    for key, value in counters.items():
        lines.append(f"{key.replace('_', ' ').title():<45} {value}")
    lines.append("")
    lines.append("Merge")
    lines.append("-" * 80)
    lines.append("Merge status                                  NOT_MERGED")
    lines.append("Automatic training merge                       False")
    lines.append("")
    if messages:
        lines.append("Messages")
        lines.append("-" * 80)
        for message in messages:
            lines.append(message)
        lines.append("")
    lines.append("Output Files")
    lines.append("-" * 80)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)

    rows, detected_columns, column_map, messages = load_csv(INPUT_CSV)
    imported_records, counters = build_import_results(rows)
    status = determine_status(messages, counters)

    payload = {
        "script": SCRIPT_NAME,
        "label": SCRIPT_LABEL,
        "phase": PHASE,
        "mode": MODE,
        "generated_at": now_iso(),
        "summary": {
            "status": status,
            "input_csv": str(INPUT_CSV),
            "records_loaded": counters["total_csv_rows"],
            "completed_reviews_imported": counters["completed_reviews"],
            "pending_reviews": counters["pending_reviews"],
            "eligible_for_direct_training": counters["eligible_for_direct_training"],
            "merge_status": "NOT_MERGED",
        },
        "safety": {
            "Read Only": True,
            "RC1 Scripts Modified": False,
            "RC1 Artifacts Modified": False,
            "Script 132 Modified": False,
            "Benchmark Files Modified": False,
            "Training Files Modified": False,
            "Production Files Modified": False,
            "Input CSV Modified": False,
            "Automatic Training Merge": False,
        },
        "detected_columns": detected_columns,
        "column_map": column_map,
        "counters": counters,
        "messages": messages,
        "records": imported_records,
    }

    write_json(OUTPUT_JSON, payload)
    write_jsonl(OUTPUT_JSONL, imported_records)
    write_report(OUTPUT_REPORT, payload)

    print(SCRIPT_LABEL)
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Phase: {PHASE}")
    print(f"CSV rows loaded: {counters['total_csv_rows']}")
    print(f"Completed reviews imported: {counters['completed_reviews']}")
    print(f"Pending reviews: {counters['pending_reviews']}")
    print(f"Approved reviews: {counters['approved_reviews']}")
    print(f"Eligible for direct training: {counters['eligible_for_direct_training']}")
    print("Merge status: NOT_MERGED")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
