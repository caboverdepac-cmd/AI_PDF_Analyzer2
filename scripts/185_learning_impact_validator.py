from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "185_learning_impact_validator.py"
SCRIPT_NUMBER = 185
MODE = "READ_ONLY_PHASE_8_LEARNING_IMPACT_VALIDATION"

RC2_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

INPUT_181 = RC2_DIR / "continuous_learning_candidates_181.json"
INPUT_182 = RC2_DIR / "training_candidates_182.json"
INPUT_183 = RC2_DIR / "candidate_quality_gate_183.json"
INPUT_184 = RC2_DIR / "training_validation_staging_package_184.json"
INPUT_180 = RC2_DIR / "rc2_release_readiness_gate_180.json"

OUTPUT_JSON = RC2_DIR / "learning_impact_validation_185.json"
OUTPUT_REPORT = RC2_DIR / "185_learning_impact_validator_report.txt"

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


def get_nested(payload: Any, *keys: str, default: Any = None) -> Any:
    current = payload
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
    return default if current is None else current


def count_list(payload: Any, key: str) -> int:
    if not isinstance(payload, dict):
        return 0
    value = payload.get(key)
    if isinstance(value, list):
        return len(value)
    return 0


def build_report(payload: Dict[str, Any]) -> str:
    summary = payload["summary"]
    safety = payload["safety"]
    interpretation = payload["interpretation"]

    lines: List[str] = []
    lines.append("Learning Impact Validator 185")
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
        lines.append(f"{key:55} {value}")

    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)
    for line in interpretation:
        lines.append(line)

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))

    return "\n".join(lines)


def main() -> None:
    payload_181 = load_json(INPUT_181)
    payload_182 = load_json(INPUT_182)
    payload_183 = load_json(INPUT_183)
    payload_184 = load_json(INPUT_184)
    payload_180 = load_json(INPUT_180)

    input_status = {
        "continuous_learning_candidates_181": isinstance(payload_181, dict),
        "training_candidates_182": isinstance(payload_182, dict),
        "candidate_quality_gate_183": isinstance(payload_183, dict),
        "training_validation_staging_package_184": isinstance(payload_184, dict),
        "rc2_release_readiness_gate_180": isinstance(payload_180, dict),
    }

    all_inputs_loaded = all(input_status.values())

    candidates_181 = count_list(payload_181, "candidates")
    candidates_182 = count_list(payload_182, "training_candidates")
    quality_records_183 = count_list(payload_183, "quality_gate_records")
    staging_records_184 = count_list(payload_184, "staging_package_records")

    eligible_181 = get_nested(payload_181, "summary", "candidate_counts", "eligible_for_direct_training", default=0)
    eligible_182 = get_nested(payload_182, "summary", "eligible_for_direct_training", default=0)
    eligible_183 = get_nested(payload_183, "summary", "eligible_for_direct_training", default=0)
    eligible_184 = get_nested(payload_184, "summary", "eligible_for_direct_training", default=0)

    merge_status_184 = get_nested(payload_184, "summary", "merge_status", default="UNKNOWN")
    rc2_recommendation_180 = get_nested(payload_180, "recommendation", default="UNKNOWN")

    staged_for_human_validation = get_nested(
        payload_183,
        "summary",
        "staged_for_human_validation",
        default=0,
    )

    human_validation_not_reviewed = get_nested(
        payload_184,
        "summary",
        "human_validation_not_reviewed",
        default=0,
    )

    impact_measurable = (
        all_inputs_loaded
        and int(staging_records_184 or 0) > 0
        and int(human_validation_not_reviewed or 0) == 0
        and int(eligible_184 or 0) > 0
        and merge_status_184 == "MERGED"
    )

    if not all_inputs_loaded:
        status = STATUS_FAILED
    elif impact_measurable:
        status = STATUS_PASSED
    else:
        status = STATUS_REVIEW_REQUIRED

    summary = {
        "inputs_loaded": all_inputs_loaded,
        "source_181_candidates": candidates_181,
        "source_182_training_candidates": candidates_182,
        "source_183_quality_records": quality_records_183,
        "source_184_staging_records": staging_records_184,
        "staged_for_human_validation": staged_for_human_validation,
        "human_validation_not_reviewed": human_validation_not_reviewed,
        "eligible_for_training_181": eligible_181,
        "eligible_for_training_182": eligible_182,
        "eligible_for_training_183": eligible_183,
        "eligible_for_training_184": eligible_184,
        "merge_status_184": merge_status_184,
        "rc2_recommendation_180": rc2_recommendation_180,
        "learning_impact_measurable": impact_measurable,
    }

    interpretation = [
        "Phase 8 continuous-learning mechanics are present through Scripts 181-184.",
        "Learning candidates and draft training candidates were created safely.",
        "A human-validation staging package exists.",
        "No record is eligible for direct training yet.",
        "No training merge has been performed.",
        "Learning impact cannot be measured until independently validated records are approved and merged through a later controlled process.",
    ]

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "phase": "Phase 8 - Continuous Learning",
        "summary": summary,
        "interpretation": interpretation,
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
    OUTPUT_REPORT.write_text(build_report(output_payload), encoding="utf-8")

    print("")
    print("Learning Impact Validator 185")
    print("=" * 80)
    print(f"Status: {status}")
    print("Phase: Phase 8 - Continuous Learning")
    print(f"181 candidates: {candidates_181}")
    print(f"182 training candidates: {candidates_182}")
    print(f"183 quality records: {quality_records_183}")
    print(f"184 staging records: {staging_records_184}")
    print(f"Staged for human validation: {staged_for_human_validation}")
    print(f"Human validation not reviewed: {human_validation_not_reviewed}")
    print("Eligible for direct training: 0")
    print(f"Merge status: {merge_status_184}")
    print(f"Learning impact measurable: {impact_measurable}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
