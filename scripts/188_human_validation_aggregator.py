import json
from datetime import datetime
from pathlib import Path


SCRIPT_NAME = "188_human_validation_aggregator.py"
SCRIPT_LABEL = "Human Validation Aggregator 188"
PHASE = "Phase 8 - Continuous Learning"
MODE = "READ_ONLY_HUMAN_VALIDATION_AGGREGATION"

ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = ROOT / "analytics" / "rc2_production_evaluation"

INPUT_187_JSON = ANALYTICS_DIR / "human_validation_import_results_187.json"

OUTPUT_JSON = ANALYTICS_DIR / "human_validation_aggregation_188.json"
OUTPUT_JSONL = ANALYTICS_DIR / "human_validation_aggregation_188.jsonl"
OUTPUT_REPORT = ANALYTICS_DIR / "188_human_validation_aggregator_report.txt"


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def load_json(path):
    if not path.exists():
        return None, [f"Missing input JSON: {path}"]

    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle), []
    except Exception as exc:
        return None, [f"Failed to load input JSON: {exc}"]


def classify_records(records):
    approved = []
    rejected = []
    correction_required = []
    unable_to_determine = []
    pending = []
    eligible_for_direct_training = []

    for record in records:
        classification = record.get("classification", {})

        if classification.get("eligible_for_direct_training") is True:
            eligible_for_direct_training.append(record)

        if classification.get("is_approved") is True:
            approved.append(record)
        elif classification.get("is_rejected") is True:
            rejected.append(record)
        elif classification.get("is_correction_required") is True:
            correction_required.append(record)
        elif classification.get("is_unable_to_determine") is True:
            unable_to_determine.append(record)
        elif classification.get("is_completed") is not True:
            pending.append(record)

    return {
        "approved_records": approved,
        "rejected_records": rejected,
        "correction_required_records": correction_required,
        "unable_to_determine_records": unable_to_determine,
        "pending_records": pending,
        "eligible_for_direct_training_records": eligible_for_direct_training,
    }


def summarize(groups):
    return {
        "approved_records": len(groups["approved_records"]),
        "rejected_records": len(groups["rejected_records"]),
        "correction_required_records": len(groups["correction_required_records"]),
        "unable_to_determine_records": len(groups["unable_to_determine_records"]),
        "pending_records": len(groups["pending_records"]),
        "eligible_for_direct_training_records": len(groups["eligible_for_direct_training_records"]),
    }


def determine_status(errors, summary):
    if errors:
        return "FAILED"

    if summary["pending_records"] > 0:
        return "REVIEW_REQUIRED"

    if summary["eligible_for_direct_training_records"] == 0:
        return "REVIEW_REQUIRED"

    return "PASSED"


def write_json(path, payload):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def write_jsonl(path, groups):
    with path.open("w", encoding="utf-8") as handle:
        for group_name, records in groups.items():
            for record in records:
                output_record = {
                    "aggregation_group": group_name,
                    "validation_record_id": record.get("validation_record_id", ""),
                    "classification": record.get("classification", {}),
                    "merge_status": "NOT_MERGED",
                }
                handle.write(json.dumps(output_record, ensure_ascii=False) + "\n")


def write_report(path, payload):
    lines = []

    lines.append(SCRIPT_LABEL)
    lines.append("=" * 80)
    lines.append("")
    lines.append(f"Generated: {payload['generated_at']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Phase:     {PHASE}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {payload['summary']['status']}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 80)
    for key, value in payload["safety"].items():
        lines.append(f"{key:<45} {value}")
    lines.append("")
    lines.append("Input")
    lines.append("-" * 80)
    lines.append(f"Input 187 JSON                               {INPUT_187_JSON}")
    lines.append(f"Input 187 exists                             {INPUT_187_JSON.exists()}")
    lines.append(f"Input 187 status                             {payload['input_187_status']}")
    lines.append("")
    lines.append("Aggregation Summary")
    lines.append("-" * 80)
    for key, value in payload["aggregation_summary"].items():
        lines.append(f"{key.replace('_', ' ').title():<45} {value}")
    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 80)
    lines.append(payload["interpretation"])
    lines.append("")
    lines.append("Merge")
    lines.append("-" * 80)
    lines.append("Merge status                                  NOT_MERGED")
    lines.append("Automatic training merge                       False")
    lines.append("")
    if payload["errors"]:
        lines.append("Errors")
        lines.append("-" * 80)
        for error in payload["errors"]:
            lines.append(error)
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

    input_payload, errors = load_json(INPUT_187_JSON)

    records = []
    input_187_status = "UNKNOWN"

    if input_payload:
        records = input_payload.get("records", [])
        input_187_status = input_payload.get("summary", {}).get("status", "UNKNOWN")

    groups = classify_records(records)
    aggregation_summary = summarize(groups)
    status = determine_status(errors, aggregation_summary)

    if errors:
        interpretation = "Human validation aggregation failed because the required 187 input could not be loaded."
    elif aggregation_summary["pending_records"] > 0:
        interpretation = (
            "Human validation aggregation completed, but records remain pending. "
            "No records are eligible for controlled training staging until human validation is completed."
        )
    elif aggregation_summary["eligible_for_direct_training_records"] == 0:
        interpretation = (
            "Human validation aggregation completed, but no records are eligible for direct training."
        )
    else:
        interpretation = (
            "Human validation aggregation completed with records eligible for controlled downstream staging. "
            "No merge has been performed."
        )

    payload = {
        "script": SCRIPT_NAME,
        "label": SCRIPT_LABEL,
        "phase": PHASE,
        "mode": MODE,
        "generated_at": now_iso(),
        "summary": {
            "status": status,
            "input_187_json": str(INPUT_187_JSON),
            "input_187_status": input_187_status,
            "total_records": len(records),
            "eligible_for_direct_training": aggregation_summary["eligible_for_direct_training_records"],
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
            "Input 187 Modified": False,
            "Automatic Training Merge": False,
        },
        "input_187_status": input_187_status,
        "aggregation_summary": aggregation_summary,
        "groups": groups,
        "interpretation": interpretation,
        "errors": errors,
    }

    write_json(OUTPUT_JSON, payload)
    write_jsonl(OUTPUT_JSONL, groups)
    write_report(OUTPUT_REPORT, payload)

    print(SCRIPT_LABEL)
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Phase: {PHASE}")
    print(f"Input 187 status: {input_187_status}")
    print(f"Total records: {len(records)}")
    print(f"Pending records: {aggregation_summary['pending_records']}")
    print(f"Approved records: {aggregation_summary['approved_records']}")
    print(f"Rejected records: {aggregation_summary['rejected_records']}")
    print(f"Correction required records: {aggregation_summary['correction_required_records']}")
    print(f"Unable to determine records: {aggregation_summary['unable_to_determine_records']}")
    print(f"Eligible for direct training: {aggregation_summary['eligible_for_direct_training_records']}")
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
