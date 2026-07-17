from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_134_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_precision_results_134.json"
INPUT_135_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_failure_analysis_135.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
OUTPUT_JSON = OUTPUT_DIR / "benchmark_regression_suite_136.json"
OUTPUT_JSONL = OUTPUT_DIR / "benchmark_regression_suite_136.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "136_benchmark_regression_suite_report.txt"


MIN_ACTIVE_REGRESSION_CASES = 10
MIN_EVIDENCE_SIMILARITY_FOR_ACTIVE_CASE = 65
MIN_OVERALL_SCORE_FOR_ACTIVE_CASE = 80

KNOWN_CATEGORIES = [
    "MEDICATION_MANAGEMENT",
    "FOLLOWUP_DECISION",
    "TEST_ORDERING",
    "CHRONIC_ILLNESS",
    "RISK_DISCUSSION",
    "PROCEDURE_PLANNING",
    "DIAGNOSIS",
]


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


def get_134_results(raw) -> list[dict]:
    if isinstance(raw, list):
        return raw

    if isinstance(raw, dict):
        results = raw.get("results")
        if isinstance(results, list):
            return results

    raise ValueError("Could not find results list in Script 134 output.")


def get_135_failure_cases(raw) -> list[dict]:
    if isinstance(raw, dict):
        failure_cases = raw.get("failure_cases")
        if isinstance(failure_cases, list):
            return failure_cases

    if isinstance(raw, list):
        return raw

    raise ValueError("Could not find failure_cases list in Script 135 output.")


def infer_category_from_case_id(case_id: str) -> str:
    case_id_upper = str(case_id).upper()

    for category in KNOWN_CATEGORIES:
        if category in case_id_upper:
            return category

    return "UNKNOWN"


def infer_patient_from_case_id(case_id: str) -> str:
    parts = str(case_id).split("_")

    if len(parts) >= 3:
        return parts[2]

    return "UNKNOWN"


def normalize_case(record: dict, quarantine_reasons: dict[str, dict]) -> dict:
    case_id = str(record.get("benchmark_case_id", "UNKNOWN_CASE"))

    patient = str(record.get("patient", "UNKNOWN"))
    if patient.upper() == "UNKNOWN":
        patient = infer_patient_from_case_id(case_id)

    category = str(record.get("category", "UNKNOWN"))
    if category.upper() == "UNKNOWN":
        category = infer_category_from_case_id(case_id)

    recommendation = str(record.get("recommendation", "UNKNOWN")).upper()
    reliability = str(record.get("reliability", "UNKNOWN")).upper()
    precision_tier = str(record.get("precision_tier", "UNKNOWN")).upper()
    match_quality = str(record.get("match_quality", "UNKNOWN")).upper()

    overall_score = int(record.get("overall_score", 0))
    evidence_similarity = int(record.get("evidence_similarity", 0))
    context_similarity = int(record.get("context_similarity", 0))

    quarantine_detail = quarantine_reasons.get(case_id)

    active_eligible = (
        recommendation == "KEEP"
        and reliability in {"RELIABLE_PASS", "PROBABLE_PASS"}
        and evidence_similarity >= MIN_EVIDENCE_SIMILARITY_FOR_ACTIVE_CASE
        and overall_score >= MIN_OVERALL_SCORE_FOR_ACTIVE_CASE
        and quarantine_detail is None
    )

    if active_eligible:
        suite_status = "ACTIVE_REGRESSION_CASE"
        exclusion_reason = ""
    else:
        suite_status = "QUARANTINED_REVIEW_CASE"

        if quarantine_detail:
            exclusion_reason = quarantine_detail.get("failure_type", "SCRIPT_135_REVIEW_CASE")
        elif recommendation != "KEEP":
            exclusion_reason = "SCRIPT_134_REVIEW_RECOMMENDATION"
        elif reliability not in {"RELIABLE_PASS", "PROBABLE_PASS"}:
            exclusion_reason = "LOW_RELIABILITY_CLASSIFICATION"
        elif evidence_similarity < MIN_EVIDENCE_SIMILARITY_FOR_ACTIVE_CASE:
            exclusion_reason = "EVIDENCE_SIMILARITY_BELOW_ACTIVE_THRESHOLD"
        elif overall_score < MIN_OVERALL_SCORE_FOR_ACTIVE_CASE:
            exclusion_reason = "OVERALL_SCORE_BELOW_ACTIVE_THRESHOLD"
        else:
            exclusion_reason = "UNKNOWN_EXCLUSION_REASON"

    return {
        "benchmark_case_id": case_id,
        "patient": patient,
        "category": category,
        "gap_term": record.get("gap_term", "UNKNOWN"),
        "overall_score": overall_score,
        "evidence_similarity": evidence_similarity,
        "context_similarity": context_similarity,
        "precision_tier": precision_tier,
        "match_quality": match_quality,
        "reliability": reliability,
        "script_134_recommendation": recommendation,
        "suite_status": suite_status,
        "active_regression_eligible": active_eligible,
        "exclusion_reason": exclusion_reason,
        "minimum_required_evidence_similarity": MIN_EVIDENCE_SIMILARITY_FOR_ACTIVE_CASE,
        "minimum_required_overall_score": MIN_OVERALL_SCORE_FOR_ACTIVE_CASE,
    }


def determine_suite_status(active_cases: list[dict], quarantined_cases: list[dict]) -> str:
    if len(active_cases) < MIN_ACTIVE_REGRESSION_CASES:
        return "FAILED_INSUFFICIENT_ACTIVE_CASES"

    if quarantined_cases:
        return "PASSED_WITH_QUARANTINE"

    return "PASSED"


def build_report(
    normalized_cases: list[dict],
    active_cases: list[dict],
    quarantined_cases: list[dict],
    suite_status: str,
) -> str:
    now = datetime.now().isoformat(timespec="seconds")

    active_category_counts = Counter(case["category"] for case in active_cases)
    quarantine_category_counts = Counter(case["category"] for case in quarantined_cases)
    quarantine_reason_counts = Counter(case["exclusion_reason"] for case in quarantined_cases)

    active_by_category = defaultdict(list)
    for case in active_cases:
        active_by_category[case["category"]].append(case)

    lines = []

    lines.append("Benchmark Regression Suite 136")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now}")
    lines.append(f"Input 134: {INPUT_134_JSON}")
    lines.append(f"Input 135: {INPUT_135_JSON}")
    lines.append("")
    lines.append("Status")
    lines.append("-" * 100)
    lines.append(suite_status)
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    lines.append("Regression Suite Summary")
    lines.append("-" * 100)
    lines.append(f"Total benchmark cases reviewed:      {len(normalized_cases)}")
    lines.append(f"Active regression cases:             {len(active_cases)}")
    lines.append(f"Quarantined review cases:            {len(quarantined_cases)}")
    lines.append(f"Minimum active cases required:        {MIN_ACTIVE_REGRESSION_CASES}")
    lines.append(f"Minimum active evidence similarity:   {MIN_EVIDENCE_SIMILARITY_FOR_ACTIVE_CASE}")
    lines.append(f"Minimum active overall score:         {MIN_OVERALL_SCORE_FOR_ACTIVE_CASE}")
    lines.append("")

    lines.append("Active Regression Cases By Category")
    lines.append("-" * 100)
    if active_category_counts:
        for category, count in active_category_counts.most_common():
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No active regression cases found.")
    lines.append("")

    lines.append("Quarantined Cases By Category")
    lines.append("-" * 100)
    if quarantine_category_counts:
        for category, count in quarantine_category_counts.most_common():
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No quarantined cases found.")
    lines.append("")

    lines.append("Quarantine Reason Counts")
    lines.append("-" * 100)
    if quarantine_reason_counts:
        for reason, count in quarantine_reason_counts.most_common():
            lines.append(f"{reason:<45} {count}")
    else:
        lines.append("No quarantine reasons found.")
    lines.append("")

    lines.append("Active Regression Case Detail")
    lines.append("-" * 100)
    if active_cases:
        lines.append(
            f"{'Case ID':<45} {'Category':<25} {'Overall':>8} {'Evidence':>9} {'Reliability':<15}"
        )
        for case in active_cases:
            lines.append(
                f"{case['benchmark_case_id']:<45} "
                f"{case['category']:<25} "
                f"{case['overall_score']:>8} "
                f"{case['evidence_similarity']:>9} "
                f"{case['reliability']:<15}"
            )
    else:
        lines.append("No active regression cases available.")
    lines.append("")

    lines.append("Quarantined Review Case Detail")
    lines.append("-" * 100)
    if quarantined_cases:
        lines.append(
            f"{'Case ID':<45} {'Category':<25} {'Overall':>8} {'Evidence':>9} {'Reason':<35}"
        )
        for case in quarantined_cases:
            lines.append(
                f"{case['benchmark_case_id']:<45} "
                f"{case['category']:<25} "
                f"{case['overall_score']:>8} "
                f"{case['evidence_similarity']:>9} "
                f"{case['exclusion_reason']:<35}"
            )
    else:
        lines.append("No quarantined review cases.")
    lines.append("")

    lines.append("Category-Level Active Case Statistics")
    lines.append("-" * 100)
    if active_by_category:
        for category in sorted(active_by_category):
            group = active_by_category[category]
            avg_overall = sum(case["overall_score"] for case in group) / len(group)
            avg_evidence = sum(case["evidence_similarity"] for case in group) / len(group)

            lines.append(category)
            lines.append(f"  Active cases:                 {len(group)}")
            lines.append(f"  Average overall score:        {avg_overall:.1f}")
            lines.append(f"  Average evidence similarity:  {avg_evidence:.1f}")
            lines.append("")
    else:
        lines.append("No active category statistics available.")
        lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    if suite_status == "FAILED_INSUFFICIENT_ACTIVE_CASES":
        lines.append(
            "Regression suite construction failed because there are not enough validated active cases."
        )
    elif suite_status == "PASSED_WITH_QUARANTINE":
        lines.append(
            "Regression suite construction passed, but weak evidence cases were quarantined and should not be used as regression standards."
        )
    else:
        lines.append(
            "Regression suite construction passed with no quarantined cases."
        )
    lines.append("")

    lines.append("Recommended Next Stage")
    lines.append("-" * 100)
    lines.append(
        "Proceed to Script 137 Production Validation Harness only after confirming the active regression suite is acceptable."
    )

    return "\n".join(lines)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    raw_134 = load_json(INPUT_134_JSON)
    raw_135 = load_json(INPUT_135_JSON)

    results_134 = get_134_results(raw_134)
    failure_cases_135 = get_135_failure_cases(raw_135)

    quarantine_reasons = {
        str(case.get("benchmark_case_id", "UNKNOWN_CASE")): case
        for case in failure_cases_135
    }

    normalized_cases = [
        normalize_case(record, quarantine_reasons)
        for record in results_134
    ]

    active_cases = [
        case for case in normalized_cases
        if case["suite_status"] == "ACTIVE_REGRESSION_CASE"
    ]

    quarantined_cases = [
        case for case in normalized_cases
        if case["suite_status"] == "QUARANTINED_REVIEW_CASE"
    ]

    suite_status = determine_suite_status(active_cases, quarantined_cases)

    payload = {
        "script": "136_benchmark_regression_suite.py",
        "generated": datetime.now().isoformat(timespec="seconds"),
        "input_134": str(INPUT_134_JSON),
        "input_135": str(INPUT_135_JSON),
        "suite_status": suite_status,
        "minimum_active_regression_cases": MIN_ACTIVE_REGRESSION_CASES,
        "minimum_evidence_similarity_for_active_case": MIN_EVIDENCE_SIMILARITY_FOR_ACTIVE_CASE,
        "minimum_overall_score_for_active_case": MIN_OVERALL_SCORE_FOR_ACTIVE_CASE,
        "total_cases_reviewed": len(normalized_cases),
        "active_regression_case_count": len(active_cases),
        "quarantined_case_count": len(quarantined_cases),
        "active_regression_cases": active_cases,
        "quarantined_review_cases": quarantined_cases,
        "all_cases": normalized_cases,
    }

    write_json(OUTPUT_JSON, payload)
    write_jsonl(OUTPUT_JSONL, normalized_cases)

    report = build_report(
        normalized_cases=normalized_cases,
        active_cases=active_cases,
        quarantined_cases=quarantined_cases,
        suite_status=suite_status,
    )

    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        f.write(report)

    print("")
    print("Benchmark Regression Suite 136")
    print("=" * 80)
    print(f"Status: {suite_status}")
    print(f"Total benchmark cases reviewed: {len(normalized_cases)}")
    print(f"Active regression cases:        {len(active_cases)}")
    print(f"Quarantined review cases:       {len(quarantined_cases)}")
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
