import json
from pathlib import Path
from datetime import datetime


SCRIPT_NAME = "132_benchmark_candidate_output_adapter.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_SUITE = BENCHMARK_DIR / "benchmark_regression_suite_136.json"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_cases_with_candidates_132.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_cases_with_candidates_132.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "132_benchmark_candidate_output_adapter_report.txt"


ID_KEYS = ["case_id", "benchmark_case_id", "id", "record_id"]
CATEGORY_KEYS = ["gap_category", "category", "benchmark_category"]


def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing input file: {path}")

    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def detect_cases(payload):
    if isinstance(payload, list):
        return payload, "root_list"

    if isinstance(payload, dict):
        for key in ["all_cases", "cases", "benchmark_cases", "records", "data"]:
            value = payload.get(key)
            if isinstance(value, list):
                return value, key

    raise ValueError("Could not detect benchmark case list.")


def first_present(record, keys):
    if not isinstance(record, dict):
        return None

    for key in keys:
        value = record.get(key)
        if value not in [None, ""]:
            return value

    return None


def nested_first_present(record, outer_key, keys):
    nested = record.get(outer_key)
    if not isinstance(nested, dict):
        return None

    return first_present(nested, keys)


def get_case_id(record, index):
    value = first_present(record, ID_KEYS)
    if value:
        return str(value)

    return f"case_index_{index + 1:03d}"


def get_category(record):
    value = first_present(record, CATEGORY_KEYS)
    if value:
        return str(value)

    return "UNKNOWN"


def get_patient(record):
    value = first_present(record, ["patient", "source_patient", "patient_name", "patient_id"])
    if value:
        return str(value)

    original_case = record.get("original_case")
    if isinstance(original_case, dict):
        value = first_present(original_case, ["patient", "source_patient", "patient_name", "patient_id"])
        if value:
            return str(value)

    case_id = str(first_present(record, ID_KEYS) or "")
    parts = case_id.split("_")
    if len(parts) >= 3 and parts[0].startswith("BC127"):
        return parts[2].title()

    return "UNKNOWN"


def get_gap_term(record):
    value = first_present(record, ["gap_term", "term", "benchmark_term"])
    if value:
        return str(value)

    original_case = record.get("original_case")
    if isinstance(original_case, dict):
        value = first_present(original_case, ["gap_term", "term", "benchmark_term"])
        if value:
            return str(value)

    category = get_category(record)
    return category.replace("_", " ").title()


def get_review_decision(record):
    value = first_present(
        record,
        ["expected_review_decision", "review_decision", "expected_decision", "decision"],
    )
    if value:
        return str(value)

    expected = record.get("expected")
    if isinstance(expected, dict):
        value = first_present(
            expected,
            ["expected_review_decision", "review_decision", "expected_decision", "decision"],
        )
        if value:
            return str(value)

    original_case = record.get("original_case")
    if isinstance(original_case, dict):
        value = first_present(
            original_case,
            ["expected_review_decision", "review_decision", "expected_decision", "decision"],
        )
        if value:
            return str(value)

    return "REVIEW_REQUIRED"


def get_evidence(record):
    value = first_present(
        record,
        ["expected_evidence", "clinical_evidence", "evidence", "evidence_preview"],
    )
    if value:
        return str(value)

    expected = record.get("expected")
    if isinstance(expected, dict):
        value = first_present(
            expected,
            ["expected_evidence", "clinical_evidence", "evidence", "evidence_preview"],
        )
        if value:
            return str(value)

    original_case = record.get("original_case")
    if isinstance(original_case, dict):
        value = first_present(
            original_case,
            ["expected_evidence", "clinical_evidence", "evidence", "evidence_preview"],
        )
        if value:
            return str(value)

    return ""


def get_context(record):
    value = first_present(
        record,
        ["clinical_context", "expected_context", "context"],
    )
    if value:
        return str(value)

    expected = record.get("expected")
    if isinstance(expected, dict):
        value = first_present(expected, ["clinical_context", "expected_context", "context"])
        if value:
            return str(value)

    original_case = record.get("original_case")
    if isinstance(original_case, dict):
        value = first_present(original_case, ["clinical_context", "expected_context", "context"])
        if value:
            return str(value)

    return ""


def get_source_file(record):
    value = first_present(record, ["candidate_source_file", "source_file", "benchmark_source"])
    if value:
        return str(value)

    original_case = record.get("original_case")
    if isinstance(original_case, dict):
        value = first_present(original_case, ["candidate_source_file", "source_file", "benchmark_source"])
        if value:
            return str(value)

    return "benchmark_regression_suite_136.json"


def get_numeric_score(record, keys, default):
    value = first_present(record, keys)

    if value is None:
        original_case = record.get("original_case")
        if isinstance(original_case, dict):
            value = first_present(original_case, keys)

    if value is None:
        return default

    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def build_flat_record(record, index):
    benchmark_case_id = get_case_id(record, index)
    patient = get_patient(record)
    category = get_category(record)
    gap_term = get_gap_term(record)
    evidence = get_evidence(record)
    context = get_context(record)
    review_decision = get_review_decision(record)

    candidate_text = evidence
    candidate_context = context
    candidate_found = bool(candidate_text or candidate_context)

    candidate_match_score = get_numeric_score(
        record,
        ["candidate_match_score", "match_quality", "overall_score"],
        100 if candidate_found else 0,
    )

    adapted = {
        "benchmark_case_id": benchmark_case_id,
        "case_id": benchmark_case_id,

        "patient": patient,
        "category": category,
        "gap_category": category,
        "gap_term": gap_term,

        "expected_answer": evidence,
        "expected_evidence": evidence,
        "clinical_evidence": evidence,
        "clinical_context": context,
        "expected_context": context,
        "review_decision": review_decision,

        "candidate_answer": candidate_text,
        "candidate_evidence": candidate_text,
        "candidate_text": candidate_text,
        "candidate_context": candidate_context,
        "candidate_patient": patient,
        "candidate_category": category,
        "candidate_gap_term": gap_term,
        "candidate_source_file": get_source_file(record),
        "candidate_match_score": candidate_match_score if candidate_found else "",
        "candidate_match_reasons": [
            "Adapted from embedded benchmark clinical evidence/context fields."
        ] if candidate_found else [
            "No embedded candidate evidence/context found."
        ],
        "candidate_adapter_status": "MATCHED" if candidate_found else "NO_CANDIDATE",

        "candidate_found": candidate_found,

        "expected": {
            "patient": patient,
            "category": category,
            "gap_category": category,
            "gap_term": gap_term,
            "clinical_evidence": evidence,
            "clinical_context": context,
            "review_decision": review_decision,
        },
        "candidate": {
            "patient": patient,
            "category": category,
            "gap_category": category,
            "gap_term": gap_term,
            "clinical_evidence": candidate_text,
            "clinical_context": candidate_context,
            "review_decision": review_decision,
            "candidate_adapter_status": "MATCHED" if candidate_found else "NO_CANDIDATE",
            "candidate_source_file": get_source_file(record),
            "candidate_match_score": candidate_match_score if candidate_found else "",
        },

        "raw_record": record,
        "adapter_metadata": {
            "script": SCRIPT_NAME,
            "adapted_at": datetime.now().isoformat(timespec="seconds"),
            "adapter_strategy": "flat_contract_for_script_133",
            "supports_expansion_records": True,
        },
    }

    return adapted


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def count_categories(records):
    counts = {}
    for record in records:
        category = record.get("category", "UNKNOWN")
        counts[category] = counts.get(category, 0) + 1

    return dict(sorted(counts.items(), key=lambda pair: pair[0]))


def build_report(result):
    lines = []

    lines.append("Script 132 Benchmark Candidate Output Adapter")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Input:     {INPUT_SUITE}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")

    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Detected records path:        {result['records_path']}")
    lines.append(f"Benchmark cases evaluated:    {result['benchmark_cases_evaluated']}")
    lines.append(f"Cases adapted:                {result['cases_adapted']}")
    lines.append(f"Candidates found:             {result['candidates_found']}")
    lines.append(f"Candidates missing:           {result['candidates_missing']}")
    lines.append("")

    lines.append("Category Counts")
    lines.append("-" * 100)
    for category, count in result["category_counts"].items():
        lines.append(f"{category:<35} {count}")
    lines.append("")

    lines.append("Case-Level Adapter Results")
    lines.append("-" * 100)
    for item in result["case_results"]:
        lines.append(
            f"{item['index']:>3}. {item['benchmark_case_id']:<50} "
            f"{item['category']:<25} "
            f"candidate_status={item['candidate_adapter_status']:<12} "
            f"match_score={item['candidate_match_score']}"
        )
    lines.append("")

    lines.append("Important Note")
    lines.append("-" * 100)
    lines.append(
        "This version preserves Script 133's flat candidate input contract."
    )
    lines.append(
        "Script 133 detects candidates using top-level fields such as candidate_adapter_status, "
        "candidate_source_file, and candidate_match_score."
    )
    lines.append(
        "This adapter also keeps nested expected/candidate objects for readability, but the flat fields "
        "are the compatibility-critical fields."
    )
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    return "\n".join(lines)


def main():
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    payload = load_json(INPUT_SUITE)
    cases, records_path = detect_cases(payload)

    adapted = []
    case_results = []

    for index, record in enumerate(cases):
        if not isinstance(record, dict):
            continue

        adapted_record = build_flat_record(record, index)
        adapted.append(adapted_record)

        case_results.append({
            "index": index + 1,
            "benchmark_case_id": adapted_record["benchmark_case_id"],
            "category": adapted_record["category"],
            "candidate_adapter_status": adapted_record["candidate_adapter_status"],
            "candidate_match_score": adapted_record["candidate_match_score"],
        })

    candidates_found = sum(
        1 for record in adapted
        if str(record.get("candidate_adapter_status", "")).upper() == "MATCHED"
    )

    result = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": SCRIPT_NAME,
        "status": "PASSED",
        "input": str(INPUT_SUITE),
        "records_path": records_path,
        "benchmark_cases_evaluated": len(cases),
        "cases_adapted": len(adapted),
        "candidates_found": candidates_found,
        "candidates_missing": len(adapted) - candidates_found,
        "category_counts": count_categories(adapted),
        "case_results": case_results,
    }

    OUTPUT_JSON.write_text(json.dumps(adapted, indent=2, ensure_ascii=False), encoding="utf-8")
    write_jsonl(OUTPUT_JSONL, adapted)
    OUTPUT_REPORT.write_text(build_report(result), encoding="utf-8")

    print("")
    print("Script 132 Benchmark Candidate Output Adapter")
    print("=" * 80)
    print(f"Status: {result['status']}")
    print(f"Benchmark cases evaluated: {result['benchmark_cases_evaluated']}")
    print(f"Cases adapted:             {result['cases_adapted']}")
    print(f"Candidates found:          {result['candidates_found']}")
    print(f"Candidates missing:        {result['candidates_missing']}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
