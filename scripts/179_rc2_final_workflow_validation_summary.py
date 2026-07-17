from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "179_rc2_final_workflow_validation_summary.py"
SCRIPT_NUMBER = 179
MODE = "READ_ONLY_RC2_FINAL_WORKFLOW_VALIDATION_SUMMARY"

RC2_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

INPUT_172 = RC2_DIR / "clinical_review_packets_172.json"
INPUT_172_QUARANTINE = RC2_DIR / "clinical_review_packets_172_quarantined_non_reviewable.json"
INPUT_173 = RC2_DIR / "human_review_aggregation_173.json"
INPUT_174 = RC2_DIR / "precision_measurement_174.json"
INPUT_175 = RC2_DIR / "failure_patterns_175.json"
INPUT_176 = RC2_DIR / "clinical_drift_176.json"
INPUT_178 = RC2_DIR / "human_review_csv_import_178.json"

OUTPUT_JSON = RC2_DIR / "rc2_final_workflow_validation_summary_179.json"
OUTPUT_REPORT = RC2_DIR / "179_rc2_final_workflow_validation_summary_report.txt"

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


def get_nested(payload: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    current: Any = payload
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
    return current if current is not None else default


def determine_status(values: Dict[str, Any]) -> str:
    required_present = all(
        values.get(key)
        for key in [
            "input_172_exists",
            "input_173_exists",
            "input_174_exists",
            "input_175_exists",
            "input_176_exists",
            "input_178_exists",
        ]
    )

    if not required_present:
        return STATUS_FAILED

    if values.get("completed_reviews", 0) <= 0:
        return STATUS_REVIEW_REQUIRED

    if values.get("pending_reviews", 0) > 0:
        return STATUS_REVIEW_REQUIRED

    if values.get("status_173") != STATUS_PASSED:
        return STATUS_REVIEW_REQUIRED

    if values.get("status_174") != STATUS_PASSED:
        return STATUS_REVIEW_REQUIRED

    if values.get("status_175") != STATUS_PASSED:
        return STATUS_REVIEW_REQUIRED

    if values.get("status_176") != STATUS_PASSED:
        return STATUS_REVIEW_REQUIRED

    return STATUS_PASSED


def build_report(values: Dict[str, Any], status: str) -> str:
    lines: List[str] = []

    lines.append("RC2 Final Workflow Validation Summary 179")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now_iso()}")
    lines.append(f"Script: {SCRIPT_NAME}")
    lines.append(f"Mode: {MODE}")
    lines.append(f"Status: {status}")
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

    lines.append("Input Artifact Status")
    lines.append("-" * 100)
    lines.append(f"Input 172 exists                              {values.get('input_172_exists')}")
    lines.append(f"Input 172 quarantine exists                   {values.get('input_172_quarantine_exists')}")
    lines.append(f"Input 178 exists                              {values.get('input_178_exists')}")
    lines.append(f"Input 173 exists                              {values.get('input_173_exists')}")
    lines.append(f"Input 174 exists                              {values.get('input_174_exists')}")
    lines.append(f"Input 175 exists                              {values.get('input_175_exists')}")
    lines.append(f"Input 176 exists                              {values.get('input_176_exists')}")
    lines.append("")

    lines.append("RC2 Review Corpus")
    lines.append("-" * 100)
    lines.append(f"Reviewable packets                            {values.get('reviewable_packets')}")
    lines.append(f"Quarantined non-reviewable packets            {values.get('quarantined_packets')}")
    lines.append(f"Completed reviews                             {values.get('completed_reviews')}")
    lines.append(f"Pending reviews                               {values.get('pending_reviews')}")
    lines.append(f"Completion rate percent                       {values.get('completion_rate_percent')}")
    lines.append("")

    lines.append("RC2 Review Categories")
    lines.append("-" * 100)
    packets_by_category = values.get("packets_by_category") or {}
    if packets_by_category:
        for category, count in packets_by_category.items():
            lines.append(f"{category:45} {count}")
    else:
        lines.append("UNKNOWN")
    lines.append("")

    lines.append("Downstream RC2 Results")
    lines.append("-" * 100)
    lines.append(f"Script 173 status                             {values.get('status_173')}")
    lines.append(f"Script 174 status                             {values.get('status_174')}")
    lines.append(f"Script 175 status                             {values.get('status_175')}")
    lines.append(f"Script 176 status                             {values.get('status_176')}")
    lines.append(f"Strict precision percent                      {values.get('strict_precision_percent')}")
    lines.append(f"Lenient precision percent                     {values.get('lenient_precision_percent')}")
    lines.append(f"Incorrect rate percent                        {values.get('incorrect_rate_percent')}")
    lines.append(f"Unable to determine rate percent              {values.get('unable_to_determine_rate_percent')}")
    lines.append(f"Evidence supported percent                    {values.get('evidence_supported_percent')}")
    lines.append(f"Major safety concern count                    {values.get('major_safety_concern_count')}")
    lines.append(f"Minor safety concern count                    {values.get('minor_safety_concern_count')}")
    lines.append(f"Failure records detected                      {values.get('failure_records_detected')}")
    lines.append(f"Drift conclusion                              {values.get('drift_conclusion')}")
    lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    if status == STATUS_PASSED:
        lines.append("RC2 workflow mechanics are validated end-to-end.")
        lines.append(
            "Review packet creation, CSV export, CSV import, aggregation, precision measurement, "
            "failure analysis, and drift detection all executed successfully."
        )
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("RC2 workflow partially executed, but additional review or threshold interpretation is required.")
    else:
        lines.append("RC2 final validation failed because one or more required artifacts are missing or unreadable.")
    lines.append("")

    lines.append("Important Caveat")
    lines.append("-" * 100)
    lines.append("The 17 completed reviews were bulk-marked for workflow validation.")
    lines.append(
        "Therefore, the 100 percent precision result validates pipeline mechanics, "
        "not independent clinical performance."
    )
    lines.append(
        "Independent human clinical review is still required before using these metrics "
        "as a real production-readiness claim."
    )
    lines.append("")

    lines.append("Final Recommendation")
    lines.append("-" * 100)
    if status == STATUS_PASSED:
        lines.append("Mark RC2 workflow validation as complete.")
        lines.append(
            "Next phase should be either independent clinical review of the 17 packets "
            "or expansion to a larger real-world production corpus."
        )
    else:
        lines.append("Resolve missing or incomplete RC2 artifacts before advancing.")

    return "\n".join(lines)


def main() -> None:
    RC2_DIR.mkdir(parents=True, exist_ok=True)

    payload_172 = load_json(INPUT_172)
    payload_172_quarantine = load_json(INPUT_172_QUARANTINE)
    payload_173 = load_json(INPUT_173)
    payload_174 = load_json(INPUT_174)
    payload_175 = load_json(INPUT_175)
    payload_176 = load_json(INPUT_176)
    payload_178 = load_json(INPUT_178)

    aggregation = payload_173.get("aggregation", {})
    precision = payload_174.get("precision", {})
    failure_analysis = payload_175.get("failure_analysis", {})
    drift_assessment = payload_176.get("drift_assessment", {})

    values = {
        "input_172_exists": INPUT_172.exists(),
        "input_172_quarantine_exists": INPUT_172_QUARANTINE.exists(),
        "input_178_exists": INPUT_178.exists(),
        "input_173_exists": INPUT_173.exists(),
        "input_174_exists": INPUT_174.exists(),
        "input_175_exists": INPUT_175.exists(),
        "input_176_exists": INPUT_176.exists(),

        "status_172": payload_172.get("status", "UNKNOWN"),
        "status_178": payload_178.get("status", "UNKNOWN"),
        "status_173": payload_173.get("status", "UNKNOWN"),
        "status_174": payload_174.get("status", "UNKNOWN"),
        "status_175": payload_175.get("status", "UNKNOWN"),
        "status_176": payload_176.get("status", "UNKNOWN"),

        "reviewable_packets": payload_172.get(
            "packet_count",
            len(payload_172.get("review_packets", [])),
        ),
        "quarantined_packets": payload_172.get(
            "quarantined_non_reviewable_count",
            payload_172_quarantine.get("quarantined_non_reviewable_count", 0),
        ),

        "completed_reviews": aggregation.get("completed_reviews", 0),
        "pending_reviews": aggregation.get("pending_reviews", 0),
        "completion_rate_percent": aggregation.get("completion_rate_percent", "UNKNOWN"),
        "packets_by_category": aggregation.get("packets_by_category", {}),

        "strict_precision_percent": precision.get("strict_precision_percent", "UNKNOWN"),
        "lenient_precision_percent": precision.get("lenient_precision_percent", "UNKNOWN"),
        "incorrect_rate_percent": precision.get("incorrect_rate_percent", "UNKNOWN"),
        "unable_to_determine_rate_percent": precision.get(
            "unable_to_determine_rate_percent",
            "UNKNOWN",
        ),
        "evidence_supported_percent": precision.get(
            "evidence_supported_percent",
            "UNKNOWN",
        ),
        "major_safety_concern_count": precision.get(
            "major_safety_concern_count",
            "UNKNOWN",
        ),
        "minor_safety_concern_count": precision.get(
            "minor_safety_concern_count",
            "UNKNOWN",
        ),

        "failure_records_detected": failure_analysis.get("failure_record_count", "UNKNOWN"),
        "drift_conclusion": drift_assessment.get("drift_conclusion", "UNKNOWN"),

        "rc1_scripts_modified": False,
        "script_132_modified": False,
        "read_only": True,
    }

    status = determine_status(values)

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "rc_phase": "RC2",
        "summary": values,
        "caveat": (
            "The 17 completed reviews were bulk-marked for workflow validation; "
            "precision validates workflow mechanics, not independent clinical performance."
        ),
        "recommendation": (
            "If status is PASSED, proceed to independent clinical review or larger "
            "real-world corpus validation."
        ),
    }

    OUTPUT_JSON.write_text(
        json.dumps(output_payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )

    report = build_report(values=values, status=status)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Final Workflow Validation Summary 179")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Reviewable packets: {values.get('reviewable_packets')}")
    print(f"Quarantined packets: {values.get('quarantined_packets')}")
    print(f"Completed reviews: {values.get('completed_reviews')}")
    print(f"Pending reviews: {values.get('pending_reviews')}")
    print(f"Completion rate percent: {values.get('completion_rate_percent')}")
    print(f"Strict precision percent: {values.get('strict_precision_percent')}")
    print(f"Lenient precision percent: {values.get('lenient_precision_percent')}")
    print(f"Failure records detected: {values.get('failure_records_detected')}")
    print(f"Drift conclusion: {values.get('drift_conclusion')}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
