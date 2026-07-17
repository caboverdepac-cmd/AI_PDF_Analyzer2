import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DATASET_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

APPROVED_SOURCE_JSON = TRAINING_DATASET_DIR / "clean_precision_training_examples.json"
BENCHMARK_CASES_JSON = TRAINING_DATASET_DIR / "benchmark_cases_127.json"
BENCHMARK_CASES_JSONL = TRAINING_DATASET_DIR / "benchmark_cases_127.jsonl"

OUTPUT_JSON = TRAINING_DATASET_DIR / "benchmark_profile_128.json"
OUTPUT_CSV = TRAINING_DATASET_DIR / "benchmark_profile_128.csv"
OUTPUT_REPORT = TRAINING_DATASET_DIR / "128_benchmark_dataset_profiler_report.txt"


REQUIRED_CASE_FIELDS = [
    "case_id",
    "patient",
    "gap_category",
    "gap_term",
    "clinical_evidence",
    "clinical_context",
    "expected_decision",
]

OPTIONAL_CASE_FIELDS = [
    "source_record_index",
    "benchmark_metadata",
]


def load_json_file(path):
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list in: {path}")

    return data


def load_jsonl_file(path):
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")

    records = []

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            stripped = line.strip()

            if not stripped:
                continue

            try:
                record = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSONL record in {path} at line {line_number}: {exc}"
                ) from exc

            records.append(record)

    return records


def safe_text(value):
    if value is None:
        return ""

    return str(value).strip()


def word_count(value):
    text = safe_text(value)
    if not text:
        return 0

    return len(text.split())


def char_count(value):
    return len(safe_text(value))


def calculate_basic_stats(values):
    cleaned = [value for value in values if isinstance(value, int)]

    if not cleaned:
        return {
            "count": 0,
            "min": 0,
            "max": 0,
            "average": 0,
        }

    return {
        "count": len(cleaned),
        "min": min(cleaned),
        "max": max(cleaned),
        "average": round(sum(cleaned) / len(cleaned), 2),
    }


def detect_missing_fields(records):
    missing_by_case = []

    for index, record in enumerate(records):
        missing_fields = []

        for field in REQUIRED_CASE_FIELDS:
            value = record.get(field)

            if value is None:
                missing_fields.append(field)
            elif isinstance(value, str) and not value.strip():
                missing_fields.append(field)

        if missing_fields:
            missing_by_case.append(
                {
                    "record_index": index,
                    "case_id": record.get("case_id", ""),
                    "missing_fields": missing_fields,
                }
            )

    return missing_by_case


def detect_duplicate_case_ids(records):
    case_ids = [safe_text(record.get("case_id")) for record in records]
    counts = Counter(case_ids)

    duplicates = []

    for case_id, count in counts.items():
        if case_id and count > 1:
            duplicates.append(
                {
                    "case_id": case_id,
                    "count": count,
                }
            )

    blank_count = counts.get("", 0)

    return duplicates, blank_count


def compare_json_and_jsonl(json_records, jsonl_records):
    json_ids = [safe_text(record.get("case_id")) for record in json_records]
    jsonl_ids = [safe_text(record.get("case_id")) for record in jsonl_records]

    json_id_set = set(json_ids)
    jsonl_id_set = set(jsonl_ids)

    return {
        "json_count": len(json_records),
        "jsonl_count": len(jsonl_records),
        "counts_match": len(json_records) == len(jsonl_records),
        "case_ids_match": json_id_set == jsonl_id_set,
        "missing_from_jsonl": sorted(list(json_id_set - jsonl_id_set)),
        "missing_from_json": sorted(list(jsonl_id_set - json_id_set)),
    }


def build_category_profiles(records):
    grouped = defaultdict(list)

    for record in records:
        category = safe_text(record.get("gap_category")) or "UNKNOWN"
        grouped[category].append(record)

    profiles = []

    for category in sorted(grouped.keys()):
        category_records = grouped[category]

        evidence_char_lengths = [
            char_count(record.get("clinical_evidence"))
            for record in category_records
        ]

        evidence_word_lengths = [
            word_count(record.get("clinical_evidence"))
            for record in category_records
        ]

        context_char_lengths = [
            char_count(record.get("clinical_context"))
            for record in category_records
        ]

        patients = sorted(
            {
                safe_text(record.get("patient"))
                for record in category_records
                if safe_text(record.get("patient"))
            }
        )

        expected_decisions = Counter(
            safe_text(record.get("expected_decision")) or "UNKNOWN"
            for record in category_records
        )

        profiles.append(
            {
                "gap_category": category,
                "case_count": len(category_records),
                "unique_patient_count": len(patients),
                "patients": patients,
                "expected_decision_distribution": dict(sorted(expected_decisions.items())),
                "clinical_evidence_char_stats": calculate_basic_stats(evidence_char_lengths),
                "clinical_evidence_word_stats": calculate_basic_stats(evidence_word_lengths),
                "clinical_context_char_stats": calculate_basic_stats(context_char_lengths),
            }
        )

    return profiles


def determine_readiness(
    records,
    missing_fields,
    duplicate_case_ids,
    blank_case_id_count,
    json_jsonl_comparison,
):
    blocking_issues = []
    warnings = []

    if not records:
        blocking_issues.append("No benchmark cases were found.")

    if missing_fields:
        blocking_issues.append("One or more benchmark cases are missing required fields.")

    if duplicate_case_ids:
        blocking_issues.append("Duplicate benchmark case IDs were found.")

    if blank_case_id_count:
        blocking_issues.append("One or more benchmark cases have blank case IDs.")

    if not json_jsonl_comparison["counts_match"]:
        blocking_issues.append("benchmark_cases_127.json and benchmark_cases_127.jsonl counts do not match.")

    if not json_jsonl_comparison["case_ids_match"]:
        blocking_issues.append("benchmark_cases_127.json and benchmark_cases_127.jsonl case IDs do not match.")

    category_counts = Counter(
        safe_text(record.get("gap_category")) or "UNKNOWN"
        for record in records
    )

    low_volume_categories = {
        category: count
        for category, count in category_counts.items()
        if count < 2
    }

    if low_volume_categories:
        warnings.append(
            "Some categories have fewer than 2 benchmark cases and may be weak for category-level testing."
        )

    if len(category_counts) < 3:
        warnings.append(
            "Benchmark dataset has fewer than 3 categories represented."
        )

    if blocking_issues:
        status = "FAILED"
    elif warnings:
        status = "PASSED_WITH_WARNINGS"
    else:
        status = "PASSED"

    return {
        "status": status,
        "blocking_issues": blocking_issues,
        "warnings": warnings,
        "low_volume_categories": low_volume_categories,
    }


def write_profile_json(profile):
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSON.open("w", encoding="utf-8") as file:
        json.dump(profile, file, indent=2, ensure_ascii=False)


def write_category_csv(category_profiles):
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "gap_category",
        "case_count",
        "unique_patient_count",
        "patients",
        "expected_decision_distribution",
        "evidence_char_min",
        "evidence_char_max",
        "evidence_char_average",
        "evidence_word_min",
        "evidence_word_max",
        "evidence_word_average",
        "context_char_min",
        "context_char_max",
        "context_char_average",
    ]

    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for profile in category_profiles:
            evidence_char_stats = profile["clinical_evidence_char_stats"]
            evidence_word_stats = profile["clinical_evidence_word_stats"]
            context_char_stats = profile["clinical_context_char_stats"]

            writer.writerow(
                {
                    "gap_category": profile["gap_category"],
                    "case_count": profile["case_count"],
                    "unique_patient_count": profile["unique_patient_count"],
                    "patients": "; ".join(profile["patients"]),
                    "expected_decision_distribution": json.dumps(
                        profile["expected_decision_distribution"],
                        ensure_ascii=False,
                    ),
                    "evidence_char_min": evidence_char_stats["min"],
                    "evidence_char_max": evidence_char_stats["max"],
                    "evidence_char_average": evidence_char_stats["average"],
                    "evidence_word_min": evidence_word_stats["min"],
                    "evidence_word_max": evidence_word_stats["max"],
                    "evidence_word_average": evidence_word_stats["average"],
                    "context_char_min": context_char_stats["min"],
                    "context_char_max": context_char_stats["max"],
                    "context_char_average": context_char_stats["average"],
                }
            )


def format_counter(counter):
    if not counter:
        return "  None"

    lines = []

    for key, value in sorted(counter.items()):
        lines.append(f"  {key:<35} {value}")

    return "\n".join(lines)


def write_report(profile):
    lines = []

    lines.append("Benchmark Dataset Profiler 128")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {profile['generated_at']}")
    lines.append(f"Approved Source: {APPROVED_SOURCE_JSON}")
    lines.append(f"Benchmark JSON:  {BENCHMARK_CASES_JSON}")
    lines.append(f"Benchmark JSONL: {BENCHMARK_CASES_JSONL}")
    lines.append(f"Status:          {profile['readiness']['status']}")
    lines.append("")

    lines.append("Dataset Summary")
    lines.append("-" * 100)
    lines.append(f"Approved source records: {profile['source_record_count']}")
    lines.append(f"Benchmark cases:         {profile['benchmark_case_count']}")
    lines.append(f"Benchmark JSONL cases:   {profile['json_jsonl_comparison']['jsonl_count']}")
    lines.append("")

    lines.append("JSON / JSONL Consistency")
    lines.append("-" * 100)
    lines.append(f"Counts match:   {profile['json_jsonl_comparison']['counts_match']}")
    lines.append(f"Case IDs match: {profile['json_jsonl_comparison']['case_ids_match']}")
    lines.append("")

    lines.append("Category Distribution")
    lines.append("-" * 100)
    lines.append(format_counter(profile["category_distribution"]))
    lines.append("")

    lines.append("Expected Decision Distribution")
    lines.append("-" * 100)
    lines.append(format_counter(profile["expected_decision_distribution"]))
    lines.append("")

    lines.append("Patient Distribution")
    lines.append("-" * 100)
    lines.append(format_counter(profile["patient_distribution"]))
    lines.append("")

    lines.append("Clinical Evidence Length Stats")
    lines.append("-" * 100)
    evidence_char_stats = profile["clinical_evidence_char_stats"]
    evidence_word_stats = profile["clinical_evidence_word_stats"]
    lines.append(f"Character count average: {evidence_char_stats['average']}")
    lines.append(f"Character count minimum: {evidence_char_stats['min']}")
    lines.append(f"Character count maximum: {evidence_char_stats['max']}")
    lines.append(f"Word count average:      {evidence_word_stats['average']}")
    lines.append(f"Word count minimum:      {evidence_word_stats['min']}")
    lines.append(f"Word count maximum:      {evidence_word_stats['max']}")
    lines.append("")

    lines.append("Clinical Context Length Stats")
    lines.append("-" * 100)
    context_char_stats = profile["clinical_context_char_stats"]
    context_word_stats = profile["clinical_context_word_stats"]
    lines.append(f"Character count average: {context_char_stats['average']}")
    lines.append(f"Character count minimum: {context_char_stats['min']}")
    lines.append(f"Character count maximum: {context_char_stats['max']}")
    lines.append(f"Word count average:      {context_word_stats['average']}")
    lines.append(f"Word count minimum:      {context_word_stats['min']}")
    lines.append(f"Word count maximum:      {context_word_stats['max']}")
    lines.append("")

    lines.append("Per-Category Profiles")
    lines.append("-" * 100)

    for category_profile in profile["category_profiles"]:
        lines.append(f"{category_profile['gap_category']}")
        lines.append(f"  Cases:             {category_profile['case_count']}")
        lines.append(f"  Unique patients:   {category_profile['unique_patient_count']}")
        lines.append(
            f"  Evidence words avg:{category_profile['clinical_evidence_word_stats']['average']}"
        )
        lines.append(
            f"  Context chars avg: {category_profile['clinical_context_char_stats']['average']}"
        )
        lines.append("")

    lines.append("Readiness Assessment")
    lines.append("-" * 100)

    if profile["readiness"]["blocking_issues"]:
        lines.append("Blocking Issues:")
        for issue in profile["readiness"]["blocking_issues"]:
            lines.append(f"  - {issue}")
    else:
        lines.append("Blocking Issues:")
        lines.append("  None")

    lines.append("")

    if profile["readiness"]["warnings"]:
        lines.append("Warnings:")
        for warning in profile["readiness"]["warnings"]:
            lines.append(f"  - {warning}")
    else:
        lines.append("Warnings:")
        lines.append("  None")

    lines.append("")

    if profile["readiness"]["low_volume_categories"]:
        lines.append("Low-Volume Categories")
        lines.append("-" * 100)
        for category, count in sorted(profile["readiness"]["low_volume_categories"].items()):
            lines.append(f"  {category:<35} {count}")
        lines.append("")

    lines.append("Missing Required Fields")
    lines.append("-" * 100)

    if profile["missing_required_fields"]:
        for item in profile["missing_required_fields"]:
            lines.append(
                f"  Record index {item['record_index']} | Case ID: {item['case_id']} | Missing: {', '.join(item['missing_fields'])}"
            )
    else:
        lines.append("  None")

    lines.append("")

    lines.append("Duplicate Case IDs")
    lines.append("-" * 100)

    if profile["duplicate_case_ids"]:
        for item in profile["duplicate_case_ids"]:
            lines.append(f"  {item['case_id']} | Count: {item['count']}")
    else:
        lines.append("  None")

    lines.append("")

    lines.append("Saved Outputs")
    lines.append("-" * 100)
    lines.append(f"  {OUTPUT_JSON}")
    lines.append(f"  {OUTPUT_CSV}")
    lines.append(f"  {OUTPUT_REPORT}")
    lines.append("")

    with OUTPUT_REPORT.open("w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def build_profile():
    source_records = load_json_file(APPROVED_SOURCE_JSON)
    benchmark_records = load_json_file(BENCHMARK_CASES_JSON)
    benchmark_jsonl_records = load_jsonl_file(BENCHMARK_CASES_JSONL)

    category_distribution = Counter(
        safe_text(record.get("gap_category")) or "UNKNOWN"
        for record in benchmark_records
    )

    expected_decision_distribution = Counter(
        safe_text(record.get("expected_decision")) or "UNKNOWN"
        for record in benchmark_records
    )

    patient_distribution = Counter(
        safe_text(record.get("patient")) or "UNKNOWN"
        for record in benchmark_records
    )

    evidence_char_lengths = [
        char_count(record.get("clinical_evidence"))
        for record in benchmark_records
    ]

    evidence_word_lengths = [
        word_count(record.get("clinical_evidence"))
        for record in benchmark_records
    ]

    context_char_lengths = [
        char_count(record.get("clinical_context"))
        for record in benchmark_records
    ]

    context_word_lengths = [
        word_count(record.get("clinical_context"))
        for record in benchmark_records
    ]

    missing_required_fields = detect_missing_fields(benchmark_records)
    duplicate_case_ids, blank_case_id_count = detect_duplicate_case_ids(benchmark_records)
    json_jsonl_comparison = compare_json_and_jsonl(
        benchmark_records,
        benchmark_jsonl_records,
    )

    category_profiles = build_category_profiles(benchmark_records)

    readiness = determine_readiness(
        records=benchmark_records,
        missing_fields=missing_required_fields,
        duplicate_case_ids=duplicate_case_ids,
        blank_case_id_count=blank_case_id_count,
        json_jsonl_comparison=json_jsonl_comparison,
    )

    profile = {
        "script": "128_benchmark_dataset_profiler.py",
        "stage": "Benchmark Dataset Formalization",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "approved_source_file": str(APPROVED_SOURCE_JSON),
        "benchmark_cases_json": str(BENCHMARK_CASES_JSON),
        "benchmark_cases_jsonl": str(BENCHMARK_CASES_JSONL),
        "source_record_count": len(source_records),
        "benchmark_case_count": len(benchmark_records),
        "category_distribution": dict(sorted(category_distribution.items())),
        "expected_decision_distribution": dict(sorted(expected_decision_distribution.items())),
        "patient_distribution": dict(sorted(patient_distribution.items())),
        "clinical_evidence_char_stats": calculate_basic_stats(evidence_char_lengths),
        "clinical_evidence_word_stats": calculate_basic_stats(evidence_word_lengths),
        "clinical_context_char_stats": calculate_basic_stats(context_char_lengths),
        "clinical_context_word_stats": calculate_basic_stats(context_word_lengths),
        "missing_required_fields": missing_required_fields,
        "duplicate_case_ids": duplicate_case_ids,
        "blank_case_id_count": blank_case_id_count,
        "json_jsonl_comparison": json_jsonl_comparison,
        "category_profiles": category_profiles,
        "readiness": readiness,
    }

    return profile


def main():
    print("")
    print("Benchmark Dataset Profiler 128")
    print("=" * 100)
    print("")

    profile = build_profile()

    write_profile_json(profile)
    write_category_csv(profile["category_profiles"])
    write_report(profile)

    print(f"Approved source records: {profile['source_record_count']}")
    print(f"Benchmark cases:         {profile['benchmark_case_count']}")
    print(f"Status:                  {profile['readiness']['status']}")
    print("")
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_CSV}")
    print(f"  {OUTPUT_REPORT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
