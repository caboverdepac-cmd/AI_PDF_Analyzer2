#!/usr/bin/env python3
"""
109_provider_accuracy_validation_analyzer.py

Builds provider accuracy validation analytics from the latest batch audit manifest.

Purpose:
  Compare provider-documented coding against engine-recommended coding.

Important:
  This script is E/M-family aware.

  New patient E/M:
    99202, 99203, 99204, 99205

  Established patient E/M:
    99212, 99213, 99214, 99215

  A comparison such as 99204 vs 99213 must NOT be treated as overcoded
  or undercoded. It must be flagged as DIFFERENT_EM_FAMILY for manual
  review of new-vs-established patient status.

Inputs:
  output\\batch_audit_runs\\<run_id>\\batch_audit_manifest.json
  output\\manifests\\<note_id>_manifest.json

Outputs:
  analytics\\provider_accuracy_validation.json
  analytics\\provider_accuracy_validation.txt
  analytics\\provider_accuracy_validation.csv
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent

BATCH_RUNS_DIR = PROJECT_ROOT / "output" / "batch_audit_runs"
MANIFESTS_DIR = PROJECT_ROOT / "output" / "manifests"

OUTPUT_DIR = PROJECT_ROOT / "analytics"
OUTPUT_DIR.mkdir(exist_ok=True)

OUTPUT_JSON = OUTPUT_DIR / "provider_accuracy_validation.json"
OUTPUT_TXT = OUTPUT_DIR / "provider_accuracy_validation.txt"
OUTPUT_CSV = OUTPUT_DIR / "provider_accuracy_validation.csv"


NEW_PATIENT_EM_CODES = ["99202", "99203", "99204", "99205"]
ESTABLISHED_PATIENT_EM_CODES = ["99212", "99213", "99214", "99215"]

EM_CODES = NEW_PATIENT_EM_CODES + ESTABLISHED_PATIENT_EM_CODES
EM_CODE_SET = set(EM_CODES)


def now_stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


def safe_read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return None

    return None


def find_latest_batch_manifest() -> Path:
    manifests = sorted(
        BATCH_RUNS_DIR.glob("*/batch_audit_manifest.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not manifests:
        raise FileNotFoundError(
            f"No batch_audit_manifest.json files found in {BATCH_RUNS_DIR}"
        )

    return manifests[0]


def find_batch_manifest_from_arg(arg: Optional[str]) -> Path:
    if not arg:
        return find_latest_batch_manifest()

    p = Path(arg)

    if p.exists() and p.is_file():
        return p

    candidate = BATCH_RUNS_DIR / arg / "batch_audit_manifest.json"
    if candidate.exists():
        return candidate

    candidate = PROJECT_ROOT / arg
    if candidate.exists() and candidate.is_file():
        return candidate

    raise FileNotFoundError(f"Could not locate batch manifest from argument: {arg}")


def extract_encounters(batch_manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    value = batch_manifest.get("encounters")

    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]

    for key in [
        "encounter_results",
        "results",
        "processed_encounters",
        "audit_results",
        "items",
    ]:
        value = batch_manifest.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]

    return []


def is_excluded(record: Dict[str, Any]) -> bool:
    if record.get("excluded_from_audit") is True:
        return True

    if record.get("exclude_from_provider_summary") is True:
        return True

    quality = str(record.get("encounter_quality") or "").lower().strip()
    if quality in {"demographic_only", "empty", "non_billable", "excluded"}:
        return True

    return False


def normalize_code(value: Any) -> str:
    if value is None:
        return ""

    text = str(value).strip()
    match = re.search(r"\b(9920[2-5]|9921[2-5])\b", text)

    if match:
        return match.group(1)

    return text


def extract_codes_from_any(value: Any) -> List[str]:
    text = json.dumps(value, default=str) if not isinstance(value, str) else value

    return sorted(
        set(
            re.findall(
                r"\b(?:99[0-9]{3}|31[0-9]{3}|30[0-9]{3}|69[0-9]{3}|42[0-9]{3}|92[0-9]{3}|96[0-9]{3})\b",
                text,
            )
        )
    )


def extract_em_codes_from_any(value: Any) -> List[str]:
    codes = extract_codes_from_any(value)
    return [code for code in codes if code in EM_CODE_SET]


def get_note_id(record: Dict[str, Any]) -> str:
    return str(
        record.get("note_id")
        or record.get("encounter_id")
        or record.get("id")
        or ""
    ).strip()


def load_audit_manifest_for_note(note_id: str) -> Dict[str, Any]:
    if not note_id:
        return {}

    path = MANIFESTS_DIR / f"{note_id}_manifest.json"
    payload = safe_read_json(path)

    if isinstance(payload, dict):
        return payload

    return {}


def first_present(payloads: List[Dict[str, Any]], keys: List[str]) -> Any:
    for payload in payloads:
        for key in keys:
            if key in payload and payload.get(key) not in [None, "", []]:
                return payload.get(key)

    return None


def choose_best_documented_em(codes: List[str]) -> str:
    """
    Choose a documented E/M from a list while preserving the true family.

    If multiple E/M codes are found in a noisy artifact, prefer the highest
    documented office-visit E/M in its family only when no direct structured
    value exists. This fallback should rarely be used because structured
    documented_em fields and documented_cpts are checked first.
    """
    clean = [code for code in codes if code in EM_CODE_SET]

    if not clean:
        return ""

    new_codes = [code for code in clean if code in NEW_PATIENT_EM_CODES]
    established_codes = [code for code in clean if code in ESTABLISHED_PATIENT_EM_CODES]

    if new_codes and not established_codes:
        return sorted(new_codes)[-1]

    if established_codes and not new_codes:
        return sorted(established_codes)[-1]

    if new_codes and established_codes:
        return sorted(new_codes)[-1]

    return clean[0]


def choose_best_recommended_em(codes: List[str]) -> str:
    clean = [code for code in codes if code in EM_CODE_SET]

    if not clean:
        return ""

    new_codes = [code for code in clean if code in NEW_PATIENT_EM_CODES]
    established_codes = [code for code in clean if code in ESTABLISHED_PATIENT_EM_CODES]

    if established_codes:
        return sorted(established_codes)[-1]

    if new_codes:
        return sorted(new_codes)[-1]

    return clean[0]


def get_documented_em(record: Dict[str, Any], audit_manifest: Dict[str, Any]) -> str:
    value = first_present(
        [record, audit_manifest],
        [
            "documented_em",
            "documented_e_m",
            "documented_em_cpt",
            "documented_e_m_cpt",
            "provider_em",
            "provider_e_m",
            "provider_billed_em",
            "billed_em",
            "billed_e_m",
        ],
    )

    code = normalize_code(value)
    if code in EM_CODE_SET:
        return code

    documented_cpts = first_present(
        [record, audit_manifest],
        [
            "documented_cpts",
            "documented_cpt_codes",
            "documented_codes",
            "billed_cpt",
            "billed_cpts",
            "billed_codes",
            "cpt_codes",
        ],
    )

    codes = extract_em_codes_from_any(documented_cpts)
    selected = choose_best_documented_em(codes)

    if selected:
        return selected

    text = json.dumps([record, audit_manifest], default=str)
    match = re.search(
        r"Documented\s+(?:E/M|EM|CPT).*?\b(9920[2-5]|9921[2-5])\b",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )

    if match:
        return match.group(1)

    return ""


def get_recommended_em(record: Dict[str, Any], audit_manifest: Dict[str, Any]) -> str:
    value = first_present(
        [record, audit_manifest],
        [
            "recommended_em",
            "recommended_e_m",
            "recommended_em_cpt",
            "recommended_e_m_cpt",
            "engine_em",
            "engine_recommended_em",
            "recommended_cpt",
            "em_code",
            "em_cpt",
        ],
    )

    code = normalize_code(value)
    if code in EM_CODE_SET:
        return code

    recommended_cpts = first_present(
        [record, audit_manifest],
        [
            "recommended_cpts",
            "recommended_cpt_codes",
            "recommended_codes",
        ],
    )

    codes = extract_em_codes_from_any(recommended_cpts)
    selected = choose_best_recommended_em(codes)

    if selected:
        return selected

    text = json.dumps([record, audit_manifest], default=str)
    match = re.search(
        r"Recommended\s+(?:E/M|EM|CPT).*?\b(9920[2-5]|9921[2-5])\b",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )

    if match:
        return match.group(1)

    return ""


def get_modifier_25_status(record: Dict[str, Any], audit_manifest: Dict[str, Any]) -> str:
    value = first_present(
        [record, audit_manifest],
        [
            "modifier_25",
            "modifier_25_status",
            "modifier25",
            "modifier25_status",
        ],
    )

    text = str(value or "") + "\n" + json.dumps([record, audit_manifest], default=str)
    lower = text.lower()

    if "not supported" in lower or "unsupported" in lower:
        return "UNSUPPORTED"

    if "review" in lower:
        return "REVIEW"

    if "supported" in lower:
        return "SUPPORTED"

    return "UNKNOWN"


def em_family(code: str) -> str:
    if code in NEW_PATIENT_EM_CODES:
        return "NEW_PATIENT"

    if code in ESTABLISHED_PATIENT_EM_CODES:
        return "ESTABLISHED_PATIENT"

    return "UNKNOWN"


def em_level_number(code: str) -> Optional[int]:
    if code not in EM_CODE_SET:
        return None

    return int(code[-1])


def classify_em_match(documented: str, recommended: str) -> str:
    if not documented or not recommended:
        return "UNKNOWN"

    if documented == recommended:
        return "MATCH"

    documented_family = em_family(documented)
    recommended_family = em_family(recommended)

    if documented_family == "UNKNOWN" or recommended_family == "UNKNOWN":
        return "MISMATCH"

    if documented_family != recommended_family:
        return "DIFFERENT_EM_FAMILY"

    documented_level = em_level_number(documented)
    recommended_level = em_level_number(recommended)

    if documented_level is None or recommended_level is None:
        return "MISMATCH"

    if documented_level < recommended_level:
        return "UNDER_CODED"

    if documented_level > recommended_level:
        return "OVER_CODED"

    return "MISMATCH"


def classify_severity(
    match_status: str,
    documented: str,
    recommended: str,
    modifier_25_status: str,
) -> str:
    if match_status == "MATCH" and modifier_25_status in {"SUPPORTED", "UNKNOWN"}:
        return "Low"

    if match_status == "DIFFERENT_EM_FAMILY":
        return "Moderate"

    if match_status in {"UNDER_CODED", "OVER_CODED"}:
        documented_level = em_level_number(documented)
        recommended_level = em_level_number(recommended)

        if documented_level is not None and recommended_level is not None:
            delta = abs(documented_level - recommended_level)
            if delta >= 2:
                return "High"
            return "Moderate"

    if modifier_25_status == "UNSUPPORTED":
        return "Moderate"

    if modifier_25_status == "REVIEW":
        return "Low-Moderate"

    if match_status == "UNKNOWN":
        return "Unknown"

    return "Low-Moderate"


def build_recommendation(
    match_status: str,
    documented: str,
    recommended: str,
    modifier_25_status: str,
) -> str:
    if match_status == "MATCH" and modifier_25_status in {"SUPPORTED", "UNKNOWN"}:
        return "No coding validation concern identified."

    if match_status == "DIFFERENT_EM_FAMILY":
        return (
            f"Provider-documented E/M {documented} and engine-recommended E/M {recommended} "
            "are from different E/M families; review new vs established patient status."
        )

    if match_status == "UNDER_CODED":
        return (
            f"Provider-documented E/M {documented} is lower than engine-recommended "
            f"E/M {recommended}; review for possible undercoding."
        )

    if match_status == "OVER_CODED":
        return (
            f"Provider-documented E/M {documented} is higher than engine-recommended "
            f"E/M {recommended}; review documentation support."
        )

    if match_status == "MISMATCH":
        return (
            f"Provider-documented E/M {documented} differs from engine-recommended "
            f"E/M {recommended}; manual validation recommended."
        )

    if modifier_25_status == "UNSUPPORTED":
        return "Modifier 25 appears unsupported or weakly supported; review same-day E/M and procedure separation."

    if modifier_25_status == "REVIEW":
        return "Modifier 25 requires manual review."

    return "Insufficient coding data for validation."


def analyze_record(record: Dict[str, Any]) -> Dict[str, Any]:
    note_id = get_note_id(record)
    audit_manifest = load_audit_manifest_for_note(note_id)

    documented_em = get_documented_em(record, audit_manifest)
    recommended_em = get_recommended_em(record, audit_manifest)
    modifier_25_status = get_modifier_25_status(record, audit_manifest)

    match_status = classify_em_match(documented_em, recommended_em)
    severity = classify_severity(
        match_status,
        documented_em,
        recommended_em,
        modifier_25_status,
    )

    return {
        "encounter_id": str(record.get("encounter_id") or ""),
        "note_id": note_id,
        "patient_name": str(record.get("patient_name") or ""),
        "dob": str(record.get("dob") or ""),
        "dos": str(record.get("dos") or ""),
        "documented_em": documented_em,
        "recommended_em": recommended_em,
        "em_match_status": match_status,
        "modifier_25_status": modifier_25_status,
        "validation_severity": severity,
        "recommendation": build_recommendation(
            match_status,
            documented_em,
            recommended_em,
            modifier_25_status,
        ),
    }


def build_summary(
    records: List[Dict[str, Any]],
    excluded_count: int,
    source_manifest: Path,
) -> Dict[str, Any]:
    match_counter = Counter(item["em_match_status"] for item in records)
    modifier_counter = Counter(item["modifier_25_status"] for item in records)
    severity_counter = Counter(item["validation_severity"] for item in records)

    reviewed = len(records)
    known_matches = reviewed - match_counter.get("UNKNOWN", 0)
    exact_matches = match_counter.get("MATCH", 0)

    accuracy_percent = round((exact_matches / known_matches) * 100, 1) if known_matches else None

    return {
        "generated_at": now_stamp(),
        "source_manifest": str(source_manifest),
        "records_reviewed": reviewed,
        "excluded_records": excluded_count,
        "known_em_comparisons": known_matches,
        "exact_em_matches": exact_matches,
        "em_accuracy_percent": accuracy_percent,
        "em_match_counts": dict(match_counter),
        "modifier_25_counts": dict(modifier_counter),
        "validation_severity_counts": dict(severity_counter),
        "em_family_guardrail": {
            "new_patient_codes": NEW_PATIENT_EM_CODES,
            "established_patient_codes": ESTABLISHED_PATIENT_EM_CODES,
            "different_family_status": "DIFFERENT_EM_FAMILY",
        },
    }


def write_json(summary: Dict[str, Any], records: List[Dict[str, Any]]) -> None:
    payload = {
        "generated_at": summary["generated_at"],
        "summary": summary,
        "records": records,
    }

    OUTPUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_csv(records: List[Dict[str, Any]]) -> None:
    fieldnames = [
        "encounter_id",
        "note_id",
        "patient_name",
        "dob",
        "dos",
        "documented_em",
        "recommended_em",
        "em_match_status",
        "modifier_25_status",
        "validation_severity",
        "recommendation",
    ]

    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


def write_txt(summary: Dict[str, Any], records: List[Dict[str, Any]]) -> None:
    lines = []

    lines.append("Provider Accuracy Validation")
    lines.append("=" * 70)
    lines.append("")
    lines.append(f"Generated: {summary['generated_at']}")
    lines.append(f"Source Manifest: {summary['source_manifest']}")
    lines.append(f"Records Reviewed: {summary['records_reviewed']}")
    lines.append(f"Excluded Records: {summary['excluded_records']}")
    lines.append(f"Known E/M Comparisons: {summary['known_em_comparisons']}")
    lines.append(f"Exact E/M Matches: {summary['exact_em_matches']}")
    lines.append(f"E/M Accuracy Percent: {summary['em_accuracy_percent']}")
    lines.append("")
    lines.append("E/M Family Guardrail")
    lines.append("-" * 70)
    lines.append("New Patient Codes:         " + ", ".join(NEW_PATIENT_EM_CODES))
    lines.append("Established Patient Codes: " + ", ".join(ESTABLISHED_PATIENT_EM_CODES))
    lines.append("Different Family Status:   DIFFERENT_EM_FAMILY")
    lines.append("")

    lines.append("E/M Match Counts")
    lines.append("-" * 70)
    for key, value in summary["em_match_counts"].items():
        lines.append(f"{key:<25} {value}")
    lines.append("")

    lines.append("Modifier 25 Counts")
    lines.append("-" * 70)
    for key, value in summary["modifier_25_counts"].items():
        lines.append(f"{key:<25} {value}")
    lines.append("")

    lines.append("Validation Severity Counts")
    lines.append("-" * 70)
    for key, value in summary["validation_severity_counts"].items():
        lines.append(f"{key:<25} {value}")
    lines.append("")

    lines.append("Validation Findings")
    lines.append("-" * 70)

    for item in records:
        if item["em_match_status"] == "MATCH" and item["modifier_25_status"] in {"SUPPORTED", "UNKNOWN"}:
            continue

        lines.append(f"Encounter:       {item['encounter_id']}")
        lines.append(f"Note ID:         {item['note_id']}")
        lines.append(f"Patient:         {item['patient_name']}")
        lines.append(f"DOS:             {item['dos']}")
        lines.append(f"Documented E/M:  {item['documented_em']}")
        lines.append(f"Recommended E/M: {item['recommended_em']}")
        lines.append(f"E/M Status:      {item['em_match_status']}")
        lines.append(f"Modifier 25:     {item['modifier_25_status']}")
        lines.append(f"Severity:        {item['validation_severity']}")
        lines.append(f"Recommendation:  {item['recommendation']}")
        lines.append("")

    OUTPUT_TXT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    batch_manifest_path = find_batch_manifest_from_arg(arg)

    batch_manifest = safe_read_json(batch_manifest_path)
    if not batch_manifest:
        raise ValueError(f"Could not read batch manifest: {batch_manifest_path}")

    encounters = extract_encounters(batch_manifest)

    included = [record for record in encounters if not is_excluded(record)]
    excluded = [record for record in encounters if is_excluded(record)]

    records = [analyze_record(record) for record in included]
    summary = build_summary(records, len(excluded), batch_manifest_path)

    write_json(summary, records)
    write_csv(records)
    write_txt(summary, records)

    print("")
    print("Provider Accuracy Validation complete.")
    print(f"Source manifest: {batch_manifest_path}")
    print(f"Records reviewed: {summary['records_reviewed']}")
    print(f"Excluded records: {summary['excluded_records']}")
    print(f"Known E/M comparisons: {summary['known_em_comparisons']}")
    print(f"Exact E/M matches: {summary['exact_em_matches']}")
    print(f"E/M accuracy percent: {summary['em_accuracy_percent']}")
    print("")
    print("E/M family guardrail active:")
    print(f"New patient:         {', '.join(NEW_PATIENT_EM_CODES)}")
    print(f"Established patient: {', '.join(ESTABLISHED_PATIENT_EM_CODES)}")
    print("Different family:    DIFFERENT_EM_FAMILY")
    print("")
    print(f"JSON output: {OUTPUT_JSON}")
    print(f"TXT output:  {OUTPUT_TXT}")
    print(f"CSV output:  {OUTPUT_CSV}")
    print("")


if __name__ == "__main__":
    main()