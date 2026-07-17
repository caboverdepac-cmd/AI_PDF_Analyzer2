import json
import re
from pathlib import Path
from datetime import datetime
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRAINING_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

INPUT_FILES = [
    TRAINING_DIR / "confirmed_training_examples.json",
    TRAINING_DIR / "reviewed_training_examples.json",
    TRAINING_DIR / "review_decisions.json",
    TRAINING_DIR / "review_queue.json",
]

OUTPUT_JSON = TRAINING_DIR / "rebuilt_training_examples.json"
OUTPUT_TXT = TRAINING_DIR / "rebuilt_training_examples.txt"

REJECT_VALUES = {
    "CONFIRMED_TRUE_FAILURE",
    "LIKELY_TRUE_FAILURE",
    "TRUE_EXTRACTION_FAILURE",
    "APPROVED",
    "REJECTED",
    "REVIEW_REQUIRED",
    "NEGATIVE_FINDING",
    "WARNING_INSTRUCTION",
    "NOISE",
    "PASS",
    "FAIL",
    "TRUE",
    "FALSE",
}

REJECT_PHRASES = [
    "do not train until manually confirmed",
    "likely true extraction failure",
    "confirmed true failure",
    "manual_review_decision",
    "review_timestamp",
    "review_record_number",
    "approved_for_training",
    "validation_status",
    "validation_reasons",
    "review_reason",
    "training_label",
    "recommended_extractor_focus",
    "source_file",
    "original_record",
    "classification",
    "metadata",
]

CLINICAL_HINTS = [
    "patient",
    "reports",
    "denies",
    "assessment",
    "plan",
    "continue",
    "start",
    "prescribed",
    "ordered",
    "reviewed",
    "follow",
    "return",
    "biopsy",
    "ct",
    "mri",
    "culture",
    "sinus",
    "rhinitis",
    "adenoid",
    "tonsil",
    "sleep apnea",
    "otitis",
    "flonase",
    "antibiotic",
    "infection",
    "chronic",
    "recurrent",
    "surgery",
    "surgical",
    "procedure",
    "nasal",
    "ear",
    "throat",
    "hearing",
    "allergy",
    "medication",
    "diagnosis",
]

EVIDENCE_KEY_HINTS = [
    "evidence",
    "support",
    "context",
    "quote",
    "phrase",
    "text",
    "source",
    "matched",
    "clinical",
    "documentation",
]

MIN_EVIDENCE_LENGTH = 12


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
        return [item for item in data if isinstance(item, dict)]

    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, list):
                records.extend([item for item in value if isinstance(item, dict)])
            elif isinstance(value, dict):
                nested = flatten_records(value)
                if nested:
                    records.extend(nested)

        if records:
            return records

        return [data]

    return records


def safe_text(value):
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, (int, float, bool)):
        return str(value).strip()

    if isinstance(value, list):
        return " | ".join(safe_text(item) for item in value if safe_text(item))

    if isinstance(value, dict):
        return " | ".join(
            f"{key}: {safe_text(item)}"
            for key, item in value.items()
            if safe_text(item)
        )

    return str(value).strip()


def normalize(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def is_bad_evidence(text):
    text = normalize(text)

    if not text:
        return True

    if len(text) < MIN_EVIDENCE_LENGTH:
        return True

    if text.upper() in REJECT_VALUES:
        return True

    if re.fullmatch(r"[A-Z_]+", text):
        return True

    lower = text.lower()

    if any(phrase in lower for phrase in REJECT_PHRASES):
        return True

    metadata_hits = len(
        re.findall(
            r"\b(patient|gap_category|gap_term|validation_status|review_reason|manual_review_decision|reviewer|review_timestamp|approved_for_training)\s*:",
            lower,
        )
    )

    if metadata_hits >= 2:
        return True

    return False


def looks_clinical(text):
    if is_bad_evidence(text):
        return False

    lower = text.lower()
    return any(hint in lower for hint in CLINICAL_HINTS)


def first_available(record, keys):
    for key in keys:
        if key in record:
            text = safe_text(record.get(key))
            if text:
                return text
    return ""


def source_implies_approved(source_name):
    approved_sources = [
        "confirmed_training_examples.json",
        "reviewed_training_examples.json",
    ]

    return source_name in approved_sources


def record_implies_approved(record, source_name):
    if source_implies_approved(source_name):
        return True

    text_blob = json.dumps(record, ensure_ascii=False).upper()

    approval_markers = [
        "APPROVED",
        "APPROVED_FOR_TRAINING",
        "CONFIRMED_TRUE_FAILURE",
        "MANUAL_REVIEW_DECISION",
    ]

    rejection_markers = [
        "REJECTED",
        "APPROVED_FOR_TRAINING\": FALSE",
        "APPROVED_FOR_TRAINING: FALSE",
    ]

    if any(marker in rejection_markers for marker in text_blob):
        return False

    return any(marker in text_blob for marker in approval_markers)


def extract_identity(record):
    original = record.get("original_record") if isinstance(record.get("original_record"), dict) else {}

    merged = {}
    merged.update(original)
    merged.update(record)

    return {
        "patient": first_available(merged, ["patient", "patient_name", "name"]),
        "encounter": first_available(merged, ["encounter", "encounter_id", "visit", "date_of_service"]),
        "category": first_available(merged, ["category"]),
        "gap_category": first_available(merged, ["gap_category", "gap_type"]),
        "gap_term": first_available(merged, ["gap_term", "term", "missing_term", "evidence_term"]),
        "review_decision": first_available(
            merged,
            ["review_decision", "decision", "manual_review_decision", "adjudication", "training_label"],
        ),
    }


def collect_candidate_texts(record):
    candidates = []

    def walk(value, path):
        if isinstance(value, dict):
            for key, item in value.items():
                walk(item, f"{path}.{key}" if path else str(key))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, f"{path}[{index}]")
        else:
            text = safe_text(value)
            path_lower = path.lower()

            if text and any(hint in path_lower for hint in EVIDENCE_KEY_HINTS):
                candidates.append((path, text))

    walk(record, "")

    return candidates


def choose_evidence(candidates):
    accepted = []
    rejected = []

    for key, text in candidates:
        clean = normalize(text)

        if looks_clinical(clean):
            accepted.append((key, clean))
        else:
            rejected.append((key, clean))

    unique = []
    seen = set()

    for key, text in accepted:
        sig = text.lower()
        if sig not in seen:
            unique.append((key, text))
            seen.add(sig)

    unique.sort(key=lambda item: len(item[1]), reverse=True)

    if not unique:
        return "", "", rejected

    best_key, best_text = unique[0]

    context = []
    for key, text in unique[1:4]:
        if text != best_text:
            context.append(text)

    return best_text, " | ".join(context), rejected


def make_signature(record):
    parts = [
        record.get("patient", ""),
        record.get("encounter", ""),
        record.get("gap_category", ""),
        record.get("gap_term", ""),
        record.get("clinical_evidence", ""),
    ]

    return "||".join(normalize(part).lower() for part in parts)


def main():
    rebuilt = []
    rejected = []
    seen = set()

    records_seen = 0
    records_approved = 0
    records_rebuilt = 0
    records_rejected = 0
    records_deduplicated = 0

    category_counts = Counter()
    source_counts = Counter()
    rejection_reasons = Counter()

    input_summaries = []

    for input_path in INPUT_FILES:
        source_name = input_path.name
        data = load_json(input_path)
        records = flatten_records(data)

        input_summaries.append(
            {
                "path": str(input_path),
                "exists": input_path.exists(),
                "records_found": len(records),
            }
        )

        for record in records:
            records_seen += 1

            if not record_implies_approved(record, source_name):
                records_rejected += 1
                rejection_reasons["not_approved_for_training"] += 1
                rejected.append(
                    {
                        "source": source_name,
                        "reason": "not_approved_for_training",
                    }
                )
                continue

            records_approved += 1

            identity = extract_identity(record)
            candidates = collect_candidate_texts(record)
            evidence, context, rejected_candidates = choose_evidence(candidates)

            if not evidence:
                records_rejected += 1
                rejection_reasons["approved_but_no_valid_clinical_evidence"] += 1
                rejected.append(
                    {
                        "source": source_name,
                        "reason": "approved_but_no_valid_clinical_evidence",
                        "patient": identity.get("patient", ""),
                        "gap_category": identity.get("gap_category", ""),
                        "gap_term": identity.get("gap_term", ""),
                        "candidate_count": len(candidates),
                        "rejected_candidate_preview": rejected_candidates[:5],
                    }
                )
                continue

            rebuilt_record = {
                "patient": identity.get("patient", ""),
                "encounter": identity.get("encounter", ""),
                "category": identity.get("category", ""),
                "gap_category": identity.get("gap_category", ""),
                "gap_term": identity.get("gap_term", ""),
                "clinical_evidence": evidence,
                "clinical_context": context,
                "review_decision": identity.get("review_decision", ""),
                "input_source": source_name,
            }

            rebuilt_record = {
                key: value
                for key, value in rebuilt_record.items()
                if value not in ("", None, [], {})
            }

            sig = make_signature(rebuilt_record)

            if sig in seen:
                records_deduplicated += 1
                continue

            seen.add(sig)
            rebuilt.append(rebuilt_record)
            records_rebuilt += 1

            category = rebuilt_record.get("gap_category") or rebuilt_record.get("category") or "UNCATEGORIZED"
            category_counts[category] += 1
            source_counts[source_name] += 1

    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "records_seen": records_seen,
        "records_approved": records_approved,
        "records_rebuilt": records_rebuilt,
        "records_rejected": records_rejected,
        "records_deduplicated": records_deduplicated,
        "categories_recovered": dict(category_counts),
        "records_rebuilt_by_source": dict(source_counts),
        "rejection_reasons": dict(rejection_reasons),
        "input_files": input_summaries,
    }

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "summary": summary,
                "rebuilt_training_examples": rebuilt,
                "rejected_records": rejected,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )

    lines = []
    lines.append("Clinical Evidence Rebuilder 125B")
    lines.append("=" * 100)
    lines.append(f"Generated: {summary['generated_at']}")
    lines.append("")
    lines.append("Inputs")
    lines.append("-" * 100)

    for item in input_summaries:
        lines.append(item["path"])
        lines.append(f"  Exists:        {item['exists']}")
        lines.append(f"  Records found: {item['records_found']}")

    lines.append("")
    lines.append("Rebuild Summary")
    lines.append("-" * 100)
    lines.append(f"Records seen:          {records_seen}")
    lines.append(f"Records approved:      {records_approved}")
    lines.append(f"Records rebuilt:       {records_rebuilt}")
    lines.append(f"Records rejected:      {records_rejected}")
    lines.append(f"Records deduplicated:  {records_deduplicated}")

    lines.append("")
    lines.append("Categories Recovered")
    lines.append("-" * 100)

    if category_counts:
        for category, count in category_counts.most_common():
            lines.append(f"{category:<45} {count}")
    else:
        lines.append("No categories recovered.")

    lines.append("")
    lines.append("Rejection Reasons")
    lines.append("-" * 100)

    if rejection_reasons:
        for reason, count in rejection_reasons.most_common():
            lines.append(f"{reason:<45} {count}")
    else:
        lines.append("No rejected records.")

    lines.append("")
    lines.append("Rebuilt Clinical Evidence Preview")
    lines.append("-" * 100)

    if rebuilt:
        for index, record in enumerate(rebuilt[:40], start=1):
            lines.append(f"Example {index}")
            lines.append(f"  Patient:           {record.get('patient', '')}")
            lines.append(f"  Encounter:         {record.get('encounter', '')}")
            lines.append(f"  Category:          {record.get('category', '')}")
            lines.append(f"  Gap Category:      {record.get('gap_category', '')}")
            lines.append(f"  Gap Term:          {record.get('gap_term', '')}")
            lines.append(f"  Clinical Evidence: {record.get('clinical_evidence', '')}")
            lines.append(f"  Clinical Context:  {record.get('clinical_context', '')}")
            lines.append(f"  Review Decision:   {record.get('review_decision', '')}")
            lines.append("")
    else:
        lines.append("No rebuilt clinical evidence examples found.")

    lines.append("")
    lines.append("Outputs")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_TXT))

    with OUTPUT_TXT.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("")
    print("Clinical Evidence Rebuilder 125B")
    print("=" * 100)
    print(f"Records seen:         {records_seen}")
    print(f"Records approved:     {records_approved}")
    print(f"Records rebuilt:      {records_rebuilt}")
    print(f"Records rejected:     {records_rejected}")
    print(f"Records deduplicated: {records_deduplicated}")
    print("")
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_TXT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_TXT}"')


if __name__ == "__main__":
    main()
