from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    PROJECT_ROOT
    / "analytics"
    / "manual_adjudication"
    / "manual_adjudication_results.json"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "analytics"
    / "final_provider_accuracy"
)

OUTPUT_JSON = OUTPUT_DIR / "final_provider_accuracy_report.json"
OUTPUT_CSV = OUTPUT_DIR / "final_provider_accuracy_report.csv"
OUTPUT_TXT = OUTPUT_DIR / "final_provider_accuracy_report.txt"


def load_json(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Missing required input file: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def calculate_summary(results):
    total = len(results)

    provider_correct = sum(
        1 for row in results
        if row.get("provider_correct") is True
    )

    engine_correct = sum(
        1 for row in results
        if row.get("engine_correct") is True
    )

    both_acceptable = sum(
        1 for row in results
        if row.get("manual_outcome") == "BOTH_ACCEPTABLE"
    )

    provider_accuracy = (
        round((provider_correct / total) * 100, 1)
        if total
        else 0.0
    )

    engine_accuracy = (
        round((engine_correct / total) * 100, 1)
        if total
        else 0.0
    )

    return {
        "total_cases": total,
        "provider_correct_count": provider_correct,
        "engine_correct_count": engine_correct,
        "both_acceptable_count": both_acceptable,
        "provider_accuracy_percent": provider_accuracy,
        "engine_accuracy_percent": engine_accuracy,
    }


def identify_extraction_failures(results):
    failures = []

    for row in results:
        manual_outcome = str(row.get("manual_outcome", "")).upper()
        provider_correct = row.get("provider_correct") is True
        engine_correct = row.get("engine_correct") is True

        if manual_outcome == "PROVIDER_CORRECT" and provider_correct and not engine_correct:
            failures.append(row)

    return failures


def identify_engine_strength_cases(results):
    return [
        row
        for row in results
        if row.get("engine_correct") is True
    ]


def save_csv(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "case_number",
        "patient_name",
        "encounter_id",
        "date_of_service",
        "provider_em",
        "engine_em",
        "manual_outcome",
        "provider_correct",
        "engine_correct",
        "reason",
        "evidence_relied_on",
        "calibration_note",
    ]

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for row in rows:
            writer.writerow(
                {
                    field: row.get(field, "")
                    for field in fieldnames
                }
            )


def save_txt_report(
    path: Path,
    summary: dict,
    results: list,
    extraction_failures: list,
    engine_strengths: list,
):
    lines = []

    lines.append("FINAL PROVIDER ACCURACY VALIDATION REPORT")
    lines.append("=" * 100)
    lines.append(
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )
    lines.append("")

    lines.append("Executive Summary")
    lines.append("-" * 100)
    lines.append(
        "This report is based on manually adjudicated provider "
        "accuracy review cases."
    )
    lines.append(
        "Manual adjudication is considered the authoritative truth set."
    )
    lines.append("")

    lines.append("Overall Results")
    lines.append("-" * 100)
    lines.append(
        f"Total Adjudicated Cases: "
        f"{summary['total_cases']}"
    )
    lines.append(
        f"Provider Correct: "
        f"{summary['provider_correct_count']}"
    )
    lines.append(
        f"Engine Correct: "
        f"{summary['engine_correct_count']}"
    )
    lines.append(
        f"Both Acceptable: "
        f"{summary['both_acceptable_count']}"
    )
    lines.append("")
    lines.append(
        f"Provider Accuracy: "
        f"{summary['provider_accuracy_percent']}%"
    )
    lines.append(
        f"Engine Accuracy: "
        f"{summary['engine_accuracy_percent']}%"
    )
    lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)

    if summary["engine_accuracy_percent"] > summary["provider_accuracy_percent"]:
        lines.append(
            "The analyzer outperformed provider selections "
            "within the adjudicated disagreement set."
        )
    elif summary["engine_accuracy_percent"] < summary["provider_accuracy_percent"]:
        lines.append(
            "Provider selections outperformed analyzer "
            "recommendations within the adjudicated disagreement set."
        )
    else:
        lines.append(
            "Provider and analyzer performance were equivalent "
            "within the adjudicated disagreement set."
        )

    lines.append("")
    lines.append(
        "The primary improvement opportunity is evidence capture and "
        "source-document extraction fidelity. Several provider-correct "
        "cases involved clinically important complexity that was present "
        "in the source review but not adequately represented in the "
        "automated evidence packet."
    )
    lines.append("")

    lines.append("Evidence Extraction Failure Cases")
    lines.append("-" * 100)

    if extraction_failures:
        for row in extraction_failures:
            lines.append(
                f"{row.get('patient_name')} "
                f"({row.get('encounter_id')})"
            )
    else:
        lines.append("None identified.")

    lines.append("")

    lines.append("Engine Strength Cases")
    lines.append("-" * 100)

    if engine_strengths:
        for row in engine_strengths:
            lines.append(
                f"{row.get('patient_name')} "
                f"({row.get('encounter_id')})"
            )
    else:
        lines.append("None identified.")

    lines.append("")
    lines.append("Detailed Case Review")
    lines.append("-" * 100)

    for row in results:
        lines.append("")
        lines.append(
            f"Case {row.get('case_number')} - "
            f"{row.get('patient_name')}"
        )
        lines.append(
            f"Provider E/M: {row.get('provider_em')}"
        )
        lines.append(
            f"Engine E/M: {row.get('engine_em')}"
        )
        lines.append(
            f"Outcome: {row.get('manual_outcome')}"
        )
        lines.append(
            f"Reason: {row.get('reason')}"
        )

        if row.get("evidence_relied_on"):
            lines.append(
                f"Evidence Relied On: {row.get('evidence_relied_on')}"
            )

        if row.get("calibration_note"):
            lines.append(
                f"Calibration Note: {row.get('calibration_note')}"
            )

    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )


def main():
    print()
    print("Final Provider Accuracy Analytics")
    print("=" * 100)
    print(f"Input:  {INPUT_FILE}")
    print(f"Output: {OUTPUT_DIR}")
    print()

    data = load_json(INPUT_FILE)
    results = data.get("manual_results", [])

    if not results:
        raise ValueError(
            "No manual adjudication results found."
        )

    summary = calculate_summary(results)

    extraction_failures = identify_extraction_failures(
        results
    )

    engine_strengths = identify_engine_strength_cases(
        results
    )

    report = {
        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),
        "project_root": str(PROJECT_ROOT),
        "input_file": str(INPUT_FILE),
        "summary": summary,
        "extraction_failure_cases": [
            {
                "patient_name": row.get("patient_name"),
                "encounter_id": row.get("encounter_id"),
                "provider_em": row.get("provider_em"),
                "engine_em": row.get("engine_em"),
                "reason": row.get("reason"),
                "calibration_note": row.get("calibration_note"),
            }
            for row in extraction_failures
        ],
        "engine_strength_cases": [
            {
                "patient_name": row.get("patient_name"),
                "encounter_id": row.get("encounter_id"),
                "provider_em": row.get("provider_em"),
                "engine_em": row.get("engine_em"),
                "reason": row.get("reason"),
                "calibration_note": row.get("calibration_note"),
            }
            for row in engine_strengths
        ],
        "manual_results": results,
    }

    save_json(OUTPUT_JSON, report)

    save_csv(
        OUTPUT_CSV,
        results,
    )

    save_txt_report(
        OUTPUT_TXT,
        summary,
        results,
        extraction_failures,
        engine_strengths,
    )

    print("Summary")
    print("-" * 100)
    print(
        f"Total Cases:              "
        f"{summary['total_cases']}"
    )
    print(
        f"Provider Correct:         "
        f"{summary['provider_correct_count']}"
    )
    print(
        f"Engine Correct:           "
        f"{summary['engine_correct_count']}"
    )
    print(
        f"Provider Accuracy:        "
        f"{summary['provider_accuracy_percent']}%"
    )
    print(
        f"Engine Accuracy:          "
        f"{summary['engine_accuracy_percent']}%"
    )
    print(
        f"Extraction Failures:      "
        f"{len(extraction_failures)}"
    )
    print(
        f"Engine Strength Cases:    "
        f"{len(engine_strengths)}"
    )
    print()
    print("Outputs")
    print("-" * 100)
    print(f"JSON: {OUTPUT_JSON}")
    print(f"CSV:  {OUTPUT_CSV}")
    print(f"TXT:  {OUTPUT_TXT}")
    print()


if __name__ == "__main__":
    main()