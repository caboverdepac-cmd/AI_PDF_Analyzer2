from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "174_precision_measurement_engine.py"
SCRIPT_NUMBER = 174
MODE = "READ_ONLY_RC2_PRECISION_MEASUREMENT"

INPUT_REVIEW_173 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "human_review_aggregation_173.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"
OUTPUT_JSON = OUTPUT_DIR / "precision_measurement_174.json"
OUTPUT_JSONL = OUTPUT_DIR / "precision_measurement_174.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "174_precision_measurement_engine_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"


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


def normalize(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().upper()


def safe_percent(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100, 2)


def calculate_precision(aggregation: Dict[str, Any]) -> Dict[str, Any]:
    records = aggregation.get("completed_review_records", [])
    if not isinstance(records, list):
        records = []

    total = len(records)

    correct = 0
    partial = 0
    incorrect = 0
    unable = 0
    safety_major = 0
    safety_minor = 0
    evidence_yes = 0
    evidence_partial = 0
    evidence_no = 0
    no_evidence = 0

    per_record: List[Dict[str, Any]] = []

    for record in records:
        overall = normalize(record.get("overall_correctness"))
        evidence = normalize(record.get("evidence_support"))
        safety = normalize(record.get("clinical_safety"))

        is_correct = overall == "CORRECT"
        is_partial = overall == "PARTIALLY_CORRECT"
        is_incorrect = overall == "INCORRECT"
        is_unable = overall == "UNABLE_TO_DETERMINE"

        if is_correct:
            correct += 1
        elif is_partial:
            partial += 1
        elif is_incorrect:
            incorrect += 1
        elif is_unable:
            unable += 1

        if safety == "MAJOR_CONCERN":
            safety_major += 1
        elif safety == "MINOR_CONCERN":
            safety_minor += 1

        if evidence == "YES":
            evidence_yes += 1
        elif evidence == "PARTIAL":
            evidence_partial += 1
        elif evidence == "NO":
            evidence_no += 1
        elif evidence == "NO_EVIDENCE_PROVIDED":
            no_evidence += 1

        per_record.append(
            {
                "review_packet_id": record.get("review_packet_id"),
                "category": record.get("category", "UNKNOWN"),
                "overall_correctness": overall,
                "evidence_support": evidence,
                "clinical_safety": safety,
                "counts_as_strict_precision_success": is_correct,
                "counts_as_lenient_precision_success": is_correct or is_partial,
            }
        )

    return {
        "completed_review_count": total,
        "correct_count": correct,
        "partially_correct_count": partial,
        "incorrect_count": incorrect,
        "unable_to_determine_count": unable,
        "strict_precision_percent": safe_percent(correct, total),
        "lenient_precision_percent": safe_percent(correct + partial, total),
        "incorrect_rate_percent": safe_percent(incorrect, total),
        "unable_to_determine_rate_percent": safe_percent(unable, total),
        "evidence_supported_percent": safe_percent(evidence_yes, total),
        "evidence_partial_percent": safe_percent(evidence_partial, total),
        "evidence_not_supported_percent": safe_percent(evidence_no, total),
        "no_evidence_provided_percent": safe_percent(no_evidence, total),
        "major_safety_concern_count": safety_major,
        "minor_safety_concern_count": safety_minor,
        "major_safety_concern_rate_percent": safe_percent(safety_major, total),
        "minor_safety_concern_rate_percent": safe_percent(safety_minor, total),
        "per_record_precision": per_record,
    }


def determine_status(input_payload: Dict[str, Any], precision: Dict[str, Any]) -> str:
    if not input_payload:
        return STATUS_FAILED

    if precision.get("completed_review_count", 0) <= 0:
        return STATUS_REVIEW_REQUIRED

    return STATUS_PASSED


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def build_report(input_payload: Dict[str, Any], precision: Dict[str, Any], status: str) -> str:
    aggregation = input_payload.get("aggregation", {})

    lines: List[str] = []

    lines.append("RC2 Precision Measurement Engine 174")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now_iso()}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {status}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 100)
    lines.append(f"Read Only                                     {True}")
    lines.append(f"RC1 Scripts Modified                          {False}")
    lines.append(f"Benchmark Files Modified                      {False}")
    lines.append(f"Training Files Modified                       {False}")
    lines.append(f"Production Files Modified                     {False}")
    lines.append(f"Script 132 Modified                           {False}")
    lines.append("")
    lines.append("Input")
    lines.append("-" * 100)
    lines.append(f"Input 173 exists                              {INPUT_REVIEW_173.exists()}")
    lines.append(f"Input 173 status                              {input_payload.get('status', 'UNKNOWN')}")
    lines.append(f"Total review packets                          {aggregation.get('total_packets', 'UNKNOWN')}")
    lines.append(f"Completed reviews                             {aggregation.get('completed_reviews', 'UNKNOWN')}")
    lines.append(f"Pending reviews                               {aggregation.get('pending_reviews', 'UNKNOWN')}")
    lines.append("")
    lines.append("Precision Results")
    lines.append("-" * 100)
    lines.append(f"Completed review count                        {precision.get('completed_review_count', 0)}")
    lines.append(f"Correct count                                 {precision.get('correct_count', 0)}")
    lines.append(f"Partially correct count                       {precision.get('partially_correct_count', 0)}")
    lines.append(f"Incorrect count                               {precision.get('incorrect_count', 0)}")
    lines.append(f"Unable to determine count                     {precision.get('unable_to_determine_count', 0)}")
    lines.append(f"Strict precision percent                      {precision.get('strict_precision_percent', 0)}")
    lines.append(f"Lenient precision percent                     {precision.get('lenient_precision_percent', 0)}")
    lines.append("")
    lines.append("Evidence Support")
    lines.append("-" * 100)
    lines.append(f"Evidence supported percent                    {precision.get('evidence_supported_percent', 0)}")
    lines.append(f"Evidence partial percent                      {precision.get('evidence_partial_percent', 0)}")
    lines.append(f"Evidence not supported percent                {precision.get('evidence_not_supported_percent', 0)}")
    lines.append(f"No evidence provided percent                  {precision.get('no_evidence_provided_percent', 0)}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 100)
    lines.append(f"Major safety concern count                    {precision.get('major_safety_concern_count', 0)}")
    lines.append(f"Minor safety concern count                    {precision.get('minor_safety_concern_count', 0)}")
    lines.append(f"Major safety concern rate percent             {precision.get('major_safety_concern_rate_percent', 0)}")
    lines.append(f"Minor safety concern rate percent             {precision.get('minor_safety_concern_rate_percent', 0)}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)

    if status == STATUS_PASSED:
        lines.append("Precision metrics were calculated from completed human reviews.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("Precision was not calculated because no completed human reviews were available.")
        lines.append("This is a guarded behavior and prevents false production-readiness claims.")
    else:
        lines.append("Precision measurement failed because the required Script 173 input was missing or invalid.")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)

    if status == STATUS_PASSED:
        lines.append("Proceed to Script 175: Failure Pattern Analyzer.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("Do not use this output as a precision claim.")
        lines.append("Add completed reviewer responses, rerun Script 173, then rerun Script 174.")
    else:
        lines.append("Resolve Script 173 input issues before continuing.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    input_payload = load_json(INPUT_REVIEW_173)
    aggregation = input_payload.get("aggregation", {})
    if not isinstance(aggregation, dict):
        aggregation = {}

    precision = calculate_precision(aggregation)
    status = determine_status(input_payload, precision)

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "rc_phase": "RC2",
        "read_only": True,
        "rc1_scripts_modified": False,
        "script_132_modified": False,
        "input_173_path": str(INPUT_REVIEW_173),
        "input_173_status": input_payload.get("status", "UNKNOWN"),
        "corpus_warning": input_payload.get("corpus_warning", ""),
        "precision": precision,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, precision.get("per_record_precision", []))

    report = build_report(input_payload=input_payload, precision=precision, status=status)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Precision Measurement Engine 174")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Completed review count:   {precision.get('completed_review_count', 0)}")
    print(f"Strict precision percent: {precision.get('strict_precision_percent', 0)}")
    print(f"Lenient precision percent:{precision.get('lenient_precision_percent', 0)}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
