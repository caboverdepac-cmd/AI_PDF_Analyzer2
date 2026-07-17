import json
import re
from pathlib import Path
from statistics import mean
from collections import Counter, defaultdict


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.json"

OUTPUT_JSON = PROJECT_ROOT / "analytics" / "training_dataset" / "precision_scored_training_examples.json"
OUTPUT_REPORT = PROJECT_ROOT / "analytics" / "training_dataset" / "125D_evidence_precision_report.txt"


DEMOGRAPHIC_PATTERNS = [
    r"\bDOB\b",
    r"\bDOS\b",
    r"\bMRN\b",
    r"\bPatient Name\b",
    r"\bAccount\b",
    r"\bProvider\b",
    r"\bFacility\b",
    r"\b4SF\d+",
    r"\b\d{2}/\d{2}/\d{4}\b.*\bDOS\b",
]

EMR_DUMP_PATTERNS = [
    r"\bCurrent Medications\b",
    r"\bPast Medical History\b",
    r"\bPast Surgical History\b",
    r"\bFamily History\b",
    r"\bSocial History\b",
    r"\bReview of Systems\b",
    r"\bPhysical Exam\b",
    r"\bAssessment\b.*\bPlan\b",
    r"\bElectronically signed\b",
    r"\bPage \d+ of \d+\b",
]

TARGET_HINTS = {
    "TEST_ORDERING": [
        "ordered", "order", "cbc", "ct", "mri", "ultrasound", "culture",
        "panel", "lab", "testing", "scan", "biopsy"
    ],
    "MEDICATION_MANAGEMENT": [
        "continue", "start", "stop", "prescribed", "refilled", "dose",
        "irrigation", "antibiotic", "steroid", "medication"
    ],
    "FOLLOWUP_DECISION": [
        "follow", "return", "weeks", "months", "sooner", "recheck"
    ],
    "DIAGNOSIS": [
        "diagnosis", "consistent with", "history of", "chronic", "acute",
        "sinusitis", "rhinitis", "otitis", "mass", "lesion", "adenoid"
    ],
    "PROCEDURE_PLANNING": [
        "procedure", "surgery", "planned", "schedule", "biopsy",
        "excision", "septoplasty", "endoscopy"
    ],
    "CHRONIC_ILLNESS": [
        "chronic", "stable", "worsening", "persistent", "recurrent",
        "managed", "ongoing"
    ],
    "RISK_DISCUSSION": [
        "risk", "benefit", "discussed", "warning", "complication",
        "consent", "side effect"
    ],
}


def find_record_list(data):
    if isinstance(data, list):
        return data, "root"

    if not isinstance(data, dict):
        return None, "root is not a list or dict"

    preferred_keys = [
        "rebuilt_training_examples",
        "training_examples",
        "rebuilt_examples",
        "examples",
        "records",
        "approved_records",
        "rebuilt_records",
        "approved",
        "rebuilt",
        "items",
        "data",
    ]

    for key in preferred_keys:
        value = data.get(key)
        if isinstance(value, list):
            return value, key

    for top_key, top_value in data.items():
        if top_key == "summary":
            continue

        if isinstance(top_value, list):
            return top_value, top_key

        if isinstance(top_value, dict):
            for nested_key in preferred_keys:
                nested_value = top_value.get(nested_key)
                if isinstance(nested_value, list):
                    return nested_value, f"{top_key}.{nested_key}"

            for nested_key, nested_value in top_value.items():
                if isinstance(nested_value, list):
                    return nested_value, f"{top_key}.{nested_key}"

    return None, f"available top-level keys: {list(data.keys())}"


def load_records(path):
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    records, location = find_record_list(data)

    if records is None:
        raise ValueError(
            "Could not find a list of training examples in the input JSON. "
            f"Detected structure: {location}"
        )

    clean_records = [record for record in records if isinstance(record, dict)]

    if not clean_records:
        raise ValueError(
            f"Found a list at '{location}', but it did not contain dictionary records."
        )

    return clean_records, location


def get_evidence_text(record):
    candidate_keys = [
        "clinical_evidence",
        "rebuilt_evidence",
        "evidence",
        "evidence_text",
        "source_text",
        "quote",
        "text",
        "captured_evidence",
        "supporting_evidence",
        "evidence_phrase",
    ]

    for key in candidate_keys:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    for key, value in record.items():
        if isinstance(value, str) and len(value.strip()) >= 20:
            lowered_key = key.lower()
            if "evidence" in lowered_key or "text" in lowered_key or "phrase" in lowered_key:
                return value.strip()

    return ""


def get_category(record):
    candidate_keys = [
        "gap_category",
        "category",
        "target_category",
        "extraction_category",
        "failure_category",
        "label",
        "evidence_category",
    ]

    for key in candidate_keys:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    return "UNKNOWN"


def normalize_text(text):
    return re.sub(r"\s+", " ", text or "").strip()


def count_pattern_hits(text, patterns):
    hits = []
    for pattern in patterns:
        if re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL):
            hits.append(pattern)
    return hits


def score_evidence(record):
    evidence = normalize_text(get_evidence_text(record))
    category = get_category(record)

    length = len(evidence)
    word_count = len(evidence.split())

    demographic_hits = count_pattern_hits(evidence, DEMOGRAPHIC_PATTERNS)
    emr_dump_hits = count_pattern_hits(evidence, EMR_DUMP_PATTERNS)

    lower = evidence.lower()
    category_hints = TARGET_HINTS.get(category, [])
    hint_hits = [hint for hint in category_hints if hint.lower() in lower]

    reasons = []

    if not evidence:
        return {
            "quality_score": "LOW_QUALITY",
            "quality_reasons": ["empty evidence"],
            "evidence_length": 0,
            "word_count": 0,
            "category_hint_hits": [],
            "demographic_pattern_hits": [],
            "emr_dump_pattern_hits": [],
        }

    if demographic_hits:
        reasons.append("contains demographic/header pattern")

    if emr_dump_hits:
        reasons.append("contains large EMR section pattern")

    if length > 1200:
        reasons.append("very long evidence block")
    elif length > 600:
        reasons.append("moderately long evidence block")

    if word_count > 180:
        reasons.append("excessive word count")
    elif word_count > 90:
        reasons.append("moderate extra context")

    if len(re.findall(r"\n", get_evidence_text(record))) >= 8:
        reasons.append("multiple-line chart dump pattern")

    if not hint_hits and category != "UNKNOWN":
        reasons.append("does not clearly match category target terms")

    strong_dump = (
        demographic_hits
        or len(emr_dump_hits) >= 2
        or length > 1200
        or word_count > 180
    )

    moderate_context = (
        len(emr_dump_hits) == 1
        or 600 < length <= 1200
        or 90 < word_count <= 180
    )

    concise = length <= 350 and word_count <= 55
    directly_relevant = bool(hint_hits) or category == "UNKNOWN"

    if strong_dump:
        quality = "LOW_QUALITY"
    elif concise and directly_relevant and not demographic_hits and not emr_dump_hits:
        quality = "HIGH_QUALITY"
        reasons.append("concise and directly supportive")
    elif directly_relevant or moderate_context:
        quality = "MODERATE_QUALITY"
        reasons.append("valid evidence with extra context")
    else:
        quality = "LOW_QUALITY"

    return {
        "quality_score": quality,
        "quality_reasons": sorted(set(reasons)),
        "evidence_length": length,
        "word_count": word_count,
        "category_hint_hits": hint_hits,
        "demographic_pattern_hits": demographic_hits,
        "emr_dump_pattern_hits": emr_dump_hits,
    }


def write_report(scored_records, record_location):
    lengths = [r["precision_score"]["evidence_length"] for r in scored_records]
    quality_counts = Counter(r["precision_score"]["quality_score"] for r in scored_records)

    category_breakdown = defaultdict(Counter)
    for record in scored_records:
        category = get_category(record)
        quality = record["precision_score"]["quality_score"]
        category_breakdown[category][quality] += 1

    high_mod = quality_counts["HIGH_QUALITY"] + quality_counts["MODERATE_QUALITY"]
    total = len(scored_records)
    usable_percent = round((high_mod / total) * 100, 1) if total else 0.0

    if usable_percent >= 70:
        recommendation = "A) Benchmark Script 126 against HIGH_QUALITY + MODERATE_QUALITY only."
    else:
        recommendation = "Do not benchmark yet. Review LOW_QUALITY patterns before Script 126."

    lines = []
    lines.append("Evidence Precision Scorer 125D")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Input:             {INPUT_FILE}")
    lines.append(f"Detected records:  {record_location}")
    lines.append(f"Output JSON:       {OUTPUT_JSON}")
    lines.append(f"Output Report:     {OUTPUT_REPORT}")
    lines.append("")
    lines.append("Evidence Length Statistics")
    lines.append("-" * 100)

    if lengths:
        lines.append(f"Average length: {round(mean(lengths), 1)}")
        lines.append(f"Shortest:       {min(lengths)}")
        lines.append(f"Longest:        {max(lengths)}")
    else:
        lines.append("No records found.")

    lines.append("")
    lines.append("Quality Distribution")
    lines.append("-" * 100)
    for quality in ["HIGH_QUALITY", "MODERATE_QUALITY", "LOW_QUALITY"]:
        count = quality_counts[quality]
        percent = round((count / total) * 100, 1) if total else 0.0
        lines.append(f"{quality:<20} {count:>5}  {percent:>6}%")

    lines.append("")
    lines.append("Category Quality Breakdown")
    lines.append("-" * 100)

    for category in sorted(category_breakdown.keys()):
        lines.append(category)
        for quality in ["HIGH_QUALITY", "MODERATE_QUALITY", "LOW_QUALITY"]:
            lines.append(f"  {quality:<20} {category_breakdown[category][quality]}")
        lines.append("")

    lines.append("Benchmark Recommendation")
    lines.append("-" * 100)
    lines.append(f"Usable HIGH + MODERATE records: {high_mod} / {total} ({usable_percent}%)")
    lines.append(recommendation)
    lines.append("")

    lines.append("Lowest Quality Examples")
    lines.append("-" * 100)

    low_records = [
        r for r in scored_records
        if r["precision_score"]["quality_score"] == "LOW_QUALITY"
    ]

    for idx, record in enumerate(low_records[:15], start=1):
        evidence = normalize_text(get_evidence_text(record))
        category = get_category(record)
        reasons = ", ".join(record["precision_score"]["quality_reasons"])
        lines.append(f"{idx}. Patient: {record.get('patient', 'UNKNOWN')}")
        lines.append(f"   Category: {category}")
        lines.append(f"   Gap Term: {record.get('gap_term', 'UNKNOWN')}")
        lines.append(f"   Length: {record['precision_score']['evidence_length']}")
        lines.append(f"   Reasons: {reasons}")
        lines.append(f"   Evidence Preview: {evidence[:300]}")
        lines.append("")

    OUTPUT_REPORT.write_text("\n".join(lines), encoding="utf-8")


def main():
    records, record_location = load_records(INPUT_FILE)

    scored_records = []
    for record in records:
        scored = dict(record)
        scored["precision_score"] = score_evidence(record)
        scored_records.append(scored)

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(scored_records, f, indent=2, ensure_ascii=False)

    write_report(scored_records, record_location)

    quality_counts = Counter(r["precision_score"]["quality_score"] for r in scored_records)

    print("")
    print("Evidence Precision Scorer 125D")
    print("=" * 100)
    print(f"Records scored: {len(scored_records)}")
    print(f"Detected records at: {record_location}")
    print("")
    print("Quality Distribution")
    print("-" * 100)
    for quality in ["HIGH_QUALITY", "MODERATE_QUALITY", "LOW_QUALITY"]:
        print(f"{quality:<20} {quality_counts[quality]}")
    print("")
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_REPORT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
