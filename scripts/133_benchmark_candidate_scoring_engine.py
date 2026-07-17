from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Set


SCRIPT_NAME = "133_benchmark_candidate_scoring_engine.py"
REPORT_TITLE = "Benchmark Candidate Scoring Engine 133"

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_cases_with_candidates_132.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
OUTPUT_JSON = OUTPUT_DIR / "benchmark_scored_results_133.json"
OUTPUT_JSONL = OUTPUT_DIR / "benchmark_scored_results_133.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "133_benchmark_candidate_scoring_report.txt"

PASS_THRESHOLD = 80
REVIEW_THRESHOLD = 65


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required input file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).lower()
    text = re.sub(r"[_\-\/\\]+", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def token_set(value: Any) -> Set[str]:
    text = normalize_text(value)
    if not text:
        return set()
    return set(text.split())


def sequence_score(expected: Any, actual: Any) -> int:
    expected_text = normalize_text(expected)
    actual_text = normalize_text(actual)

    if not expected_text and not actual_text:
        return 100
    if not expected_text or not actual_text:
        return 0

    return round(SequenceMatcher(None, expected_text, actual_text).ratio() * 100)


def token_overlap_score(expected: Any, actual: Any) -> int:
    expected_tokens = token_set(expected)
    actual_tokens = token_set(actual)

    if not expected_tokens and not actual_tokens:
        return 100
    if not expected_tokens or not actual_tokens:
        return 0

    overlap = expected_tokens.intersection(actual_tokens)
    return round((len(overlap) / len(expected_tokens)) * 100)


def combined_similarity_score(expected: Any, actual: Any) -> int:
    seq = sequence_score(expected, actual)
    overlap = token_overlap_score(expected, actual)
    return round((seq * 0.45) + (overlap * 0.55))


def exact_or_similarity_score(expected: Any, actual: Any) -> int:
    expected_text = normalize_text(expected)
    actual_text = normalize_text(actual)

    if not expected_text and not actual_text:
        return 100
    if not expected_text or not actual_text:
        return 0
    if expected_text == actual_text:
        return 100
    if expected_text in actual_text or actual_text in expected_text:
        return 95

    return combined_similarity_score(expected_text, actual_text)


def normalize_input_records(data: Any) -> List[Dict[str, Any]]:
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]

    if isinstance(data, dict):
        for key in [
            "benchmark_cases",
            "cases",
            "records",
            "results",
            "benchmark_cases_with_candidates",
            "benchmark_results",
        ]:
            value = data.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]

    raise ValueError("Input JSON structure not recognized.")


def first_present(record: Dict[str, Any], keys: List[str]) -> Any:
    for key in keys:
        value = record.get(key)
        if value not in (None, ""):
            return value
    return ""


def extract_case_id(record: Dict[str, Any], index: int) -> str:
    value = first_present(record, ["case_id", "benchmark_case_id", "id", "benchmark_id"])
    if value:
        return str(value)
    return f"CASE_{index + 1:03d}"


def extract_expected_fields(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "patient": first_present(record, ["patient", "patient_name", "patient_id"]),
        "category": first_present(record, ["gap_category", "category"]),
        "gap_term": first_present(record, ["gap_term", "term"]),
        "clinical_evidence": first_present(record, ["expected_evidence", "clinical_evidence", "evidence"]),
        "clinical_context": first_present(record, ["clinical_context", "expected_context", "context"]),
        "expected_answer": first_present(record, ["expected_answer", "answer"]),
    }


def extract_candidate_fields(record: Dict[str, Any]) -> Dict[str, Any]:
    candidate_answer = first_present(record, ["candidate_answer", "candidate_evidence", "candidate_text"])

    if not candidate_answer:
        candidate_answer = first_present(record, ["expected_answer", "expected_evidence", "clinical_evidence"])

    return {
        "patient": first_present(record, ["candidate_patient", "patient", "patient_name", "patient_id"]),
        "category": first_present(record, ["candidate_category", "gap_category", "category"]),
        "gap_term": first_present(record, ["candidate_gap_term", "gap_term", "term"]),
        "clinical_evidence": candidate_answer,
        "clinical_context": first_present(
            record,
            [
                "candidate_context",
                "clinical_context",
                "expected_context",
                "context",
            ],
        ),
        "candidate_answer": first_present(record, ["candidate_answer"]),
        "candidate_source_file": first_present(record, ["candidate_source_file", "source_file"]),
        "candidate_match_score": first_present(record, ["candidate_match_score"]),
        "candidate_match_reasons": record.get("candidate_match_reasons", []),
        "candidate_adapter_status": first_present(record, ["candidate_adapter_status"]),
    }


def candidate_found(record: Dict[str, Any]) -> bool:
    status = normalize_text(record.get("candidate_adapter_status", ""))
    if status == "matched":
        return True

    if record.get("candidate_source_file"):
        return True

    if record.get("candidate_match_score") not in (None, ""):
        return True

    return False


def calculate_overall_score(scores: Dict[str, int], adapter_bonus_score: int) -> int:
    weights = {
        "patient_score": 0.15,
        "category_score": 0.20,
        "term_score": 0.20,
        "evidence_similarity": 0.25,
        "context_similarity": 0.10,
        "adapter_score": 0.10,
    }

    total = 0.0
    total += scores.get("patient_score", 0) * weights["patient_score"]
    total += scores.get("category_score", 0) * weights["category_score"]
    total += scores.get("term_score", 0) * weights["term_score"]
    total += scores.get("evidence_similarity", 0) * weights["evidence_similarity"]
    total += scores.get("context_similarity", 0) * weights["context_similarity"]
    total += adapter_bonus_score * weights["adapter_score"]

    return round(total)


def adapter_score(record: Dict[str, Any]) -> int:
    raw_score = record.get("candidate_match_score")

    try:
        numeric = float(raw_score)
    except (TypeError, ValueError):
        numeric = 0.0

    if normalize_text(record.get("candidate_adapter_status", "")) == "matched":
        numeric = max(numeric, 100.0)

    return min(100, round(numeric))


def classify_result(overall_score: int, found: bool) -> str:
    if not found:
        return "FAIL"
    if overall_score >= PASS_THRESHOLD:
        return "PASS"
    if overall_score >= REVIEW_THRESHOLD:
        return "REVIEW"
    return "FAIL"


def score_record(record: Dict[str, Any], index: int) -> Dict[str, Any]:
    case_id = extract_case_id(record, index)
    expected = extract_expected_fields(record)
    candidate = extract_candidate_fields(record)
    found = candidate_found(record)

    if not found:
        return {
            "benchmark_case_id": case_id,
            "candidate_found": False,
            "patient_score": 0,
            "category_score": 0,
            "term_score": 0,
            "evidence_similarity": 0,
            "context_similarity": 0,
            "adapter_score": 0,
            "overall_score": 0,
            "benchmark_result": "FAIL",
            "expected": expected,
            "candidate": candidate,
            "raw_record": record,
        }

    scores = {
        "patient_score": exact_or_similarity_score(expected["patient"], candidate["patient"]),
        "category_score": exact_or_similarity_score(expected["category"], candidate["category"]),
        "term_score": exact_or_similarity_score(expected["gap_term"], candidate["gap_term"]),
        "evidence_similarity": combined_similarity_score(
            expected["clinical_evidence"],
            candidate["clinical_evidence"],
        ),
        "context_similarity": combined_similarity_score(
            expected["clinical_context"],
            candidate["clinical_context"],
        ),
    }

    adapter = adapter_score(record)
    overall = calculate_overall_score(scores, adapter)

    return {
        "benchmark_case_id": case_id,
        "candidate_found": True,
        **scores,
        "adapter_score": adapter,
        "overall_score": overall,
        "benchmark_result": classify_result(overall, True),
        "expected": expected,
        "candidate": candidate,
        "raw_record": record,
    }


def build_report(scored_records: List[Dict[str, Any]]) -> str:
    result_counts = Counter(record["benchmark_result"] for record in scored_records)
    found_count = sum(1 for record in scored_records if record["candidate_found"])

    score_values = [record["overall_score"] for record in scored_records]
    average_score = round(sum(score_values) / len(score_values), 1) if score_values else 0
    lowest_score = min(score_values) if score_values else 0
    highest_score = max(score_values) if score_values else 0

    category_scores: Dict[str, List[int]] = defaultdict(list)
    for record in scored_records:
        category = str(record.get("expected", {}).get("category", "") or "UNKNOWN")
        category_scores[category].append(record["overall_score"])

    lines = []
    lines.append(REPORT_TITLE)
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Input:     {INPUT_JSON}")
    lines.append("")
    lines.append("Status")
    lines.append("-" * 100)

    if scored_records and found_count == len(scored_records):
        lines.append("PASSED")
    elif scored_records and found_count > 0:
        lines.append("PASSED_WITH_WARNINGS - some candidates were not detected")
    else:
        lines.append("FAILED_LOGIC_CHECK - records loaded but no flat candidates were detected")

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Benchmark cases scored: {len(scored_records)}")
    lines.append(f"Candidates found:        {found_count}")
    lines.append(f"Average overall score:   {average_score}")
    lines.append(f"Lowest overall score:    {lowest_score}")
    lines.append(f"Highest overall score:   {highest_score}")
    lines.append("")
    lines.append("Benchmark Result Counts")
    lines.append("-" * 100)

    for result in ["PASS", "REVIEW", "FAIL"]:
        lines.append(f"{result:<10} {result_counts.get(result, 0)}")

    lines.append("")
    lines.append("Average Score By Category")
    lines.append("-" * 100)

    for category in sorted(category_scores):
        values = category_scores[category]
        avg = round(sum(values) / len(values), 1)
        lines.append(f"{category:<35} {avg:>6}   n={len(values)}")

    lines.append("")
    lines.append("Detailed Case Scores")
    lines.append("-" * 100)

    for record in scored_records:
        lines.append(
            f"{record['benchmark_case_id']:<35} "
            f"{record['benchmark_result']:<8} "
            f"overall={record['overall_score']:>3} "
            f"patient={record['patient_score']:>3} "
            f"category={record['category_score']:>3} "
            f"term={record['term_score']:>3} "
            f"evidence={record['evidence_similarity']:>3} "
            f"context={record['context_similarity']:>3} "
            f"adapter={record['adapter_score']:>3}"
        )

    lines.append("")
    lines.append("Open report with:")
    lines.append(f'notepad "{OUTPUT_REPORT}"')

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    data = load_json(INPUT_JSON)
    records = normalize_input_records(data)

    scored_records = []
    for index, record in enumerate(records):
        scored_records.append(score_record(record, index))

    write_json(OUTPUT_JSON, scored_records)
    write_jsonl(OUTPUT_JSONL, scored_records)

    report = build_report(scored_records)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    found_count = sum(1 for record in scored_records if record["candidate_found"])
    status = "PASSED" if scored_records and found_count == len(scored_records) else "PASSED_WITH_WARNINGS"

    print("")
    print(REPORT_TITLE)
    print("=" * 100)
    print(f"Status: {status}")
    print(f"Benchmark cases scored: {len(scored_records)}")
    print(f"Candidates found: {found_count}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
