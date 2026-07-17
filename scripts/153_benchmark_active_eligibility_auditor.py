import json
from pathlib import Path
from datetime import datetime


SCRIPT_NAME = "153_benchmark_active_eligibility_auditor.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_SUITE = BENCHMARK_DIR / "benchmark_regression_suite_136.json"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_active_eligibility_audit_153.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_active_eligibility_audit_153.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "153_benchmark_active_eligibility_auditor_report.txt"


ACTIVE_HINT_KEYS = [
    "active_regression",
    "is_active_regression",
    "active_validation",
    "production_validation",
    "include_in_validation",
    "include_in_regression",
    "regression_active",
]

QUARANTINE_HINT_KEYS = [
    "quarantined",
    "is_quarantined",
    "quarantine",
    "excluded_from_validation",
    "exclude_from_validation",
    "validation_excluded",
]

CATEGORY_KEYS = [
    "gap_category",
    "category",
    "benchmark_category",
]

ID_KEYS = [
    "case_id",
    "benchmark_case_id",
    "id",
    "record_id",
]


def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing input file: {path}")

    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def detect_records(payload):
    if isinstance(payload, list):
        return payload, "root_list"

    if not isinstance(payload, dict):
        raise ValueError("Benchmark suite must be a JSON object or JSON list.")

    for key in ["all_cases", "cases", "benchmark_cases", "records", "data"]:
        value = payload.get(key)
        if isinstance(value, list):
            return value, key

    raise ValueError("Could not detect benchmark case list in input JSON.")


def first_present(record, keys):
    for key in keys:
        if key in record:
            return key, record.get(key)
    return None, None


def normalize_bool(value):
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in {"true", "yes", "y", "1", "active", "included", "include"}:
            return True
        if cleaned in {"false", "no", "n", "0", "inactive", "excluded", "exclude"}:
            return False

    if isinstance(value, int):
        if value == 1:
            return True
        if value == 0:
            return False

    return None


def get_case_id(record, index):
    key, value = first_present(record, ID_KEYS)
    if value not in [None, ""]:
        return str(value)
    return f"case_index_{index + 1:03d}"


def get_category(record):
    key, value = first_present(record, CATEGORY_KEYS)
    if value not in [None, ""]:
        return str(value)
    return "UNKNOWN"


def audit_case(record, index):
    case_id = get_case_id(record, index)
    category = get_category(record)

    active_key, active_raw = first_present(record, ACTIVE_HINT_KEYS)
    quarantine_key, quarantine_raw = first_present(record, QUARANTINE_HINT_KEYS)

    active_value = normalize_bool(active_raw)
    quarantine_value = normalize_bool(quarantine_raw)

    status_reasons = []

    if quarantine_value is True:
        eligibility_status = "NOT_ACTIVE_QUARANTINED"
        status_reasons.append(f"{quarantine_key} is true")
    elif active_value is True:
        eligibility_status = "ACTIVE_VALIDATION_ELIGIBLE"
        status_reasons.append(f"{active_key} is true")
    elif active_value is False:
        eligibility_status = "NOT_ACTIVE_FLAG_FALSE"
        status_reasons.append(f"{active_key} is false")
    elif quarantine_value is False:
        eligibility_status = "UNKNOWN_ACTIVE_FIELD_MISSING"
        status_reasons.append(f"{quarantine_key} is false, but no active eligibility flag was found")
    else:
        eligibility_status = "UNKNOWN_ACTIVE_FIELD_MISSING"
        status_reasons.append("No recognizable active-validation or quarantine flag found")

    return {
        "index": index + 1,
        "case_id": case_id,
        "category": category,
        "eligibility_status": eligibility_status,
        "active_field": active_key,
        "active_raw_value": active_raw,
        "active_normalized": active_value,
        "quarantine_field": quarantine_key,
        "quarantine_raw_value": quarantine_raw,
        "quarantine_normalized": quarantine_value,
        "reason": "; ".join(status_reasons),
    }


def count_by(items, key):
    counts = {}
    for item in items:
        value = item.get(key, "UNKNOWN")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: str(pair[0])))


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(result):
    lines = []

    lines.append("Benchmark Active Eligibility Auditor 153")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Input:     {INPUT_SUITE}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")

    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Detected records path:       {result['records_path']}")
    lines.append(f"Total benchmark cases:       {result['total_cases']}")
    lines.append(f"Active eligible cases:       {result['active_eligible_count']}")
    lines.append(f"Not active / excluded cases: {result['not_active_count']}")
    lines.append(f"Unknown eligibility cases:   {result['unknown_count']}")
    lines.append("")

    lines.append("Eligibility Status Counts")
    lines.append("-" * 100)
    for status, count in result["eligibility_status_counts"].items():
        lines.append(f"{status:<35} {count}")
    lines.append("")

    lines.append("Category Counts")
    lines.append("-" * 100)
    for category, count in result["category_counts"].items():
        lines.append(f"{category:<35} {count}")
    lines.append("")

    lines.append("Case-Level Eligibility")
    lines.append("-" * 100)
    for item in result["cases"]:
        lines.append(
            f"{item['index']:>3}. {item['case_id']:<35} "
            f"{item['category']:<25} {item['eligibility_status']}"
        )
        lines.append(f"     Reason: {item['reason']}")
    lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    lines.append(
        "This script audits benchmark eligibility fields only. It does not modify the benchmark suite."
    )
    lines.append(
        "If Script 137 validates fewer cases than the total benchmark corpus, the difference is usually due to "
        "quarantined cases, inactive regression flags, or missing active-validation eligibility fields."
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

    payload = load_json(INPUT_SUITE)
    records, records_path = detect_records(payload)

    audited_cases = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            audited_cases.append({
                "index": index + 1,
                "case_id": f"case_index_{index + 1:03d}",
                "category": "UNKNOWN",
                "eligibility_status": "INVALID_RECORD",
                "active_field": None,
                "active_raw_value": None,
                "active_normalized": None,
                "quarantine_field": None,
                "quarantine_raw_value": None,
                "quarantine_normalized": None,
                "reason": "Record is not a JSON object",
            })
        else:
            audited_cases.append(audit_case(record, index))

    active_eligible = [
        item for item in audited_cases
        if item["eligibility_status"] == "ACTIVE_VALIDATION_ELIGIBLE"
    ]

    unknown = [
        item for item in audited_cases
        if item["eligibility_status"] in {"UNKNOWN_ACTIVE_FIELD_MISSING", "INVALID_RECORD"}
    ]

    not_active = [
        item for item in audited_cases
        if item["eligibility_status"] not in {"ACTIVE_VALIDATION_ELIGIBLE"}
    ]

    result = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": SCRIPT_NAME,
        "status": "PASSED",
        "input": str(INPUT_SUITE),
        "records_path": records_path,
        "total_cases": len(audited_cases),
        "active_eligible_count": len(active_eligible),
        "not_active_count": len(not_active),
        "unknown_count": len(unknown),
        "eligibility_status_counts": count_by(audited_cases, "eligibility_status"),
        "category_counts": count_by(audited_cases, "category"),
        "cases": audited_cases,
    }

    OUTPUT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    write_jsonl(OUTPUT_JSONL, audited_cases)
    OUTPUT_REPORT.write_text(build_report(result), encoding="utf-8")

    print("")
    print("Benchmark Active Eligibility Auditor 153")
    print("=" * 80)
    print(f"Status: {result['status']}")
    print(f"Total benchmark cases:       {result['total_cases']}")
    print(f"Active eligible cases:       {result['active_eligible_count']}")
    print(f"Not active / excluded cases: {result['not_active_count']}")
    print(f"Unknown eligibility cases:   {result['unknown_count']}")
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
