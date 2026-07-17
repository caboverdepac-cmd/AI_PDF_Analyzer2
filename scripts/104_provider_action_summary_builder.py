#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
104_provider_action_summary_builder.py

Purpose:
    Build a provider-facing action summary from a batch audit manifest.

Primary Input:
    output/batch_audit_runs/<run_id>/batch_audit_manifest.json

Outputs:
    output/provider_action_summaries/<run_id>/
        provider_action_summary.json
        provider_action_summary.csv
        provider_action_summary.txt
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"
BATCH_RUNS_DIR = OUTPUT_DIR / "batch_audit_runs"
MANIFESTS_DIR = OUTPUT_DIR / "manifests"
PROVIDER_SUMMARY_ROOT = OUTPUT_DIR / "provider_action_summaries"

EM_CODES = {
    "99202", "99203", "99204", "99205",
    "99211", "99212", "99213", "99214", "99215",
}


def read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return {}


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def normalize_codes(value: Any) -> List[str]:
    if not value:
        return []

    if isinstance(value, list):
        raw_items = value
    else:
        raw_items = str(value).replace(";", ",").split(",")

    cleaned = []
    seen = set()

    for item in raw_items:
        code = str(item).strip()
        if not code:
            continue
        if code not in seen:
            cleaned.append(code)
            seen.add(code)

    return cleaned


def get_em_code(codes: List[str]) -> Optional[str]:
    ems = [code for code in codes if code in EM_CODES]
    if not ems:
        return None
    return sorted(ems)[-1]


def em_family(code: Optional[str]) -> str:
    if not code:
        return ""

    if code in {"99202", "99203", "99204", "99205"}:
        return "NEW"

    if code in {"99211", "99212", "99213", "99214", "99215"}:
        return "ESTABLISHED"

    return "OTHER"


def em_level(code: Optional[str]) -> int:
    if not code:
        return 0

    level_map = {
        "99202": 2,
        "99203": 3,
        "99204": 4,
        "99205": 5,
        "99211": 1,
        "99212": 2,
        "99213": 3,
        "99214": 4,
        "99215": 5,
    }

    return level_map.get(code, 0)


def compare_em(documented_em: Optional[str], recommended_em: Optional[str]) -> str:
    if documented_em and recommended_em:
        if documented_em == recommended_em:
            return "MATCH"

        documented_family = em_family(documented_em)
        recommended_family = em_family(recommended_em)

        if documented_family != recommended_family:
            return "DIFFERENT_EM_FAMILY_REVIEW"

        documented_level = em_level(documented_em)
        recommended_level = em_level(recommended_em)

        if documented_level < recommended_level:
            return "UNDERCODED"

        if documented_level > recommended_level:
            return "OVERCODED_REVIEW"

        return "REVIEW"

    if not documented_em and recommended_em:
        return "MISSING_EM"

    if documented_em and not recommended_em:
        return "DOCUMENTED_ONLY"

    return "NO_EM_FOUND"


def latest_batch_manifest() -> Path:
    manifests = sorted(
        BATCH_RUNS_DIR.glob("*/batch_audit_manifest.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not manifests:
        raise FileNotFoundError("No batch_audit_manifest.json files found.")

    return manifests[0]


def resolve_batch_manifest(arg: Optional[str]) -> Path:
    if not arg:
        return latest_batch_manifest()

    candidate = Path(arg)

    if candidate.exists():
        return candidate

    candidate = BATCH_RUNS_DIR / arg / "batch_audit_manifest.json"
    if candidate.exists():
        return candidate

    raise FileNotFoundError(f"Batch manifest not found: {arg}")


def load_encounter_manifest(note_id: str) -> Dict[str, Any]:
    path = MANIFESTS_DIR / f"{note_id}_manifest.json"
    data = read_json(path)
    data["_manifest_path"] = str(path)
    return data


def is_excluded_encounter(encounter: Dict[str, Any]) -> bool:
    if encounter.get("excluded_from_audit") is True:
        return True

    if encounter.get("exclude_from_provider_summary") is True:
        return True

    quality = str(encounter.get("encounter_quality") or "").strip().lower()
    if quality in {"demographic_only", "empty", "non_billable", "excluded"}:
        return True

    return False


def classify_change(
    documented_em: Optional[str],
    recommended_em: Optional[str],
    documented_cpts: List[str],
    recommended_cpts: List[str],
    modifier_25: str,
) -> str:
    em_status = compare_em(documented_em, recommended_em)

    missing_procedure_cpts = [
        code for code in recommended_cpts
        if code not in documented_cpts and code not in EM_CODES
    ]

    has_procedure = any(code not in EM_CODES for code in documented_cpts)
    modifier_review = (
        has_procedure
        and documented_em
        and str(modifier_25).upper() == "REVIEW"
    )

    changes = []

    if em_status == "MISSING_EM":
        changes.append("Missing E/M")
    elif em_status == "UNDERCODED":
        changes.append("Undercoded E/M")
    elif em_status == "OVERCODED_REVIEW":
        changes.append("Overcoded E/M Review")
    elif em_status == "DIFFERENT_EM_FAMILY_REVIEW":
        changes.append("Different E/M Family Review")
    elif em_status == "REVIEW":
        changes.append("E/M Review")

    if missing_procedure_cpts:
        changes.append("Missing Procedure CPT")

    if modifier_review:
        changes.append("Modifier 25 Review")

    if not changes:
        return "No coding change"

    return " + ".join(changes)


def build_reason(
    documented_em: Optional[str],
    recommended_em: Optional[str],
    documented_cpts: List[str],
    recommended_cpts: List[str],
    mdm_overall: str,
    modifier_25: str,
) -> str:
    parts = []

    em_status = compare_em(documented_em, recommended_em)

    if em_status == "MATCH":
        parts.append(f"Documented E/M {documented_em} matches recommended E/M {recommended_em}.")
    elif em_status == "MISSING_EM":
        parts.append(f"No documented E/M was found; local audit recommends {recommended_em}.")
    elif em_status == "UNDERCODED":
        parts.append(f"Documented E/M {documented_em} is lower than recommended E/M {recommended_em}.")
    elif em_status == "OVERCODED_REVIEW":
        parts.append(
            f"Documented E/M {documented_em} is higher than recommended E/M {recommended_em}; "
            "review for compliance."
        )
    elif em_status == "DIFFERENT_EM_FAMILY_REVIEW":
        parts.append(
            f"Documented E/M {documented_em} and recommended E/M {recommended_em} are from different "
            "E/M families; review new vs established patient status."
        )
    elif em_status == "DOCUMENTED_ONLY":
        parts.append(f"Documented E/M {documented_em} found; no recommended E/M identified.")
    elif em_status == "REVIEW":
        parts.append(f"Documented E/M {documented_em} differs from recommended E/M {recommended_em}; review manually.")
    else:
        parts.append("No E/M comparison available.")

    missing = [
        code for code in recommended_cpts
        if code not in documented_cpts and code not in EM_CODES
    ]

    if missing:
        parts.append(
            "Recommended procedure/service CPTs not found in documented CPT list: "
            + ", ".join(missing)
            + "."
        )

    if mdm_overall:
        parts.append(f"MDM overall: {mdm_overall}.")

    if modifier_25:
        parts.append(f"Modifier 25 status: {modifier_25}.")

    return " ".join(parts)


def should_display_action(change_type: str) -> bool:
    return change_type != "No coding change"


def build_action_item(encounter: Dict[str, Any]) -> Dict[str, Any]:
    note_id = str(encounter.get("note_id") or "").strip()
    patient_name = str(encounter.get("patient_name") or "Unknown patient").strip()
    encounter_id = str(encounter.get("encounter_id") or note_id).strip()

    local_manifest = load_encounter_manifest(note_id)

    documented_cpts = normalize_codes(local_manifest.get("documented_cpts"))
    recommended_cpts = normalize_codes(local_manifest.get("recommended_cpts"))

    recommended_em = str(local_manifest.get("recommended_em") or "").strip() or None
    documented_em = get_em_code(documented_cpts)

    mdm_overall = str(local_manifest.get("mdm_overall") or "").strip()
    modifier_25 = str(local_manifest.get("modifier_25") or "").strip()

    change_type = classify_change(
        documented_em=documented_em,
        recommended_em=recommended_em,
        documented_cpts=documented_cpts,
        recommended_cpts=recommended_cpts,
        modifier_25=modifier_25,
    )

    reason = build_reason(
        documented_em=documented_em,
        recommended_em=recommended_em,
        documented_cpts=documented_cpts,
        recommended_cpts=recommended_cpts,
        mdm_overall=mdm_overall,
        modifier_25=modifier_25,
    )

    return {
        "patient": patient_name,
        "patient_name": patient_name,
        "encounter_id": encounter_id,
        "note_id": note_id,
        "dob": encounter.get("dob"),
        "dos": encounter.get("dos"),
        "account_number": encounter.get("account_number"),
        "documented_em": documented_em or "",
        "recommended_em": recommended_em or "",
        "billed_cpt": ", ".join(documented_cpts) if documented_cpts else "NOT BILLED",
        "documented_cpts": documented_cpts,
        "recommended_cpt": ", ".join(recommended_cpts) if recommended_cpts else "",
        "recommended_cpts": recommended_cpts,
        "documented_icds": normalize_codes(local_manifest.get("documented_icds")),
        "recommended_icds": normalize_codes(local_manifest.get("recommended_icds")),
        "mdm_overall": mdm_overall,
        "modifier_25": modifier_25,
        "change_type": change_type,
        "reason": reason,
        "supporting_evidence": [
            f"Manifest: {local_manifest.get('_manifest_path', '')}",
            f"MDM Overall: {mdm_overall or 'Not identified'}",
            f"Modifier 25: {modifier_25 or 'Not identified'}",
        ],
        "display": should_display_action(change_type),
        "source_manifest": local_manifest.get("_manifest_path", ""),
    }


def build_excluded_item(encounter: Dict[str, Any]) -> Dict[str, Any]:
    note_id = str(encounter.get("note_id") or "").strip()
    patient_name = str(encounter.get("patient_name") or "Unknown patient").strip()
    encounter_id = str(encounter.get("encounter_id") or note_id).strip()

    reason = (
        encounter.get("exclusion_reason")
        or encounter.get("encounter_quality")
        or "excluded_from_audit"
    )

    return {
        "patient": patient_name,
        "patient_name": patient_name,
        "encounter_id": encounter_id,
        "note_id": note_id,
        "dob": encounter.get("dob"),
        "dos": encounter.get("dos"),
        "account_number": encounter.get("account_number"),
        "excluded_from_audit": True,
        "exclude_from_provider_summary": True,
        "exclusion_reason": reason,
        "encounter_quality": encounter.get("encounter_quality"),
        "display": False,
        "change_type": "Excluded from provider summary",
        "reason": f"Encounter excluded from provider action summary: {reason}.",
    }


def build_summary(batch_manifest: Dict[str, Any], manifest_path: Path) -> Dict[str, Any]:
    run_id = batch_manifest.get("run_id") or manifest_path.parent.name
    encounters = batch_manifest.get("encounters") or []

    action_items = []
    all_items = []
    excluded_items = []

    for encounter in encounters:
        if not isinstance(encounter, dict):
            continue

        if is_excluded_encounter(encounter):
            excluded_item = build_excluded_item(encounter)
            excluded_items.append(excluded_item)
            all_items.append(excluded_item)
            continue

        item = build_action_item(encounter)
        all_items.append(item)

        if item["display"]:
            action_items.append(item)

    reviewed_items = [
        item for item in all_items
        if not item.get("excluded_from_audit")
    ]

    return {
        "summary_type": "provider_action_summary",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "run_id": run_id,
        "batch_id": batch_manifest.get("batch_id"),
        "source_file": batch_manifest.get("source_file"),
        "source_manifest": str(manifest_path),
        "total_encounters_in_batch": len(encounters),
        "total_encounters_reviewed": len(reviewed_items),
        "excluded_encounters": len(excluded_items),
        "actionable_encounters": len(action_items),
        "display_rule": "Only non-excluded encounters with recommended coding review items are shown.",
        "action_items": action_items,
        "all_encounters": all_items,
        "excluded_items": excluded_items,
        "guardrail": (
            "This provider action summary uses structured local audit manifest JSON files only. "
            "It does not use PubMed or raw guideline evidence text to determine CPT, ICD, E/M, or Modifier 25 decisions."
        ),
    }


def write_csv(path: Path, summary: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "patient",
        "encounter_id",
        "note_id",
        "dob",
        "dos",
        "account_number",
        "documented_em",
        "recommended_em",
        "billed_cpt",
        "recommended_cpt",
        "mdm_overall",
        "modifier_25",
        "change_type",
        "reason",
        "source_manifest",
    ]

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for item in summary.get("action_items", []):
            writer.writerow({key: item.get(key, "") for key in fieldnames})


def write_txt(path: Path, summary: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = []
    lines.append("Provider Action Summary")
    lines.append("=" * 100)
    lines.append(f"Created:                   {summary.get('generated_at')}")
    lines.append(f"Run ID:                    {summary.get('run_id')}")
    lines.append(f"Batch ID:                  {summary.get('batch_id')}")
    lines.append(f"Source File:               {summary.get('source_file')}")
    lines.append(f"Total Encounters in Batch: {summary.get('total_encounters_in_batch')}")
    lines.append(f"Encounters Reviewed:       {summary.get('total_encounters_reviewed')}")
    lines.append(f"Excluded Encounters:       {summary.get('excluded_encounters')}")
    lines.append(f"Actionable Rows:           {summary.get('actionable_encounters')}")
    lines.append("")
    lines.append("Display Rule")
    lines.append("-" * 100)
    lines.append(summary.get("display_rule", ""))
    lines.append("")

    action_items = summary.get("action_items", [])

    if not action_items:
        lines.append("No recommended coding changes found.")
    else:
        for idx, item in enumerate(action_items, start=1):
            lines.append(f"Action Item {idx}: {item.get('patient')}")
            lines.append("-" * 100)
            lines.append(f"Encounter ID:      {item.get('encounter_id')}")
            lines.append(f"Note ID:           {item.get('note_id')}")
            lines.append(f"DOB:               {item.get('dob') or ''}")
            lines.append(f"DOS:               {item.get('dos') or ''}")
            lines.append(f"Account:           {item.get('account_number') or ''}")
            lines.append(f"Documented E/M:    {item.get('documented_em') or 'None'}")
            lines.append(f"Recommended E/M:   {item.get('recommended_em') or 'None'}")
            lines.append(f"Documented CPTs:   {item.get('billed_cpt') or 'None'}")
            lines.append(f"Recommended CPTs:  {item.get('recommended_cpt') or 'None'}")
            lines.append(f"MDM Overall:       {item.get('mdm_overall') or 'Not identified'}")
            lines.append(f"Modifier 25:       {item.get('modifier_25') or 'Not identified'}")
            lines.append(f"Change Type:       {item.get('change_type')}")
            lines.append(f"Reason:            {item.get('reason')}")
            lines.append("Supporting Evidence:")
            for evidence in item.get("supporting_evidence", []):
                lines.append(f"  - {evidence}")
            lines.append("")

    excluded_items = summary.get("excluded_items", [])
    if excluded_items:
        lines.append("")
        lines.append("Excluded Encounters")
        lines.append("-" * 100)
        for item in excluded_items:
            lines.append(
                f"{item.get('encounter_id')} | "
                f"{item.get('patient')} | "
                f"Reason: {item.get('exclusion_reason')}"
            )

    path.write_text("\n".join(lines), encoding="utf-8")


def print_summary(summary: Dict[str, Any], output_dir: Path) -> None:
    print()
    print("Provider Action Summary Builder")
    print("=" * 100)
    print(f"Run ID:                {summary.get('run_id')}")
    print(f"Total batch encounters:{summary.get('total_encounters_in_batch')}")
    print(f"Reviewed encounters:   {summary.get('total_encounters_reviewed')}")
    print(f"Excluded encounters:   {summary.get('excluded_encounters')}")
    print(f"Actionable rows:       {summary.get('actionable_encounters')}")
    print()
    print("Saved:")
    print(f"  {output_dir / 'provider_action_summary.json'}")
    print(f"  {output_dir / 'provider_action_summary.csv'}")
    print(f"  {output_dir / 'provider_action_summary.txt'}")


def main() -> None:
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    manifest_path = resolve_batch_manifest(arg)
    batch_manifest = read_json(manifest_path)

    if not batch_manifest:
        raise RuntimeError(f"Could not read batch manifest: {manifest_path}")

    summary = build_summary(batch_manifest, manifest_path)

    run_id = summary.get("run_id") or manifest_path.parent.name
    output_dir = PROVIDER_SUMMARY_ROOT / str(run_id)

    write_json(output_dir / "provider_action_summary.json", summary)
    write_csv(output_dir / "provider_action_summary.csv", summary)
    write_txt(output_dir / "provider_action_summary.txt", summary)

    print_summary(summary, output_dir)


if __name__ == "__main__":
    main()