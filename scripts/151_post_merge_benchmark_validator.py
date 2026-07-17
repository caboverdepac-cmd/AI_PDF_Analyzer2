from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


SCRIPT_ID = "151"
SCRIPT_NAME = "Post-Merge Benchmark Validator"
SCRIPT_FILENAME = "151_post_merge_benchmark_validator.py"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_EXECUTION_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

CURRENT_BENCHMARK_FILE = BENCHMARK_EXECUTION_DIR / "benchmark_regression_suite_136.json"
BACKUP_FILE = BENCHMARK_EXECUTION_DIR / "benchmark_regression_suite_150_pre_merge_backup.json"
MERGE_RESULT_FILE = BENCHMARK_EXECUTION_DIR / "benchmark_expansion_merge_result_150.json"

OUTPUT_JSON = BENCHMARK_EXECUTION_DIR / "post_merge_benchmark_validation_151.json"
OUTPUT_JSONL = BENCHMARK_EXECUTION_DIR / "post_merge_benchmark_validation_151.jsonl"
OUTPUT_REPORT = BENCHMARK_EXECUTION_DIR / "151_post_merge_benchmark_validator_report.txt"

EXPECTED_BACKUP_COUNT = 15
EXPECTED_CURRENT_COUNT = 20
EXPECTED_MERGED_COUNT = 5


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


def record_id(record: Dict[str, Any], fallback: str) -> str:
    return str(
        get_first(
            record,
            ["case_id", "benchmark_case_id", "id", "record_id", "staging_id", "candidate_id"],
            fallback,
        )
    )


def category(record: Dict[str, Any]) -> str:
    return str(
        get_first(
            record,
            ["gap_category", "category", "benchmark_category", "case_category", "clinical_category"],
            "UNKNOWN",
        )
    )


def looks_like_benchmark_record(record: Dict[str, Any]) -> bool:
    category_value = category(record)
    evidence_value = get_first(
        record,
        ["clinical_evidence", "evidence", "source_evidence", "benchmark_evidence", "answer", "rebuilt_answer"],
        "",
    )
    id_value = record_id(record, "")
    return bool(category_value and category_value != "UNKNOWN") and (bool(evidence_value) or bool(id_value))


def find_record_list_path(payload: Any) -> Tuple[List[Any], List[Dict[str, Any]]]:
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
                benchmark_like_count = sum(1 for item in dict_items if looks_like_benchmark_record(item))
                if benchmark_like_count > 0:
                    candidates.append((path, value, benchmark_like_count, path_score(path)))

            for index, item in enumerate(value):
                walk(item, path + [index])

        elif isinstance(value, dict):
            for key, child in value.items():
                walk(child, path + [key])

    walk(payload, [])

    if not candidates:
        raise ValueError("Could not locate benchmark records list.")

    candidates.sort(key=lambda item: (item[3], item[2], len(item[1])), reverse=True)
    return candidates[0][0], candidates[0][1]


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


def is_script_150_merged_record(record: Dict[str, Any]) -> bool:
    metadata = record.get("merge_metadata", {})
    if not isinstance(metadata, dict):
        return False

    return (
        record.get("merge_status") == "MERGED"
        and metadata.get("merge_script_id") == "150"
        and metadata.get("merged_by_script") == "150_benchmark_expansion_merger.py"
    )


def build_report(result: Dict[str, Any]) -> str:
    lines = []

    lines.append(f"{SCRIPT_NAME} {SCRIPT_ID}")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated_at']}")
    lines.append(f"Script:    {SCRIPT_FILENAME}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")
    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Current benchmark: {CURRENT_BENCHMARK_FILE}")
    lines.append(f"Pre-merge backup:  {BACKUP_FILE}")
    lines.append(f"Merge result:      {MERGE_RESULT_FILE}")
    lines.append("")
    lines.append("Detected Structures")
    lines.append("-" * 100)
    lines.append(f"Current records path: {result['detected_structures']['current_records_path']}")
    lines.append(f"Backup records path:  {result['detected_structures']['backup_records_path']}")
    lines.append("")
    lines.append("Record Counts")
    lines.append("-" * 100)
    lines.append(f"Backup record count:       {result['record_counts']['backup_record_count']}")
    lines.append(f"Current record count:      {result['record_counts']['current_record_count']}")
    lines.append(f"Script 150 merged records: {result['record_counts']['script_150_merged_record_count']}")
    lines.append("")
    lines.append("Category Counts Current")
    lines.append("-" * 100)
    for item, count in result["category_counts_current"].items():
        lines.append(f"{item:<35} {count}")
    lines.append("")
    lines.append("Merged Records Validated")
    lines.append("-" * 100)
    for record in result["merged_records"]:
        lines.append(f"- {record['case_id']} | {record['category']} | metadata={record['metadata_status']}")
    lines.append("")
    lines.append("Validation Checks")
    lines.append("-" * 100)
    for check in result["validation_checks"]:
        lines.append(f"{check['check']:<50} {check['status']}")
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

    current_payload = load_json(CURRENT_BENCHMARK_FILE)
    backup_payload = load_json(BACKUP_FILE)
    merge_result = load_json(MERGE_RESULT_FILE)

    current_path, current_records = find_record_list_path(current_payload)
    backup_path, backup_records = find_record_list_path(backup_payload)

    current_ids = [
        record_id(record, f"CURRENT-{index:03d}")
        for index, record in enumerate(current_records, start=1)
    ]

    backup_ids = [
        record_id(record, f"BACKUP-{index:03d}")
        for index, record in enumerate(backup_records, start=1)
    ]

    merged_records = [
        record for record in current_records
        if is_script_150_merged_record(record)
    ]

    merged_record_summaries = []
    for index, record in enumerate(merged_records, start=1):
        metadata = record.get("merge_metadata", {})
        merged_record_summaries.append(
            {
                "case_id": record_id(record, f"MERGED-{index:03d}"),
                "category": category(record),
                "metadata_status": "VALID" if isinstance(metadata, dict) else "INVALID",
                "merged_at": metadata.get("merged_at", "") if isinstance(metadata, dict) else "",
            }
        )

    current_category_counts = dict(sorted(Counter(category(record) for record in current_records).items()))

    merge_result_status = merge_result.get("status")
    merge_result_summary = merge_result.get("merge_summary", {})

    validation_checks = [
        {
            "check": "Script 150 merge result status PASSED",
            "status": "PASSED" if merge_result_status == "PASSED" else "FAILED",
        },
        {
            "check": "Backup has expected pre-merge count",
            "status": "PASSED" if len(backup_records) == EXPECTED_BACKUP_COUNT else "FAILED",
        },
        {
            "check": "Current corpus has expected post-merge count",
            "status": "PASSED" if len(current_records) == EXPECTED_CURRENT_COUNT else "FAILED",
        },
        {
            "check": "Exactly 5 Script 150 merged records present",
            "status": "PASSED" if len(merged_records) == EXPECTED_MERGED_COUNT else "FAILED",
        },
        {
            "check": "No duplicate current benchmark IDs",
            "status": "PASSED" if len(current_ids) == len(set(current_ids)) else "FAILED",
        },
        {
            "check": "Backup IDs remain subset of current IDs",
            "status": "PASSED" if set(backup_ids).issubset(set(current_ids)) else "FAILED",
        },
        {
            "check": "Merge result post-count matches current count",
            "status": "PASSED"
            if merge_result_summary.get("post_merge_record_count") == len(current_records)
            else "FAILED",
        },
    ]

    failed_checks = [check for check in validation_checks if check["status"] != "PASSED"]

    result = {
        "script_id": SCRIPT_ID,
        "script_name": SCRIPT_NAME,
        "generated_at": generated_at,
        "status": "PASSED" if not failed_checks else "FAILED",
        "inputs": {
            "current_benchmark_file": str(CURRENT_BENCHMARK_FILE),
            "backup_file": str(BACKUP_FILE),
            "merge_result_file": str(MERGE_RESULT_FILE),
        },
        "detected_structures": {
            "current_records_path": path_to_string(current_path),
            "backup_records_path": path_to_string(backup_path),
        },
        "record_counts": {
            "backup_record_count": len(backup_records),
            "current_record_count": len(current_records),
            "script_150_merged_record_count": len(merged_records),
        },
        "category_counts_current": current_category_counts,
        "merged_records": merged_record_summaries,
        "validation_checks": validation_checks,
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
    print(f"Backup record count:       {len(backup_records)}")
    print(f"Current record count:      {len(current_records)}")
    print(f"Script 150 merged records: {len(merged_records)}")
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
