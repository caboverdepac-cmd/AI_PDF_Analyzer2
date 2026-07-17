from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

ANALYTICS_DIR = PROJECT_ROOT / "analytics"
INPUT_FILE = ANALYTICS_DIR / "provider_accuracy_validation.json"

OUTPUT_JSON = ANALYTICS_DIR / "adjudication_results.json"
OUTPUT_CSV = ANALYTICS_DIR / "adjudication_results.csv"
OUTPUT_TXT = ANALYTICS_DIR / "adjudication_summary.txt"


ADJUDICATION_CHOICES = {
    "1": "PROVIDER_CORRECT",
    "2": "ENGINE_CORRECT",
    "3": "BOTH_ACCEPTABLE",
    "4": "INSUFFICIENT_EVIDENCE",
    "5": "SKIP",
}


def load_json(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Missing input file: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_first_present(record, keys, default=""):
    for key in keys:
        value = record.get(key)
        if value not in [None, ""]:
            return value
    return default


def looks_like_encounter_record(record):
    if not isinstance(record, dict):
        return False

    keys = {str(k).lower() for k in record.keys()}

    provider_keys = {
        "provider_em",
        "provider_e_m",
        "provider_documented_em",
        "documented_em",
        "documented_e_m",
        "provider_cpt",
        "provider_billed",
        "provider_billed_em",
    }

    engine_keys = {
        "engine_em",
        "engine_e_m",
        "engine_recommended_em",
        "recommended_em",
        "recommended_e_m",
        "recommended_cpt",
        "engine_recommended",
        "engine_recommended_e_m",
    }

    status_keys = {
        "status",
        "agreement_status",
        "concordance_status",
        "classification",
        "result",
        "validation_status",
    }

    has_provider = bool(keys.intersection(provider_keys))
    has_engine = bool(keys.intersection(engine_keys))
    has_status = bool(keys.intersection(status_keys))

    return (has_provider and has_engine) or has_status


def collect_encounter_records(obj):
    records = []

    if isinstance(obj, list):
        for item in obj:
            records.extend(collect_encounter_records(item))

    elif isinstance(obj, dict):
        if looks_like_encounter_record(obj):
            records.append(obj)

        for value in obj.values():
            if isinstance(value, (list, dict)):
                records.extend(collect_encounter_records(value))

    return records


def normalize_encounters(data):
    records = collect_encounter_records(data)

    unique = []
    seen = set()

    for record in records:
        record_id = (
            str(record.get("encounter_id", ""))
            or str(record.get("note_id", ""))
            or str(record.get("file_id", ""))
            or str(record.get("patient_name", ""))
            or json.dumps(record, sort_keys=True)
        )

        if record_id not in seen:
            seen.add(record_id)
            unique.append(record)

    if not unique:
        raise ValueError(
            "Could not find encounter records in provider_accuracy_validation.json"
        )

    return unique


def is_disagreement(record):
    provider_em = str(
        get_first_present(
            record,
            [
                "provider_em",
                "provider_e_m",
                "provider_documented_em",
                "documented_em",
                "documented_e_m",
                "provider_cpt",
                "provider_billed",
                "provider_billed_em",
            ],
        )
    ).strip()

    engine_em = str(
        get_first_present(
            record,
            [
                "engine_em",
                "engine_e_m",
                "engine_recommended_em",
                "recommended_em",
                "recommended_e_m",
                "recommended_cpt",
                "engine_recommended",
                "engine_recommended_e_m",
            ],
        )
    ).strip()

    status = str(
        get_first_present(
            record,
            [
                "status",
                "agreement_status",
                "concordance_status",
                "classification",
                "result",
                "validation_status",
            ],
        )
    ).upper()

    if provider_em and engine_em and provider_em != engine_em:
        return True

    disagreement_words = [
        "DISAGREE",
        "DISAGREEMENT",
        "OVER_CODED",
        "UNDER_CODED",
        "NON_MATCH",
        "MISMATCH",
        "DIFFERENT",
    ]

    return any(word in status for word in disagreement_words)


def build_case(record, index):
    provider_em = get_first_present(
        record,
        [
            "provider_em",
            "provider_e_m",
            "provider_documented_em",
            "documented_em",
            "documented_e_m",
            "provider_cpt",
            "provider_billed",
            "provider_billed_em",
        ],
        "UNKNOWN",
    )

    engine_em = get_first_present(
        record,
        [
            "engine_em",
            "engine_e_m",
            "engine_recommended_em",
            "recommended_em",
            "recommended_e_m",
            "recommended_cpt",
            "engine_recommended",
            "engine_recommended_e_m",
        ],
        "UNKNOWN",
    )

    patient_name = get_first_present(
        record,
        [
            "patient_name",
            "patient",
            "name",
            "display_name",
            "encounter_name",
        ],
        f"Encounter {index:03d}",
    )

    encounter_id = get_first_present(
        record,
        [
            "encounter_id",
            "note_id",
            "file_id",
            "source_note",
            "encounter",
        ],
        f"encounter_{index:03d}",
    )

    date_of_service = get_first_present(
        record,
        [
            "date_of_service",
            "dos",
            "service_date",
        ],
        "",
    )

    modifier_25_provider = get_first_present(
        record,
        [
            "provider_modifier_25",
            "documented_modifier_25",
            "modifier_25_documented",
        ],
        "",
    )

    modifier_25_engine = get_first_present(
        record,
        [
            "engine_modifier_25",
            "recommended_modifier_25",
            "modifier_25_recommended",
        ],
        "",
    )

    rationale = get_first_present(
        record,
        [
            "rationale",
            "engine_rationale",
            "reasoning",
            "summary",
            "explanation",
        ],
        "",
    )

    original_status = get_first_present(
        record,
        [
            "status",
            "agreement_status",
            "concordance_status",
            "classification",
            "result",
            "validation_status",
        ],
        "",
    )

    return {
        "case_number": index,
        "encounter_id": str(encounter_id),
        "patient_name": str(patient_name),
        "date_of_service": str(date_of_service),
        "provider_em": str(provider_em),
        "engine_em": str(engine_em),
        "provider_modifier_25": str(modifier_25_provider),
        "engine_modifier_25": str(modifier_25_engine),
        "original_concordance_status": str(original_status),
        "engine_rationale": str(rationale),
        "adjudication_result": "",
        "adjudication_notes": "",
        "reviewed_at": "",
    }


def print_case(case, current, total):
    print()
    print("=" * 100)
    print(f"Adjudication Case {current} of {total}")
    print("=" * 100)
    print(f"Patient:             {case['patient_name']}")
    print(f"Encounter ID:        {case['encounter_id']}")

    if case["date_of_service"]:
        print(f"Date of Service:     {case['date_of_service']}")

    print()
    print("E/M Comparison")
    print("-" * 100)
    print(f"Provider billed/documented E/M: {case['provider_em']}")
    print(f"Engine recommended E/M:        {case['engine_em']}")

    if case["provider_modifier_25"] or case["engine_modifier_25"]:
        print()
        print("Modifier 25 Comparison")
        print("-" * 100)
        print(f"Provider Modifier 25: {case['provider_modifier_25']}")
        print(f"Engine Modifier 25:   {case['engine_modifier_25']}")

    if case["original_concordance_status"]:
        print()
        print("Original Concordance Label")
        print("-" * 100)
        print(case["original_concordance_status"])

    if case["engine_rationale"]:
        print()
        print("Available Rationale")
        print("-" * 100)
        print(case["engine_rationale"][:1500])


def prompt_for_adjudication():
    print()
    print("Manual Adjudication")
    print("-" * 100)
    print("1. Provider Correct")
    print("2. Engine Correct")
    print("3. Both Acceptable")
    print("4. Insufficient Evidence")
    print("5. Skip")
    print()

    while True:
        choice = input("Select adjudication result [1-5]: ").strip()
        if choice in ADJUDICATION_CHOICES:
            return ADJUDICATION_CHOICES[choice]
        print("Invalid choice. Please enter 1, 2, 3, 4, or 5.")


def calculate_summary(results):
    reviewed = [
        r for r in results
        if r.get("adjudication_result")
        and r.get("adjudication_result") != "SKIP"
    ]

    total_cases = len(results)
    reviewed_cases = len(reviewed)

    counts = {
        "PROVIDER_CORRECT": 0,
        "ENGINE_CORRECT": 0,
        "BOTH_ACCEPTABLE": 0,
        "INSUFFICIENT_EVIDENCE": 0,
        "SKIP": 0,
    }

    for row in results:
        result = row.get("adjudication_result", "")
        if result in counts:
            counts[result] += 1

    engine_accurate = counts["ENGINE_CORRECT"] + counts["BOTH_ACCEPTABLE"]
    provider_accurate = counts["PROVIDER_CORRECT"] + counts["BOTH_ACCEPTABLE"]

    engine_accuracy = round((engine_accurate / reviewed_cases) * 100, 1) if reviewed_cases else 0.0
    provider_accuracy = round((provider_accurate / reviewed_cases) * 100, 1) if reviewed_cases else 0.0

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_disagreement_cases": total_cases,
        "reviewed_cases": reviewed_cases,
        "skipped_cases": counts["SKIP"],
        "provider_correct": counts["PROVIDER_CORRECT"],
        "engine_correct": counts["ENGINE_CORRECT"],
        "both_acceptable": counts["BOTH_ACCEPTABLE"],
        "insufficient_evidence": counts["INSUFFICIENT_EVIDENCE"],
        "true_engine_accuracy_percent": engine_accuracy,
        "true_provider_accuracy_percent": provider_accuracy,
    }


def save_csv(path: Path, results):
    path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "case_number",
        "encounter_id",
        "patient_name",
        "date_of_service",
        "provider_em",
        "engine_em",
        "provider_modifier_25",
        "engine_modifier_25",
        "original_concordance_status",
        "adjudication_result",
        "adjudication_notes",
        "reviewed_at",
    ]

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for row in results:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def save_txt_summary(path: Path, summary, results):
    lines = []

    lines.append("ADJUDICATION VALIDATION SUMMARY")
    lines.append("=" * 100)
    lines.append(f"Generated: {summary['generated_at']}")
    lines.append("")

    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append("This report measures true adjudication-based validation results.")
    lines.append("It does NOT treat provider/engine disagreement as automatic provider error.")
    lines.append("Manual review determines whether the provider, engine, both, or neither are correct.")
    lines.append("")

    lines.append("Summary Metrics")
    lines.append("-" * 100)
    lines.append(f"Total disagreement cases:        {summary['total_disagreement_cases']}")
    lines.append(f"Reviewed cases:                  {summary['reviewed_cases']}")
    lines.append(f"Skipped cases:                   {summary['skipped_cases']}")
    lines.append("")
    lines.append(f"Provider correct:                {summary['provider_correct']}")
    lines.append(f"Engine correct:                  {summary['engine_correct']}")
    lines.append(f"Both acceptable:                 {summary['both_acceptable']}")
    lines.append(f"Insufficient evidence:           {summary['insufficient_evidence']}")
    lines.append("")
    lines.append(f"True engine accuracy:            {summary['true_engine_accuracy_percent']}%")
    lines.append(f"True provider accuracy:          {summary['true_provider_accuracy_percent']}%")
    lines.append("")

    lines.append("Reviewed Cases")
    lines.append("-" * 100)

    for row in results:
        if not row.get("adjudication_result"):
            continue

        lines.append(f"{row['case_number']:03d}. {row['patient_name']}")
        lines.append(f"     Encounter ID:   {row['encounter_id']}")
        lines.append(f"     Provider E/M:   {row['provider_em']}")
        lines.append(f"     Engine E/M:     {row['engine_em']}")
        lines.append(f"     Result:         {row['adjudication_result']}")

        if row.get("adjudication_notes"):
            lines.append(f"     Notes:          {row['adjudication_notes']}")

        lines.append("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    print()
    print("Adjudication Validation System")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Input:        {INPUT_FILE}")
    print()

    data = load_json(INPUT_FILE)
    encounters = normalize_encounters(data)

    disagreement_cases = []

    for index, record in enumerate(encounters, start=1):
        if isinstance(record, dict) and is_disagreement(record):
            disagreement_cases.append(build_case(record, index))

    print(f"Total encounter-like records found: {len(encounters)}")
    print(f"Disagreement cases found:          {len(disagreement_cases)}")
    print()

    if not disagreement_cases:
        summary = calculate_summary([])
        save_json(
            OUTPUT_JSON,
            {
                "summary": summary,
                "results": [],
            },
        )
        save_csv(OUTPUT_CSV, [])
        save_txt_summary(OUTPUT_TXT, summary, [])
        print("No disagreement cases found.")
        print(f"JSON: {OUTPUT_JSON}")
        print(f"CSV:  {OUTPUT_CSV}")
        print(f"TXT:  {OUTPUT_TXT}")
        return

    existing_results = {}

    if OUTPUT_JSON.exists():
        try:
            prior_data = load_json(OUTPUT_JSON)
            for row in prior_data.get("results", []):
                key = row.get("encounter_id")
                if key:
                    existing_results[key] = row
        except Exception:
            existing_results = {}

    merged_cases = []

    for case in disagreement_cases:
        prior = existing_results.get(case["encounter_id"])
        if prior:
            case.update(prior)
        merged_cases.append(case)

    print("This tool will walk through provider/engine disagreements.")
    print("You will manually adjudicate each case.")
    print("Progress is saved after every case.")
    print()

    for i, case in enumerate(merged_cases, start=1):
        if case.get("adjudication_result") and case["adjudication_result"] != "SKIP":
            continue

        print_case(case, i, len(merged_cases))

        result = prompt_for_adjudication()
        case["adjudication_result"] = result
        case["reviewed_at"] = datetime.now().isoformat(timespec="seconds")

        if result != "SKIP":
            notes = input("Optional adjudication note: ").strip()
            case["adjudication_notes"] = notes

        summary = calculate_summary(merged_cases)

        save_json(
            OUTPUT_JSON,
            {
                "summary": summary,
                "results": merged_cases,
            },
        )
        save_csv(OUTPUT_CSV, merged_cases)
        save_txt_summary(OUTPUT_TXT, summary, merged_cases)

        print()
        print("Progress saved.")
        print(f"JSON: {OUTPUT_JSON}")
        print(f"CSV:  {OUTPUT_CSV}")
        print(f"TXT:  {OUTPUT_TXT}")

    final_summary = calculate_summary(merged_cases)

    save_json(
        OUTPUT_JSON,
        {
            "summary": final_summary,
            "results": merged_cases,
        },
    )
    save_csv(OUTPUT_CSV, merged_cases)
    save_txt_summary(OUTPUT_TXT, final_summary, merged_cases)

    print()
    print("Adjudication Validation Complete")
    print("=" * 100)
    print(f"Total disagreement cases: {final_summary['total_disagreement_cases']}")
    print(f"Reviewed cases:           {final_summary['reviewed_cases']}")
    print(f"True engine accuracy:     {final_summary['true_engine_accuracy_percent']}%")
    print(f"True provider accuracy:   {final_summary['true_provider_accuracy_percent']}%")
    print()
    print("Outputs")
    print("-" * 100)
    print(f"JSON: {OUTPUT_JSON}")
    print(f"CSV:  {OUTPUT_CSV}")
    print(f"TXT:  {OUTPUT_TXT}")


if __name__ == "__main__":
    main()