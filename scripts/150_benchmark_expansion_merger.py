from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


SCRIPT_ID = "150"
SCRIPT_NAME = "Benchmark Expansion Merger"
SCRIPT_FILENAME = "150_benchmark_expansion_merger.py"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_EXECUTION_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

STAGING_INPUT = BENCHMARK_EXECUTION_DIR / "benchmark_expansion_staging_package_148.json"
MERGE_PLAN_INPUT = BENCHMARK_EXECUTION_DIR / "benchmark_expansion_merge_plan_149.json"
PRODUCTION_BENCHMARK_FILE = BENCHMARK_EXECUTION_DIR / "benchmark_regression_suite_136.json"

BACKUP_FILE = BENCHMARK_EXECUTION_DIR / "benchmark_regression_suite_150_pre_merge_backup.json"
OUTPUT_JSON = BENCHMARK_EXECUTION_DIR / "benchmark_expansion_merge_result_150.json"
OUTPUT_JSONL = BENCHMARK_EXECUTION_DIR / "benchmark_expansion_merge_result_150.jsonl"
OUTPUT_REPORT = BENCHMARK_EXECUTION_DIR / "150_benchmark_expansion_merger_report.txt"

EXPECTED_STAGED_RECORDS = 5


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
    id_value = get_first(record, ["case_id", "benchmark_case_id", "id", "record_id"], "")
    return bool(category_value) and (bool(evidence_value) or bool(id_value))


def flatten_possible_records(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]

    if not isinstance(payload, dict):
        return []

    preferred_keys = [
        "records",
        "benchmark_records",
        "benchmark_cases",
        "cases",
        "staged_records",
        "staging_records",
        "expansion_records",
        "validation_records",
        "regression_cases",
        "active_cases",
        "suite",
        "items",
    ]

    for key in preferred_keys:
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]

    discovered: List[Dict[str, Any]] = []

    def walk(value: Any) -> None:
        if isinstance(value, list):
            dict_items = [item for item in value if isinstance(item, dict)]
            if dict_items:
                discovered.extend(dict_items)
        elif isinstance(value, dict):
            for child in value.values():
                walk(child)

    walk(payload)
    return discovered


def find_record_list_path(payload: Any) -> Tuple[List[Any], List[Dict[str, Any]]]:
    candidates: List[Tuple[List[Any], List[Dict[str, Any]], int, int]] = []

    preferred_path_names = {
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
        raise ValueError("Could not locate benchmark records list in production benchmark corpus.")

    candidates.sort(key=lambda item: (item[3], item[2], len(item[1])), reverse=True)
    return candidates[0][0], candidates[0][1]


def set_list_at_path(payload: Any, path: List[Any], new_list: List[Dict[str, Any]]) -> Any:
    if path == []:
        return new_list

    target = payload
    for key in path[:-1]:
        target = target[key]

    target[path[-1]] = new_list
    return payload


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


def extract_staged_records(payload: Any) -> List[Dict[str, Any]]:
    records = flatten_possible_records(payload)

    staged = []
    for record in records:
        merge_status = str(get_first(record, ["merge_status", "staging_status"], "")).upper()
        requires_approval = get_first(record, ["requires_final_human_approval", "requires_human_approval"], None)

        if merge_status in {"NOT_MERGED", "STAGED", "READY_FOR_MERGE", ""} or requires_approval is not None:
            if looks_like_benchmark_record(record):
                staged.append(record)

    return staged if staged else records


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


def stamp_merged_record(record: Dict[str, Any], index: int) -> Dict[str, Any]:
    merged = dict(record)
    merged_id = record_id(record, f"BENCHMARK-EXPANSION-150-{index:03d}")

    if "case_id" not in merged:
        merged["case_id"] = merged_id

    merged["merge_status"] = "MERGED"
    merged["merge_metadata"] = {
        "merged_by_script": SCRIPT_FILENAME,
        "merge_script_id": SCRIPT_ID,
        "merged_at": now_iso(),
        "source_staging_package": str(STAGING_INPUT),
        "source_merge_plan": str(MERGE_PLAN_INPUT),
        "pre_merge_backup": str(BACKUP_FILE),
    }

    return merged


def validate_merge_plan(plan: Dict[str, Any]) -> None:
    readiness = plan.get("merge_readiness", {}).get("readiness")
    status = plan.get("status")

    if readiness != "READY":
        raise ValueError(f"Script 149 merge readiness is not READY. Found: {readiness}")

    if status != "PASSED":
        raise ValueError(f"Script 149 status is not PASSED. Found: {status}")

    overlap_summary = plan.get("overlap_summary", {})

    if overlap_summary.get("blocking_duplicate_count") != 0:
        raise ValueError("Script 149 reported blocking duplicates.")

    if overlap_summary.get("internal_staged_duplicate_count") != 0:
        raise ValueError("Script 149 reported internal staged duplicates.")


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
    lines.append(f"Staging package:       {STAGING_INPUT}")
    lines.append(f"Merge plan:            {MERGE_PLAN_INPUT}")
    lines.append(f"Production benchmark:  {PRODUCTION_BENCHMARK_FILE}")
    lines.append("")
    lines.append("Detected Production Structure")
    lines.append("-" * 100)
    lines.append(f"Benchmark records path: {result['production_structure']['records_path']}")
    lines.append("")
    lines.append("Backup")
    lines.append("-" * 100)
    lines.append(f"Backup created:        {result['backup']['backup_created']}")
    lines.append(f"Backup file:           {BACKUP_FILE}")
    lines.append("")
    lines.append("Merge Summary")
    lines.append("-" * 100)
    lines.append(f"Pre-merge record count:     {result['merge_summary']['pre_merge_record_count']}")
    lines.append(f"Staged records loaded:      {result['merge_summary']['staged_records_loaded']}")
    lines.append(f"Records merged:             {result['merge_summary']['records_merged']}")
    lines.append(f"Post-merge record count:    {result['merge_summary']['post_merge_record_count']}")
    lines.append("")
    lines.append("Category Counts Before Merge")
    lines.append("-" * 100)
    for item, count in result["category_counts_before"].items():
        lines.append(f"{item:<35} {count}")
    lines.append("")
    lines.append("Category Counts Added")
    lines.append("-" * 100)
    for item, count in result["category_counts_added"].items():
        lines.append(f"{item:<35} {count}")
    lines.append("")
    lines.append("Category Counts After Merge")
    lines.append("-" * 100)
    for item, count in result["category_counts_after"].items():
        lines.append(f"{item:<35} {count}")
    lines.append("")
    lines.append("Merged Records")
    lines.append("-" * 100)
    for merged in result["merged_records"]:
        lines.append(f"- {merged['case_id']} | {merged['category']}")
    lines.append("")
    lines.append("Validation")
    lines.append("-" * 100)
    for check in result["validation_checks"]:
        lines.append(f"{check['check']:<45} {check['status']}")
    lines.append("")
    lines.append("Production Files Modified")
    lines.append("-" * 100)
    for file_path in result["production_files_modified"]:
        lines.append(file_path)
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

    merge_plan = load_json(MERGE_PLAN_INPUT)
    validate_merge_plan(merge_plan)

    staging_payload = load_json(STAGING_INPUT)
    production_payload = load_json(PRODUCTION_BENCHMARK_FILE)

    records_path, production_records = find_record_list_path(production_payload)
    records_path_text = path_to_string(records_path)

    staged_records = extract_staged_records(staging_payload)

    if len(staged_records) != EXPECTED_STAGED_RECORDS:
        raise ValueError(f"Expected {EXPECTED_STAGED_RECORDS} staged records, found {len(staged_records)}.")

    pre_merge_count = len(production_records)
    expected_final_total = pre_merge_count + len(staged_records)

    existing_ids = [
        record_id(record, f"EXISTING-{index:03d}")
        for index, record in enumerate(production_records, start=1)
    ]

    if len(existing_ids) != len(set(existing_ids)):
        raise ValueError("Existing benchmark corpus already contains duplicate record IDs.")

    staged_ids = [
        record_id(record, f"STAGED-{index:03d}")
        for index, record in enumerate(staged_records, start=1)
    ]

    if len(staged_ids) != len(set(staged_ids)):
        raise ValueError("Staged records contain duplicate IDs.")

    duplicate_against_existing = sorted(set(existing_ids) & set(staged_ids))
    if duplicate_against_existing:
        raise ValueError(
            "Staged record IDs already exist in production corpus: "
            + ", ".join(duplicate_against_existing)
        )

    if BACKUP_FILE.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        preserved_backup = BACKUP_FILE.with_name(
            f"benchmark_regression_suite_150_pre_merge_backup_existing_{timestamp}.json"
        )
        shutil.copy2(BACKUP_FILE, preserved_backup)

    shutil.copy2(PRODUCTION_BENCHMARK_FILE, BACKUP_FILE)

    stamped_records = [
        stamp_merged_record(record, index)
        for index, record in enumerate(staged_records, start=1)
    ]

    updated_records = list(production_records) + stamped_records

    updated_ids = [
        record_id(record, f"UPDATED-{index:03d}")
        for index, record in enumerate(updated_records, start=1)
    ]

    validation_checks = [
        {
            "check": "Script 149 readiness READY",
            "status": "PASSED",
        },
        {
            "check": "Pre-merge backup created",
            "status": "PASSED" if BACKUP_FILE.exists() else "FAILED",
        },
        {
            "check": "Actual pre-merge benchmark total detected",
            "status": "PASSED" if pre_merge_count > 0 else "FAILED",
        },
        {
            "check": "Expected staged record count",
            "status": "PASSED" if len(staged_records) == EXPECTED_STAGED_RECORDS else "FAILED",
        },
        {
            "check": "No duplicate IDs after merge",
            "status": "PASSED" if len(updated_ids) == len(set(updated_ids)) else "FAILED",
        },
        {
            "check": "Final total equals pre-merge plus staged",
            "status": "PASSED" if len(updated_records) == expected_final_total else "FAILED",
        },
    ]

    failed_checks = [check for check in validation_checks if check["status"] != "PASSED"]

    if failed_checks:
        raise ValueError("Merge validation failed before writing production file.")

    production_payload = set_list_at_path(production_payload, records_path, updated_records)
    write_json(PRODUCTION_BENCHMARK_FILE, production_payload)

    category_counts_before = dict(sorted(Counter(category(record) for record in production_records).items()))
    category_counts_added = dict(sorted(Counter(category(record) for record in stamped_records).items()))
    category_counts_after = dict(sorted(Counter(category(record) for record in updated_records).items()))

    merged_record_summaries = [
        {
            "case_id": record_id(record, f"MERGED-{index:03d}"),
            "category": category(record),
        }
        for index, record in enumerate(stamped_records, start=1)
    ]

    result = {
        "script_id": SCRIPT_ID,
        "script_name": SCRIPT_NAME,
        "generated_at": generated_at,
        "status": "PASSED",
        "inputs": {
            "staging_package": str(STAGING_INPUT),
            "merge_plan": str(MERGE_PLAN_INPUT),
            "production_benchmark_file": str(PRODUCTION_BENCHMARK_FILE),
        },
        "production_structure": {
            "records_path": records_path_text,
        },
        "backup": {
            "backup_created": True,
            "backup_file": str(BACKUP_FILE),
        },
        "merge_summary": {
            "pre_merge_record_count": pre_merge_count,
            "staged_records_loaded": len(staged_records),
            "records_merged": len(stamped_records),
            "post_merge_record_count": len(updated_records),
            "expected_final_total": expected_final_total,
        },
        "category_counts_before": category_counts_before,
        "category_counts_added": category_counts_added,
        "category_counts_after": category_counts_after,
        "merged_records": merged_record_summaries,
        "validation_checks": validation_checks,
        "production_files_modified": [
            str(PRODUCTION_BENCHMARK_FILE),
        ],
    }

    write_json(OUTPUT_JSON, result)

    write_jsonl(
        OUTPUT_JSONL,
        [
            {
                "script_id": SCRIPT_ID,
                "record_type": "merged_benchmark_record",
                **record,
            }
            for record in merged_record_summaries
        ],
    )

    OUTPUT_REPORT.write_text(build_report(result), encoding="utf-8")

    print("")
    print(f"{SCRIPT_NAME} {SCRIPT_ID}")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Detected records path:   {records_path_text}")
    print(f"Pre-merge record count:  {pre_merge_count}")
    print(f"Records merged:          {len(stamped_records)}")
    print(f"Post-merge record count: {len(updated_records)}")
    print("")
    print("Generated artifacts:")
    print(f"- {BACKUP_FILE}")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Production benchmark file modified:")
    print(f"- {PRODUCTION_BENCHMARK_FILE}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
