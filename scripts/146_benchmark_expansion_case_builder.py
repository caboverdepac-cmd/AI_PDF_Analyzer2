import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_JSON = BENCHMARK_DIR / "benchmark_ready_review_packet_145.json"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_expansion_cases_146.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_expansion_cases_146.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "146_benchmark_expansion_case_builder_report.txt"


SCRIPT_NAME = "146_benchmark_expansion_case_builder.py"
BENCHMARK_SOURCE = "SOURCE_EXPANSION_145"
CASE_STATUS = "EXPANSION_CANDIDATE"

APPROVED_REVIEW_IDS = {
    "145-CANDIDATE-001",
    "145-CANDIDATE-002",
    "145-CANDIDATE-003",
    "145-CANDIDATE-004",
    "145-CANDIDATE-006",
}

EXCLUDED_REVIEW_IDS = {
    "145-CANDIDATE-005": "Rejected during human review: truncated duplicate of 145-CANDIDATE-004"
}

EXPECTED_REVIEW_DECISION_BY_CATEGORY = {
    "CHRONIC_ILLNESS": "SUPPORTED",
    "PROCEDURE_PLANNING": "SUPPORTED",
    "RISK_DISCUSSION": "SUPPORTED",
}


def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing required input file: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def normalize_text(value):
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def make_preview(text, limit=240):
    text = normalize_text(text)
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."


def safe_slug(value):
    value = normalize_text(value).upper()
    value = re.sub(r"[^A-Z0-9]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value or "UNKNOWN"


def get_expected_review_decision(category):
    return EXPECTED_REVIEW_DECISION_BY_CATEGORY.get(category, "SUPPORTED")


def build_clinical_context(candidate):
    category = normalize_text(candidate.get("category")) or "UNKNOWN"
    evidence = normalize_text(candidate.get("evidence_text"))
    source_review_id = normalize_text(candidate.get("review_id"))

    return (
        f"Source evidence candidate {source_review_id} was retained after source candidate "
        f"quality gating and human review for category {category}. The benchmark task is to "
        f"determine whether the candidate evidence supports the identified clinical gap category. "
        f"Evidence: {evidence}"
    )


def build_case_id(index, category):
    return f"BENCHMARK-EXPANSION-146-{index:03d}-{safe_slug(category)}"


def build_benchmark_case(candidate, index):
    category = normalize_text(candidate.get("category")) or "UNKNOWN"
    evidence = normalize_text(candidate.get("evidence_text"))
    source_review_id = normalize_text(candidate.get("review_id"))

    return {
        "benchmark_case_id": build_case_id(index, category),
        "benchmark_source": BENCHMARK_SOURCE,
        "gap_category": category,
        "clinical_evidence": evidence,
        "clinical_context": build_clinical_context(candidate),
        "expected_review_decision": get_expected_review_decision(category),
        "case_status": CASE_STATUS,
        "source_review_id": source_review_id,
        "source_file": normalize_text(candidate.get("source_file")) or "UNKNOWN",
        "source_patient": normalize_text(candidate.get("patient")) or "UNKNOWN",
        "evidence_preview": make_preview(evidence),
        "generation_metadata": {
            "generated_by": SCRIPT_NAME,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "input_file": str(INPUT_JSON),
            "source_script": "145_benchmark_ready_candidate_reviewer.py",
            "human_review_gate": "APPROVED",
            "excluded_review_ids": EXCLUDED_REVIEW_IDS,
            "notes": [
                "Generated only from human-approved Script 145 candidates.",
                "145-CANDIDATE-005 excluded as truncated duplicate of 145-CANDIDATE-004.",
                "These records are expansion candidates and require validation before production use.",
            ],
        },
    }


def write_json(path, data):
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(
    loaded_count,
    approved_count,
    excluded_count,
    skipped_count,
    benchmark_cases,
    skipped_records,
):
    category_counts = Counter(case["gap_category"] for case in benchmark_cases)

    lines = []
    lines.append("Benchmark Expansion Case Builder 146")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Input:     {INPUT_JSON}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append("Status:    PASSED")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Input Summary")
    lines.append("-" * 100)
    lines.append(f"Candidates loaded:                  {loaded_count}")
    lines.append(f"Approved for expansion:             {approved_count}")
    lines.append(f"Excluded by human review:           {excluded_count}")
    lines.append(f"Skipped:                            {skipped_count}")
    lines.append(f"Benchmark expansion cases created:  {len(benchmark_cases)}")
    lines.append("")
    lines.append("Excluded Review IDs")
    lines.append("-" * 100)
    for review_id, reason in sorted(EXCLUDED_REVIEW_IDS.items()):
        lines.append(f"{review_id}: {reason}")
    lines.append("")
    lines.append("Category Distribution")
    lines.append("-" * 100)
    if category_counts:
        for category, count in sorted(category_counts.items()):
            lines.append(f"{category:<40} {count}")
    else:
        lines.append("No benchmark cases generated.")
    lines.append("")
    lines.append("Generated Benchmark Cases")
    lines.append("-" * 100)

    for case in benchmark_cases:
        lines.append("")
        lines.append(f"Benchmark ID:      {case['benchmark_case_id']}")
        lines.append(f"Source Review ID:  {case['source_review_id']}")
        lines.append(f"Category:          {case['gap_category']}")
        lines.append(f"Expected Decision: {case['expected_review_decision']}")
        lines.append(f"Case Status:       {case['case_status']}")
        lines.append("Evidence Preview:")
        lines.append(f"  {case['evidence_preview']}")

    if skipped_records:
        lines.append("")
        lines.append("Skipped Records")
        lines.append("-" * 100)
        for item in skipped_records:
            lines.append(
                f"{item.get('review_id', 'UNKNOWN')}: {item.get('skip_reason', 'No reason recorded')}"
            )

    lines.append("")
    lines.append("Final Summary")
    lines.append("-" * 100)
    lines.append(
        f"Script 146 generated {len(benchmark_cases)} benchmark expansion candidate records."
    )
    lines.append(
        "These cases are ready for the next validation stage but should not be merged into the "
        "production benchmark corpus until validation passes."
    )
    lines.append("")
    lines.append("Open report with:")
    lines.append(f'notepad "{OUTPUT_REPORT}"')

    return "\n".join(lines)


def main():
    records = load_json(INPUT_JSON)

    if not isinstance(records, list):
        raise ValueError("Input JSON must be a list of Script 145 review packet records.")

    benchmark_cases = []
    skipped_records = []

    approved_count = 0
    excluded_count = 0

    for record in records:
        review_id = normalize_text(record.get("review_id"))

        if review_id in EXCLUDED_REVIEW_IDS:
            excluded_count += 1
            skipped_records.append(
                {
                    "review_id": review_id,
                    "skip_reason": EXCLUDED_REVIEW_IDS[review_id],
                }
            )
            continue

        if review_id not in APPROVED_REVIEW_IDS:
            skipped_records.append(
                {
                    "review_id": review_id or "UNKNOWN",
                    "skip_reason": "Not included in approved human-review ID list.",
                }
            )
            continue

        approved_count += 1
        benchmark_cases.append(
            build_benchmark_case(record, index=len(benchmark_cases) + 1)
        )

    skipped_count = len(skipped_records)

    write_json(OUTPUT_JSON, benchmark_cases)
    write_jsonl(OUTPUT_JSONL, benchmark_cases)

    report = build_report(
        loaded_count=len(records),
        approved_count=approved_count,
        excluded_count=excluded_count,
        skipped_count=skipped_count,
        benchmark_cases=benchmark_cases,
        skipped_records=skipped_records,
    )
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("Benchmark Expansion Case Builder 146")
    print("=" * 80)
    print("Status: PASSED")
    print(f"Candidates loaded: {len(records)}")
    print(f"Benchmark expansion cases created: {len(benchmark_cases)}")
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
