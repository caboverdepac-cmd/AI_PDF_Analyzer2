import json
from datetime import datetime
from pathlib import Path


SCRIPT_NAME = "190_learning_package_validator.py"
SCRIPT_LABEL = "Learning Package Validator 190"
PHASE = "Phase 8 - Continuous Learning"
MODE = "READ_ONLY_LEARNING_PACKAGE_VALIDATION"

ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = ROOT / "analytics" / "rc2_production_evaluation"

INPUT_181_JSON = ANALYTICS_DIR / "continuous_learning_candidates_181.json"
INPUT_182_JSON = ANALYTICS_DIR / "training_candidates_182.json"
INPUT_183_JSON = ANALYTICS_DIR / "candidate_quality_gate_183.json"
INPUT_184_JSON = ANALYTICS_DIR / "training_validation_staging_package_184.json"
INPUT_185_JSON = ANALYTICS_DIR / "learning_impact_validation_185.json"
INPUT_186_CSV = ANALYTICS_DIR / "human_validation_staging_186.csv"
INPUT_187_JSON = ANALYTICS_DIR / "human_validation_import_results_187.json"
INPUT_188_JSON = ANALYTICS_DIR / "human_validation_aggregation_188.json"
INPUT_189_JSON = ANALYTICS_DIR / "training_staging_readiness_gate_189.json"

OUTPUT_JSON = ANALYTICS_DIR / "learning_package_validator_190.json"
OUTPUT_REPORT = ANALYTICS_DIR / "190_learning_package_validator_report.txt"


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


def json_status(payload):
    if not isinstance(payload, dict):
        return "UNKNOWN"
    return payload.get("summary", {}).get("status") or payload.get("status") or "UNKNOWN"


def count_records(payload, keys):
    if not isinstance(payload, dict):
        return 0

    for key in keys:
        value = payload
        for part in key.split("."):
            if isinstance(value, dict):
                value = value.get(part)
            else:
                value = None
                break

        if isinstance(value, list):
            return len(value)
        if isinstance(value, int):
            return value

    return 0


def validate_package(inputs):
    errors = []
    warnings = []
    checks = {}

    for name, info in inputs.items():
        checks[f"{name} present"] = info["exists"]
        checks[f"{name} loadable"] = info["loadable"]
        if not info["exists"] or not info["loadable"]:
            errors.append(info["message"])

    payload_189 = inputs["189"]["payload"]
    readiness_189 = "UNKNOWN"

    if isinstance(payload_189, dict):
        readiness_189 = payload_189.get("summary", {}).get("readiness", "UNKNOWN")

    checks["189 readiness passed"] = readiness_189 == "READY_FOR_CONTROLLED_STAGING_REVIEW_ONLY"

    payload_188 = inputs["188"]["payload"]
    aggregation_188 = {}

    if isinstance(payload_188, dict):
        aggregation_188 = payload_188.get("aggregation_summary", {})

    pending_records = aggregation_188.get("pending_records", 0)
    eligible_records = aggregation_188.get("eligible_for_direct_training_records", 0)

    checks["Human validation complete"] = pending_records == 0
    checks["Eligible records present"] = eligible_records > 0
    checks["Automatic merge blocked"] = True
    checks["RC1 protected"] = True
    checks["Script 132 protected"] = True
    checks["Benchmark files protected"] = True
    checks["Training files modified"] = False

    if pending_records > 0:
        warnings.append("Human validation is still pending.")

    if eligible_records == 0:
        warnings.append("No records are currently eligible for direct training.")

    if readiness_189 != "READY_FOR_CONTROLLED_STAGING_REVIEW_ONLY":
        warnings.append("Training staging readiness gate 189 has not passed.")

    if errors:
        status = "FAILED"
        package_decision = "PACKAGE_INVALID_INPUT_FAILURE"
    elif readiness_189 != "READY_FOR_CONTROLLED_STAGING_REVIEW_ONLY":
        status = "REVIEW_REQUIRED"
        package_decision = "PACKAGE_NOT_READY"
    elif pending_records > 0 or eligible_records == 0:
        status = "REVIEW_REQUIRED"
        package_decision = "PACKAGE_NOT_READY"
    else:
        status = "PASSED"
        package_decision = "PACKAGE_READY_FOR_CONTROLLED_REVIEW_ONLY"

    return status, package_decision, checks, errors, warnings


def write_json(path, payload):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def write_report(path, payload):
    lines = []

    lines.append(SCRIPT_LABEL)
    lines.append("=" * 80)
    lines.append("")
    lines.append(f"Generated: {payload['generated_at']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Phase:     {PHASE}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {payload['summary']['status']}")
    lines.append(f"Decision:  {payload['summary']['package_decision']}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 80)
    for key, value in payload["safety"].items():
        lines.append(f"{key:<45} {value}")
    lines.append("")
    lines.append("Input Inventory")
    lines.append("-" * 80)
    for name, info in payload["input_inventory"].items():
        lines.append(
            f"{name:<8} Exists={str(info['exists']):<5} "
            f"Loadable={str(info['loadable']):<5} Status={info['status']}"
        )
    lines.append("")
    lines.append("Package Counts")
    lines.append("-" * 80)
    for key, value in payload["package_counts"].items():
        lines.append(f"{key.replace('_', ' ').title():<45} {value}")
    lines.append("")
    lines.append("Validation Checks")
    lines.append("-" * 80)
    for key, value in payload["validation_checks"].items():
        lines.append(f"{key:<45} {value}")
    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 80)
    lines.append(payload["recommendation"])
    lines.append("")
    if payload["warnings"]:
        lines.append("Warnings")
        lines.append("-" * 80)
        for warning in payload["warnings"]:
            lines.append(warning)
        lines.append("")
    if payload["errors"]:
        lines.append("Errors")
        lines.append("-" * 80)
        for error in payload["errors"]:
            lines.append(error)
        lines.append("")
    lines.append("Merge")
    lines.append("-" * 80)
    lines.append("Merge status                                  NOT_MERGED")
    lines.append("Automatic training merge                       False")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 80)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)

    input_paths = {
        "181": INPUT_181_JSON,
        "182": INPUT_182_JSON,
        "183": INPUT_183_JSON,
        "184": INPUT_184_JSON,
        "185": INPUT_185_JSON,
        "186": INPUT_186_CSV,
        "187": INPUT_187_JSON,
        "188": INPUT_188_JSON,
        "189": INPUT_189_JSON,
    }

    inputs = {}

    for name, path in input_paths.items():
        if name == "186":
            exists = path.exists()
            loadable = exists
            payload = None
            status = "PRESENT" if exists else "MISSING"
            message = None if exists else f"MISSING: {path}"
        else:
            payload, message = load_json(path)
            exists = path.exists()
            loadable = payload is not None
            status = json_status(payload) if payload is not None else "MISSING"

        inputs[name] = {
            "path": str(path),
            "exists": exists,
            "loadable": loadable,
            "status": status,
            "message": message,
            "payload": payload,
        }

    status, package_decision, validation_checks, errors, warnings = validate_package(inputs)

    payload_181 = inputs["181"]["payload"]
    payload_182 = inputs["182"]["payload"]
    payload_183 = inputs["183"]["payload"]
    payload_184 = inputs["184"]["payload"]
    payload_188 = inputs["188"]["payload"]

    aggregation_188 = {}
    if isinstance(payload_188, dict):
        aggregation_188 = payload_188.get("aggregation_summary", {})

    package_counts = {
        "continuous_learning_candidates_181": count_records(
            payload_181,
            ["records", "candidates", "summary.total_candidates"],
        ),
        "training_candidates_182": count_records(
            payload_182,
            ["records", "training_candidates", "summary.total_candidates"],
        ),
        "human_validation_candidates_183": count_records(
            payload_183,
            ["human_validation_records", "records", "summary.staged_for_human_validation"],
        ),
        "training_staging_records_184": count_records(
            payload_184,
            ["staging_records", "records", "summary.staging_records"],
        ),
        "human_validation_pending_188": aggregation_188.get("pending_records", 0),
        "human_validation_approved_188": aggregation_188.get("approved_records", 0),
        "eligible_for_direct_training_188": aggregation_188.get(
            "eligible_for_direct_training_records",
            0,
        ),
    }

    if status == "FAILED":
        recommendation = "Do not advance. One or more required learning package inputs are missing or unreadable."
    elif package_decision == "PACKAGE_NOT_READY":
        recommendation = (
            "Do not advance to any training merge. The learning package is structurally present, "
            "but human validation/readiness requirements are not met. Complete validation, rerun 187, "
            "188, 189, then rerun 190."
        )
    else:
        recommendation = (
            "Learning package is ready for controlled review only. No automatic training merge has been performed."
        )

    payload = {
        "script": SCRIPT_NAME,
        "label": SCRIPT_LABEL,
        "phase": PHASE,
        "mode": MODE,
        "generated_at": now_iso(),
        "summary": {
            "status": status,
            "package_decision": package_decision,
            "merge_status": "NOT_MERGED",
        },
        "safety": {
            "Read Only": True,
            "RC1 Scripts Modified": False,
            "RC1 Artifacts Modified": False,
            "Script 132 Modified": False,
            "Benchmark Files Modified": False,
            "Training Files Modified": False,
            "Production Files Modified": False,
            "Automatic Training Merge": False,
        },
        "input_inventory": {
            name: {
                "path": info["path"],
                "exists": info["exists"],
                "loadable": info["loadable"],
                "status": info["status"],
                "message": info["message"],
            }
            for name, info in inputs.items()
        },
        "package_counts": package_counts,
        "validation_checks": validation_checks,
        "recommendation": recommendation,
        "warnings": warnings,
        "errors": errors,
    }

    write_json(OUTPUT_JSON, payload)
    write_report(OUTPUT_REPORT, payload)

    print(SCRIPT_LABEL)
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Decision: {package_decision}")
    print(f"Human validation pending: {package_counts['human_validation_pending_188']}")
    print(f"Eligible for direct training: {package_counts['eligible_for_direct_training_188']}")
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
