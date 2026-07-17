import json
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

INPUT_FILES = [
    TRAINING_DIR / "confirmed_training_examples.json",
    TRAINING_DIR / "review_decisions.json",
    TRAINING_DIR / "review_queue.json",
]

OUTPUT_JSON = TRAINING_DIR / "clean_training_examples.json"
OUTPUT_TXT = TRAINING_DIR / "clean_training_examples.txt"

METADATA_FIELD_HINTS = {
    "review_key",
    "source_file",
    "recommended_extractor_focus",
    "training_label",
    "validation_reasons",
    "original_record",
    "classification",
    "classification_reason",
    "classification_metadata",
    "debug",
    "debug_info",
    "debug_fields",
    "internal",
    "internal_tracking",
    "tracking",
    "record_id",
    "run_id",
    "created_at",
    "generated_at",
    "script",
    "script_name",
    "pipeline_stage",
    "confidence",
    "score",
    "metadata",
    "raw_record",
    "raw_gap",
    "raw_input",
    "raw_output",
}

CLINICAL_FIELD_PRIORITY = [
    "patient",
    "patient_name",
    "encounter",
    "encounter_id",
    "date_of_service",
    "category",
    "gap_category",
    "gap_term",
    "term",
    "source_support",
    "clinical_evidence",
    "evidence",
    "clinical_context",
    "context",
    "review_decision",
    "decision",
    "adjudication",
    "status",
]

TEXT_VALUE_MIN_LENGTH = 3


def load_json(path):
    if not path.exists():
        return None

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def flatten_records(data):
    records = []

    if data is None:
        return records

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                records.append(item)
        return records

    if isinstance(data, dict):
        candidate_keys = [
            "records",
            "examples",
            "training_examples",
            "confirmed_training_examples",
            "review_decisions",
            "review_queue",
            "items",
            "data",
        ]

        for key in candidate_keys:
            value = data.get(key)
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        records.append(item)

        if records:
            return records

        records.append(data)

    return records


def is_metadata_key(key):
    normalized = str(key).strip().lower()

    if normalized in METADATA_FIELD_HINTS:
        return True

    metadata_fragments = [
        "debug",
        "metadata",
        "tracking",
        "review_key",
        "source_file",
        "training_label",
        "validation_reason",
        "original_record",
        "recommended_extractor_focus",
        "classifier",
        "classification",
        "raw_",
        "_id",
        "uuid",
        "hash",
    ]

    return any(fragment in normalized for fragment in metadata_fragments)


def safe_text(value):
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, (int, float, bool)):
        return str(value).strip()

    if isinstance(value, list):
        parts = []
        for item in value:
            text = safe_text(item)
            if text:
                parts.append(text)
        return "; ".join(parts)

    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            if is_metadata_key(key):
                continue
            text = safe_text(item)
            if text:
                parts.append(f"{key}: {text}")
        return "; ".join(parts)

    return str(value).strip()


def first_available(record, keys):
    for key in keys:
        if key in record:
            text = safe_text(record.get(key))
            if text:
                return text
    return ""


def collect_clinical_text(record):
    text_parts = []

    evidence_keys = [
        "source_support",
        "clinical_evidence",
        "evidence",
        "supporting_evidence",
        "source_evidence",
        "matched_text",
        "quote",
        "phrase",
        "clinical_context",
        "context",
        "note_context",
        "review_decision",
        "decision",
        "adjudication",
    ]

    for key in evidence_keys:
        if key in record and not is_metadata_key(key):
            text = safe_text(record.get(key))
            if text:
                text_parts.append(text)

    for key, value in record.items():
        if is_metadata_key(key):
            continue

        normalized = key.lower()

        if normalized in CLINICAL_FIELD_PRIORITY:
            continue

        if isinstance(value, str):
            text = value.strip()
            if len(text) >= TEXT_VALUE_MIN_LENGTH:
                text_parts.append(text)

        elif isinstance(value, list):
            text = safe_text(value)
            if text:
                text_parts.append(text)

        elif isinstance(value, dict):
            text = safe_text(value)
            if text:
                text_parts.append(text)

    cleaned = []
    seen = set()

    for part in text_parts:
        normalized = " ".join(part.split())
        if normalized and normalized.lower() not in seen:
            cleaned.append(normalized)
            seen.add(normalized.lower())

    return cleaned


def sanitize_record(record, source_name):
    removed_fields = []
    modified = False

    for key in record.keys():
        if is_metadata_key(key):
            removed_fields.append(key)
            modified = True

    patient = first_available(record, ["patient", "patient_name", "name"])
    encounter = first_available(record, ["encounter", "encounter_id", "visit", "date_of_service"])
    category = first_available(record, ["category"])
    gap_category = first_available(record, ["gap_category", "gap_type"])
    gap_term = first_available(record, ["gap_term", "term", "missing_term", "evidence_term"])

    source_support = first_available(
        record,
        [
            "source_support",
            "supporting_evidence",
            "source_evidence",
            "matched_text",
            "quote",
            "phrase",
        ],
    )

    clinical_evidence = first_available(
        record,
        [
            "clinical_evidence",
            "evidence",
            "evidence_text",
            "clinical_phrase",
            "documentation_evidence",
        ],
    )

    clinical_context = first_available(
        record,
        [
            "clinical_context",
            "context",
            "note_context",
            "surrounding_context",
            "documentation_context",
        ],
    )

    review_decision = first_available(
        record,
        [
            "review_decision",
            "decision",
            "adjudication",
            "status",
        ],
    )

    clinical_text_parts = collect_clinical_text(record)

    if not clinical_evidence and clinical_text_parts:
        clinical_evidence = clinical_text_parts[0]
        modified = True

    if not clinical_context and len(clinical_text_parts) > 1:
        clinical_context = " | ".join(clinical_text_parts[1:4])
        modified = True

    clean_record = {
        "patient": patient,
        "encounter": encounter,
        "category": category,
        "gap_category": gap_category,
        "gap_term": gap_term,
        "source_support": source_support,
        "clinical_evidence": clinical_evidence,
        "clinical_context": clinical_context,
        "review_decision": review_decision,
        "input_source": source_name,
    }

    clean_record = {
        key: value
        for key, value in clean_record.items()
        if value not in ("", None, [], {})
    }

    retained = bool(
        clean_record.get("clinical_evidence")
        or clean_record.get("source_support")
        or clean_record.get("clinical_context")
        or clean_record.get("gap_term")
    )

    return clean_record, removed_fields, modified, retained


def record_signature(record):
    signature_fields = [
        record.get("patient", ""),
        record.get("encounter", ""),
        record.get("category", ""),
        record.get("gap_category", ""),
        record.get("gap_term", ""),
        record.get("source_support", ""),
        record.get("clinical_evidence", ""),
        record.get("clinical_context", ""),
        record.get("review_decision", ""),
    ]

    return "||".join(str(item).strip().lower() for item in signature_fields)


def main():
    TRAINING_DIR.mkdir(parents=True, exist_ok=True)

    all_clean_records = []
    seen_signatures = set()

    stats = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_files": [],
        "records_seen": 0,
        "records_retained": 0,
        "records_deduplicated": 0,
        "records_modified": 0,
        "records_dropped": 0,
        "fields_removed_total": 0,
    }

    removed_field_counts = Counter()
    category_counts = Counter()
    source_counts = Counter()
    dropped_by_source = Counter()

    for input_path in INPUT_FILES:
        data = load_json(input_path)
        records = flatten_records(data)
        source_name = input_path.name

        stats["input_files"].append(
            {
                "path": str(input_path),
                "exists": input_path.exists(),
                "records_found": len(records),
            }
        )

        for record in records:
            stats["records_seen"] += 1

            clean_record, removed_fields, modified, retained = sanitize_record(
                record,
                source_name,
            )

            removed_field_counts.update(removed_fields)
            stats["fields_removed_total"] += len(removed_fields)

            if modified or removed_fields:
                stats["records_modified"] += 1

            if not retained:
                stats["records_dropped"] += 1
                dropped_by_source[source_name] += 1
                continue

            signature = record_signature(clean_record)

            if signature in seen_signatures:
                stats["records_deduplicated"] += 1
                continue

            seen_signatures.add(signature)
            all_clean_records.append(clean_record)

            category_label = (
                clean_record.get("gap_category")
                or clean_record.get("category")
                or "UNCATEGORIZED"
            )

            category_counts[category_label] += 1
            source_counts[source_name] += 1

    stats["records_retained"] = len(all_clean_records)
    stats["removed_fields"] = dict(removed_field_counts)
    stats["categories_retained"] = dict(category_counts)
    stats["records_retained_by_source"] = dict(source_counts)
    stats["records_dropped_by_source"] = dict(dropped_by_source)

    output_payload = {
        "summary": stats,
        "clean_training_examples": all_clean_records,
    }

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(output_payload, f, indent=2, ensure_ascii=False)

    lines = []
    lines.append("Training Dataset Sanitizer 125A")
    lines.append("=" * 100)
    lines.append(f"Generated: {stats['generated_at']}")
    lines.append("")
    lines.append("Inputs")
    lines.append("-" * 100)

    for item in stats["input_files"]:
        lines.append(f"{item['path']}")
        lines.append(f"  Exists:        {item['exists']}")
        lines.append(f"  Records found: {item['records_found']}")

    lines.append("")
    lines.append("Sanitization Summary")
    lines.append("-" * 100)
    lines.append(f"Records seen:          {stats['records_seen']}")
    lines.append(f"Records retained:      {stats['records_retained']}")
    lines.append(f"Records modified:      {stats['records_modified']}")
    lines.append(f"Records deduplicated:  {stats['records_deduplicated']}")
    lines.append(f"Records dropped:       {stats['records_dropped']}")
    lines.append(f"Fields removed total:  {stats['fields_removed_total']}")

    lines.append("")
    lines.append("Removed Fields")
    lines.append("-" * 100)

    if removed_field_counts:
        for field, count in removed_field_counts.most_common():
            lines.append(f"{field:<45} {count}")
    else:
        lines.append("No metadata fields removed.")

    lines.append("")
    lines.append("Categories Retained")
    lines.append("-" * 100)

    if category_counts:
        for category, count in category_counts.most_common():
            lines.append(f"{category:<45} {count}")
    else:
        lines.append("No categories retained.")

    lines.append("")
    lines.append("Records Retained By Source")
    lines.append("-" * 100)

    if source_counts:
        for source, count in source_counts.most_common():
            lines.append(f"{source:<45} {count}")
    else:
        lines.append("No retained records by source.")

    lines.append("")
    lines.append("Clean Training Examples Preview")
    lines.append("-" * 100)

    for index, record in enumerate(all_clean_records[:25], start=1):
        lines.append(f"Example {index}")
        lines.append(f"  Patient:           {record.get('patient', '')}")
        lines.append(f"  Encounter:         {record.get('encounter', '')}")
        lines.append(f"  Category:          {record.get('category', '')}")
        lines.append(f"  Gap Category:      {record.get('gap_category', '')}")
        lines.append(f"  Gap Term:          {record.get('gap_term', '')}")
        lines.append(f"  Source Support:    {record.get('source_support', '')}")
        lines.append(f"  Clinical Evidence: {record.get('clinical_evidence', '')}")
        lines.append(f"  Clinical Context:  {record.get('clinical_context', '')}")
        lines.append(f"  Review Decision:   {record.get('review_decision', '')}")
        lines.append("")

    lines.append("")
    lines.append("Outputs")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_TXT))

    with OUTPUT_TXT.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("")
    print("Training Dataset Sanitizer 125A")
    print("=" * 100)
    print(f"Records seen:         {stats['records_seen']}")
    print(f"Records retained:     {stats['records_retained']}")
    print(f"Records modified:     {stats['records_modified']}")
    print(f"Records deduplicated: {stats['records_deduplicated']}")
    print(f"Records dropped:      {stats['records_dropped']}")
    print(f"Fields removed:       {stats['fields_removed_total']}")
    print("")
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_TXT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_TXT}"')


if __name__ == "__main__":
    main()
