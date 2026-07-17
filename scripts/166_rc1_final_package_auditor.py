# 166_rc1_final_package_auditor.py
# AI_PDF_Analyzer RC1 Final Package Auditor
# READ-ONLY SCRIPT

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


SCRIPT_ID = "166"
SCRIPT_NAME = "166_rc1_final_package_auditor.py"
RELEASE_NAME = "AI_PDF_Analyzer RC1"
MODE = "READ_ONLY_RC1_FINAL_PACKAGE_AUDIT"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

OUTPUT_JSON = BENCHMARK_DIR / "rc1_final_package_audit_166.json"
OUTPUT_JSONL = BENCHMARK_DIR / "rc1_final_package_audit_166.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "166_rc1_final_package_auditor_report.txt"

REQUIRED_SCRIPT_NUMBERS = [
    129, 130,
    132, 133, 134, 135, 136, 137,
    138, 139, 140, 141, 142, 143, 144, 145,
    146, 147, 148, 149, 150, 151, 152,
    153, 154, 155, 156, 157, 158, 159, 160,
    162, 163, 164, 165,
]

REQUIRED_REPORTS = [
    "129_benchmark_execution_framework_report.txt",
    "130_benchmark_score_aggregation_report.txt",
    "132_benchmark_candidate_output_adapter_report.txt",
    "133_benchmark_candidate_scoring_report.txt",
    "134_benchmark_precision_evaluator_report.txt",
    "135_benchmark_failure_analyzer_report.txt",
    "136_benchmark_regression_suite_report.txt",
    "137_production_validation_harness_report.txt",
    "138_benchmark_expansion_planner_report.txt",
    "139_benchmark_expansion_candidate_selector_report.txt",
    "140_benchmark_gap_source_discovery_report.txt",
    "141_clinical_discovery_evidence_filter_report.txt",
    "142_clinical_evidence_authenticity_report.txt",
    "143_source_clinical_evidence_locator_report.txt",
    "144_source_candidate_quality_gate_report.txt",
    "145_benchmark_ready_candidate_reviewer_report.txt",
    "146_benchmark_expansion_case_builder_report.txt",
    "147_benchmark_expansion_candidate_validator_report.txt",
    "148_benchmark_expansion_staging_builder_report.txt",
    "149_benchmark_expansion_merge_planner_report.txt",
    "150_benchmark_expansion_merger_report.txt",
    "151_post_merge_benchmark_validator_report.txt",
    "152_post_merge_regression_rerun_harness_report.txt",
    "153_benchmark_active_eligibility_auditor_report.txt",
    "154_production_validation_case_path_auditor_report.txt",
    "155_benchmark_adapter_gap_auditor_report.txt",
    "156_scoring_input_contract_auditor_report.txt",
    "157_adapter_contract_consistency_fix_report.txt",
    "158_scoring_output_schema_auditor_report.txt",
    "159_candidate_found_flag_reconciliation_auditor_report.txt",
    "160_original_132_candidate_counter_auditor_report.txt",
    "162_benchmark_reporting_inventory_report.txt",
    "163_benchmark_terminology_harmonizer_report.txt",
    "164_benchmark_release_validator_report.txt",
    "165_rc1_freeze_manifest_builder_report.txt",
]

REQUIRED_ARTIFACTS = [
    "benchmark_cases_with_candidates_132.json",
    "benchmark_cases_with_candidates_132.jsonl",
    "benchmark_scored_results_133.json",
    "benchmark_scored_results_133.jsonl",
    "production_validation_results_137.json",
    "production_validation_results_137.jsonl",
    "post_merge_regression_rerun_152.json",
    "post_merge_regression_rerun_152.jsonl",
    "benchmark_reporting_inventory_162.json",
    "benchmark_reporting_inventory_162.jsonl",
    "benchmark_terminology_harmonization_163.json",
    "benchmark_terminology_harmonization_163.jsonl",
    "benchmark_release_validation_164.json",
    "benchmark_release_validation_164.jsonl",
    "rc1_freeze_manifest_165.json",
    "rc1_freeze_manifest_165.jsonl",
]

EXPECTED_BENCHMARK_COUNT = 20
EXPECTED_FREEZE_RECOMMENDATION = "APPROVE_RC1_FREEZE"


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def read_json(path: Path) -> Optional[Any]:
    if not path.exists():
        return None

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except Exception:
        return None


def count_records(payload: Any) -> Optional[int]:
    if isinstance(payload, list):
        return len(payload)

    if isinstance(payload, dict):
        for key in [
            "all_cases",
            "records",
            "cases",
            "benchmark_cases",
            "results",
            "scored_results",
            "validation_results",
        ]:
            value = payload.get(key)
            if isinstance(value, list):
                return len(value)

    return None


def extract_status(payload: Any) -> Optional[str]:
    if not isinstance(payload, dict):
        return None

    for key in ["status", "overall_status", "validation_status", "release_status"]:
        value = payload.get(key)
        if isinstance(value, str):
            return value

    for nested_key in ["summary", "metadata", "status_summary"]:
        nested = payload.get(nested_key)
        if isinstance(nested, dict):
            for key in ["status", "overall_status", "validation_status", "release_status"]:
                value = nested.get(key)
                if isinstance(value, str):
                    return value

    return None


def file_record(path: Path) -> Dict[str, Any]:
    return {
        "name": path.name,
        "path": str(path),
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else None,
        "last_modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
        if path.exists()
        else None,
    }


def discover_script_for_number(number: int) -> Optional[Path]:
    matches = sorted(SCRIPTS_DIR.glob(f"{number}_*.py"))
    if matches:
        return matches[0]
    return None


def build_script_inventory() -> List[Dict[str, Any]]:
    inventory = []

    for number in REQUIRED_SCRIPT_NUMBERS:
        path = discover_script_for_number(number)
        if path is None:
            inventory.append(
                {
                    "script_number": number,
                    "name": None,
                    "path": None,
                    "exists": False,
                    "size_bytes": None,
                    "last_modified": None,
                }
            )
        else:
            record = file_record(path)
            record["script_number"] = number
            inventory.append(record)

    return inventory


def build_named_inventory(names: List[str], base_dir: Path) -> List[Dict[str, Any]]:
    return [file_record(base_dir / name) for name in names]


def build_manifest() -> Dict[str, Any]:
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    script_inventory = build_script_inventory()
    report_inventory = build_named_inventory(REQUIRED_REPORTS, BENCHMARK_DIR)
    artifact_inventory = build_named_inventory(REQUIRED_ARTIFACTS, BENCHMARK_DIR)

    benchmark_132 = read_json(BENCHMARK_DIR / "benchmark_cases_with_candidates_132.json")
    scored_133 = read_json(BENCHMARK_DIR / "benchmark_scored_results_133.json")
    validation_137 = read_json(BENCHMARK_DIR / "production_validation_results_137.json")
    regression_152 = read_json(BENCHMARK_DIR / "post_merge_regression_rerun_152.json")
    release_164 = read_json(BENCHMARK_DIR / "benchmark_release_validation_164.json")
    freeze_165 = read_json(BENCHMARK_DIR / "rc1_freeze_manifest_165.json")

    detected_132_count = count_records(benchmark_132)
    detected_133_count = count_records(scored_133)

    statuses = {
        "137_production_validation": extract_status(validation_137),
        "152_post_merge_regression": extract_status(regression_152),
        "164_release_validation": extract_status(release_164),
        "165_freeze_manifest": extract_status(freeze_165),
    }

    freeze_recommendation = None
    if isinstance(freeze_165, dict):
        freeze_recommendation = freeze_165.get("freeze_recommendation")

    missing_scripts = [item for item in script_inventory if not item["exists"]]
    missing_reports = [item for item in report_inventory if not item["exists"]]
    missing_artifacts = [item for item in artifact_inventory if not item["exists"]]

    checks = {
        "required_scripts_exist": len(missing_scripts) == 0,
        "required_reports_exist": len(missing_reports) == 0,
        "required_artifacts_exist": len(missing_artifacts) == 0,
        "script_132_benchmark_count_is_20": detected_132_count == EXPECTED_BENCHMARK_COUNT,
        "script_133_scored_count_is_20": detected_133_count == EXPECTED_BENCHMARK_COUNT,
        "script_164_passed": statuses["164_release_validation"] == "PASSED",
        "script_165_passed": statuses["165_freeze_manifest"] == "PASSED",
        "freeze_recommendation_approved": freeze_recommendation == EXPECTED_FREEZE_RECOMMENDATION,
    }

    passed = all(checks.values())

    return {
        "generated": now_iso(),
        "script": SCRIPT_NAME,
        "release": RELEASE_NAME,
        "mode": MODE,
        "status": "PASSED" if passed else "REVIEW_REQUIRED",
        "safety": {
            "read_only": True,
            "benchmark_modified": False,
            "schema_modified": False,
            "scoring_modified": False,
            "production_scripts_modified": False,
            "script_132_modified": False,
        },
        "package_summary": {
            "required_script_count": len(REQUIRED_SCRIPT_NUMBERS),
            "required_report_count": len(REQUIRED_REPORTS),
            "required_artifact_count": len(REQUIRED_ARTIFACTS),
            "missing_script_count": len(missing_scripts),
            "missing_report_count": len(missing_reports),
            "missing_artifact_count": len(missing_artifacts),
            "detected_script_132_records": detected_132_count,
            "detected_script_133_records": detected_133_count,
            "freeze_recommendation": freeze_recommendation,
        },
        "validation_status": statuses,
        "checks": checks,
        "script_inventory": script_inventory,
        "report_inventory": report_inventory,
        "artifact_inventory": artifact_inventory,
        "missing_scripts": missing_scripts,
        "missing_reports": missing_reports,
        "missing_artifacts": missing_artifacts,
        "final_package_recommendation": (
            "RC1_FINAL_PACKAGE_COMPLETE"
            if passed
            else "RC1_FINAL_PACKAGE_REVIEW_REQUIRED"
        ),
    }


def write_outputs(manifest: Dict[str, Any]) -> None:
    with OUTPUT_JSON.open("w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)

    with OUTPUT_JSONL.open("w", encoding="utf-8") as file:
        file.write(json.dumps(manifest) + "\n")

    lines: List[str] = []
    lines.append("RC1 Final Package Auditor 166")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {manifest['generated']}")
    lines.append(f"Script:    {manifest['script']}")
    lines.append(f"Release:   {manifest['release']}")
    lines.append(f"Mode:      {manifest['mode']}")
    lines.append(f"Status:    {manifest['status']}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 100)
    for key, value in manifest["safety"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {value}")

    lines.append("")
    lines.append("Package Summary")
    lines.append("-" * 100)
    summary = manifest["package_summary"]
    for key, value in summary.items():
        lines.append(f"{key.replace('_', ' ').title():45} {value}")

    lines.append("")
    lines.append("Validation Status")
    lines.append("-" * 100)
    for key, value in manifest["validation_status"].items():
        lines.append(f"{key:45} {value}")

    lines.append("")
    lines.append("Final Package Checks")
    lines.append("-" * 100)
    for key, value in manifest["checks"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {'PASSED' if value else 'REVIEW_REQUIRED'}")

    lines.append("")
    lines.append("Script Inventory")
    lines.append("-" * 100)
    for item in manifest["script_inventory"]:
        label = item["name"] if item["name"] else f"{item['script_number']}_*.py"
        lines.append(f"{label:70} {'PRESENT' if item['exists'] else 'MISSING'}")

    lines.append("")
    lines.append("Report Inventory")
    lines.append("-" * 100)
    for item in manifest["report_inventory"]:
        lines.append(f"{item['name']:70} {'PRESENT' if item['exists'] else 'MISSING'}")

    lines.append("")
    lines.append("Artifact Inventory")
    lines.append("-" * 100)
    for item in manifest["artifact_inventory"]:
        lines.append(f"{item['name']:70} {'PRESENT' if item['exists'] else 'MISSING'}")

    lines.append("")
    lines.append("Final Package Recommendation")
    lines.append("-" * 100)
    lines.append(manifest["final_package_recommendation"])

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    with OUTPUT_REPORT.open("w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def main() -> int:
    manifest = build_manifest()
    write_outputs(manifest)

    print("")
    print("RC1 Final Package Auditor 166")
    print("=" * 80)
    print(f"Status: {manifest['status']}")
    print(f"Final package recommendation: {manifest['final_package_recommendation']}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")

    return 0 if manifest["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
