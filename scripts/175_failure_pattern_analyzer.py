from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "175_failure_pattern_analyzer.py"
SCRIPT_NUMBER = 175
MODE = "READ_ONLY_RC2_FAILURE_PATTERN_ANALYSIS"

INPUT_PRECISION_174 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "precision_measurement_174.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"
OUTPUT_JSON = OUTPUT_DIR / "failure_patterns_175.json"
OUTPUT_JSONL = OUTPUT_DIR / "failure_patterns_175.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "175_failure_pattern_analyzer_report.txt"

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


def analyze_failures(precision_payload: Dict[str, Any]) -> Dict[str, Any]:
    precision = precision_payload.get("precision", {})
    records = precision.get("per_record_precision", [])

    if not isinstance(records, list):
        records = []

    failure_records: List[Dict[str, Any]] = []
    category_counter: Counter[str] = Counter()
    failure_type_counter: Counter[str] = Counter()
    safety_counter: Counter[str] = Counter()
    evidence_counter: Counter[str] = Counter()

    for record in records:
        overall = normalize(record.get("overall_correctness"))
        evidence = normalize(record.get("evidence_support"))
        safety = normalize(record.get("clinical_safety"))
        category = record.get("category", "UNKNOWN") or "UNKNOWN"

        is_failure = overall in {"INCORRECT", "PARTIALLY_CORRECT", "UNABLE_TO_DETERMINE"}

        if not is_failure:
            continue

        failure_type = overall or "UNKNOWN_FAILURE_TYPE"

        category_counter[category] += 1
        failure_type_counter[failure_type] += 1
        evidence_counter[evidence or "UNKNOWN_EVIDENCE_STATUS"] += 1
        safety_counter[safety or "UNKNOWN_SAFETY_STATUS"] += 1

        failure_records.append(
            {
                "review_packet_id": record.get("review_packet_id"),
                "category": category,
                "failure_type": failure_type,
                "evidence_support": evidence,
                "clinical_safety": safety,
            }
        )

    return {
        "records_available_for_failure_analysis": len(records),
        "failure_record_count": len(failure_records),
        "failure_records": failure_records,
        "failures_by_category": dict(category_counter.most_common()),
        "failures_by_type": dict(failure_type_counter.most_common()),
        "failures_by_evidence_support": dict(evidence_counter.most_common()),
        "failures_by_safety_status": dict(safety_counter.most_common()),
    }


def determine_status(input_payload: Dict[str, Any], analysis: Dict[str, Any]) -> str:
    if not input_payload:
        return STATUS_FAILED

    if input_payload.get("status") == STATUS_REVIEW_REQUIRED:
        return STATUS_REVIEW_REQUIRED

    if analysis.get("records_available_for_failure_analysis", 0) <= 0:
        return STATUS_REVIEW_REQUIRED

    return STATUS_PASSED


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def build_report(input_payload: Dict[str, Any], analysis: Dict[str, Any], status: str) -> str:
    precision = input_payload.get("precision", {})

    lines: List[str] = []

    lines.append("RC2 Failure Pattern Analyzer 175")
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
    lines.append(f"Input 174 exists                              {INPUT_PRECISION_174.exists()}")
    lines.append(f"Input 174 status                              {input_payload.get('status', 'UNKNOWN')}")
    lines.append(f"Completed review count                        {precision.get('completed_review_count', 0)}")
    lines.append("")
    lines.append("Failure Analysis Summary")
    lines.append("-" * 100)
    lines.append(f"Records available for failure analysis         {analysis.get('records_available_for_failure_analysis', 0)}")
    lines.append(f"Failure records detected                       {analysis.get('failure_record_count', 0)}")
    lines.append("")
    lines.append("Failures By Category")
    lines.append("-" * 100)

    if analysis.get("failures_by_category"):
        for key, count in analysis.get("failures_by_category", {}).items():
            lines.append(f"{key:45} {count}")
    else:
        lines.append("NO_FAILURE_RECORDS_AVAILABLE")

    lines.append("")
    lines.append("Failures By Type")
    lines.append("-" * 100)

    if analysis.get("failures_by_type"):
        for key, count in analysis.get("failures_by_type", {}).items():
            lines.append(f"{key:45} {count}")
    else:
        lines.append("NO_FAILURE_RECORDS_AVAILABLE")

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
        lines.append("Failure patterns were analyzed from completed human-reviewed records.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("Failure pattern analysis is guarded because completed human review data is not yet available.")
        lines.append("This prevents generating misleading failure-pattern conclusions from unreviewed packets.")
    else:
        lines.append("Failure pattern analysis failed because the required Script 174 input was missing or invalid.")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)

    if status == STATUS_PASSED:
        lines.append("Proceed to Script 176: Clinical Drift Detector.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("Pause metric-based RC2 evaluation until completed reviewer responses exist.")
        lines.append("After reviews are entered, rerun Scripts 173, 174, and 175.")
    else:
        lines.append("Resolve Script 174 input issues before continuing.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    input_payload = load_json(INPUT_PRECISION_174)
    analysis = analyze_failures(input_payload)
    status = determine_status(input_payload, analysis)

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
        "input_174_path": str(INPUT_PRECISION_174),
        "input_174_status": input_payload.get("status", "UNKNOWN"),
        "failure_analysis": analysis,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, analysis.get("failure_records", []))

    report = build_report(input_payload=input_payload, analysis=analysis, status=status)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Failure Pattern Analyzer 175")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Records available for failure analysis: {analysis.get('records_available_for_failure_analysis', 0)}")
    print(f"Failure records detected:              {analysis.get('failure_record_count', 0)}")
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
