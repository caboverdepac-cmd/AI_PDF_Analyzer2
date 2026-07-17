#!/usr/bin/env python3
"""
124 Review Queue Promotion Tool

Purpose:
Interactively review records from Script 123 review_queue.json and promote
approved records into a manually reviewed training dataset.

Input:
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\review_queue.json

Outputs:
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\reviewed_training_examples.json
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\reviewed_training_examples.jsonl
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\rejected_review_examples.json
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\rejected_review_examples.jsonl
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\review_decisions.json
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\review_progress.json
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\review_summary.json
C:\\AI_PDF_Analyzer\\analytics\\training_dataset\\review_summary.txt
"""

from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_DIR = PROJECT_ROOT / "analytics" / "training_dataset"

REVIEW_QUEUE_JSON = DATASET_DIR / "review_queue.json"
CONFIRMED_TRAINING_JSON = DATASET_DIR / "confirmed_training_examples.json"

REVIEWED_TRAINING_JSON = DATASET_DIR / "reviewed_training_examples.json"
REVIEWED_TRAINING_JSONL = DATASET_DIR / "reviewed_training_examples.jsonl"

REJECTED_JSON = DATASET_DIR / "rejected_review_examples.json"
REJECTED_JSONL = DATASET_DIR / "rejected_review_examples.jsonl"

REVIEW_DECISIONS_JSON = DATASET_DIR / "review_decisions.json"
REVIEW_PROGRESS_JSON = DATASET_DIR / "review_progress.json"

REVIEW_SUMMARY_JSON = DATASET_DIR / "review_summary.json"
REVIEW_SUMMARY_TXT = DATASET_DIR / "review_summary.txt"

REVIEWER_NAME = "Marcos"


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def now_timestamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        if default is not None:
            return default
        raise FileNotFoundError(f"Required file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def save_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def safe_str(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    return str(value).strip()


def get_nested(record: Dict[str, Any], path: List[str], default: Any = None) -> Any:
    current: Any = record

    for key in path:
        if not isinstance(current, dict):
            return default

        if key not in current:
            return default

        current = current[key]

    return current


def get_source_support(record: Dict[str, Any]) -> List[str]:
    possible_paths = [
        ["original_record", "original_record", "source_support"],
        ["original_record", "source_support"],
        ["source_support"],
    ]

    for path in possible_paths:
        value = get_nested(record, path, default=None)

        if isinstance(value, list):
            return [safe_str(item) for item in value if safe_str(item)]

        if isinstance(value, str) and value.strip():
            return [value.strip()]

    return []


def get_capture_status(record: Dict[str, Any]) -> str:
    possible_paths = [
        ["original_record", "original_record", "capture_status"],
        ["original_record", "capture_status"],
        ["capture_status"],
    ]

    for path in possible_paths:
        value = get_nested(record, path, default=None)
        if safe_str(value):
            return safe_str(value)

    return "UNKNOWN"


def get_review_key(index: int, record: Dict[str, Any]) -> str:
    patient = safe_str(record.get("patient", "UNKNOWN"))
    category = safe_str(record.get("gap_category", "UNKNOWN"))
    term = safe_str(record.get("gap_term", "UNKNOWN"))
    source_file = safe_str(record.get("source_file", "UNKNOWN"))
    return f"{index:04d}|{patient}|{category}|{term}|{source_file}"


def print_wrapped_block(title: str, lines: List[str]) -> None:
    print("-" * 72)
    print(title)
    print("-" * 72)

    if not lines:
        print("[None found]")
        return

    for item in lines:
        print(f"- {item}")


def display_record(index: int, total: int, record: Dict[str, Any], decision: Optional[Dict[str, Any]]) -> None:
    clear_screen()

    source_support = get_source_support(record)
    capture_status = get_capture_status(record)

    print("=" * 72)
    print(f"SCRIPT 124 REVIEW QUEUE PROMOTION TOOL")
    print("=" * 72)
    print(f"Record {index + 1} / {total}")
    print("=" * 72)
    print("")

    if decision:
        print(f"Existing Decision: {decision.get('manual_review_decision', 'UNKNOWN')}")
        if decision.get("rejection_reason"):
            print(f"Rejection Reason: {decision.get('rejection_reason')}")
        print("")

    print(f"Patient:              {safe_str(record.get('patient', 'UNKNOWN'))}")
    print(f"Category:             {safe_str(record.get('gap_category', 'UNKNOWN'))}")
    print(f"Term:                 {safe_str(record.get('gap_term', 'UNKNOWN'))}")
    print(f"Capture Status:       {capture_status}")
    print(f"Validation Status:    {safe_str(record.get('validation_status', 'UNKNOWN'))}")
    print(f"Source File:          {safe_str(record.get('source_file', 'UNKNOWN'))}")
    print("")

    validation_reasons = record.get("validation_reasons", [])
    if isinstance(validation_reasons, str):
        validation_reasons = [validation_reasons]

    print_wrapped_block("VALIDATION REASONS", validation_reasons)
    print("")

    review_reason = safe_str(record.get("review_reason", ""))
    if review_reason:
        print_wrapped_block("REVIEW REASON", [review_reason])
        print("")

    focus = safe_str(record.get("recommended_extractor_focus", ""))
    if focus:
        print_wrapped_block("RECOMMENDED EXTRACTOR FOCUS", [focus])
        print("")

    gap_context = safe_str(record.get("gap_context", ""))
    if gap_context:
        print_wrapped_block("GAP CONTEXT", [gap_context])
        print("")

    print_wrapped_block("SOURCE SUPPORT", source_support)
    print("")

    print("=" * 72)
    print("[A] Approve for training")
    print("[R] Reject")
    print("[N] Reject + note")
    print("[S] Skip")
    print("[B] Back one record")
    print("[Q] Quit and save")
    print("=" * 72)


def build_decision(
    index: int,
    record: Dict[str, Any],
    decision_value: str,
    rejection_reason: str = "",
) -> Dict[str, Any]:
    reviewed = dict(record)
    reviewed["manual_review_decision"] = decision_value
    reviewed["review_timestamp"] = now_timestamp()
    reviewed["reviewer"] = REVIEWER_NAME
    reviewed["review_record_number"] = index + 1
    reviewed["review_key"] = get_review_key(index, record)

    if decision_value == "APPROVED":
        reviewed["training_label"] = "positive_extraction_failure_training_example"
        reviewed["approved_for_training"] = True
        reviewed.pop("rejection_reason", None)

    elif decision_value == "REJECTED":
        reviewed["approved_for_training"] = False
        reviewed["training_label"] = "rejected_manual_review_example"

        if rejection_reason:
            reviewed["rejection_reason"] = rejection_reason

    return reviewed


def rebuild_outputs(
    review_queue: List[Dict[str, Any]],
    decisions: Dict[str, Dict[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    approved: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []

    for index, record in enumerate(review_queue):
        key = get_review_key(index, record)
        decision = decisions.get(key)

        if not decision:
            skipped.append(record)
            continue

        if decision.get("manual_review_decision") == "APPROVED":
            approved.append(decision)
        elif decision.get("manual_review_decision") == "REJECTED":
            rejected.append(decision)
        else:
            skipped.append(record)

    return {
        "approved": approved,
        "rejected": rejected,
        "skipped": skipped,
    }


def build_summary(
    review_queue: List[Dict[str, Any]],
    approved: List[Dict[str, Any]],
    rejected: List[Dict[str, Any]],
    skipped: List[Dict[str, Any]],
) -> Dict[str, Any]:
    confirmed_training = load_json(CONFIRMED_TRAINING_JSON, default=[])
    if not isinstance(confirmed_training, list):
        confirmed_training = []

    approved_by_category = Counter(safe_str(r.get("gap_category", "UNKNOWN")) for r in approved)
    rejected_by_category = Counter(safe_str(r.get("gap_category", "UNKNOWN")) for r in rejected)
    skipped_by_category = Counter(safe_str(r.get("gap_category", "UNKNOWN")) for r in skipped)

    rejection_reasons = Counter(
        safe_str(r.get("rejection_reason", "No reason provided")) or "No reason provided"
        for r in rejected
    )

    return {
        "script": "124_review_queue_promotion_tool.py",
        "generated_at": now_timestamp(),
        "reviewer": REVIEWER_NAME,
        "input_file": str(REVIEW_QUEUE_JSON),
        "counts": {
            "total_review_queue_records": len(review_queue),
            "approved_review_examples": len(approved),
            "rejected_review_examples": len(rejected),
            "skipped_or_unreviewed_records": len(skipped),
            "existing_confirmed_training_examples": len(confirmed_training),
            "combined_training_examples_after_review": len(confirmed_training) + len(approved),
        },
        "breakdowns": {
            "approved_by_category": dict(approved_by_category.most_common()),
            "rejected_by_category": dict(rejected_by_category.most_common()),
            "skipped_by_category": dict(skipped_by_category.most_common()),
            "rejection_reasons": dict(rejection_reasons.most_common()),
        },
        "output_files": {
            "reviewed_training_examples_json": str(REVIEWED_TRAINING_JSON),
            "reviewed_training_examples_jsonl": str(REVIEWED_TRAINING_JSONL),
            "rejected_review_examples_json": str(REJECTED_JSON),
            "rejected_review_examples_jsonl": str(REJECTED_JSONL),
            "review_decisions_json": str(REVIEW_DECISIONS_JSON),
            "review_progress_json": str(REVIEW_PROGRESS_JSON),
            "review_summary_json": str(REVIEW_SUMMARY_JSON),
            "review_summary_txt": str(REVIEW_SUMMARY_TXT),
        },
    }


def write_summary_txt(summary: Dict[str, Any]) -> None:
    lines: List[str] = []

    lines.append("SCRIPT 124 REVIEW QUEUE PROMOTION SUMMARY")
    lines.append("=" * 72)
    lines.append("")
    lines.append(f"Generated At: {summary['generated_at']}")
    lines.append(f"Reviewer: {summary['reviewer']}")
    lines.append(f"Input File: {summary['input_file']}")
    lines.append("")

    lines.append("COUNTS")
    lines.append("-" * 72)
    for key, value in summary["counts"].items():
        lines.append(f"{key}: {value}")
    lines.append("")

    lines.append("APPROVED BY CATEGORY")
    lines.append("-" * 72)
    approved = summary["breakdowns"]["approved_by_category"]
    if approved:
        for category, count in approved.items():
            lines.append(f"{category}: {count}")
    else:
        lines.append("None")
    lines.append("")

    lines.append("REJECTED BY CATEGORY")
    lines.append("-" * 72)
    rejected = summary["breakdowns"]["rejected_by_category"]
    if rejected:
        for category, count in rejected.items():
            lines.append(f"{category}: {count}")
    else:
        lines.append("None")
    lines.append("")

    lines.append("REJECTION REASONS")
    lines.append("-" * 72)
    reasons = summary["breakdowns"]["rejection_reasons"]
    if reasons:
        for reason, count in reasons.items():
            lines.append(f"{reason}: {count}")
    else:
        lines.append("None")
    lines.append("")

    lines.append("OUTPUT FILES")
    lines.append("-" * 72)
    for label, path in summary["output_files"].items():
        lines.append(f"{label}: {path}")

    REVIEW_SUMMARY_TXT.write_text("\n".join(lines), encoding="utf-8")


def save_all_outputs(
    review_queue: List[Dict[str, Any]],
    decisions: Dict[str, Dict[str, Any]],
    current_index: int,
) -> None:
    outputs = rebuild_outputs(review_queue, decisions)

    approved = outputs["approved"]
    rejected = outputs["rejected"]
    skipped = outputs["skipped"]

    save_json(REVIEWED_TRAINING_JSON, approved)
    save_jsonl(REVIEWED_TRAINING_JSONL, approved)

    save_json(REJECTED_JSON, rejected)
    save_jsonl(REJECTED_JSONL, rejected)

    save_json(REVIEW_DECISIONS_JSON, decisions)

    progress = {
        "script": "124_review_queue_promotion_tool.py",
        "last_saved_at": now_timestamp(),
        "reviewer": REVIEWER_NAME,
        "current_index": current_index,
        "total_records": len(review_queue),
        "approved_count": len(approved),
        "rejected_count": len(rejected),
        "skipped_or_unreviewed_count": len(skipped),
        "remaining_count": max(len(review_queue) - current_index, 0),
    }

    save_json(REVIEW_PROGRESS_JSON, progress)

    summary = build_summary(review_queue, approved, rejected, skipped)
    save_json(REVIEW_SUMMARY_JSON, summary)
    write_summary_txt(summary)


def find_first_unreviewed_index(
    review_queue: List[Dict[str, Any]],
    decisions: Dict[str, Dict[str, Any]],
) -> int:
    for index, record in enumerate(review_queue):
        key = get_review_key(index, record)
        if key not in decisions:
            return index

    return len(review_queue)


def load_existing_decisions() -> Dict[str, Dict[str, Any]]:
    data = load_json(REVIEW_DECISIONS_JSON, default={})

    if isinstance(data, dict):
        return data

    return {}


def prompt_resume(review_queue: List[Dict[str, Any]], decisions: Dict[str, Dict[str, Any]]) -> int:
    first_unreviewed = find_first_unreviewed_index(review_queue, decisions)
    reviewed_count = len(decisions)

    if not REVIEW_PROGRESS_JSON.exists() and reviewed_count == 0:
        return 0

    clear_screen()
    print("=" * 72)
    print("EXISTING REVIEW SESSION DETECTED")
    print("=" * 72)
    print(f"Total records:       {len(review_queue)}")
    print(f"Decisions saved:     {reviewed_count}")
    print(f"First unreviewed:    {first_unreviewed + 1 if first_unreviewed < len(review_queue) else 'Complete'}")
    print("")
    print("[Y] Resume from first unreviewed record")
    print("[N] Start from record 1")
    print("[Q] Quit")
    print("=" * 72)

    while True:
        choice = input("Choice: ").strip().upper()

        if choice == "Y":
            return first_unreviewed

        if choice == "N":
            return 0

        if choice == "Q":
            raise SystemExit

        print("Invalid choice. Enter Y, N, or Q.")


def review_loop() -> None:
    review_queue = load_json(REVIEW_QUEUE_JSON)

    if not isinstance(review_queue, list):
        raise ValueError("review_queue.json must contain a JSON array.")

    decisions = load_existing_decisions()
    total = len(review_queue)

    current_index = prompt_resume(review_queue, decisions)

    while 0 <= current_index < total:
        record = review_queue[current_index]
        key = get_review_key(current_index, record)
        existing_decision = decisions.get(key)

        display_record(current_index, total, record, existing_decision)

        choice = input("Decision: ").strip().upper()

        if choice == "A":
            decisions[key] = build_decision(
                index=current_index,
                record=record,
                decision_value="APPROVED",
            )
            current_index += 1
            save_all_outputs(review_queue, decisions, current_index)

        elif choice == "R":
            decisions[key] = build_decision(
                index=current_index,
                record=record,
                decision_value="REJECTED",
                rejection_reason="No reason provided",
            )
            current_index += 1
            save_all_outputs(review_queue, decisions, current_index)

        elif choice == "N":
            reason = input("Enter rejection reason: ").strip()
            if not reason:
                reason = "No reason provided"

            decisions[key] = build_decision(
                index=current_index,
                record=record,
                decision_value="REJECTED",
                rejection_reason=reason,
            )
            current_index += 1
            save_all_outputs(review_queue, decisions, current_index)

        elif choice == "S":
            current_index += 1
            save_all_outputs(review_queue, decisions, current_index)

        elif choice == "B":
            current_index = max(current_index - 1, 0)
            save_all_outputs(review_queue, decisions, current_index)

        elif choice == "Q":
            save_all_outputs(review_queue, decisions, current_index)
            clear_screen()
            print("=" * 72)
            print("REVIEW SAVED")
            print("=" * 72)
            print(f"Progress saved to: {REVIEW_PROGRESS_JSON}")
            print(f"Decisions saved to: {REVIEW_DECISIONS_JSON}")
            print("=" * 72)
            return

        else:
            input("Invalid choice. Press Enter to continue...")

    save_all_outputs(review_queue, decisions, total)

    outputs = rebuild_outputs(review_queue, decisions)
    summary = build_summary(
        review_queue=review_queue,
        approved=outputs["approved"],
        rejected=outputs["rejected"],
        skipped=outputs["skipped"],
    )

    clear_screen()
    print("=" * 72)
    print("REVIEW COMPLETE")
    print("=" * 72)
    print(f"Total review queue records:        {summary['counts']['total_review_queue_records']}")
    print(f"Approved review examples:          {summary['counts']['approved_review_examples']}")
    print(f"Rejected review examples:          {summary['counts']['rejected_review_examples']}")
    print(f"Skipped or unreviewed records:     {summary['counts']['skipped_or_unreviewed_records']}")
    print("")
    print(f"Existing confirmed examples:       {summary['counts']['existing_confirmed_training_examples']}")
    print(f"Combined training examples:        {summary['counts']['combined_training_examples_after_review']}")
    print("")
    print("Files written:")
    print(f"  {REVIEWED_TRAINING_JSON}")
    print(f"  {REVIEWED_TRAINING_JSONL}")
    print(f"  {REJECTED_JSON}")
    print(f"  {REJECTED_JSONL}")
    print(f"  {REVIEW_DECISIONS_JSON}")
    print(f"  {REVIEW_PROGRESS_JSON}")
    print(f"  {REVIEW_SUMMARY_JSON}")
    print(f"  {REVIEW_SUMMARY_TXT}")
    print("=" * 72)


def main() -> None:
    try:
        review_loop()

    except KeyboardInterrupt:
        print("")
        print("Review interrupted. Existing saved decisions remain on disk.")
        print(f"Decisions file: {REVIEW_DECISIONS_JSON}")

    except Exception as exc:
        print("")
        print("=" * 72)
        print("SCRIPT 124 ERROR")
        print("=" * 72)
        print(str(exc))
        print("=" * 72)
        raise


if __name__ == "__main__":
    main()