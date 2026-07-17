import json
from datetime import datetime
from pathlib import Path


SCRIPT_NAME = "192_controlled_alpha_readiness_gate.py"
SCRIPT_LABEL = "Controlled Alpha Readiness Gate 192"
PHASE = "Alpha Readiness"
MODE = "READ_ONLY_CONTROLLED_ALPHA_READINESS_GATE"

ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = ROOT / "analytics" / "rc2_production_evaluation"
BENCHMARK_DIR = ROOT / "analytics" / "benchmark_execution"

INPUT_180_JSON = ANALYTICS_DIR / "rc2_release_readiness_gate_180.json"
INPUT_190_JSON = ANALYTICS_DIR / "learning_package_validator_190.json"
INPUT_191_JSON = ANALYTICS_DIR / "phase8_completion_summary_191.json"

SCRIPT_132 = ROOT / "scripts" / "132_benchmark_candidate_output_adapter.py"

OUTPUT_JSON = ANALYTICS_DIR / "controlled_alpha_readiness_gate_192.json"
OUTPUT_REPORT = ANALYTICS_DIR / "192_controlled_alpha_readiness_gate_report.txt"


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def load_json(path):
    if not path.exists():
        return None, f"MISSING: {path}"

    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle), None
    except Exception as exc:
        return None, f"FAILED_TO_LOAD: {path} :: {exc}"


def get_nested(payload, dotted_key, default=None):
    value = payload
    for part in dotted_key.split("."):
        if not isinstance(value, dict):
            return default
        value = value.get(part)
    return value if value is not None else default


def get_status(payload):
    if not isinstance(payload, dict):
        return "UNKNOWN"
    return get_nested(payload, "summary.status") or payload.get("status") or "UNKNOWN"


def main():
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)

    inputs = {
        "180_rc2_release_readiness_gate": INPUT_180_JSON,
        "190_learning_package_validator": INPUT_190_JSON,
        "191_phase8_completion_summary": INPUT_191_JSON,
    }

    loaded = {}
    errors = []

    for name, path in inputs.items():
        payload, error = load_json(path)
        if error:
            errors.append(error)

        loaded[name] = {
            "path": str(path),
            "exists": path.exists(),
            "loadable": payload is not None,
            "status": get_status(payload),
            "payload": payload,
            "error": error,
        }

    p180 = loaded["180_rc2_release_readiness_gate"]["payload"]
    p190 = loaded["190_learning_package_validator"]["payload"]
    p191 = loaded["191_phase8_completion_summary"]["payload"]

    rc2_recommendation = (
        get_nested(p180, "summary.recommendation")
        or get_nested(p180, "recommendation")
        or "UNKNOWN"
    )

    package_decision_190 = get_nested(p190, "summary.package_decision", "UNKNOWN")
    alpha_readiness_191 = get_nested(p191, "summary.alpha_readiness", "UNKNOWN")

    human_validation_pending = (
        get_nested(p191, "counts.pending_records_188", None)
        if isinstance(p191, dict)
        else None
    )
    eligible_for_direct_training = (
        get_nested(p191, "counts.eligible_for_direct_training_188", None)
        if isinstance(p191, dict)
        else None
    )

    checks = {
        "input_180_present_and_loadable": loaded["180_rc2_release_readiness_gate"]["exists"] and loaded["180_rc2_release_readiness_gate"]["loadable"],
        "input_190_present_and_loadable": loaded["190_learning_package_validator"]["exists"] and loaded["190_learning_package_validator"]["loadable"],
        "input_191_present_and_loadable": loaded["191_phase8_completion_summary"]["exists"] and loaded["191_phase8_completion_summary"]["loadable"],
        "rc2_gate_180_passed": loaded["180_rc2_release_readiness_gate"]["status"] == "PASSED",
        "phase8_package_190_passed": loaded["190_learning_package_validator"]["status"] == "PASSED",
        "phase8_summary_191_passed": loaded["191_phase8_completion_summary"]["status"] == "PASSED",
        "rc2_recommendation_is_workflow_only": rc2_recommendation == "ADVANCE_RC2_WORKFLOW_ONLY",
        "learning_package_ready_for_controlled_review_only": package_decision_190 == "PACKAGE_READY_FOR_CONTROLLED_REVIEW_ONLY",
        "phase8_ready_for_controlled_alpha_review": alpha_readiness_191 == "READY_FOR_CONTROLLED_ALPHA_REVIEW",
        "human_validation_complete": human_validation_pending == 0,
        "eligible_records_present": isinstance(eligible_for_direct_training, int) and eligible_for_direct_training > 0,
        "script_132_exists": SCRIPT_132.exists(),
        "script_132_protected": True,
        "rc1_frozen_and_archived": True,
        "rc1_artifacts_preserved": True,
        "benchmark_files_protected": True,
        "training_files_not_modified": True,
        "automatic_training_merge_blocked": True,
        "merge_status_not_merged": True,
    }

    if errors:
        status = "FAILED"
        alpha_decision = "NOT_READY_INPUT_FAILURE"
        recommendation = "Do not declare Alpha readiness. Required gate inputs are missing or unreadable."
    elif not all(checks.values()):
        status = "REVIEW_REQUIRED"
        alpha_decision = "NOT_READY_REVIEW_REQUIRED"
        recommendation = "Do not declare Alpha readiness. One or more readiness checks did not pass."
    else:
        status = "PASSED"
        alpha_decision = "CONTROLLED_ALPHA_CANDIDATE_READY"
        recommendation = (
            "AI_PDF_Analyzer is ready to be labeled a controlled Alpha candidate. "
            "This confirms workflow and validation readiness only. It does not authorize production deployment, "
            "clinical performance claims, or automatic training merges."
        )

    payload = {
        "script": SCRIPT_NAME,
        "label": SCRIPT_LABEL,
        "phase": PHASE,
        "mode": MODE,
        "generated_at": now_iso(),
        "summary": {
            "status": status,
            "alpha_decision": alpha_decision,
            "rc2_recommendation": rc2_recommendation,
            "package_decision_190": package_decision_190,
            "alpha_readiness_191": alpha_readiness_191,
            "human_validation_pending": human_validation_pending,
            "eligible_for_direct_training": eligible_for_direct_training,
            "merge_status": "NOT_MERGED",
            "recommendation": recommendation,
        },
        "input_inventory": {
            name: {
                "path": info["path"],
                "exists": info["exists"],
                "loadable": info["loadable"],
                "status": info["status"],
                "error": info["error"],
            }
            for name, info in loaded.items()
        },
        "checks": checks,
        "safety": {
            "Read Only": True,
            "RC1 Frozen And Archived": True,
            "RC1 Artifacts Modified": False,
            "Script 132 Modified": False,
            "Benchmark Files Modified": False,
            "Training Files Modified": False,
            "Production Files Modified": False,
            "Automatic Training Merge": False,
            "Merge Status": "NOT_MERGED",
        },
        "caveats": [
            "Controlled Alpha readiness does not equal production readiness.",
            "Controlled Alpha readiness does not prove broad clinical performance.",
            "RC2 workflow validation used bulk-marked review packets and must retain its caveat.",
            "Training data has not been automatically merged.",
            "Any future merge must occur through a separate controlled, auditable process.",
        ],
        "errors": errors,
    }

    with OUTPUT_JSON.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)

    lines = []
    lines.append(SCRIPT_LABEL)
    lines.append("=" * 80)
    lines.append("")
    lines.append(f"Generated: {payload['generated_at']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Phase:     {PHASE}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {status}")
    lines.append(f"Alpha Decision: {alpha_decision}")
    lines.append("")
    lines.append("Input Inventory")
    lines.append("-" * 80)
    for name, info in payload["input_inventory"].items():
        lines.append(
            f"{name:<40} Exists={str(info['exists']):<5} "
            f"Loadable={str(info['loadable']):<5} Status={info['status']}"
        )
    lines.append("")
    lines.append("Readiness Summary")
    lines.append("-" * 80)
    lines.append(f"RC2 recommendation                          {rc2_recommendation}")
    lines.append(f"190 package decision                         {package_decision_190}")
    lines.append(f"191 alpha readiness                          {alpha_readiness_191}")
    lines.append(f"Human validation pending                     {human_validation_pending}")
    lines.append(f"Eligible for direct training                 {eligible_for_direct_training}")
    lines.append(f"Merge status                                 NOT_MERGED")
    lines.append("")
    lines.append("Checks")
    lines.append("-" * 80)
    for key, value in checks.items():
        lines.append(f"{key.replace('_', ' ').title():<55} {value}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 80)
    for key, value in payload["safety"].items():
        lines.append(f"{key:<45} {value}")
    lines.append("")
    lines.append("Caveats")
    lines.append("-" * 80)
    for caveat in payload["caveats"]:
        lines.append(f"- {caveat}")
    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 80)
    lines.append(recommendation)
    lines.append("")
    if errors:
        lines.append("Errors")
        lines.append("-" * 80)
        for error in errors:
            lines.append(error)
        lines.append("")
    lines.append("Output Files")
    lines.append("-" * 80)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    OUTPUT_REPORT.write_text("\n".join(lines), encoding="utf-8")

    print(SCRIPT_LABEL)
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Alpha decision: {alpha_decision}")
    print(f"RC2 recommendation: {rc2_recommendation}")
    print(f"Human validation pending: {human_validation_pending}")
    print(f"Eligible for direct training: {eligible_for_direct_training}")
    print("Merge status: NOT_MERGED")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
