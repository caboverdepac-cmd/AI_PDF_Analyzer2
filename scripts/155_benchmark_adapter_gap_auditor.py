import json
from pathlib import Path
from datetime import datetime


SCRIPT_NAME = "155_benchmark_adapter_gap_auditor.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_SUITE = BENCHMARK_DIR / "benchmark_regression_suite_136.json"
INPUT_ADAPTER_OUTPUT = BENCHMARK_DIR / "benchmark_cases_with_candidates_132.json"
INPUT_SCORED = BENCHMARK_DIR / "benchmark_scored_results_133.json"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_adapter_gap_audit_155.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_adapter_gap_audit_155.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "155_benchmark_adapter_gap_auditor_report.txt"


ID_KEYS = ["case_id", "benchmark_case_id", "id", "record_id"]
CATEGORY_KEYS = ["gap_category", "category", "benchmark_category"]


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

    if isinstance(payload, dict):
        for key in preferred_keys:
            value = payload.get(key)
            if isinstance(value, list):
                return value, key

        lists = [(key, value) for key, value in payload.items() if isinstance(value, list)]
        if lists:
            lists.sort(key=lambda item: len(item[1]), reverse=True)
            return lists[0][1], lists[0][0]

    return [], "not_found"


def first_present(record, keys):
    if not isinstance(record, dict):
        return None
    for key in keys:
        value = record.get(key)
        if value not in [None, ""]:
            return value
    return None


def get_case_id(record, index):
    value = first_present(record, ID_KEYS)
    if value:
        return str(value)
    return f"case_index_{index + 1:03d}"


def get_category(record):
    value = first_present(record, CATEGORY_KEYS)
    if value:
        return str(value)
    return "UNKNOWN"


def find_case_ids_anywhere(payload):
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


def extract_record_keys(record):
    if isinstance(record, dict):
        return sorted(record.keys())
    return []


def compact_preview(record):
    if not isinstance(record, dict):
        return {}

    preview = {}
    for key in [
        "case_id",
        "benchmark_case_id",
        "patient",
        "gap_category",
        "category",
        "gap_term",
        "clinical_evidence",
        "clinical_context",
        "expected",
        "candidate",
        "candidate_found",
        "benchmark_result",
    ]:
        if key in record:
            value = record.get(key)
            if isinstance(value, str) and len(value) > 180:
                value = value[:180] + "..."
            preview[key] = value

    return preview


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(result):
    lines = []

    lines.append("Benchmark Adapter Gap Auditor 155")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")

    lines.append("Input Files")
    lines.append("-" * 100)
    lines.append(f"Benchmark suite:        {INPUT_SUITE}")
    lines.append(f"Script 132 output:      {INPUT_ADAPTER_OUTPUT}")
    lines.append(f"Script 133 output:      {INPUT_SCORED}")
    lines.append("")

    lines.append("Detected Lists")
    lines.append("-" * 100)
    lines.append(f"Suite path:             {result['suite_records_path']}")
    lines.append(f"Suite count:            {result['suite_count']}")
    lines.append(f"Adapter output path:    {result['adapter_records_path']}")
    lines.append(f"Adapter output count:   {result['adapter_count']}")
    lines.append(f"Scored output path:     {result['scored_records_path']}")
    lines.append(f"Scored output count:    {result['scored_count']}")
    lines.append("")

    lines.append("Coverage")
    lines.append("-" * 100)
    lines.append(f"Suite cases:                    {result['suite_unique_case_ids']}")
    lines.append(f"Cases found in Script 132 out:  {result['adapter_unique_case_ids']}")
    lines.append(f"Cases found in Script 133 out:  {result['scored_unique_case_ids']}")
    lines.append(f"Missing from Script 132 output: {len(result['missing_from_adapter'])}")
    lines.append(f"Missing from Script 133 output: {len(result['missing_from_scored'])}")
    lines.append("")

    lines.append("Missing Cases")
    lines.append("-" * 100)
    for item in result["missing_case_details"]:
        lines.append(f"- {item['case_id']} | {item['category']}")
        lines.append(f"  Keys: {', '.join(item['suite_record_keys'])}")
        preview = item.get("suite_preview", {})
        for key, value in preview.items():
            lines.append(f"  {key}: {value}")
        lines.append("")

    lines.append("Case-Level Path")
    lines.append("-" * 100)
    for item in result["case_path"]:
        lines.append(
            f"{item['index']:>3}. {item['case_id']:<48} "
            f"{item['category']:<25} "
            f"in_132={str(item['found_in_adapter']):<5} "
            f"in_133={str(item['found_in_scored']):<5}"
        )
    lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    lines.append(
        "Script 154 showed that the 5 expansion cases are missing before scoring."
    )
    lines.append(
        "This audit confirms whether those cases are absent from Script 132 output itself."
    )
    lines.append(
        "If the expansion cases are missing from Script 132 output, the next fix should be a full replacement "
        "of Script 132 so it adapts all 20 benchmark cases instead of only the original 15."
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
    adapter_payload = load_json(INPUT_ADAPTER_OUTPUT)
    scored_payload = load_json(INPUT_SCORED)

    suite_records, suite_path = detect_list(
        suite_payload,
        ["all_cases", "cases", "benchmark_cases", "records", "data"],
    )

    adapter_records, adapter_path = detect_list(
        adapter_payload,
        ["cases_with_candidates", "benchmark_cases_with_candidates", "results", "records", "data"],
    )

    scored_records, scored_path = detect_list(
        scored_payload,
        ["scored_cases", "benchmark_results", "results", "records", "data"],
    )

    adapter_ids = find_case_ids_anywhere(adapter_payload)
    scored_ids = find_case_ids_anywhere(scored_payload)

    suite_ids = set()
    case_path = []
    missing_case_details = []

    for index, record in enumerate(suite_records):
        cid = get_case_id(record, index)
        cat = get_category(record)
        suite_ids.add(cid)

        found_in_adapter = cid in adapter_ids
        found_in_scored = cid in scored_ids

        row = {
            "index": index + 1,
            "case_id": cid,
            "category": cat,
            "found_in_adapter": found_in_adapter,
            "found_in_scored": found_in_scored,
        }
        case_path.append(row)

        if not found_in_adapter:
            missing_case_details.append({
                "index": index + 1,
                "case_id": cid,
                "category": cat,
                "suite_record_keys": extract_record_keys(record),
                "suite_preview": compact_preview(record),
            })

    result = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": SCRIPT_NAME,
        "status": "PASSED",
        "suite_records_path": suite_path,
        "suite_count": len(suite_records),
        "adapter_records_path": adapter_path,
        "adapter_count": len(adapter_records),
        "scored_records_path": scored_path,
        "scored_count": len(scored_records),
        "suite_unique_case_ids": len(suite_ids),
        "adapter_unique_case_ids": len(adapter_ids),
        "scored_unique_case_ids": len(scored_ids),
        "missing_from_adapter": sorted(suite_ids - adapter_ids),
        "missing_from_scored": sorted(suite_ids - scored_ids),
        "missing_case_details": missing_case_details,
        "case_path": case_path,
    }

    OUTPUT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    write_jsonl(OUTPUT_JSONL, case_path)
    OUTPUT_REPORT.write_text(build_report(result), encoding="utf-8")

    print("")
    print("Benchmark Adapter Gap Auditor 155")
    print("=" * 80)
    print(f"Status: {result['status']}")
    print(f"Suite count:          {result['suite_count']}")
    print(f"Script 132 out count: {result['adapter_count']}")
    print(f"Script 133 out count: {result['scored_count']}")
    print(f"Missing from 132:     {len(result['missing_from_adapter'])}")
    print(f"Missing from 133:     {len(result['missing_from_scored'])}")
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
