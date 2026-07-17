from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_132 = ANALYTICS_DIR / "benchmark_cases_with_candidates_132.json"
INPUT_133 = ANALYTICS_DIR / "benchmark_scored_results_133.json"

OUTPUT_JSON = ANALYTICS_DIR / "adapter_contract_consistency_audit_157.json"
OUTPUT_JSONL = ANALYTICS_DIR / "adapter_contract_consistency_audit_157.jsonl"
OUTPUT_REPORT = ANALYTICS_DIR / "157_adapter_contract_consistency_fix_report.txt"


CANDIDATE_KEYS = [
    "candidate_evidence",
    "candidate_clinical_evidence",
    "candidate_context",
    "candidate_clinical_context",
    "candidate_text",
    "candidate",
    "evidence",
    "clinical_evidence",
    "clinical_context",
    "expected_evidence",
    "expected_clinical_evidence",
    "expected_context",
    "expected_clinical_context",
]


EXPLICIT_CANDIDATE_KEYS = [
    "candidate_evidence",
    "candidate_clinical_evidence",
    "candidate_context",
    "candidate_clinical_context",
    "candidate_text",
    "candidate",
]


FALLBACK_KEYS = [
    "evidence",
    "clinical_evidence",
    "clinical_context",
    "expected_evidence",
    "expected_clinical_evidence",
    "expected_context",
    "expected_clinical_context",
]


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing input file: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def unwrap_records(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]

    if isinstance(payload, dict):
        for key in [
            "records",
            "cases",
            "benchmark_cases",
            "scored_results",
            "results",
            "all_cases",
            "items",
        ]:
            value = payload.get(key)
            if isinstance(value, list):
                return [r for r in value if isinstance(r, dict)]

    return []


def first_nonempty(record: Dict[str, Any], keys: List[str]) -> Optional[str]:
    for key in keys:
        value = record.get(key)
        if value is None:
            continue
        if isinstance(value, str) and value.strip():
            return value.strip()
        if not isinstance(value, (dict, list, tuple, set)) and str(value).strip():
            return str(value).strip()
    return None


def get_case_id(record: Dict[str, Any], index: int) -> str:
    for key in [
        "case_id",
        "benchmark_case_id",
        "id",
        "record_id",
        "source_case_id",
        "benchmark_id",
    ]:
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()

    patient = record.get("patient") or record.get("patient_name") or record.get("name")
    category = record.get("gap_category") or record.get("category")
    term = record.get("gap_term") or record.get("term")

    parts = [str(x).strip() for x in [patient, category, term] if x]
    if parts:
        return "DERIVED::" + "::".join(parts)

    return f"INDEX::{index}"


def detect_132_candidate(record: Dict[str, Any]) -> Dict[str, Any]:
    explicit_value = first_nonempty(record, EXPLICIT_CANDIDATE_KEYS)

    nested_candidates = record.get("candidates")
    nested_candidate_count = 0
    nested_candidate_value = None

    if isinstance(nested_candidates, list):
        nested_candidate_count = len(nested_candidates)
        for item in nested_candidates:
            if isinstance(item, dict):
                nested_candidate_value = first_nonempty(item, CANDIDATE_KEYS)
                if nested_candidate_value:
                    break
            elif item is not None and str(item).strip():
                nested_candidate_value = str(item).strip()
                break

    has_candidate = bool(explicit_value or nested_candidate_value)

    return {
        "has_candidate": has_candidate,
        "method": "explicit_candidate_field_or_nested_candidates" if has_candidate else "none",
        "value_preview": (explicit_value or nested_candidate_value or "")[:250],
        "nested_candidate_count": nested_candidate_count,
    }


def detect_133_candidate(record: Dict[str, Any]) -> Dict[str, Any]:
    explicit_value = first_nonempty(record, EXPLICIT_CANDIDATE_KEYS)
    fallback_value = first_nonempty(record, FALLBACK_KEYS)

    nested_candidates = record.get("candidates")
    nested_candidate_value = None

    if isinstance(nested_candidates, list):
        for item in nested_candidates:
            if isinstance(item, dict):
                nested_candidate_value = first_nonempty(item, CANDIDATE_KEYS)
                if nested_candidate_value:
                    break
            elif item is not None and str(item).strip():
                nested_candidate_value = str(item).strip()
                break

    selected = explicit_value or nested_candidate_value or fallback_value

    if explicit_value:
        method = "explicit_candidate_field"
    elif nested_candidate_value:
        method = "nested_candidates"
    elif fallback_value:
        method = "fallback_expected_or_clinical_field"
    else:
        method = "none"

    return {
        "has_candidate": bool(selected),
        "method": method,
        "value_preview": (selected or "")[:250],
    }


def index_records(records: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    indexed = {}
    for i, record in enumerate(records):
        indexed[get_case_id(record, i)] = record
    return indexed


def main() -> None:
    payload_132 = load_json(INPUT_132)
    payload_133 = load_json(INPUT_133)

    records_132 = unwrap_records(payload_132)
    records_133 = unwrap_records(payload_133)

    index_132 = index_records(records_132)
    index_133 = index_records(records_133)

    all_case_ids = sorted(set(index_132) | set(index_133))

    audit_records = []
    agreement_count = 0
    disagreement_count = 0
    only_132_count = 0
    only_133_count = 0

    for case_id in all_case_ids:
        record_132 = index_132.get(case_id)
        record_133 = index_133.get(case_id)

        if record_132 is None:
            only_133_count += 1
            detection_132 = {"has_candidate": False, "method": "missing_from_132", "value_preview": ""}
        else:
            detection_132 = detect_132_candidate(record_132)

        if record_133 is None:
            only_132_count += 1
            detection_133 = {"has_candidate": False, "method": "missing_from_133", "value_preview": ""}
        else:
            detection_133 = detect_133_candidate(record_133)

        agrees = detection_132["has_candidate"] == detection_133["has_candidate"]

        if agrees:
            agreement_count += 1
        else:
            disagreement_count += 1

        source_family = "UNKNOWN"
        source_record = record_132 or record_133 or {}
        raw_source = source_record.get("input_source") or source_record.get("source") or source_record.get("case_source")
        if raw_source:
            source_family = str(raw_source)

        audit_records.append(
            {
                "case_id": case_id,
                "source_family": source_family,
                "present_in_132": record_132 is not None,
                "present_in_133": record_133 is not None,
                "script_132_candidate_detected": detection_132["has_candidate"],
                "script_132_detection_method": detection_132["method"],
                "script_132_value_preview": detection_132.get("value_preview", ""),
                "script_133_candidate_detected": detection_133["has_candidate"],
                "script_133_detection_method": detection_133["method"],
                "script_133_value_preview": detection_133.get("value_preview", ""),
                "candidate_detection_agrees": agrees,
                "needs_review": not agrees,
            }
        )

    count_132_detected = sum(1 for r in audit_records if r["script_132_candidate_detected"])
    count_133_detected = sum(1 for r in audit_records if r["script_133_candidate_detected"])
    fallback_133_count = sum(
        1 for r in audit_records if r["script_133_detection_method"] == "fallback_expected_or_clinical_field"
    )

    recommendation = (
        "REVIEW_REQUIRED: Script 132 and Script 133 do not use the same candidate-existence contract."
        if disagreement_count
        else "PASSED: Script 132 and Script 133 candidate-existence logic is consistent."
    )

    if disagreement_count and fallback_133_count:
        recommendation_detail = (
            "Script 133 is counting fallback expected/clinical fields as candidate evidence. "
            "Script 132 appears to count only explicit candidate fields or nested candidate records. "
            "Do not modify production logic until this report is reviewed. If fallback behavior is intentional, "
            "Script 132 reporting should likely be updated to distinguish explicit candidates from fallback candidates."
        )
    elif disagreement_count:
        recommendation_detail = (
            "Candidate detection differs between the two stages. Review each disagreement before changing Script 132."
        )
    else:
        recommendation_detail = (
            "No candidate-count reconciliation issue was detected. Benchmark expansion can proceed to production-readiness review."
        )

    output = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": "157_adapter_contract_consistency_fix.py",
        "status": "PASSED" if disagreement_count == 0 else "REVIEW_REQUIRED",
        "inputs": {
            "script_132_output": str(INPUT_132),
            "script_133_output": str(INPUT_133),
        },
        "summary": {
            "records_from_132": len(records_132),
            "records_from_133": len(records_133),
            "unique_case_ids_compared": len(all_case_ids),
            "script_132_candidates_detected": count_132_detected,
            "script_133_candidates_detected": count_133_detected,
            "script_133_fallback_candidates_detected": fallback_133_count,
            "candidate_detection_agreements": agreement_count,
            "candidate_detection_disagreements": disagreement_count,
            "cases_only_in_132": only_132_count,
            "cases_only_in_133": only_133_count,
        },
        "recommendation": recommendation,
        "recommendation_detail": recommendation_detail,
        "audit_records": audit_records,
    }

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    with OUTPUT_JSONL.open("w", encoding="utf-8") as f:
        for record in audit_records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    lines = []
    lines.append("Adapter Contract Consistency Fix 157")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {output['generated']}")
    lines.append(f"Script:    {output['script']}")
    lines.append(f"Status:    {output['status']}")
    lines.append("")
    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Script 132 output: {INPUT_132}")
    lines.append(f"Script 133 output: {INPUT_133}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)

    for key, value in output["summary"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {value}")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)
    lines.append(recommendation)
    lines.append("")
    lines.append(recommendation_detail)
    lines.append("")
    lines.append("Disagreements")
    lines.append("-" * 100)

    disagreements = [r for r in audit_records if r["needs_review"]]

    if not disagreements:
        lines.append("None")
    else:
        for r in disagreements:
            lines.append(f"Case ID: {r['case_id']}")
            lines.append(f"  Source family: {r['source_family']}")
            lines.append(f"  132 detected:  {r['script_132_candidate_detected']} via {r['script_132_detection_method']}")
            lines.append(f"  133 detected:  {r['script_133_candidate_detected']} via {r['script_133_detection_method']}")
            if r["script_132_value_preview"]:
                lines.append(f"  132 preview:   {r['script_132_value_preview']}")
            if r["script_133_value_preview"]:
                lines.append(f"  133 preview:   {r['script_133_value_preview']}")
            lines.append("")

    lines.append("")
    lines.append("Generated Artifacts")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))

    OUTPUT_REPORT.write_text("\n".join(lines), encoding="utf-8")

    print("Adapter Contract Consistency Fix 157")
    print("=" * 80)
    print(f"Status: {output['status']}")
    print(f"Records from 132: {len(records_132)}")
    print(f"Records from 133: {len(records_133)}")
    print(f"132 candidates detected: {count_132_detected}")
    print(f"133 candidates detected: {count_133_detected}")
    print(f"133 fallback candidates detected: {fallback_133_count}")
    print(f"Disagreements: {disagreement_count}")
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
