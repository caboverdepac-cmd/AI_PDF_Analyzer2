from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SCRIPT_ID = "149"
SCRIPT_NAME = "Benchmark Expansion Merge Planner"
SCRIPT_FILENAME = "149_benchmark_expansion_merge_planner.py"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_EXECUTION_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
TRAINING_DATASET_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

STAGING_INPUT = BENCHMARK_EXECUTION_DIR / "benchmark_expansion_staging_package_148.json"

EXISTING_CORPUS_CANDIDATES = [
    BENCHMARK_EXECUTION_DIR / "benchmark_regression_suite_136.json",
    TRAINING_DATASET_DIR / "benchmark_cases_127.json",
    BENCHMARK_EXECUTION_DIR / "benchmark_cases_127.json",
]

OUTPUT_JSON = BENCHMARK_EXECUTION_DIR / "benchmark_expansion_merge_plan_149.json"
OUTPUT_JSONL = BENCHMARK_EXECUTION_DIR / "benchmark_expansion_merge_plan_149.jsonl"
OUTPUT_REPORT = BENCHMARK_EXECUTION_DIR / "149_benchmark_expansion_merge_planner_report.txt"


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).lower().strip()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^a-z0-9\s]", "", text)
    return text.strip()


def short_text(value: Any, limit: int = 110) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def get_first(record: Dict[str, Any], keys: List[str], default: Any = "") -> Any:
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
    return default


def flatten_possible_records(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]

    if not isinstance(payload, dict):
        return []

    preferred_keys = [
        "records",
        "benchmark_records",
        "benchmark_cases",
        "cases",
        "staged_records",
        "staging_records",
        "expansion_records",
        "validation_records",
        "regression_cases",
        "active_cases",
    ]

    for key in preferred_keys:
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]

    discovered: List[Dict[str, Any]] = []

    def walk(value: Any) -> None:
        if isinstance(value, list):
            dict_items = [item for item in value if isinstance(item, dict)]
            if dict_items:
                discovered.extend(dict_items)
        elif isinstance(value, dict):
            for child in value.values():
                walk(child)

    walk(payload)
    return discovered


def extract_staged_records(payload: Any) -> List[Dict[str, Any]]:
    records = flatten_possible_records(payload)

    staged = []
    for index, record in enumerate(records, start=1):
        merge_status = str(get_first(record, ["merge_status", "staging_status"], "")).upper()
        requires_approval = get_first(record, ["requires_final_human_approval", "requires_human_approval"], None)

        if records and (
            merge_status in {"NOT_MERGED", "STAGED", "READY_FOR_MERGE", ""}
            or requires_approval is not None
        ):
            staged.append(record)

    if staged:
        return staged

    return records


def find_existing_corpus() -> Tuple[Path, Any, List[Dict[str, Any]]]:
    checked_paths = []

    for path in EXISTING_CORPUS_CANDIDATES:
        checked_paths.append(str(path))
        if not path.exists():
            continue

        payload = load_json(path)
        records = flatten_possible_records(payload)

        if records:
            return path, payload, records

    raise FileNotFoundError(
        "Could not locate an existing benchmark corpus. Checked:\n"
        + "\n".join(checked_paths)
    )


def canonical_record(record: Dict[str, Any], source_label: str, index: int) -> Dict[str, Any]:
    category = get_first(
        record,
        [
            "gap_category",
            "category",
            "benchmark_category",
            "case_category",
            "clinical_category",
        ],
        "UNKNOWN",
    )

    patient = get_first(
        record,
        [
            "patient",
            "patient_name",
            "patient_identifier",
            "source_patient",
            "case_patient",
        ],
        "",
    )

    gap_term = get_first(
        record,
        [
            "gap_term",
            "term",
            "finding",
            "benchmark_term",
            "clinical_term",
            "case_term",
        ],
        "",
    )

    evidence = get_first(
        record,
        [
            "clinical_evidence",
            "evidence",
            "source_evidence",
            "benchmark_evidence",
            "answer",
            "rebuilt_answer",
        ],
        "",
    )

    context = get_first(
        record,
        [
            "clinical_context",
            "context",
            "source_context",
            "benchmark_context",
            "answer_context",
        ],
        "",
    )

    case_id = get_first(
        record,
        [
            "case_id",
            "benchmark_case_id",
            "id",
            "record_id",
            "staging_id",
            "candidate_id",
        ],
        f"{source_label}_{index:03d}",
    )

    normalized_evidence = normalize_text(evidence)
    normalized_context = normalize_text(context)
    normalized_gap_term = normalize_text(gap_term)
    normalized_patient = normalize_text(patient)
    normalized_category = normalize_text(category)

    exact_key = "|".join(
        [
            normalized_category,
            normalized_patient,
            normalized_gap_term,
            normalized_evidence,
        ]
    )

    evidence_key = "|".join(
        [
            normalized_category,
            normalized_evidence,
        ]
    )

    semantic_key = "|".join(
        [
            normalized_category,
            normalized_gap_term,
            normalized_evidence[:160],
        ]
    )

    return {
        "source_label": source_label,
        "source_index": index,
        "case_id": str(case_id),
        "category": str(category),
        "patient": str(patient),
        "gap_term": str(gap_term),
        "clinical_evidence": str(evidence),
        "clinical_context": str(context),
        "normalized_category": normalized_category,
        "normalized_patient": normalized_patient,
        "normalized_gap_term": normalized_gap_term,
        "normalized_evidence": normalized_evidence,
        "normalized_context": normalized_context,
        "exact_key": exact_key,
        "evidence_key": evidence_key,
        "semantic_key": semantic_key,
        "raw_record": record,
    }


def similarity_score(a: str, b: str) -> int:
    a_tokens = set(a.split())
    b_tokens = set(b.split())

    if not a_tokens or not b_tokens:
        return 0

    overlap = len(a_tokens & b_tokens)
    union = len(a_tokens | b_tokens)

    return round((overlap / union) * 100)


def analyze_overlaps(
    existing: List[Dict[str, Any]],
    staged: List[Dict[str, Any]],
) -> Dict[str, Any]:
    existing_exact = defaultdict(list)
    existing_evidence = defaultdict(list)
    existing_semantic = defaultdict(list)

    for record in existing:
        existing_exact[record["exact_key"]].append(record)
        existing_evidence[record["evidence_key"]].append(record)
        existing_semantic[record["semantic_key"]].append(record)

    staged_exact = defaultdict(list)
    staged_evidence = defaultdict(list)

    for record in staged:
        staged_exact[record["exact_key"]].append(record)
        staged_evidence[record["evidence_key"]].append(record)

    overlap_records = []
    duplicate_records = []

    for staged_record in staged:
        exact_matches = existing_exact.get(staged_record["exact_key"], [])
        evidence_matches = existing_evidence.get(staged_record["evidence_key"], [])
        semantic_matches = existing_semantic.get(staged_record["semantic_key"], [])

        best_similarity = 0
        best_similarity_match = None

        for existing_record in existing:
            if existing_record["normalized_category"] != staged_record["normalized_category"]:
                continue

            score = similarity_score(
                staged_record["normalized_evidence"],
                existing_record["normalized_evidence"],
            )

            if score > best_similarity:
                best_similarity = score
                best_similarity_match = existing_record

        overlap_type = "NONE"
        blocking_duplicate = False

        if exact_matches:
            overlap_type = "EXACT_DUPLICATE"
            blocking_duplicate = True
        elif evidence_matches:
            overlap_type = "EVIDENCE_DUPLICATE"
            blocking_duplicate = True
        elif semantic_matches:
            overlap_type = "SEMANTIC_DUPLICATE"
            blocking_duplicate = True
        elif best_similarity >= 90:
            overlap_type = "HIGH_SIMILARITY_OVERLAP"
            blocking_duplicate = True
        elif best_similarity >= 75:
            overlap_type = "MODERATE_SIMILARITY_REVIEW"

        overlap_record = {
            "staged_case_id": staged_record["case_id"],
            "staged_category": staged_record["category"],
            "staged_gap_term": staged_record["gap_term"],
            "staged_evidence_preview": short_text(staged_record["clinical_evidence"]),
            "overlap_type": overlap_type,
            "blocking_duplicate": blocking_duplicate,
            "exact_match_count": len(exact_matches),
            "evidence_match_count": len(evidence_matches),
            "semantic_match_count": len(semantic_matches),
            "best_similarity_score": best_similarity,
            "best_similarity_existing_case_id": (
                best_similarity_match["case_id"] if best_similarity_match else ""
            ),
            "best_similarity_existing_evidence_preview": (
                short_text(best_similarity_match["clinical_evidence"])
                if best_similarity_match
                else ""
            ),
            "recommended_action": (
                "EXCLUDE_FROM_MERGE"
                if blocking_duplicate
                else "REVIEW_BEFORE_MERGE"
                if overlap_type == "MODERATE_SIMILARITY_REVIEW"
                else "READY_TO_MERGE"
            ),
        }

        overlap_records.append(overlap_record)

        if blocking_duplicate:
            duplicate_records.append(overlap_record)

    internal_staged_duplicates = []

    for key, records in staged_exact.items():
        if len(records) > 1:
            internal_staged_duplicates.append(
                {
                    "duplicate_type": "STAGED_INTERNAL_EXACT_DUPLICATE",
                    "duplicate_key": key,
                    "case_ids": [record["case_id"] for record in records],
                    "count": len(records),
                }
            )

    for key, records in staged_evidence.items():
        if len(records) > 1:
            internal_staged_duplicates.append(
                {
                    "duplicate_type": "STAGED_INTERNAL_EVIDENCE_DUPLICATE",
                    "duplicate_key": key,
                    "case_ids": [record["case_id"] for record in records],
                    "count": len(records),
                }
            )

    return {
        "overlap_records": overlap_records,
        "blocking_duplicates": duplicate_records,
        "internal_staged_duplicates": internal_staged_duplicates,
    }


def category_counts(records: List[Dict[str, Any]]) -> Dict[str, int]:
    return dict(sorted(Counter(record["category"] for record in records).items()))


def build_report(plan: Dict[str, Any]) -> str:
    lines = []

    lines.append(f"{SCRIPT_NAME} {SCRIPT_ID}")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {plan['generated_at']}")
    lines.append(f"Script:    {SCRIPT_FILENAME}")
    lines.append(f"Status:    {plan['status']}")
    lines.append("")
    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Staging package:         {plan['inputs']['staging_package']}")
    lines.append(f"Existing benchmark file: {plan['inputs']['existing_benchmark_corpus']}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 100)
    lines.append("Production benchmark files modified: 0")
    lines.append("Merge performed:                       NO")
    lines.append("Read-only planning stage:              YES")
    lines.append("")
    lines.append("Existing Benchmark Counts")
    lines.append("-" * 100)
    lines.append(f"Existing benchmark records: {plan['existing_summary']['total_records']}")
    for category, count in plan["existing_summary"]["category_counts"].items():
        lines.append(f"  {category:<35} {count}")
    lines.append("")
    lines.append("Staged Benchmark Counts")
    lines.append("-" * 100)
    lines.append(f"Staged benchmark records: {plan['staged_summary']['total_records']}")
    for category, count in plan["staged_summary"]["category_counts"].items():
        lines.append(f"  {category:<35} {count}")
    lines.append("")
    lines.append("Overlap Analysis")
    lines.append("-" * 100)
    lines.append(f"Blocking duplicates:          {plan['overlap_summary']['blocking_duplicate_count']}")
    lines.append(f"Internal staged duplicates:   {plan['overlap_summary']['internal_staged_duplicate_count']}")
    lines.append(f"Ready-to-merge records:       {plan['overlap_summary']['ready_to_merge_count']}")
    lines.append(f"Review-before-merge records:  {plan['overlap_summary']['review_before_merge_count']}")
    lines.append("")
    lines.append("Staged Record Merge Recommendations")
    lines.append("-" * 100)

    for item in plan["overlap_analysis"]["overlap_records"]:
        lines.append(f"Case: {item['staged_case_id']}")
        lines.append(f"  Category:       {item['staged_category']}")
        lines.append(f"  Gap term:       {item['staged_gap_term']}")
        lines.append(f"  Evidence:       {item['staged_evidence_preview']}")
        lines.append(f"  Overlap type:   {item['overlap_type']}")
        lines.append(f"  Similarity:     {item['best_similarity_score']}")
        lines.append(f"  Recommendation: {item['recommended_action']}")
        if item["best_similarity_existing_case_id"]:
            lines.append(f"  Best match:     {item['best_similarity_existing_case_id']}")
            lines.append(f"  Match evidence: {item['best_similarity_existing_evidence_preview']}")
        lines.append("")

    lines.append("Projected Category Counts After Merge")
    lines.append("-" * 100)
    for category, detail in plan["category_impact_analysis"].items():
        lines.append(
            f"{category:<35} existing={detail['existing_count']:<4} "
            f"staged={detail['staged_count']:<4} "
            f"projected={detail['projected_count_after_merge']:<4}"
        )
    lines.append("")
    lines.append("Merge Readiness Assessment")
    lines.append("-" * 100)
    lines.append(f"Merge readiness: {plan['merge_readiness']['readiness']}")
    lines.append(f"Reason:          {plan['merge_readiness']['reason']}")
    lines.append("")
    lines.append("Recommended Merge Actions")
    lines.append("-" * 100)
    for action in plan["recommended_merge_actions"]:
        lines.append(f"- {action}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    return "\n".join(lines)


def main() -> None:
    generated_at = now_iso()

    staging_payload = load_json(STAGING_INPUT)
    staged_raw = extract_staged_records(staging_payload)

    existing_corpus_path, existing_payload, existing_raw = find_existing_corpus()

    existing_records = [
        canonical_record(record, "existing", index)
        for index, record in enumerate(existing_raw, start=1)
    ]

    staged_records = [
        canonical_record(record, "staged", index)
        for index, record in enumerate(staged_raw, start=1)
    ]

    overlap_analysis = analyze_overlaps(existing_records, staged_records)

    existing_counts = category_counts(existing_records)
    staged_counts = category_counts(staged_records)

    category_impact = {}
    all_categories = sorted(set(existing_counts) | set(staged_counts))

    for category in all_categories:
        existing_count = existing_counts.get(category, 0)
        staged_count = staged_counts.get(category, 0)
        category_impact[category] = {
            "existing_count": existing_count,
            "staged_count": staged_count,
            "projected_count_after_merge": existing_count + staged_count,
            "net_new_if_all_staged_merge": staged_count,
        }

    overlap_records = overlap_analysis["overlap_records"]

    ready_to_merge = [
        item for item in overlap_records if item["recommended_action"] == "READY_TO_MERGE"
    ]

    review_before_merge = [
        item for item in overlap_records if item["recommended_action"] == "REVIEW_BEFORE_MERGE"
    ]

    blocking_duplicates = overlap_analysis["blocking_duplicates"]
    internal_duplicates = overlap_analysis["internal_staged_duplicates"]

    if not staged_records:
        status = "FAILED"
        readiness = "NOT_READY"
        reason = "No staged benchmark records were found."
    elif blocking_duplicates or internal_duplicates:
        status = "REVIEW_REQUIRED"
        readiness = "NOT_READY"
        reason = "Blocking duplicate records were detected."
    elif review_before_merge:
        status = "REVIEW_REQUIRED"
        readiness = "CONDITIONAL"
        reason = "Moderate-similarity overlaps require human review before merge."
    else:
        status = "PASSED"
        readiness = "READY"
        reason = "No blocking duplicates or review-required overlaps were detected."

    recommended_actions = []

    if readiness == "READY":
        recommended_actions.append(
            "Proceed to a separate human-approved merge script only after final approval."
        )
        recommended_actions.append(
            "Do not manually edit production benchmark JSON files."
        )
    elif readiness == "CONDITIONAL":
        recommended_actions.append(
            "Review moderate-similarity staged records before authorizing merge."
        )
        recommended_actions.append(
            "If reviewed and approved, proceed with a separate merge script."
        )
    else:
        recommended_actions.append(
            "Do not merge until blocking duplicate or staging issues are resolved."
        )

    recommended_actions.append(
        "Preserve Script 149 as read-only planning evidence."
    )

    projected_total_after_merge = len(existing_records) + len(staged_records)

    plan = {
        "script_id": SCRIPT_ID,
        "script_name": SCRIPT_NAME,
        "generated_at": generated_at,
        "status": status,
        "inputs": {
            "staging_package": str(STAGING_INPUT),
            "existing_benchmark_corpus": str(existing_corpus_path),
        },
        "safety": {
            "production_benchmark_files_modified": 0,
            "merge_performed": False,
            "read_only_planning_stage": True,
        },
        "existing_summary": {
            "total_records": len(existing_records),
            "category_counts": existing_counts,
        },
        "staged_summary": {
            "total_records": len(staged_records),
            "category_counts": staged_counts,
        },
        "overlap_summary": {
            "blocking_duplicate_count": len(blocking_duplicates),
            "internal_staged_duplicate_count": len(internal_duplicates),
            "ready_to_merge_count": len(ready_to_merge),
            "review_before_merge_count": len(review_before_merge),
        },
        "overlap_analysis": overlap_analysis,
        "category_impact_analysis": category_impact,
        "projection": {
            "existing_total": len(existing_records),
            "staged_total": len(staged_records),
            "projected_total_after_merge": projected_total_after_merge,
        },
        "merge_readiness": {
            "readiness": readiness,
            "reason": reason,
        },
        "recommended_merge_actions": recommended_actions,
    }

    write_json(OUTPUT_JSON, plan)

    jsonl_records = []
    for item in overlap_records:
        jsonl_records.append(
            {
                "script_id": SCRIPT_ID,
                "record_type": "staged_merge_recommendation",
                **item,
            }
        )

    write_jsonl(OUTPUT_JSONL, jsonl_records)

    report = build_report(plan)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print(f"{SCRIPT_NAME} {SCRIPT_ID}")
    print("=" * 100)
    print(f"Status: {status}")
    print(f"Existing benchmark records: {len(existing_records)}")
    print(f"Staged benchmark records:   {len(staged_records)}")
    print(f"Blocking duplicates:        {len(blocking_duplicates)}")
    print(f"Review-required overlaps:   {len(review_before_merge)}")
    print(f"Ready-to-merge records:     {len(ready_to_merge)}")
    print(f"Merge readiness:            {readiness}")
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
