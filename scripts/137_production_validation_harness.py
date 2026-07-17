from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_SUITE_136_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_regression_suite_136.json"
INPUT_SCORED_133_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_scored_results_133.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
OUTPUT_JSON = OUTPUT_DIR / "production_validation_results_137.json"
OUTPUT_JSONL = OUTPUT_DIR / "production_validation_results_137.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "137_production_validation_harness_report.txt"


MIN_REQUIRED_OVERALL_SCORE = 80
MIN_REQUIRED_EVIDENCE_SIMILARITY = 65
MIN_REQUIRED_CONTEXT_SIMILARITY = 65


def load_json(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data):
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def write_jsonl(path: Path, records: list[dict]):
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def get_scored_results(raw) -> list[dict]:
    if isinstance(raw, list):
        return raw

    if isinstance(raw, dict):
        for key in ["results", "scored_results", "benchmark_results", "cases", "records", "data"]:
            value = raw.get(key)
            if isinstance(value, list):
                return value

    raise ValueError("Could not locate scored benchmark records in Script 133 output.")


def get_active_cases(raw) -> list[dict]:
    if not isinstance(raw, dict):
        raise ValueError("Script 136 regression suite must be a JSON object.")

    active_cases = raw.get("active_regression_cases")
    if isinstance(active_cases, list):
        return active_cases

    raise ValueError("Could not find active_regression_cases in Script 136 output.")


def get_quarantined_cases(raw) -> list[dict]:
    if not isinstance(raw, dict):
        return []

    quarantined = raw.get("quarantined_review_cases")
    if isinstance(quarantined, list):
        return quarantined

    return []


def first_present(record: dict, keys: list[str], default=None):
    for key in keys:
        if key in record and record[key] is not None:
            return record[key]
    return default


def safe_int(value, default=0):
    try:
        if value is None:
            return default
        return int(round(float(value)))
    except Exception:
        return default


def get_case_id(record: dict) -> str:
    return str(
        first_present(
            record,
            ["benchmark_case_id", "case_id", "id", "benchmark_id"],
            "UNKNOWN_CASE",
        )
    )


def normalize_scored_record(record: dict) -> dict:
    return {
        "benchmark_case_id": get_case_id(record),
        "benchmark_result": str(
            first_present(record, ["benchmark_result", "result", "status", "decision"], "UNKNOWN")
        ).upper(),
        "overall_score": safe_int(
            first_present(record, ["overall_score", "score", "final_score", "benchmark_score"], 0)
        ),
        "evidence_similarity": safe_int(
            first_present(
                record,
                [
                    "evidence_similarity",
                    "evidence_similarity_score",
                    "evidence_score",
                    "clinical_evidence_similarity",
                ],
                0,
            )
        ),
        "context_similarity": safe_int(
            first_present(
                record,
                [
                    "context_similarity",
                    "context_score",
                    "clinical_context_similarity",
                    "context_match_score",
                ],
                0,
            )
        ),
    }


def validate_active_case(active_case: dict, scored_lookup: dict[str, dict]) -> dict:
    case_id = str(active_case.get("benchmark_case_id", "UNKNOWN_CASE"))

    scored = scored_lookup.get(case_id)

    if scored is None:
        return {
            "benchmark_case_id": case_id,
            "patient": active_case.get("patient", "UNKNOWN"),
            "category": active_case.get("category", "UNKNOWN"),
            "validation_status": "FAILED",
            "failure_reason": "ACTIVE_CASE_MISSING_FROM_SCORED_RESULTS",
            "overall_score": 0,
            "evidence_similarity": 0,
            "context_similarity": 0,
            "required_overall_score": MIN_REQUIRED_OVERALL_SCORE,
            "required_evidence_similarity": MIN_REQUIRED_EVIDENCE_SIMILARITY,
            "required_context_similarity": MIN_REQUIRED_CONTEXT_SIMILARITY,
        }

    failures = []

    if scored["benchmark_result"] not in {"PASS", "PASSED"}:
        failures.append("BENCHMARK_RESULT_NOT_PASS")

    if scored["overall_score"] < MIN_REQUIRED_OVERALL_SCORE:
        failures.append("OVERALL_SCORE_BELOW_THRESHOLD")

    if scored["evidence_similarity"] < MIN_REQUIRED_EVIDENCE_SIMILARITY:
        failures.append("EVIDENCE_SIMILARITY_BELOW_THRESHOLD")

    if scored["context_similarity"] < MIN_REQUIRED_CONTEXT_SIMILARITY:
        failures.append("CONTEXT_SIMILARITY_BELOW_THRESHOLD")

    validation_status = "PASSED" if not failures else "FAILED"

    return {
        "benchmark_case_id": case_id,
        "patient": active_case.get("patient", "UNKNOWN"),
        "category": active_case.get("category", "UNKNOWN"),
        "validation_status": validation_status,
        "failure_reason": "; ".join(failures),
        "benchmark_result": scored["benchmark_result"],
        "overall_score": scored["overall_score"],
        "evidence_similarity": scored["evidence_similarity"],
        "context_similarity": scored["context_similarity"],
        "required_overall_score": MIN_REQUIRED_OVERALL_SCORE,
        "required_evidence_similarity": MIN_REQUIRED_EVIDENCE_SIMILARITY,
        "required_context_similarity": MIN_REQUIRED_CONTEXT_SIMILARITY,
    }


def determine_harness_status(validation_results: list[dict]) -> str:
    if not validation_results:
        return "FAILED_NO_ACTIVE_CASES"

    failed = [r for r in validation_results if r["validation_status"] != "PASSED"]

    if failed:
        return "FAILED"

    return "PASSED"


def build_report(
    validation_results: list[dict],
    active_cases: list[dict],
    quarantined_cases: list[dict],
    harness_status: str,
) -> str:
    now = datetime.now().isoformat(timespec="seconds")

    passed = [r for r in validation_results if r["validation_status"] == "PASSED"]
    failed = [r for r in validation_results if r["validation_status"] == "FAILED"]

    active_category_counts = Counter(r["category"] for r in validation_results)
    failed_category_counts = Counter(r["category"] for r in failed)
    failure_reason_counts = Counter(r["failure_reason"] for r in failed)

    category_groups = defaultdict(list)
    for result in validation_results:
        category_groups[result["category"]].append(result)

    lines = []

    lines.append("Production Validation Harness 137")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now}")
    lines.append(f"Input Suite 136: {INPUT_SUITE_136_JSON}")
    lines.append(f"Input Scored 133: {INPUT_SCORED_133_JSON}")
    lines.append("")
    lines.append("Status")
    lines.append("-" * 100)
    lines.append(harness_status)
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    lines.append("Validation Summary")
    lines.append("-" * 100)
    lines.append(f"Active regression cases tested:       {len(active_cases)}")
    lines.append(f"Validation passed:                    {len(passed)}")
    lines.append(f"Validation failed:                    {len(failed)}")
    lines.append(f"Quarantined cases excluded:           {len(quarantined_cases)}")
    lines.append(f"Required overall score:               {MIN_REQUIRED_OVERALL_SCORE}")
    lines.append(f"Required evidence similarity:         {MIN_REQUIRED_EVIDENCE_SIMILARITY}")
    lines.append(f"Required context similarity:          {MIN_REQUIRED_CONTEXT_SIMILARITY}")
    lines.append("")

    lines.append("Active Validation Cases By Category")
    lines.append("-" * 100)
    if active_category_counts:
        for category, count in active_category_counts.most_common():
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No active validation cases found.")
    lines.append("")

    lines.append("Failed Cases By Category")
    lines.append("-" * 100)
    if failed_category_counts:
        for category, count in failed_category_counts.most_common():
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No failed categories.")
    lines.append("")

    lines.append("Failure Reason Counts")
    lines.append("-" * 100)
    if failure_reason_counts:
        for reason, count in failure_reason_counts.most_common():
            lines.append(f"{reason:<55} {count}")
    else:
        lines.append("No failure reasons.")
    lines.append("")

    lines.append("Validation Case Detail")
    lines.append("-" * 100)
    if validation_results:
        lines.append(
            f"{'Case ID':<45} {'Category':<25} {'Status':<10} {'Overall':>8} {'Evidence':>9} {'Context':>8}"
        )
        for result in validation_results:
            lines.append(
                f"{result['benchmark_case_id']:<45} "
                f"{result['category']:<25} "
                f"{result['validation_status']:<10} "
                f"{result['overall_score']:>8} "
                f"{result['evidence_similarity']:>9} "
                f"{result['context_similarity']:>8}"
            )
    else:
        lines.append("No validation cases available.")
    lines.append("")

    lines.append("Failed Case Detail")
    lines.append("-" * 100)
    if failed:
        for result in failed:
            lines.append(f"Case: {result['benchmark_case_id']}")
            lines.append(f"  Category:            {result['category']}")
            lines.append(f"  Patient:             {result['patient']}")
            lines.append(f"  Overall Score:       {result['overall_score']}")
            lines.append(f"  Evidence Similarity: {result['evidence_similarity']}")
            lines.append(f"  Context Similarity:  {result['context_similarity']}")
            lines.append(f"  Failure Reason:      {result['failure_reason']}")
            lines.append("")
    else:
        lines.append("No failed active regression cases.")
        lines.append("")

    lines.append("Category-Level Validation Statistics")
    lines.append("-" * 100)
    if category_groups:
        for category in sorted(category_groups):
            group = category_groups[category]
            avg_overall = sum(r["overall_score"] for r in group) / len(group)
            avg_evidence = sum(r["evidence_similarity"] for r in group) / len(group)
            avg_context = sum(r["context_similarity"] for r in group) / len(group)
            passed_count = sum(1 for r in group if r["validation_status"] == "PASSED")
            failed_count = sum(1 for r in group if r["validation_status"] == "FAILED")

            lines.append(category)
            lines.append(f"  Cases tested:                 {len(group)}")
            lines.append(f"  Passed:                       {passed_count}")
            lines.append(f"  Failed:                       {failed_count}")
            lines.append(f"  Average overall score:        {avg_overall:.1f}")
            lines.append(f"  Average evidence similarity:  {avg_evidence:.1f}")
            lines.append(f"  Average context similarity:   {avg_context:.1f}")
            lines.append("")
    else:
        lines.append("No category-level statistics available.")
        lines.append("")

    lines.append("Quarantine Confirmation")
    lines.append("-" * 100)
    if quarantined_cases:
        lines.append(
            "The quarantined review cases from Script 136 were excluded from production validation."
        )
        for case in quarantined_cases:
            lines.append(
                f"- {case.get('benchmark_case_id', 'UNKNOWN_CASE')} | "
                f"{case.get('category', 'UNKNOWN')} | "
                f"{case.get('exclusion_reason', 'UNKNOWN_REASON')}"
            )
    else:
        lines.append("No quarantined cases were present in the regression suite.")
    lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    if harness_status == "PASSED":
        lines.append(
            "Production validation passed against the active regression suite."
        )
        lines.append(
            "Current benchmark output remains stable when weak evidence cases are excluded."
        )
    elif harness_status == "FAILED_NO_ACTIVE_CASES":
        lines.append(
            "Production validation failed because no active regression cases were available."
        )
    else:
        lines.append(
            "Production validation failed. Review failed active regression cases before advancing."
        )
    lines.append("")

    lines.append("Recommended Next Stage")
    lines.append("-" * 100)
    lines.append(
        "If this report passes, the benchmark framework can be considered validated for the current active regression set."
    )

    return "\n".join(lines)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    suite_136_raw = load_json(INPUT_SUITE_136_JSON)
    scored_133_raw = load_json(INPUT_SCORED_133_JSON)

    active_cases = get_active_cases(suite_136_raw)
    quarantined_cases = get_quarantined_cases(suite_136_raw)

    scored_records = get_scored_results(scored_133_raw)
    scored_lookup = {
        normalize_scored_record(record)["benchmark_case_id"]: normalize_scored_record(record)
        for record in scored_records
    }

    validation_results = [
        validate_active_case(active_case, scored_lookup)
        for active_case in active_cases
    ]

    harness_status = determine_harness_status(validation_results)

    payload = {
        "script": "137_production_validation_harness.py",
        "generated": datetime.now().isoformat(timespec="seconds"),
        "input_suite_136": str(INPUT_SUITE_136_JSON),
        "input_scored_133": str(INPUT_SCORED_133_JSON),
        "harness_status": harness_status,
        "minimum_required_overall_score": MIN_REQUIRED_OVERALL_SCORE,
        "minimum_required_evidence_similarity": MIN_REQUIRED_EVIDENCE_SIMILARITY,
        "minimum_required_context_similarity": MIN_REQUIRED_CONTEXT_SIMILARITY,
        "active_regression_cases_tested": len(active_cases),
        "quarantined_cases_excluded": len(quarantined_cases),
        "validation_results": validation_results,
        "quarantined_cases_excluded_detail": quarantined_cases,
    }

    write_json(OUTPUT_JSON, payload)
    write_jsonl(OUTPUT_JSONL, validation_results)

    report = build_report(
        validation_results=validation_results,
        active_cases=active_cases,
        quarantined_cases=quarantined_cases,
        harness_status=harness_status,
    )

    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        f.write(report)

    print("")
    print("Production Validation Harness 137")
    print("=" * 80)
    print(f"Status: {harness_status}")
    print(f"Active regression cases tested: {len(active_cases)}")
    print(f"Quarantined cases excluded:     {len(quarantined_cases)}")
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
