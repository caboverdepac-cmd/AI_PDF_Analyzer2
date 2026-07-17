from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_132 = ANALYTICS_DIR / "benchmark_cases_with_candidates_132.json"
INPUT_133 = ANALYTICS_DIR / "benchmark_scored_results_133.json"

OUTPUT_JSON = ANALYTICS_DIR / "candidate_found_flag_reconciliation_159.json"
OUTPUT_REPORT = ANALYTICS_DIR / "159_candidate_found_flag_reconciliation_auditor_report.txt"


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


def detect_candidate_payload(record: Dict[str, Any]) -> Dict[str, Any]:
    candidate = record.get("candidate")

    signals = {
        "top_level_candidate_found": truthy(record.get("candidate_found")),
        "top_level_candidate_evidence": has_text(record.get("candidate_evidence")),
        "top_level_candidate_context": has_text(record.get("candidate_context")),
        "top_level_candidate_text": has_text(record.get("candidate_text")),
        "top_level_candidate_answer": has_text(record.get("candidate_answer")),
        "nested_candidate_object": isinstance(candidate, dict) and bool(candidate),
        "nested_candidate_evidence": isinstance(candidate, dict) and has_text(candidate.get("clinical_evidence")),
        "nested_candidate_context": isinstance(candidate, dict) and has_text(candidate.get("clinical_context")),
        "nested_candidate_match_score": isinstance(candidate, dict) and candidate.get("candidate_match_score") is not None,
        "raw_record_candidate_found": isinstance(record.get("raw_record"), dict)
        and truthy(record.get("raw_record", {}).get("candidate_found")),
        "raw_record_candidate_evidence": isinstance(record.get("raw_record"), dict)
        and has_text(record.get("raw_record", {}).get("candidate_evidence")),
    }

    detected = any(signals.values())

    return {
        "detected": detected,
        "signals": signals,
    }


def main() -> None:
    records_132 = unwrap_records(load_json(INPUT_132))
    records_133 = unwrap_records(load_json(INPUT_133))

    index_132 = {get_case_id(record, i): record for i, record in enumerate(records_132)}
    index_133 = {get_case_id(record, i): record for i, record in enumerate(records_133)}

    all_case_ids = sorted(set(index_132) | set(index_133))

    audits = []

    for case_id in all_case_ids:
        record_132 = index_132.get(case_id, {})
        record_133 = index_133.get(case_id, {})

        detection_132 = detect_candidate_payload(record_132)
        detection_133 = detect_candidate_payload(record_133)

        audits.append(
            {
                "case_id": case_id,
                "present_in_132": bool(record_132),
                "present_in_133": bool(record_133),
                "candidate_found_132_raw": record_132.get("candidate_found"),
                "candidate_found_133_raw": record_133.get("candidate_found"),
                "candidate_payload_detected_132": detection_132["detected"],
                "candidate_payload_detected_133": detection_133["detected"],
                "signals_132": detection_132["signals"],
                "signals_133": detection_133["signals"],
                "needs_review": detection_132["detected"] != detection_133["detected"],
            }
        )

    detected_132 = sum(1 for x in audits if x["candidate_payload_detected_132"])
    detected_133 = sum(1 for x in audits if x["candidate_payload_detected_133"])
    raw_found_132 = sum(1 for x in audits if truthy(x["candidate_found_132_raw"]))
    raw_found_133 = sum(1 for x in audits if truthy(x["candidate_found_133_raw"]))
    disagreements = [x for x in audits if x["needs_review"]]

    status = "PASSED" if not disagreements else "REVIEW_REQUIRED"

    output = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": "159_candidate_found_flag_reconciliation_auditor.py",
        "status": status,
        "inputs": {
            "script_132_output": str(INPUT_132),
            "script_133_output": str(INPUT_133),
        },
        "summary": {
            "records_from_132": len(records_132),
            "records_from_133": len(records_133),
            "unique_case_ids": len(all_case_ids),
            "raw_candidate_found_true_132": raw_found_132,
            "raw_candidate_found_true_133": raw_found_133,
            "candidate_payload_detected_132": detected_132,
            "candidate_payload_detected_133": detected_133,
            "payload_detection_disagreements": len(disagreements),
        },
        "audit_records": audits,
    }

    OUTPUT_JSON.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = []
    lines.append("Candidate Found Flag Reconciliation Auditor 159")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {output['generated']}")
    lines.append(f"Script:    {output['script']}")
    lines.append(f"Status:    {status}")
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
    lines.append("Interpretation")
    lines.append("-" * 100)

    if detected_132 == 20 and detected_133 == 20:
        lines.append(
            "Both Script 132 and Script 133 outputs contain candidate payloads for all 20 benchmark cases."
        )
        lines.append(
            "If Script 132's console/report still says Candidates found: 5, the inconsistency is likely only in Script 132's reporting counter."
        )
    elif detected_132 != detected_133:
        lines.append(
            "Script 132 and Script 133 do not expose candidate payloads consistently. Review disagreements before modifying any script."
        )
    else:
        lines.append(
            "Candidate payload exposure appears internally consistent, but the detected count is not 20. Review missing cases."
        )

    lines.append("")
    lines.append("Cases Needing Review")
    lines.append("-" * 100)

    if not disagreements:
        lines.append("None")
    else:
        for item in disagreements:
            lines.append(f"Case ID: {item['case_id']}")
            lines.append(f"  132 payload detected: {item['candidate_payload_detected_132']}")
            lines.append(f"  133 payload detected: {item['candidate_payload_detected_133']}")
            lines.append(f"  132 raw candidate_found: {item['candidate_found_132_raw']}")
            lines.append(f"  133 raw candidate_found: {item['candidate_found_133_raw']}")
            lines.append("")

    lines.append("")
    lines.append("Generated Artifacts")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))

    OUTPUT_REPORT.write_text("\n".join(lines), encoding="utf-8")

    print("Candidate Found Flag Reconciliation Auditor 159")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Raw candidate_found true in 132: {raw_found_132}")
    print(f"Raw candidate_found true in 133: {raw_found_133}")
    print(f"Candidate payload detected in 132: {detected_132}")
    print(f"Candidate payload detected in 133: {detected_133}")
    print(f"Payload detection disagreements: {len(disagreements)}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
