#!/usr/bin/env python3
"""
Script 131: Benchmark Answer Field Rebuilder

Project:
    AI_PDF_Analyzer

Purpose:
    Rebuild missing expected_answer fields in benchmark cases created by
    Script 127. This script derives expected answers from clinical_evidence,
    gap_category, gap_term, and expected_decision without inventing new
    clinical facts.

Inputs:
    analytics\\training_dataset\\benchmark_cases_127.json
    analytics\\training_dataset\\benchmark_cases_127.jsonl

Outputs:
    analytics\\training_dataset\\benchmark_cases_131.json
    analytics\\training_dataset\\benchmark_cases_131.jsonl
    analytics\\training_dataset\\benchmark_answer_rebuild_summary_131.json
    analytics\\training_dataset\\131_benchmark_answer_field_rebuilder_report.txt
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SCRIPT_NUMBER = "131"
SCRIPT_NAME = "Benchmark Answer Field Rebuilder"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRAINING_DATASET_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

INPUT_JSON_PATH = TRAINING_DATASET_DIR / "benchmark_cases_127.json"
INPUT_JSONL_PATH = TRAINING_DATASET_DIR / "benchmark_cases_127.jsonl"

OUTPUT_JSON_PATH = TRAINING_DATASET_DIR / "benchmark_cases_131.json"
OUTPUT_JSONL_PATH = TRAINING_DATASET_DIR / "benchmark_cases_131.jsonl"
SUMMARY_JSON_PATH = TRAINING_DATASET_DIR / "benchmark_answer_rebuild_summary_131.json"
REPORT_TXT_PATH = TRAINING_DATASET_DIR / "131_benchmark_answer_field_rebuilder_report.txt"

PLACEHOLDER_CONTEXT_VALUES = {
    "confirmed_training_examples.json",
    "reviewed_training_examples.json",
    "clean_precision_training_examples.json",
    "training_examples.json",
    "unknown",
    "none",
    "null",
    "",
}


def utc_timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def read_json_file(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required input file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def read_jsonl_file(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Required input file not found: {path}")

    records: List[Dict[str, Any]] = []

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            stripped = line.strip()
            if not stripped:
                continue

            parsed = json.loads(stripped)
            if not isinstance(parsed, dict):
                raise ValueError(f"JSONL line {line_number} is not an object.")

            records.append(parsed)

    return records


def write_json_file(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, ensure_ascii=False)


def write_jsonl_file(path: Path, records: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    text = str(value)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def clean_spacing(text: str) -> str:
    text = normalize_text(text)
    text = text.replace("tofollow", "to follow")
    text = text.replace("|Follow", "| Follow")
    text = text.replace("infectiousdisease", "infectious disease")
    text = text.replace("hassince", "has since")
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    text = re.sub(r"([.;:])(?=[A-Z])", r"\1 ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def validate_input_cases(payload: Any) -> List[Dict[str, Any]]:
    if not isinstance(payload, list):
        raise ValueError("Input benchmark JSON must contain a list.")

    validated: List[Dict[str, Any]] = []

    for index, case in enumerate(payload, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"Benchmark case at position {index} is not an object.")

        validated.append(case)

    return validated


def split_evidence_into_segments(evidence: str) -> List[str]:
    evidence = clean_spacing(evidence)

    if not evidence:
        return []

    separators = [
        r"\s+-\s+",
        r"\s+\|\s+",
        r"(?<=[.;])\s+",
    ]

    segments = [evidence]

    for separator in separators:
        next_segments: List[str] = []
        for segment in segments:
            next_segments.extend(re.split(separator, segment))
        segments = next_segments

    cleaned_segments: List[str] = []

    for segment in segments:
        segment = clean_spacing(segment)
        segment = re.sub(r"^(Others Notes:\s*)", "", segment, flags=re.IGNORECASE)
        segment = re.sub(r"^(Plan Summary\s*)", "", segment, flags=re.IGNORECASE)
        segment = segment.strip(" -:;")

        if segment:
            cleaned_segments.append(segment)

    return cleaned_segments


def find_relevant_segments(evidence: str, gap_term: str) -> List[str]:
    segments = split_evidence_into_segments(evidence)

    if not segments:
        return []

    normalized_gap_term = normalize_text(gap_term).lower()

    if not normalized_gap_term:
        return segments[:2]

    direct_matches = [
        segment for segment in segments if normalized_gap_term in segment.lower()
    ]

    if direct_matches:
        return direct_matches

    gap_tokens = [
        token
        for token in re.findall(r"[a-zA-Z0-9]+", normalized_gap_term)
        if len(token) >= 3
    ]

    token_matches: List[str] = []

    for segment in segments:
        segment_lower = segment.lower()
        if any(token in segment_lower for token in gap_tokens):
            token_matches.append(segment)

    if token_matches:
        return token_matches

    return segments[:2]


def category_answer_prefix(gap_category: str) -> str:
    category = normalize_text(gap_category).upper()

    mapping = {
        "FOLLOWUP_DECISION": "Expected follow-up extraction",
        "MEDICATION_MANAGEMENT": "Expected medication-management extraction",
        "DIAGNOSIS": "Expected diagnosis extraction",
        "TEST_ORDERING": "Expected test-ordering extraction",
        "PROCEDURE": "Expected procedure extraction",
        "CHRONIC_ILLNESS": "Expected chronic-illness extraction",
        "REFERRAL": "Expected referral extraction",
        "COUNSELING": "Expected counseling extraction",
    }

    return mapping.get(category, "Expected clinical extraction")


def build_expected_answer_from_evidence(case: Dict[str, Any]) -> Tuple[str, str]:
    existing_answer = normalize_text(
        case.get("expected_answer")
        or case.get("gold_answer")
        or case.get("reference_answer")
        or case.get("answer")
        or case.get("ground_truth")
    )

    if existing_answer:
        return existing_answer, "reused_existing_answer"

    clinical_evidence = clean_spacing(case.get("clinical_evidence"))
    gap_category = normalize_text(case.get("gap_category") or case.get("category"))
    gap_term = normalize_text(case.get("gap_term"))
    expected_decision = normalize_text(case.get("expected_decision"))

    if not clinical_evidence:
        return "", "failed_missing_clinical_evidence"

    relevant_segments = find_relevant_segments(clinical_evidence, gap_term)

    if not relevant_segments:
        return "", "failed_no_relevant_evidence_segment"

    evidence_answer = " ".join(relevant_segments)
    evidence_answer = clean_spacing(evidence_answer)

    prefix = category_answer_prefix(gap_category)

    answer_parts = [f"{prefix}: {evidence_answer}"]

    if gap_term:
        answer_parts.append(f"Target term: {gap_term}.")

    if expected_decision:
        answer_parts.append(f"Benchmark decision: {expected_decision}.")

    expected_answer = " ".join(answer_parts)
    expected_answer = clean_spacing(expected_answer)

    return expected_answer, "rebuilt_from_clinical_evidence"


def clinical_context_is_placeholder(value: Any) -> bool:
    text = normalize_text(value)
    return text.lower() in PLACEHOLDER_CONTEXT_VALUES


def rebuild_case(case: Dict[str, Any], index: int) -> Dict[str, Any]:
    rebuilt = dict(case)

    expected_answer, rebuild_method = build_expected_answer_from_evidence(case)

    rebuilt["expected_answer"] = expected_answer
    rebuilt["expected_evidence"] = clean_spacing(
        case.get("expected_evidence") or case.get("clinical_evidence")
    )
    rebuilt["category"] = normalize_text(case.get("category") or case.get("gap_category"))

    original_context = normalize_text(case.get("clinical_context"))

    if clinical_context_is_placeholder(original_context):
        rebuilt["clinical_context"] = clean_spacing(case.get("clinical_evidence"))
        context_method = "replaced_placeholder_with_clinical_evidence"
    else:
        rebuilt["clinical_context"] = clean_spacing(original_context)
        context_method = "preserved_existing_clinical_context"

    metadata = dict(rebuilt.get("benchmark_metadata") or {})
    metadata["answer_rebuilder_script"] = "131_benchmark_answer_field_rebuilder.py"
    metadata["answer_rebuilder_stage"] = SCRIPT_NAME
    metadata["answer_rebuild_method"] = rebuild_method
    metadata["context_rebuild_method"] = context_method
    metadata["answer_rebuilt_at"] = utc_timestamp()

    rebuilt["benchmark_metadata"] = metadata

    validation_issues: List[str] = []

    if not normalize_text(rebuilt.get("case_id")):
        validation_issues.append("missing_case_id")

    if not normalize_text(rebuilt.get("category")):
        validation_issues.append("missing_category")

    if not normalize_text(rebuilt.get("clinical_context")):
        validation_issues.append("missing_clinical_context")

    if not normalize_text(rebuilt.get("expected_evidence")):
        validation_issues.append("missing_expected_evidence")

    if not normalize_text(rebuilt.get("expected_answer")):
        validation_issues.append("missing_expected_answer")

    rebuilt["answer_rebuild_validation"] = {
        "case_index": index,
        "rebuild_method": rebuild_method,
        "context_method": context_method,
        "validation_status": "PASSED" if not validation_issues else "FAILED",
        "validation_issues": validation_issues,
    }

    return rebuilt


def compare_json_jsonl_cases(
    json_cases: List[Dict[str, Any]],
    jsonl_cases: List[Dict[str, Any]],
) -> List[str]:
    issues: List[str] = []

    if len(json_cases) != len(jsonl_cases):
        issues.append(
            f"JSON case count {len(json_cases)} does not match JSONL case count {len(jsonl_cases)}."
        )
        return issues

    json_ids = [normalize_text(case.get("case_id")) for case in json_cases]
    jsonl_ids = [normalize_text(case.get("case_id")) for case in jsonl_cases]

    if json_ids != jsonl_ids:
        issues.append("JSON and JSONL case IDs do not match in order.")

    return issues


def build_summary(
    original_cases: List[Dict[str, Any]],
    rebuilt_cases: List[Dict[str, Any]],
    json_jsonl_issues: List[str],
) -> Dict[str, Any]:
    total_cases = len(rebuilt_cases)

    rebuild_methods = Counter(
        case["answer_rebuild_validation"]["rebuild_method"] for case in rebuilt_cases
    )

    context_methods = Counter(
        case["answer_rebuild_validation"]["context_method"] for case in rebuilt_cases
    )

    validation_statuses = Counter(
        case["answer_rebuild_validation"]["validation_status"] for case in rebuilt_cases
    )

    category_counts = Counter(
        normalize_text(case.get("category")) or "UNSPECIFIED" for case in rebuilt_cases
    )

    missing_expected_answer_count = sum(
        1 for case in rebuilt_cases if not normalize_text(case.get("expected_answer"))
    )

    missing_expected_evidence_count = sum(
        1 for case in rebuilt_cases if not normalize_text(case.get("expected_evidence"))
    )

    missing_clinical_context_count = sum(
        1 for case in rebuilt_cases if not normalize_text(case.get("clinical_context"))
    )

    blocking_issues: List[str] = []

    if json_jsonl_issues:
        blocking_issues.extend(json_jsonl_issues)

    if missing_expected_answer_count:
        blocking_issues.append(
            f"{missing_expected_answer_count} rebuilt cases are missing expected_answer."
        )

    if missing_expected_evidence_count:
        blocking_issues.append(
            f"{missing_expected_evidence_count} rebuilt cases are missing expected_evidence."
        )

    if missing_clinical_context_count:
        blocking_issues.append(
            f"{missing_clinical_context_count} rebuilt cases are missing clinical_context."
        )

    failed_validation_count = validation_statuses.get("FAILED", 0)

    if failed_validation_count:
        blocking_issues.append(
            f"{failed_validation_count} rebuilt cases failed validation."
        )

    duplicate_case_ids = [
        case_id
        for case_id, count in Counter(
            normalize_text(case.get("case_id")) for case in rebuilt_cases
        ).items()
        if case_id and count > 1
    ]

    if duplicate_case_ids:
        blocking_issues.append(
            "Duplicate case IDs found: " + ", ".join(sorted(duplicate_case_ids))
        )

    return {
        "script_number": SCRIPT_NUMBER,
        "script_name": SCRIPT_NAME,
        "execution_timestamp_utc": utc_timestamp(),
        "rebuild_status": "PASSED" if not blocking_issues else "FAILED",
        "total_original_cases": len(original_cases),
        "total_rebuilt_cases": total_cases,
        "json_jsonl_consistency_issues": json_jsonl_issues,
        "blocking_issues": blocking_issues,
        "missing_expected_answer_count": missing_expected_answer_count,
        "missing_expected_evidence_count": missing_expected_evidence_count,
        "missing_clinical_context_count": missing_clinical_context_count,
        "rebuild_method_counts": dict(sorted(rebuild_methods.items())),
        "context_method_counts": dict(sorted(context_methods.items())),
        "validation_status_counts": dict(sorted(validation_statuses.items())),
        "category_counts": dict(sorted(category_counts.items())),
        "input_files": {
            "benchmark_cases_127_json": str(INPUT_JSON_PATH),
            "benchmark_cases_127_jsonl": str(INPUT_JSONL_PATH),
        },
        "output_files": {
            "benchmark_cases_131_json": str(OUTPUT_JSON_PATH),
            "benchmark_cases_131_jsonl": str(OUTPUT_JSONL_PATH),
            "summary_json": str(SUMMARY_JSON_PATH),
            "report_txt": str(REPORT_TXT_PATH),
        },
    }


def build_report(summary: Dict[str, Any], rebuilt_cases: List[Dict[str, Any]]) -> str:
    lines: List[str] = []

    lines.append("Script 131 Benchmark Answer Field Rebuilder Report")
    lines.append("=" * 55)
    lines.append("")
    lines.append(f"Execution timestamp UTC: {summary['execution_timestamp_utc']}")
    lines.append(f"Rebuild status: {summary['rebuild_status']}")
    lines.append("")
    lines.append("Input Files")
    lines.append("-" * 11)
    lines.append(f"Benchmark JSON: {summary['input_files']['benchmark_cases_127_json']}")
    lines.append(f"Benchmark JSONL: {summary['input_files']['benchmark_cases_127_jsonl']}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 12)
    lines.append(f"Rebuilt JSON: {summary['output_files']['benchmark_cases_131_json']}")
    lines.append(f"Rebuilt JSONL: {summary['output_files']['benchmark_cases_131_jsonl']}")
    lines.append(f"Summary JSON: {summary['output_files']['summary_json']}")
    lines.append(f"Report TXT: {summary['output_files']['report_txt']}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 7)
    lines.append(f"Original cases: {summary['total_original_cases']}")
    lines.append(f"Rebuilt cases: {summary['total_rebuilt_cases']}")
    lines.append(f"Missing expected_answer: {summary['missing_expected_answer_count']}")
    lines.append(f"Missing expected_evidence: {summary['missing_expected_evidence_count']}")
    lines.append(f"Missing clinical_context: {summary['missing_clinical_context_count']}")
    lines.append("")
    lines.append("Rebuild Methods")
    lines.append("-" * 15)

    for method, count in summary["rebuild_method_counts"].items():
        lines.append(f"{method}: {count}")

    lines.append("")
    lines.append("Context Methods")
    lines.append("-" * 15)

    for method, count in summary["context_method_counts"].items():
        lines.append(f"{method}: {count}")

    lines.append("")
    lines.append("Category Counts")
    lines.append("-" * 15)

    for category, count in summary["category_counts"].items():
        lines.append(f"{category}: {count}")

    lines.append("")
    lines.append("Blocking Issues")
    lines.append("-" * 15)

    if summary["blocking_issues"]:
        for issue in summary["blocking_issues"]:
            lines.append(f"- {issue}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("JSON / JSONL Consistency Issues")
    lines.append("-" * 31)

    if summary["json_jsonl_consistency_issues"]:
        for issue in summary["json_jsonl_consistency_issues"]:
            lines.append(f"- {issue}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Per-Case Rebuild Results")
    lines.append("-" * 24)

    for case in rebuilt_cases:
        validation = case.get("answer_rebuild_validation", {})
        lines.append(
            f"{validation.get('case_index'):03d} | "
            f"{case.get('case_id')} | "
            f"{case.get('category')} | "
            f"{validation.get('validation_status')} | "
            f"{validation.get('rebuild_method')} | "
            f"{validation.get('context_method')}"
        )

    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 14)
    lines.append(
        "Script 131 creates expected_answer fields from existing benchmark evidence. "
        "It does not invent clinical facts. The rebuilt expected_answer is evidence-derived "
        "and intended to allow Scripts 129 and 130 to produce meaningful answer-level metrics."
    )
    lines.append(
        "After validating Script 131, the next step is to update or adapt Script 129 "
        "to consume benchmark_cases_131.json instead of benchmark_cases_127.json."
    )

    return "\n".join(lines) + "\n"


def execute_rebuild() -> int:
    raw_json_cases = read_json_file(INPUT_JSON_PATH)
    json_cases = validate_input_cases(raw_json_cases)
    jsonl_cases = read_jsonl_file(INPUT_JSONL_PATH)

    json_jsonl_issues = compare_json_jsonl_cases(json_cases, jsonl_cases)

    rebuilt_cases: List[Dict[str, Any]] = []

    for index, case in enumerate(json_cases, start=1):
        rebuilt_cases.append(rebuild_case(case, index))

    summary = build_summary(json_cases, rebuilt_cases, json_jsonl_issues)

    write_json_file(OUTPUT_JSON_PATH, rebuilt_cases)
    write_jsonl_file(OUTPUT_JSONL_PATH, rebuilt_cases)
    write_json_file(SUMMARY_JSON_PATH, summary)

    report = build_report(summary, rebuilt_cases)
    REPORT_TXT_PATH.write_text(report, encoding="utf-8")

    print("")
    print("Script 131 Benchmark Answer Field Rebuilder")
    print("=" * 45)
    print(f"Status: {summary['rebuild_status']}")
    print(f"Original cases: {summary['total_original_cases']}")
    print(f"Rebuilt cases: {summary['total_rebuilt_cases']}")
    print(f"Missing expected_answer: {summary['missing_expected_answer_count']}")
    print(f"Missing expected_evidence: {summary['missing_expected_evidence_count']}")
    print(f"Missing clinical_context: {summary['missing_clinical_context_count']}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON_PATH}")
    print(f"- {OUTPUT_JSONL_PATH}")
    print(f"- {SUMMARY_JSON_PATH}")
    print(f"- {REPORT_TXT_PATH}")
    print("")

    if summary["blocking_issues"]:
        print("Blocking issues:")
        for issue in summary["blocking_issues"]:
            print(f"- {issue}")
        print("")
        return 1

    return 0


def main() -> int:
    try:
        return execute_rebuild()
    except Exception as exc:
        print("")
        print("Script 131 failed.")
        print(f"Error: {exc}")
        print("")
        return 1


if __name__ == "__main__":
    sys.exit(main())
