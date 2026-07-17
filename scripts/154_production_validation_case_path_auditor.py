import json
from pathlib import Path
from datetime import datetime


SCRIPT_NAME = "154_production_validation_case_path_auditor.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_SUITE = BENCHMARK_DIR / "benchmark_regression_suite_136.json"
INPUT_SCORED = BENCHMARK_DIR / "benchmark_scored_results_133.json"
INPUT_VALIDATION = BENCHMARK_DIR / "production_validation_results_137.json"

OUTPUT_JSON = BENCHMARK_DIR / "production_validation_case_path_audit_154.json"
OUTPUT_JSONL = BENCHMARK_DIR / "production_validation_case_path_audit_154.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "154_production_validation_case_path_auditor_report.txt"


ID_KEYS = [
    "case_id",
    "benchmark_case_id",
    "id",
    "record_id",
]

CATEGORY_KEYS = [
    "gap_category",
    "category",
    "benchmark_category",
]


def load_json(path):
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def detect_list(payload, preferred_keys):
    if payload is None:
        return [], "missing"

    if isinstance(payload, list):
        return payload, "root_list"

    if not isinstance(payload, dict):
        return [], "unsupported_payload"

    for key in preferred_keys:
        value = payload.get(key)
        if isinstance(value, list):
            return value, key

    discovered = []
    for key, value in payload.items():
        if isinstance(value, list):
            discovered.append((key, value))

    if discovered:
        discovered.sort(key=lambda item: len(item[1]), reverse=True)
        return discovered[0][1], discovered[0][0]

    return [], "not_found"


def first_present(record, keys):
    if not isinstance(record, dict):
        return None
    for key in keys:
        if key in record and record.get(key) not in [None, ""]:
            return record.get(key)
    return None


def case_id(record, index):
    value = first_present(record, ID_KEYS)
    if value:
        return str(value)
    return f"case_index_{index + 1:03d}"


def category(record):
    value = first_present(record, CATEGORY_KEYS)
    if value:
        return str(value)
    return "UNKNOWN"


def flatten_search_for_case_ids(payload):
    found = set()

    def walk(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ID_KEYS and item not in [None, ""]:
                    found.add(str(item))
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(payload)
    return found


def summarize_keys(records, max_records=5):
    key_counts = {}
    for record in records[:max_records]:
        if isinstance(record, dict):
            for key in record.keys():
                key_counts[key] = key_counts.get(key, 0) + 1
    return sorted(key_counts.keys())


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(result):
    lines = []

    lines.append("Production Validation Case Path Auditor 154")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")

    lines.append("Input Files")
    lines.append("-" * 100)
    lines.append(f"Benchmark suite 136:      {INPUT_SUITE}")
    lines.append(f"Scored results 133:       {INPUT_SCORED}")
    lines.append(f"Validation results 137:   {INPUT_VALIDATION}")
    lines.append("")

    lines.append("Detected Record Lists")
    lines.append("-" * 100)
    lines.append(f"Suite records path:       {result['suite_records_path']}")
    lines.append(f"Suite records count:      {result['suite_count']}")
    lines.append(f"Scored records path:      {result['scored_records_path']}")
    lines.append(f"Scored records count:     {result['scored_count']}")
    lines.append(f"Validation records path:  {result['validation_records_path']}")
    lines.append(f"Validation records count: {result['validation_count']}")
    lines.append("")

    lines.append("Case ID Coverage")
    lines.append("-" * 100)
    lines.append(f"Cases in suite:                  {result['suite_unique_case_ids']}")
    lines.append(f"Cases found anywhere in scored:  {result['scored_unique_case_ids']}")
    lines.append(f"Cases found anywhere in 137:     {result['validation_unique_case_ids']}")
    lines.append(f"Suite cases missing from scored: {len(result['suite_missing_from_scored'])}")
    lines.append(f"Suite cases missing from 137:    {len(result['suite_missing_from_validation'])}")
    lines.append("")

    lines.append("Suite Case Path Table")
    lines.append("-" * 100)
    for item in result["case_path"]:
        lines.append(
            f"{item['index']:>3}. {item['case_id']:<48} "
            f"{item['category']:<25} "
            f"scored={str(item['found_in_scored']):<5} "
            f"validation137={str(item['found_in_validation']):<5}"
        )
    lines.append("")

    lines.append("Scored Result Top-Level Keys Preview")
    lines.append("-" * 100)
    for key in result["scored_record_keys_preview"]:
        lines.append(f"- {key}")
    lines.append("")

    lines.append("Validation Result Top-Level Keys Preview")
    lines.append("-" * 100)
    for key in result["validation_record_keys_preview"]:
        lines.append(f"- {key}")
    lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    lines.append(
        "Script 153 showed that the benchmark corpus does not contain explicit active/quarantine eligibility flags."
    )
    lines.append(
        "This Script 154 checks whether the missing cases disappear during scoring output, during production "
        "validation output, or only inside Script 137's internal validation rules."
    )
    lines.append(
        "If all 20 cases are present in scored results but only 11 appear in production validation output, "
        "then Script 137 is filtering internally."
    )
    lines.append(
        "If only 11 cases appear in scored results, then Script 132 or Script 133 is the limiting stage."
    )
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    return "\n".join(lines)


def main():
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    suite_payload = load_json(INPUT_SUITE)
    scored_payload = load_json(INPUT_SCORED)
    validation_payload = load_json(INPUT_VALIDATION)

    suite_records, suite_path = detect_list(
        suite_payload,
        ["all_cases", "cases", "benchmark_cases", "records", "data"],
    )

    scored_records, scored_path = detect_list(
        scored_payload,
        ["scored_cases", "benchmark_results", "results", "cases", "records", "data"],
    )

    validation_records, validation_path = detect_list(
        validation_payload,
        ["validation_results", "results", "validated_cases", "cases", "records", "data"],
    )

    scored_ids_anywhere = flatten_search_for_case_ids(scored_payload)
    validation_ids_anywhere = flatten_search_for_case_ids(validation_payload)

    case_path = []
    suite_ids = set()

    for index, record in enumerate(suite_records):
        cid = case_id(record, index)
        suite_ids.add(cid)

        case_path.append({
            "index": index + 1,
            "case_id": cid,
            "category": category(record),
            "found_in_scored": cid in scored_ids_anywhere,
            "found_in_validation": cid in validation_ids_anywhere,
        })

    result = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": SCRIPT_NAME,
        "status": "PASSED",
        "inputs": {
            "suite": str(INPUT_SUITE),
            "scored": str(INPUT_SCORED),
            "validation": str(INPUT_VALIDATION),
        },
        "suite_records_path": suite_path,
        "suite_count": len(suite_records),
        "scored_records_path": scored_path,
        "scored_count": len(scored_records),
        "validation_records_path": validation_path,
        "validation_count": len(validation_records),
        "suite_unique_case_ids": len(suite_ids),
        "scored_unique_case_ids": len(scored_ids_anywhere),
        "validation_unique_case_ids": len(validation_ids_anywhere),
        "suite_missing_from_scored": sorted(suite_ids - scored_ids_anywhere),
        "suite_missing_from_validation": sorted(suite_ids - validation_ids_anywhere),
        "scored_record_keys_preview": summarize_keys(scored_records),
        "validation_record_keys_preview": summarize_keys(validation_records),
        "case_path": case_path,
    }

    OUTPUT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    write_jsonl(OUTPUT_JSONL, case_path)
    OUTPUT_REPORT.write_text(build_report(result), encoding="utf-8")

    print("")
    print("Production Validation Case Path Auditor 154")
    print("=" * 80)
    print(f"Status: {result['status']}")
    print(f"Suite records:      {result['suite_count']}")
    print(f"Scored records:     {result['scored_count']}")
    print(f"Validation records: {result['validation_count']}")
    print("")
    print(f"Suite cases missing from scored: {len(result['suite_missing_from_scored'])}")
    print(f"Suite cases missing from 137:    {len(result['suite_missing_from_validation'])}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
