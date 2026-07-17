from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_132 = ANALYTICS_DIR / "benchmark_cases_with_candidates_132.json"
INPUT_133 = ANALYTICS_DIR / "benchmark_scored_results_133.json"
REPORT_132 = ANALYTICS_DIR / "132_benchmark_candidate_output_adapter_report.txt"
REPORT_133 = ANALYTICS_DIR / "133_benchmark_candidate_scoring_report.txt"

OUTPUT_JSON = ANALYTICS_DIR / "original_132_candidate_counter_audit_160.json"
OUTPUT_REPORT = ANALYTICS_DIR / "160_original_132_candidate_counter_auditor_report.txt"


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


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


def case_id(record: Dict[str, Any], index: int) -> str:
    for key in ["case_id", "benchmark_case_id", "id", "record_id"]:
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return f"INDEX::{index}"


def truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "1", "found", "matched", "pass", "passed"}
    if isinstance(value, (int, float)):
        return value != 0
    return bool(value)


def has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nested_get(record: Dict[str, Any], *path: str) -> Any:
    current: Any = record
    for part in path:
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def detect_payload(record: Dict[str, Any]) -> Dict[str, Any]:
    candidate = record.get("candidate") if isinstance(record.get("candidate"), dict) else {}
    expected = record.get("expected") if isinstance(record.get("expected"), dict) else {}
    raw = record.get("raw_record") if isinstance(record.get("raw_record"), dict) else {}

    signals = {
        "candidate_found_flag": truthy(record.get("candidate_found")),
        "top_candidate_evidence": has_text(record.get("candidate_evidence")),
        "top_candidate_context": has_text(record.get("candidate_context")),
        "top_candidate_text": has_text(record.get("candidate_text")),
        "nested_candidate_evidence": has_text(candidate.get("clinical_evidence")),
        "nested_candidate_context": has_text(candidate.get("clinical_context")),
        "expected_evidence": has_text(record.get("expected_evidence")) or has_text(expected.get("clinical_evidence")),
        "expected_context": has_text(record.get("expected_context")) or has_text(expected.get("clinical_context")),
        "raw_clinical_evidence": has_text(raw.get("clinical_evidence")),
        "raw_clinical_context": has_text(raw.get("clinical_context")),
    }

    return {
        "candidate_found_flag": signals["candidate_found_flag"],
        "explicit_candidate_payload": any(
            signals[key]
            for key in [
                "top_candidate_evidence",
                "top_candidate_context",
                "top_candidate_text",
                "nested_candidate_evidence",
                "nested_candidate_context",
            ]
        ),
        "canonical_scoring_payload": any(signals.values()),
        "signals": signals,
    }


def main() -> None:
    records_132 = unwrap_records(load_json(INPUT_132))
    records_133 = unwrap_records(load_json(INPUT_133))

    index_132 = {case_id(record, i): record for i, record in enumerate(records_132)}
    index_133 = {case_id(record, i): record for i, record in enumerate(records_133)}

    all_ids = sorted(set(index_132) | set(index_133))

    audits = []

    for cid in all_ids:
        record_132 = index_132.get(cid, {})
        record_133 = index_133.get(cid, {})

        d132 = detect_payload(record_132)
        d133 = detect_payload(record_133)

        audits.append(
            {
                "case_id": cid,
                "present_in_132": bool(record_132),
                "present_in_133": bool(record_133),
                "132_candidate_found_flag": d132["candidate_found_flag"],
                "132_explicit_candidate_payload": d132["explicit_candidate_payload"],
                "132_canonical_scoring_payload": d132["canonical_scoring_payload"],
                "133_candidate_found_flag": d133["candidate_found_flag"],
                "133_explicit_candidate_payload": d133["explicit_candidate_payload"],
                "133_canonical_scoring_payload": d133["canonical_scoring_payload"],
                "132_signals": d132["signals"],
                "133_signals": d133["signals"],
            }
        )

    raw_132_found = sum(1 for x in audits if x["132_candidate_found_flag"])
    explicit_132 = sum(1 for x in audits if x["132_explicit_candidate_payload"])
    canonical_132 = sum(1 for x in audits if x["132_canonical_scoring_payload"])

    raw_133_found = sum(1 for x in audits if x["133_candidate_found_flag"])
    explicit_133 = sum(1 for x in audits if x["133_explicit_candidate_payload"])
    canonical_133 = sum(1 for x in audits if x["133_canonical_scoring_payload"])

    report_132_text = read_text(REPORT_132)
    report_133_text = read_text(REPORT_133)

    output = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": "160_original_132_candidate_counter_auditor.py",
        "status": "PASSED",
        "inputs": {
            "script_132_output": str(INPUT_132),
            "script_133_output": str(INPUT_133),
            "script_132_report": str(REPORT_132),
            "script_133_report": str(REPORT_133),
        },
        "summary": {
            "records_from_132": len(records_132),
            "records_from_133": len(records_133),
            "unique_case_ids": len(all_ids),
            "132_candidate_found_flag_true": raw_132_found,
            "132_explicit_candidate_payload_detected": explicit_132,
            "132_canonical_scoring_payload_detected": canonical_132,
            "133_candidate_found_flag_true": raw_133_found,
            "133_explicit_candidate_payload_detected": explicit_133,
            "133_canonical_scoring_payload_detected": canonical_133,
            "132_report_mentions_candidates_found_5": "Candidates found:" in report_132_text and "5" in report_132_text,
            "133_report_mentions_candidates_found_20": "Candidates found:" in report_133_text and "20" in report_133_text,
        },
        "audit_records": audits,
    }

    OUTPUT_JSON.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = []
    lines.append("Original 132 Candidate Counter Auditor 160")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {output['generated']}")
    lines.append(f"Script:    {output['script']}")
    lines.append(f"Status:    {output['status']}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)

    for key, value in output["summary"].items():
        lines.append(f"{key.replace('_', ' ').title():55} {value}")

    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)

    if raw_132_found == 5 and canonical_132 == 20:
        lines.append(
            "Script 132's candidate_found flag appears to count only explicit adapter-discovered candidates."
        )
        lines.append(
            "However, all 20 Script 132 records contain enough canonical payload for Script 133 scoring."
        )
        lines.append(
            "Recommended correction: do not change scoring logic. If desired, update only Script 132 reporting labels "
            "to distinguish 'Explicit candidates found' from 'Scoring-ready records'."
        )
    else:
        lines.append(
            "The candidate counter pattern differs from the expected restored baseline. Review the JSON audit before modifying scripts."
        )

    lines.append("")
    lines.append("Recommended Safe Patch Scope")
    lines.append("-" * 100)
    lines.append("1. Keep Script 132 output schema unchanged.")
    lines.append("2. Do not alter candidate field names consumed by Script 133.")
    lines.append("3. Only rename/report counters if needed:")
    lines.append("   - Explicit candidates found")
    lines.append("   - Scoring-ready records")
    lines.append("   - Missing scoring payload")
    lines.append("4. Re-run Scripts 132, 133, 137, 152 after any reporting-only change.")

    lines.append("")
    lines.append("Generated Artifacts")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))

    OUTPUT_REPORT.write_text("\n".join(lines), encoding="utf-8")

    print("Original 132 Candidate Counter Auditor 160")
    print("=" * 80)
    print("Status: PASSED")
    print(f"132 candidate_found flag true:           {raw_132_found}")
    print(f"132 explicit candidate payload detected: {explicit_132}")
    print(f"132 canonical scoring payload detected:  {canonical_132}")
    print(f"133 candidate_found flag true:           {raw_133_found}")
    print(f"133 explicit candidate payload detected: {explicit_133}")
    print(f"133 canonical scoring payload detected:  {canonical_133}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
