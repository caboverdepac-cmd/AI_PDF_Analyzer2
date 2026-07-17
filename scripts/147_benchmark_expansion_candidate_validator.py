import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_JSON = BENCHMARK_DIR / "benchmark_expansion_cases_146.json"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_expansion_validation_147.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_expansion_validation_147.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "147_benchmark_expansion_candidate_validator_report.txt"

SCRIPT_NAME = "147_benchmark_expansion_candidate_validator.py"

REQUIRED_FIELDS = [
    "benchmark_case_id",
    "benchmark_source",
    "gap_category",
    "clinical_evidence",
    "clinical_context",
    "expected_review_decision",
    "case_status",
    "source_review_id",
    "source_file",
    "generation_metadata",
]

ALLOWED_CATEGORIES = {
    "CHRONIC_ILLNESS",
    "PROCEDURE_PLANNING",
    "RISK_DISCUSSION",
}

ALLOWED_EXPECTED_DECISIONS = {
    "SUPPORTED",
}

EXPECTED_SOURCE = "SOURCE_EXPANSION_145"
EXPECTED_STATUS = "EXPANSION_CANDIDATE"

APPROVED_SOURCE_REVIEW_IDS = {
    "145-CANDIDATE-001",
    "145-CANDIDATE-002",
    "145-CANDIDATE-003",
    "145-CANDIDATE-004",
    "145-CANDIDATE-006",
}

EXCLUDED_SOURCE_REVIEW_IDS = {
    "145-CANDIDATE-005",
}

CONTAMINATION_PATTERNS = [
    r"\bprovider coding review\b",
    r"\bmanual adjudication\b",
    r"\bvalidation summary\b",
    r"\bevidence preview\b",
    r"\bevidence relied on\b",
    r"\breason:\b",
    r"\bcaptured categories\b",
    r"\bduplicate evidence warning\b",
    r"\baudit abstraction\b",
    r"\bnot supported\b",
    r"\bsupported by evidence\b",
    r"\bcoding\b",
    r"\bbilling\b",
    r"\bcpt\b",
    r"\bicd\b",
]

MIN_EVIDENCE_WORDS = 8
MAX_EVIDENCE_WORDS = 140
MIN_CONTEXT_WORDS = 15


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


def fingerprint_text(text):
    text = normalize_text(text).lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def make_preview(text, limit=240):
    text = normalize_text(text)
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."


def detect_contamination(text):
    hits = []
    lowered = normalize_text(text).lower()

    for pattern in CONTAMINATION_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            hits.append(pattern)

    return hits


def validate_case(record, case_id_counts, evidence_fingerprint_counts):
    errors = []
    warnings = []

    for field in REQUIRED_FIELDS:
        if field not in record:
            errors.append(f"Missing required field: {field}")

    benchmark_case_id = normalize_text(record.get("benchmark_case_id"))
    benchmark_source = normalize_text(record.get("benchmark_source"))
    gap_category = normalize_text(record.get("gap_category"))
    clinical_evidence = normalize_text(record.get("clinical_evidence"))
    clinical_context = normalize_text(record.get("clinical_context"))
    expected_review_decision = normalize_text(record.get("expected_review_decision"))
    case_status = normalize_text(record.get("case_status"))
    source_review_id = normalize_text(record.get("source_review_id"))

    if not benchmark_case_id:
        errors.append("benchmark_case_id is blank")
    elif case_id_counts[benchmark_case_id] > 1:
        errors.append("Duplicate benchmark_case_id detected")

    if benchmark_source != EXPECTED_SOURCE:
        errors.append(f"benchmark_source must be {EXPECTED_SOURCE}")

    if gap_category not in ALLOWED_CATEGORIES:
        errors.append(f"Unexpected gap_category: {gap_category}")

    if expected_review_decision not in ALLOWED_EXPECTED_DECISIONS:
        errors.append(f"Unexpected expected_review_decision: {expected_review_decision}")

    if case_status != EXPECTED_STATUS:
        errors.append(f"case_status must be {EXPECTED_STATUS}")

    if source_review_id in EXCLUDED_SOURCE_REVIEW_IDS:
        errors.append(f"Excluded source_review_id was included: {source_review_id}")

    if source_review_id not in APPROVED_SOURCE_REVIEW_IDS:
        errors.append(f"source_review_id was not approved: {source_review_id}")

    evidence_word_count = len(clinical_evidence.split())
    context_word_count = len(clinical_context.split())

    if evidence_word_count < MIN_EVIDENCE_WORDS:
        errors.append(
            f"clinical_evidence is too short: {evidence_word_count} words"
        )

    if evidence_word_count > MAX_EVIDENCE_WORDS:
        warnings.append(
            f"clinical_evidence is long: {evidence_word_count} words"
        )

    if context_word_count < MIN_CONTEXT_WORDS:
        errors.append(
            f"clinical_context is too short: {context_word_count} words"
        )

    evidence_fingerprint = fingerprint_text(clinical_evidence)

    if evidence_fingerprint_counts[evidence_fingerprint] > 1:
        errors.append("Duplicate clinical_evidence fingerprint detected")

    contamination_hits = detect_contamination(
        clinical_evidence + " " + clinical_context
    )

    if contamination_hits:
        errors.append(
            "Possible audit/coding contamination detected: "
            + "; ".join(contamination_hits)
        )

    validation_status = "PASSED"
    if errors:
        validation_status = "FAILED"
    elif warnings:
        validation_status = "PASSED_WITH_WARNINGS"

    return {
        "benchmark_case_id": benchmark_case_id,
        "source_review_id": source_review_id,
        "gap_category": gap_category,
        "expected_review_decision": expected_review_decision,
        "case_status": case_status,
        "evidence_word_count": evidence_word_count,
        "context_word_count": context_word_count,
        "evidence_preview": make_preview(clinical_evidence),
        "validation_status": validation_status,
        "errors": errors,
        "warnings": warnings,
    }


def write_json(path, data):
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(records, validation_results):
    status_counts = Counter(item["validation_status"] for item in validation_results)
    category_counts = Counter(item["gap_category"] for item in validation_results)

    failed = [item for item in validation_results if item["validation_status"] == "FAILED"]
    warnings = [
        item
        for item in validation_results
        if item["validation_status"] == "PASSED_WITH_WARNINGS"
    ]

    overall_status = "PASSED"
    if failed:
        overall_status = "FAILED"
    elif warnings:
        overall_status = "PASSED_WITH_WARNINGS"

    lines = []
    lines.append("Benchmark Expansion Candidate Validator 147")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Input:     {INPUT_JSON}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Status:    {overall_status}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Validation Summary")
    lines.append("-" * 100)
    lines.append(f"Expansion candidates loaded:        {len(records)}")
    lines.append(f"Validation records generated:       {len(validation_results)}")
    lines.append(f"Passed:                             {status_counts.get('PASSED', 0)}")
    lines.append(f"Passed with warnings:               {status_counts.get('PASSED_WITH_WARNINGS', 0)}")
    lines.append(f"Failed:                             {status_counts.get('FAILED', 0)}")
    lines.append("")
    lines.append("Category Distribution")
    lines.append("-" * 100)

    for category, count in sorted(category_counts.items()):
        lines.append(f"{category:<40} {count}")

    lines.append("")
    lines.append("Validation Detail")
    lines.append("-" * 100)

    for item in validation_results:
        lines.append("")
        lines.append(f"Benchmark ID:      {item['benchmark_case_id']}")
        lines.append(f"Source Review ID:  {item['source_review_id']}")
        lines.append(f"Category:          {item['gap_category']}")
        lines.append(f"Expected Decision: {item['expected_review_decision']}")
        lines.append(f"Status:            {item['validation_status']}")
        lines.append(f"Evidence words:    {item['evidence_word_count']}")
        lines.append(f"Context words:     {item['context_word_count']}")

        if item["errors"]:
            lines.append("Errors:")
            for error in item["errors"]:
                lines.append(f"  - {error}")

        if item["warnings"]:
            lines.append("Warnings:")
            for warning in item["warnings"]:
                lines.append(f"  - {warning}")

        lines.append("Evidence Preview:")
        lines.append(f"  {item['evidence_preview']}")

    lines.append("")
    lines.append("Final Summary")
    lines.append("-" * 100)

    if overall_status == "PASSED":
        lines.append(
            "All benchmark expansion candidates passed validation and are ready for the next staging step."
        )
    elif overall_status == "PASSED_WITH_WARNINGS":
        lines.append(
            "Benchmark expansion candidates passed validation with warnings. Review warnings before staging."
        )
    else:
        lines.append(
            "One or more benchmark expansion candidates failed validation. Do not stage or merge until corrected."
        )

    lines.append("")
    lines.append("Open report with:")
    lines.append(f'notepad "{OUTPUT_REPORT}"')

    return "\n".join(lines), overall_status


def main():
    records = load_json(INPUT_JSON)

    if not isinstance(records, list):
        raise ValueError("Input JSON must be a list of Script 146 benchmark expansion cases.")

    case_id_counts = Counter(
        normalize_text(record.get("benchmark_case_id")) for record in records
    )

    evidence_fingerprint_counts = Counter(
        fingerprint_text(record.get("clinical_evidence")) for record in records
    )

    validation_results = [
        validate_case(
            record=record,
            case_id_counts=case_id_counts,
            evidence_fingerprint_counts=evidence_fingerprint_counts,
        )
        for record in records
    ]

    report, overall_status = build_report(records, validation_results)

    output_payload = {
        "script": SCRIPT_NAME,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_file": str(INPUT_JSON),
        "overall_status": overall_status,
        "validation_results": validation_results,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, validation_results)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("Benchmark Expansion Candidate Validator 147")
    print("=" * 80)
    print(f"Status: {overall_status}")
    print(f"Expansion candidates loaded: {len(records)}")
    print(f"Failed: {sum(1 for item in validation_results if item['validation_status'] == 'FAILED')}")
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
