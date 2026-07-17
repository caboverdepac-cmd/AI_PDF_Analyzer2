from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


SCRIPT_ID = "152"
SCRIPT_NAME = "Post-Merge Regression Rerun Harness"
SCRIPT_FILENAME = "152_post_merge_regression_rerun_harness.py"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
BENCHMARK_EXECUTION_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

BENCHMARK_SUITE = BENCHMARK_EXECUTION_DIR / "benchmark_regression_suite_136.json"

SCRIPT_132 = SCRIPTS_DIR / "132_benchmark_candidate_output_adapter.py"
SCRIPT_133 = SCRIPTS_DIR / "133_benchmark_candidate_scoring_engine.py"
SCRIPT_137 = SCRIPTS_DIR / "137_production_validation_harness.py"

OUTPUT_132 = BENCHMARK_EXECUTION_DIR / "benchmark_cases_with_candidates_132.json"
OUTPUT_133 = BENCHMARK_EXECUTION_DIR / "benchmark_scored_results_133.json"
OUTPUT_137 = BENCHMARK_EXECUTION_DIR / "production_validation_results_137.json"

OUTPUT_JSON = BENCHMARK_EXECUTION_DIR / "post_merge_regression_rerun_152.json"
OUTPUT_JSONL = BENCHMARK_EXECUTION_DIR / "post_merge_regression_rerun_152.jsonl"
OUTPUT_REPORT = BENCHMARK_EXECUTION_DIR / "152_post_merge_regression_rerun_harness_report.txt"

EXPECTED_BENCHMARK_CASES = 20


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def get_first(record: Dict[str, Any], keys: List[str], default: Any = "") -> Any:
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
    return default


def looks_like_benchmark_record(record: Dict[str, Any]) -> bool:
    category_value = get_first(
        record,
        ["gap_category", "category", "benchmark_category", "case_category", "clinical_category"],
        "",
    )

    evidence_value = get_first(
        record,
        ["clinical_evidence", "evidence", "source_evidence", "benchmark_evidence", "answer", "rebuilt_answer"],
        "",
    )

    id_value = get_first(
        record,
        ["case_id", "benchmark_case_id", "id", "record_id"],
        "",
    )

    return bool(category_value) and (bool(evidence_value) or bool(id_value))


def path_to_string(path: List[Any]) -> str:
    if not path:
        return "<root>"

    parts = []
    for item in path:
        if isinstance(item, int):
            parts.append(f"[{item}]")
        else:
            if parts:
                parts.append(f".{item}")
            else:
                parts.append(str(item))

    return "".join(parts)


def find_benchmark_records(payload: Any) -> Tuple[str, List[Dict[str, Any]]]:
    candidates: List[Tuple[List[Any], List[Dict[str, Any]], int, int]] = []

    preferred_path_names = {
        "all_cases": 120,
        "active_cases": 100,
        "regression_cases": 90,
        "benchmark_cases": 80,
        "cases": 70,
        "records": 60,
        "benchmark_records": 60,
    }

    def path_score(path: List[Any]) -> int:
        score = 0
        for item in path:
            if isinstance(item, str):
                score += preferred_path_names.get(item, 0)
        return score

    def walk(value: Any, path: List[Any]) -> None:
        if isinstance(value, list):
            dict_items = [item for item in value if isinstance(item, dict)]

            if dict_items:
                benchmark_like_count = sum(
                    1 for item in dict_items if looks_like_benchmark_record(item)
                )

                if benchmark_like_count > 0:
                    candidates.append((path, value, benchmark_like_count, path_score(path)))

            for index, item in enumerate(value):
                walk(item, path + [index])

        elif isinstance(value, dict):
            for key, child in value.items():
                walk(child, path + [key])

    walk(payload, [])

    if not candidates:
        raise ValueError("Could not locate benchmark records in benchmark suite.")

    candidates.sort(key=lambda item: (item[3], item[2], len(item[1])), reverse=True)

    path = candidates[0][0]
    records = candidates[0][1]

    return path_to_string(path), records


def run_command(command: List[str], cwd: Path) -> Dict[str, Any]:
    started_at = now_iso()

    completed = subprocess.run(
        command,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        shell=False,
    )

    finished_at = now_iso()

    return {
        "command": " ".join(command),
        "started_at": started_at,
        "finished_at": finished_at,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "status": "PASSED" if completed.returncode == 0 else "FAILED",
    }


def extract_status(payload: Any) -> str:
    if isinstance(payload, dict):
        for status_key in ["harness_status", "status", "validation_status"]:
            direct_status = payload.get(status_key)
            if direct_status:
                return str(direct_status)

        for key in ["validation_summary", "summary", "results", "metadata"]:
            value = payload.get(key)
            if isinstance(value, dict):
                for status_key in ["harness_status", "status", "validation_status"]:
                    nested_status = value.get(status_key)
                    if nested_status:
                        return str(nested_status)

    return "UNKNOWN"


def extract_count(payload: Any, keys: List[str]) -> Any:
    if not isinstance(payload, dict):
        return ""

    for key in keys:
        value = payload.get(key)
        if value not in (None, ""):
            return value

    for value in payload.values():
        if isinstance(value, dict):
            nested = extract_count(value, keys)
            if nested not in (None, ""):
                return nested

    return ""


def build_report(result: Dict[str, Any]) -> str:
    lines = []

    lines.append(f"{SCRIPT_NAME} {SCRIPT_ID}")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated_at']}")
    lines.append(f"Script:    {SCRIPT_FILENAME}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")
    lines.append("Benchmark Corpus")
    lines.append("-" * 100)
    lines.append(f"Benchmark suite:        {BENCHMARK_SUITE}")
    lines.append(f"Detected records path:  {result['benchmark_corpus']['records_path']}")
    lines.append(f"Detected record count:  {result['benchmark_corpus']['record_count']}")
    lines.append("")
    lines.append("Pipeline Scripts")
    lines.append("-" * 100)

    for script_info in result["pipeline_scripts"]:
        lines.append(f"{script_info['script']:<55} {script_info['exists']}")

    lines.append("")
    lines.append("Command Results")
    lines.append("-" * 100)

    for command_result in result["command_results"]:
        lines.append(f"{command_result['label']:<40} {command_result['status']}")
        lines.append(f"  Command: {command_result['command']}")
        lines.append(f"  Return code: {command_result['returncode']}")

        if command_result["stderr_preview"]:
            lines.append(f"  Stderr preview: {command_result['stderr_preview']}")

        lines.append("")

    lines.append("Generated Pipeline Outputs")
    lines.append("-" * 100)

    for output_info in result["pipeline_outputs"]:
        lines.append(f"{output_info['path']}")
        lines.append(f"  Exists: {output_info['exists']}")

    lines.append("")
    lines.append("Production Validation Summary")
    lines.append("-" * 100)
    lines.append(f"Validation status:       {result['production_validation_summary']['status']}")
    lines.append(f"Active cases tested:     {result['production_validation_summary']['active_cases_tested']}")
    lines.append(f"Validation passed:       {result['production_validation_summary']['validation_passed']}")
    lines.append(f"Validation failed:       {result['production_validation_summary']['validation_failed']}")
    lines.append("")
    lines.append("Important Note")
    lines.append("-" * 100)
    lines.append("Script 137 currently validates active regression cases only.")
    lines.append("The expanded benchmark corpus contains 20 total cases, but Script 137 may test fewer")
    lines.append("cases if some records are quarantined or not active-regression eligible.")
    lines.append("")
    lines.append("Validation Checks")
    lines.append("-" * 100)

    for check in result["validation_checks"]:
        lines.append(f"{check['check']:<55} {check['status']}")

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    return "\n".join(lines)


def main() -> None:
    generated_at = now_iso()

    benchmark_payload = load_json(BENCHMARK_SUITE)
    records_path, benchmark_records = find_benchmark_records(benchmark_payload)

    pipeline_scripts = [
        {
            "script": str(SCRIPT_132),
            "exists": SCRIPT_132.exists(),
        },
        {
            "script": str(SCRIPT_133),
            "exists": SCRIPT_133.exists(),
        },
        {
            "script": str(SCRIPT_137),
            "exists": SCRIPT_137.exists(),
        },
    ]

    missing_scripts = [item for item in pipeline_scripts if not item["exists"]]

    if missing_scripts:
        missing_text = ", ".join(item["script"] for item in missing_scripts)
        raise FileNotFoundError(f"Missing required pipeline script(s): {missing_text}")

    raw_command_results = []

    commands = [
        ("Compile Script 132", [sys.executable, "-m", "py_compile", str(SCRIPT_132)]),
        ("Compile Script 133", [sys.executable, "-m", "py_compile", str(SCRIPT_133)]),
        ("Compile Script 137", [sys.executable, "-m", "py_compile", str(SCRIPT_137)]),
        ("Run Script 132", [sys.executable, str(SCRIPT_132)]),
        ("Run Script 133", [sys.executable, str(SCRIPT_133)]),
        ("Run Script 137", [sys.executable, str(SCRIPT_137)]),
    ]

    for label, command in commands:
        command_result = run_command(command, PROJECT_ROOT)
        command_result["label"] = label
        command_result["stderr_preview"] = command_result["stderr"][:500].replace("\n", " ").strip()
        command_result["stdout_preview"] = command_result["stdout"][:500].replace("\n", " ").strip()
        raw_command_results.append(command_result)

        if command_result["returncode"] != 0:
            break

    pipeline_outputs = [
        {
            "path": str(OUTPUT_132),
            "exists": OUTPUT_132.exists(),
        },
        {
            "path": str(OUTPUT_133),
            "exists": OUTPUT_133.exists(),
        },
        {
            "path": str(OUTPUT_137),
            "exists": OUTPUT_137.exists(),
        },
    ]

    production_validation_status = "UNKNOWN"
    active_cases_tested = ""
    validation_passed = ""
    validation_failed = ""

    if OUTPUT_137.exists():
        production_validation_payload = load_json(OUTPUT_137)
        production_validation_status = extract_status(production_validation_payload)

        active_cases_tested = extract_count(
            production_validation_payload,
            [
                "active_regression_cases_tested",
                "active_cases_tested",
                "cases_tested",
                "total_cases",
            ],
        )

        validation_results = production_validation_payload.get("validation_results", [])

        if isinstance(validation_results, list):
            validation_passed = sum(
                1
                for item in validation_results
                if isinstance(item, dict) and item.get("validation_status") == "PASSED"
            )

            validation_failed = sum(
                1
                for item in validation_results
                if isinstance(item, dict) and item.get("validation_status") == "FAILED"
            )
        else:
            validation_passed = extract_count(
                production_validation_payload,
                ["validation_passed", "passed", "pass_count"],
            )

            validation_failed = extract_count(
                production_validation_payload,
                ["validation_failed", "failed", "fail_count"],
            )

    validation_checks = [
        {
            "check": "Current benchmark corpus contains 20 cases",
            "status": "PASSED" if len(benchmark_records) == EXPECTED_BENCHMARK_CASES else "FAILED",
        },
        {
            "check": "All pipeline scripts exist",
            "status": "PASSED" if not missing_scripts else "FAILED",
        },
        {
            "check": "All compile and run commands completed successfully",
            "status": "PASSED"
            if raw_command_results and all(item["returncode"] == 0 for item in raw_command_results)
            else "FAILED",
        },
        {
            "check": "Script 132 output exists",
            "status": "PASSED" if OUTPUT_132.exists() else "FAILED",
        },
        {
            "check": "Script 133 output exists",
            "status": "PASSED" if OUTPUT_133.exists() else "FAILED",
        },
        {
            "check": "Script 137 output exists",
            "status": "PASSED" if OUTPUT_137.exists() else "FAILED",
        },
        {
            "check": "Production validation harness_status PASSED",
            "status": "PASSED" if production_validation_status == "PASSED" else "FAILED",
        },
    ]

    failed_checks = [check for check in validation_checks if check["status"] != "PASSED"]

    result = {
        "script_id": SCRIPT_ID,
        "script_name": SCRIPT_NAME,
        "generated_at": generated_at,
        "status": "PASSED" if not failed_checks else "FAILED",
        "benchmark_corpus": {
            "benchmark_suite": str(BENCHMARK_SUITE),
            "records_path": records_path,
            "record_count": len(benchmark_records),
        },
        "pipeline_scripts": pipeline_scripts,
        "command_results": raw_command_results,
        "pipeline_outputs": pipeline_outputs,
        "production_validation_summary": {
            "status": production_validation_status,
            "active_cases_tested": active_cases_tested,
            "validation_passed": validation_passed,
            "validation_failed": validation_failed,
        },
        "validation_checks": validation_checks,
        "important_note": (
            "Script 137 currently validates active regression cases only. "
            "The expanded benchmark corpus contains 20 total cases, but Script 137 may test fewer "
            "cases if some records are quarantined or not active-regression eligible."
        ),
    }

    write_json(OUTPUT_JSON, result)

    write_jsonl(
        OUTPUT_JSONL,
        [
            {
                "script_id": SCRIPT_ID,
                "record_type": "validation_check",
                **check,
            }
            for check in validation_checks
        ],
    )

    OUTPUT_REPORT.write_text(build_report(result), encoding="utf-8")

    print("")
    print(f"{SCRIPT_NAME} {SCRIPT_ID}")
    print("=" * 100)
    print(f"Status: {result['status']}")
    print(f"Benchmark records detected: {len(benchmark_records)}")
    print(f"Production validation:      {production_validation_status}")
    print(f"Active cases tested:        {active_cases_tested}")
    print(f"Validation passed:          {validation_passed}")
    print(f"Validation failed:          {validation_failed}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")

    if failed_checks:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
