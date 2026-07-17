#!/usr/bin/env python3
"""
106_openai_provider_summary_refiner.py

Uses the OpenAI API to turn local batch audit outputs into a clean provider-facing
action summary.

Input:
  output\\batch_audit_runs\\<run_id>\\batch_audit_manifest.json

Output:
  output\\provider_action_summaries_ai\\<run_id>\\provider_action_summary_ai.json
  output\\provider_action_summaries_ai\\<run_id>\\provider_action_summary_ai.txt
  output\\provider_action_summaries_ai\\<run_id>\\provider_action_summary_ai.csv

Requires:
  pip install openai

Environment:
  setx OPENAI_API_KEY "your_api_key_here"

Guardrail:
  PubMed evidence may support clinical evidence and documentation coaching.
  PubMed evidence must NOT determine CPT, ICD, E/M level, Modifier 25, or billing decisions.
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from openai import OpenAI


PROJECT_ROOT = Path(__file__).resolve().parents[1]

BATCH_RUNS_DIR = PROJECT_ROOT / "output" / "batch_audit_runs"
OUTPUT_DIR = PROJECT_ROOT / "output" / "provider_action_summaries_ai"

MODEL = os.environ.get("OPENAI_PROVIDER_SUMMARY_MODEL", "gpt-4.1-mini")


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def safe_read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return None
    return None


def safe_read_text(path: Path) -> str:
    try:
        if path.exists():
            return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    return ""


def resolve_manifest(arg: Optional[str]) -> Path:
    if arg:
        p = Path(arg)

        if p.exists() and p.is_file():
            return p

        p2 = PROJECT_ROOT / arg
        if p2.exists() and p2.is_file():
            return p2

        p3 = BATCH_RUNS_DIR / arg / "batch_audit_manifest.json"
        if p3.exists():
            return p3

        raise FileNotFoundError(f"Could not resolve manifest or run_id: {arg}")

    manifests = sorted(
        BATCH_RUNS_DIR.glob("*/batch_audit_manifest.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not manifests:
        raise FileNotFoundError("No batch manifest found.")

    return manifests[0]


def extract_encounter_records(manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    for key in ["encounters", "encounter_results", "results", "processed_encounters", "audit_results", "items"]:
        value = manifest.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]

    for value in manifest.values():
        if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            return value

    return []


def note_id_from_record(record: Dict[str, Any]) -> str:
    return str(
        record.get("note_id")
        or record.get("encounter_note_id")
        or record.get("encounter_id")
        or record.get("id")
        or record.get("base_name")
        or Path(str(record.get("file") or "")).stem
        or ""
    ).strip()


def patient_from_record(record: Dict[str, Any]) -> str:
    return str(
        record.get("patient_name")
        or record.get("patient")
        or record.get("name")
        or record.get("patient_identity")
        or ""
    ).strip()


def normalize_path(value: Any) -> Optional[Path]:
    if not value:
        return None

    text = str(value).strip().strip('"')
    if not text:
        return None

    p = Path(text)

    if p.is_absolute():
        return p

    return PROJECT_ROOT / p


def collect_paths(obj: Any) -> List[Path]:
    paths: List[Path] = []

    if isinstance(obj, dict):
        for value in obj.values():
            paths.extend(collect_paths(value))
    elif isinstance(obj, list):
        for item in obj:
            paths.extend(collect_paths(item))
    elif isinstance(obj, str):
        lower = obj.lower()
        if any(token in lower for token in [".txt", ".json", "output\\", "output/", "input\\", "input/"]):
            p = normalize_path(obj)
            if p:
                paths.append(p)

    unique = []
    seen = set()

    for p in paths:
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            unique.append(p)

    return unique


def discover_encounter_files(record: Dict[str, Any]) -> List[Path]:
    note_id = note_id_from_record(record)
    candidates = collect_paths(record)

    preferred_folders = [
        PROJECT_ROOT / "output" / "audit_reports",
        PROJECT_ROOT / "output" / "encounter_justifications",
        PROJECT_ROOT / "output" / "modifier_25",
        PROJECT_ROOT / "output" / "documentation_improvements",
        PROJECT_ROOT / "output" / "executive_summaries",
        PROJECT_ROOT / "output" / "audit_binders",
        PROJECT_ROOT / "input" / "notes",
        PROJECT_ROOT / "input" / "provider_ui_notes",
    ]

    if note_id:
        for folder in preferred_folders:
            if folder.exists():
                candidates.extend(folder.glob(f"{note_id}*.txt"))
                candidates.extend(folder.glob(f"{note_id}*.json"))

    unique = []
    seen = set()

    def priority(path: Path) -> int:
        lower = str(path).lower()
        if "audit_reports" in lower:
            return 1
        if "encounter_justifications" in lower:
            return 2
        if "modifier_25" in lower:
            return 3
        if "documentation_improvements" in lower:
            return 4
        if "executive_summaries" in lower:
            return 5
        if "audit_binders" in lower:
            return 6
        if "input" in lower:
            return 7
        if "defense_packets" in lower:
            return 99
        return 50

    for path in sorted(candidates, key=priority):
        key = str(path).lower()
        if key not in seen and path.exists() and path.suffix.lower() in [".txt", ".json"]:
            seen.add(key)
            unique.append(path)

    return unique


def remove_boilerplate(text: str) -> str:
    bad_phrases = [
        "this packet combines",
        "consolidated defense document",
        "audit manifest",
        "pubmed evidence packet",
        "evidence quality report",
        "project root",
        "generated at",
    ]

    kept = []

    for line in text.splitlines():
        clean = re.sub(r"\s+", " ", line).strip()
        lower = clean.lower()

        if not clean:
            continue

        if any(bad in lower for bad in bad_phrases):
            continue

        kept.append(clean)

    return "\n".join(kept)


def build_encounter_context(record: Dict[str, Any]) -> Dict[str, Any]:
    note_id = note_id_from_record(record)
    patient = patient_from_record(record)

    chunks = [
        "BATCH MANIFEST RECORD:",
        json.dumps(record, indent=2, default=str),
    ]

    source_files = []

    for path in discover_encounter_files(record):
        text = safe_read_text(path)
        if not text:
            continue

        text = remove_boilerplate(text)

        if len(text) > 12000:
            text = text[:12000]

        source_files.append(str(path))
        chunks.append(f"\nSOURCE FILE: {path}\n{text}")

    combined = "\n\n".join(chunks)

    if len(combined) > 24000:
        combined = combined[:24000]

    return {
        "note_id": note_id,
        "patient": patient,
        "source_files": source_files,
        "context": combined,
    }


def openai_extract_action_items(client: OpenAI, encounter: Dict[str, Any]) -> List[Dict[str, Any]]:
    system_prompt = """
You are helping produce a provider-facing coding audit action summary.

Return ONLY valid JSON.

Your task:
Extract only actionable coding recommendations for this encounter.

Include rows only when there is a recommended change, such as:
- billed E/M should increase
- billed E/M should decrease
- missing billable CPT/procedure
- unsupported CPT should be removed
- modifier change needed
- documentation change needed to support a specific coding change

Do NOT include:
- generic packet descriptions
- boilerplate
- general summaries
- PubMed statements as coding authority
- non-actionable statements
- encounters where everything is appropriate and no change is recommended

Each action item must have:
{
  "patient": "",
  "encounter_id": "",
  "billed_cpt": "",
  "recommended_cpt": "",
  "change_type": "",
  "reason": "",
  "supporting_evidence": []
}

Rules:
- "billed_cpt" should be the provider's original billed CPT when available.
- If a code was missing, billed_cpt must be "Not billed".
- If no E/M was billed, billed_cpt must be "No E/M billed".
- "recommended_cpt" should contain only the recommended CPT/modifier change.
- "reason" must be short and patient-specific.
- "supporting_evidence" must contain concise facts from the encounter/audit output.
- Do not invent CPT codes.
- Do not use PubMed literature to determine CPT, ICD, E/M level, Modifier 25, or billing decisions.
- If no actionable coding change exists, return {"action_items":[]}.
"""

    user_prompt = {
        "patient": encounter["patient"],
        "encounter_id": encounter["note_id"],
        "source_files": encounter["source_files"],
        "context": encounter["context"],
    }

    response = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": system_prompt.strip()},
            {"role": "user", "content": json.dumps(user_prompt, indent=2)},
        ],
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content or "{}"

    try:
        data = json.loads(content)
    except Exception:
        return []

    items = data.get("action_items", [])

    if not isinstance(items, list):
        return []

    cleaned = []

    for item in items:
        if not isinstance(item, dict):
            continue

        reason = str(item.get("reason", "")).strip()

        if not reason:
            continue

        if "this packet combines" in reason.lower():
            continue

        cleaned.append({
            "patient": str(item.get("patient") or encounter["patient"] or "Unknown patient"),
            "encounter_id": str(item.get("encounter_id") or encounter["note_id"] or "unknown_encounter"),
            "billed_cpt": str(item.get("billed_cpt") or "Not found"),
            "recommended_cpt": str(item.get("recommended_cpt") or "See recommendation"),
            "change_type": str(item.get("change_type") or "Coding change"),
            "reason": reason,
            "supporting_evidence": item.get("supporting_evidence") if isinstance(item.get("supporting_evidence"), list) else [],
        })

    return cleaned


def build_summary(manifest_path: Path) -> Dict[str, Any]:
    manifest = safe_read_json(manifest_path)

    if manifest is None:
        raise ValueError(f"Could not read manifest: {manifest_path}")

    api_key = os.environ.get("OPENAI_API_KEY")

    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set. Run: setx OPENAI_API_KEY \"your_api_key_here\"")

    client = OpenAI(api_key=api_key)

    run_id = manifest_path.parent.name
    records = extract_encounter_records(manifest)

    action_items = []

    for index, record in enumerate(records, start=1):
        patient = patient_from_record(record) or f"Encounter {index}"
        note_id = note_id_from_record(record)

        print(f"Refining {index}/{len(records)}: {patient} | {note_id}")

        encounter = build_encounter_context(record)
        items = openai_extract_action_items(client, encounter)
        action_items.extend(items)

    return {
        "summary_type": "openai_provider_action_summary",
        "created_at": now_stamp(),
        "model": MODEL,
        "run_id": run_id,
        "source_manifest": str(manifest_path),
        "total_encounters_reviewed": len(records),
        "actionable_rows": len(action_items),
        "display_rule": "Only patient-level recommended coding changes are shown. Encounters without recommended changes are omitted.",
        "guardrail": {
            "pubmed_allowed_for": [
                "clinical evidence support",
                "medical necessity support",
                "documentation coaching",
            ],
            "pubmed_must_not_determine": [
                "CPT coding",
                "ICD coding",
                "E/M level selection",
                "Modifier 25 decisions",
                "billing decisions",
            ],
        },
        "action_items": action_items,
    }


def write_json(summary: Dict[str, Any], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "provider_action_summary_ai.json"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return path


def write_csv(summary: Dict[str, Any], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "provider_action_summary_ai.csv"

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "patient",
                "encounter_id",
                "billed_cpt",
                "recommended_cpt",
                "change_type",
                "reason",
                "supporting_evidence",
            ],
        )

        writer.writeheader()

        for row in summary.get("action_items", []):
            row_copy = dict(row)
            row_copy["supporting_evidence"] = " | ".join(row.get("supporting_evidence", []))
            writer.writerow(row_copy)

    return path


def write_txt(summary: Dict[str, Any], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "provider_action_summary_ai.txt"

    lines = []

    lines.append("AI-Refined Provider Action Summary")
    lines.append("=" * 100)
    lines.append(f"Created:                   {summary['created_at']}")
    lines.append(f"Model:                     {summary['model']}")
    lines.append(f"Run ID:                    {summary['run_id']}")
    lines.append(f"Total Encounters Reviewed: {summary['total_encounters_reviewed']}")
    lines.append(f"Actionable Rows:           {summary['actionable_rows']}")
    lines.append("")
    lines.append(summary["display_rule"])
    lines.append("")

    if not summary["action_items"]:
        lines.append("No recommended coding changes found.")
    else:
        for index, item in enumerate(summary["action_items"], start=1):
            lines.append(f"Action Item {index}: {item['patient']}")
            lines.append("-" * 100)
            lines.append(f"Encounter ID:      {item['encounter_id']}")
            lines.append(f"Billed CPT:        {item['billed_cpt']}")
            lines.append(f"Recommended CPT:   {item['recommended_cpt']}")
            lines.append(f"Change Type:       {item['change_type']}")
            lines.append(f"Reason:            {item['reason']}")
            lines.append("Supporting Evidence:")

            for evidence in item.get("supporting_evidence", []):
                lines.append(f"  - {evidence}")

            lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main() -> None:
    print()
    print("OpenAI Provider Summary Refiner")
    print("=" * 100)

    arg = sys.argv[1] if len(sys.argv) > 1 else None
    manifest_path = resolve_manifest(arg)

    summary = build_summary(manifest_path)

    run_id = summary["run_id"]
    output_dir = OUTPUT_DIR / run_id

    json_path = write_json(summary, output_dir)
    txt_path = write_txt(summary, output_dir)
    csv_path = write_csv(summary, output_dir)

    print()
    print("AI Provider Summary Complete")
    print("-" * 100)
    print(f"Run ID:                    {run_id}")
    print(f"Total Encounters Reviewed: {summary['total_encounters_reviewed']}")
    print(f"Actionable Rows:           {summary['actionable_rows']}")
    print(f"Output JSON:               {json_path}")
    print(f"Output TXT:                {txt_path}")
    print(f"Output CSV:                {csv_path}")
    print()


if __name__ == "__main__":
    main()