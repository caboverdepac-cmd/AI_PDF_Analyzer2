# 165_rc1_freeze_manifest_builder.py
# AI_PDF_Analyzer RC1 Freeze Manifest Builder
# READ-ONLY SCRIPT
#
# Purpose:
#   Generate a formal RC1 freeze manifest after benchmark reporting harmonization.
#
# Safety:
#   - Does not modify benchmark corpus
#   - Does not modify schemas
#   - Does not modify scoring logic
#   - Does not modify production scripts
#   - Writes only new Script 165 manifest/report artifacts

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


SCRIPT_ID = "165"
SCRIPT_NAME = "165_rc1_freeze_manifest_builder.py"
RELEASE_NAME = "AI_PDF_Analyzer RC1"
MODE = "READ_ONLY_RC1_FREEZE_DOCUMENTATION"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

OUTPUT_JSON = BENCHMARK_DIR / "rc1_freeze_manifest_165.json"
OUTPUT_JSONL = BENCHMARK_DIR / "rc1_freeze_manifest_165.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "165_rc1_freeze_manifest_builder_report.txt"

REQUIRED_SCRIPTS = [
    "132_benchmark_candidate_output_adapter.py",
    "133_benchmark_candidate_scoring_engine.py",
    "137_production_validation_harness.py",
    "152_post_merge_regression_rerun_harness.py",
    "162_benchmark_reporting_inventory.py",
    "163_benchmark_terminology_harmonizer.py",
    "164_benchmark_release_validator.py",
]

EXPECTED_ARTIFACTS = [
    "benchmark_cases_with_candidates_132.json",
    "benchmark_scored_results_133.json",
    "production_validation_results_137.json",
    "benchmark_reporting_inventory_162.json",
    "benchmark_terminology_harmonization_163.json",
    "benchmark_release_validation_164.json",
]

EXPECTED_COVERAGE_CATEGORIES = [
    "FOLLOWUP_DECISION",
    "TEST_ORDERING",
    "DIAGNOSIS",
    "CHRONIC_ILLNESS",
    "MEDICATION_MANAGEMENT",
    "PROCEDURE_PLANNING",
    "RISK_DISCUSSION",
]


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

    metadata = payload.get("metadata")
    if isinstance(metadata, dict):
        for key in ["status", "overall_status", "validation_status", "release_status"]:
            value = metadata.get(key)
            if isinstance(value, str):
                return value

    summary = payload.get("summary")
    if isinstance(summary, dict):
        for key in ["status", "overall_status", "validation_status", "release_status"]:
            value = summary.get(key)
            if isinstance(value, str):
                return value

    return None


def find_categories(payload: Any) -> List[str]:
    found = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ["gap_category", "category", "benchmark_category"]:
                    if isinstance(item, str):
                        found.add(item)
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(payload)
    return sorted(found)


def file_inventory(paths: List[Path]) -> List[Dict[str, Any]]:
    inventory = []

    for path in paths:
        inventory.append(
            {
                "path": str(path),
                "exists": path.exists(),
                "size_bytes": path.stat().st_size if path.exists() else None,
                "last_modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
                if path.exists()
                else None,
            }
        )

    return inventory


def build_manifest() -> Dict[str, Any]:
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    script_paths = [SCRIPTS_DIR / name for name in REQUIRED_SCRIPTS]
    artifact_paths = [BENCHMARK_DIR / name for name in EXPECTED_ARTIFACTS]

    benchmark_132 = read_json(BENCHMARK_DIR / "benchmark_cases_with_candidates_132.json")
    scored_133 = read_json(BENCHMARK_DIR / "benchmark_scored_results_133.json")
    validation_137 = read_json(BENCHMARK_DIR / "production_validation_results_137.json")
    reporting_162 = read_json(BENCHMARK_DIR / "benchmark_reporting_inventory_162.json")
    harmonizer_163 = read_json(BENCHMARK_DIR / "benchmark_terminology_harmonization_163.json")
    release_164 = read_json(BENCHMARK_DIR / "benchmark_release_validation_164.json")

    detected_categories = sorted(
        set(find_categories(benchmark_132 or []))
        | set(find_categories(scored_133 or []))
        | set(find_categories(validation_137 or []))
    )

    script_inventory = file_inventory(script_paths)
    artifact_inventory = file_inventory(artifact_paths)

    missing_scripts = [item["path"] for item in script_inventory if not item["exists"]]
    missing_artifacts = [item["path"] for item in artifact_inventory if not item["exists"]]

    detected_132_count = count_records(benchmark_132)
    detected_133_count = count_records(scored_133)

    statuses = {
        "script_132": extract_status(benchmark_132),
        "script_133": extract_status(scored_133),
        "script_137": extract_status(validation_137),
        "script_162": extract_status(reporting_162),
        "script_163": extract_status(harmonizer_163),
        "script_164": extract_status(release_164),
    }

    required_statuses_passed = all(
        status in ["PASSED", "PASS", "PASSED_WITH_WARNINGS"]
        for status in [
            statuses["script_137"],
            statuses["script_162"],
            statuses["script_163"],
            statuses["script_164"],
        ]
        if status is not None
    )

    corpus_count_valid = detected_132_count == 20
    scored_count_valid = detected_133_count == 20 or detected_133_count is None
    categories_valid = all(category in detected_categories for category in EXPECTED_COVERAGE_CATEGORIES)

    freeze_ready = (
        len(missing_scripts) == 0
        and len(missing_artifacts) == 0
        and corpus_count_valid
        and scored_count_valid
        and categories_valid
        and required_statuses_passed
    )

    manifest = {
        "generated": now_iso(),
        "script": SCRIPT_NAME,
        "release": RELEASE_NAME,
        "mode": MODE,
        "status": "PASSED" if freeze_ready else "REVIEW_REQUIRED",
        "safety": {
            "read_only": True,
            "benchmark_modified": False,
            "schema_modified": False,
            "scoring_modified": False,
            "production_scripts_modified": False,
            "script_132_modified": False,
        },
        "rc1_baseline": {
            "benchmark_corpus_size_expected": 20,
            "benchmark_corpus_size_detected_132": detected_132_count,
            "benchmark_scored_count_detected_133": detected_133_count,
            "coverage_categories_expected": EXPECTED_COVERAGE_CATEGORIES,
            "coverage_categories_detected": detected_categories,
        },
        "validation_status": statuses,
        "script_inventory": script_inventory,
        "artifact_inventory": artifact_inventory,
        "freeze_checks": {
            "required_scripts_exist": len(missing_scripts) == 0,
            "required_artifacts_exist": len(missing_artifacts) == 0,
            "benchmark_corpus_size_is_20": corpus_count_valid,
            "scored_benchmark_count_is_20_or_unavailable": scored_count_valid,
            "coverage_categories_present": categories_valid,
            "required_validation_statuses_passed": required_statuses_passed,
        },
        "known_rc1_decision": {
            "script_132_action": "DO_NOT_MODIFY",
            "script_132_output_schema_action": "DO_NOT_MODIFY",
            "reason": (
                "Prior replacement attempt caused Script 133, Script 137, and Script 152 failures. "
                "Restoring original Script 132 returned the benchmark pipeline to passing status."
            ),
            "terminology_resolution": (
                "Script 132 reports explicit adapter-discovered candidates. "
                "Script 133 reports scoring-ready benchmark candidates. "
                "This is a reporting terminology difference, not a benchmark failure."
            ),
        },
        "freeze_recommendation": (
            "APPROVE_RC1_FREEZE"
            if freeze_ready
            else "REVIEW_REQUIRED_BEFORE_RC1_FREEZE"
        ),
        "missing_scripts": missing_scripts,
        "missing_artifacts": missing_artifacts,
    }

    return manifest


def write_outputs(manifest: Dict[str, Any]) -> None:
    with OUTPUT_JSON.open("w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)

    with OUTPUT_JSONL.open("w", encoding="utf-8") as file:
        file.write(json.dumps(manifest) + "\n")

    lines = []
    lines.append("RC1 Freeze Manifest Builder 165")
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
    lines.append("RC1 Baseline")
    lines.append("-" * 100)
    baseline = manifest["rc1_baseline"]
    lines.append(f"Expected benchmark corpus size:              {baseline['benchmark_corpus_size_expected']}")
    lines.append(f"Detected Script 132 benchmark records:       {baseline['benchmark_corpus_size_detected_132']}")
    lines.append(f"Detected Script 133 scored records:          {baseline['benchmark_scored_count_detected_133']}")
    lines.append("")
    lines.append("Coverage Categories")
    lines.append("-" * 100)
    for category in baseline["coverage_categories_expected"]:
        present = category in baseline["coverage_categories_detected"]
        lines.append(f"{category:45} {'PRESENT' if present else 'MISSING'}")
    lines.append("")
    lines.append("Validation Status")
    lines.append("-" * 100)
    for key, value in manifest["validation_status"].items():
        lines.append(f"{key:45} {value}")
    lines.append("")
    lines.append("Freeze Checks")
    lines.append("-" * 100)
    for key, value in manifest["freeze_checks"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {'PASSED' if value else 'REVIEW_REQUIRED'}")
    lines.append("")
    lines.append("Known RC1 Decision")
    lines.append("-" * 100)
    decision = manifest["known_rc1_decision"]
    lines.append(f"Script 132 Action: {decision['script_132_action']}")
    lines.append(f"Script 132 Schema: {decision['script_132_output_schema_action']}")
    lines.append("")
    lines.append(decision["reason"])
    lines.append("")
    lines.append(decision["terminology_resolution"])
    lines.append("")
    lines.append("Freeze Recommendation")
    lines.append("-" * 100)
    lines.append(manifest["freeze_recommendation"])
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
    print("RC1 Freeze Manifest Builder 165")
    print("=" * 80)
    print(f"Status: {manifest['status']}")
    print(f"Freeze recommendation: {manifest['freeze_recommendation']}")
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
