import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

SEARCH_DIRS = [
    PROJECT_ROOT / "analytics",
    PROJECT_ROOT / "output",
]

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "extraction_failure_patterns"
OUTPUT_JSON = OUTPUT_DIR / "extraction_failure_pattern_report.json"
OUTPUT_TXT = OUTPUT_DIR / "extraction_failure_pattern_report.txt"


PATTERN_RULES = {
    "DIAGNOSIS_EVIDENCE_MISSED": [
        r"\bdiagnosis\b",
        r"\bdiagnoses\b",
        r"\bassessment\b",
        r"\bimpression\b",
        r"\bchronic\b",
        r"\bcondition\b",
    ],
    "MEDICATION_CONTEXT_MISSED": [
        r"\bmedication\b",
        r"\bmedications\b",
        r"\brx\b",
        r"\bprescribed\b",
        r"\brefill\b",
        r"\bstart(ed)?\b",
        r"\bstop(ped)?\b",
        r"\bcontinue(d)?\b",
        r"\bdose\b",
    ],
    "FOLLOWUP_EVIDENCE_MISSED": [
        r"\bfollow[- ]?up\b",
        r"\breturn\b",
        r"\brtc\b",
        r"\brecheck\b",
        r"\bnext visit\b",
        r"\bweeks?\b",
        r"\bmonths?\b",
    ],
    "TEST_ORDERING_MISSED": [
        r"\border(ed|ing)?\b",
        r"\bct\b",
        r"\bmri\b",
        r"\bultrasound\b",
        r"\bx[- ]?ray\b",
        r"\blab\b",
        r"\bculture\b",
        r"\baudiogram\b",
        r"\bscan\b",
    ],
    "RISK_DISCUSSION_MISSED": [
        r"\brisk\b",
        r"\brisks\b",
        r"\bbenefit\b",
        r"\bbenefits\b",
        r"\balternative\b",
        r"\balternatives\b",
        r"\bcomplication\b",
        r"\bcomplications\b",
        r"\bconsent\b",
    ],
    "PROCEDURE_CONTEXT_MISSED": [
        r"\bprocedure\b",
        r"\bscope\b",
        r"\bendoscopy\b",
        r"\blaryngoscopy\b",
        r"\bdebridement\b",
        r"\binjection\b",
        r"\bbiopsy\b",
        r"\bcautery\b",
    ],
    "NEGATION_OR_NORMAL_FINDING_CONTEXT": [
        r"\bno\b",
        r"\bnot\b",
        r"\bdenies\b",
        r"\bnegative\b",
        r"\bwithout\b",
        r"\bnormal\b",
        r"\bunremarkable\b",
        r"\bclear\b",
    ],
    "WEAK_OR_AMBIGUOUS_SOURCE_TEXT": [
        r"\bpossible\b",
        r"\bpossibly\b",
        r"\bmaybe\b",
        r"\bconsider\b",
        r"\bquestionable\b",
        r"\bunclear\b",
        r"\bsuspect\b",
    ],
}


TRUE_STATUS_TERMS = [
    "TRUE_EXTRACTION_FAILURE",
    "CONFIRMED_TRUE_FAILURE",
    "LIKELY_TRUE_FAILURE",
    "TRAINING_READY",
]


NOISE_STATUS_TERMS = [
    "LIKELY_NOISE",
    "NOISE",
    "NEGATIVE_FINDING",
    "WARNING_INSTRUCTION",
]


REVIEW_STATUS_TERMS = [
    "REVIEW_REQUIRED",
    "REVIEW",
    "UNCERTAIN",
]


def read_json(path):
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def flatten_records(obj):
    records = []

    if isinstance(obj, list):
        for item in obj:
            records.extend(flatten_records(item))

    elif isinstance(obj, dict):
        if looks_like_record(obj):
            records.append(obj)

        for value in obj.values():
            if isinstance(value, (list, dict)):
                records.extend(flatten_records(value))

    return records


def looks_like_record(obj):
    keys = {str(k).lower() for k in obj.keys()}

    signal_keys = {
        "patient",
        "patient_name",
        "encounter_id",
        "category",
        "gap_category",
        "classification",
        "status",
        "capture_status",
        "source_text",
        "evidence",
        "missed_evidence",
        "training_label",
        "validation_status",
        "failure_type",
    }

    return bool(keys.intersection(signal_keys))


def stringify_record(record):
    parts = []

    for key, value in record.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            parts.append(f"{key}: {value}")
        elif isinstance(value, list):
            parts.append(f"{key}: " + " | ".join(str(x) for x in value[:10]))
        elif isinstance(value, dict):
            parts.append(f"{key}: " + json.dumps(value, ensure_ascii=False)[:1000])

    return "\n".join(parts)


def get_first(record, names, default=""):
    lower_map = {str(k).lower(): v for k, v in record.items()}

    for name in names:
        value = lower_map.get(name.lower())
        if value not in (None, ""):
            return str(value)

    return default


def determine_dataset_bucket(record):
    text = stringify_record(record).upper()

    if any(term in text for term in TRUE_STATUS_TERMS):
        return "TRUE_OR_LIKELY_TRUE_FAILURE"

    if any(term in text for term in REVIEW_STATUS_TERMS):
        return "REVIEW_REQUIRED"

    if any(term in text for term in NOISE_STATUS_TERMS):
        return "LIKELY_NOISE"

    return "UNCLASSIFIED"


def classify_patterns(record):
    text = stringify_record(record).lower()
    matches = []

    for pattern_name, rules in PATTERN_RULES.items():
        for rule in rules:
            if re.search(rule, text, flags=re.IGNORECASE):
                matches.append(pattern_name)
                break

    if not matches:
        matches.append("UNMAPPED_PATTERN")

    return matches


def find_candidate_json_files():
    candidates = []

    for base_dir in SEARCH_DIRS:
        if not base_dir.exists():
            continue

        for path in base_dir.rglob("*.json"):
            name = path.name.lower()
            full = str(path).lower()

            if any(token in name or token in full for token in [
                "training",
                "extraction",
                "gap",
                "context_validated",
                "script_123",
                "failure",
            ]):
                candidates.append(path)

    return sorted(set(candidates))


def score_file_relevance(path, records):
    score = 0
    text = str(path).lower()

    preferred_terms = [
        "script_123",
        "training",
        "context_validated",
        "extraction",
        "failure",
        "gap",
    ]

    for term in preferred_terms:
        if term in text:
            score += 5

    score += min(len(records), 100)

    return score


def load_best_dataset():
    candidates = find_candidate_json_files()
    evaluated = []

    for path in candidates:
        obj = read_json(path)
        if obj is None:
            continue

        records = flatten_records(obj)

        if not records:
            continue

        score = score_file_relevance(path, records)
        evaluated.append({
            "path": path,
            "records": records,
            "score": score,
        })

    evaluated.sort(key=lambda x: x["score"], reverse=True)

    return evaluated


def build_report(records, source_file):
    pattern_counts = Counter()
    bucket_counts = Counter()
    category_counts = Counter()
    patient_counts = Counter()
    pattern_by_bucket = defaultdict(Counter)
    pattern_by_category = defaultdict(Counter)

    analyzed_records = []

    for idx, record in enumerate(records, start=1):
        bucket = determine_dataset_bucket(record)
        patterns = classify_patterns(record)

        category = get_first(record, [
            "category",
            "gap_category",
            "evidence_category",
            "failure_category",
            "training_category",
        ], "UNKNOWN")

        patient = get_first(record, [
            "patient",
            "patient_name",
            "patient_last_name",
            "name",
        ], "UNKNOWN")

        encounter_id = get_first(record, [
            "encounter_id",
            "encounter",
            "id",
        ], f"record_{idx}")

        bucket_counts[bucket] += 1
        category_counts[category] += 1
        patient_counts[patient] += 1

        for pattern in patterns:
            pattern_counts[pattern] += 1
            pattern_by_bucket[bucket][pattern] += 1
            pattern_by_category[category][pattern] += 1

        analyzed_records.append({
            "record_number": idx,
            "patient": patient,
            "encounter_id": encounter_id,
            "category": category,
            "dataset_bucket": bucket,
            "patterns": patterns,
            "source_record": record,
        })

    report = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "project_root": str(PROJECT_ROOT),
        "source_file": str(source_file),
        "total_records": len(records),
        "bucket_counts": dict(bucket_counts),
        "pattern_counts": dict(pattern_counts),
        "category_counts": dict(category_counts),
        "patient_counts": dict(patient_counts),
        "pattern_by_bucket": {
            bucket: dict(counter)
            for bucket, counter in pattern_by_bucket.items()
        },
        "pattern_by_category": {
            category: dict(counter)
            for category, counter in pattern_by_category.items()
        },
        "analyzed_records": analyzed_records,
    }

    return report


def write_text_report(report, evaluated_files):
    lines = []

    lines.append("Extraction Failure Pattern Analyzer")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated:     {report['generated']}")
    lines.append(f"Project Root:  {report['project_root']}")
    lines.append(f"Source File:   {report['source_file']}")
    lines.append(f"Total Records: {report['total_records']}")
    lines.append("")

    lines.append("Candidate Script 123 / Extraction Dataset Files Found")
    lines.append("-" * 100)
    for item in evaluated_files[:10]:
        lines.append(f"{item['score']:>5}  {len(item['records']):>5} records  {item['path']}")
    lines.append("")

    lines.append("Dataset Bucket Counts")
    lines.append("-" * 100)
    for bucket, count in sorted(report["bucket_counts"].items(), key=lambda x: x[1], reverse=True):
        lines.append(f"{bucket:<35} {count}")
    lines.append("")

    lines.append("Failure Pattern Counts")
    lines.append("-" * 100)
    for pattern, count in sorted(report["pattern_counts"].items(), key=lambda x: x[1], reverse=True):
        lines.append(f"{pattern:<40} {count}")
    lines.append("")

    lines.append("Original Category Counts")
    lines.append("-" * 100)
    for category, count in sorted(report["category_counts"].items(), key=lambda x: x[1], reverse=True):
        lines.append(f"{category:<40} {count}")
    lines.append("")

    lines.append("Patterns By Dataset Bucket")
    lines.append("-" * 100)
    for bucket, patterns in report["pattern_by_bucket"].items():
        lines.append("")
        lines.append(bucket)
        for pattern, count in sorted(patterns.items(), key=lambda x: x[1], reverse=True):
            lines.append(f"  {pattern:<38} {count}")
    lines.append("")

    lines.append("Patterns By Original Category")
    lines.append("-" * 100)
    for category, patterns in report["pattern_by_category"].items():
        lines.append("")
        lines.append(category)
        for pattern, count in sorted(patterns.items(), key=lambda x: x[1], reverse=True):
            lines.append(f"  {pattern:<38} {count}")
    lines.append("")

    lines.append("Highest-Value Next Step Recommendation")
    lines.append("-" * 100)

    top_patterns = sorted(report["pattern_counts"].items(), key=lambda x: x[1], reverse=True)
    true_count = report["bucket_counts"].get("TRUE_OR_LIKELY_TRUE_FAILURE", 0)
    review_count = report["bucket_counts"].get("REVIEW_REQUIRED", 0)

    if not top_patterns:
        lines.append("No classifiable patterns found. Review Script 123 output structure before continuing.")
    else:
        top_pattern, top_count = top_patterns[0]
        lines.append(f"Top recurring pattern: {top_pattern} ({top_count} records)")
        lines.append("")

        if true_count >= 25:
            lines.append("Recommendation: Proceed to Script 125 evidence prompt optimization.")
            lines.append("Reason: The dataset has enough true/likely true failures to support targeted optimization.")
        elif review_count >= 10:
            lines.append("Recommendation: Manually adjudicate review-required examples before Script 125.")
            lines.append("Reason: The training set may be too small or mixed without resolving review cases.")
        else:
            lines.append("Recommendation: Proceed cautiously to Script 125 using confirmed and likely true failures only.")
            lines.append("Reason: The dataset is usable, but the prompt changes should be benchmarked immediately afterward.")

    lines.append("")
    lines.append("Record-Level Pattern Assignments")
    lines.append("-" * 100)

    for record in report["analyzed_records"]:
        lines.append("")
        lines.append(f"Record:      {record['record_number']}")
        lines.append(f"Patient:     {record['patient']}")
        lines.append(f"Encounter:   {record['encounter_id']}")
        lines.append(f"Category:    {record['category']}")
        lines.append(f"Bucket:      {record['dataset_bucket']}")
        lines.append(f"Patterns:    {', '.join(record['patterns'])}")

    OUTPUT_TXT.write_text("\n".join(lines), encoding="utf-8")


def main():
    print("")
    print("Extraction Failure Pattern Analyzer")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print("")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    evaluated_files = load_best_dataset()

    if not evaluated_files:
        print("No candidate Script 123 / extraction dataset JSON files were found.")
        print("")
        print("Expected locations searched:")
        for d in SEARCH_DIRS:
            print(f"  {d}")
        return

    selected = evaluated_files[0]
    source_file = selected["path"]
    records = selected["records"]

    report = build_report(records, source_file)

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    write_text_report(report, evaluated_files)

    print(f"Selected source file:")
    print(f"  {source_file}")
    print("")
    print(f"Total records analyzed: {report['total_records']}")
    print("")
    print("Top Pattern Counts")
    print("-" * 100)

    for pattern, count in sorted(report["pattern_counts"].items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f"{pattern:<40} {count}")

    print("")
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_TXT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_TXT}"')
    print("")


if __name__ == "__main__":
    main()