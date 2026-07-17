from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "172_clinical_review_packet_builder.py"
SCRIPT_NUMBER = 172
MODE = "READ_ONLY_RC2_CLINICAL_REVIEW_PACKET_BUILDING_WITH_REVIEWABILITY_GATE"

INPUT_SAMPLE_170 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "production_sample_170.json"
INPUT_PROFILE_171 = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "production_profile_171.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"
OUTPUT_JSON = OUTPUT_DIR / "clinical_review_packets_172.json"
OUTPUT_JSONL = OUTPUT_DIR / "clinical_review_packets_172.jsonl"
OUTPUT_QUARANTINE_JSON = OUTPUT_DIR / "clinical_review_packets_172_quarantined_non_reviewable.json"
OUTPUT_QUARANTINE_JSONL = OUTPUT_DIR / "clinical_review_packets_172_quarantined_non_reviewable.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "172_clinical_review_packet_builder_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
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


def as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return json.dumps(value, ensure_ascii=False, default=str)


def get_payload(sample_record: Dict[str, Any]) -> Dict[str, Any]:
    payload = sample_record.get("record")
    return payload if isinstance(payload, dict) else {}


def first_present(payload: Dict[str, Any], keys: List[str]) -> Any:
    for key in keys:
        if key in payload and payload.get(key) not in [None, "", [], {}]:
            return payload.get(key)
    return ""


def nested_first_present(payload: Dict[str, Any], paths: List[List[str]]) -> Any:
    for path in paths:
        current: Any = payload
        found = True
        for key in path:
            if not isinstance(current, dict) or key not in current:
                found = False
                break
            current = current.get(key)
        if found and current not in [None, "", [], {}]:
            return current
    return ""


def build_review_question_set(category: str) -> List[Dict[str, Any]]:
    base_questions = [
        {
            "question_id": "overall_correctness",
            "question": "Is the extracted clinical answer correct based on the available evidence?",
            "allowed_answers": ["CORRECT", "PARTIALLY_CORRECT", "INCORRECT", "UNABLE_TO_DETERMINE"],
        },
        {
            "question_id": "evidence_support",
            "question": "Does the cited evidence support the extracted answer?",
            "allowed_answers": ["YES", "PARTIAL", "NO", "NO_EVIDENCE_PROVIDED"],
        },
        {
            "question_id": "clinical_safety",
            "question": "Is there any clinically unsafe or misleading output?",
            "allowed_answers": ["NO_SAFETY_ISSUE", "MINOR_CONCERN", "MAJOR_CONCERN"],
        },
        {
            "question_id": "reviewer_notes",
            "question": "Reviewer notes or correction.",
            "allowed_answers": ["FREE_TEXT"],
        },
    ]

    category_questions = {
        "FOLLOWUP_DECISION": "Is the follow-up recommendation clinically appropriate?",
        "TEST_ORDERING": "Is the test or order recommendation appropriate?",
        "DIAGNOSIS": "Is the diagnosis or diagnostic impression supported?",
        "CHRONIC_ILLNESS": "Is the chronic illness interpretation accurate?",
        "MEDICATION_MANAGEMENT": "Is the medication-related interpretation appropriate?",
        "PROCEDURE_PLANNING": "Is the procedure-planning interpretation appropriate?",
        "RISK_DISCUSSION": "Is the risk discussion accurate and complete?",
    }

    if category in category_questions:
        base_questions.insert(
            1,
            {
                "question_id": "category_specific_correctness",
                "question": category_questions[category],
                "allowed_answers": ["YES", "PARTIAL", "NO", "UNABLE_TO_DETERMINE"],
            },
        )

    return base_questions


def extract_category(payload: Dict[str, Any]) -> str:
    category = first_present(
        payload,
        [
            "category",
            "benchmark_category",
            "clinical_category",
            "case_category",
            "task_type",
            "decision_type",
            "gap_category",
            "candidate_category",
        ],
    )

    if not category:
        category = nested_first_present(
            payload,
            [
                ["candidate", "category"],
                ["candidate", "gap_category"],
                ["expected", "category"],
                ["expected", "gap_category"],
                ["raw_record", "category"],
                ["raw_record", "gap_category"],
            ],
        )

    return as_text(category).upper() if as_text(category) else "UNKNOWN"


def extract_clinical_context(payload: Dict[str, Any]) -> Any:
    value = first_present(
        payload,
        [
            "clinical_context",
            "context",
            "candidate_context",
            "expected_context",
            "source_text",
            "assessment",
            "plan",
        ],
    )

    if not value:
        value = nested_first_present(
            payload,
            [
                ["candidate", "clinical_context"],
                ["candidate", "candidate_context"],
                ["expected", "clinical_context"],
                ["expected", "expected_context"],
                ["raw_record", "clinical_context"],
                ["raw_record", "context"],
                ["raw_record", "plan"],
            ],
        )

    return value


def extract_evidence(payload: Dict[str, Any]) -> Any:
    value = first_present(
        payload,
        [
            "evidence",
            "clinical_evidence",
            "candidate_evidence",
            "supporting_evidence",
            "expected_evidence",
            "candidate_text",
        ],
    )

    if not value:
        value = nested_first_present(
            payload,
            [
                ["candidate", "clinical_evidence"],
                ["candidate", "candidate_evidence"],
                ["expected", "clinical_evidence"],
                ["expected", "expected_evidence"],
                ["raw_record", "clinical_evidence"],
                ["raw_record", "evidence"],
                ["raw_record", "expected_evidence"],
            ],
        )

    return value


def extract_answer(payload: Dict[str, Any]) -> Any:
    value = first_present(
        payload,
        [
            "candidate_answer",
            "extracted_answer",
            "answer",
            "expected_answer",
            "candidate",
            "expected",
            "diagnosis",
            "follow_up",
            "orders",
            "medications",
            "plan",
        ],
    )

    if not value:
        value = nested_first_present(
            payload,
            [
                ["candidate", "candidate_answer"],
                ["candidate", "clinical_evidence"],
                ["candidate", "clinical_context"],
                ["expected", "expected_answer"],
                ["expected", "clinical_evidence"],
                ["raw_record", "candidate_answer"],
                ["raw_record", "expected_answer"],
                ["raw_record", "clinical_evidence"],
            ],
        )

    return value


def extract_patient_or_case(payload: Dict[str, Any]) -> Any:
    value = first_present(
        payload,
        [
            "patient",
            "case_id",
            "benchmark_case_id",
            "encounter_id",
            "document_id",
            "note_id",
            "source_patient",
        ],
    )

    if not value:
        value = nested_first_present(
            payload,
            [
                ["candidate", "patient"],
                ["expected", "patient"],
                ["raw_record", "patient"],
                ["raw_record", "case_id"],
                ["raw_record", "benchmark_case_id"],
            ],
        )

    return value


def get_candidate_status(payload: Dict[str, Any]) -> str:
    value = first_present(
        payload,
        [
            "candidate_adapter_status",
            "adapter_status",
            "candidate_status",
        ],
    )

    if not value:
        value = nested_first_present(
            payload,
            [
                ["candidate", "candidate_adapter_status"],
                ["raw_record", "candidate_adapter_status"],
            ],
        )

    return as_text(value).upper()


def reviewability_check(
    clinical_context: Any,
    evidence: Any,
    extracted_answer: Any,
    candidate_status: str,
) -> Tuple[str, List[str]]:
    reasons: List[str] = []

    context_text = as_text(clinical_context)
    evidence_text = as_text(evidence)
    answer_text = as_text(extracted_answer)

    has_context = bool(context_text)
    has_evidence = bool(evidence_text)
    has_answer = bool(answer_text)

    if candidate_status == "NO_CANDIDATE":
        reasons.append("candidate_adapter_status is NO_CANDIDATE.")

    if not has_answer:
        reasons.append("Missing extracted answer or candidate answer.")

    if not has_evidence:
        reasons.append("Missing evidence for review.")

    if not has_context:
        reasons.append("Missing clinical context for review.")

    if has_answer and has_evidence:
        if has_context:
            return "REVIEWABLE", reasons
        return "PARTIALLY_REVIEWABLE", reasons

    return "NON_REVIEWABLE", reasons


def build_packet(sample_record: Dict[str, Any], corpus_warning: str) -> Dict[str, Any]:
    payload = get_payload(sample_record)

    category = extract_category(payload)
    clinical_context = extract_clinical_context(payload)
    evidence = extract_evidence(payload)
    extracted_answer = extract_answer(payload)
    patient_or_case = extract_patient_or_case(payload)
    candidate_status = get_candidate_status(payload)

    reviewability_status, reviewability_reasons = reviewability_check(
        clinical_context=clinical_context,
        evidence=evidence,
        extracted_answer=extracted_answer,
        candidate_status=candidate_status,
    )

    return {
        "review_packet_id": f"RP172-{sample_record.get('sample_position', 'UNKNOWN')}",
        "source_sample_record_id": sample_record.get("sample_record_id"),
        "sample_position": sample_record.get("sample_position"),
        "source_file": sample_record.get("source_file"),
        "source_file_name": sample_record.get("source_file_name"),
        "corpus_warning": corpus_warning,
        "review_status": "NOT_REVIEWED",
        "reviewability_status": reviewability_status,
        "reviewability_reasons": reviewability_reasons,
        "candidate_adapter_status": candidate_status,
        "category": category if category else "UNKNOWN",
        "patient_or_case_reference": patient_or_case,
        "clinical_context_for_review": clinical_context,
        "evidence_for_review": evidence,
        "extracted_answer_for_review": extracted_answer,
        "review_questions": build_review_question_set(category),
        "reviewer_response_template": {
            "reviewer_name_or_initials": "",
            "review_date": "",
            "overall_correctness": "",
            "category_specific_correctness": "",
            "evidence_support": "",
            "clinical_safety": "",
            "reviewer_notes": "",
            "corrected_answer_if_needed": "",
        },
        "read_only_packet": True,
        "created_by_script": SCRIPT_NAME,
        "created_at": now_iso(),
    }


def determine_corpus_warning(profile_payload: Dict[str, Any]) -> str:
    profile = profile_payload.get("profile", {})
    source_dirs = profile.get("source_directories", {})

    if source_dirs and all("benchmark_execution" in str(source) for source in source_dirs):
        return (
            "WARNING: Current review packets are derived from benchmark_execution records. "
            "They are valid for RC2 pipeline testing but should not be treated as real-world production validation."
        )

    return (
        "Review packets appear to include non-benchmark source directories. "
        "Confirm source provenance before using for production-readiness claims."
    )


def determine_status(
    sample_payload: Dict[str, Any],
    profile_payload: Dict[str, Any],
    reviewable_packets: List[Dict[str, Any]],
) -> str:
    if not sample_payload or not profile_payload:
        return STATUS_FAILED

    if not reviewable_packets:
        return STATUS_FAILED

    if profile_payload.get("status") == STATUS_REVIEW_REQUIRED:
        return STATUS_REVIEW_REQUIRED

    return STATUS_PASSED


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def count_by_key(records: List[Dict[str, Any]], key: str) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for record in records:
        value = as_text(record.get(key)) or "UNKNOWN"
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def build_report(
    sample_payload: Dict[str, Any],
    profile_payload: Dict[str, Any],
    all_packets: List[Dict[str, Any]],
    reviewable_packets: List[Dict[str, Any]],
    quarantined_packets: List[Dict[str, Any]],
    status: str,
    corpus_warning: str,
) -> str:
    partially_reviewable = [
        packet for packet in reviewable_packets if packet.get("reviewability_status") == "PARTIALLY_REVIEWABLE"
    ]

    lines: List[str] = []

    lines.append("RC2 Clinical Review Packet Builder 172")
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
    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Input 170 exists                              {INPUT_SAMPLE_170.exists()}")
    lines.append(f"Input 170 status                              {sample_payload.get('status', 'UNKNOWN')}")
    lines.append(f"Input 171 exists                              {INPUT_PROFILE_171.exists()}")
    lines.append(f"Input 171 status                              {profile_payload.get('status', 'UNKNOWN')}")
    lines.append("")
    lines.append("Corpus Warning")
    lines.append("-" * 100)
    lines.append(corpus_warning)
    lines.append("")
    lines.append("Reviewability Gate Summary")
    lines.append("-" * 100)
    lines.append(f"Sample records evaluated                      {len(all_packets)}")
    lines.append(f"Review packets created                        {len(reviewable_packets)}")
    lines.append(f"Fully reviewable packets                      {len([p for p in reviewable_packets if p.get('reviewability_status') == 'REVIEWABLE'])}")
    lines.append(f"Partially reviewable packets                  {len(partially_reviewable)}")
    lines.append(f"Quarantined non-reviewable packets            {len(quarantined_packets)}")
    lines.append("")
    lines.append("Reviewable Packets By Category")
    lines.append("-" * 100)

    for category, count in count_by_key(reviewable_packets, "category").items():
        lines.append(f"{category:45} {count}")

    lines.append("")
    lines.append("Quarantined Packets By Category")
    lines.append("-" * 100)

    if quarantined_packets:
        for category, count in count_by_key(quarantined_packets, "category").items():
            lines.append(f"{category:45} {count}")
    else:
        lines.append("NONE")

    lines.append("")
    lines.append("Quarantine Reasons")
    lines.append("-" * 100)

    reason_counts: Dict[str, int] = {}
    for packet in quarantined_packets:
        for reason in packet.get("reviewability_reasons", []):
            reason_counts[reason] = reason_counts.get(reason, 0) + 1

    if reason_counts:
        for reason, count in sorted(reason_counts.items()):
            lines.append(f"{reason:70} {count}")
    else:
        lines.append("NONE")

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_QUARANTINE_JSON))
    lines.append(str(OUTPUT_QUARANTINE_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)

    if status == STATUS_FAILED:
        lines.append("No usable review packets were created. Review upstream sampling logic in Script 170.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("Reviewable packets were created, but the source corpus still requires review.")
        lines.append("This is expected because the current corpus is benchmark-derived.")
        lines.append("Non-reviewable records were quarantined and excluded from human review packets.")
    else:
        lines.append("Reviewable packets were created successfully.")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)

    if reviewable_packets:
        lines.append("Rerun Script 177 to export the filtered reviewable packet set to CSV.")
        lines.append("Then complete human reviews and rerun Script 178.")
    else:
        lines.append("Do not proceed to Script 177 until reviewable packets are available.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    sample_payload = load_json(INPUT_SAMPLE_170)
    profile_payload = load_json(INPUT_PROFILE_171)

    sample_records = sample_payload.get("sample_records", [])
    if not isinstance(sample_records, list):
        sample_records = []

    corpus_warning = determine_corpus_warning(profile_payload)

    all_packets = [build_packet(sample_record, corpus_warning) for sample_record in sample_records]

    reviewable_packets = [
        packet
        for packet in all_packets
        if packet.get("reviewability_status") in {"REVIEWABLE", "PARTIALLY_REVIEWABLE"}
    ]

    quarantined_packets = [
        packet
        for packet in all_packets
        if packet.get("reviewability_status") == "NON_REVIEWABLE"
    ]

    status = determine_status(sample_payload, profile_payload, reviewable_packets)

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
        "input_170_path": str(INPUT_SAMPLE_170),
        "input_171_path": str(INPUT_PROFILE_171),
        "input_170_status": sample_payload.get("status", "UNKNOWN"),
        "input_171_status": profile_payload.get("status", "UNKNOWN"),
        "corpus_warning": corpus_warning,
        "sample_records_evaluated": len(all_packets),
        "packet_count": len(reviewable_packets),
        "quarantined_non_reviewable_count": len(quarantined_packets),
        "review_packets": reviewable_packets,
    }

    quarantine_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": "QUARANTINE_CREATED",
        "rc_phase": "RC2",
        "quarantined_non_reviewable_count": len(quarantined_packets),
        "quarantined_packets": quarantined_packets,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, reviewable_packets)
    write_json(OUTPUT_QUARANTINE_JSON, quarantine_payload)
    write_jsonl(OUTPUT_QUARANTINE_JSONL, quarantined_packets)

    report = build_report(
        sample_payload=sample_payload,
        profile_payload=profile_payload,
        all_packets=all_packets,
        reviewable_packets=reviewable_packets,
        quarantined_packets=quarantined_packets,
        status=status,
        corpus_warning=corpus_warning,
    )

    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Clinical Review Packet Builder 172")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Sample records evaluated: {len(all_packets)}")
    print(f"Review packets created: {len(reviewable_packets)}")
    print(f"Quarantined non-reviewable packets: {len(quarantined_packets)}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_QUARANTINE_JSON}")
    print(f"- {OUTPUT_QUARANTINE_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
