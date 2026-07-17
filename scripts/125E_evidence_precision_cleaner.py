# scripts/125E_evidence_precision_cleaner.py
"""
Script 125E Evidence Precision Cleaner

Reads:
    analytics/training_dataset/precision_scored_training_examples.json

Creates:
    analytics/training_dataset/clean_precision_training_examples.json
    analytics/training_dataset/125E_precision_cleaning_report.txt

Purpose:
    Keep HIGH_QUALITY and MODERATE_QUALITY examples.
    Remove LOW_QUALITY examples.
    Preserve original fields.
    Add cleaning metadata.
    Report counts, removal reasons, and category breakdown.
"""

import json
from pathlib import Path
from collections import Counter
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = PROJECT_ROOT / "analytics" / "training_dataset" / "precision_scored_training_examples.json"
OUTPUT_FILE = PROJECT_ROOT / "analytics" / "training_dataset" / "clean_precision_training_examples.json"
REPORT_FILE = PROJECT_ROOT / "analytics" / "training_dataset" / "125E_precision_cleaning_report.txt"

KEEP_LABELS = {"HIGH_QUALITY", "MODERATE_QUALITY"}
REMOVE_LABELS = {"LOW_QUALITY"}
ALL_LABELS = KEEP_LABELS | REMOVE_LABELS


def load_json(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Missing input file: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError("Expected input JSON to be a list.")

    return data


def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def normalize_text(value):
    if value is None:
        return ""
    return str(value).strip().upper()


def recursive_find_quality_label(obj):
    """
    Recursively searches a record for HIGH_QUALITY, MODERATE_QUALITY, or LOW_QUALITY.
    This is intentionally tolerant because Script 125D may store the label under
    different nested metadata keys.
    """

    if isinstance(obj, str):
        value = normalize_text(obj)
        if value in ALL_LABELS:
            return value

    if isinstance(obj, dict):
        preferred_keys = [
            "quality_label",
            "precision_quality_label",
            "evidence_precision_quality_label",
            "evidence_quality_label",
            "quality",
            "precision_quality",
            "evidence_quality",
            "score_label",
            "precision_score_label",
            "final_quality",
            "final_label",
            "classification",
        ]

        for key in preferred_keys:
            if key in obj:
                value = normalize_text(obj.get(key))
                if value in ALL_LABELS:
                    return value

        for value in obj.values():
            found = recursive_find_quality_label(value)
            if found:
                return found

    if isinstance(obj, list):
        for item in obj:
            found = recursive_find_quality_label(item)
            if found:
                return found

    return None


def recursive_find_reason(obj):
    reason_keys = [
        "removal_reason",
        "failure_reason",
        "quality_reason",
        "precision_reason",
        "evidence_precision_reason",
        "reason",
        "explanation",
        "notes",
    ]

    if isinstance(obj, dict):
        for key in reason_keys:
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        for value in obj.values():
            found = recursive_find_reason(value)
            if found:
                return found

    if isinstance(obj, list):
        for item in obj:
            found = recursive_find_reason(item)
            if found:
                return found

    return None


def infer_category(record):
    category_keys = [
        "category",
        "target_category",
        "evidence_category",
        "answer_category",
        "label",
        "source_category",
        "finding_category",
    ]

    for key in category_keys:
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()

    metadata = record.get("metadata")
    if isinstance(metadata, dict):
        for key in category_keys:
            value = metadata.get(key)
            if value is not None and str(value).strip():
                return str(value).strip()

    return "UNKNOWN_CATEGORY"


def get_removal_reason(record, quality_label):
    found_reason = recursive_find_reason(record)
    if found_reason:
        return found_reason

    text_blob = json.dumps(record, ensure_ascii=False).lower()

    detected_reasons = []

    if "demographic" in text_blob or "header" in text_blob:
        detected_reasons.append("possible demographic/header dump")

    if "surgical history" in text_blob or "past surgical" in text_blob:
        detected_reasons.append("possible historical surgical-history false positive")

    if "category mismatch" in text_blob:
        detected_reasons.append("possible category mismatch")

    if detected_reasons:
        return "; ".join(detected_reasons)

    if quality_label == "LOW_QUALITY":
        return "LOW_QUALITY evidence precision failure"

    if quality_label == "UNKNOWN_QUALITY":
        return "UNKNOWN_QUALITY label not recognized"

    return "Removed by cleaner"


def add_cleaning_metadata(record, index, quality_label, category):
    cleaned = dict(record)

    existing_metadata = cleaned.get("cleaning_metadata")
    if not isinstance(existing_metadata, dict):
        existing_metadata = {}

    existing_metadata.update(
        {
            "cleaning_script": "125E_evidence_precision_cleaner.py",
            "cleaning_stage": "Evidence Precision Validation",
            "cleaning_decision": "KEPT",
            "cleaning_reason": f"{quality_label} retained",
            "source_record_index": index,
            "quality_label_used": quality_label,
            "category_used": category,
            "cleaned_at": datetime.now().isoformat(timespec="seconds"),
        }
    )

    cleaned["cleaning_metadata"] = existing_metadata
    return cleaned


def write_report(
    records,
    kept_records,
    removed_records,
    quality_counts,
    kept_quality_counts,
    removed_quality_counts,
    original_category_counts,
    kept_category_counts,
    removed_category_counts,
    removal_reason_counts,
):
    lines = []

    original_count = len(records)
    kept_count = len(kept_records)
    removed_count = len(removed_records)

    lines.append("Script 125E Evidence Precision Cleaner Report")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Input file: {INPUT_FILE}")
    lines.append(f"Clean output file: {OUTPUT_FILE}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 60)
    lines.append(f"Original count: {original_count}")
    lines.append(f"Kept count: {kept_count}")
    lines.append(f"Removed count: {removed_count}")

    if original_count:
        lines.append(f"Kept percentage: {(kept_count / original_count) * 100:.1f}%")
        lines.append(f"Removed percentage: {(removed_count / original_count) * 100:.1f}%")

    lines.append("")
    lines.append("Quality Breakdown - Original")
    lines.append("-" * 60)
    for label, count in quality_counts.most_common():
        lines.append(f"{label}: {count}")

    lines.append("")
    lines.append("Quality Breakdown - Kept")
    lines.append("-" * 60)
    for label, count in kept_quality_counts.most_common():
        lines.append(f"{label}: {count}")

    lines.append("")
    lines.append("Quality Breakdown - Removed")
    lines.append("-" * 60)
    for label, count in removed_quality_counts.most_common():
        lines.append(f"{label}: {count}")

    lines.append("")
    lines.append("Removal Reasons")
    lines.append("-" * 60)
    for reason, count in removal_reason_counts.most_common():
        lines.append(f"{reason}: {count}")

    lines.append("")
    lines.append("Category Breakdown - Original")
    lines.append("-" * 60)
    for category, count in original_category_counts.most_common():
        lines.append(f"{category}: {count}")

    lines.append("")
    lines.append("Category Breakdown - Kept")
    lines.append("-" * 60)
    for category, count in kept_category_counts.most_common():
        lines.append(f"{category}: {count}")

    lines.append("")
    lines.append("Category Breakdown - Removed")
    lines.append("-" * 60)
    for category, count in removed_category_counts.most_common():
        lines.append(f"{category}: {count}")

    lines.append("")
    lines.append("Removed Record Details")
    lines.append("-" * 60)

    if removed_records:
        for item in removed_records:
            lines.append(
                f"Index {item['source_record_index']} | "
                f"Quality: {item['quality_label']} | "
                f"Category: {item['category']} | "
                f"Reason: {item['removal_reason']}"
            )
    else:
        lines.append("No records removed.")

    lines.append("")
    lines.append("Decision")
    lines.append("-" * 60)

    if kept_count == 0:
        lines.append("WARNING: No records were kept. Quality-label schema may still need review.")
    else:
        lines.append("Cleaned precision dataset created.")
        lines.append("Review this report before building Script 126.")

    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")


def main():
    records = load_json(INPUT_FILE)

    kept_records = []
    removed_records = []

    quality_counts = Counter()
    kept_quality_counts = Counter()
    removed_quality_counts = Counter()

    original_category_counts = Counter()
    kept_category_counts = Counter()
    removed_category_counts = Counter()

    removal_reason_counts = Counter()

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            quality_label = "MALFORMED_RECORD"
            category = "UNKNOWN_CATEGORY"
            reason = "Malformed non-dictionary record"

            quality_counts[quality_label] += 1
            removed_quality_counts[quality_label] += 1
            original_category_counts[category] += 1
            removed_category_counts[category] += 1
            removal_reason_counts[reason] += 1

            removed_records.append(
                {
                    "source_record_index": index,
                    "quality_label": quality_label,
                    "category": category,
                    "removal_reason": reason,
                }
            )
            continue

        quality_label = recursive_find_quality_label(record) or "UNKNOWN_QUALITY"
        category = infer_category(record)

        quality_counts[quality_label] += 1
        original_category_counts[category] += 1

        if quality_label in KEEP_LABELS:
            cleaned_record = add_cleaning_metadata(
                record=record,
                index=index,
                quality_label=quality_label,
                category=category,
            )
            kept_records.append(cleaned_record)
            kept_quality_counts[quality_label] += 1
            kept_category_counts[category] += 1
        else:
            reason = get_removal_reason(record, quality_label)

            removed_records.append(
                {
                    "source_record_index": index,
                    "quality_label": quality_label,
                    "category": category,
                    "removal_reason": reason,
                }
            )

            removed_quality_counts[quality_label] += 1
            removed_category_counts[category] += 1
            removal_reason_counts[reason] += 1

    save_json(OUTPUT_FILE, kept_records)

    write_report(
        records=records,
        kept_records=kept_records,
        removed_records=removed_records,
        quality_counts=quality_counts,
        kept_quality_counts=kept_quality_counts,
        removed_quality_counts=removed_quality_counts,
        original_category_counts=original_category_counts,
        kept_category_counts=kept_category_counts,
        removed_category_counts=removed_category_counts,
        removal_reason_counts=removal_reason_counts,
    )

    print("Script 125E Evidence Precision Cleaner completed.")
    print(f"Original count: {len(records)}")
    print(f"Kept count: {len(kept_records)}")
    print(f"Removed count: {len(removed_records)}")
    print(f"Clean dataset written to: {OUTPUT_FILE}")
    print(f"Cleaning report written to: {REPORT_FILE}")

    if len(kept_records) == 0:
        print("WARNING: Kept count is 0. Review report for UNKNOWN_QUALITY labels.")


if __name__ == "__main__":
    main()
