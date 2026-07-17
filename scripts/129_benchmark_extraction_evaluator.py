import csv
import json
import re
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRAINING_DATASET_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

BENCHMARK_CASES_JSON = TRAINING_DATASET_DIR / "benchmark_cases_127.json"

CANDIDATE_RESULTS_INPUT = TRAINING_DATASET_DIR / "benchmark_candidate_results_129_input.jsonl"
CANDIDATE_RESULTS_TEMPLATE = TRAINING_DATASET_DIR / "benchmark_candidate_results_129_template.jsonl"

OUTPUT_JSON = TRAINING_DATASET_DIR / "benchmark_evaluation_129.json"
OUTPUT_CSV = TRAINING_DATASET_DIR / "benchmark_evaluation_129.csv"
OUTPUT_REPORT = TRAINING_DATASET_DIR / "129_benchmark_extraction_evaluator_report.txt"


PASS_SIMILARITY_THRESHOLD = 0.75


def load_json_list(path):
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(f"Expected JSON list in {path}")

    return data


def load_jsonl(path):
    records = []

    if not path.exists():
        return records

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            stripped = line.strip()

            if not stripped:
                continue

            try:
                records.append(json.loads(stripped))
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSONL in {path} at line {line_number}: {exc}"
                ) from exc

    return records


def normalize_text(value):
    if value is None:
        return ""

    text = str(value).lower().strip()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^a-z0-9\s]", "", text)

    return text.strip()


def token_set(value):
    normalized = normalize_text(value)

    if not normalized:
        return set()

    return set(normalized.split())


def similarity_score(expected, actual):
    expected_norm = normalize_text(expected)
    actual_norm = normalize_text(actual)

    if not expected_norm and not actual_norm:
        return 1.0

    if not expected_norm or not actual_norm:
        return 0.0

    return round(SequenceMatcher(None, expected_norm, actual_norm).ratio(), 4)


def token_overlap_score(expected, actual):
    expected_tokens = token_set(expected)
    actual_tokens = token_set(actual)

    if not expected_tokens and not actual_tokens:
        return 1.0

    if not expected_tokens or not actual_tokens:
        return 0.0

    overlap = expected_tokens.intersection(actual_tokens)
    union = expected_tokens.union(actual_tokens)

    return round(len(overlap) / len(union), 4)


def exact_match(expected, actual):
    return normalize_text(expected) == normalize_text(actual)


def write_candidate_template(benchmark_cases):
    CANDIDATE_RESULTS_TEMPLATE.parent.mkdir(parents=True, exist_ok=True)

    with CANDIDATE_RESULTS_TEMPLATE.open("w", encoding="utf-8") as file:
        for case in benchmark_cases:
            template_record = {
                "case_id": case.get("case_id", ""),
                "predicted_gap_category": "",
                "predicted_gap_term": "",
                "predicted_clinical_evidence": "",
                "predicted_decision": "",
                "extractor_notes": "",
            }

            file.write(json.dumps(template_record, ensure_ascii=False) + "\n")


def index_candidate_results(candidate_records):
    indexed = {}
    duplicates = []

    for record in candidate_records:
        case_id = str(record.get("case_id", "")).strip()

        if not case_id:
            continue

        if case_id in indexed:
            duplicates.append(case_id)

        indexed[case_id] = record

    return indexed, sorted(set(duplicates))


def evaluate_case(benchmark_case, candidate_record):
    case_id = benchmark_case.get("case_id", "")

    if candidate_record is None:
        return {
            "case_id": case_id,
            "patient": benchmark_case.get("patient", ""),
            "gap_category": benchmark_case.get("gap_category", ""),
            "expected_gap_term": benchmark_case.get("gap_term", ""),
            "expected_decision": benchmark_case.get("expected_decision", ""),
            "candidate_found": False,
            "category_match": False,
            "term_exact_match": False,
            "decision_match": False,
            "evidence_exact_match": False,
            "evidence_similarity": 0.0,
            "evidence_token_overlap": 0.0,
            "overall_pass": False,
            "failure_reason": "No candidate result found for case_id.",
        }

    expected_category = benchmark_case.get("gap_category", "")
    actual_category = candidate_record.get("predicted_gap_category", "")

    expected_term = benchmark_case.get("gap_term", "")
    actual_term = candidate_record.get("predicted_gap_term", "")

    expected_decision = benchmark_case.get("expected_decision", "")
    actual_decision = candidate_record.get("predicted_decision", "")

    expected_evidence = benchmark_case.get("clinical_evidence", "")
    actual_evidence = candidate_record.get("predicted_clinical_evidence", "")

    category_match = exact_match(expected_category, actual_category)
    term_exact = exact_match(expected_term, actual_term)
    decision_match = exact_match(expected_decision, actual_decision)
    evidence_exact = exact_match(expected_evidence, actual_evidence)

    evidence_similarity = similarity_score(expected_evidence, actual_evidence)
    evidence_token_overlap = token_overlap_score(expected_evidence, actual_evidence)

    evidence_pass = (
        evidence_exact
        or evidence_similarity >= PASS_SIMILARITY_THRESHOLD
        or evidence_token_overlap >= PASS_SIMILARITY_THRESHOLD
    )

    overall_pass = category_match and decision_match and evidence_pass

    failure_reasons = []

    if not category_match:
        failure_reasons.append("Category mismatch")

    if not decision_match:
        failure_reasons.append("Decision mismatch")

    if not evidence_pass:
        failure_reasons.append("Evidence similarity below threshold")

    if not actual_evidence:
        failure_reasons.append("No predicted clinical evidence")

    return {
        "case_id": case_id,
        "patient": benchmark_case.get("patient", ""),
        "gap_category": expected_category,
        "expected_gap_term": expected_term,
        "predicted_gap_category": actual_category,
        "predicted_gap_term": actual_term,
        "expected_decision": expected_decision,
        "predicted_decision": actual_decision,
        "candidate_found": True,
        "category_match": category_match,
        "term_exact_match": term_exact,
        "decision_match": decision_match,
        "evidence_exact_match": evidence_exact,
        "evidence_similarity": evidence_similarity,
        "evidence_token_overlap": evidence_token_overlap,
        "overall_pass": overall_pass,
        "failure_reason": "; ".join(failure_reasons) if failure_reasons else "PASS",
    }


def calculate_summary(evaluations, duplicate_candidate_case_ids):
    total_cases = len(evaluations)
    candidate_found = sum(1 for item in evaluations if item["candidate_found"])
    overall_passes = sum(1 for item in evaluations if item["overall_pass"])

    category_matches = sum(1 for item in evaluations if item["category_match"])
    decision_matches = sum(1 for item in evaluations if item["decision_match"])
    evidence_exact_matches = sum(1 for item in evaluations if item["evidence_exact_match"])

    similarity_scores = [item["evidence_similarity"] for item in evaluations]
    token_overlap_scores = [item["evidence_token_overlap"] for item in evaluations]

    category_distribution = Counter(item["gap_category"] for item in evaluations)
    pass_by_category = Counter(
        item["gap_category"] for item in evaluations if item["overall_pass"]
    )

    category_metrics = {}

    for category, count in sorted(category_distribution.items()):
        passed = pass_by_category.get(category, 0)

        category_metrics[category] = {
            "case_count": count,
            "passed": passed,
            "failed": count - passed,
            "pass_rate": round((passed / count) * 100, 2) if count else 0,
        }

    return {
        "total_cases": total_cases,
        "candidate_results_found": candidate_found,
        "candidate_results_missing": total_cases - candidate_found,
        "overall_passes": overall_passes,
        "overall_failures": total_cases - overall_passes,
        "overall_pass_rate": round((overall_passes / total_cases) * 100, 2) if total_cases else 0,
        "category_match_rate": round((category_matches / total_cases) * 100, 2) if total_cases else 0,
        "decision_match_rate": round((decision_matches / total_cases) * 100, 2) if total_cases else 0,
        "evidence_exact_match_rate": round((evidence_exact_matches / total_cases) * 100, 2) if total_cases else 0,
        "average_evidence_similarity": round(sum(similarity_scores) / total_cases, 4) if total_cases else 0,
        "average_evidence_token_overlap": round(sum(token_overlap_scores) / total_cases, 4) if total_cases else 0,
        "duplicate_candidate_case_ids": duplicate_candidate_case_ids,
        "category_metrics": category_metrics,
    }


def write_output_json(payload):
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSON.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, ensure_ascii=False)


def write_output_csv(evaluations):
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "case_id",
        "patient",
        "gap_category",
        "expected_gap_term",
        "predicted_gap_category",
        "predicted_gap_term",
        "expected_decision",
        "predicted_decision",
        "candidate_found",
        "category_match",
        "term_exact_match",
        "decision_match",
        "evidence_exact_match",
        "evidence_similarity",
        "evidence_token_overlap",
        "overall_pass",
        "failure_reason",
    ]

    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for item in evaluations:
            writer.writerow(item)


def write_report(payload):
    summary = payload["summary"]

    lines = []

    lines.append("Benchmark Extraction Evaluator 129")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {payload['generated_at']}")
    lines.append(f"Benchmark cases: {BENCHMARK_CASES_JSON}")
    lines.append(f"Candidate input: {CANDIDATE_RESULTS_INPUT}")
    lines.append(f"Candidate template: {CANDIDATE_RESULTS_TEMPLATE}")
    lines.append("")

    lines.append("Evaluation Summary")
    lines.append("-" * 100)
    lines.append(f"Total benchmark cases:        {summary['total_cases']}")
    lines.append(f"Candidate results found:      {summary['candidate_results_found']}")
    lines.append(f"Candidate results missing:    {summary['candidate_results_missing']}")
    lines.append(f"Overall passes:               {summary['overall_passes']}")
    lines.append(f"Overall failures:             {summary['overall_failures']}")
    lines.append(f"Overall pass rate:            {summary['overall_pass_rate']}%")
    lines.append(f"Category match rate:          {summary['category_match_rate']}%")
    lines.append(f"Decision match rate:          {summary['decision_match_rate']}%")
    lines.append(f"Evidence exact match rate:    {summary['evidence_exact_match_rate']}%")
    lines.append(f"Avg evidence similarity:      {summary['average_evidence_similarity']}")
    lines.append(f"Avg evidence token overlap:   {summary['average_evidence_token_overlap']}")
    lines.append("")

    lines.append("Per-Category Metrics")
    lines.append("-" * 100)

    if summary["category_metrics"]:
        for category, metrics in summary["category_metrics"].items():
            lines.append(
                f"{category:<35} Cases: {metrics['case_count']:<4} "
                f"Passed: {metrics['passed']:<4} Failed: {metrics['failed']:<4} "
                f"Pass Rate: {metrics['pass_rate']}%"
            )
    else:
        lines.append("No category metrics available.")

    lines.append("")

    lines.append("Duplicate Candidate Case IDs")
    lines.append("-" * 100)

    if summary["duplicate_candidate_case_ids"]:
        for case_id in summary["duplicate_candidate_case_ids"]:
            lines.append(f"  {case_id}")
    else:
        lines.append("  None")

    lines.append("")

    lines.append("Failed Cases")
    lines.append("-" * 100)

    failed_cases = [
        item for item in payload["evaluations"]
        if not item["overall_pass"]
    ]

    if failed_cases:
        for item in failed_cases:
            lines.append(
                f"{item['case_id']} | {item['gap_category']} | {item['failure_reason']}"
            )
    else:
        lines.append("No failed cases.")

    lines.append("")

    lines.append("Saved Outputs")
    lines.append("-" * 100)
    lines.append(f"  {OUTPUT_JSON}")
    lines.append(f"  {OUTPUT_CSV}")
    lines.append(f"  {OUTPUT_REPORT}")
    lines.append(f"  {CANDIDATE_RESULTS_TEMPLATE}")
    lines.append("")

    with OUTPUT_REPORT.open("w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def main():
    print("")
    print("Benchmark Extraction Evaluator 129")
    print("=" * 100)
    print("")

    benchmark_cases = load_json_list(BENCHMARK_CASES_JSON)

    write_candidate_template(benchmark_cases)

    candidate_records = load_jsonl(CANDIDATE_RESULTS_INPUT)
    candidate_index, duplicate_candidate_case_ids = index_candidate_results(candidate_records)

    evaluations = []

    for benchmark_case in benchmark_cases:
        case_id = str(benchmark_case.get("case_id", "")).strip()
        candidate_record = candidate_index.get(case_id)
        evaluations.append(evaluate_case(benchmark_case, candidate_record))

    summary = calculate_summary(evaluations, duplicate_candidate_case_ids)

    payload = {
        "script": "129_benchmark_extraction_evaluator.py",
        "stage": "Benchmark Extraction Evaluation",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "benchmark_cases_file": str(BENCHMARK_CASES_JSON),
        "candidate_results_input": str(CANDIDATE_RESULTS_INPUT),
        "candidate_results_template": str(CANDIDATE_RESULTS_TEMPLATE),
        "pass_similarity_threshold": PASS_SIMILARITY_THRESHOLD,
        "summary": summary,
        "evaluations": evaluations,
    }

    write_output_json(payload)
    write_output_csv(evaluations)
    write_report(payload)

    print(f"Benchmark cases:          {summary['total_cases']}")
    print(f"Candidate results found:  {summary['candidate_results_found']}")
    print(f"Overall pass rate:        {summary['overall_pass_rate']}%")
    print("")
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_CSV}")
    print(f"  {OUTPUT_REPORT}")
    print(f"  {CANDIDATE_RESULTS_TEMPLATE}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
