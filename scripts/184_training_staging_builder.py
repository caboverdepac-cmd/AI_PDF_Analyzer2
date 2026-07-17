from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "184_training_staging_builder.py"
SCRIPT_NUMBER = 184
MODE = "READ_ONLY_PHASE_8_HUMAN_VALIDATION_STAGING_BUILDER"

RC2_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

INPUT_182 = RC2_DIR / "training_candidates_182.json"
INPUT_183 = RC2_DIR / "candidate_quality_gate_183.json"

OUTPUT_JSON = RC2_DIR / "training_validation_staging_package_184.json"
OUTPUT_JSONL = RC2_DIR / "training_validation_staging_package_184.jsonl"
OUTPUT_REPORT = RC2_DIR / "184_training_staging_builder_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"

STAGE_DECISION = "STAGED_FOR_HUMAN_VALIDATION"
TRAINING_STATUS = "BLOCKED_PENDING_INDEPENDENT_CLINICAL_VALIDATION"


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


def make_stage_id(number: int) -> str:
    return f"TS184-{number:04d}"


def index_training_candidates(payload_182: Any) -> Dict[str, Dict[str, Any]]:
    if not isinstance(payload_182, dict):
        return {}

    raw = payload_182.get("training_candidates", [])
    if not isinstance(raw, list):
        return {}

    index: Dict[str, Dict[str, Any]] = {}

    for candidate in raw:
        if not isinstance(candidate, dict):
            continue
        training_candidate_id = safe_text(candidate.get("training_candidate_id"))
        if training_candidate_id:
            index[training_candidate_id] = candidate

    return index


def staged_quality_records(payload_183: Any) -> List[Dict[str, Any]]:
    if not isinstance(payload_183, dict):
        return []

    raw = payload_183.get("quality_gate_records", [])
    if not isinstance(raw, list):
        return []

    records: List[Dict[str, Any]] = []

    for record in raw:
        if not isinstance(record, dict):
            continue
        if safe_text(record.get("quality_gate_decision")) == STAGE_DECISION:
            records.append(record)

    return records


def build_staging_record(
    quality_record: Dict[str, Any],
    training_candidate: Dict[str, Any],
    index: int,
) -> Dict[str, Any]:
    return {
        "staging_record_id": make_stage_id(index),
        "training_candidate_id": safe_text(training_candidate.get("training_candidate_id")),
        "source_continuous_learning_candidate_id": safe_text(
            training_candidate.get("source_continuous_learning_candidate_id")
        ),
        "source_review_packet_id": safe_text(training_candidate.get("source_review_packet_id")),
        "candidate_type": safe_text(training_candidate.get("candidate_type")),
        "category": safe_text(training_candidate.get("category")),
        "source_file": safe_text(training_candidate.get("source_file")),
        "instruction": safe_text(training_candidate.get("instruction")),
        "clinical_context": safe_text(training_candidate.get("clinical_context")),
        "evidence": safe_text(training_candidate.get("evidence")),
        "draft_expected_output": safe_text(training_candidate.get("draft_expected_output")),
        "quality_gate_record_id": safe_text(quality_record.get("quality_gate_record_id")),
        "quality_gate_decision": safe_text(quality_record.get("quality_gate_decision")),
        "quality_gate_reason": safe_text(quality_record.get("quality_gate_reason")),
        "requires_human_validation": True,
        "human_validation_status": "NOT_REVIEWED",
        "human_validator_name_or_initials": "",
        "human_validation_date": "",
        "human_validation_decision": "",
        "human_validation_notes": "",
        "corrected_expected_output_if_needed": "",
        "eligible_for_training": False,
        "training_status": TRAINING_STATUS,
        "merge_status": "NOT_MERGED",
        "safety_note": (
            "This is a staging record for independent human clinical validation only. "
            "It must not be merged into training data until validation and later approval are complete."
        ),
    }


def build_report(payload: Dict[str, Any]) -> str:
    summary = payload["summary"]
    safety = payload["safety"]

    lines: List[str] = []
    lines.append("Training Staging Builder 184")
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
    payload_183 = load_json(INPUT_183)

    input_182_loaded = isinstance(payload_182, dict)
    input_183_loaded = isinstance(payload_183, dict)

    training_index = index_training_candidates(payload_182)
    staged_records = staged_quality_records(payload_183)

    staging_package_records: List[Dict[str, Any]] = []
    missing_training_candidate_count = 0

    for record in staged_records:
        training_candidate_id = safe_text(record.get("training_candidate_id"))
        training_candidate = training_index.get(training_candidate_id)

        if not training_candidate:
            missing_training_candidate_count += 1
            continue

        staging_package_records.append(
            build_staging_record(
                quality_record=record,
                training_candidate=training_candidate,
                index=len(staging_package_records) + 1,
            )
        )

    summary = {
        "input_182_exists": input_182_loaded,
        "input_183_exists": input_183_loaded,
        "training_candidates_indexed": len(training_index),
        "quality_records_staged_for_human_validation": len(staged_records),
        "staging_records_generated": len(staging_package_records),
        "missing_training_candidate_count": missing_training_candidate_count,
        "human_validation_not_reviewed": len(
            [r for r in staging_package_records if r["human_validation_status"] == "NOT_REVIEWED"]
        ),
        "eligible_for_direct_training": 0,
        "merge_status": "NOT_MERGED",
    }

    if not input_182_loaded or not input_183_loaded:
        status = STATUS_FAILED
    elif not staging_package_records:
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
        "staging_package_records": staging_package_records,
        "safety": {
            "read_only": True,
            "rc1_artifacts_modified": False,
            "script_132_modified": False,
            "training_files_modified": False,
            "benchmark_files_modified": False,
            "production_files_modified": False,
            "merge_performed": False,
        },
    }

    OUTPUT_JSON.write_text(json.dumps(output_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    with OUTPUT_JSONL.open("w", encoding="utf-8") as handle:
        for record in staging_package_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    OUTPUT_REPORT.write_text(build_report(output_payload), encoding="utf-8")

    print("")
    print("Training Staging Builder 184")
    print("=" * 80)
    print(f"Status: {status}")
    print("Phase: Phase 8 - Continuous Learning")
    print(f"Training candidates indexed: {len(training_index)}")
    print(f"Quality records staged for human validation: {len(staged_records)}")
    print(f"Staging records generated: {len(staging_package_records)}")
    print(f"Missing training candidate count: {missing_training_candidate_count}")
    print("Eligible for direct training: 0")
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
