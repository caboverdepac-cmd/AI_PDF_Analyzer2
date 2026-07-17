#!/usr/bin/env python3
"""
Script 130: Benchmark Score Aggregator

Project:
    AI_PDF_Analyzer

Purpose:
    Aggregate Script 129 benchmark execution results into global benchmark
    metrics, status analytics, quality metrics, category-level performance,
    and issue/warning frequency summaries.

Inputs:
    analytics\\benchmark_execution\\benchmark_execution_results_129.json
    analytics\\benchmark_execution\\benchmark_execution_summary_129.json

Outputs:
    analytics\\benchmark_execution\\benchmark_score_aggregation_130.json
    analytics\\benchmark_execution\\benchmark_score_aggregation_130.csv
    analytics\\benchmark_execution\\130_benchmark_score_aggregation_report.txt

Author:
    AI_PDF_Analyzer Project
"""

from __future__ import annotations

import csv
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


SCRIPT_NUMBER = "130"
SCRIPT_NAME = "Benchmark Score Aggregator"

PROJECT_ROOT = Path(__file__).resolve().parent.parent

BENCHMARK_EXECUTION_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

RESULTS_129_PATH = BENCHMARK_EXECUTION_DIR / "benchmark_execution_results_129.json"
SUMMARY_129_PATH = BENCHMARK_EXECUTION_DIR / "benchmark_execution_summary_129.json"

AGGREGATION_JSON_PATH = BENCHMARK_EXECUTION_DIR / "benchmark_score_aggregation_130.json"
AGGREGATION_CSV_PATH = BENCHMARK_EXECUTION_DIR / "benchmark_score_aggregation_130.csv"
REPORT_TXT_PATH = BENCHMARK_EXECUTION_DIR / "130_benchmark_score_aggregation_report.txt"

REQUIRED_RESULT_FIELDS = [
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
    "issues",
    "warnings",
]

VALID_STATUSES = {"PASSED", "WARNING", "FAILED"}


def utc_timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def read_json_file(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required input file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def write_json_file(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, ensure_ascii=False)


def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    text = str(value).replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return " ".join(text.split()).strip()


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        converted = float(value)
    except (TypeError, ValueError):
        return default

    if math.isnan(converted) or math.isinf(converted):
        return default

    return converted


def safe_bool(value: Any) -> bool:
    return bool(value)


def percentage(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0

    return round((numerator / denominator) * 100.0, 4)


def average(values: List[float]) -> float:
    if not values:
        return 0.0

    return round(sum(values) / len(values), 6)


def median(values: List[float]) -> float:
    if not values:
        return 0.0

    return round(float(statistics.median(values)), 6)


def standard_deviation(values: List[float]) -> float:
    if len(values) < 2:
        return 0.0

    return round(float(statistics.stdev(values)), 6)


def minimum(values: List[float]) -> float:
    if not values:
        return 0.0

    return round(min(values), 6)


def maximum(values: List[float]) -> float:
    if not values:
        return 0.0

    return round(max(values), 6)


def validate_results_payload(payload: Any) -> List[Dict[str, Any]]:
    if not isinstance(payload, list):
        raise ValueError("Script 129 results JSON must contain a list.")

    validated: List[Dict[str, Any]] = []

    for index, record in enumerate(payload, start=1):
        if not isinstance(record, dict):
            raise ValueError(f"Result record at position {index} is not an object.")

        validated.append(record)

    return validated


def validate_summary_payload(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Script 129 summary JSON must contain an object.")

    return payload


def score_is_valid(value: Any) -> bool:
    score = safe_float(value, default=-1.0)
    return 0.0 <= score <= 1.0


def collect_input_validation(
    results: List[Dict[str, Any]],
    summary_129: Dict[str, Any],
) -> Dict[str, Any]:
    blocking_issues: List[str] = []
    warnings: List[str] = []

    total_results = len(results)
    summary_total_cases = summary_129.get("total_cases")

    if not isinstance(summary_total_cases, int):
        blocking_issues.append("Script 129 summary is missing integer total_cases.")
    elif summary_total_cases != total_results:
        blocking_issues.append(
            f"Script 129 summary total_cases ({summary_total_cases}) does not match "
            f"results count ({total_results})."
        )

    case_ids: List[str] = []

    for record_number, result in enumerate(results, start=1):
        missing_fields = [
            field for field in REQUIRED_RESULT_FIELDS if field not in result
        ]

        if missing_fields:
            blocking_issues.append(
                f"Record {record_number} is missing required fields: "
                + ", ".join(missing_fields)
            )

        case_id = normalize_text(result.get("case_id"))
        category = normalize_text(result.get("category"))
        status = normalize_text(result.get("status"))

        if not case_id:
            blocking_issues.append(f"Record {record_number} has empty case_id.")
        else:
            case_ids.append(case_id)

        if not category:
            blocking_issues.append(f"Record {record_number} has empty category.")

        if status not in VALID_STATUSES:
            blocking_issues.append(
                f"Record {record_number} has invalid status: {status}"
            )

        for score_field in [
            "weighted_score",
            "exact_match_score",
            "answer_token_overlap_score",
            "evidence_token_overlap_score",
        ]:
            if score_field in result and not score_is_valid(result.get(score_field)):
                blocking_issues.append(
                    f"Record {record_number} has invalid {score_field}: "
                    f"{result.get(score_field)}"
                )

        if not isinstance(result.get("issues", []), list):
            blocking_issues.append(f"Record {record_number} issues field is not a list.")

        if not isinstance(result.get("warnings", []), list):
            blocking_issues.append(
                f"Record {record_number} warnings field is not a list."
            )

    duplicate_case_ids = [
        case_id for case_id, count in Counter(case_ids).items() if count > 1
    ]

    if duplicate_case_ids:
        blocking_issues.append(
            "Duplicate case IDs detected: " + ", ".join(sorted(duplicate_case_ids))
        )

    failed_records = [
        result for result in results if normalize_text(result.get("status")) == "FAILED"
    ]

    if failed_records:
        warnings.append(
            f"{len(failed_records)} benchmark records have FAILED status from Script 129."
        )

    missing_expected_answer_count = sum(
        1 for result in results if not safe_bool(result.get("has_expected_answer"))
    )

    if missing_expected_answer_count:
        warnings.append(
            f"{missing_expected_answer_count} records are missing expected answers."
        )

    missing_candidate_answer_count = sum(
        1 for result in results if not safe_bool(result.get("has_candidate_answer"))
    )

    if missing_candidate_answer_count:
        warnings.append(
            f"{missing_candidate_answer_count} records are missing candidate answers."
        )

    return {
        "total_results": total_results,
        "summary_total_cases": summary_total_cases,
        "blocking_issues": blocking_issues,
        "warnings": warnings,
        "input_validation_status": "PASSED" if not blocking_issues else "FAILED",
    }


def score_distribution(scores: List[float]) -> Dict[str, int]:
    distribution = {
        "score_0_00_to_0_24": 0,
        "score_0_25_to_0_49": 0,
        "score_0_50_to_0_74": 0,
        "score_0_75_to_0_89": 0,
        "score_0_90_to_1_00": 0,
    }

    for score in scores:
        if score < 0.25:
            distribution["score_0_00_to_0_24"] += 1
        elif score < 0.50:
            distribution["score_0_25_to_0_49"] += 1
        elif score < 0.75:
            distribution["score_0_50_to_0_74"] += 1
        elif score < 0.90:
            distribution["score_0_75_to_0_89"] += 1
        else:
            distribution["score_0_90_to_1_00"] += 1

    return distribution


def build_status_metrics(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_cases = len(results)
    status_counts = Counter(normalize_text(result.get("status")) for result in results)

    return {
        "status_counts": {
            "PASSED": status_counts.get("PASSED", 0),
            "WARNING": status_counts.get("WARNING", 0),
            "FAILED": status_counts.get("FAILED", 0),
        },
        "pass_rate_percent": percentage(status_counts.get("PASSED", 0), total_cases),
        "warning_rate_percent": percentage(status_counts.get("WARNING", 0), total_cases),
        "failure_rate_percent": percentage(status_counts.get("FAILED", 0), total_cases),
    }


def build_quality_metrics(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    weighted_scores = [safe_float(result.get("weighted_score")) for result in results]
    exact_scores = [safe_float(result.get("exact_match_score")) for result in results]
    answer_overlap_scores = [
        safe_float(result.get("answer_token_overlap_score")) for result in results
    ]
    evidence_overlap_scores = [
        safe_float(result.get("evidence_token_overlap_score")) for result in results
    ]

    return {
        "average_weighted_score": average(weighted_scores),
        "median_weighted_score": median(weighted_scores),
        "minimum_weighted_score": minimum(weighted_scores),
        "maximum_weighted_score": maximum(weighted_scores),
        "weighted_score_standard_deviation": standard_deviation(weighted_scores),
        "average_exact_match_score": average(exact_scores),
        "average_answer_token_overlap_score": average(answer_overlap_scores),
        "average_evidence_token_overlap_score": average(evidence_overlap_scores),
        "score_distribution": score_distribution(weighted_scores),
    }


def build_completeness_metrics(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_cases = len(results)

    clinical_context_count = sum(
        1 for result in results if safe_bool(result.get("has_clinical_context"))
    )
    expected_answer_count = sum(
        1 for result in results if safe_bool(result.get("has_expected_answer"))
    )
    candidate_answer_count = sum(
        1 for result in results if safe_bool(result.get("has_candidate_answer"))
    )
    expected_evidence_count = sum(
        1 for result in results if safe_bool(result.get("has_expected_evidence"))
    )
    candidate_evidence_count = sum(
        1 for result in results if safe_bool(result.get("has_candidate_evidence"))
    )

    return {
        "cases_with_clinical_context": clinical_context_count,
        "cases_with_expected_answer": expected_answer_count,
        "cases_with_candidate_answer": candidate_answer_count,
        "cases_with_expected_evidence": expected_evidence_count,
        "cases_with_candidate_evidence": candidate_evidence_count,
        "clinical_context_rate_percent": percentage(clinical_context_count, total_cases),
        "expected_answer_rate_percent": percentage(expected_answer_count, total_cases),
        "candidate_answer_rate_percent": percentage(candidate_answer_count, total_cases),
        "expected_evidence_rate_percent": percentage(expected_evidence_count, total_cases),
        "candidate_evidence_rate_percent": percentage(
            candidate_evidence_count, total_cases
        ),
    }


def build_issue_warning_frequency(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    issue_counter: Counter[str] = Counter()
    warning_counter: Counter[str] = Counter()

    for result in results:
        for issue in result.get("issues", []):
            issue_text = normalize_text(issue)
            if issue_text:
                issue_counter[issue_text] += 1

        for warning in result.get("warnings", []):
            warning_text = normalize_text(warning)
            if warning_text:
                warning_counter[warning_text] += 1

    return {
        "issue_frequency": dict(sorted(issue_counter.items())),
        "warning_frequency": dict(sorted(warning_counter.items())),
    }


def summarize_group(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_cases = len(records)
    weighted_scores = [safe_float(record.get("weighted_score")) for record in records]
    exact_scores = [safe_float(record.get("exact_match_score")) for record in records]
    answer_scores = [
        safe_float(record.get("answer_token_overlap_score")) for record in records
    ]
    evidence_scores = [
        safe_float(record.get("evidence_token_overlap_score")) for record in records
    ]

    status_counts = Counter(normalize_text(record.get("status")) for record in records)

    return {
        "case_count": total_cases,
        "average_weighted_score": average(weighted_scores),
        "median_weighted_score": median(weighted_scores),
        "minimum_weighted_score": minimum(weighted_scores),
        "maximum_weighted_score": maximum(weighted_scores),
        "weighted_score_standard_deviation": standard_deviation(weighted_scores),
        "average_exact_match_score": average(exact_scores),
        "average_answer_token_overlap_score": average(answer_scores),
        "average_evidence_token_overlap_score": average(evidence_scores),
        "passed_count": status_counts.get("PASSED", 0),
        "warning_count": status_counts.get("WARNING", 0),
        "failed_count": status_counts.get("FAILED", 0),
        "pass_rate_percent": percentage(status_counts.get("PASSED", 0), total_cases),
        "warning_rate_percent": percentage(status_counts.get("WARNING", 0), total_cases),
        "failure_rate_percent": percentage(status_counts.get("FAILED", 0), total_cases),
        "cases_with_clinical_context": sum(
            1 for record in records if safe_bool(record.get("has_clinical_context"))
        ),
        "cases_with_expected_answer": sum(
            1 for record in records if safe_bool(record.get("has_expected_answer"))
        ),
        "cases_with_candidate_answer": sum(
            1 for record in records if safe_bool(record.get("has_candidate_answer"))
        ),
        "cases_with_expected_evidence": sum(
            1 for record in records if safe_bool(record.get("has_expected_evidence"))
        ),
        "cases_with_candidate_evidence": sum(
            1 for record in records if safe_bool(record.get("has_candidate_evidence"))
        ),
    }


def build_category_metrics(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for result in results:
        category = normalize_text(result.get("category")) or "UNSPECIFIED"
        grouped[category].append(result)

    category_metrics: List[Dict[str, Any]] = []

    for category, records in grouped.items():
        summary = summarize_group(records)
        summary["category"] = category
        category_metrics.append(summary)

    category_metrics.sort(
        key=lambda item: (
            -safe_float(item.get("average_weighted_score")),
            normalize_text(item.get("category")),
        )
    )

    return category_metrics


def identify_best_category(
    category_metrics: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    if not category_metrics:
        return None

    return max(
        category_metrics,
        key=lambda item: (
            safe_float(item.get("average_weighted_score")),
            safe_float(item.get("pass_rate_percent")),
            -safe_float(item.get("failure_rate_percent")),
            int(item.get("case_count", 0)),
        ),
    )


def identify_worst_category(
    category_metrics: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    if not category_metrics:
        return None

    return min(
        category_metrics,
        key=lambda item: (
            safe_float(item.get("average_weighted_score")),
            safe_float(item.get("pass_rate_percent")),
            -safe_float(item.get("failure_rate_percent")),
            int(item.get("case_count", 0)),
        ),
    )


def build_aggregation_payload(
    results: List[Dict[str, Any]],
    summary_129: Dict[str, Any],
) -> Dict[str, Any]:
    input_validation = collect_input_validation(results, summary_129)
    status_metrics = build_status_metrics(results)
    quality_metrics = build_quality_metrics(results)
    completeness_metrics = build_completeness_metrics(results)
    frequency_metrics = build_issue_warning_frequency(results)
    category_metrics = build_category_metrics(results)

    best_category = identify_best_category(category_metrics)
    worst_category = identify_worst_category(category_metrics)

    execution_status = "PASSED"
    if input_validation["blocking_issues"]:
        execution_status = "FAILED"
    elif input_validation["warnings"]:
        execution_status = "PASSED_WITH_WARNINGS"

    return {
        "script_number": SCRIPT_NUMBER,
        "script_name": SCRIPT_NAME,
        "execution_timestamp_utc": utc_timestamp(),
        "aggregation_status": execution_status,
        "input_files": {
            "benchmark_execution_results_129": str(RESULTS_129_PATH),
            "benchmark_execution_summary_129": str(SUMMARY_129_PATH),
        },
        "output_files": {
            "benchmark_score_aggregation_130_json": str(AGGREGATION_JSON_PATH),
            "benchmark_score_aggregation_130_csv": str(AGGREGATION_CSV_PATH),
            "benchmark_score_aggregation_130_report": str(REPORT_TXT_PATH),
        },
        "input_validation": input_validation,
        "global_metrics": {
            "total_cases": len(results),
            **quality_metrics,
        },
        "status_metrics": status_metrics,
        "completeness_metrics": completeness_metrics,
        "issue_warning_frequency": frequency_metrics,
        "category_rankings": {
            "best_category": best_category,
            "worst_category": worst_category,
        },
        "category_metrics": category_metrics,
        "source_summary_129_status": summary_129.get("execution_status"),
        "source_summary_129_average_weighted_score": summary_129.get(
            "average_weighted_score"
        ),
    }


def write_category_csv(path: Path, category_metrics: List[Dict[str, Any]]) -> None:
    fieldnames = [
        "category",
        "case_count",
        "average_weighted_score",
        "median_weighted_score",
        "minimum_weighted_score",
        "maximum_weighted_score",
        "weighted_score_standard_deviation",
        "average_exact_match_score",
        "average_answer_token_overlap_score",
        "average_evidence_token_overlap_score",
        "passed_count",
        "warning_count",
        "failed_count",
        "pass_rate_percent",
        "warning_rate_percent",
        "failure_rate_percent",
        "cases_with_clinical_context",
        "cases_with_expected_answer",
        "cases_with_candidate_answer",
        "cases_with_expected_evidence",
        "cases_with_candidate_evidence",
    ]

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for record in category_metrics:
            writer.writerow({field: record.get(field, "") for field in fieldnames})


def format_category_line(category: Dict[str, Any]) -> str:
    return (
        f"{category.get('category')} | "
        f"cases={category.get('case_count')} | "
        f"avg={category.get('average_weighted_score')} | "
        f"median={category.get('median_weighted_score')} | "
        f"pass={category.get('pass_rate_percent')}% | "
        f"warn={category.get('warning_rate_percent')}% | "
        f"fail={category.get('failure_rate_percent')}%"
    )


def build_report(aggregation: Dict[str, Any]) -> str:
    lines: List[str] = []

    global_metrics = aggregation["global_metrics"]
    status_metrics = aggregation["status_metrics"]
    completeness_metrics = aggregation["completeness_metrics"]
    input_validation = aggregation["input_validation"]
    issue_warning_frequency = aggregation["issue_warning_frequency"]
    category_metrics = aggregation["category_metrics"]
    rankings = aggregation["category_rankings"]

    lines.append("Script 130 Benchmark Score Aggregation Report")
    lines.append("=" * 48)
    lines.append("")
    lines.append(f"Execution timestamp UTC: {aggregation['execution_timestamp_utc']}")
    lines.append(f"Aggregation status: {aggregation['aggregation_status']}")
    lines.append("")
    lines.append("Input Files")
    lines.append("-" * 11)
    lines.append(
        f"Script 129 results: {aggregation['input_files']['benchmark_execution_results_129']}"
    )
    lines.append(
        f"Script 129 summary: {aggregation['input_files']['benchmark_execution_summary_129']}"
    )
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 12)
    lines.append(
        f"Aggregation JSON: {aggregation['output_files']['benchmark_score_aggregation_130_json']}"
    )
    lines.append(
        f"Aggregation CSV: {aggregation['output_files']['benchmark_score_aggregation_130_csv']}"
    )
    lines.append(
        f"Report TXT: {aggregation['output_files']['benchmark_score_aggregation_130_report']}"
    )
    lines.append("")
    lines.append("Input Validation")
    lines.append("-" * 16)
    lines.append(f"Validation status: {input_validation['input_validation_status']}")
    lines.append(f"Results count: {input_validation['total_results']}")
    lines.append(f"Summary total cases: {input_validation['summary_total_cases']}")
    lines.append("")
    lines.append("Global Metrics")
    lines.append("-" * 14)
    lines.append(f"Total cases: {global_metrics['total_cases']}")
    lines.append(f"Average weighted score: {global_metrics['average_weighted_score']}")
    lines.append(f"Median weighted score: {global_metrics['median_weighted_score']}")
    lines.append(f"Minimum weighted score: {global_metrics['minimum_weighted_score']}")
    lines.append(f"Maximum weighted score: {global_metrics['maximum_weighted_score']}")
    lines.append(
        "Weighted score standard deviation: "
        f"{global_metrics['weighted_score_standard_deviation']}"
    )
    lines.append("")
    lines.append("Quality Metrics")
    lines.append("-" * 15)
    lines.append(f"Average exact match: {global_metrics['average_exact_match_score']}")
    lines.append(
        "Average answer token overlap: "
        f"{global_metrics['average_answer_token_overlap_score']}"
    )
    lines.append(
        "Average evidence token overlap: "
        f"{global_metrics['average_evidence_token_overlap_score']}"
    )
    lines.append("")
    lines.append("Status Metrics")
    lines.append("-" * 14)
    lines.append(f"PASSED count: {status_metrics['status_counts']['PASSED']}")
    lines.append(f"WARNING count: {status_metrics['status_counts']['WARNING']}")
    lines.append(f"FAILED count: {status_metrics['status_counts']['FAILED']}")
    lines.append(f"Pass rate: {status_metrics['pass_rate_percent']}%")
    lines.append(f"Warning rate: {status_metrics['warning_rate_percent']}%")
    lines.append(f"Failure rate: {status_metrics['failure_rate_percent']}%")
    lines.append("")
    lines.append("Completeness Metrics")
    lines.append("-" * 20)
    lines.append(
        f"Clinical context rate: {completeness_metrics['clinical_context_rate_percent']}%"
    )
    lines.append(
        f"Expected answer rate: {completeness_metrics['expected_answer_rate_percent']}%"
    )
    lines.append(
        f"Candidate answer rate: {completeness_metrics['candidate_answer_rate_percent']}%"
    )
    lines.append(
        f"Expected evidence rate: {completeness_metrics['expected_evidence_rate_percent']}%"
    )
    lines.append(
        f"Candidate evidence rate: {completeness_metrics['candidate_evidence_rate_percent']}%"
    )
    lines.append("")
    lines.append("Score Distribution")
    lines.append("-" * 18)

    for bucket, count in global_metrics["score_distribution"].items():
        lines.append(f"{bucket}: {count}")

    lines.append("")
    lines.append("Category Rankings")
    lines.append("-" * 17)

    if rankings["best_category"]:
        lines.append("Best category:")
        lines.append(format_category_line(rankings["best_category"]))
    else:
        lines.append("Best category: None")

    lines.append("")

    if rankings["worst_category"]:
        lines.append("Worst category:")
        lines.append(format_category_line(rankings["worst_category"]))
    else:
        lines.append("Worst category: None")

    lines.append("")
    lines.append("Category Analytics")
    lines.append("-" * 18)

    if category_metrics:
        for category in category_metrics:
            lines.append(format_category_line(category))
    else:
        lines.append("No category metrics available.")

    lines.append("")
    lines.append("Issue Frequency")
    lines.append("-" * 15)

    if issue_warning_frequency["issue_frequency"]:
        for issue, count in issue_warning_frequency["issue_frequency"].items():
            lines.append(f"{issue}: {count}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Warning Frequency")
    lines.append("-" * 17)

    if issue_warning_frequency["warning_frequency"]:
        for warning, count in issue_warning_frequency["warning_frequency"].items():
            lines.append(f"{warning}: {count}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Blocking Issues")
    lines.append("-" * 15)

    if input_validation["blocking_issues"]:
        for issue in input_validation["blocking_issues"]:
            lines.append(f"- {issue}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Warnings")
    lines.append("-" * 8)

    if input_validation["warnings"]:
        for warning in input_validation["warnings"]:
            lines.append(f"- {warning}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 14)
    lines.append(
        "Script 130 aggregates Script 129 per-case benchmark results into benchmark "
        "analytics. Because the current benchmark cases contain missing expected and "
        "candidate answer fields, status-based metrics are more reliable than weighted "
        "score alone at this stage."
    )
    lines.append(
        "The issue and warning frequency sections should guide the next correction or "
        "failure-discovery stage."
    )

    return "\n".join(lines) + "\n"


def execute_aggregation() -> int:
    results_payload = read_json_file(RESULTS_129_PATH)
    summary_payload = read_json_file(SUMMARY_129_PATH)

    results = validate_results_payload(results_payload)
    summary_129 = validate_summary_payload(summary_payload)

    aggregation = build_aggregation_payload(results, summary_129)

    write_json_file(AGGREGATION_JSON_PATH, aggregation)
    write_category_csv(AGGREGATION_CSV_PATH, aggregation["category_metrics"])

    report = build_report(aggregation)
    REPORT_TXT_PATH.write_text(report, encoding="utf-8")

    print("")
    print("Script 130 Benchmark Score Aggregator")
    print("=" * 40)
    print(f"Status: {aggregation['aggregation_status']}")
    print(f"Total cases: {aggregation['global_metrics']['total_cases']}")
    print(
        "Average weighted score: "
        f"{aggregation['global_metrics']['average_weighted_score']}"
    )
    print(f"Pass rate: {aggregation['status_metrics']['pass_rate_percent']}%")
    print(f"Failure rate: {aggregation['status_metrics']['failure_rate_percent']}%")

    best_category = aggregation["category_rankings"]["best_category"]
    worst_category = aggregation["category_rankings"]["worst_category"]

    if best_category:
        print(f"Best category: {best_category['category']}")

    if worst_category:
        print(f"Worst category: {worst_category['category']}")

    print("")
    print("Generated artifacts:")
    print(f"- {AGGREGATION_JSON_PATH}")
    print(f"- {AGGREGATION_CSV_PATH}")
    print(f"- {REPORT_TXT_PATH}")
    print("")

    if aggregation["input_validation"]["blocking_issues"]:
        print("Blocking issues:")
        for issue in aggregation["input_validation"]["blocking_issues"]:
            print(f"- {issue}")
        print("")
        return 1

    if aggregation["input_validation"]["warnings"]:
        print("Warnings:")
        for warning in aggregation["input_validation"]["warnings"]:
            print(f"- {warning}")
        print("")

    return 0


def main() -> int:
    try:
        return execute_aggregation()
    except Exception as exc:
        print("")
        print("Script 130 failed.")
        print(f"Error: {exc}")
        print("")
        return 1


if __name__ == "__main__":
    sys.exit(main())
