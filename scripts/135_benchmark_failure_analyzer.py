from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_precision_results_134.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
OUTPUT_JSON = OUTPUT_DIR / "benchmark_failure_analysis_135.json"
OUTPUT_JSONL = OUTPUT_DIR / "benchmark_failure_analysis_135.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "135_benchmark_failure_analyzer_report.txt"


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


def get_results(raw) -> list[dict]:
    if isinstance(raw, list):
        return raw

    if isinstance(raw, dict):
        results = raw.get("results")
        if isinstance(results, list):
            return results

    raise ValueError("Could not find results list in Script 134 output.")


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


def classify_failure_type(record: dict) -> str:
    evidence_similarity = int(record.get("evidence_similarity", 0))
    overall_score = int(record.get("overall_score", 0))
    reliability = str(record.get("reliability", "")).upper()
    match_quality = str(record.get("match_quality", "")).upper()

    if evidence_similarity < 40:
        return "CRITICAL_EVIDENCE_MISMATCH"

    if match_quality == "METADATA_DRIVEN_MATCH":
        return "METADATA_OVERWEIGHTED_PASS"

    if reliability == "REVIEW_PASS":
        return "WEAK_EVIDENCE_PASS"

    if overall_score >= 80 and evidence_similarity < 65:
        return "PASS_THRESHOLD_TOO_PERMISSIVE"

    return "GENERAL_REVIEW_REQUIRED"


def make_recommendation(failure_type: str) -> str:
    if failure_type == "CRITICAL_EVIDENCE_MISMATCH":
        return "Do not trust this benchmark pass until source evidence is manually reviewed."

    if failure_type == "METADATA_OVERWEIGHTED_PASS":
        return "Adjust future scoring so evidence similarity has stronger penalty weight."

    if failure_type == "WEAK_EVIDENCE_PASS":
        return "Keep only if manual review confirms the candidate evidence supports the benchmark case."

    if failure_type == "PASS_THRESHOLD_TOO_PERMISSIVE":
        return "Consider raising evidence similarity requirements for benchmark pass status."

    return "Manual review required before using this case for regression validation."


def analyze_record(record: dict) -> dict:
    case_id = str(record.get("benchmark_case_id", "UNKNOWN_CASE"))

    original_category = str(record.get("category", "UNKNOWN"))
    original_patient = str(record.get("patient", "UNKNOWN"))

    inferred_category = original_category
    if original_category.upper() == "UNKNOWN":
        inferred_category = infer_category_from_case_id(case_id)

    inferred_patient = original_patient
    if original_patient.upper() == "UNKNOWN":
        inferred_patient = infer_patient_from_case_id(case_id)

    failure_type = classify_failure_type(record)

    return {
        "benchmark_case_id": case_id,
        "patient": inferred_patient,
        "category": inferred_category,
        "original_patient_field": original_patient,
        "original_category_field": original_category,
        "gap_term": record.get("gap_term", "UNKNOWN"),
        "overall_score": record.get("overall_score", 0),
        "evidence_similarity": record.get("evidence_similarity", 0),
        "context_similarity": record.get("context_similarity", 0),
        "metadata_alignment_score": record.get("metadata_alignment_score", 0),
        "precision_tier": record.get("precision_tier", "UNKNOWN"),
        "match_quality": record.get("match_quality", "UNKNOWN"),
        "reliability": record.get("reliability", "UNKNOWN"),
        "recommendation_from_134": record.get("recommendation", "UNKNOWN"),
        "failure_type": failure_type,
        "script_135_recommendation": make_recommendation(failure_type),
    }


def build_report(all_results: list[dict], review_results: list[dict], analyses: list[dict]) -> str:
    now = datetime.now().isoformat(timespec="seconds")

    failure_counts = Counter(a["failure_type"] for a in analyses)
    category_counts = Counter(a["category"] for a in analyses)

    category_groups = defaultdict(list)
    for analysis in analyses:
        category_groups[analysis["category"]].append(analysis)

    lines = []

    lines.append("Benchmark Failure Analyzer 135")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now}")
    lines.append(f"Input:     {INPUT_JSON}")
    lines.append("")
    lines.append("Status")
    lines.append("-" * 100)
    lines.append("PASSED")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Script 134 total cases:          {len(all_results)}")
    lines.append(f"Script 134 review cases found:   {len(review_results)}")
    lines.append(f"Script 135 cases analyzed:       {len(analyses)}")
    lines.append("")

    lines.append("Failure Type Counts")
    lines.append("-" * 100)
    if failure_counts:
        for failure_type, count in failure_counts.most_common():
            lines.append(f"{failure_type:<35} {count}")
    else:
        lines.append("No failure cases found.")
    lines.append("")

    lines.append("Review Cases By Category")
    lines.append("-" * 100)
    if category_counts:
        for category, count in category_counts.most_common():
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No category review cases found.")
    lines.append("")

    lines.append("Detailed Failure Analysis")
    lines.append("-" * 100)
    if analyses:
        for item in analyses:
            lines.append(f"Case: {item['benchmark_case_id']}")
            lines.append(f"  Patient:                  {item['patient']}")
            lines.append(f"  Category:                 {item['category']}")
            lines.append(f"  Overall Score:            {item['overall_score']}")
            lines.append(f"  Evidence Similarity:      {item['evidence_similarity']}")
            lines.append(f"  Context Similarity:       {item['context_similarity']}")
            lines.append(f"  Metadata Alignment Score: {item['metadata_alignment_score']}")
            lines.append(f"  Precision Tier:           {item['precision_tier']}")
            lines.append(f"  Match Quality:            {item['match_quality']}")
            lines.append(f"  Reliability:              {item['reliability']}")
            lines.append(f"  Failure Type:             {item['failure_type']}")
            lines.append(f"  Recommendation:           {item['script_135_recommendation']}")
            lines.append("")
    else:
        lines.append("No detailed failure analysis required.")
        lines.append("")

    lines.append("Category-Level Review Interpretation")
    lines.append("-" * 100)
    if category_groups:
        for category in sorted(category_groups):
            group = category_groups[category]
            avg_evidence = sum(int(g["evidence_similarity"]) for g in group) / len(group)
            lines.append(category)
            lines.append(f"  Review cases:                 {len(group)}")
            lines.append(f"  Average evidence similarity:  {avg_evidence:.1f}")
            lines.append("")
    else:
        lines.append("No category-level review issues found.")
        lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    if analyses:
        lines.append(
            "Script 134 successfully exposed benchmark passes that may not be supported by strong evidence similarity."
        )
        lines.append(
            "Script 135 confirms that these cases should be manually reviewed before the benchmark framework is used as a regression gate."
        )
    else:
        lines.append(
            "No weak benchmark pass cases were identified. The benchmark set appears stable for regression use."
        )
    lines.append("")

    lines.append("Recommended Next Stage")
    lines.append("-" * 100)
    lines.append(
        "After reviewing the listed cases, proceed to Script 136 Benchmark Regression Suite only if weak evidence cases are accepted, corrected, or excluded."
    )

    return "\n".join(lines)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    raw = load_json(INPUT_JSON)
    all_results = get_results(raw)

    review_results = [
        record for record in all_results
        if str(record.get("recommendation", "")).upper() == "REVIEW"
        or str(record.get("reliability", "")).upper() in {"SUSPECT_MATCH", "REVIEW_PASS", "REVIEW"}
    ]

    analyses = [analyze_record(record) for record in review_results]

    payload = {
        "script": "135_benchmark_failure_analyzer.py",
        "generated": datetime.now().isoformat(timespec="seconds"),
        "input": str(INPUT_JSON),
        "total_script_134_cases": len(all_results),
        "review_cases_found": len(review_results),
        "failure_cases": analyses,
    }

    write_json(OUTPUT_JSON, payload)
    write_jsonl(OUTPUT_JSONL, analyses)

    report = build_report(all_results, review_results, analyses)
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        f.write(report)

    print("")
    print("Benchmark Failure Analyzer 135")
    print("=" * 80)
    print("Status: PASSED")
    print(f"Script 134 total cases:        {len(all_results)}")
    print(f"Script 134 review cases found: {len(review_results)}")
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
