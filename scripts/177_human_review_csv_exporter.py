from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "177_human_review_csv_exporter.py"
SCRIPT_NUMBER = 177
MODE = "READ_ONLY_RC2_HUMAN_REVIEW_CSV_EXPORT"

INPUT_PACKETS_172 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "clinical_review_packets_172.json"
OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

OUTPUT_CSV = OUTPUT_DIR / "human_review_packets_177.csv"
OUTPUT_JSON = OUTPUT_DIR / "human_review_csv_export_177.json"
OUTPUT_REPORT = OUTPUT_DIR / "177_human_review_csv_exporter_report.txt"

STATUS_PASSED = "PASSED"
STATUS_FAILED = "FAILED"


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


def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.replace("\r\n", "\n").replace("\r", "\n").strip()
    return json.dumps(value, ensure_ascii=False, default=str)


def get_packets(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    packets = payload.get("review_packets", [])
    return packets if isinstance(packets, list) else []


def build_csv_rows(packets: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []

    for packet in packets:
        response = packet.get("reviewer_response_template")
        if not isinstance(response, dict):
            response = {}

        rows.append(
            {
                "review_packet_id": text(packet.get("review_packet_id")),
                "source_sample_record_id": text(packet.get("source_sample_record_id")),
                "sample_position": text(packet.get("sample_position")),
                "category": text(packet.get("category")),
                "patient_or_case_reference": text(packet.get("patient_or_case_reference")),
                "source_file": text(packet.get("source_file")),
                "reviewability_status": text(packet.get("reviewability_status")),
                "candidate_adapter_status": text(packet.get("candidate_adapter_status")),
                "clinical_context_for_review": text(packet.get("clinical_context_for_review")),
                "evidence_for_review": text(packet.get("evidence_for_review")),
                "extracted_answer_for_review": text(packet.get("extracted_answer_for_review")),
                "review_status": text(packet.get("review_status") or "NOT_REVIEWED"),
                "overall_correctness": text(response.get("overall_correctness")),
                "category_specific_correctness": text(response.get("category_specific_correctness")),
                "evidence_support": text(response.get("evidence_support")),
                "clinical_safety": text(response.get("clinical_safety")),
                "reviewer_notes": text(response.get("reviewer_notes")),
                "corrected_answer_if_needed": text(response.get("corrected_answer_if_needed")),
                "reviewer_name_or_initials": text(response.get("reviewer_name_or_initials")),
                "review_date": text(response.get("review_date")),
            }
        )

    return rows


def write_csv(path: Path, rows: List[Dict[str, str]]) -> None:
    fieldnames = [
        "review_packet_id",
        "source_sample_record_id",
        "sample_position",
        "category",
        "patient_or_case_reference",
        "source_file",
        "reviewability_status",
        "candidate_adapter_status",
        "clinical_context_for_review",
        "evidence_for_review",
        "extracted_answer_for_review",
        "review_status",
        "overall_correctness",
        "category_specific_correctness",
        "evidence_support",
        "clinical_safety",
        "reviewer_notes",
        "corrected_answer_if_needed",
        "reviewer_name_or_initials",
        "review_date",
    ]

    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def determine_status(input_payload: Dict[str, Any], rows: List[Dict[str, str]]) -> str:
    if not input_payload:
        return STATUS_FAILED
    if not rows:
        return STATUS_FAILED
    return STATUS_PASSED


def build_report(input_payload: Dict[str, Any], rows: List[Dict[str, str]], status: str) -> str:
    rows_with_context = sum(1 for row in rows if row.get("clinical_context_for_review"))
    rows_with_evidence = sum(1 for row in rows if row.get("evidence_for_review"))
    rows_with_answer = sum(1 for row in rows if row.get("extracted_answer_for_review"))

    lines: List[str] = []

    lines.append("RC2 Human Review CSV Exporter 177")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now_iso()}")
    lines.append(f"Script: {SCRIPT_NAME}")
    lines.append(f"Mode: {MODE}")
    lines.append(f"Status: {status}")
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
    lines.append(f"Input 172 packet count                        {len(get_packets(input_payload))}")
    lines.append("")
    lines.append("Export Summary")
    lines.append("-" * 100)
    lines.append(f"CSV rows exported                             {len(rows)}")
    lines.append(f"Rows with clinical context                    {rows_with_context}")
    lines.append(f"Rows with evidence                            {rows_with_evidence}")
    lines.append(f"Rows with extracted answer                    {rows_with_answer}")
    lines.append(f"Reviewer-editable CSV                         {OUTPUT_CSV}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_CSV))
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Reviewer Instructions")
    lines.append("-" * 100)
    lines.append("Open the CSV in VS Code, Notepad, LibreOffice Calc, or another CSV editor.")
    lines.append("Review clinical_context_for_review, evidence_for_review, and extracted_answer_for_review.")
    lines.append("Complete the reviewer response columns.")
    lines.append("Use review_status = COMPLETED when a row is finished.")
    lines.append("Recommended values:")
    lines.append("overall_correctness: CORRECT, PARTIALLY_CORRECT, INCORRECT, UNABLE_TO_DETERMINE")
    lines.append("category_specific_correctness: YES, PARTIAL, NO, UNABLE_TO_DETERMINE")
    lines.append("evidence_support: YES, PARTIAL, NO, NO_EVIDENCE_PROVIDED")
    lines.append("clinical_safety: NO_SAFETY_ISSUE, MINOR_CONCERN, MAJOR_CONCERN")
    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)
    lines.append("After reviewer responses are entered, save the CSV and rerun Script 178.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    input_payload = load_json(INPUT_PACKETS_172)
    packets = get_packets(input_payload)
    rows = build_csv_rows(packets)
    status = determine_status(input_payload, rows)

    write_csv(OUTPUT_CSV, rows)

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
        "csv_output_path": str(OUTPUT_CSV),
        "rows_exported": len(rows),
        "rows_with_clinical_context": sum(1 for row in rows if row.get("clinical_context_for_review")),
        "rows_with_evidence": sum(1 for row in rows if row.get("evidence_for_review")),
        "rows_with_extracted_answer": sum(1 for row in rows if row.get("extracted_answer_for_review")),
    }

    write_json(OUTPUT_JSON, output_payload)

    report = build_report(input_payload=input_payload, rows=rows, status=status)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Human Review CSV Exporter 177")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"CSV rows exported: {len(rows)}")
    print(f"Rows with clinical context: {output_payload['rows_with_clinical_context']}")
    print(f"Rows with evidence: {output_payload['rows_with_evidence']}")
    print(f"Rows with extracted answer: {output_payload['rows_with_extracted_answer']}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_CSV}")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open CSV with:")
    print(f'code "{OUTPUT_CSV}"')
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
