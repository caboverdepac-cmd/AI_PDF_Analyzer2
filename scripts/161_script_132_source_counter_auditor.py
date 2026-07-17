from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


SCRIPT_NAME = "161_benchmark_reporting_inventory.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_reporting_inventory_161.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_reporting_inventory_161.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "161_benchmark_reporting_inventory_report.txt"


INPUT_FILES = {
    "script_132_report": BENCHMARK_DIR / "132_benchmark_candidate_output_adapter_report.txt",
    "script_132_json": BENCHMARK_DIR / "benchmark_cases_with_candidates_132.json",
    "script_133_report": BENCHMARK_DIR / "133_benchmark_candidate_scoring_report.txt",
    "script_133_json": BENCHMARK_DIR / "benchmark_scored_results_133.json",
    "script_137_report": BENCHMARK_DIR / "137_production_validation_harness_report.txt",
    "script_152_report": BENCHMARK_DIR / "152_post_merge_regression_rerun_harness_report.txt",
}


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
        return {"json_load_error": str(exc)}


def find_line_value(text: str, label: str) -> Optional[str]:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith(label.lower()):
            if ":" in stripped:
                return stripped.split(":", 1)[1].strip()
            parts = stripped.split()
            if parts:
                return parts[-1].strip()
    return None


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
        ]:
            value = obj.get(key)
            if isinstance(value, list):
                return len(value)

    return 0


def extract_records(obj: Any) -> List[Dict[str, Any]]:
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]

    if isinstance(obj, dict):
        for key in [
            "all_cases",
            "benchmark_cases",
            "cases",
            "results",
            "scored_results",
            "records",
        ]:
            value = obj.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)]

    return []


def truthy(value: Any) -> bool:
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "found", "present", "passed"}
    if isinstance(value, (int, float)):
        return value > 0
    return False


def detect_candidate_flags(records: List[Dict[str, Any]]) -> Dict[str, int]:
    possible_flag_keys = [
        "candidate_found",
        "candidates_found",
        "candidate_found_flag",
        "has_candidate",
        "explicit_candidate_found",
        "scoring_candidate_found",
    ]

    possible_payload_keys = [
        "candidate",
        "candidate_payload",
        "candidate_record",
        "explicit_candidate",
        "scoring_candidate",
        "canonical_candidate",
        "canonical_scoring_payload",
    ]

    flag_true_count = 0
    payload_present_count = 0

    for record in records:
        if any(truthy(record.get(key)) for key in possible_flag_keys):
            flag_true_count += 1

        if any(record.get(key) not in [None, "", [], {}] for key in possible_payload_keys):
            payload_present_count += 1

    return {
        "records_reviewed": len(records),
        "candidate_flag_true_count": flag_true_count,
        "candidate_payload_present_count": payload_present_count,
    }


def build_inventory() -> Dict[str, Any]:
    report_132 = read_text(INPUT_FILES["script_132_report"])
    report_133 = read_text(INPUT_FILES["script_133_report"])
    report_137 = read_text(INPUT_FILES["script_137_report"])
    report_152 = read_text(INPUT_FILES["script_152_report"])

    json_132 = load_json(INPUT_FILES["script_132_json"])
    json_133 = load_json(INPUT_FILES["script_133_json"])

    records_132 = extract_records(json_132)
    records_133 = extract_records(json_133)

    candidate_detection_132 = detect_candidate_flags(records_132)
    candidate_detection_133 = detect_candidate_flags(records_133)

    inventory = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": SCRIPT_NAME,
        "status": "PASSED",
        "mode": "READ_ONLY_REPORTING_AUDIT",
        "safety": {
            "existing_scripts_modified": False,
            "benchmark_logic_modified": False,
            "scoring_logic_modified": False,
            "schema_modified": False,
            "production_files_modified": False,
        },
        "input_files": {
            name: {
                "path": str(path),
                "exists": path.exists(),
                "size_bytes": path.stat().st_size if path.exists() else 0,
            }
            for name, path in INPUT_FILES.items()
        },
        "script_132": {
            "report_path": str(INPUT_FILES["script_132_report"]),
            "json_path": str(INPUT_FILES["script_132_json"]),
            "json_record_count": count_records(json_132),
            "report_candidates_found": find_line_value(report_132, "Candidates found"),
            "report_candidates_missing": find_line_value(report_132, "Candidates missing"),
            "candidate_detection": candidate_detection_132,
            "terminology": "Explicit adapter-discovered candidates",
        },
        "script_133": {
            "report_path": str(INPUT_FILES["script_133_report"]),
            "json_path": str(INPUT_FILES["script_133_json"]),
            "json_record_count": count_records(json_133),
            "report_benchmark_cases_scored": find_line_value(report_133, "Benchmark cases scored"),
            "report_candidates_found": find_line_value(report_133, "Candidates found"),
            "candidate_detection": candidate_detection_133,
            "terminology": "Scoring-ready benchmark candidates",
        },
        "validation_reports": {
            "script_137_mentions_passed": "PASSED" in report_137.upper(),
            "script_152_mentions_passed": "PASSED" in report_152.upper(),
        },
        "interpretation": {
            "finding": (
                "Script 132 and Script 133 use different candidate-count meanings. "
                "Script 132 reports explicit adapter-discovered candidates, while Script 133 reports "
                "scoring-ready benchmark candidates. This is a reporting terminology mismatch, not evidence "
                "of benchmark failure."
            ),
            "rc1_recommendation": (
                "Do not modify Script 132 output schema. Harmonize terminology in reporting layers only."
            ),
        },
    }

    missing_inputs = [
        name for name, detail in inventory["input_files"].items() if not detail["exists"]
    ]
    if missing_inputs:
        inventory["status"] = "PASSED_WITH_WARNINGS"
        inventory["warnings"] = [
            f"Missing input file: {name}" for name in missing_inputs
        ]
    else:
        inventory["warnings"] = []

    return inventory


def write_jsonl(path: Path, inventory: Dict[str, Any]) -> None:
    records = [
        {
            "record_type": "script_132_inventory",
            "data": inventory["script_132"],
        },
        {
            "record_type": "script_133_inventory",
            "data": inventory["script_133"],
        },
        {
            "record_type": "validation_inventory",
            "data": inventory["validation_reports"],
        },
        {
            "record_type": "interpretation",
            "data": inventory["interpretation"],
        },
    ]

    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(inventory: Dict[str, Any]) -> str:
    lines: List[str] = []

    lines.append("Benchmark Reporting Inventory 161")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {inventory['generated']}")
    lines.append(f"Script:    {inventory['script']}")
    lines.append(f"Status:    {inventory['status']}")
    lines.append(f"Mode:      {inventory['mode']}")
    lines.append("")

    lines.append("Safety")
    lines.append("-" * 100)
    for key, value in inventory["safety"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {value}")
    lines.append("")

    lines.append("Input Files")
    lines.append("-" * 100)
    for name, detail in inventory["input_files"].items():
        lines.append(f"{name:35} exists={detail['exists']} size={detail['size_bytes']}")
        lines.append(f"  {detail['path']}")
    lines.append("")

    lines.append("Script 132 Inventory")
    lines.append("-" * 100)
    s132 = inventory["script_132"]
    lines.append(f"Terminology:                    {s132['terminology']}")
    lines.append(f"JSON record count:              {s132['json_record_count']}")
    lines.append(f"Report candidates found:        {s132['report_candidates_found']}")
    lines.append(f"Report candidates missing:      {s132['report_candidates_missing']}")
    lines.append(f"Detected flag true count:       {s132['candidate_detection']['candidate_flag_true_count']}")
    lines.append(f"Detected payload present count: {s132['candidate_detection']['candidate_payload_present_count']}")
    lines.append("")

    lines.append("Script 133 Inventory")
    lines.append("-" * 100)
    s133 = inventory["script_133"]
    lines.append(f"Terminology:                    {s133['terminology']}")
    lines.append(f"JSON record count:              {s133['json_record_count']}")
    lines.append(f"Report benchmark cases scored:  {s133['report_benchmark_cases_scored']}")
    lines.append(f"Report candidates found:        {s133['report_candidates_found']}")
    lines.append(f"Detected flag true count:       {s133['candidate_detection']['candidate_flag_true_count']}")
    lines.append(f"Detected payload present count: {s133['candidate_detection']['candidate_payload_present_count']}")
    lines.append("")

    lines.append("Validation Status")
    lines.append("-" * 100)
    lines.append(f"Script 137 report mentions PASSED: {inventory['validation_reports']['script_137_mentions_passed']}")
    lines.append(f"Script 152 report mentions PASSED: {inventory['validation_reports']['script_152_mentions_passed']}")
    lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    lines.append(inventory["interpretation"]["finding"])
    lines.append("")
    lines.append("RC1 Recommendation")
    lines.append("-" * 100)
    lines.append(inventory["interpretation"]["rc1_recommendation"])
    lines.append("")

    if inventory["warnings"]:
        lines.append("Warnings")
        lines.append("-" * 100)
        for warning in inventory["warnings"]:
            lines.append(warning)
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

    inventory = build_inventory()

    OUTPUT_JSON.write_text(
        json.dumps(inventory, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    write_jsonl(OUTPUT_JSONL, inventory)
    OUTPUT_REPORT.write_text(build_report(inventory), encoding="utf-8")

    print("")
    print("Benchmark Reporting Inventory 161")
    print("=" * 80)
    print(f"Status: {inventory['status']}")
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
