from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_132 = ANALYTICS_DIR / "benchmark_cases_with_candidates_132.json"
INPUT_133 = ANALYTICS_DIR / "benchmark_scored_results_133.json"
REPORT_133 = ANALYTICS_DIR / "133_benchmark_candidate_scoring_report.txt"

OUTPUT_JSON = ANALYTICS_DIR / "scoring_output_schema_audit_158.json"
OUTPUT_REPORT = ANALYTICS_DIR / "158_scoring_output_schema_auditor_report.txt"


CANDIDATE_RELATED_TERMS = [
    "candidate",
    "evidence",
    "context",
    "clinical",
    "expected",
    "actual",
    "match",
    "score",
    "result",
    "decision",
]


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def unwrap_records(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]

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
                return [x for x in value if isinstance(x, dict)]

    return []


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

    return f"INDEX::{index}"


def flatten_keys(obj: Any, prefix: str = "") -> Set[str]:
    keys = set()

    if isinstance(obj, dict):
        for key, value in obj.items():
            full_key = f"{prefix}.{key}" if prefix else str(key)
            keys.add(full_key)
            keys.update(flatten_keys(value, full_key))

    elif isinstance(obj, list):
        for i, item in enumerate(obj[:3]):
            full_key = f"{prefix}[{i}]"
            keys.update(flatten_keys(item, full_key))

    return keys


def collect_text_fields(record: Dict[str, Any]) -> Dict[str, str]:
    collected = {}

    def walk(obj: Any, prefix: str = "") -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                full_key = f"{prefix}.{key}" if prefix else str(key)
                walk(value, full_key)
        elif isinstance(obj, list):
            for i, item in enumerate(obj[:3]):
                walk(item, f"{prefix}[{i}]")
        elif isinstance(obj, str) and obj.strip():
            lowered = prefix.lower()
            if any(term in lowered for term in CANDIDATE_RELATED_TERMS):
                collected[prefix] = obj.strip()[:300]

    walk(record)
    return collected


def top_level_key_counter(records: List[Dict[str, Any]]) -> Counter:
    counter = Counter()
    for record in records:
        counter.update(record.keys())
    return counter


def read_report_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def main() -> None:
    payload_132 = load_json(INPUT_132)
    payload_133 = load_json(INPUT_133)

    records_132 = unwrap_records(payload_132)
    records_133 = unwrap_records(payload_133)

    keys_132 = set()
    keys_133 = set()

    for record in records_132:
        keys_132.update(flatten_keys(record))

    for record in records_133:
        keys_133.update(flatten_keys(record))

    candidate_like_132 = sorted(
        key for key in keys_132 if any(term in key.lower() for term in CANDIDATE_RELATED_TERMS)
    )

    candidate_like_133 = sorted(
        key for key in keys_133 if any(term in key.lower() for term in CANDIDATE_RELATED_TERMS)
    )

    case_audits = []
    records_132_by_id = {get_case_id(record, i): record for i, record in enumerate(records_132)}
    records_133_by_id = {get_case_id(record, i): record for i, record in enumerate(records_133)}

    all_case_ids = sorted(set(records_132_by_id) | set(records_133_by_id))

    for case_id in all_case_ids:
        record_132 = records_132_by_id.get(case_id, {})
        record_133 = records_133_by_id.get(case_id, {})

        case_audits.append(
            {
                "case_id": case_id,
                "present_in_132": bool(record_132),
                "present_in_133": bool(record_133),
                "132_candidate_related_text_fields": collect_text_fields(record_132),
                "133_candidate_related_text_fields": collect_text_fields(record_133),
                "132_top_level_keys": sorted(record_132.keys()),
                "133_top_level_keys": sorted(record_133.keys()),
            }
        )

    report_text = read_report_text(REPORT_133)

    output = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": "158_scoring_output_schema_auditor.py",
        "status": "PASSED",
        "inputs": {
            "script_132_output": str(INPUT_132),
            "script_133_output": str(INPUT_133),
            "script_133_report": str(REPORT_133),
        },
        "summary": {
            "records_from_132": len(records_132),
            "records_from_133": len(records_133),
            "unique_case_ids": len(all_case_ids),
            "candidate_related_schema_keys_in_132": len(candidate_like_132),
            "candidate_related_schema_keys_in_133": len(candidate_like_133),
            "script_133_report_mentions_candidates_found_20": "Candidates found:" in report_text and "20" in report_text,
        },
        "top_level_keys_132": dict(top_level_key_counter(records_132)),
        "top_level_keys_133": dict(top_level_key_counter(records_133)),
        "candidate_related_keys_132": candidate_like_132,
        "candidate_related_keys_133": candidate_like_133,
        "case_audits": case_audits,
    }

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    lines = []
    lines.append("Scoring Output Schema Auditor 158")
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
    lines.append(f"Script 133 report: {REPORT_133}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)

    for key, value in output["summary"].items():
        lines.append(f"{key.replace('_', ' ').title():50} {value}")

    lines.append("")
    lines.append("Top-Level Keys In Script 132 Output")
    lines.append("-" * 100)
    for key, count in sorted(output["top_level_keys_132"].items()):
        lines.append(f"{key:50} {count}")

    lines.append("")
    lines.append("Top-Level Keys In Script 133 Output")
    lines.append("-" * 100)
    for key, count in sorted(output["top_level_keys_133"].items()):
        lines.append(f"{key:50} {count}")

    lines.append("")
    lines.append("Candidate-Related Schema Keys In Script 132 Output")
    lines.append("-" * 100)
    for key in candidate_like_132:
        lines.append(key)

    lines.append("")
    lines.append("Candidate-Related Schema Keys In Script 133 Output")
    lines.append("-" * 100)
    if candidate_like_133:
        for key in candidate_like_133:
            lines.append(key)
    else:
        lines.append("None detected")

    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)
    lines.append(
        "If Script 133's report says Candidates found: 20 but Script 133's JSON output does not preserve "
        "candidate/evidence/context fields, then Script 133 is internally resolving candidates during scoring "
        "but emitting a reduced scored-results contract afterward."
    )
    lines.append("")
    lines.append(
        "In that case, Script 157 cannot use Script 133's final JSON output to determine Script 133's "
        "candidate-detection logic. The correct next step would be to audit Script 133 source logic directly "
        "or add a read-only diagnostic trace output to Script 133 in a separate replacement."
    )

    lines.append("")
    lines.append("Generated Artifacts")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))

    OUTPUT_REPORT.write_text("\n".join(lines), encoding="utf-8")

    print("Scoring Output Schema Auditor 158")
    print("=" * 80)
    print(f"Status: {output['status']}")
    print(f"Records from 132: {len(records_132)}")
    print(f"Records from 133: {len(records_133)}")
    print(f"Candidate-related schema keys in 132: {len(candidate_like_132)}")
    print(f"Candidate-related schema keys in 133: {len(candidate_like_133)}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
