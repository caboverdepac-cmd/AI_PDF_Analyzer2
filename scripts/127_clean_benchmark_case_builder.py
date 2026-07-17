import json
from collections import Counter
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRAINING_DATASET_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

INPUT_JSON = TRAINING_DATASET_DIR / "clean_precision_training_examples.json"

OUTPUT_JSON = TRAINING_DATASET_DIR / "benchmark_cases_127.json"
OUTPUT_JSONL = TRAINING_DATASET_DIR / "benchmark_cases_127.jsonl"
OUTPUT_REPORT = TRAINING_DATASET_DIR / "127_benchmark_case_builder_report.txt"


REQUIRED_SOURCE_FIELDS = [
    "patient",
    "gap_category",
    "gap_term",
    "clinical_evidence",
    "review_decision",
]


def load_records(path):
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(f"Expected a list of records in {path}")

    return data


def safe_text(value):
    if value is None:
        return ""

    return str(value).strip()


def make_case_id(index, record):
    patient = safe_text(record.get("patient")).upper().replace(" ", "_")
    category = safe_text(record.get("gap_category")).upper().replace(" ", "_")

    if not patient:
        patient = "UNKNOWN_PATIENT"

    if not category:
        category = "UNKNOWN_CATEGORY"

    return f"BC127_{index + 1:04d}_{patient}_{category}"


def get_clinical_context(record):
    clinical_context = safe_text(record.get("clinical_context"))

    if clinical_context:
        return clinical_context, "clinical_context"

    input_source = safe_text(record.get("input_source"))

    if input_source:
        return input_source, "input_source_fallback"

    clinical_evidence = safe_text(record.get("clinical_evidence"))

    if clinical_evidence:
        return clinical_evidence, "clinical_evidence_fallback"

    return "", "missing"


def validate_required_fields(record):
    missing = []

    for field in REQUIRED_SOURCE_FIELDS:
        if not safe_text(record.get(field)):
            missing.append(field)

    return missing


def build_benchmark_case(index, record):
    clinical_context, context_source = get_clinical_context(record)

    return {
        "case_id": make_case_id(index, record),
        "source_record_index": index,
        "patient": safe_text(record.get("patient")),
        "gap_category": safe_text(record.get("gap_category")),
        "gap_term": safe_text(record.get("gap_term")),
        "clinical_evidence": safe_text(record.get("clinical_evidence")),
        "clinical_context": clinical_context,
        "expected_decision": safe_text(record.get("review_decision")),
        "benchmark_metadata": {
            "builder_script": "127_clean_benchmark_case_builder.py",
            "builder_stage": "Clean Benchmark Case Builder",
            "source_file": str(INPUT_JSON),
            "context_source": context_source,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        },
    }


def write_json(records):
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSON.open("w", encoding="utf-8") as file:
        json.dump(records, file, indent=2, ensure_ascii=False)


def write_jsonl(records):
    OUTPUT_JSONL.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSONL.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_report(
    source_records,
    benchmark_cases,
    errors,
    warnings,
    category_counts,
    decision_counts,
    context_source_counts,
):
    status = "FAILED" if errors else "PASSED_WITH_WARNINGS" if warnings else "PASSED"

    lines = []

    lines.append("Clean Benchmark Case Builder 127")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Input:     {INPUT_JSON}")
    lines.append(f"Output:    {OUTPUT_JSON}")
    lines.append(f"Output:    {OUTPUT_JSONL}")
    lines.append("")
    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append("Convert the approved Script 126 benchmark dataset into stable benchmark test cases.")
    lines.append("This script intentionally uses ONLY clean_precision_training_examples.json.")
    lines.append("LOW_QUALITY examples should already have been removed by Script 125E.")
    lines.append("")
    lines.append(f"Status: {status}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Source records seen:      {len(source_records)}")
    lines.append(f"Benchmark cases created:  {len(benchmark_cases)}")
    lines.append(f"Errors:                   {len(errors)}")
    lines.append(f"Warnings:                 {len(warnings)}")
    lines.append("")

    lines.append("Category Distribution")
    lines.append("-" * 100)

    if category_counts:
        for category, count in sorted(category_counts.items()):
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No categories found.")

    lines.append("")

    lines.append("Expected Decision Distribution")
    lines.append("-" * 100)

    if decision_counts:
        for decision, count in sorted(decision_counts.items()):
            lines.append(f"{decision:<35} {count}")
    else:
        lines.append("No decisions found.")

    lines.append("")

    lines.append("Clinical Context Source Distribution")
    lines.append("-" * 100)

    if context_source_counts:
        for source, count in sorted(context_source_counts.items()):
            lines.append(f"{source:<35} {count}")
    else:
        lines.append("No context source data found.")

    lines.append("")

    lines.append("Validation Errors")
    lines.append("-" * 100)

    if errors:
        for error in errors:
            lines.append(error)
    else:
        lines.append("None")

    lines.append("")

    lines.append("Warnings")
    lines.append("-" * 100)

    if warnings:
        for warning in warnings:
            lines.append(warning)
    else:
        lines.append("None")

    lines.append("")

    lines.append("Saved Outputs")
    lines.append("-" * 100)

    if errors:
        lines.append("Benchmark JSON and JSONL were not written because validation failed.")
    else:
        lines.append(f"  {OUTPUT_JSON}")
        lines.append(f"  {OUTPUT_JSONL}")
        lines.append(f"  {OUTPUT_REPORT}")

    lines.append("")

    with OUTPUT_REPORT.open("w", encoding="utf-8") as file:
        file.write("\n".join(lines))

    return status


def main():
    print("")
    print("Clean Benchmark Case Builder 127")
    print("=" * 100)

    source_records = load_records(INPUT_JSON)

    benchmark_cases = []
    errors = []
    warnings = []

    category_counts = Counter()
    decision_counts = Counter()
    context_source_counts = Counter()

    for index, record in enumerate(source_records):
        missing_required = validate_required_fields(record)

        if missing_required:
            errors.append(
                f"Record {index}: missing required field(s): {', '.join(missing_required)}"
            )
            continue

        quality_score = safe_text(
            record.get("precision_score", {}).get("quality_score")
            if isinstance(record.get("precision_score"), dict)
            else ""
        )

        if quality_score == "LOW_QUALITY":
            errors.append(
                f"Record {index}: LOW_QUALITY example found in clean precision dataset."
            )
            continue

        benchmark_case = build_benchmark_case(index, record)

        context_source = benchmark_case["benchmark_metadata"]["context_source"]

        if context_source != "clinical_context":
            warnings.append(
                f"Record {index}: clinical_context missing; used {context_source}."
            )

        if not benchmark_case["clinical_context"]:
            errors.append(
                f"Record {index}: unable to create clinical_context fallback."
            )
            continue

        benchmark_cases.append(benchmark_case)

        category_counts[benchmark_case["gap_category"]] += 1
        decision_counts[benchmark_case["expected_decision"]] += 1
        context_source_counts[context_source] += 1

    status = write_report(
        source_records=source_records,
        benchmark_cases=benchmark_cases,
        errors=errors,
        warnings=warnings,
        category_counts=category_counts,
        decision_counts=decision_counts,
        context_source_counts=context_source_counts,
    )

    if not errors:
        write_json(benchmark_cases)
        write_jsonl(benchmark_cases)

    print(f"Status: {status}")
    print(f"Source records seen:     {len(source_records)}")
    print(f"Benchmark cases created: {len(benchmark_cases)}")
    print(f"Errors:                  {len(errors)}")
    print(f"Warnings:                {len(warnings)}")
    print("")
    print("Saved:")
    print(f"  {OUTPUT_REPORT}")

    if not errors:
        print(f"  {OUTPUT_JSON}")
        print(f"  {OUTPUT_JSONL}")

    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
