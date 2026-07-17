import json
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_JSON = PROJECT_ROOT / "analytics" / "training_dataset" / "clean_precision_training_examples.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "training_dataset"
OUTPUT_JSON = OUTPUT_DIR / "126_clean_precision_benchmark_validation.json"
OUTPUT_REPORT = OUTPUT_DIR / "126_clean_precision_benchmark_validation_report.txt"


ALLOWED_QUALITY = {"HIGH_QUALITY", "MODERATE_QUALITY"}
DISALLOWED_QUALITY = {"LOW_QUALITY"}

REQUIRED_MIN_EXAMPLES = 10
REQUIRED_MIN_CATEGORIES = 4
WARNING_MIN_CATEGORY_COUNT = 2


CATEGORY_KEYS = [
    "category",
    "gap_category",
    "target_category",
    "clinical_category",
    "label",
]

EVIDENCE_KEYS = [
    "clinical_evidence",
    "evidence",
    "rebuilt_evidence",
    "clean_evidence",
    "source_evidence",
    "evidence_text",
    "evidence_phrase",
    "supporting_evidence",
    "validated_evidence",
    "extracted_evidence",
]

PATIENT_KEYS = [
    "patient",
    "patient_name",
    "source_patient",
    "patient_id",
]


DEMOGRAPHIC_HEADER_TERMS = [
    "name:",
    "dob:",
    "date of birth",
    "mrn",
    "account",
    "insurance",
    "address:",
    "phone:",
]

SURGICAL_HISTORY_TERMS = [
    "past surgical history",
    "surgical history",
]


def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def first_value(record, keys, default="UNKNOWN"):
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip():
            return value
    return default


def numeric_quality(score):
    if score >= 0.80:
        return "HIGH_QUALITY"
    if score >= 0.60:
        return "MODERATE_QUALITY"
    return "LOW_QUALITY"


def classify_precision_score(value):
    if isinstance(value, dict):
        for key in [
            "quality_score",
            "quality",
            "precision_quality",
            "quality_label",
            "score_label",
            "classification",
            "rating",
        ]:
            nested_value = value.get(key)
            if nested_value is not None and str(nested_value).strip():
                return str(nested_value).strip()

        for key in ["score", "value", "precision_score"]:
            nested_value = value.get(key)
            if isinstance(nested_value, (int, float)):
                return numeric_quality(nested_value)

    if isinstance(value, (int, float)):
        return numeric_quality(value)

    if isinstance(value, str):
        cleaned = value.strip()

        if cleaned in {"HIGH_QUALITY", "MODERATE_QUALITY", "LOW_QUALITY"}:
            return cleaned

        try:
            return numeric_quality(float(cleaned))
        except ValueError:
            return cleaned

    return "UNKNOWN"


def get_quality(record):
    for key in [
        "precision_quality",
        "quality",
        "evidence_quality",
        "score_label",
        "quality_label",
    ]:
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()

    if "precision_score" in record:
        return classify_precision_score(record.get("precision_score"))

    if "cleaning_metadata" in record and isinstance(record["cleaning_metadata"], dict):
        metadata = record["cleaning_metadata"]

        for key in [
            "quality_label_used",
            "precision_quality",
            "quality",
            "evidence_quality",
            "score_label",
            "quality_label",
        ]:
            value = metadata.get(key)
            if value is not None and str(value).strip():
                return str(value).strip()

    return "UNKNOWN"


def normalize_record(record):
    if not isinstance(record, dict):
        return {}

    normalized = dict(record)

    normalized["_category"] = str(first_value(record, CATEGORY_KEYS, "UNKNOWN")).strip()
    normalized["_quality"] = get_quality(record)
    normalized["_evidence"] = str(first_value(record, EVIDENCE_KEYS, "")).strip()
    normalized["_patient"] = str(first_value(record, PATIENT_KEYS, "UNKNOWN")).strip()

    return normalized


def detect_contamination(evidence):
    evidence_lower = evidence.lower()

    demographic_hits = [
        term for term in DEMOGRAPHIC_HEADER_TERMS
        if term in evidence_lower
    ]

    surgical_history_hits = [
        term for term in SURGICAL_HISTORY_TERMS
        if term in evidence_lower
    ]

    return demographic_hits, surgical_history_hits


def collect_schema_preview(records):
    key_counter = Counter()

    for record in records:
        if isinstance(record, dict):
            for key in record.keys():
                key_counter[key] += 1

    first_record_keys = []
    first_precision_score = None
    first_cleaning_metadata = None

    if records and isinstance(records[0], dict):
        first_record_keys = list(records[0].keys())
        first_precision_score = records[0].get("precision_score")
        first_cleaning_metadata = records[0].get("cleaning_metadata")

    return {
        "first_record_keys": first_record_keys,
        "all_detected_keys": dict(sorted(key_counter.items())),
        "first_precision_score": first_precision_score,
        "first_cleaning_metadata": first_cleaning_metadata,
    }


def validate_records(records):
    normalized_records = []
    issues = []
    warnings = []

    category_counts = Counter()
    quality_counts = Counter()
    patient_counts = Counter()
    evidence_lengths = []

    duplicate_tracker = defaultdict(list)

    for index, raw_record in enumerate(records, start=1):
        record = normalize_record(raw_record)

        category = record["_category"]
        quality = record["_quality"]
        evidence = record["_evidence"]
        patient = record["_patient"]

        category_counts[category] += 1
        quality_counts[quality] += 1
        patient_counts[patient] += 1
        evidence_lengths.append(len(evidence))

        duplicate_key = evidence.strip().lower()
        if duplicate_key:
            duplicate_tracker[duplicate_key].append(index)

        record_issues = []
        record_warnings = []

        if quality in DISALLOWED_QUALITY:
            record_issues.append("DISALLOWED_LOW_QUALITY_RECORD")

        if quality not in ALLOWED_QUALITY:
            record_issues.append("QUALITY_NOT_ALLOWED_FOR_BENCHMARK")

        if not evidence.strip():
            record_issues.append("EMPTY_EVIDENCE")

        if category == "UNKNOWN":
            record_issues.append("UNKNOWN_CATEGORY")

        demographic_hits, surgical_history_hits = detect_contamination(evidence)

        if demographic_hits:
            record_issues.append(
                "POSSIBLE_DEMOGRAPHIC_HEADER_CONTAMINATION: "
                + ", ".join(demographic_hits)
            )

        if surgical_history_hits:
            record_warnings.append(
                "POSSIBLE_SURGICAL_HISTORY_REFERENCE: "
                + ", ".join(surgical_history_hits)
            )

        if evidence.strip() and len(evidence.strip()) < 25:
            record_warnings.append("VERY_SHORT_EVIDENCE")

        if len(evidence.strip()) > 1000:
            record_warnings.append("VERY_LONG_EVIDENCE")

        record["_benchmark_validation_issues"] = record_issues
        record["_benchmark_validation_warnings"] = record_warnings
        normalized_records.append(record)

        for issue in record_issues:
            issues.append(
                {
                    "record_index": index,
                    "patient": patient,
                    "category": category,
                    "quality": quality,
                    "issue": issue,
                    "evidence": evidence,
                }
            )

        for warning in record_warnings:
            warnings.append(
                {
                    "record_index": index,
                    "patient": patient,
                    "category": category,
                    "quality": quality,
                    "warning": warning,
                    "evidence": evidence,
                }
            )

    duplicate_warnings = []
    for duplicate_evidence, indexes in duplicate_tracker.items():
        if len(indexes) > 1:
            duplicate_warnings.append(
                {
                    "record_indexes": indexes,
                    "warning": "DUPLICATE_EVIDENCE_REVIEW_ONLY",
                    "evidence": duplicate_evidence,
                }
            )

    benchmark_warnings = []

    if len(records) < REQUIRED_MIN_EXAMPLES:
        benchmark_warnings.append(
            f"Dataset has fewer than {REQUIRED_MIN_EXAMPLES} examples."
        )

    if len(category_counts) < REQUIRED_MIN_CATEGORIES:
        benchmark_warnings.append(
            f"Dataset has fewer than {REQUIRED_MIN_CATEGORIES} represented categories."
        )

    low_count_categories = {
        category: count
        for category, count in category_counts.items()
        if count < WARNING_MIN_CATEGORY_COUNT
    }

    if low_count_categories:
        benchmark_warnings.append(
            "Some categories have fewer than "
            f"{WARNING_MIN_CATEGORY_COUNT} examples: {low_count_categories}"
        )

    validation_status = "PASSED"

    if issues:
        validation_status = "FAILED"
    elif warnings or duplicate_warnings or benchmark_warnings:
        validation_status = "PASSED_WITH_WARNINGS"

    summary = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "input": str(INPUT_JSON),
        "total_examples": len(records),
        "validation_status": validation_status,
        "schema_preview": collect_schema_preview(records),
        "quality_counts": dict(quality_counts),
        "category_counts": dict(category_counts),
        "patient_counts": dict(patient_counts),
        "average_evidence_length": round(sum(evidence_lengths) / len(evidence_lengths), 1)
        if evidence_lengths else 0,
        "shortest_evidence_length": min(evidence_lengths) if evidence_lengths else 0,
        "longest_evidence_length": max(evidence_lengths) if evidence_lengths else 0,
        "issue_count": len(issues),
        "warning_count": len(warnings),
        "duplicate_warning_count": len(duplicate_warnings),
        "benchmark_warnings": benchmark_warnings,
        "records": normalized_records,
        "issues": issues,
        "warnings": warnings,
        "duplicate_warnings": duplicate_warnings,
    }

    return summary


def write_json(summary):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)


def write_report(summary):
    lines = []

    lines.append("Clean Precision Benchmark Validator 126")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {summary['generated']}")
    lines.append(f"Input:     {summary['input']}")
    lines.append(f"Status:    {summary['validation_status']}")
    lines.append("")

    lines.append("Schema Preview")
    lines.append("-" * 100)
    lines.append("First record keys:")
    for key in summary["schema_preview"]["first_record_keys"]:
        lines.append(f"  - {key}")
    lines.append("")
    lines.append("First precision_score value:")
    lines.append(str(summary["schema_preview"]["first_precision_score"]))
    lines.append("")
    lines.append("First cleaning_metadata value:")
    lines.append(str(summary["schema_preview"]["first_cleaning_metadata"]))
    lines.append("")

    lines.append("Dataset Summary")
    lines.append("-" * 100)
    lines.append(f"Total examples:             {summary['total_examples']}")
    lines.append(f"Issue count:                {summary['issue_count']}")
    lines.append(f"Warning count:              {summary['warning_count']}")
    lines.append(f"Duplicate warning count:    {summary['duplicate_warning_count']}")
    lines.append(f"Average evidence length:    {summary['average_evidence_length']}")
    lines.append(f"Shortest evidence:          {summary['shortest_evidence_length']}")
    lines.append(f"Longest evidence:           {summary['longest_evidence_length']}")
    lines.append("")

    lines.append("Quality Counts")
    lines.append("-" * 100)
    for quality, count in sorted(summary["quality_counts"].items()):
        lines.append(f"{quality:<25} {count}")
    lines.append("")

    lines.append("Category Counts")
    lines.append("-" * 100)
    for category, count in sorted(summary["category_counts"].items()):
        lines.append(f"{category:<35} {count}")
    lines.append("")

    lines.append("Patient Counts")
    lines.append("-" * 100)
    for patient, count in sorted(summary["patient_counts"].items()):
        lines.append(f"{patient:<35} {count}")
    lines.append("")

    lines.append("Benchmark Warnings")
    lines.append("-" * 100)
    if summary["benchmark_warnings"]:
        for warning in summary["benchmark_warnings"]:
            lines.append(f"- {warning}")
    else:
        lines.append("No benchmark warnings.")
    lines.append("")

    lines.append("Blocking Validation Issues")
    lines.append("-" * 100)
    if summary["issues"]:
        for issue in summary["issues"]:
            lines.append(
                f"Record {issue['record_index']} | "
                f"{issue['patient']} | "
                f"{issue['category']} | "
                f"{issue['quality']} | "
                f"{issue['issue']}"
            )
            lines.append(f"Evidence: {issue['evidence']}")
            lines.append("")
    else:
        lines.append("No blocking validation issues detected.")
    lines.append("")

    lines.append("Review Warnings")
    lines.append("-" * 100)
    if summary["warnings"]:
        for warning in summary["warnings"]:
            lines.append(
                f"Record {warning['record_index']} | "
                f"{warning['patient']} | "
                f"{warning['category']} | "
                f"{warning['quality']} | "
                f"{warning['warning']}"
            )
            lines.append(f"Evidence: {warning['evidence']}")
            lines.append("")
    else:
        lines.append("No record-level warnings detected.")
    lines.append("")

    lines.append("Duplicate Evidence Warnings")
    lines.append("-" * 100)
    if summary["duplicate_warnings"]:
        for warning in summary["duplicate_warnings"]:
            lines.append(f"Records: {warning['record_indexes']}")
            lines.append(f"Warning: {warning['warning']}")
            lines.append(f"Evidence: {warning['evidence']}")
            lines.append("")
    else:
        lines.append("No duplicate evidence warnings detected.")
    lines.append("")

    lines.append("Benchmark Decision")
    lines.append("-" * 100)
    if summary["validation_status"] == "PASSED":
        lines.append("PASSED: Dataset is acceptable for future benchmarking.")
    elif summary["validation_status"] == "PASSED_WITH_WARNINGS":
        lines.append("PASSED_WITH_WARNINGS: Dataset is acceptable for benchmarking.")
        lines.append("Warnings should be reviewed, but they do not block Script 127.")
    else:
        lines.append("FAILED: Dataset contains unresolved benchmark-blocking problems.")

    lines.append("")
    lines.append("Required future benchmark input:")
    lines.append(r"analytics\training_dataset\clean_precision_training_examples.json")
    lines.append("")
    lines.append("Saved:")
    lines.append(f"  {OUTPUT_JSON}")
    lines.append(f"  {OUTPUT_REPORT}")
    lines.append("")
    lines.append("Open with:")
    lines.append(f'notepad "{OUTPUT_REPORT}"')

    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    print("")
    print("Clean Precision Benchmark Validator 126")
    print("=" * 100)

    records = load_json(INPUT_JSON)

    if not isinstance(records, list):
        raise ValueError("Input JSON must be a list of training examples.")

    summary = validate_records(records)

    write_json(summary)
    write_report(summary)

    print(f"Input examples: {summary['total_examples']}")
    print(f"Status:         {summary['validation_status']}")
    print(f"Issues:         {summary['issue_count']}")
    print(f"Warnings:       {summary['warning_count']}")
    print(f"Duplicates:     {summary['duplicate_warning_count']}")
    print("")
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_REPORT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
