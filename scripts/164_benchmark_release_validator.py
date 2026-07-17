from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


SCRIPT_NAME = "164_benchmark_release_validator.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_release_validation_164.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_release_validation_164.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "164_benchmark_release_validator_report.txt"


REQUIRED_SCRIPTS = {
    "132_adapter": SCRIPTS_DIR / "132_benchmark_candidate_output_adapter.py",
    "133_scoring": SCRIPTS_DIR / "133_benchmark_candidate_scoring_engine.py",
    "137_validation": SCRIPTS_DIR / "137_production_validation_harness.py",
    "152_regression": SCRIPTS_DIR / "152_post_merge_regression_rerun_harness.py",
    "162_reporting_inventory": SCRIPTS_DIR / "162_benchmark_reporting_inventory.py",
    "163_terminology_harmonizer": SCRIPTS_DIR / "163_benchmark_terminology_harmonizer.py",
}

REQUIRED_ARTIFACTS = {
    "132_json": BENCHMARK_DIR / "benchmark_cases_with_candidates_132.json",
    "132_report": BENCHMARK_DIR / "132_benchmark_candidate_output_adapter_report.txt",
    "133_json": BENCHMARK_DIR / "benchmark_scored_results_133.json",
    "133_report": BENCHMARK_DIR / "133_benchmark_candidate_scoring_report.txt",
    "137_json": BENCHMARK_DIR / "production_validation_results_137.json",
    "137_report": BENCHMARK_DIR / "137_production_validation_harness_report.txt",
    "152_report": BENCHMARK_DIR / "152_post_merge_regression_rerun_harness_report.txt",
    "162_json": BENCHMARK_DIR / "benchmark_reporting_inventory_162.json",
    "162_report": BENCHMARK_DIR / "162_benchmark_reporting_inventory_report.txt",
    "163_json": BENCHMARK_DIR / "benchmark_terminology_harmonization_163.json",
    "163_report": BENCHMARK_DIR / "163_benchmark_terminology_harmonizer_report.txt",
}


EXPECTED_BENCHMARK_CASE_COUNT = 20


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def load_json(path: Path) -> Any:
    if not path.exists():
        return None

    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:
        return {
            "json_load_error": str(exc),
            "path": str(path),
        }


def count_records(obj: Any) -> int:
    if isinstance(obj, list):
        return len(obj)

    if isinstance(obj, dict):
        for key in [
            "all_cases",
            "benchmark_cases",
            "cases",
            "results",
            "scored_results",
            "records",
            "validation_results",
        ]:
            value = obj.get(key)
            if isinstance(value, list):
                return len(value)

    return 0


def status_from_json(obj: Any) -> Optional[str]:
    if isinstance(obj, dict):
        status = obj.get("status")
        if isinstance(status, str):
            return status
    return None


def report_mentions_passed(path: Path) -> bool:
    text = read_text(path)
    return "PASSED" in text.upper()


def artifact_detail(path: Path) -> Dict[str, Any]:
    return {
        "path": str(path),
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
    }


def build_release_validation() -> Dict[str, Any]:
    artifact_details = {
        name: artifact_detail(path)
        for name, path in REQUIRED_ARTIFACTS.items()
    }

    script_details = {
        name: artifact_detail(path)
        for name, path in REQUIRED_SCRIPTS.items()
    }

    json_132 = load_json(REQUIRED_ARTIFACTS["132_json"])
    json_133 = load_json(REQUIRED_ARTIFACTS["133_json"])
    json_137 = load_json(REQUIRED_ARTIFACTS["137_json"])
    json_162 = load_json(REQUIRED_ARTIFACTS["162_json"])
    json_163 = load_json(REQUIRED_ARTIFACTS["163_json"])

    count_132 = count_records(json_132)
    count_133 = count_records(json_133)

    checks: List[Dict[str, Any]] = []

    def add_check(name: str, passed: bool, detail: str) -> None:
        checks.append(
            {
                "name": name,
                "passed": passed,
                "detail": detail,
            }
        )

    missing_scripts = [
        name for name, detail in script_details.items() if not detail["exists"]
    ]
    missing_artifacts = [
        name for name, detail in artifact_details.items() if not detail["exists"]
    ]

    add_check(
        "Required scripts exist",
        not missing_scripts,
        "Missing scripts: " + ", ".join(missing_scripts) if missing_scripts else "All required scripts exist.",
    )

    add_check(
        "Required artifacts exist",
        not missing_artifacts,
        "Missing artifacts: " + ", ".join(missing_artifacts) if missing_artifacts else "All required artifacts exist.",
    )

    add_check(
        "Script 132 benchmark record count is 20",
        count_132 == EXPECTED_BENCHMARK_CASE_COUNT,
        f"Detected Script 132 JSON record count: {count_132}",
    )

    add_check(
        "Script 133 benchmark record count is 20",
        count_133 == EXPECTED_BENCHMARK_CASE_COUNT,
        f"Detected Script 133 JSON record count: {count_133}",
    )

    add_check(
        "Script 137 validation report passed",
        report_mentions_passed(REQUIRED_ARTIFACTS["137_report"]),
        f"Report path: {REQUIRED_ARTIFACTS['137_report']}",
    )

    add_check(
        "Script 152 regression report passed",
        report_mentions_passed(REQUIRED_ARTIFACTS["152_report"]),
        f"Report path: {REQUIRED_ARTIFACTS['152_report']}",
    )

    add_check(
        "Script 162 reporting inventory passed",
        status_from_json(json_162) == "PASSED",
        f"Script 162 status: {status_from_json(json_162)}",
    )

    add_check(
        "Script 163 terminology harmonizer passed",
        status_from_json(json_163) == "PASSED",
        f"Script 163 status: {status_from_json(json_163)}",
    )

    terminology_present = False
    if isinstance(json_163, dict):
        terminology_map = json_163.get("terminology_map")
        terminology_present = isinstance(terminology_map, list) and len(terminology_map) > 0

    add_check(
        "Terminology map present",
        terminology_present,
        "Terminology map exists in Script 163 output." if terminology_present else "Terminology map missing from Script 163 output.",
    )

    all_checks_passed = all(check["passed"] for check in checks)

    release_validation = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": SCRIPT_NAME,
        "status": "PASSED" if all_checks_passed else "REVIEW_REQUIRED",
        "mode": "READ_ONLY_RC1_RELEASE_VALIDATION",
        "release_checkpoint": "AI_PDF_Analyzer RC1",
        "safety": {
            "existing_scripts_modified": False,
            "benchmark_logic_modified": False,
            "scoring_logic_modified": False,
            "schema_modified": False,
            "production_files_modified": False,
        },
        "expected_benchmark_case_count": EXPECTED_BENCHMARK_CASE_COUNT,
        "script_inventory": script_details,
        "artifact_inventory": artifact_details,
        "detected_counts": {
            "script_132_records": count_132,
            "script_133_records": count_133,
            "script_137_status": status_from_json(json_137),
            "script_162_status": status_from_json(json_162),
            "script_163_status": status_from_json(json_163),
        },
        "checks": checks,
        "rc1_release_interpretation": {
            "summary": (
                "RC1 benchmark reporting harmonization is ready if all checks pass. "
                "Candidate terminology has been clarified without changing benchmark logic, "
                "scoring logic, schemas, or production outputs."
            ),
            "candidate_count_interpretation": (
                "Script 132 reports explicit adapter-discovered candidates. "
                "Script 133 reports scoring-ready benchmark candidates. "
                "The difference is expected and should not be treated as a benchmark failure."
            ),
            "freeze_recommendation": (
                "If status is PASSED, the benchmark reporting layer is suitable for RC1 freeze documentation."
            ),
        },
    }

    return release_validation


def write_jsonl(path: Path, release_validation: Dict[str, Any]) -> None:
    records = [
        {
            "record_type": "release_checkpoint",
            "data": {
                "release_checkpoint": release_validation["release_checkpoint"],
                "status": release_validation["status"],
                "generated": release_validation["generated"],
            },
        },
        {
            "record_type": "detected_counts",
            "data": release_validation["detected_counts"],
        },
        {
            "record_type": "checks",
            "data": release_validation["checks"],
        },
        {
            "record_type": "rc1_release_interpretation",
            "data": release_validation["rc1_release_interpretation"],
        },
    ]

    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(release_validation: Dict[str, Any]) -> str:
    lines: List[str] = []

    lines.append("Benchmark Release Validator 164")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {release_validation['generated']}")
    lines.append(f"Script:    {release_validation['script']}")
    lines.append(f"Status:    {release_validation['status']}")
    lines.append(f"Mode:      {release_validation['mode']}")
    lines.append(f"Release:   {release_validation['release_checkpoint']}")
    lines.append("")

    lines.append("Safety")
    lines.append("-" * 100)
    for key, value in release_validation["safety"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {value}")
    lines.append("")

    lines.append("Expected Benchmark Case Count")
    lines.append("-" * 100)
    lines.append(str(release_validation["expected_benchmark_case_count"]))
    lines.append("")

    lines.append("Detected Counts")
    lines.append("-" * 100)
    for key, value in release_validation["detected_counts"].items():
        lines.append(f"{key.replace('_', ' ').title():35} {value}")
    lines.append("")

    lines.append("Release Checks")
    lines.append("-" * 100)
    for check in release_validation["checks"]:
        status = "PASSED" if check["passed"] else "FAILED"
        lines.append(f"{status:10} {check['name']}")
        lines.append(f"           {check['detail']}")
    lines.append("")

    lines.append("Script Inventory")
    lines.append("-" * 100)
    for name, detail in release_validation["script_inventory"].items():
        lines.append(f"{name:35} exists={detail['exists']} size={detail['size_bytes']}")
        lines.append(f"  {detail['path']}")
    lines.append("")

    lines.append("Artifact Inventory")
    lines.append("-" * 100)
    for name, detail in release_validation["artifact_inventory"].items():
        lines.append(f"{name:35} exists={detail['exists']} size={detail['size_bytes']}")
        lines.append(f"  {detail['path']}")
    lines.append("")

    lines.append("RC1 Release Interpretation")
    lines.append("-" * 100)
    interpretation = release_validation["rc1_release_interpretation"]
    lines.append(interpretation["summary"])
    lines.append("")
    lines.append(interpretation["candidate_count_interpretation"])
    lines.append("")
    lines.append(interpretation["freeze_recommendation"])
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    return "\n".join(lines)


def main() -> int:
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    release_validation = build_release_validation()

    OUTPUT_JSON.write_text(
        json.dumps(release_validation, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    write_jsonl(OUTPUT_JSONL, release_validation)
    OUTPUT_REPORT.write_text(build_report(release_validation), encoding="utf-8")

    print("")
    print("Benchmark Release Validator 164")
    print("=" * 80)
    print(f"Status: {release_validation['status']}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
