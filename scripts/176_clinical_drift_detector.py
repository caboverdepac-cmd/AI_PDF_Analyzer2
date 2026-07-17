from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "176_clinical_drift_detector.py"
SCRIPT_NUMBER = 176
MODE = "READ_ONLY_RC2_CLINICAL_DRIFT_DETECTION"

INPUT_PRECISION_174 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "precision_measurement_174.json"
INPUT_FAILURES_175 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "failure_patterns_175.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"
OUTPUT_JSON = OUTPUT_DIR / "clinical_drift_176.json"
OUTPUT_REPORT = OUTPUT_DIR / "176_clinical_drift_detector_report.txt"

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


def determine_status(precision_payload: Dict[str, Any], failure_payload: Dict[str, Any]) -> str:
    if not precision_payload or not failure_payload:
        return STATUS_FAILED

    precision = precision_payload.get("precision", {})
    completed_reviews = precision.get("completed_review_count", 0)

    if completed_reviews <= 0:
        return STATUS_REVIEW_REQUIRED

    if precision_payload.get("status") != STATUS_PASSED:
        return STATUS_REVIEW_REQUIRED

    if failure_payload.get("status") not in {STATUS_PASSED, STATUS_REVIEW_REQUIRED}:
        return STATUS_REVIEW_REQUIRED

    return STATUS_PASSED


def build_drift_payload(
    precision_payload: Dict[str, Any],
    failure_payload: Dict[str, Any],
    status: str,
) -> Dict[str, Any]:
    precision = precision_payload.get("precision", {})
    failure_analysis = failure_payload.get("failure_analysis", {})

    completed_reviews = precision.get("completed_review_count", 0)

    if status != STATUS_PASSED:
        drift_assessment = {
            "drift_assessment_available": False,
            "reason": "Clinical drift cannot be assessed until completed human-reviewed production precision data exists.",
            "completed_review_count": completed_reviews,
            "strict_precision_percent": precision.get("strict_precision_percent", 0),
            "lenient_precision_percent": precision.get("lenient_precision_percent", 0),
            "failure_record_count": failure_analysis.get("failure_record_count", 0),
            "drift_conclusion": "NOT_CALCULATED",
        }
    else:
        drift_assessment = {
            "drift_assessment_available": True,
            "completed_review_count": completed_reviews,
            "strict_precision_percent": precision.get("strict_precision_percent", 0),
            "lenient_precision_percent": precision.get("lenient_precision_percent", 0),
            "failure_record_count": failure_analysis.get("failure_record_count", 0),
            "drift_conclusion": "REVIEW_REQUIRED_FOR_THRESHOLD_COMPARISON",
        }

    return {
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
        "input_174_status": precision_payload.get("status", "UNKNOWN"),
        "input_175_path": str(INPUT_FAILURES_175),
        "input_175_status": failure_payload.get("status", "UNKNOWN"),
        "drift_assessment": drift_assessment,
    }


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def build_report(payload: Dict[str, Any]) -> str:
    drift = payload.get("drift_assessment", {})

    lines: List[str] = []

    lines.append("RC2 Clinical Drift Detector 176")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now_iso()}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {payload.get('status', 'UNKNOWN')}")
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
    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Input 174 exists                              {INPUT_PRECISION_174.exists()}")
    lines.append(f"Input 174 status                              {payload.get('input_174_status', 'UNKNOWN')}")
    lines.append(f"Input 175 exists                              {INPUT_FAILURES_175.exists()}")
    lines.append(f"Input 175 status                              {payload.get('input_175_status', 'UNKNOWN')}")
    lines.append("")
    lines.append("Drift Assessment")
    lines.append("-" * 100)
    lines.append(f"Assessment available                          {drift.get('drift_assessment_available', False)}")
    lines.append(f"Completed review count                        {drift.get('completed_review_count', 0)}")
    lines.append(f"Strict precision percent                      {drift.get('strict_precision_percent', 0)}")
    lines.append(f"Lenient precision percent                     {drift.get('lenient_precision_percent', 0)}")
    lines.append(f"Failure record count                          {drift.get('failure_record_count', 0)}")
    lines.append(f"Drift conclusion                              {drift.get('drift_conclusion', 'UNKNOWN')}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)

    if payload.get("status") == STATUS_PASSED:
        lines.append("Clinical drift inputs are available, but threshold interpretation still requires defined RC2 drift criteria.")
    elif payload.get("status") == STATUS_REVIEW_REQUIRED:
        lines.append("Clinical drift was not calculated because completed human-reviewed production metrics are not available.")
        lines.append("This is the correct guarded behavior.")
    else:
        lines.append("Clinical drift detection failed because required inputs are missing or invalid.")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)
    lines.append("Pause RC2 metric-based evaluation until completed human reviews or true production outputs are available.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    precision_payload = load_json(INPUT_PRECISION_174)
    failure_payload = load_json(INPUT_FAILURES_175)

    status = determine_status(precision_payload, failure_payload)

    output_payload = build_drift_payload(
        precision_payload=precision_payload,
        failure_payload=failure_payload,
        status=status,
    )

    write_json(OUTPUT_JSON, output_payload)

    report = build_report(output_payload)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Clinical Drift Detector 176")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Drift conclusion: {output_payload['drift_assessment']['drift_conclusion']}")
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
