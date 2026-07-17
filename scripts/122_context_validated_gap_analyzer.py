import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_DIR = PROJECT_ROOT / "analytics" / "verified_extraction_gaps"
OUTPUT_DIR = PROJECT_ROOT / "analytics" / "context_validated_extraction_gaps"

INPUT_FILE = INPUT_DIR / "verified_gap_summary.json"

STATUS_CONFIRMED = "CONFIRMED_TRUE_FAILURE"
STATUS_LIKELY = "LIKELY_TRUE_FAILURE"
STATUS_NOISE = "LIKELY_NOISE"
STATUS_REVIEW = "REVIEW_REQUIRED"

GENERIC_TERMS = {
    "medication",
    "medications",
    "risk",
    "risks",
    "infection",
    "return",
    "worsening",
    "mother",
    "father",
    "son",
    "parent",
    "reviewed",
    "order",
    "procedure",
    "consent",
}

STRONG_TRUE_TERMS = {
    "chronic sinusitis",
    "recurrent sinusitis",
    "sinusitis",
    "angioedema",
    "sleep apnea",
    "osa",
    "adenoid",
    "adenoidal",
    "hypertrophy",
    "biopsy",
    "balloon",
    "dilation",
    "culture",
    "ct",
    "mri",
    "audiogram",
    "sleep study",
    "flonase",
    "continue",
    "prescribed",
    "surgical",
    "surgery",
    "follow up",
}

NOISE_CONTEXT_PATTERNS = [
    r"\bno\b",
    r"\bnot\b",
    r"\bdenies\b",
    r"\bdenied\b",
    r"\bwithout\b",
    r"\bnegative for\b",
    r"\breturn precautions?\b",
    r"\bcall if\b",
    r"\bseek care\b",
    r"\bemergency room\b",
    r"\ber\b",
    r"\bworsening symptoms\b",
    r"\bno complications?\b",
]

CONFIRMING_CONTEXT_PATTERNS = [
    r"\bcontinue\b",
    r"\bstart\b",
    r"\bstop\b",
    r"\bprescribed\b",
    r"\bordered\b",
    r"\border\b",
    r"\breviewed\b",
    r"\bct\b",
    r"\bmri\b",
    r"\bultrasound\b",
    r"\bculture\b",
    r"\bbiopsy\b",
    r"\bsurgical\b",
    r"\bsurgery\b",
    r"\bballoon\b",
    r"\bdilation\b",
    r"\bfollow up\b",
    r"\bfollow-up\b",
    r"\breturn in\b",
    r"\bchronic\b",
    r"\brecurrent\b",
    r"\bpersistent\b",
    r"\bongoing\b",
    r"\bindependent historian\b",
    r"\bmother reports\b",
    r"\bfather reports\b",
    r"\bparent reports\b",
]

HIGH_VALUE_CATEGORIES = {
    "DIAGNOSIS",
    "CHRONIC_ILLNESS",
    "MEDICATION_MANAGEMENT",
    "TEST_ORDERING",
    "IMAGING_REVIEW",
    "PROCEDURE_PLANNING",
    "SURGICAL_PLANNING",
    "FOLLOWUP_DECISION",
}


def load_json(path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def normalize(value):
    if value is None:
        return ""
    return str(value).strip()


def has_pattern(text, patterns):
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


def validate_record(record):
    patient = normalize(record.get("patient"))
    category = normalize(record.get("gap_category")).upper()
    term = normalize(record.get("gap_term")).lower()
    context = normalize(record.get("gap_context")).lower()
    original = record.get("original_record", {})
    original_blob = json.dumps(original, ensure_ascii=False).lower()
    combined = f"{term} {context} {original_blob}".strip()

    reasons = []

    if not context and not original_blob:
        return STATUS_REVIEW, ["No usable context available for validation."]

    if has_pattern(combined, NOISE_CONTEXT_PATTERNS):
        return STATUS_NOISE, ["Context contains negation, absence, warning, or return-precaution language."]

    if term in GENERIC_TERMS and not has_pattern(combined, CONFIRMING_CONTEXT_PATTERNS):
        return STATUS_NOISE, ["Generic term without confirming clinical-management context."]

    if term in {"mother", "father", "son", "parent"}:
        if "reports" in combined or "historian" in combined or "history obtained" in combined:
            return STATUS_LIKELY, ["Family-member term appears connected to history source."]
        return STATUS_NOISE, ["Family-member keyword appears without clear independent historian context."]

    if term in {"return", "worsening"}:
        if "return in" in combined or "follow up" in combined or "follow-up" in combined:
            return STATUS_LIKELY, ["Return/follow-up language appears connected to management plan."]
        return STATUS_NOISE, ["Return/worsening term appears more consistent with precautions than follow-up planning."]

    if term in STRONG_TRUE_TERMS and category in HIGH_VALUE_CATEGORIES:
        return STATUS_CONFIRMED, ["Strong clinical term within high-value extraction category."]

    if has_pattern(combined, CONFIRMING_CONTEXT_PATTERNS) and category in HIGH_VALUE_CATEGORIES:
        return STATUS_LIKELY, ["Confirming clinical-management language found in a high-value category."]

    if category in HIGH_VALUE_CATEGORIES:
        return STATUS_REVIEW, ["High-value category, but context is not strong enough for confirmation."]

    return STATUS_REVIEW, ["Insufficient context for confident validation."]


def main():
    print()
    print("Context Validated Gap Analyzer")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Input File:   {INPUT_FILE}")
    print(f"Output Dir:   {OUTPUT_DIR}")
    print()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not INPUT_FILE.exists():
        print("Missing input file.")
        print("Run Script 121 first:")
        print("python scripts\\121_true_gap_classifier.py")
        return

    data = load_json(INPUT_FILE)
    true_records = data.get("true_extraction_failures_for_training", [])

    validated = []
    patient_counts = defaultdict(Counter)
    overall_counts = Counter()

    for record in true_records:
        status, reasons = validate_record(record)

        item = {
            "patient": record.get("patient", ""),
            "previous_classification": record.get("classification", ""),
            "context_validation_status": status,
            "validation_reasons": reasons,
            "gap_category": record.get("gap_category", ""),
            "gap_term": record.get("gap_term", ""),
            "gap_context": record.get("gap_context", ""),
            "source_file": record.get("source_file", ""),
            "original_record": record.get("original_record", {}),
        }

        validated.append(item)
        patient_counts[item["patient"]][status] += 1
        overall_counts[status] += 1

    training_ready = [
        item for item in validated
        if item["context_validation_status"] in {STATUS_CONFIRMED, STATUS_LIKELY}
    ]

    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_file": str(INPUT_FILE),
        "raw_true_failure_candidates": len(true_records),
        "overall_counts": dict(overall_counts),
        "patient_counts": {
            patient: dict(counts)
            for patient, counts in sorted(patient_counts.items())
        },
        "training_ready_count": len(training_ready),
        "training_ready_records": training_ready,
        "all_context_validated_records": validated,
    }

    save_json(OUTPUT_DIR / "context_validated_gap_summary.json", summary)

    lines = []
    lines.append("Context Validated Extraction Gap Summary")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {summary['generated_at']}")
    lines.append(f"Raw TRUE candidates from Script 121: {len(true_records)}")
    lines.append(f"Training-ready records: {len(training_ready)}")
    lines.append("")
    lines.append("Overall Counts")
    lines.append("-" * 100)

    for status, count in overall_counts.most_common():
        lines.append(f"{status:<28} {count}")

    lines.append("")
    lines.append("Patient Counts")
    lines.append("-" * 100)

    for patient, counts in sorted(patient_counts.items()):
        lines.append(patient)
        for status, count in sorted(counts.items()):
            lines.append(f"  {status:<26} {count}")
        lines.append("")

    lines.append("Training-Ready Records")
    lines.append("-" * 100)

    for item in training_ready:
        lines.append(f"{item['patient']} | {item['context_validation_status']} | {item['gap_category']} | {item['gap_term']}")
        if item.get("gap_context"):
            lines.append(f"  Context: {item['gap_context'][:300]}")
        lines.append(f"  Reason: {'; '.join(item['validation_reasons'])}")
        lines.append("")

    lines.append("Likely Noise / Review Records")
    lines.append("-" * 100)

    for item in validated:
        if item["context_validation_status"] in {STATUS_NOISE, STATUS_REVIEW}:
            lines.append(f"{item['patient']} | {item['context_validation_status']} | {item['gap_category']} | {item['gap_term']}")
            lines.append(f"  Reason: {'; '.join(item['validation_reasons'])}")
            lines.append("")

    txt_path = OUTPUT_DIR / "context_validated_gap_summary.txt"

    with txt_path.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("Context Validation Complete")
    print("-" * 100)
    print(f"Raw TRUE candidates:  {len(true_records)}")
    print(f"Training-ready:       {len(training_ready)}")
    print(f"Likely noise:         {overall_counts.get(STATUS_NOISE, 0)}")
    print(f"Review required:      {overall_counts.get(STATUS_REVIEW, 0)}")
    print()
    print("Saved:")
    print(f"  {OUTPUT_DIR / 'context_validated_gap_summary.json'}")
    print(f"  {txt_path}")
    print()
    print("Open with:")
    print(f'notepad "{txt_path}"')


if __name__ == "__main__":
    main()