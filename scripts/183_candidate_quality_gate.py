from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "183_candidate_quality_gate.py"
SCRIPT_NUMBER = 183
MODE = "READ_ONLY_PHASE_8_TRAINING_CANDIDATE_QUALITY_GATE"

RC2_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

INPUT_182 = RC2_DIR / "training_candidates_182.json"

OUTPUT_JSON = RC2_DIR / "candidate_quality_gate_183.json"
OUTPUT_JSONL = RC2_DIR / "candidate_quality_gate_183.jsonl"
OUTPUT_REPORT = RC2_DIR / "183_candidate_quality_gate_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"

DECISION_STAGE_FOR_HUMAN_VALIDATION = "STAGED_FOR_HUMAN_VALIDATION"
DECISION_REJECT_QUARANTINE_ONLY = "REJECTED_QUARANTINE_ONLY"
DECISION_REJECT_DRIFT_ONLY = "REJECTED_DRIFT_ONLY"
DECISION_REJECT_FAILURE_UNCORRECTED = "REJECTED_FAILURE_UNCORRECTED"
DECISION_REJECT_MISSING_CONTEXT = "REJECTED_MISSING_CONTEXT"
DECISION_REJECT_MISSING_EVIDENCE = "REJECTED_MISSING_EVIDENCE"
DECISION_BLOCKED = "BLOCKED_PENDING_INDEPENDENT_CLINICAL_VALIDATION"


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


def has_meaningful_text(value: Any, min_len: int = 20) -> bool:
    return len(safe_text(value).strip()) >= min_len


def quality_decision(candidate: Dict[str, Any]) -> Dict[str, Any]:
    candidate_type = safe_text(candidate.get("candidate_type"))
    clinical_context = safe_text(candidate.get("clinical_context"))
    evidence = safe_text(candidate.get("evidence"))
    expected_output = safe_text(candidate.get("draft_expected_output"))

    if candidate_type == "QUARANTINE_IMPROVEMENT_EXAMPLE":
        return {
            "quality_gate_decision": DECISION_REJECT_QUARANTINE_ONLY,
            "quality_gate_reason": "Quarantine examples are useful for extraction/reviewability improvement but are not training candidates.",
            "requires_human_validation": False,
        }

    if candidate_type == "DRIFT_REVIEW_EXAMPLE":
        return {
            "quality_gate_decision": DECISION_REJECT_DRIFT_ONLY,
            "quality_gate_reason": "Drift records require threshold policy review, not training-candidate staging.",
            "requires_human_validation": False,
        }

    if candidate_type == "FAILURE_DERIVED_EXAMPLE":
        return {
            "quality_gate_decision": DECISION_REJECT_FAILURE_UNCORRECTED,
            "quality_gate_reason": "Failure-derived candidate lacks independently corrected clinical output.",
            "requires_human_validation": True,
        }

    if not has_meaningful_text(clinical_context):
        return {
            "quality_gate_decision": DECISION_REJECT_MISSING_CONTEXT,
            "quality_gate_reason": "Candidate lacks sufficient clinical context.",
            "requires_human_validation": True,
        }

    if not has_meaningful_text(evidence):
        return {
            "quality_gate_decision": DECISION_REJECT_MISSING_EVIDENCE,
            "quality_gate_reason": "Candidate lacks sufficient evidence.",
            "requires_human_validation": True,
        }

    if not has_meaningful_text(expected_output):
        return {
            "quality_gate_decision": DECISION_REJECT_MISSING_EVIDENCE,
            "quality_gate_reason": "Candidate lacks a usable draft expected output.",
            "requires_human_validation": True,
        }

    return {
        "quality_gate_decision": DECISION_STAGE_FOR_HUMAN_VALIDATION,
        "quality_gate_reason": (
            "Candidate has context, evidence, and draft output. It may be staged for later independent "
            "clinical validation but remains blocked from training."
        ),
        "requires_human_validation": True,
    }


def evaluate_candidate(candidate: Dict[str, Any], index: int) -> Dict[str, Any]:
    decision = quality_decision(candidate)

    return {
        "quality_gate_record_id": f"QG183-{index:04d}",
        "training_candidate_id": safe_text(candidate.get("training_candidate_id")),
        "source_continuous_learning_candidate_id": safe_text(candidate.get("source_continuous_learning_candidate_id")),
        "source_review_packet_id": safe_text(candidate.get("source_review_packet_id")),
        "candidate_type": safe_text(candidate.get("candidate_type")),
        "category": safe_text(candidate.get("category")),
        "quality_gate_decision": decision["quality_gate_decision"],
        "quality_gate_reason": decision["quality_gate_reason"],
        "requires_human_validation": decision["requires_human_validation"],
        "eligible_for_training": False,
        "training_status": DECISION_BLOCKED,
        "clinical_context_present": has_meaningful_text(candidate.get("clinical_context")),
        "evidence_present": has_meaningful_text(candidate.get("evidence")),
        "draft_expected_output_present": has_meaningful_text(candidate.get("draft_expected_output")),
        "safety_note": (
            "Quality gate does not approve direct training. All records remain blocked until independent "
            "clinical validation and later staging approval."
        ),
    }


def build_report(payload: Dict[str, Any]) -> str:
    summary = payload["summary"]
    safety = payload["safety"]

    lines: List[str] = []
    lines.append("Candidate Quality Gate 183")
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
    lines.append("Summary")
    lines.append("-" * 100)
    for key, value in summary.items():
        lines.append(f"{key:45} {value}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    return "\n".join(lines)


def main() -> None:
    payload_182 = load_json(INPUT_182)

    if not isinstance(payload_182, dict):
        input_loaded = False
        input_status = "MISSING_OR_INVALID"
        training_candidates: List[Dict[str, Any]] = []
    else:
        input_loaded = True
        input_status = safe_text(payload_182.get("status", "UNKNOWN"))
        raw_candidates = payload_182.get("training_candidates", [])
        training_candidates = [c for c in raw_candidates if isinstance(c, dict)]

    quality_records = [
        evaluate_candidate(candidate, index)
        for index, candidate in enumerate(training_candidates, start=1)
    ]

    def count_decision(decision: str) -> int:
        return len([r for r in quality_records if r["quality_gate_decision"] == decision])

    summary = {
        "input_182_exists": input_loaded,
        "input_182_status": input_status,
        "training_candidates_loaded": len(training_candidates),
        "quality_records_generated": len(quality_records),
        "staged_for_human_validation": count_decision(DECISION_STAGE_FOR_HUMAN_VALIDATION),
        "rejected_quarantine_only": count_decision(DECISION_REJECT_QUARANTINE_ONLY),
        "rejected_drift_only": count_decision(DECISION_REJECT_DRIFT_ONLY),
        "rejected_failure_uncorrected": count_decision(DECISION_REJECT_FAILURE_UNCORRECTED),
        "rejected_missing_context": count_decision(DECISION_REJECT_MISSING_CONTEXT),
        "rejected_missing_evidence": count_decision(DECISION_REJECT_MISSING_EVIDENCE),
        "eligible_for_direct_training": 0,
        "blocked_pending_independent_clinical_validation": len(quality_records),
    }

    if not input_loaded:
        status = STATUS_FAILED
    elif not quality_records:
        status = STATUS_REVIEW_REQUIRED
    else:
        status = STATUS_REVIEW_REQUIRED

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "phase": "Phase 8 - Continuous Learning",
        "summary": summary,
        "quality_gate_records": quality_records,
        "safety": {
            "read_only": True,
            "rc1_artifacts_modified": False,
            "script_132_modified": False,
            "training_files_modified": False,
            "benchmark_files_modified": False,
            "production_files_modified": False,
        },
    }

    OUTPUT_JSON.write_text(json.dumps(output_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    with OUTPUT_JSONL.open("w", encoding="utf-8") as handle:
        for record in quality_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    OUTPUT_REPORT.write_text(build_report(output_payload), encoding="utf-8")

    print("")
    print("Candidate Quality Gate 183")
    print("=" * 80)
    print(f"Status: {status}")
    print("Phase: Phase 8 - Continuous Learning")
    print(f"Training candidates loaded: {len(training_candidates)}")
    print(f"Quality records generated: {len(quality_records)}")
    print(f"Staged for human validation: {summary['staged_for_human_validation']}")
    print(f"Rejected quarantine only: {summary['rejected_quarantine_only']}")
    print(f"Rejected drift only: {summary['rejected_drift_only']}")
    print(f"Eligible for direct training: 0")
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
