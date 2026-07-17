from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "173_human_review_aggregator.py"
SCRIPT_NUMBER = 173
MODE = "READ_ONLY_RC2_HUMAN_REVIEW_AGGREGATION"

INPUT_PACKETS_172 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "clinical_review_packets_172.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"
OUTPUT_JSON = OUTPUT_DIR / "human_review_aggregation_173.json"
OUTPUT_JSONL = OUTPUT_DIR / "human_review_aggregation_173.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "173_human_review_aggregator_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"

NO_COMPLETED_REVIEWS = "NO_COMPLETED_REVIEWS"


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def get_review_response(packet: Dict[str, Any]) -> Dict[str, Any]:
    response = packet.get("reviewer_response_template")
    return response if isinstance(response, dict) else {}


def is_completed_review(packet: Dict[str, Any]) -> bool:
    response = get_review_response(packet)

    review_status = normalize_text(packet.get("review_status")).upper()
    reviewer = normalize_text(response.get("reviewer_name_or_initials"))
    review_date = normalize_text(response.get("review_date"))
    overall = normalize_text(response.get("overall_correctness"))

    if review_status in {"REVIEWED", "COMPLETED", "DONE"}:
        return True

    if reviewer and review_date and overall:
        return True

    return False


def aggregate_reviews(packets: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_packets = len(packets)
    completed_packets = [packet for packet in packets if is_completed_review(packet)]
    pending_packets = [packet for packet in packets if not is_completed_review(packet)]

    category_counter: Counter[str] = Counter()
    completed_by_category: Counter[str] = Counter()
    overall_counter: Counter[str] = Counter()
    evidence_counter: Counter[str] = Counter()
    safety_counter: Counter[str] = Counter()
    category_specific_counter: Counter[str] = Counter()

    completed_review_records: List[Dict[str, Any]] = []

    for packet in packets:
        category_counter[normalize_text(packet.get("category")) or "UNKNOWN"] += 1

    for packet in completed_packets:
        category = normalize_text(packet.get("category")) or "UNKNOWN"
        response = get_review_response(packet)

        completed_by_category[category] += 1
        overall_counter[normalize_text(response.get("overall_correctness")) or "BLANK"] += 1
        evidence_counter[normalize_text(response.get("evidence_support")) or "BLANK"] += 1
        safety_counter[normalize_text(response.get("clinical_safety")) or "BLANK"] += 1
        category_specific_counter[normalize_text(response.get("category_specific_correctness")) or "BLANK"] += 1

        completed_review_records.append(
            {
                "review_packet_id": packet.get("review_packet_id"),
                "source_sample_record_id": packet.get("source_sample_record_id"),
                "category": category,
                "overall_correctness": normalize_text(response.get("overall_correctness")),
                "category_specific_correctness": normalize_text(response.get("category_specific_correctness")),
                "evidence_support": normalize_text(response.get("evidence_support")),
                "clinical_safety": normalize_text(response.get("clinical_safety")),
                "reviewer_notes": normalize_text(response.get("reviewer_notes")),
                "corrected_answer_if_needed": normalize_text(response.get("corrected_answer_if_needed")),
                "reviewer_name_or_initials": normalize_text(response.get("reviewer_name_or_initials")),
                "review_date": normalize_text(response.get("review_date")),
            }
        )

    return {
        "total_packets": total_packets,
        "completed_reviews": len(completed_packets),
        "pending_reviews": len(pending_packets),
        "completion_rate_percent": round((len(completed_packets) / total_packets) * 100, 2) if total_packets else 0,
        "packets_by_category": dict(category_counter.most_common()),
        "completed_reviews_by_category": dict(completed_by_category.most_common()),
        "overall_correctness_counts": dict(overall_counter.most_common()),
        "evidence_support_counts": dict(evidence_counter.most_common()),
        "clinical_safety_counts": dict(safety_counter.most_common()),
        "category_specific_correctness_counts": dict(category_specific_counter.most_common()),
        "completed_review_records": completed_review_records,
    }


def determine_status(input_payload: Dict[str, Any], aggregation: Dict[str, Any]) -> str:
    if not input_payload:
        return STATUS_FAILED

    if aggregation.get("total_packets", 0) <= 0:
        return STATUS_FAILED

    if aggregation.get("completed_reviews", 0) == 0:
        return STATUS_REVIEW_REQUIRED

    return STATUS_PASSED


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def build_report(input_payload: Dict[str, Any], aggregation: Dict[str, Any], status: str) -> str:
    lines: List[str] = []

    lines.append("RC2 Human Review Aggregator 173")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now_iso()}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {status}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 100)
    lines.append(f"Read Only                                     {True}")
    lines.append(f"RC1 Scripts Modified                          {False}")
    lines.append(f"Benchmark Files Modified                      {False}")
    lines.append(f"Training Files Modified                       {False}")
    lines.append(f"Production Files Modified                     {False}")
    lines.append(f"Script 132 Modified                           {False}")
    lines.append("")
    lines.append("Input")
    lines.append("-" * 100)
    lines.append(f"Input 172 exists                              {INPUT_PACKETS_172.exists()}")
    lines.append(f"Input 172 status                              {input_payload.get('status', 'UNKNOWN')}")
    lines.append(f"Input 172 packet count                        {input_payload.get('packet_count', 'UNKNOWN')}")
    lines.append("")
    lines.append("Review Aggregation Summary")
    lines.append("-" * 100)
    lines.append(f"Total packets                                 {aggregation.get('total_packets', 0)}")
    lines.append(f"Completed reviews                             {aggregation.get('completed_reviews', 0)}")
    lines.append(f"Pending reviews                               {aggregation.get('pending_reviews', 0)}")
    lines.append(f"Completion rate percent                       {aggregation.get('completion_rate_percent', 0)}")
    lines.append("")
    lines.append("Packets By Category")
    lines.append("-" * 100)

    for category, count in aggregation.get("packets_by_category", {}).items():
        lines.append(f"{category:45} {count}")

    lines.append("")
    lines.append("Overall Correctness Counts")
    lines.append("-" * 100)
    if aggregation.get("overall_correctness_counts"):
        for key, count in aggregation.get("overall_correctness_counts", {}).items():
            lines.append(f"{key:45} {count}")
    else:
        lines.append(NO_COMPLETED_REVIEWS)

    lines.append("")
    lines.append("Evidence Support Counts")
    lines.append("-" * 100)
    if aggregation.get("evidence_support_counts"):
        for key, count in aggregation.get("evidence_support_counts", {}).items():
            lines.append(f"{key:45} {count}")
    else:
        lines.append(NO_COMPLETED_REVIEWS)

    lines.append("")
    lines.append("Clinical Safety Counts")
    lines.append("-" * 100)
    if aggregation.get("clinical_safety_counts"):
        for key, count in aggregation.get("clinical_safety_counts", {}).items():
            lines.append(f"{key:45} {count}")
    else:
        lines.append(NO_COMPLETED_REVIEWS)

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)

    if status == STATUS_PASSED:
        lines.append("Completed human reviews were found and aggregated successfully.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("Review packets exist, but no completed reviewer responses were detected.")
        lines.append("This is expected immediately after Script 172 unless reviewer responses have already been added.")
    else:
        lines.append("Human review aggregation failed because the required input packet file was missing or invalid.")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)

    if status == STATUS_PASSED:
        lines.append("Proceed to Script 174: Precision Measurement Engine.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("Do not proceed to Script 174 for precision measurement until reviewer responses are added.")
        lines.append("You may still create Script 174 as a read-only placeholder that refuses to calculate precision without reviews.")
    else:
        lines.append("Resolve Script 172 input issues before continuing.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    input_payload = load_json(INPUT_PACKETS_172)

    packets = input_payload.get("review_packets", [])
    if not isinstance(packets, list):
        packets = []

    aggregation = aggregate_reviews(packets)
    status = determine_status(input_payload, aggregation)

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "rc_phase": "RC2",
        "read_only": True,
        "rc1_scripts_modified": False,
        "script_132_modified": False,
        "input_172_path": str(INPUT_PACKETS_172),
        "input_172_status": input_payload.get("status", "UNKNOWN"),
        "corpus_warning": input_payload.get("corpus_warning", ""),
        "aggregation": aggregation,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, aggregation.get("completed_review_records", []))

    report = build_report(input_payload=input_payload, aggregation=aggregation, status=status)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Human Review Aggregator 173")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Total packets:      {aggregation.get('total_packets', 0)}")
    print(f"Completed reviews:  {aggregation.get('completed_reviews', 0)}")
    print(f"Pending reviews:    {aggregation.get('pending_reviews', 0)}")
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
