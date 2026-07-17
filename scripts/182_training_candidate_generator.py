from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "182_training_candidate_generator.py"
SCRIPT_NUMBER = 182
MODE = "READ_ONLY_PHASE_8_TRAINING_CANDIDATE_GENERATION"

RC2_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

INPUT_181 = RC2_DIR / "continuous_learning_candidates_181.json"

OUTPUT_JSON = RC2_DIR / "training_candidates_182.json"
OUTPUT_JSONL = RC2_DIR / "training_candidates_182.jsonl"
OUTPUT_REPORT = RC2_DIR / "182_training_candidate_generator_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"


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


def make_training_candidate_id(number: int) -> str:
    return f"TC182-{number:04d}"


def build_instruction(candidate: Dict[str, Any]) -> str:
    ctype = safe_text(candidate.get("candidate_type"))

    if ctype == "POSITIVE_REVIEWED_EXAMPLE":
        return (
            "Using the clinical context and evidence, identify the supported clinical gap category "
            "and produce an evidence-grounded answer."
        )

    if ctype == "QUARANTINE_IMPROVEMENT_EXAMPLE":
        return (
            "Review why this packet was quarantined and determine what extraction or reviewability "
            "logic would need improvement."
        )

    if ctype == "DRIFT_REVIEW_EXAMPLE":
        return (
            "Review the drift finding and determine whether threshold criteria or additional validation "
            "data are needed."
        )

    if ctype == "FAILURE_DERIVED_EXAMPLE":
        return (
            "Review the failure pattern and create a corrected answer only after human clinical validation."
        )

    return "Review this continuous-learning candidate and determine whether it can become a training asset."


def build_expected_output(candidate: Dict[str, Any]) -> str:
    ctype = safe_text(candidate.get("candidate_type"))

    if ctype == "POSITIVE_REVIEWED_EXAMPLE":
        return safe_text(candidate.get("extracted_answer"))

    if ctype == "QUARANTINE_IMPROVEMENT_EXAMPLE":
        return (
            "Not a direct training answer. Use this record to improve reviewability, extraction, "
            "or candidate-selection logic."
        )

    if ctype == "DRIFT_REVIEW_EXAMPLE":
        return (
            "Not a direct training answer. Drift threshold comparison and human review are required."
        )

    if ctype == "FAILURE_DERIVED_EXAMPLE":
        return (
            "Corrected output must be supplied by human clinical review before this becomes a training example."
        )

    return ""


def convert_candidate(candidate: Dict[str, Any], number: int) -> Dict[str, Any]:
    source_id = safe_text(candidate.get("continuous_learning_candidate_id"))
    ctype = safe_text(candidate.get("candidate_type"))

    return {
        "training_candidate_id": make_training_candidate_id(number),
        "source_continuous_learning_candidate_id": source_id,
        "source_review_packet_id": safe_text(candidate.get("source_review_packet_id")),
        "candidate_type": ctype,
        "category": safe_text(candidate.get("category")),
        "source_file": safe_text(candidate.get("source_file")),
        "instruction": build_instruction(candidate),
        "clinical_context": safe_text(candidate.get("clinical_context")),
        "evidence": safe_text(candidate.get("evidence")),
        "draft_expected_output": build_expected_output(candidate),
        "training_status": "BLOCKED_PENDING_INDEPENDENT_CLINICAL_VALIDATION",
        "eligible_for_training": False,
        "eligibility_reason": safe_text(
            candidate.get("training_eligibility", {}).get(
                "eligibility_reason",
                "Requires human review before training use.",
            )
        ),
        "phase_8_use": safe_text(candidate.get("phase_8_use")),
        "safety_note": (
            "Generated as a draft training candidate only. Do not merge into training data "
            "until independent clinical validation and quality gating are complete."
        ),
    }


def build_report(payload: Dict[str, Any]) -> str:
    summary = payload["summary"]
    safety = payload["safety"]

    lines: List[str] = []
    lines.append("Training Candidate Generator 182")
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
    payload_181 = load_json(INPUT_181)

    if not isinstance(payload_181, dict):
        candidates_181: List[Dict[str, Any]] = []
        input_loaded = False
        input_status = "MISSING_OR_INVALID"
    else:
        raw_candidates = payload_181.get("candidates", [])
        candidates_181 = [c for c in raw_candidates if isinstance(c, dict)]
        input_loaded = True
        input_status = safe_text(payload_181.get("status", "UNKNOWN"))

    training_candidates: List[Dict[str, Any]] = []

    for index, candidate in enumerate(candidates_181, start=1):
        training_candidates.append(convert_candidate(candidate, index))

    blocked_count = len(
        [
            c
            for c in training_candidates
            if c.get("training_status") == "BLOCKED_PENDING_INDEPENDENT_CLINICAL_VALIDATION"
        ]
    )

    type_counts: Dict[str, int] = {}
    for candidate in training_candidates:
        ctype = safe_text(candidate.get("candidate_type"))
        type_counts[ctype] = type_counts.get(ctype, 0) + 1

    if not input_loaded:
        status = STATUS_FAILED
    elif not training_candidates:
        status = STATUS_REVIEW_REQUIRED
    else:
        status = STATUS_REVIEW_REQUIRED

    summary = {
        "input_181_exists": input_loaded,
        "input_181_status": input_status,
        "source_candidates_loaded": len(candidates_181),
        "training_candidates_generated": len(training_candidates),
        "blocked_pending_independent_clinical_validation": blocked_count,
        "eligible_for_direct_training": 0,
        "positive_reviewed_examples": type_counts.get("POSITIVE_REVIEWED_EXAMPLE", 0),
        "failure_derived_examples": type_counts.get("FAILURE_DERIVED_EXAMPLE", 0),
        "drift_review_examples": type_counts.get("DRIFT_REVIEW_EXAMPLE", 0),
        "quarantine_improvement_examples": type_counts.get("QUARANTINE_IMPROVEMENT_EXAMPLE", 0),
    }

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "phase": "Phase 8 - Continuous Learning",
        "summary": summary,
        "training_candidates": training_candidates,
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
        for candidate in training_candidates:
            handle.write(json.dumps(candidate, ensure_ascii=False) + "\n")

    OUTPUT_REPORT.write_text(build_report(output_payload), encoding="utf-8")

    print("")
    print("Training Candidate Generator 182")
    print("=" * 80)
    print(f"Status: {status}")
    print("Phase: Phase 8 - Continuous Learning")
    print(f"Source candidates loaded: {len(candidates_181)}")
    print(f"Training candidates generated: {len(training_candidates)}")
    print(f"Blocked pending independent clinical validation: {blocked_count}")
    print("Eligible for direct training: 0")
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
