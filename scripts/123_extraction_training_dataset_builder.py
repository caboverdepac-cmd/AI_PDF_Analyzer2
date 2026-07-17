#!/usr/bin/env python3
"""
123 Extraction Training Dataset Builder

Purpose:
Consumes Script 122 context-validated gap summary JSON and builds a clean
training/review dataset for evidence extraction fidelity optimization.

Input:
C:\\AI_PDF_Analyzer\\analytics\\context_validated_extraction_gaps\\context_validated_gap_summary.json

Outputs:
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\
- confirmed_training_examples.json
- confirmed_training_examples.jsonl
- review_queue.json
- review_queue.jsonl
- excluded_noise.json
- training_dataset_summary.json
- training_dataset_summary.txt
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_JSON = PROJECT_ROOT / "analytics" / "context_validated_extraction_gaps" / "context_validated_gap_summary.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

CONFIRMED_JSON = OUTPUT_DIR / "confirmed_training_examples.json"
CONFIRMED_JSONL = OUTPUT_DIR / "confirmed_training_examples.jsonl"

REVIEW_JSON = OUTPUT_DIR / "review_queue.json"
REVIEW_JSONL = OUTPUT_DIR / "review_queue.jsonl"

EXCLUDED_NOISE_JSON = OUTPUT_DIR / "excluded_noise.json"

SUMMARY_JSON = OUTPUT_DIR / "training_dataset_summary.json"
SUMMARY_TXT = OUTPUT_DIR / "training_dataset_summary.txt"


CONFIRMED_TRUE_FAILURE = "CONFIRMED_TRUE_FAILURE"
LIKELY_TRUE_FAILURE = "LIKELY_TRUE_FAILURE"
LIKELY_NOISE = "LIKELY_NOISE"
REVIEW_REQUIRED = "REVIEW_REQUIRED"


GENERIC_TERMS = {
    "exam",
    "normal",
    "abnormal",
    "negative",
    "positive",
    "pain",
    "follow up",
    "follow-up",
    "history",
    "assessment",
    "plan",
    "procedure",
    "medication",
    "diagnosis",
    "symptom",
    "finding",
    "note",
    "review",
    "patient",
    "provider",
    "visit",
}


CLINICAL_CONTEXT_HINTS = {
    "epistaxis",
    "nasal",
    "sinus",
    "septum",
    "turbinates",
    "polyps",
    "scope",
    "endoscopy",
    "larynx",
    "vocal",
    "cord",
    "ear",
    "hearing",
    "otitis",
    "cerumen",
    "tonsil",
    "adenoid",
    "throat",
    "neck",
    "mass",
    "thyroid",
    "parotid",
    "submandibular",
    "dysphagia",
    "hoarseness",
    "reflux",
    "allergy",
    "ct",
    "mri",
    "audiogram",
    "tympanogram",
    "biopsy",
    "culture",
    "antibiotic",
    "steroid",
    "flonase",
    "azelastine",
    "amoxicillin",
    "augmentin",
    "prednisone",
}


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def save_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def normalize_string(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    return str(value).strip()


def first_present(record: Dict[str, Any], keys: List[str], default: Any = "") -> Any:
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]

    return default


def extract_records(payload: Any) -> List[Dict[str, Any]]:
    """
    Script 122 may store records under different top-level keys depending on
    how the previous analyzer was finalized. This function is intentionally
    tolerant so Script 123 remains drop-in.
    """

    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]

    if not isinstance(payload, dict):
        raise ValueError("Input JSON must be either a list or a dictionary.")

    candidate_keys = [
        "records",
        "validated_records",
        "context_validated_records",
        "context_validated_gaps",
        "training_ready_candidates",
        "gap_records",
        "gaps",
        "results",
        "items",
    ]

    for key in candidate_keys:
        value = payload.get(key)
        if isinstance(value, list):
            return [r for r in value if isinstance(r, dict)]

    discovered: List[Dict[str, Any]] = []

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            if "context_validation_status" in obj:
                discovered.append(obj)
                return

            for child in obj.values():
                walk(child)

        elif isinstance(obj, list):
            for child in obj:
                walk(child)

    walk(payload)

    if discovered:
        return discovered

    raise ValueError(
        "Could not locate records in Script 122 JSON. Expected a list or a dictionary "
        "containing records with 'context_validation_status'."
    )


def has_strong_clinical_context(record: Dict[str, Any]) -> bool:
    gap_term = normalize_string(
        first_present(record, ["gap_term", "term", "missed_term", "evidence_term"])
    ).lower()

    gap_context = normalize_string(
        first_present(record, ["gap_context", "context", "source_context", "evidence_context", "matched_context"])
    ).lower()

    reasons = first_present(
        record,
        ["validation_reasons", "reasons", "context_validation_reasons"],
        [],
    )

    if isinstance(reasons, list):
        reason_text = " ".join(normalize_string(r) for r in reasons).lower()
    else:
        reason_text = normalize_string(reasons).lower()

    combined = f"{gap_term} {gap_context} {reason_text}"

    if any(hint in combined for hint in CLINICAL_CONTEXT_HINTS):
        return True

    if len(gap_context.split()) >= 12:
        return True

    return False


def is_generic_keyword_only(record: Dict[str, Any]) -> bool:
    gap_term = normalize_string(
        first_present(record, ["gap_term", "term", "missed_term", "evidence_term"])
    ).lower()

    gap_context = normalize_string(
        first_present(record, ["gap_context", "context", "source_context", "evidence_context", "matched_context"])
    )

    if not gap_term:
        return False

    if gap_term in GENERIC_TERMS and len(gap_context.split()) < 8:
        return True

    return False


def normalize_training_example(record: Dict[str, Any], training_label: str) -> Dict[str, Any]:
    validation_status = normalize_string(
        first_present(record, ["context_validation_status", "validation_status", "status"])
    )

    validation_reasons = first_present(
        record,
        ["validation_reasons", "reasons", "context_validation_reasons"],
        [],
    )

    if isinstance(validation_reasons, str):
        validation_reasons = [validation_reasons]
    elif not isinstance(validation_reasons, list):
        validation_reasons = [normalize_string(validation_reasons)]

    gap_category = normalize_string(
        first_present(record, ["gap_category", "category", "miss_category", "evidence_category"], "UNKNOWN")
    )

    gap_term = normalize_string(
        first_present(record, ["gap_term", "term", "missed_term", "evidence_term"], "UNKNOWN")
    )

    gap_context = normalize_string(
        first_present(record, ["gap_context", "context", "source_context", "evidence_context", "matched_context"])
    )

    patient = normalize_string(
        first_present(record, ["patient", "patient_name", "patient_id", "chart_id", "encounter_id"], "UNKNOWN")
    )

    source_file = normalize_string(
        first_present(record, ["source_file", "file", "filename", "pdf_file", "document"], "UNKNOWN")
    )

    recommended_extractor_focus = build_recommended_focus(
        gap_category=gap_category,
        gap_term=gap_term,
        gap_context=gap_context,
        validation_status=validation_status,
        record=record,
    )

    return {
        "patient": patient,
        "gap_category": gap_category,
        "gap_term": gap_term,
        "gap_context": gap_context,
        "source_file": source_file,
        "validation_status": validation_status,
        "validation_reasons": validation_reasons,
        "training_label": training_label,
        "recommended_extractor_focus": recommended_extractor_focus,
        "original_record": record,
    }


def build_recommended_focus(
    gap_category: str,
    gap_term: str,
    gap_context: str,
    validation_status: str,
    record: Dict[str, Any],
) -> str:
    category = gap_category.upper()
    term = gap_term.strip()

    if category and category != "UNKNOWN":
        return (
            f"Improve extraction recall for clinically relevant '{category}' evidence, "
            f"especially mentions of '{term}' when supported by surrounding clinical context."
        )

    if term and term != "UNKNOWN":
        return (
            f"Improve extraction recall for clinically relevant evidence term '{term}' "
            f"when it appears in meaningful clinical context."
        )

    return (
        "Improve evidence extraction recall for clinically meaningful findings that were "
        "missed despite being supported by surrounding note context."
    )


def build_breakdowns(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    category_counts = Counter()
    patient_counts = Counter()
    source_file_counts = Counter()
    status_counts = Counter()

    category_by_status = defaultdict(Counter)
    patient_by_status = defaultdict(Counter)

    for record in records:
        category = normalize_string(record.get("gap_category", "UNKNOWN")) or "UNKNOWN"
        patient = normalize_string(record.get("patient", "UNKNOWN")) or "UNKNOWN"
        source_file = normalize_string(record.get("source_file", "UNKNOWN")) or "UNKNOWN"
        status = normalize_string(record.get("validation_status", "UNKNOWN")) or "UNKNOWN"

        category_counts[category] += 1
        patient_counts[patient] += 1
        source_file_counts[source_file] += 1
        status_counts[status] += 1

        category_by_status[status][category] += 1
        patient_by_status[status][patient] += 1

    return {
        "by_category": dict(category_counts.most_common()),
        "by_patient": dict(patient_counts.most_common()),
        "by_source_file": dict(source_file_counts.most_common()),
        "by_validation_status": dict(status_counts.most_common()),
        "category_by_status": {
            status: dict(counter.most_common())
            for status, counter in category_by_status.items()
        },
        "patient_by_status": {
            status: dict(counter.most_common())
            for status, counter in patient_by_status.items()
        },
    }


def route_records(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    confirmed_training_examples: List[Dict[str, Any]] = []
    review_queue: List[Dict[str, Any]] = []
    excluded_noise: List[Dict[str, Any]] = []
    unrecognized_status_records: List[Dict[str, Any]] = []

    for record in records:
        status = normalize_string(
            first_present(record, ["context_validation_status", "validation_status", "status"])
        ).upper()

        generic_keyword_only = is_generic_keyword_only(record)
        strong_clinical_context = has_strong_clinical_context(record)

        if status == CONFIRMED_TRUE_FAILURE:
            example = normalize_training_example(
                record=record,
                training_label="positive_extraction_failure_training_example",
            )

            if generic_keyword_only and not strong_clinical_context:
                example["training_label"] = "excluded_generic_keyword_without_strong_context"
                example["exclusion_reason"] = (
                    "Record was confirmed as a true failure, but the gap appears to be a "
                    "generic keyword without strong clinical context. Manual review required "
                    "before training."
                )
                review_queue.append(example)
            else:
                confirmed_training_examples.append(example)

        elif status == LIKELY_TRUE_FAILURE:
            example = normalize_training_example(
                record=record,
                training_label="manual_review_required_likely_true_failure",
            )
            example["review_reason"] = (
                "Likely true extraction failure. Do not train until manually confirmed."
            )
            review_queue.append(example)

        elif status == REVIEW_REQUIRED:
            example = normalize_training_example(
                record=record,
                training_label="manual_review_required_uncertain_context",
            )
            example["review_reason"] = (
                "Context validation marked this record as review required."
            )
            review_queue.append(example)

        elif status == LIKELY_NOISE:
            example = normalize_training_example(
                record=record,
                training_label="excluded_likely_noise",
            )
            example["exclusion_reason"] = (
                "Context validation marked this record as likely noise."
            )
            excluded_noise.append(example)

        else:
            example = normalize_training_example(
                record=record,
                training_label="manual_review_required_unrecognized_status",
            )
            example["review_reason"] = (
                f"Unrecognized context_validation_status: {status or 'MISSING'}"
            )
            review_queue.append(example)
            unrecognized_status_records.append(example)

    return confirmed_training_examples, review_queue, excluded_noise, unrecognized_status_records


def write_txt_summary(summary: Dict[str, Any], path: Path) -> None:
    lines: List[str] = []

    lines.append("SCRIPT 123 EXTRACTION TRAINING DATASET SUMMARY")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"Generated At: {summary['generated_at']}")
    lines.append(f"Input File: {summary['input_file']}")
    lines.append(f"Output Directory: {summary['output_directory']}")
    lines.append("")

    lines.append("DATASET COUNTS")
    lines.append("-" * 60)
    lines.append(f"Input Records: {summary['counts']['input_records']}")
    lines.append(f"Confirmed Training Examples: {summary['counts']['confirmed_training_examples']}")
    lines.append(f"Review Queue Records: {summary['counts']['review_queue']}")
    lines.append(f"Excluded Noise Records: {summary['counts']['excluded_noise']}")
    lines.append(f"Review Required Records: {summary['counts']['review_required_records']}")
    lines.append(f"Likely True Failure Records: {summary['counts']['likely_true_failure_records']}")
    lines.append(f"Unrecognized Status Records: {summary['counts']['unrecognized_status_records']}")
    lines.append("")

    lines.append("TRAINING SAFETY NOTES")
    lines.append("-" * 60)
    lines.append("1. CONFIRMED_TRUE_FAILURE records are eligible for confirmed training examples.")
    lines.append("2. LIKELY_TRUE_FAILURE records are routed to review_queue and should not be trained yet.")
    lines.append("3. REVIEW_REQUIRED records are routed to review_queue.")
    lines.append("4. LIKELY_NOISE records are excluded from training.")
    lines.append("5. Generic keywords without strong clinical context are not sent directly to training.")
    lines.append("")

    lines.append("BREAKDOWN BY VALIDATION STATUS")
    lines.append("-" * 60)
    for status, count in summary["breakdowns"]["all_records"]["by_validation_status"].items():
        lines.append(f"{status}: {count}")
    lines.append("")

    lines.append("CONFIRMED TRAINING EXAMPLES BY CATEGORY")
    lines.append("-" * 60)
    confirmed_categories = summary["breakdowns"]["confirmed_training_examples"]["by_category"]
    if confirmed_categories:
        for category, count in confirmed_categories.items():
            lines.append(f"{category}: {count}")
    else:
        lines.append("None")
    lines.append("")

    lines.append("REVIEW QUEUE BY CATEGORY")
    lines.append("-" * 60)
    review_categories = summary["breakdowns"]["review_queue"]["by_category"]
    if review_categories:
        for category, count in review_categories.items():
            lines.append(f"{category}: {count}")
    else:
        lines.append("None")
    lines.append("")

    lines.append("EXCLUDED NOISE BY CATEGORY")
    lines.append("-" * 60)
    noise_categories = summary["breakdowns"]["excluded_noise"]["by_category"]
    if noise_categories:
        for category, count in noise_categories.items():
            lines.append(f"{category}: {count}")
    else:
        lines.append("None")
    lines.append("")

    lines.append("OUTPUT FILES")
    lines.append("-" * 60)
    for label, file_path in summary["output_files"].items():
        lines.append(f"{label}: {file_path}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    print("=" * 72)
    print("SCRIPT 123: EXTRACTION TRAINING DATASET BUILDER")
    print("=" * 72)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    payload = load_json(INPUT_JSON)
    raw_records = extract_records(payload)

    confirmed_training_examples, review_queue, excluded_noise, unrecognized_status_records = route_records(raw_records)

    save_json(CONFIRMED_JSON, confirmed_training_examples)
    save_jsonl(CONFIRMED_JSONL, confirmed_training_examples)

    save_json(REVIEW_JSON, review_queue)
    save_jsonl(REVIEW_JSONL, review_queue)

    save_json(EXCLUDED_NOISE_JSON, excluded_noise)

    all_normalized_records = confirmed_training_examples + review_queue + excluded_noise

    original_status_counts = Counter(
        normalize_string(
            first_present(record, ["context_validation_status", "validation_status", "status"], "UNKNOWN")
        ).upper()
        for record in raw_records
    )

    summary = {
        "script": "123_extraction_training_dataset_builder.py",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_file": str(INPUT_JSON),
        "output_directory": str(OUTPUT_DIR),
        "counts": {
            "input_records": len(raw_records),
            "confirmed_training_examples": len(confirmed_training_examples),
            "review_queue": len(review_queue),
            "excluded_noise": len(excluded_noise),
            "confirmed_true_failure_records": original_status_counts.get(CONFIRMED_TRUE_FAILURE, 0),
            "likely_true_failure_records": original_status_counts.get(LIKELY_TRUE_FAILURE, 0),
            "likely_noise_records": original_status_counts.get(LIKELY_NOISE, 0),
            "review_required_records": original_status_counts.get(REVIEW_REQUIRED, 0),
            "unrecognized_status_records": len(unrecognized_status_records),
        },
        "routing_rules": {
            CONFIRMED_TRUE_FAILURE: "confirmed_training_examples unless generic keyword without strong clinical context",
            LIKELY_TRUE_FAILURE: "review_queue only; do not train until manually reviewed",
            REVIEW_REQUIRED: "review_queue",
            LIKELY_NOISE: "excluded_noise",
            "generic_keyword_without_strong_clinical_context": "review_queue, not direct training",
        },
        "breakdowns": {
            "all_records": build_breakdowns(all_normalized_records),
            "confirmed_training_examples": build_breakdowns(confirmed_training_examples),
            "review_queue": build_breakdowns(review_queue),
            "excluded_noise": build_breakdowns(excluded_noise),
        },
        "output_files": {
            "confirmed_training_examples_json": str(CONFIRMED_JSON),
            "confirmed_training_examples_jsonl": str(CONFIRMED_JSONL),
            "review_queue_json": str(REVIEW_JSON),
            "review_queue_jsonl": str(REVIEW_JSONL),
            "excluded_noise_json": str(EXCLUDED_NOISE_JSON),
            "training_dataset_summary_json": str(SUMMARY_JSON),
            "training_dataset_summary_txt": str(SUMMARY_TXT),
        },
    }

    save_json(SUMMARY_JSON, summary)
    write_txt_summary(summary, SUMMARY_TXT)

    print("")
    print("Input records loaded:", len(raw_records))
    print("")
    print("Dataset outputs created:")
    print(f"  Confirmed training examples: {len(confirmed_training_examples)}")
    print(f"  Review queue records:        {len(review_queue)}")
    print(f"  Excluded noise records:      {len(excluded_noise)}")
    print("")
    print("Original validation status counts:")
    for status, count in original_status_counts.most_common():
        print(f"  {status}: {count}")
    print("")
    print("Output directory:")
    print(f"  {OUTPUT_DIR}")
    print("")
    print("Files written:")
    print(f"  {CONFIRMED_JSON}")
    print(f"  {CONFIRMED_JSONL}")
    print(f"  {REVIEW_JSON}")
    print(f"  {REVIEW_JSONL}")
    print(f"  {EXCLUDED_NOISE_JSON}")
    print(f"  {SUMMARY_JSON}")
    print(f"  {SUMMARY_TXT}")
    print("")
    print("Training safety:")
    print("  Only CONFIRMED_TRUE_FAILURE records are direct training examples.")
    print("  LIKELY_TRUE_FAILURE and REVIEW_REQUIRED records are review queue only.")
    print("  LIKELY_NOISE records are excluded.")
    print("=" * 72)


if __name__ == "__main__":
    main()