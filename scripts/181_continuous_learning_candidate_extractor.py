from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "181_continuous_learning_candidate_extractor.py"
SCRIPT_NUMBER = 181
MODE = "READ_ONLY_PHASE_8_CONTINUOUS_LEARNING_CANDIDATE_EXTRACTION"

RC2_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

INPUT_172_REVIEWABLE = RC2_DIR / "clinical_review_packets_172.json"
INPUT_172_QUARANTINE = RC2_DIR / "clinical_review_packets_172_quarantined_non_reviewable.json"
INPUT_178 = RC2_DIR / "human_review_csv_import_178.json"
INPUT_173 = RC2_DIR / "human_review_aggregation_173.json"
INPUT_174 = RC2_DIR / "precision_measurement_174.json"
INPUT_175 = RC2_DIR / "failure_patterns_175.json"
INPUT_176 = RC2_DIR / "clinical_drift_176.json"
INPUT_179 = RC2_DIR / "rc2_final_workflow_validation_summary_179.json"
INPUT_180 = RC2_DIR / "rc2_release_readiness_gate_180.json"

OUTPUT_JSON = RC2_DIR / "continuous_learning_candidates_181.json"
OUTPUT_JSONL = RC2_DIR / "continuous_learning_candidates_181.jsonl"
OUTPUT_REPORT = RC2_DIR / "181_continuous_learning_candidate_extractor_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"

CANDIDATE_POSITIVE = "POSITIVE_REVIEWED_EXAMPLE"
CANDIDATE_FAILURE = "FAILURE_DERIVED_EXAMPLE"
CANDIDATE_DRIFT = "DRIFT_REVIEW_EXAMPLE"
CANDIDATE_QUARANTINE = "QUARANTINE_IMPROVEMENT_EXAMPLE"


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def as_list(payload: Any) -> List[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in [
            "packets",
            "review_packets",
            "records",
            "items",
            "candidates",
            "quarantined_packets",
            "quarantine_records",
            "imported_reviews",
            "completed_reviews",
            "reviewed_records",
            "all_records",
        ]:
            value = payload.get(key)
            if isinstance(value, list):
                return value
    return []


def get_nested(payload: Any, *keys: str, default: Any = None) -> Any:
    current = payload
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
    return default if current is None else current


def first_present(record: Dict[str, Any], keys: List[str], default: str = "") -> str:
    for key in keys:
        value = record.get(key)
        if value not in [None, ""]:
            if isinstance(value, (dict, list)):
                return json.dumps(value, ensure_ascii=False)
            return str(value)
    return default


def normalize_review_id(record: Dict[str, Any]) -> str:
    return first_present(
        record,
        [
            "review_packet_id",
            "packet_id",
            "id",
            "source_review_packet_id",
            "source_sample_record_id",
        ],
        default="UNKNOWN_PACKET_ID",
    )


def make_candidate_id(number: int) -> str:
    return f"CL181-{number:04d}"


def training_blocked_reason() -> Dict[str, Any]:
    return {
        "eligible_for_training": False,
        "eligibility_reason": (
            "Blocked from direct training because RC2 reviews were bulk-marked "
            "for workflow validation, not independent clinical validation."
        ),
    }


def extract_positive_candidates(packets: List[Any], starting_number: int) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    counter = starting_number

    for packet in packets:
        if not isinstance(packet, dict):
            continue

        review_status = str(packet.get("review_status", "")).upper()
        reviewability_status = str(packet.get("reviewability_status", "")).upper()
        candidate_adapter_status = str(packet.get("candidate_adapter_status", "")).upper()

        if review_status != "COMPLETED":
            continue
        if reviewability_status != "REVIEWABLE":
            continue
        if candidate_adapter_status != "MATCHED":
            continue

        counter += 1

        candidates.append(
            {
                "continuous_learning_candidate_id": make_candidate_id(counter),
                "candidate_type": CANDIDATE_POSITIVE,
                "source_review_packet_id": normalize_review_id(packet),
                "source_sample_record_id": first_present(packet, ["source_sample_record_id"]),
                "category": first_present(packet, ["category", "clinical_gap_category"]),
                "source_file": first_present(packet, ["source_file", "source_path"]),
                "source_file_name": first_present(packet, ["source_file_name"]),
                "patient_or_case_reference": first_present(packet, ["patient_or_case_reference"]),
                "clinical_context": first_present(packet, ["clinical_context_for_review", "clinical_context", "context"]),
                "evidence": first_present(packet, ["evidence_for_review", "evidence", "supporting_evidence"]),
                "extracted_answer": first_present(packet, ["extracted_answer_for_review", "model_answer", "answer"]),
                "review_status": review_status,
                "reviewability_status": reviewability_status,
                "candidate_adapter_status": candidate_adapter_status,
                "corpus_warning": first_present(packet, ["corpus_warning"]),
                "training_eligibility": training_blocked_reason(),
                "phase_8_use": (
                    "Workflow-derived positive learning candidate. Use for future training staging only "
                    "after independent clinical validation."
                ),
            }
        )

    return candidates


def extract_quarantine_candidates(quarantine_payload: Any, starting_number: int) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    counter = starting_number

    for record in as_list(quarantine_payload):
        if not isinstance(record, dict):
            continue

        counter += 1

        candidates.append(
            {
                "continuous_learning_candidate_id": make_candidate_id(counter),
                "candidate_type": CANDIDATE_QUARANTINE,
                "source_review_packet_id": normalize_review_id(record),
                "source_sample_record_id": first_present(record, ["source_sample_record_id"]),
                "category": first_present(record, ["category", "clinical_gap_category"]),
                "source_file": first_present(record, ["source_file", "source_path"]),
                "quarantine_reason": first_present(
                    record,
                    ["quarantine_reason", "reviewability_reason", "reason", "status_reason"],
                ),
                "candidate_adapter_status": first_present(record, ["candidate_adapter_status"]),
                "reviewability_status": first_present(record, ["reviewability_status"]),
                "training_eligibility": {
                    "eligible_for_training": False,
                    "eligibility_reason": (
                        "Quarantined packet is not a training example. Use only to improve extraction, "
                        "reviewability, or candidate-selection logic."
                    ),
                },
                "phase_8_use": "Improve future packet generation and reviewability filtering.",
            }
        )

    return candidates


def extract_failure_candidates(failure_payload: Any, starting_number: int) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    counter = starting_number

    failure_records = as_list(get_nested(failure_payload, "failure_analysis", "failure_records", default=[]))
    if not failure_records:
        failure_records = as_list(failure_payload)

    for record in failure_records:
        if not isinstance(record, dict):
            continue

        counter += 1

        candidates.append(
            {
                "continuous_learning_candidate_id": make_candidate_id(counter),
                "candidate_type": CANDIDATE_FAILURE,
                "source_review_packet_id": normalize_review_id(record),
                "failure_type": first_present(record, ["failure_type", "type"]),
                "failure_summary": first_present(record, ["failure_summary", "summary", "detail"]),
                "category": first_present(record, ["category", "clinical_gap_category"]),
                "training_eligibility": {
                    "eligible_for_training": False,
                    "eligibility_reason": "Failure-derived examples require human correction before training use.",
                },
                "phase_8_use": "Use after human correction to generate negative or corrected training examples.",
            }
        )

    return candidates


def extract_drift_candidates(drift_payload: Any, starting_number: int) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    counter = starting_number

    drift_conclusion = get_nested(
        drift_payload,
        "drift_assessment",
        "drift_conclusion",
        default=get_nested(drift_payload, "summary", "drift_conclusion", default="UNKNOWN"),
    )

    completed_review_count = get_nested(
        drift_payload,
        "drift_assessment",
        "completed_review_count",
        default="",
    )

    strict_precision = get_nested(
        drift_payload,
        "drift_assessment",
        "strict_precision_percent",
        default="",
    )

    if drift_conclusion not in [None, "", "UNKNOWN"]:
        counter += 1
        candidates.append(
            {
                "continuous_learning_candidate_id": make_candidate_id(counter),
                "candidate_type": CANDIDATE_DRIFT,
                "drift_conclusion": drift_conclusion,
                "completed_review_count": completed_review_count,
                "strict_precision_percent": strict_precision,
                "training_eligibility": {
                    "eligible_for_training": False,
                    "eligibility_reason": "Drift finding requires threshold comparison and human review.",
                },
                "phase_8_use": "Track drift signal and define future threshold-based learning triggers.",
            }
        )

    return candidates


def build_report(payload: Dict[str, Any]) -> str:
    summary = payload["summary"]
    safety = payload["safety"]

    lines: List[str] = []
    lines.append("Continuous Learning Candidate Extractor 181")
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
    lines.append("Input Summary")
    lines.append("-" * 100)
    for key, value in summary["inputs"].items():
        lines.append(f"{key:45} {value}")

    lines.append("")
    lines.append("Candidate Summary")
    lines.append("-" * 100)
    for key, value in summary["candidate_counts"].items():
        lines.append(f"{key:45} {value}")

    lines.append("")
    lines.append("Training Caveat")
    lines.append("-" * 100)
    lines.append(summary["training_caveat"])

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))

    return "\n".join(lines)


def main() -> None:
    payload_172 = load_json(INPUT_172_REVIEWABLE)
    payload_quarantine = load_json(INPUT_172_QUARANTINE)
    payload_178 = load_json(INPUT_178)
    payload_173 = load_json(INPUT_173)
    payload_174 = load_json(INPUT_174)
    payload_175 = load_json(INPUT_175)
    payload_176 = load_json(INPUT_176)
    payload_179 = load_json(INPUT_179)
    payload_180 = load_json(INPUT_180)

    input_status = {
        "clinical_review_packets_172": payload_172 is not None,
        "clinical_review_packets_172_quarantined_non_reviewable": payload_quarantine is not None,
        "human_review_csv_import_178": payload_178 is not None,
        "human_review_aggregation_173": payload_173 is not None,
        "precision_measurement_174": payload_174 is not None,
        "failure_patterns_175": payload_175 is not None,
        "clinical_drift_176": payload_176 is not None,
        "rc2_final_workflow_validation_summary_179": payload_179 is not None,
        "rc2_release_readiness_gate_180": payload_180 is not None,
    }

    critical_inputs_loaded = all(input_status.values())

    packets = as_list(payload_172)

    recommendation_180 = str(get_nested(payload_180, "recommendation", default="UNKNOWN"))

    candidates: List[Dict[str, Any]] = []
    candidates.extend(extract_positive_candidates(packets, len(candidates)))
    candidates.extend(extract_failure_candidates(payload_175, len(candidates)))
    candidates.extend(extract_drift_candidates(payload_176, len(candidates)))
    candidates.extend(extract_quarantine_candidates(payload_quarantine, len(candidates)))

    candidate_counts = {
        "total_candidates": len(candidates),
        "positive_reviewed_examples": len([c for c in candidates if c["candidate_type"] == CANDIDATE_POSITIVE]),
        "failure_derived_examples": len([c for c in candidates if c["candidate_type"] == CANDIDATE_FAILURE]),
        "drift_review_examples": len([c for c in candidates if c["candidate_type"] == CANDIDATE_DRIFT]),
        "quarantine_improvement_examples": len([c for c in candidates if c["candidate_type"] == CANDIDATE_QUARANTINE]),
        "eligible_for_direct_training": len(
            [c for c in candidates if c.get("training_eligibility", {}).get("eligible_for_training") is True]
        ),
        "requires_human_review_before_training": len(
            [c for c in candidates if c.get("training_eligibility", {}).get("eligible_for_training") is not True]
        ),
    }

    if not critical_inputs_loaded:
        status = STATUS_FAILED
    elif recommendation_180 == "ADVANCE_RC2_WORKFLOW_ONLY":
        status = STATUS_REVIEW_REQUIRED
    else:
        status = STATUS_PASSED

    training_caveat = (
        "RC2 reviews were bulk-marked for workflow validation. Script 181 extracts continuous-learning "
        "candidates, but direct training use remains blocked until independent clinical validation occurs."
    )

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "phase": "Phase 8 - Continuous Learning",
        "summary": {
            "inputs": input_status,
            "candidate_counts": candidate_counts,
            "rc2_recommendation": recommendation_180,
            "training_caveat": training_caveat,
        },
        "candidates": candidates,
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
        for candidate in candidates:
            handle.write(json.dumps(candidate, ensure_ascii=False) + "\n")

    OUTPUT_REPORT.write_text(build_report(output_payload), encoding="utf-8")

    print("")
    print("Continuous Learning Candidate Extractor 181")
    print("=" * 80)
    print(f"Status: {status}")
    print("Phase: Phase 8 - Continuous Learning")
    print(f"Total candidates: {candidate_counts['total_candidates']}")
    print(f"Positive reviewed examples: {candidate_counts['positive_reviewed_examples']}")
    print(f"Failure-derived examples: {candidate_counts['failure_derived_examples']}")
    print(f"Drift review examples: {candidate_counts['drift_review_examples']}")
    print(f"Quarantine improvement examples: {candidate_counts['quarantine_improvement_examples']}")
    print(f"Eligible for direct training: {candidate_counts['eligible_for_direct_training']}")
    print(f"Requires human review before training: {candidate_counts['requires_human_review_before_training']}")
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
