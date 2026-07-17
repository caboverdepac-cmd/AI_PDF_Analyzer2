from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_scored_results_133.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
OUTPUT_JSON = OUTPUT_DIR / "benchmark_precision_results_134.json"
OUTPUT_JSONL = OUTPUT_DIR / "benchmark_precision_results_134.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "134_benchmark_precision_evaluator_report.txt"


def load_json(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def safe_number(value, default=0):
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default


def safe_int(value, default=0):
    return int(round(safe_number(value, default)))


def first_present(record: dict, keys: list[str], default=None):
    for key in keys:
        if key in record and record[key] is not None:
            return record[key]
    return default


def normalize_records(raw):
    if isinstance(raw, list):
        return raw

    if isinstance(raw, dict):
        for key in [
            "results",
            "scored_results",
            "benchmark_results",
            "cases",
            "records",
            "data",
        ]:
            value = raw.get(key)
            if isinstance(value, list):
                return value

    raise ValueError("Could not locate a list of scored benchmark records in Script 133 output.")


def classify_precision_tier(evidence_similarity: int) -> str:
    if evidence_similarity >= 85:
        return "HIGH_PRECISION"
    if evidence_similarity >= 65:
        return "MODERATE_PRECISION"
    if evidence_similarity >= 40:
        return "LOW_PRECISION"
    return "SUSPECT_MATCH"


def classify_match_quality(
    evidence_similarity: int,
    context_confidence_score: int,
    evidence_confidence_score: int,
    overall_score: int,
) -> str:
    if evidence_similarity < 40:
        return "SUSPECT_MATCH"

    if evidence_similarity < 60 and overall_score >= 80:
        return "METADATA_DRIVEN_MATCH"

    if evidence_confidence_score >= 85 and context_confidence_score >= 85:
        return "STRONG_EVIDENCE_MATCH"

    if evidence_confidence_score >= 65 and context_confidence_score >= 65:
        return "ACCEPTABLE_EVIDENCE_MATCH"

    return "WEAK_EVIDENCE_MATCH"


def classify_reliability(
    precision_tier: str,
    match_quality: str,
    evidence_similarity: int,
    overall_score: int,
    benchmark_result: str,
) -> str:
    benchmark_result = str(benchmark_result or "").upper()

    if evidence_similarity < 40:
        return "SUSPECT_MATCH"

    if benchmark_result == "PASS" and precision_tier in {"LOW_PRECISION", "SUSPECT_MATCH"}:
        return "REVIEW_PASS"

    if match_quality == "METADATA_DRIVEN_MATCH":
        return "REVIEW_PASS"

    if precision_tier == "HIGH_PRECISION":
        return "RELIABLE_PASS"

    if precision_tier == "MODERATE_PRECISION":
        return "PROBABLE_PASS"

    return "REVIEW"


def recommendation_from_reliability(reliability: str) -> str:
    if reliability in {"RELIABLE_PASS", "PROBABLE_PASS"}:
        return "KEEP"
    return "REVIEW"


def evaluate_record(record: dict) -> dict:
    benchmark_case_id = first_present(
        record,
        [
            "benchmark_case_id",
            "case_id",
            "id",
            "benchmark_id",
        ],
        "UNKNOWN_CASE",
    )

    patient = first_present(record, ["patient", "patient_name"], "UNKNOWN")
    category = first_present(record, ["category", "gap_category", "benchmark_category"], "UNKNOWN")
    gap_term = first_present(record, ["gap_term", "term", "benchmark_gap_term"], "UNKNOWN")

    benchmark_result = first_present(
        record,
        ["benchmark_result", "result", "status", "decision"],
        "UNKNOWN",
    )

    overall_score = safe_int(
        first_present(
            record,
            [
                "overall_score",
                "score",
                "final_score",
                "benchmark_score",
            ],
            0,
        )
    )

    evidence_similarity = safe_int(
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
    )

    context_similarity = safe_int(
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
    )

    patient_match_score = safe_int(
        first_present(
            record,
            [
                "patient_match_score",
                "patient_score",
                "patient_match",
            ],
            100 if str(patient).upper() != "UNKNOWN" else 0,
        )
    )

    category_match_score = safe_int(
        first_present(
            record,
            [
                "category_match_score",
                "category_score",
                "category_match",
            ],
            100 if str(category).upper() != "UNKNOWN" else 0,
        )
    )

    gap_term_match_score = safe_int(
        first_present(
            record,
            [
                "gap_term_match_score",
                "gap_term_score",
                "term_match_score",
                "gap_match_score",
            ],
            100 if str(gap_term).upper() != "UNKNOWN" else 0,
        )
    )

    adapter_match_score = safe_int(
        first_present(
            record,
            [
                "adapter_match_score",
                "adapter_score",
                "candidate_adapter_score",
            ],
            100,
        )
    )

    evidence_confidence_score = safe_int(
        round(
            evidence_similarity * 0.70
            + min(overall_score, 100) * 0.20
            + min(context_similarity, 100) * 0.10
        )
    )

    context_confidence_score = safe_int(
        round(
            context_similarity * 0.60
            + category_match_score * 0.20
            + gap_term_match_score * 0.20
        )
    )

    metadata_alignment_score = safe_int(
        round(
            patient_match_score * 0.25
            + category_match_score * 0.25
            + gap_term_match_score * 0.25
            + adapter_match_score * 0.25
        )
    )

    precision_tier = classify_precision_tier(evidence_similarity)

    match_quality = classify_match_quality(
        evidence_similarity=evidence_similarity,
        context_confidence_score=context_confidence_score,
        evidence_confidence_score=evidence_confidence_score,
        overall_score=overall_score,
    )

    reliability = classify_reliability(
        precision_tier=precision_tier,
        match_quality=match_quality,
        evidence_similarity=evidence_similarity,
        overall_score=overall_score,
        benchmark_result=benchmark_result,
    )

    recommendation = recommendation_from_reliability(reliability)

    return {
        "benchmark_case_id": benchmark_case_id,
        "patient": patient,
        "category": category,
        "gap_term": gap_term,
        "benchmark_result": benchmark_result,
        "overall_score": overall_score,
        "evidence_similarity": evidence_similarity,
        "context_similarity": context_similarity,
        "patient_match_score": patient_match_score,
        "category_match_score": category_match_score,
        "gap_term_match_score": gap_term_match_score,
        "adapter_match_score": adapter_match_score,
        "metadata_alignment_score": metadata_alignment_score,
        "evidence_confidence_score": evidence_confidence_score,
        "context_confidence_score": context_confidence_score,
        "precision_tier": precision_tier,
        "match_quality": match_quality,
        "reliability": reliability,
        "recommendation": recommendation,
    }


def write_json(path: Path, data):
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def write_jsonl(path: Path, records: list[dict]):
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def pct(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round((numerator / denominator) * 100, 1)


def build_report(results: list[dict]) -> str:
    now = datetime.now().isoformat(timespec="seconds")

    total = len(results)
    precision_counts = Counter(r["precision_tier"] for r in results)
    reliability_counts = Counter(r["reliability"] for r in results)
    recommendation_counts = Counter(r["recommendation"] for r in results)
    match_quality_counts = Counter(r["match_quality"] for r in results)

    evidence_values = [r["evidence_similarity"] for r in results]
    overall_values = [r["overall_score"] for r in results]

    lowest_evidence_cases = sorted(results, key=lambda r: r["evidence_similarity"])[:10]
    review_cases = [
        r for r in results
        if r["recommendation"] == "REVIEW"
        or r["reliability"] in {"SUSPECT_MATCH", "REVIEW_PASS", "REVIEW"}
    ]

    category_groups = defaultdict(list)
    for record in results:
        category_groups[record["category"]].append(record)

    lines = []

    lines.append("Benchmark Precision Evaluator 134")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now}")
    lines.append(f"Input:     {INPUT_JSON}")
    lines.append("")
    lines.append("Status")
    lines.append("-" * 100)

    if total > 0:
        lines.append("PASSED")
    else:
        lines.append("FAILED - No benchmark records evaluated")

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Benchmark cases evaluated: {total}")
    lines.append(f"Average overall score:     {mean(overall_values):.1f}" if overall_values else "Average overall score:     N/A")
    lines.append(f"Average evidence similarity: {mean(evidence_values):.1f}" if evidence_values else "Average evidence similarity: N/A")
    lines.append(f"Lowest evidence similarity:  {min(evidence_values)}" if evidence_values else "Lowest evidence similarity:  N/A")
    lines.append(f"Highest evidence similarity: {max(evidence_values)}" if evidence_values else "Highest evidence similarity: N/A")
    lines.append("")

    lines.append("Precision Tier Counts")
    lines.append("-" * 100)
    for key in ["HIGH_PRECISION", "MODERATE_PRECISION", "LOW_PRECISION", "SUSPECT_MATCH"]:
        count = precision_counts.get(key, 0)
        lines.append(f"{key:<25} {count:>5}   {pct(count, total):>5.1f}%")
    lines.append("")

    lines.append("Match Quality Counts")
    lines.append("-" * 100)
    for key, count in match_quality_counts.most_common():
        lines.append(f"{key:<30} {count:>5}   {pct(count, total):>5.1f}%")
    lines.append("")

    lines.append("Benchmark Reliability Counts")
    lines.append("-" * 100)
    for key, count in reliability_counts.most_common():
        lines.append(f"{key:<25} {count:>5}   {pct(count, total):>5.1f}%")
    lines.append("")

    lines.append("Recommendation Counts")
    lines.append("-" * 100)
    for key, count in recommendation_counts.most_common():
        lines.append(f"{key:<15} {count:>5}   {pct(count, total):>5.1f}%")
    lines.append("")

    lines.append("Lowest Evidence Similarity Cases")
    lines.append("-" * 100)
    if lowest_evidence_cases:
        lines.append(
            f"{'Case ID':<15} {'Category':<25} {'Overall':>8} {'Evidence':>9} "
            f"{'Precision':<20} {'Reliability':<18} {'Recommendation':<12}"
        )
        for r in lowest_evidence_cases:
            lines.append(
                f"{str(r['benchmark_case_id']):<15} "
                f"{str(r['category']):<25} "
                f"{r['overall_score']:>8} "
                f"{r['evidence_similarity']:>9} "
                f"{r['precision_tier']:<20} "
                f"{r['reliability']:<18} "
                f"{r['recommendation']:<12}"
            )
    else:
        lines.append("No cases found.")
    lines.append("")

    lines.append("Cases Requiring Benchmark Review")
    lines.append("-" * 100)
    if review_cases:
        lines.append(
            f"{'Case ID':<15} {'Category':<25} {'Gap Term':<30} "
            f"{'Overall':>8} {'Evidence':>9} {'Reason':<25}"
        )
        for r in review_cases:
            lines.append(
                f"{str(r['benchmark_case_id']):<15} "
                f"{str(r['category']):<25} "
                f"{str(r['gap_term'])[:30]:<30} "
                f"{r['overall_score']:>8} "
                f"{r['evidence_similarity']:>9} "
                f"{r['reliability']:<25}"
            )
    else:
        lines.append("No benchmark review cases identified.")
    lines.append("")

    lines.append("Category-Level Precision Statistics")
    lines.append("-" * 100)
    for category in sorted(category_groups):
        group = category_groups[category]
        group_total = len(group)
        group_evidence = [r["evidence_similarity"] for r in group]
        group_precision_counts = Counter(r["precision_tier"] for r in group)
        group_review_count = sum(1 for r in group if r["recommendation"] == "REVIEW")

        lines.append(category)
        lines.append(f"  Cases:                       {group_total}")
        lines.append(f"  Average evidence similarity: {mean(group_evidence):.1f}")
        lines.append(f"  Review required:             {group_review_count}")
        for key in ["HIGH_PRECISION", "MODERATE_PRECISION", "LOW_PRECISION", "SUSPECT_MATCH"]:
            lines.append(f"  {key:<22} {group_precision_counts.get(key, 0)}")
        lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    if review_cases:
        lines.append(
            "Some benchmark PASS decisions may be driven by metadata alignment rather than strong evidence similarity."
        )
        lines.append(
            "Review the cases listed above before advancing to the regression suite."
        )
    else:
        lines.append(
            "No low-confidence benchmark matches were detected by Script 134 thresholds."
        )

    lines.append("")
    lines.append("Recommended Next Stage")
    lines.append("-" * 100)
    lines.append("Proceed to Script 135 Benchmark Failure Analyzer only after reviewing Script 134 REVIEW cases.")

    return "\n".join(lines)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    raw = load_json(INPUT_JSON)
    records = normalize_records(raw)

    results = [evaluate_record(record) for record in records]

    payload = {
        "script": "134_benchmark_precision_evaluator.py",
        "generated": datetime.now().isoformat(timespec="seconds"),
        "input": str(INPUT_JSON),
        "total_records": len(results),
        "results": results,
    }

    write_json(OUTPUT_JSON, payload)
    write_jsonl(OUTPUT_JSONL, results)

    report = build_report(results)
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        f.write(report)

    print("")
    print("Benchmark Precision Evaluator 134")
    print("=" * 80)
    print("Status: PASSED" if results else "Status: FAILED - No records evaluated")
    print(f"Benchmark cases evaluated: {len(results)}")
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
