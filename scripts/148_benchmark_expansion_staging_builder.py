import json
import re
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_CASES_JSON = BENCHMARK_DIR / "benchmark_expansion_cases_146.json"
INPUT_VALIDATION_JSON = BENCHMARK_DIR / "benchmark_expansion_validation_147.json"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_expansion_staging_package_148.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_expansion_staging_package_148.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "148_benchmark_expansion_staging_builder_report.txt"

SCRIPT_NAME = "148_benchmark_expansion_staging_builder.py"
STAGING_STATUS = "STAGED_FOR_FINAL_REVIEW"


def normalize_text(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing required input file: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def make_preview(text, limit=240):
    text = normalize_text(text)

    if len(text) <= limit:
        return text

    return text[:limit].rstrip() + "..."


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_report(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def get_validation_results(validation_payload):
    if not isinstance(validation_payload, dict):
        return []

    results = validation_payload.get("validation_results", [])

    if not isinstance(results, list):
        return []

    return results


def get_validation_status(validation_payload):
    if not isinstance(validation_payload, dict):
        return "INVALID_VALIDATION_PAYLOAD"

    return normalize_text(validation_payload.get("overall_status"))


def validate_inputs(cases, validation_payload):
    errors = []

    if not isinstance(cases, list):
        errors.append("Script 146 cases input must be a list.")
        cases = []

    if not isinstance(validation_payload, dict):
        errors.append("Script 147 validation input must be a dictionary.")
        validation_payload = {}

    validation_status = get_validation_status(validation_payload)

    if validation_status != "PASSED":
        errors.append(
            f"Script 147 validation overall_status must be PASSED. Found: {validation_status}"
        )

    validation_results = get_validation_results(validation_payload)

    if not validation_results:
        errors.append("Script 147 validation_results is missing or empty.")

    failed_validation_records = [
        item
        for item in validation_results
        if normalize_text(item.get("validation_status")) != "PASSED"
    ]

    if failed_validation_records:
        errors.append("One or more Script 147 validation records did not pass.")

    case_ids = {
        normalize_text(item.get("benchmark_case_id"))
        for item in cases
        if isinstance(item, dict)
    }

    validation_case_ids = {
        normalize_text(item.get("benchmark_case_id"))
        for item in validation_results
        if isinstance(item, dict)
    }

    missing_validation = sorted(case_ids - validation_case_ids)
    extra_validation = sorted(validation_case_ids - case_ids)

    if missing_validation:
        errors.append(
            "Cases missing validation records: " + ", ".join(missing_validation)
        )

    if extra_validation:
        errors.append(
            "Validation records without matching cases: " + ", ".join(extra_validation)
        )

    if len(cases) != 5:
        errors.append(f"Expected exactly 5 Script 146 cases. Found: {len(cases)}")

    return errors


def build_staging_record(case):
    benchmark_case_id = normalize_text(case.get("benchmark_case_id"))
    clinical_evidence = normalize_text(case.get("clinical_evidence"))

    return {
        "staging_id": f"STAGED-{benchmark_case_id}",
        "staging_status": STAGING_STATUS,
        "benchmark_case_id": benchmark_case_id,
        "benchmark_source": normalize_text(case.get("benchmark_source")),
        "gap_category": normalize_text(case.get("gap_category")),
        "clinical_evidence": clinical_evidence,
        "clinical_context": normalize_text(case.get("clinical_context")),
        "expected_review_decision": normalize_text(case.get("expected_review_decision")),
        "source_review_id": normalize_text(case.get("source_review_id")),
        "source_file": normalize_text(case.get("source_file")) or "UNKNOWN",
        "source_patient": normalize_text(case.get("source_patient")) or "UNKNOWN",
        "evidence_preview": make_preview(clinical_evidence),
        "staging_metadata": {
            "generated_by": SCRIPT_NAME,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "input_cases_file": str(INPUT_CASES_JSON),
            "input_validation_file": str(INPUT_VALIDATION_JSON),
            "source_case_status": normalize_text(case.get("case_status")),
            "merge_status": "NOT_MERGED",
            "production_benchmark_files_modified": 0,
            "requires_final_human_approval": True,
        },
        "original_case": case,
    }


def build_report(cases, validation_payload, staging_records, input_errors, status):
    category_counts = Counter(item["gap_category"] for item in staging_records)
    decision_counts = Counter(item["expected_review_decision"] for item in staging_records)

    lines = []
    lines.append("Benchmark Expansion Staging Builder 148")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Cases Input:      {INPUT_CASES_JSON}")
    lines.append(f"Validation Input: {INPUT_VALIDATION_JSON}")
    lines.append(f"Script:           {SCRIPT_NAME}")
    lines.append(f"Status:           {status}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Input Validation")
    lines.append("-" * 100)
    lines.append(f"Script 146 cases loaded:              {len(cases) if isinstance(cases, list) else 0}")
    lines.append(f"Script 147 overall status:            {get_validation_status(validation_payload)}")
    lines.append(f"Input validation errors:              {len(input_errors)}")

    if input_errors:
        lines.append("")
        lines.append("Input Errors")
        lines.append("-" * 100)
        for error in input_errors:
            lines.append(f"- {error}")

    lines.append("")
    lines.append("Staging Summary")
    lines.append("-" * 100)
    lines.append(f"Staged benchmark expansion records:   {len(staging_records)}")
    lines.append("Production benchmark files modified:  0")
    lines.append("Merge status:                         NOT_MERGED")
    lines.append("Requires final human approval:        True")
    lines.append("")
    lines.append("Category Distribution")
    lines.append("-" * 100)

    if category_counts:
        for category, count in sorted(category_counts.items()):
            lines.append(f"{category:<40} {count}")
    else:
        lines.append("No staged records.")

    lines.append("")
    lines.append("Expected Decision Distribution")
    lines.append("-" * 100)

    if decision_counts:
        for decision, count in sorted(decision_counts.items()):
            lines.append(f"{decision:<40} {count}")
    else:
        lines.append("No staged records.")

    lines.append("")
    lines.append("Staged Cases")
    lines.append("-" * 100)

    if staging_records:
        for item in staging_records:
            lines.append("")
            lines.append(f"Staging ID:        {item['staging_id']}")
            lines.append(f"Benchmark ID:      {item['benchmark_case_id']}")
            lines.append(f"Source Review ID:  {item['source_review_id']}")
            lines.append(f"Category:          {item['gap_category']}")
            lines.append(f"Expected Decision: {item['expected_review_decision']}")
            lines.append(f"Staging Status:    {item['staging_status']}")
            lines.append("Evidence Preview:")
            lines.append(f"  {item['evidence_preview']}")
    else:
        lines.append("No staged cases generated.")

    lines.append("")
    lines.append("Final Summary")
    lines.append("-" * 100)

    if status == "PASSED":
        lines.append(
            "Script 148 staged the 5 validated benchmark expansion candidates for final human approval."
        )
        lines.append("No production benchmark files were modified.")
    else:
        lines.append(
            "Script 148 did not complete staging. Review the input errors above before continuing."
        )

    lines.append("")
    lines.append("Open report with:")
    lines.append(f'notepad "{OUTPUT_REPORT}"')

    return "\n".join(lines)


def run():
    cases = load_json(INPUT_CASES_JSON)
    validation_payload = load_json(INPUT_VALIDATION_JSON)

    input_errors = validate_inputs(cases, validation_payload)

    if input_errors:
        staging_records = []
        status = "FAILED"
    else:
        staging_records = [build_staging_record(case) for case in cases]
        status = "PASSED"

    output_payload = {
        "script": SCRIPT_NAME,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "status": status,
        "staging_status": STAGING_STATUS,
        "production_benchmark_files_modified": 0,
        "input_cases_file": str(INPUT_CASES_JSON),
        "input_validation_file": str(INPUT_VALIDATION_JSON),
        "input_errors": input_errors,
        "staged_records": staging_records,
    }

    report = build_report(
        cases=cases,
        validation_payload=validation_payload,
        staging_records=staging_records,
        input_errors=input_errors,
        status=status,
    )

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, staging_records)
    write_report(OUTPUT_REPORT, report)

    print("")
    print("Benchmark Expansion Staging Builder 148")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Staged benchmark expansion records: {len(staging_records)}")
    print("Production benchmark files modified: 0")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


def main():
    try:
        run()
    except Exception as error:
        failure_report = []
        failure_report.append("Benchmark Expansion Staging Builder 148")
        failure_report.append("=" * 100)
        failure_report.append("")
        failure_report.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
        failure_report.append(f"Script:    {SCRIPT_NAME}")
        failure_report.append("Status:    FAILED")
        failure_report.append("")
        failure_report.append("Fatal Error")
        failure_report.append("-" * 100)
        failure_report.append(str(error))
        failure_report.append("")
        failure_report.append("Traceback")
        failure_report.append("-" * 100)
        failure_report.append(traceback.format_exc())

        write_report(OUTPUT_REPORT, "\n".join(failure_report))

        print("")
        print("Benchmark Expansion Staging Builder 148")
        print("=" * 80)
        print("Status: FAILED")
        print(f"Error: {error}")
        print("")
        print("Failure report written to:")
        print(f"- {OUTPUT_REPORT}")

        raise


if __name__ == "__main__":
    main()
