#!/usr/bin/env python3
"""
Script 129: Benchmark Execution Framework

Project:
    AI_PDF_Analyzer

Purpose:
    Execute a repeatable benchmark scoring pass over the rebuilt benchmark
    dataset produced by Script 131.

Inputs:
    analytics\\training_dataset\\benchmark_cases_131.json
    analytics\\training_dataset\\benchmark_cases_131.jsonl
    analytics\\training_dataset\\benchmark_answer_rebuild_summary_131.json

Outputs:
    analytics\\benchmark_execution\\benchmark_execution_results_129.json
    analytics\\benchmark_execution\\benchmark_execution_results_129.csv
    analytics\\benchmark_execution\\benchmark_execution_summary_129.json
    analytics\\benchmark_execution\\benchmark_execution_failures_129.csv
    analytics\\benchmark_execution\\129_benchmark_execution_framework_report.txt
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple


SCRIPT_NUMBER = "129"
SCRIPT_NAME = "Benchmark Execution Framework"

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DATASET_DIR = PROJECT_ROOT / "analytics" / "training_dataset"
EXECUTION_OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

BENCHMARK_JSON_PATH = TRAINING_DATASET_DIR / "benchmark_cases_131.json"
BENCHMARK_JSONL_PATH = TRAINING_DATASET_DIR / "benchmark_cases_131.jsonl"
BENCHMARK_REBUILD_SUMMARY_PATH = TRAINING_DATASET_DIR / "benchmark_answer_rebuild_summary_131.json"

RESULTS_JSON_PATH = EXECUTION_OUTPUT_DIR / "benchmark_execution_results_129.json"
RESULTS_CSV_PATH = EXECUTION_OUTPUT_DIR / "benchmark_execution_results_129.csv"
SUMMARY_JSON_PATH = EXECUTION_OUTPUT_DIR / "benchmark_execution_summary_129.json"
FAILURES_CSV_PATH = EXECUTION_OUTPUT_DIR / "benchmark_execution_failures_129.csv"
REPORT_TXT_PATH = EXECUTION_OUTPUT_DIR / "129_benchmark_execution_framework_report.txt"

EXPECTED_CASE_COUNT = 15

WEIGHT_EXACT_MATCH = 0.40
WEIGHT_TOKEN_OVERLAP = 0.35
WEIGHT_EVIDENCE_OVERLAP = 0.25

TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9]+(?:'[a-zA-Z0-9]+)?")


def utc_timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def ensure_output_directory() -> None:
    EXECUTION_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_json_file(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required input file was not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def read_jsonl_file(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Required input file was not found: {path}")

    records: List[Dict[str, Any]] = []

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            stripped = line.strip()
            if not stripped:
                continue

            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSONL record in {path} at line {line_number}: {exc}"
                ) from exc

            if not isinstance(parsed, dict):
                raise ValueError(
                    f"JSONL record in {path} at line {line_number} is not an object."
                )

            records.append(parsed)

    return records


def write_json_file(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, ensure_ascii=False)


def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)

    text = str(value)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_for_matching(value: Any) -> str:
    text = normalize_text(value).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def tokenize(value: Any) -> List[str]:
    text = normalize_for_matching(value)
    return TOKEN_PATTERN.findall(text)


def token_overlap_score(expected: Any, candidate: Any) -> float:
    expected_tokens = tokenize(expected)
    candidate_tokens = tokenize(candidate)

    if not expected_tokens and not candidate_tokens:
        return 0.0

    if not expected_tokens or not candidate_tokens:
        return 0.0

    expected_counter = Counter(expected_tokens)
    candidate_counter = Counter(candidate_tokens)

    overlap = 0
    for token, expected_count in expected_counter.items():
        overlap += min(expected_count, candidate_counter.get(token, 0))

    denominator = sum(expected_counter.values())

    if denominator == 0:
        return 0.0

    return round(overlap / denominator, 6)


def exact_match_score(expected: Any, candidate: Any) -> float:
    expected_normalized = normalize_for_matching(expected)
    candidate_normalized = normalize_for_matching(candidate)

    if not expected_normalized or not candidate_normalized:
        return 0.0

    return 1.0 if expected_normalized == candidate_normalized else 0.0


def weighted_score(
    exact_score: float,
    answer_overlap_score: float,
    evidence_overlap_score_value: float,
) -> float:
    score = (
        (exact_score * WEIGHT_EXACT_MATCH)
        + (answer_overlap_score * WEIGHT_TOKEN_OVERLAP)
        + (evidence_overlap_score_value * WEIGHT_EVIDENCE_OVERLAP)
    )
    return round(score, 6)


def first_present_value(record: Dict[str, Any], field_names: Iterable[str]) -> Any:
    for field_name in field_names:
        if field_name in record:
            value = record.get(field_name)
            if value is not None:
                if isinstance(value, str) and not value.strip():
                    continue
                if isinstance(value, list) and len(value) == 0:
                    continue
                if isinstance(value, dict) and len(value) == 0:
                    continue
                return value

    return None


def get_case_id(case: Dict[str, Any], index: int) -> str:
    value = first_present_value(case, ["case_id", "benchmark_case_id", "id"])
    if value is not None:
        return normalize_text(value)

    return f"benchmark_case_{index:04d}"


def get_category(case: Dict[str, Any]) -> str:
    value = first_present_value(case, ["category", "gap_category"])
    if value is not None:
        return normalize_text(value)

    return "UNSPECIFIED"


def get_clinical_context(case: Dict[str, Any]) -> str:
    value = first_present_value(case, ["clinical_context", "context"])
    return normalize_text(value)


def get_expected_answer(case: Dict[str, Any]) -> str:
    value = first_present_value(
        case,
        [
            "expected_answer",
            "gold_answer",
            "reference_answer",
            "target_answer",
            "answer",
            "ground_truth",
        ],
    )
    return normalize_text(value)


def get_candidate_answer(case: Dict[str, Any]) -> str:
    value = first_present_value(
        case,
        [
            "candidate_answer",
            "generated_answer",
            "model_answer",
            "prediction",
            "predicted_answer",
            "extracted_answer",
            "actual_answer",
            "candidate_output",
            "generated_output",
            "model_output",
            "extraction_output",
        ],
    )
    return normalize_text(value)


def get_expected_evidence(case: Dict[str, Any]) -> str:
    value = first_present_value(
        case,
        [
            "expected_evidence",
            "gold_evidence",
            "reference_evidence",
            "clinical_evidence",
            "evidence",
            "evidence_text",
        ],
    )
    return normalize_text(value)


def get_candidate_evidence(case: Dict[str, Any]) -> str:
    value = first_present_value(
        case,
        [
            "candidate_evidence",
            "generated_evidence",
            "model_evidence",
            "predicted_evidence",
            "extracted_evidence",
            "actual_evidence",
            "candidate_evidence_text",
            "generated_evidence_text",
        ],
    )
    return normalize_text(value)


def validate_loaded_cases(cases: Any) -> List[Dict[str, Any]]:
    if not isinstance(cases, list):
        raise ValueError("Benchmark JSON input must contain a list of case objects.")

    validated_cases: List[Dict[str, Any]] = []

    for index, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"Benchmark case at position {index} is not an object.")

        validated_cases.append(case)

    return validated_cases


def compare_json_and_jsonl_consistency(
    json_cases: List[Dict[str, Any]],
    jsonl_cases: List[Dict[str, Any]],
) -> Tuple[bool, List[str]]:
    issues: List[str] = []

    if len(json_cases) != len(jsonl_cases):
        issues.append(
            f"JSON case count ({len(json_cases)}) does not match JSONL case count ({len(jsonl_cases)})."
        )
        return False, issues

    json_ids = [get_case_id(case, index + 1) for index, case in enumerate(json_cases)]
    jsonl_ids = [get_case_id(case, index + 1) for index, case in enumerate(jsonl_cases)]

    if json_ids != jsonl_ids:
        issues.append("JSON and JSONL case ID ordering differs.")

    return len(issues) == 0, issues


def load_inputs() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    json_cases = validate_loaded_cases(read_json_file(BENCHMARK_JSON_PATH))
    jsonl_cases = read_jsonl_file(BENCHMARK_JSONL_PATH)

    rebuild_summary_raw = read_json_file(BENCHMARK_REBUILD_SUMMARY_PATH)
    if not isinstance(rebuild_summary_raw, dict):
        raise ValueError("Script 131 rebuild summary must be a JSON object.")

    return json_cases, jsonl_cases, rebuild_summary_raw


def score_case(case: Dict[str, Any], index: int) -> Dict[str, Any]:
    case_id = get_case_id(case, index)
    category = get_category(case)

    clinical_context = get_clinical_context(case)
    expected_answer = get_expected_answer(case)
    candidate_answer = get_candidate_answer(case)
    expected_evidence = get_expected_evidence(case)
    candidate_evidence = get_candidate_evidence(case)

    has_clinical_context = bool(clinical_context)
    has_expected_answer = bool(expected_answer)
    has_candidate_answer = bool(candidate_answer)
    has_expected_evidence = bool(expected_evidence)
    has_candidate_evidence = bool(candidate_evidence)

    exact = exact_match_score(expected_answer, candidate_answer)
    answer_overlap = token_overlap_score(expected_answer, candidate_answer)
    evidence_overlap = token_overlap_score(expected_evidence, candidate_evidence)

    final_score = weighted_score(exact, answer_overlap, evidence_overlap)

    issues: List[str] = []
    warnings: List[str] = []

    if not case_id:
        issues.append("case_id_missing_or_empty")

    if not category:
        issues.append("category_missing_or_empty")

    if not has_clinical_context:
        issues.append("clinical_context_missing_or_empty")

    if not has_expected_answer:
        issues.append("expected_answer_missing_or_empty")

    if not has_expected_evidence:
        issues.append("expected_evidence_missing_or_empty")

    if not has_candidate_answer:
        warnings.append("candidate_answer_missing_or_empty")

    if not has_candidate_evidence:
        warnings.append("candidate_evidence_missing_or_empty")

    if has_expected_answer and has_candidate_answer and final_score < 0.50:
        warnings.append("low_weighted_score")

    if issues:
        status = "FAILED"
    elif warnings:
        status = "WARNING"
    else:
        status = "PASSED"

    return {
        "case_index": index,
        "case_id": case_id,
        "category": category,
        "status": status,
        "weighted_score": final_score,
        "exact_match_score": exact,
        "answer_token_overlap_score": answer_overlap,
        "evidence_token_overlap_score": evidence_overlap,
        "has_clinical_context": has_clinical_context,
        "has_expected_answer": has_expected_answer,
        "has_candidate_answer": has_candidate_answer,
        "has_expected_evidence": has_expected_evidence,
        "has_candidate_evidence": has_candidate_evidence,
        "expected_answer_length": len(expected_answer),
        "candidate_answer_length": len(candidate_answer),
        "expected_evidence_length": len(expected_evidence),
        "candidate_evidence_length": len(candidate_evidence),
        "issues": issues,
        "warnings": warnings,
    }


def calculate_summary(
    results: List[Dict[str, Any]],
    json_jsonl_consistent: bool,
    json_jsonl_consistency_issues: List[str],
    rebuild_summary: Dict[str, Any],
) -> Dict[str, Any]:
    total_cases = len(results)
    status_counts = Counter(result["status"] for result in results)
    category_counts = Counter(result["category"] for result in results)
    scores = [float(result["weighted_score"]) for result in results]

    blocking_issues: List[str] = []

    if not json_jsonl_consistent:
        blocking_issues.extend(json_jsonl_consistency_issues)

    if total_cases == 0:
        blocking_issues.append("No benchmark cases were available for execution.")

    if total_cases != EXPECTED_CASE_COUNT:
        blocking_issues.append(
            f"Expected {EXPECTED_CASE_COUNT} benchmark cases, but loaded {total_cases}."
        )

    duplicate_ids = [
        case_id
        for case_id, count in Counter(result["case_id"] for result in results).items()
        if case_id and count > 1
    ]

    if duplicate_ids:
        blocking_issues.append(
            "Duplicate case IDs detected during execution: " + ", ".join(duplicate_ids)
        )

    failed_case_count = status_counts.get("FAILED", 0)
    if failed_case_count:
        blocking_issues.append(f"{failed_case_count} benchmark cases failed validation.")

    source_rebuild_status = rebuild_summary.get("rebuild_status")
    if source_rebuild_status != "PASSED":
        blocking_issues.append(
            f"Script 131 rebuild summary status is not PASSED: {source_rebuild_status}"
        )

    cases_with_expected_answers = sum(
        1 for result in results if result["has_expected_answer"]
    )
    cases_with_candidate_answers = sum(
        1 for result in results if result["has_candidate_answer"]
    )
    cases_with_expected_evidence = sum(
        1 for result in results if result["has_expected_evidence"]
    )
    cases_with_candidate_evidence = sum(
        1 for result in results if result["has_candidate_evidence"]
    )
    cases_with_clinical_context = sum(
        1 for result in results if result["has_clinical_context"]
    )

    if scores:
        average_score = round(sum(scores) / len(scores), 6)
        minimum_score = round(min(scores), 6)
        maximum_score = round(max(scores), 6)
    else:
        average_score = 0.0
        minimum_score = 0.0
        maximum_score = 0.0

    execution_status = "PASSED"
    if blocking_issues:
        execution_status = "FAILED"
    elif status_counts.get("WARNING", 0) > 0:
        execution_status = "PASSED_WITH_WARNINGS"

    return {
        "script_number": SCRIPT_NUMBER,
        "script_name": SCRIPT_NAME,
        "execution_timestamp_utc": utc_timestamp(),
        "execution_status": execution_status,
        "total_cases": total_cases,
        "expected_case_count": EXPECTED_CASE_COUNT,
        "json_jsonl_consistent": json_jsonl_consistent,
        "json_jsonl_consistency_issues": json_jsonl_consistency_issues,
        "blocking_issues": blocking_issues,
        "status_counts": dict(status_counts),
        "category_counts": dict(category_counts),
        "cases_with_clinical_context": cases_with_clinical_context,
        "cases_with_expected_answers": cases_with_expected_answers,
        "cases_with_candidate_answers": cases_with_candidate_answers,
        "cases_with_expected_evidence": cases_with_expected_evidence,
        "cases_with_candidate_evidence": cases_with_candidate_evidence,
        "average_weighted_score": average_score,
        "minimum_weighted_score": minimum_score,
        "maximum_weighted_score": maximum_score,
        "scoring_weights": {
            "exact_match": WEIGHT_EXACT_MATCH,
            "answer_token_overlap": WEIGHT_TOKEN_OVERLAP,
            "evidence_token_overlap": WEIGHT_EVIDENCE_OVERLAP,
        },
        "source_rebuild_status_131": source_rebuild_status,
        "input_files": {
            "benchmark_json": str(BENCHMARK_JSON_PATH),
            "benchmark_jsonl": str(BENCHMARK_JSONL_PATH),
            "benchmark_rebuild_summary_131": str(BENCHMARK_REBUILD_SUMMARY_PATH),
        },
        "output_files": {
            "results_json": str(RESULTS_JSON_PATH),
            "results_csv": str(RESULTS_CSV_PATH),
            "summary_json": str(SUMMARY_JSON_PATH),
            "failures_csv": str(FAILURES_CSV_PATH),
            "report_txt": str(REPORT_TXT_PATH),
        },
    }


def write_results_csv(path: Path, results: List[Dict[str, Any]]) -> None:
    fieldnames = [
        "case_index",
        "case_id",
        "category",
        "status",
        "weighted_score",
        "exact_match_score",
        "answer_token_overlap_score",
        "evidence_token_overlap_score",
        "has_clinical_context",
        "has_expected_answer",
        "has_candidate_answer",
        "has_expected_evidence",
        "has_candidate_evidence",
        "expected_answer_length",
        "candidate_answer_length",
        "expected_evidence_length",
        "candidate_evidence_length",
        "issues",
        "warnings",
    ]

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for result in results:
            row = dict(result)
            row["issues"] = "; ".join(result.get("issues", []))
            row["warnings"] = "; ".join(result.get("warnings", []))
            writer.writerow(row)


def write_failures_csv(path: Path, results: List[Dict[str, Any]]) -> None:
    fieldnames = [
        "case_index",
        "case_id",
        "category",
        "status",
        "weighted_score",
        "issues",
        "warnings",
    ]

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for result in results:
            if result["status"] in {"FAILED", "WARNING"}:
                writer.writerow(
                    {
                        "case_index": result["case_index"],
                        "case_id": result["case_id"],
                        "category": result["category"],
                        "status": result["status"],
                        "weighted_score": result["weighted_score"],
                        "issues": "; ".join(result.get("issues", [])),
                        "warnings": "; ".join(result.get("warnings", [])),
                    }
                )


def build_report(summary: Dict[str, Any], results: List[Dict[str, Any]]) -> str:
    lines: List[str] = []

    lines.append("Script 129 Benchmark Execution Framework Report")
    lines.append("=" * 52)
    lines.append("")
    lines.append(f"Execution timestamp UTC: {summary['execution_timestamp_utc']}")
    lines.append(f"Execution status: {summary['execution_status']}")
    lines.append(f"Source rebuild status from Script 131: {summary['source_rebuild_status_131']}")
    lines.append("")
    lines.append("Inputs")
    lines.append("-" * 6)
    lines.append(f"Benchmark JSON: {summary['input_files']['benchmark_json']}")
    lines.append(f"Benchmark JSONL: {summary['input_files']['benchmark_jsonl']}")
    lines.append(
        f"Script 131 rebuild summary: {summary['input_files']['benchmark_rebuild_summary_131']}"
    )
    lines.append("")
    lines.append("Dataset Validation")
    lines.append("-" * 18)
    lines.append(f"Total benchmark cases: {summary['total_cases']}")
    lines.append(f"Expected case count: {summary['expected_case_count']}")
    lines.append(f"JSON / JSONL consistency: {summary['json_jsonl_consistent']}")
    lines.append("")
    lines.append("Completeness Metrics")
    lines.append("-" * 20)
    lines.append(f"Cases with clinical context: {summary['cases_with_clinical_context']}")
    lines.append(f"Cases with expected answers: {summary['cases_with_expected_answers']}")
    lines.append(f"Cases with candidate answers: {summary['cases_with_candidate_answers']}")
    lines.append(f"Cases with expected evidence: {summary['cases_with_expected_evidence']}")
    lines.append(f"Cases with candidate evidence: {summary['cases_with_candidate_evidence']}")
    lines.append("")
    lines.append("Benchmark Scores")
    lines.append("-" * 16)
    lines.append(f"Average weighted score: {summary['average_weighted_score']}")
    lines.append(f"Minimum weighted score: {summary['minimum_weighted_score']}")
    lines.append(f"Maximum weighted score: {summary['maximum_weighted_score']}")
    lines.append("")
    lines.append("Status Counts")
    lines.append("-" * 13)

    for status, count in sorted(summary["status_counts"].items()):
        lines.append(f"{status}: {count}")

    lines.append("")
    lines.append("Category Counts")
    lines.append("-" * 15)

    for category, count in sorted(summary["category_counts"].items()):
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
    lines.append("Per-Case Results")
    lines.append("-" * 16)

    for result in results:
        warning_text = "; ".join(result.get("warnings", [])) or "None"
        issue_text = "; ".join(result.get("issues", [])) or "None"

        lines.append(
            f"{result['case_index']:03d} | {result['case_id']} | "
            f"{result['status']} | score={result['weighted_score']} | "
            f"category={result['category']} | issues={issue_text} | warnings={warning_text}"
        )

    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 14)
    lines.append(
        "Script 129 now consumes the rebuilt Script 131 benchmark cases. Expected answers "
        "and expected evidence are now required ground-truth fields."
    )
    lines.append(
        "Candidate answer and candidate evidence fields remain optional at this stage. "
        "If they are missing, cases receive WARNING status rather than FAILED status, "
        "because the benchmark dataset is valid but no extractor output has been attached yet."
    )

    return "\n".join(lines) + "\n"


def execute_benchmark() -> int:
    ensure_output_directory()

    json_cases, jsonl_cases, rebuild_summary = load_inputs()

    json_jsonl_consistent, json_jsonl_consistency_issues = compare_json_and_jsonl_consistency(
        json_cases=json_cases,
        jsonl_cases=jsonl_cases,
    )

    results: List[Dict[str, Any]] = []

    for index, case in enumerate(json_cases, start=1):
        results.append(score_case(case, index))

    summary = calculate_summary(
        results=results,
        json_jsonl_consistent=json_jsonl_consistent,
        json_jsonl_consistency_issues=json_jsonl_consistency_issues,
        rebuild_summary=rebuild_summary,
    )

    write_json_file(RESULTS_JSON_PATH, results)
    write_results_csv(RESULTS_CSV_PATH, results)
    write_json_file(SUMMARY_JSON_PATH, summary)
    write_failures_csv(FAILURES_CSV_PATH, results)

    report = build_report(summary, results)
    REPORT_TXT_PATH.write_text(report, encoding="utf-8")

    print("")
    print("Script 129 Benchmark Execution Framework")
    print("=" * 42)
    print(f"Status: {summary['execution_status']}")
    print(f"Benchmark cases executed: {summary['total_cases']}")
    print(f"Average weighted score: {summary['average_weighted_score']}")
    print(f"JSON / JSONL consistency: {summary['json_jsonl_consistent']}")
    print(f"Cases with expected answers: {summary['cases_with_expected_answers']}")
    print(f"Cases with candidate answers: {summary['cases_with_candidate_answers']}")
    print("")
    print("Generated artifacts:")
    print(f"- {RESULTS_JSON_PATH}")
    print(f"- {RESULTS_CSV_PATH}")
    print(f"- {SUMMARY_JSON_PATH}")
    print(f"- {FAILURES_CSV_PATH}")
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
        return execute_benchmark()
    except Exception as exc:
        print("")
        print("Script 129 failed.")
        print(f"Error: {exc}")
        print("")
        return 1


if __name__ == "__main__":
    sys.exit(main())
