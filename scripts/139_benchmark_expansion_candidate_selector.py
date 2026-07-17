from __future__ import annotations

import json
import re
import traceback
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


SCRIPT_NAME = "139_benchmark_expansion_candidate_selector.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

EXPANSION_PLAN_PATH = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_expansion_plan_138.json"

TRAINING_DATASET_CANDIDATES = [
    PROJECT_ROOT / "analytics" / "training_dataset" / "clean_precision_training_examples.json",
    PROJECT_ROOT / "analytics" / "training_dataset" / "precision_scored_training_examples.json",
    PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.json",
    PROJECT_ROOT / "analytics" / "training_dataset" / "clean_training_examples.json",
    PROJECT_ROOT / "analytics" / "training_dataset" / "confirmed_training_examples.json",
]

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
OUTPUT_JSON = OUTPUT_DIR / "benchmark_expansion_candidates_139.json"
OUTPUT_JSONL = OUTPUT_DIR / "benchmark_expansion_candidates_139.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "139_benchmark_expansion_candidate_selector_report.txt"

MAX_CANDIDATES_PER_CATEGORY = 20
MIN_EVIDENCE_LENGTH = 30
MAX_EVIDENCE_LENGTH = 1200

INVALID_EVIDENCE_VALUES = {
    "LIKELY_TRUE_FAILURE",
    "REVIEW_REQUIRED",
    "TRUE_EXTRACTION_FAILURE",
    "NEGATIVE_FINDING",
    "WARNING_INSTRUCTION",
    "UNKNOWN",
    "N/A",
    "NA",
    "NONE",
    "",
}


def safe_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_error_report(error_message: str, details: str = "") -> None:
    lines = [
        "Benchmark Expansion Candidate Selector 139",
        "=" * 100,
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Script:    {SCRIPT_NAME}",
        "Status:    FAILED",
        "",
        "Error",
        "-" * 100,
        error_message,
        "",
    ]

    if details:
        lines.extend(["Details", "-" * 100, details, ""])

    lines.extend([
        "Validation Result",
        "-" * 100,
        "Script 139 did not pass validation. Do not advance to Script 140 yet.",
    ])

    safe_write_text(OUTPUT_REPORT, "\n".join(lines))


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")

    if path.stat().st_size == 0:
        raise ValueError(f"File exists but is empty: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def extract_records(data: Any) -> List[Dict[str, Any]]:
    if isinstance(data, list):
        return [record for record in data if isinstance(record, dict)]

    if isinstance(data, dict):
        preferred_keys = [
            "records",
            "examples",
            "training_examples",
            "clean_precision_training_examples",
            "confirmed_training_examples",
            "rebuilt_training_examples",
            "data",
        ]

        for key in preferred_keys:
            value = data.get(key)
            if isinstance(value, list):
                return [record for record in value if isinstance(record, dict)]

        collected = []
        for value in data.values():
            if isinstance(value, list):
                collected.extend(record for record in value if isinstance(record, dict))

        if collected:
            return collected

    return []


def clean_text(value: Any) -> str:
    if value is None:
        return ""

    text = str(value)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def get_category(record: Dict[str, Any]) -> str:
    for key in ["gap_category", "category", "benchmark_category", "case_category"]:
        value = clean_text(record.get(key))
        if value:
            return value.upper()

    return "UNKNOWN"


def get_patient(record: Dict[str, Any]) -> str:
    for key in ["patient", "patient_name", "source_patient"]:
        value = clean_text(record.get(key))
        if value:
            return value.upper()

    return "UNKNOWN"


def get_gap_term(record: Dict[str, Any]) -> str:
    for key in ["gap_term", "term", "finding", "benchmark_term"]:
        value = clean_text(record.get(key))
        if value:
            return value

    return ""


def get_evidence(record: Dict[str, Any]) -> str:
    for key in [
        "clinical_evidence",
        "evidence",
        "answer",
        "expected_answer",
        "candidate_answer",
        "supporting_evidence",
    ]:
        value = clean_text(record.get(key))
        if value:
            return value

    return ""


def get_context(record: Dict[str, Any]) -> str:
    for key in ["clinical_context", "context", "source_context", "encounter_context"]:
        value = clean_text(record.get(key))
        if value:
            return value

    return ""


def get_quality_label(record: Dict[str, Any]) -> str:
    precision_score = record.get("precision_score")

    if isinstance(precision_score, dict):
        quality = clean_text(precision_score.get("quality_score"))
        if quality:
            return quality.upper()

    for key in ["quality_score", "quality", "evidence_quality"]:
        quality = clean_text(record.get(key))
        if quality:
            return quality.upper()

    return "UNSPECIFIED"


def is_valid_evidence(evidence: str) -> bool:
    normalized = clean_text(evidence).upper()

    if normalized in INVALID_EVIDENCE_VALUES:
        return False

    if len(evidence) < MIN_EVIDENCE_LENGTH:
        return False

    if re.fullmatch(r"[A-Z_]+", normalized):
        return False

    clinical_signal_terms = [
        "plan",
        "order",
        "ordered",
        "obtain",
        "continue",
        "start",
        "return",
        "follow",
        "schedule",
        "recommend",
        "discuss",
        "advised",
        "counsel",
        "risk",
        "consent",
        "biopsy",
        "surgery",
        "surgical",
        "procedure",
        "diagnosis",
        "presents",
        "treatment",
        "medication",
        "therapy",
        "testing",
        "labs",
        "culture",
        "ct",
        "imaging",
    ]

    lower = evidence.lower()
    return any(term in lower for term in clinical_signal_terms)


def make_dedupe_key(record: Dict[str, Any]) -> str:
    category = get_category(record)
    patient = get_patient(record)
    term = get_gap_term(record).lower()
    evidence = get_evidence(record).lower()

    evidence = re.sub(r"[^a-z0-9]+", " ", evidence)
    evidence = re.sub(r"\s+", " ", evidence).strip()

    return f"{category}|{patient}|{term}|{evidence[:180]}"


def load_all_training_records() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    all_records: List[Dict[str, Any]] = []
    dataset_summary: List[Dict[str, Any]] = []
    seen_keys = set()

    for path in TRAINING_DATASET_CANDIDATES:
        if not path.exists() or path.stat().st_size == 0:
            dataset_summary.append(
                {
                    "path": str(path),
                    "status": "MISSING_OR_EMPTY",
                    "records_loaded": 0,
                    "records_added_after_dedupe": 0,
                }
            )
            continue

        data = load_json(path)
        records = extract_records(data)

        added = 0
        for record in records:
            key = make_dedupe_key(record)
            if key in seen_keys:
                continue

            seen_keys.add(key)

            enriched = dict(record)
            enriched["_source_dataset"] = str(path)
            all_records.append(enriched)
            added += 1

        dataset_summary.append(
            {
                "path": str(path),
                "status": "LOADED",
                "records_loaded": len(records),
                "records_added_after_dedupe": added,
            }
        )

    if not all_records:
        raise ValueError("No usable training records found across all candidate datasets.")

    return all_records, dataset_summary


def score_candidate(record: Dict[str, Any]) -> Dict[str, Any]:
    evidence = get_evidence(record)
    context = get_context(record)
    quality = get_quality_label(record)

    score = 0
    reasons = []

    evidence_length = len(evidence)
    word_count = len(evidence.split())

    if MIN_EVIDENCE_LENGTH <= evidence_length <= MAX_EVIDENCE_LENGTH:
        score += 30
        reasons.append("evidence length within preferred range")

    if word_count >= 6:
        score += 15
        reasons.append("evidence has adequate word count")

    if context:
        score += 15
        reasons.append("clinical context present")

    if quality == "HIGH_QUALITY":
        score += 30
        reasons.append("high-quality precision label")
    elif quality == "MODERATE_QUALITY":
        score += 20
        reasons.append("moderate-quality precision label")
    elif quality == "UNSPECIFIED":
        score += 5
        reasons.append("quality label unspecified")
    else:
        reasons.append(f"quality label: {quality}")

    if get_gap_term(record):
        score += 10
        reasons.append("gap term present")

    return {
        "candidate_score": score,
        "score_reasons": reasons,
        "evidence_length": evidence_length,
        "evidence_word_count": word_count,
        "quality_label": quality,
    }


def load_needed_categories(expansion_plan: Dict[str, Any]) -> Dict[str, int]:
    needed = {}

    roadmap = expansion_plan.get("category_expansion_roadmap", [])
    if not isinstance(roadmap, list):
        raise ValueError("Expansion plan does not contain a valid category_expansion_roadmap list.")

    for row in roadmap:
        if not isinstance(row, dict):
            continue

        category = clean_text(row.get("category")).upper()
        additional_needed = row.get("additional_cases_required", 0)

        try:
            additional_needed_int = int(additional_needed)
        except Exception:
            additional_needed_int = 0

        if category and additional_needed_int > 0:
            needed[category] = additional_needed_int

    return needed


def build_candidate_records(records: List[Dict[str, Any]], needed_categories: Dict[str, int]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    candidates = []
    rejection_counts = defaultdict(int)

    for index, record in enumerate(records):
        category = get_category(record)

        if category not in needed_categories:
            rejection_counts["category_not_needed"] += 1
            continue

        evidence = get_evidence(record)

        if not evidence:
            rejection_counts["missing_evidence"] += 1
            continue

        if not is_valid_evidence(evidence):
            rejection_counts["invalid_or_placeholder_evidence"] += 1
            continue

        score_data = score_candidate(record)

        candidate = {
            "candidate_id": f"BC139_CANDIDATE_{len(candidates) + 1:04d}",
            "source_record_index": index,
            "source_dataset": record.get("_source_dataset", ""),
            "category": category,
            "patient": get_patient(record),
            "gap_term": get_gap_term(record),
            "clinical_evidence": evidence,
            "clinical_context": get_context(record),
            "candidate_score": score_data["candidate_score"],
            "score_reasons": score_data["score_reasons"],
            "evidence_length": score_data["evidence_length"],
            "evidence_word_count": score_data["evidence_word_count"],
            "quality_label": score_data["quality_label"],
            "needed_for_category": needed_categories[category],
            "selection_status": "CANDIDATE_FOR_REVIEW",
        }

        candidates.append(candidate)

    candidates.sort(
        key=lambda item: (
            item["category"],
            -item["candidate_score"],
            item["patient"],
            item["gap_term"],
        )
    )

    limited_candidates = []
    per_category_count = defaultdict(int)

    for candidate in candidates:
        category = candidate["category"]
        if per_category_count[category] < MAX_CANDIDATES_PER_CATEGORY:
            limited_candidates.append(candidate)
            per_category_count[category] += 1

    return limited_candidates, dict(rejection_counts)


def summarize_by_category(candidates: List[Dict[str, Any]], needed_categories: Dict[str, int]) -> List[Dict[str, Any]]:
    grouped = defaultdict(list)

    for candidate in candidates:
        grouped[candidate["category"]].append(candidate)

    summary = []

    for category, needed_count in sorted(needed_categories.items()):
        category_candidates = grouped.get(category, [])
        top_score = max([candidate["candidate_score"] for candidate in category_candidates], default=0)

        if len(category_candidates) >= needed_count:
            readiness = "ENOUGH_CANDIDATES_FOR_REVIEW"
        elif category_candidates:
            readiness = "PARTIAL_CANDIDATES_FOUND"
        else:
            readiness = "NO_CANDIDATES_FOUND"

        summary.append(
            {
                "category": category,
                "additional_cases_required": needed_count,
                "candidate_records_found": len(category_candidates),
                "top_candidate_score": top_score,
                "readiness": readiness,
            }
        )

    return summary


def write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_report(result: Dict[str, Any]) -> None:
    lines = []

    lines.append("Benchmark Expansion Candidate Selector 139")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated_at']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")

    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Expansion plan input: {result['inputs']['expansion_plan']}")
    lines.append("")

    lines.append("Training Dataset Scan")
    lines.append("-" * 100)
    for dataset in result["dataset_scan_summary"]:
        lines.append(
            f"{dataset['status']:<18} "
            f"loaded={dataset['records_loaded']:<5} "
            f"added={dataset['records_added_after_dedupe']:<5} "
            f"{dataset['path']}"
        )
    lines.append("")

    lines.append("Candidate Selection Summary")
    lines.append("-" * 100)
    lines.append(f"Training records scanned after dedupe: {result['summary']['training_records_scanned_after_dedupe']}")
    lines.append(f"Needed categories:                   {result['summary']['needed_category_count']}")
    lines.append(f"Candidate records selected:          {result['summary']['candidate_records_selected']}")
    lines.append("")

    lines.append("Rejected Record Counts")
    lines.append("-" * 100)
    for reason, count in sorted(result["rejection_counts"].items()):
        lines.append(f"{reason:<40} {count:>5}")
    lines.append("")

    lines.append("Candidate Readiness By Category")
    lines.append("-" * 100)
    lines.append(f"{'Category':<35} {'Needed':>8} {'Found':>8} {'Top Score':>10} {'Readiness':>30}")

    for row in result["category_candidate_summary"]:
        lines.append(
            f"{row['category']:<35} "
            f"{row['additional_cases_required']:>8} "
            f"{row['candidate_records_found']:>8} "
            f"{row['top_candidate_score']:>10} "
            f"{row['readiness']:>30}"
        )

    lines.append("")
    lines.append("Top Candidates By Category")
    lines.append("-" * 100)

    grouped = defaultdict(list)
    for candidate in result["selected_candidates"]:
        grouped[candidate["category"]].append(candidate)

    for category in sorted(grouped):
        lines.append("")
        lines.append(category)
        lines.append("-" * len(category))

        for candidate in grouped[category][:5]:
            lines.append(
                f"{candidate['candidate_id']} | "
                f"Score {candidate['candidate_score']} | "
                f"Patient {candidate['patient']} | "
                f"Term: {candidate['gap_term']}"
            )
            lines.append(f"Source: {candidate['source_dataset']}")
            lines.append(f"Evidence: {candidate['clinical_evidence'][:260]}")
            lines.append("")

    lines.append("Validation Result")
    lines.append("-" * 100)

    if result["status"] == "PASSED":
        lines.append("PASSED")
        lines.append("Script 139 found usable candidate records for every benchmark expansion category.")
    else:
        lines.append("REVIEW_REQUIRED")
        lines.append("Script 139 completed, but one or more categories still have too few usable candidates.")
        missing = result["summary"]["missing_candidate_categories"]
        partial = result["summary"]["partial_candidate_categories"]
        if missing:
            lines.append(f"Missing categories: {', '.join(missing)}")
        if partial:
            lines.append(f"Partial categories: {', '.join(partial)}")

    lines.append("Do not advance to Script 140 until these candidates are reviewed.")
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))

    safe_write_text(OUTPUT_REPORT, "\n".join(lines))


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        expansion_plan = load_json(EXPANSION_PLAN_PATH)
        training_records, dataset_summary = load_all_training_records()
        needed_categories = load_needed_categories(expansion_plan)

        if not needed_categories:
            raise ValueError("No categories requiring expansion were found in Script 138 output.")

        selected_candidates, rejection_counts = build_candidate_records(training_records, needed_categories)
        category_summary = summarize_by_category(selected_candidates, needed_categories)

        missing_candidate_categories = [
            row["category"]
            for row in category_summary
            if row["candidate_records_found"] == 0
        ]

        partial_candidate_categories = [
            row["category"]
            for row in category_summary
            if 0 < row["candidate_records_found"] < row["additional_cases_required"]
        ]

        status = "PASSED"
        if missing_candidate_categories or partial_candidate_categories:
            status = "REVIEW_REQUIRED"

        result = {
            "script": SCRIPT_NAME,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "status": status,
            "inputs": {
                "expansion_plan": str(EXPANSION_PLAN_PATH),
            },
            "dataset_scan_summary": dataset_summary,
            "summary": {
                "training_records_scanned_after_dedupe": len(training_records),
                "needed_category_count": len(needed_categories),
                "candidate_records_selected": len(selected_candidates),
                "missing_candidate_categories": missing_candidate_categories,
                "partial_candidate_categories": partial_candidate_categories,
            },
            "rejection_counts": rejection_counts,
            "needed_categories": needed_categories,
            "category_candidate_summary": category_summary,
            "selected_candidates": selected_candidates,
        }

        safe_write_text(OUTPUT_JSON, json.dumps(result, indent=2, ensure_ascii=False))
        write_jsonl(OUTPUT_JSONL, selected_candidates)
        write_report(result)

        print("")
        print("Benchmark Expansion Candidate Selector 139")
        print("=" * 100)
        print(f"Status: {status}")
        print(f"Training records scanned after dedupe: {len(training_records)}")
        print(f"Candidate records selected:          {len(selected_candidates)}")
        print("")
        print("Saved:")
        print(f"  {OUTPUT_JSON}")
        print(f"  {OUTPUT_JSONL}")
        print(f"  {OUTPUT_REPORT}")
        print("")
        print("Open report with:")
        print(f'notepad "{OUTPUT_REPORT}"')

    except Exception as error:
        error_message = f"{type(error).__name__}: {error}"
        details = traceback.format_exc()
        write_error_report(error_message, details)

        print("")
        print("Benchmark Expansion Candidate Selector 139")
        print("=" * 100)
        print("Status: FAILED")
        print(error_message)
        print("")
        print("Diagnostic report written to:")
        print(f"  {OUTPUT_REPORT}")
        print("")
        print("Open report with:")
        print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
