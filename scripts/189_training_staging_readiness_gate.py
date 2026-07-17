import json
from datetime import datetime
from pathlib import Path


SCRIPT_NAME = "189_training_staging_readiness_gate.py"
SCRIPT_LABEL = "Training Staging Readiness Gate 189"
PHASE = "Phase 8 - Continuous Learning"
MODE = "READ_ONLY_TRAINING_STAGING_READINESS_GATE"

ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = ROOT / "analytics" / "rc2_production_evaluation"

INPUT_188_JSON = ANALYTICS_DIR / "human_validation_aggregation_188.json"

OUTPUT_JSON = ANALYTICS_DIR / "training_staging_readiness_gate_189.json"
OUTPUT_REPORT = ANALYTICS_DIR / "189_training_staging_readiness_gate_report.txt"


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


def determine_readiness(errors, aggregation_summary):
    if errors:
        return "FAILED", "NOT_READY_INPUT_FAILURE"

    pending = aggregation_summary.get("pending_records", 0)
    eligible = aggregation_summary.get("eligible_for_direct_training_records", 0)

    if pending > 0:
        return "REVIEW_REQUIRED", "NOT_READY_HUMAN_VALIDATION_PENDING"

    if eligible == 0:
        return "REVIEW_REQUIRED", "NOT_READY_NO_ELIGIBLE_VALIDATED_RECORDS"

    return "PASSED", "READY_FOR_CONTROLLED_STAGING_REVIEW_ONLY"


def write_json(path, payload):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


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
    lines.append(f"Readiness: {payload['summary']['readiness']}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 80)
    for key, value in payload["safety"].items():
        lines.append(f"{key:<45} {value}")
    lines.append("")
    lines.append("Input")
    lines.append("-" * 80)
    lines.append(f"Input 188 JSON                               {INPUT_188_JSON}")
    lines.append(f"Input 188 exists                             {INPUT_188_JSON.exists()}")
    lines.append(f"Input 188 status                             {payload['input_188_status']}")
    lines.append("")
    lines.append("Readiness Checks")
    lines.append("-" * 80)
    for key, value in payload["readiness_checks"].items():
        lines.append(f"{key:<45} {value}")
    lines.append("")
    lines.append("Aggregation Summary")
    lines.append("-" * 80)
    for key, value in payload["aggregation_summary"].items():
        lines.append(f"{key.replace('_', ' ').title():<45} {value}")
    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 80)
    lines.append(payload["recommendation"])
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
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)

    input_payload, errors = load_json(INPUT_188_JSON)

    input_188_status = "UNKNOWN"
    aggregation_summary = {
        "approved_records": 0,
        "rejected_records": 0,
        "correction_required_records": 0,
        "unable_to_determine_records": 0,
        "pending_records": 0,
        "eligible_for_direct_training_records": 0,
    }

    if input_payload:
        input_188_status = input_payload.get("summary", {}).get("status", "UNKNOWN")
        aggregation_summary.update(input_payload.get("aggregation_summary", {}))

    status, readiness = determine_readiness(errors, aggregation_summary)

    readiness_checks = {
        "Input 188 Loaded": not errors,
        "Human Validation Complete": aggregation_summary["pending_records"] == 0,
        "Eligible Records Present": aggregation_summary["eligible_for_direct_training_records"] > 0,
        "Automatic Merge Blocked": True,
        "RC1 Protected": True,
        "Script 132 Protected": True,
        "Benchmark Files Protected": True,
        "Training Files Modified": False,
    }

    if status == "FAILED":
        recommendation = "Do not advance. Resolve missing or invalid 188 aggregation input."
    elif readiness == "NOT_READY_HUMAN_VALIDATION_PENDING":
        recommendation = (
            "Do not advance to controlled training staging. Human validation is still pending. "
            "Complete the 17 human validation reviews, rerun 187, rerun 188, then rerun 189."
        )
    elif readiness == "NOT_READY_NO_ELIGIBLE_VALIDATED_RECORDS":
        recommendation = (
            "Do not advance to controlled training staging. Human validation is complete, "
            "but no records are eligible for direct training."
        )
    else:
        recommendation = (
            "Records are ready for controlled staging review only. No automatic merge has been performed."
        )

    payload = {
        "script": SCRIPT_NAME,
        "label": SCRIPT_LABEL,
        "phase": PHASE,
        "mode": MODE,
        "generated_at": now_iso(),
        "summary": {
            "status": status,
            "readiness": readiness,
            "input_188_json": str(INPUT_188_JSON),
            "input_188_status": input_188_status,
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
            "Input 188 Modified": False,
            "Automatic Training Merge": False,
        },
        "input_188_status": input_188_status,
        "aggregation_summary": aggregation_summary,
        "readiness_checks": readiness_checks,
        "recommendation": recommendation,
        "errors": errors,
    }

    write_json(OUTPUT_JSON, payload)
    write_report(OUTPUT_REPORT, payload)

    print(SCRIPT_LABEL)
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Readiness: {readiness}")
    print(f"Input 188 status: {input_188_status}")
    print(f"Pending records: {aggregation_summary['pending_records']}")
    print(f"Eligible for direct training: {aggregation_summary['eligible_for_direct_training_records']}")
    print("Merge status: NOT_MERGED")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
