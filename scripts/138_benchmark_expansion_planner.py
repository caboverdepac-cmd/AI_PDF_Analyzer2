from __future__ import annotations

import json
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


SCRIPT_NAME = "138_benchmark_expansion_planner.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_PATH = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_regression_suite_136.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
OUTPUT_JSON = OUTPUT_DIR / "benchmark_expansion_plan_138.json"
OUTPUT_JSONL = OUTPUT_DIR / "benchmark_expansion_plan_138.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "138_benchmark_expansion_planner_report.txt"

TARGET_MIN_TOTAL = 30
TARGET_MAX_TOTAL = 50
MIN_TARGET_EXISTING_CATEGORY = 5
MIN_TARGET_MISSING_CORE_CATEGORY = 4

CORE_CATEGORIES = [
    "FOLLOWUP_DECISION",
    "TEST_ORDERING",
    "DIAGNOSIS",
    "CHRONIC_ILLNESS",
    "MEDICATION_MANAGEMENT",
    "PROCEDURE_PLANNING",
    "RISK_DISCUSSION",
]


def safe_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_error_report(error_message: str, details: str = "") -> None:
    lines = []
    lines.append("Benchmark Expansion Planner 138")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Input:     {INPUT_PATH}")
    lines.append("Status:    FAILED")
    lines.append("")
    lines.append("Error")
    lines.append("-" * 100)
    lines.append(error_message)
    lines.append("")

    if details:
        lines.append("Details")
        lines.append("-" * 100)
        lines.append(details)
        lines.append("")

    lines.append("Validation Result")
    lines.append("-" * 100)
    lines.append("Script 138 did not pass validation. Do not advance to Script 139 yet.")

    safe_write_text(OUTPUT_REPORT, "\n".join(lines))


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required input file not found: {path}")

    if path.stat().st_size == 0:
        raise ValueError(f"Input file exists but is empty: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def recursive_find_case_lists(data: Any, path_label: str = "root") -> List[Tuple[str, List[Dict[str, Any]]]]:
    found: List[Tuple[str, List[Dict[str, Any]]]] = []

    if isinstance(data, list):
        dict_items = [item for item in data if isinstance(item, dict)]
        if dict_items:
            found.append((path_label, dict_items))

    elif isinstance(data, dict):
        for key, value in data.items():
            child_path = f"{path_label}.{key}"

            if isinstance(value, list):
                dict_items = [item for item in value if isinstance(item, dict)]
                if dict_items:
                    found.append((child_path, dict_items))

            elif isinstance(value, dict):
                found.extend(recursive_find_case_lists(value, child_path))

    return found


def extract_preferred_case_records(data: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    diagnostics: Dict[str, Any] = {
        "selection_method": "",
        "active_record_path": "",
        "quarantined_record_path": "",
        "candidate_record_lists": [],
    }

    candidate_lists = recursive_find_case_lists(data)

    for path_label, records in candidate_lists:
        diagnostics["candidate_record_lists"].append(f"{path_label}: {len(records)} record(s)")

    if isinstance(data, dict):
        active_records = data.get("active_regression_cases")
        quarantined_records = data.get("quarantined_review_cases")

        if isinstance(active_records, list):
            active_cases = [record for record in active_records if isinstance(record, dict)]

            if isinstance(quarantined_records, list):
                quarantined_cases = [record for record in quarantined_records if isinstance(record, dict)]
            else:
                quarantined_cases = []

            diagnostics["selection_method"] = "preferred_explicit_keys"
            diagnostics["active_record_path"] = "root.active_regression_cases"
            diagnostics["quarantined_record_path"] = "root.quarantined_review_cases"

            return active_cases, quarantined_cases, diagnostics

    if not candidate_lists:
        raise ValueError("No list of dictionary records was found in the input JSON.")

    candidate_lists.sort(key=lambda item: len(item[1]), reverse=True)
    selected_path, selected_records = candidate_lists[0]

    active_cases, quarantined_cases = classify_cases(selected_records)

    diagnostics["selection_method"] = "fallback_auto_classification"
    diagnostics["active_record_path"] = selected_path
    diagnostics["quarantined_record_path"] = "derived_by_status_fields"

    return active_cases, quarantined_cases, diagnostics


def get_category(record: Dict[str, Any]) -> str:
    for key in ["gap_category", "category", "benchmark_category", "case_category"]:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().upper()

    case_id = str(record.get("case_id") or record.get("benchmark_case_id") or record.get("id") or "")
    for category in CORE_CATEGORIES:
        if category in case_id.upper():
            return category

    return "UNKNOWN"


def get_case_id(record: Dict[str, Any], index: int) -> str:
    for key in ["case_id", "benchmark_case_id", "id"]:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return f"UNNAMED_CASE_{index + 1:04d}"


def is_quarantined(record: Dict[str, Any]) -> bool:
    if record.get("quarantined") is True:
        return True

    if record.get("is_quarantined") is True:
        return True

    active_value = record.get("active")
    if active_value is False:
        return True

    include_value = record.get("include")
    if include_value is False:
        return True

    status_values = [
        record.get("status"),
        record.get("validation_status"),
        record.get("case_status"),
        record.get("disposition"),
        record.get("case_disposition"),
    ]

    combined_status = " ".join(str(value).upper() for value in status_values if value is not None)

    exclusion_terms = [
        "QUARANTINE",
        "QUARANTINED",
        "EXCLUDED",
        "INACTIVE",
        "REJECTED",
    ]

    return any(term in combined_status for term in exclusion_terms)


def normalize_cases(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    normalized_cases: List[Dict[str, Any]] = []

    for index, record in enumerate(records):
        normalized = dict(record)
        normalized["_case_id"] = get_case_id(record, index)
        normalized["_category"] = get_category(record)
        normalized_cases.append(normalized)

    return normalized_cases


def classify_cases(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    active_cases: List[Dict[str, Any]] = []
    quarantined_cases: List[Dict[str, Any]] = []

    for index, record in enumerate(records):
        normalized = dict(record)
        normalized["_case_id"] = get_case_id(record, index)
        normalized["_category"] = get_category(record)

        if is_quarantined(record):
            quarantined_cases.append(normalized)
        else:
            active_cases.append(normalized)

    return active_cases, quarantined_cases


def build_targets(active_counts: Counter) -> Dict[str, int]:
    all_categories = sorted(set(CORE_CATEGORIES) | set(active_counts.keys()))
    targets: Dict[str, int] = {}

    for category in all_categories:
        current_count = active_counts.get(category, 0)

        if category == "UNKNOWN":
            targets[category] = current_count
        elif current_count > 0:
            targets[category] = max(current_count, MIN_TARGET_EXISTING_CATEGORY)
        else:
            targets[category] = MIN_TARGET_MISSING_CORE_CATEGORY

    projected_total = sum(targets.values())

    priority_categories = sorted(
        [category for category in targets if category != "UNKNOWN"],
        key=lambda category: (active_counts.get(category, 0), targets[category], category),
    )

    while projected_total < TARGET_MIN_TOTAL and priority_categories:
        for category in priority_categories:
            if projected_total >= TARGET_MIN_TOTAL:
                break
            targets[category] += 1
            projected_total += 1

    return targets


def build_roadmap(active_counts: Counter, targets: Dict[str, int]) -> List[Dict[str, Any]]:
    roadmap = []

    for category, target_count in targets.items():
        current_count = active_counts.get(category, 0)
        additional_needed = max(target_count - current_count, 0)

        if current_count == 0 and category != "UNKNOWN":
            priority = "CRITICAL"
            rationale = "No active validated benchmark cases currently cover this category."
        elif current_count < 3:
            priority = "HIGH"
            rationale = "Very limited active benchmark coverage."
        elif current_count < MIN_TARGET_EXISTING_CATEGORY:
            priority = "MODERATE"
            rationale = "Some active coverage exists, but category remains below target."
        else:
            priority = "MAINTAIN"
            rationale = "Current active coverage meets or exceeds near-term target."

        roadmap.append(
            {
                "category": category,
                "current_active_count": current_count,
                "recommended_target_count": target_count,
                "additional_cases_required": additional_needed,
                "priority": priority,
                "rationale": rationale,
            }
        )

    priority_order = {
        "CRITICAL": 0,
        "HIGH": 1,
        "MODERATE": 2,
        "MAINTAIN": 3,
    }

    roadmap.sort(
        key=lambda row: (
            priority_order.get(row["priority"], 9),
            row["current_active_count"],
            -row["additional_cases_required"],
            row["category"],
        )
    )

    return roadmap


def build_readiness(active_total: int, projected_total: int, active_counts: Counter) -> Dict[str, Any]:
    covered_core = [category for category in CORE_CATEGORIES if active_counts.get(category, 0) > 0]
    missing_core = [category for category in CORE_CATEGORIES if active_counts.get(category, 0) == 0]

    if active_total < 15:
        current_readiness = "VALIDATION_GATE_READY_BUT_NOT_FULL_REGRESSION_READY"
    elif active_total < 30:
        current_readiness = "PARTIAL_REGRESSION_READY"
    else:
        current_readiness = "LARGE_SCALE_REGRESSION_READY"

    if projected_total >= TARGET_MIN_TOTAL and not missing_core:
        projected_readiness = "LARGE_SCALE_REGRESSION_READY_AFTER_EXPANSION"
    elif projected_total >= TARGET_MIN_TOTAL:
        projected_readiness = "COUNT_READY_BUT_CATEGORY_COMPLETENESS_REVIEW_NEEDED"
    else:
        projected_readiness = "EXPANSION_STILL_REQUIRED"

    return {
        "current_readiness": current_readiness,
        "projected_readiness": projected_readiness,
        "covered_core_categories": covered_core,
        "missing_core_categories": missing_core,
    }


def write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_report(plan: Dict[str, Any]) -> None:
    lines = []

    lines.append("Benchmark Expansion Planner 138")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {plan['generated_at']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Input:     {plan['input_file']}")
    lines.append(f"Status:    {plan['status']}")
    lines.append("")

    lines.append("Input Structure Diagnostics")
    lines.append("-" * 100)
    diagnostics = plan["input_diagnostics"]
    lines.append(f"Selection method:       {diagnostics['selection_method']}")
    lines.append(f"Active record path:     {diagnostics['active_record_path']}")
    lines.append(f"Quarantined record path:{diagnostics['quarantined_record_path']:>20}")
    lines.append("")
    for item in diagnostics["candidate_record_lists"]:
        lines.append(f"- {item}")
    lines.append("")

    lines.append("Current Benchmark Summary")
    lines.append("-" * 100)
    lines.append(f"Total cases found:               {plan['summary']['total_cases_found']}")
    lines.append(f"Active regression cases:         {plan['summary']['active_case_count']}")
    lines.append(f"Quarantined cases excluded:      {plan['summary']['quarantined_case_count']}")
    lines.append(f"Target minimum total:            {plan['summary']['target_min_total']}")
    lines.append(f"Target maximum total:            {plan['summary']['target_max_total']}")
    lines.append(f"Additional cases required:       {plan['summary']['total_additional_cases_required']}")
    lines.append(f"Projected total after expansion: {plan['summary']['projected_total_after_expansion']}")
    lines.append("")

    lines.append("Current Active Benchmark Counts By Category")
    lines.append("-" * 100)
    if plan["current_active_counts_by_category"]:
        for category, count in plan["current_active_counts_by_category"].items():
            lines.append(f"{category:<35} {count:>5}")
    else:
        lines.append("No active benchmark cases detected.")
    lines.append("")

    lines.append("Quarantined Benchmark Counts By Category")
    lines.append("-" * 100)
    if plan["quarantined_counts_by_category"]:
        for category, count in plan["quarantined_counts_by_category"].items():
            lines.append(f"{category:<35} {count:>5}")
    else:
        lines.append("No quarantined benchmark cases detected.")
    lines.append("")

    lines.append("Recommended Benchmark Counts By Category")
    lines.append("-" * 100)
    lines.append(f"{'Category':<35} {'Current':>8} {'Target':>8} {'Needed':>8} {'Priority':>12}")
    for row in plan["category_expansion_roadmap"]:
        lines.append(
            f"{row['category']:<35} "
            f"{row['current_active_count']:>8} "
            f"{row['recommended_target_count']:>8} "
            f"{row['additional_cases_required']:>8} "
            f"{row['priority']:>12}"
        )
    lines.append("")

    lines.append("Coverage Gaps")
    lines.append("-" * 100)
    gap_rows = [row for row in plan["category_expansion_roadmap"] if row["additional_cases_required"] > 0]
    if gap_rows:
        for row in gap_rows:
            lines.append(
                f"{row['category']}: add {row['additional_cases_required']} case(s). "
                f"{row['rationale']}"
            )
    else:
        lines.append("No coverage gaps detected.")
    lines.append("")

    lines.append("Expansion Priority Ranking")
    lines.append("-" * 100)
    for index, row in enumerate(plan["category_expansion_roadmap"], start=1):
        lines.append(
            f"{index:>2}. {row['category']:<35} "
            f"Priority: {row['priority']:<10} "
            f"Needed: {row['additional_cases_required']}"
        )
    lines.append("")

    lines.append("Future Benchmark Generation Recommendations")
    lines.append("-" * 100)
    for recommendation in plan["future_generation_recommendations"]:
        lines.append(f"- {recommendation}")
    lines.append("")

    lines.append("Readiness Assessment For Large-Scale Regression Testing")
    lines.append("-" * 100)
    readiness = plan["readiness_assessment"]
    lines.append(f"Current readiness:   {readiness['current_readiness']}")
    lines.append(f"Projected readiness: {readiness['projected_readiness']}")
    lines.append("")
    lines.append("Covered core categories:")
    if readiness["covered_core_categories"]:
        for category in readiness["covered_core_categories"]:
            lines.append(f"- {category}")
    else:
        lines.append("- None")
    lines.append("")
    lines.append("Missing core categories:")
    if readiness["missing_core_categories"]:
        for category in readiness["missing_core_categories"]:
            lines.append(f"- {category}")
    else:
        lines.append("- None")
    lines.append("")

    lines.append("Validation Result")
    lines.append("-" * 100)

    expected_active = 11
    expected_quarantined = 4

    if (
        plan["summary"]["active_case_count"] == expected_active
        and plan["summary"]["quarantined_case_count"] == expected_quarantined
    ):
        lines.append("PASSED")
        lines.append("Script 138 correctly used active_regression_cases and quarantined_review_cases.")
        lines.append("Script 138 produced all required expansion planning outputs.")
    else:
        lines.append("REVIEW_REQUIRED")
        lines.append("Script 138 produced outputs, but the active/quarantined counts do not match the expected validated suite counts.")
        lines.append(f"Expected active cases:      {expected_active}")
        lines.append(f"Detected active cases:      {plan['summary']['active_case_count']}")
        lines.append(f"Expected quarantined cases: {expected_quarantined}")
        lines.append(f"Detected quarantined cases: {plan['summary']['quarantined_case_count']}")

    lines.append("Do not advance to Script 139 until this report is reviewed.")
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))

    safe_write_text(OUTPUT_REPORT, "\n".join(lines))


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        data = load_json(INPUT_PATH)
        active_records, quarantined_records, diagnostics = extract_preferred_case_records(data)

        active_cases = normalize_cases(active_records)
        quarantined_cases = normalize_cases(quarantined_records)

        active_counts = Counter(case["_category"] for case in active_cases)
        quarantined_counts = Counter(case["_category"] for case in quarantined_cases)

        targets = build_targets(active_counts)
        roadmap = build_roadmap(active_counts, targets)

        total_additional_required = sum(row["additional_cases_required"] for row in roadmap)
        projected_total = len(active_cases) + total_additional_required

        recommendations = [
            "Prioritize CRITICAL categories first because they have no active validated benchmark coverage.",
            "Prioritize HIGH categories second because they have too few active cases to protect against regression.",
            "Generate candidate cases from clean, evidence-rich examples rather than metadata-heavy examples.",
            "Require evidence similarity validation before promoting new cases into the active regression suite.",
            "Keep quarantined cases excluded from the production validation gate unless they are rebuilt and revalidated.",
            "Target at least 30 active validated cases before calling the suite broad regression ready.",
            "Use 50 active validated cases as the near-term upper target before provider-wide stress testing.",
        ]

        total_cases_found = len(active_cases) + len(quarantined_cases)

        status = "PASSED"
        if len(active_cases) != 11 or len(quarantined_cases) != 4:
            status = "REVIEW_REQUIRED"

        plan = {
            "script": SCRIPT_NAME,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "status": status,
            "input_file": str(INPUT_PATH),
            "input_diagnostics": diagnostics,
            "summary": {
                "total_cases_found": total_cases_found,
                "active_case_count": len(active_cases),
                "quarantined_case_count": len(quarantined_cases),
                "target_min_total": TARGET_MIN_TOTAL,
                "target_max_total": TARGET_MAX_TOTAL,
                "total_additional_cases_required": total_additional_required,
                "projected_total_after_expansion": projected_total,
            },
            "current_active_counts_by_category": dict(sorted(active_counts.items())),
            "quarantined_counts_by_category": dict(sorted(quarantined_counts.items())),
            "recommended_targets_by_category": dict(sorted(targets.items())),
            "category_expansion_roadmap": roadmap,
            "future_generation_recommendations": recommendations,
            "readiness_assessment": build_readiness(
                active_total=len(active_cases),
                projected_total=projected_total,
                active_counts=active_counts,
            ),
            "active_case_ids": [case["_case_id"] for case in active_cases],
            "quarantined_case_ids": [case["_case_id"] for case in quarantined_cases],
        }

        safe_write_text(OUTPUT_JSON, json.dumps(plan, indent=2, ensure_ascii=False))
        write_jsonl(OUTPUT_JSONL, roadmap)
        write_report(plan)

        print("")
        print("Benchmark Expansion Planner 138")
        print("=" * 100)
        print(f"Status: {status}")
        print(f"Active regression cases:         {len(active_cases)}")
        print(f"Quarantined cases excluded:      {len(quarantined_cases)}")
        print(f"Additional cases required:       {total_additional_required}")
        print(f"Projected total after expansion: {projected_total}")
        print("")
        print("Saved:")
        print(f"  {OUTPUT_JSON}")
        print(f"  {OUTPUT_JSONL}")
        print(f"  {OUTPUT_REPORT}")
        print("")
        print("Open report with:")
        print(f'notepad "{OUTPUT_REPORT}"')

    except Exception as error:
        error_message = f"{type(error).__name__}: {error}"
        details = traceback.format_exc()
        write_error_report(error_message, details)

        print("")
        print("Benchmark Expansion Planner 138")
        print("=" * 100)
        print("Status: FAILED")
        print(error_message)
        print("")
        print("Diagnostic report written to:")
        print(f"  {OUTPUT_REPORT}")
        print("")
        print("Open report with:")
        print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
