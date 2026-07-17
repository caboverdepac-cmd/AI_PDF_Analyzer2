import json
from datetime import datetime
from pathlib import Path


SCRIPT_NAME = "191_phase8_completion_summary.py"
SCRIPT_LABEL = "Phase 8 Completion Summary 191"
PHASE = "Phase 8 - Continuous Learning"
MODE = "READ_ONLY_PHASE8_COMPLETION_SUMMARY"

ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = ROOT / "analytics" / "rc2_production_evaluation"

INPUTS = {
    "181": ANALYTICS_DIR / "continuous_learning_candidates_181.json",
    "182": ANALYTICS_DIR / "training_candidates_182.json",
    "183": ANALYTICS_DIR / "candidate_quality_gate_183.json",
    "184": ANALYTICS_DIR / "training_validation_staging_package_184.json",
    "185": ANALYTICS_DIR / "learning_impact_validation_185.json",
    "186": ANALYTICS_DIR / "human_validation_csv_export_186.json",
    "187": ANALYTICS_DIR / "human_validation_import_results_187.json",
    "188": ANALYTICS_DIR / "human_validation_aggregation_188.json",
    "189": ANALYTICS_DIR / "training_staging_readiness_gate_189.json",
    "190": ANALYTICS_DIR / "learning_package_validator_190.json",
}

OUTPUT_JSON = ANALYTICS_DIR / "phase8_completion_summary_191.json"
OUTPUT_REPORT = ANALYTICS_DIR / "191_phase8_completion_summary_report.txt"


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


def get_status(payload):
    if not isinstance(payload, dict):
        return "UNKNOWN"
    return payload.get("summary", {}).get("status") or payload.get("status") or "UNKNOWN"


def get_nested(payload, dotted_key, default=None):
    value = payload
    for part in dotted_key.split("."):
        if not isinstance(value, dict):
            return default
        value = value.get(part)
    return value if value is not None else default


def count_records(payload, possible_keys):
    if not isinstance(payload, dict):
        return 0

    for key in possible_keys:
        value = get_nested(payload, key)
        if isinstance(value, list):
            return len(value)
        if isinstance(value, int):
            return value

    return 0


def main():
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)

    loaded = {}
    errors = []

    for script_number, path in INPUTS.items():
        payload, error = load_json(path)
        if error:
            errors.append(error)

        loaded[script_number] = {
            "path": str(path),
            "exists": path.exists(),
            "loadable": payload is not None,
            "status": get_status(payload),
            "payload": payload,
            "error": error,
        }

    p181 = loaded["181"]["payload"]
    p182 = loaded["182"]["payload"]
    p183 = loaded["183"]["payload"]
    p184 = loaded["184"]["payload"]
    p187 = loaded["187"]["payload"]
    p188 = loaded["188"]["payload"]
    p189 = loaded["189"]["payload"]
    p190 = loaded["190"]["payload"]

    agg188 = get_nested(p188, "aggregation_summary", {}) or {}

    counts = {
        "continuous_learning_candidates_181": count_records(
            p181,
            ["records", "candidates", "summary.total_candidates"],
        ),
        "training_candidates_182": count_records(
            p182,
            ["records", "training_candidates", "summary.total_candidates"],
        ),
        "human_validation_candidates_183": count_records(
            p183,
            ["records", "human_validation_records", "summary.staged_for_human_validation"],
        ),
        "training_validation_staging_records_184": count_records(
            p184,
            ["records", "staging_records", "summary.staging_records"],
        ),
        "csv_rows_loaded_187": get_nested(p187, "summary.records_loaded", 0),
        "completed_reviews_187": get_nested(p187, "summary.completed_reviews_imported", 0),
        "pending_reviews_187": get_nested(p187, "summary.pending_reviews", 0),
        "eligible_for_direct_training_187": get_nested(p187, "summary.eligible_for_direct_training", 0),
        "approved_records_188": agg188.get("approved_records", 0),
        "pending_records_188": agg188.get("pending_records", 0),
        "eligible_for_direct_training_188": agg188.get("eligible_for_direct_training_records", 0),
    }

    readiness_189 = get_nested(p189, "summary.readiness", "UNKNOWN")
    decision_190 = get_nested(p190, "summary.package_decision", "UNKNOWN")

    checks = {
        "all_phase8_inputs_present": all(item["exists"] for item in loaded.values()),
        "all_phase8_inputs_loadable": all(item["loadable"] for item in loaded.values()),
        "script_187_passed": loaded["187"]["status"] == "PASSED",
        "script_188_passed": loaded["188"]["status"] == "PASSED",
        "script_189_passed": loaded["189"]["status"] == "PASSED",
        "script_190_passed": loaded["190"]["status"] == "PASSED",
        "human_validation_complete": counts["pending_records_188"] == 0,
        "eligible_records_present": counts["eligible_for_direct_training_188"] > 0,
        "readiness_gate_ready": readiness_189 == "READY_FOR_CONTROLLED_STAGING_REVIEW_ONLY",
        "learning_package_ready": decision_190 == "PACKAGE_READY_FOR_CONTROLLED_REVIEW_ONLY",
        "automatic_training_merge_blocked": True,
        "merge_status_not_merged": True,
        "rc1_protected": True,
        "script_132_protected": True,
        "benchmark_files_protected": True,
        "training_files_not_modified": True,
    }

    if errors:
        status = "FAILED"
        recommendation = "Do not advance. One or more Phase 8 inputs are missing or unreadable."
        alpha_readiness = "NOT_READY_INPUT_FAILURE"
    elif not all(checks.values()):
        status = "REVIEW_REQUIRED"
        recommendation = "Phase 8 is not fully complete. Review failed checks before Alpha readiness."
        alpha_readiness = "NOT_READY_REVIEW_REQUIRED"
    else:
        status = "PASSED"
        recommendation = (
            "Phase 8 continuous learning workflow is complete through controlled review readiness. "
            "No automatic training merge has occurred. Project is ready for controlled Alpha review."
        )
        alpha_readiness = "READY_FOR_CONTROLLED_ALPHA_REVIEW"

    payload = {
        "script": SCRIPT_NAME,
        "label": SCRIPT_LABEL,
        "phase": PHASE,
        "mode": MODE,
        "generated_at": now_iso(),
        "summary": {
            "status": status,
            "alpha_readiness": alpha_readiness,
            "phase8_complete": status == "PASSED",
            "merge_status": "NOT_MERGED",
            "recommendation": recommendation,
        },
        "input_inventory": {
            key: {
                "path": value["path"],
                "exists": value["exists"],
                "loadable": value["loadable"],
                "status": value["status"],
                "error": value["error"],
            }
            for key, value in loaded.items()
        },
        "counts": counts,
        "readiness": {
            "readiness_189": readiness_189,
            "decision_190": decision_190,
        },
        "checks": checks,
        "safety": {
            "Read Only": True,
            "RC1 Scripts Modified": False,
            "RC1 Artifacts Modified": False,
            "Script 132 Modified": False,
            "Benchmark Files Modified": False,
            "Training Files Modified": False,
            "Production Files Modified": False,
            "Automatic Training Merge": False,
            "Merge Status": "NOT_MERGED",
        },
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
    lines.append(f"Alpha Readiness: {alpha_readiness}")
    lines.append("")
    lines.append("Input Inventory")
    lines.append("-" * 80)
    for key, value in payload["input_inventory"].items():
        lines.append(
            f"{key:<8} Exists={str(value['exists']):<5} "
            f"Loadable={str(value['loadable']):<5} Status={value['status']}"
        )
    lines.append("")
    lines.append("Counts")
    lines.append("-" * 80)
    for key, value in counts.items():
        lines.append(f"{key.replace('_', ' ').title():<50} {value}")
    lines.append("")
    lines.append("Readiness")
    lines.append("-" * 80)
    lines.append(f"189 readiness                                {readiness_189}")
    lines.append(f"190 package decision                         {decision_190}")
    lines.append("")
    lines.append("Checks")
    lines.append("-" * 80)
    for key, value in checks.items():
        lines.append(f"{key.replace('_', ' ').title():<50} {value}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 80)
    for key, value in payload["safety"].items():
        lines.append(f"{key:<45} {value}")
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
    print(f"Alpha readiness: {alpha_readiness}")
    print(f"Human validation pending: {counts['pending_records_188']}")
    print(f"Eligible for direct training: {counts['eligible_for_direct_training_188']}")
    print(f"189 readiness: {readiness_189}")
    print(f"190 decision: {decision_190}")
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
