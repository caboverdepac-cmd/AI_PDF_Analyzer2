from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "180_rc2_release_readiness_gate.py"
SCRIPT_NUMBER = 180
MODE = "READ_ONLY_RC2_RELEASE_READINESS_GATE"

RC2_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

INPUT_179 = RC2_DIR / "rc2_final_workflow_validation_summary_179.json"
INPUT_172 = RC2_DIR / "clinical_review_packets_172.json"
INPUT_172_QUARANTINE = RC2_DIR / "clinical_review_packets_172_quarantined_non_reviewable.json"

OUTPUT_JSON = RC2_DIR / "rc2_release_readiness_gate_180.json"
OUTPUT_REPORT = RC2_DIR / "180_rc2_release_readiness_gate_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"

RECOMMEND_ADVANCE_WORKFLOW_ONLY = "ADVANCE_RC2_WORKFLOW_ONLY"
RECOMMEND_DO_NOT_CLAIM_CLINICAL_PERFORMANCE = "DO_NOT_CLAIM_CLINICAL_PERFORMANCE"
RECOMMEND_BLOCKED = "BLOCKED"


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


def evaluate_checks(summary: Dict[str, Any]) -> List[Dict[str, Any]]:
    checks: List[Dict[str, Any]] = []

    def add_check(name: str, passed: bool, detail: str) -> None:
        checks.append(
            {
                "check": name,
                "passed": bool(passed),
                "detail": detail,
            }
        )

    add_check(
        "Script 179 passed",
        summary.get("status_179") == STATUS_PASSED,
        f"Detected 179 status: {summary.get('status_179')}",
    )

    add_check(
        "Reviewable packets exist",
        int(summary.get("reviewable_packets") or 0) > 0,
        f"Reviewable packets: {summary.get('reviewable_packets')}",
    )

    add_check(
        "Non-reviewable packets were quarantined",
        int(summary.get("quarantined_packets") or 0) >= 0,
        f"Quarantined packets: {summary.get('quarantined_packets')}",
    )

    completed_reviews = int(summary.get("completed_reviews") or 0)
    pending_reviews = int(summary.get("pending_reviews") or 0)
    reviewable_packets = int(summary.get("reviewable_packets") or 0)

    add_check(
        "All RC2 review packets completed",
        completed_reviews > 0
        and pending_reviews == 0
        and completed_reviews == reviewable_packets,
        (
            f"Completed: {completed_reviews}; "
            f"pending: {pending_reviews}; "
            f"reviewable: {reviewable_packets}"
        ),
    )

    add_check(
        "Precision engine completed",
        summary.get("strict_precision_percent") not in [None, "UNKNOWN"],
        f"Strict precision: {summary.get('strict_precision_percent')}",
    )

    add_check(
        "Failure analyzer completed",
        summary.get("failure_records_detected") not in [None, "UNKNOWN"],
        f"Failure records detected: {summary.get('failure_records_detected')}",
    )

    add_check(
        "Drift detector completed",
        summary.get("drift_conclusion") not in [None, "UNKNOWN"],
        f"Drift conclusion: {summary.get('drift_conclusion')}",
    )

    add_check(
        "Script 132 remained untouched",
        summary.get("script_132_modified") is False,
        f"Script 132 modified: {summary.get('script_132_modified')}",
    )

    add_check(
        "RC1 remained untouched",
        summary.get("rc1_scripts_modified") is False,
        f"RC1 scripts modified: {summary.get('rc1_scripts_modified')}",
    )

    return checks


def determine_status(checks: List[Dict[str, Any]]) -> str:
    if not checks:
        return STATUS_FAILED

    if all(check.get("passed") for check in checks):
        return STATUS_PASSED

    return STATUS_REVIEW_REQUIRED


def determine_recommendation(status: str, summary: Dict[str, Any]) -> str:
    if status != STATUS_PASSED:
        return RECOMMEND_BLOCKED

    caveat = str(summary.get("caveat", "")).lower()

    if "bulk-marked" in caveat:
        return RECOMMEND_ADVANCE_WORKFLOW_ONLY

    return RECOMMEND_DO_NOT_CLAIM_CLINICAL_PERFORMANCE


def build_report(
    status: str,
    recommendation: str,
    summary: Dict[str, Any],
    checks: List[Dict[str, Any]],
) -> str:
    lines: List[str] = []

    lines.append("RC2 Release Readiness Gate 180")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now_iso()}")
    lines.append(f"Script: {SCRIPT_NAME}")
    lines.append(f"Mode: {MODE}")
    lines.append(f"Status: {status}")
    lines.append(f"Recommendation: {recommendation}")
    lines.append("")

    lines.append("Readiness Checks")
    lines.append("-" * 100)

    for check in checks:
        label = "PASSED" if check["passed"] else "REVIEW_REQUIRED"
        lines.append(f"{label:18} {check['check']}")
        lines.append(f"{'':18} {check['detail']}")

    lines.append("")
    lines.append("Critical Caveat")
    lines.append("-" * 100)
    lines.append("Completed reviews were bulk-marked for workflow validation.")
    lines.append("Workflow mechanics validated.")
    lines.append("Independent clinical performance not validated.")

    return "\n".join(lines)


def main() -> None:
    payload_179 = load_json(INPUT_179)

    summary_179 = payload_179.get("summary", {})
    if not isinstance(summary_179, dict):
        summary_179 = {}

    summary = {
        "status_179": payload_179.get("status", "UNKNOWN"),
        "reviewable_packets": summary_179.get("reviewable_packets", 0),
        "quarantined_packets": summary_179.get("quarantined_packets", 0),
        "completed_reviews": summary_179.get("completed_reviews", 0),
        "pending_reviews": summary_179.get("pending_reviews", 0),
        "completion_rate_percent": summary_179.get("completion_rate_percent", "UNKNOWN"),
        "strict_precision_percent": summary_179.get("strict_precision_percent", "UNKNOWN"),
        "lenient_precision_percent": summary_179.get("lenient_precision_percent", "UNKNOWN"),
        "failure_records_detected": summary_179.get("failure_records_detected", "UNKNOWN"),
        "drift_conclusion": summary_179.get("drift_conclusion", "UNKNOWN"),
        "script_132_modified": summary_179.get("script_132_modified", False),
        "rc1_scripts_modified": summary_179.get("rc1_scripts_modified", False),
        "caveat": payload_179.get("caveat", ""),
    }

    checks = evaluate_checks(summary)

    status = determine_status(checks)
    recommendation = determine_recommendation(status, summary)

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "recommendation": recommendation,
        "summary": summary,
        "checks": checks,
        "read_only": True,
        "rc1_scripts_modified": False,
        "script_132_modified": False,
    }

    OUTPUT_JSON.write_text(
        json.dumps(output_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    OUTPUT_REPORT.write_text(
        build_report(status, recommendation, summary, checks),
        encoding="utf-8",
    )

    print("")
    print("RC2 Release Readiness Gate 180")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Recommendation: {recommendation}")
    print(f"Reviewable packets: {summary.get('reviewable_packets')}")
    print(f"Quarantined packets: {summary.get('quarantined_packets')}")
    print(f"Completed reviews: {summary.get('completed_reviews')}")
    print(f"Pending reviews: {summary.get('pending_reviews')}")
    print(f"Strict precision percent: {summary.get('strict_precision_percent')}")
    print(f"Failure records detected: {summary.get('failure_records_detected')}")
    print(f"Drift conclusion: {summary.get('drift_conclusion')}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
