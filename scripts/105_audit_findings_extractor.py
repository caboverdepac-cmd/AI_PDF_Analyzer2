#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
105_audit_findings_extractor.py

Purpose:
    Convert modern audit outputs into structured audit findings for the
    revenue opportunity engine.

Primary source of truth:
    output/provider_action_summaries/<run_id>/provider_action_summary.json

Fallback source:
    output/manifests/*_manifest.json

Outputs:
    output/audit_findings/
        <encounter_id>_audit_findings.json
        audit_findings_summary.json

Design:
    - Trust structured provider summary / manifest data first.
    - Do not infer missing E/M from noisy combined text when documented CPTs
      already contain an E/M code.
    - Preserve patient name.
    - Preserve documented CPTs and recommended CPTs separately.
    - Keep E/M comparison explicit.
    - PubMed/literature is not used for coding or billing decisions.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = PROJECT_ROOT / "output"
PROVIDER_SUMMARY_DIR = OUTPUT_DIR / "provider_action_summaries"
MANIFEST_DIR = OUTPUT_DIR / "manifests"
AUDIT_FINDINGS_DIR = OUTPUT_DIR / "audit_findings"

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


def normalize_code_list(value: Any) -> List[str]:
    if not value:
        return []

    if isinstance(value, list):
        return sorted({str(item).strip() for item in value if str(item).strip()})

    if isinstance(value, str):
        return sorted(set(re.findall(r"\b\d{5}\b", value)))

    return []


def get_documented_em(documented_cpts: List[str]) -> Optional[str]:
    em_codes = [code for code in documented_cpts if code in EM_CODES]
    if not em_codes:
        return None
    return sorted(em_codes)[-1]


def get_recommended_em(row: Dict[str, Any], recommended_cpts: List[str]) -> Optional[str]:
    value = str(row.get("recommended_em") or "").strip()
    if value in EM_CODES:
        return value

    em_codes = [code for code in recommended_cpts if code in EM_CODES]
    if not em_codes:
        return None
    return sorted(em_codes)[-1]


def compare_em(documented_em: Optional[str], recommended_em: Optional[str]) -> str:
    if not documented_em and recommended_em:
        return "MISSING_EM"

    if documented_em and not recommended_em:
        return "DOCUMENTED_ONLY"

    if not documented_em and not recommended_em:
        return "NO_EM_FOUND"

    try:
        documented_num = int(documented_em or "0")
        recommended_num = int(recommended_em or "0")
    except Exception:
        return "UNKNOWN"

    if documented_num < recommended_num:
        return "UNDERCODED_EM"

    if documented_num > recommended_num:
        return "OVERCODED_EM_REVIEW"

    return "MATCH"


def is_modifier_25_review(status: str, documented_cpts: List[str]) -> bool:
    status_upper = str(status or "").upper()
    procedure_present = any(code not in EM_CODES for code in documented_cpts)

    if not procedure_present:
        return False

    if status_upper in {"SUPPORTED", "REVIEW", "NOT_SUPPORTED", "UNSUPPORTED"}:
        return True

    return False


def get_missing_procedure_cpts(
    documented_cpts: List[str],
    recommended_cpts: List[str],
) -> List[str]:
    documented = set(documented_cpts)
    recommended = set(recommended_cpts)

    missing = []

    for code in sorted(recommended - documented):
        if code in EM_CODES:
            continue
        missing.append(code)

    return missing


def classify_documentation_risk(row: Dict[str, Any]) -> str:
    risk = str(row.get("encounter_risk") or row.get("documentation_risk") or "").upper()

    if risk in {"HIGH", "MODERATE", "LOW-MODERATE", "LOW", "MINIMAL", "NONE"}:
        return risk

    opportunities = row.get("documentation_opportunities") or []

    if len(opportunities) >= 8:
        return "MODERATE"

    if len(opportunities) >= 1:
        return "LOW"

    return "NONE"


def build_revenue_opportunities(
    missing_em: bool,
    missing_em_cpt: Optional[str],
    missing_procedure_cpts: List[str],
    undercoded_em: bool,
    overcoded_em: bool,
    modifier_25_opportunity: bool,
    recommended_em: Optional[str],
) -> List[Dict[str, str]]:
    opportunities: List[Dict[str, str]] = []

    if missing_em and missing_em_cpt:
        opportunities.append({
            "type": "missing_em",
            "cpt": missing_em_cpt,
            "reason": "Recommended E/M exists but no documented E/M CPT was found in structured audit output.",
        })

    for cpt in missing_procedure_cpts:
        opportunities.append({
            "type": "missing_procedure_cpt",
            "cpt": cpt,
            "reason": "Recommended procedure/service CPT was not found in documented CPT list.",
        })

    if undercoded_em and recommended_em:
        opportunities.append({
            "type": "undercoded_em",
            "cpt": recommended_em,
            "reason": "Recommended E/M is higher than documented E/M.",
        })

    if overcoded_em and recommended_em:
        opportunities.append({
            "type": "overcoded_em_review",
            "cpt": recommended_em,
            "reason": "Recommended E/M is lower than documented E/M; review for compliance before claim correction.",
        })

    if modifier_25_opportunity:
        opportunities.append({
            "type": "modifier_25",
            "cpt": "Modifier 25",
            "reason": "Procedure CPT and E/M relationship requires Modifier 25 review/support confirmation.",
        })

    return opportunities


def build_finding_from_provider_row(row: Dict[str, Any], source_file: Path) -> Dict[str, Any]:
    patient_name = str(row.get("patient") or row.get("patient_name") or "Unknown patient").strip()
    encounter_id = str(row.get("encounter_id") or "unknown_encounter").strip()

    documented_cpts = normalize_code_list(
        row.get("detected_cpts")
        or row.get("documented_cpts")
        or row.get("billed_cpts")
    )

    recommended_cpts = normalize_code_list(row.get("recommended_cpts"))

    documented_em = get_documented_em(documented_cpts)
    recommended_em = get_recommended_em(row, recommended_cpts)

    mdm = str(row.get("mdm_level") or row.get("mdm") or row.get("mdm_overall") or "").upper() or None
    modifier_25_status = str(row.get("modifier_25_status") or row.get("modifier_25") or "").upper()

    em_comparison = compare_em(documented_em, recommended_em)

    missing_em = em_comparison == "MISSING_EM"
    undercoded_em = em_comparison == "UNDERCODED_EM"
    overcoded_em = em_comparison == "OVERCODED_EM_REVIEW"

    missing_em_cpt = recommended_em if missing_em else None

    missing_procedure_cpts = get_missing_procedure_cpts(
        documented_cpts=documented_cpts,
        recommended_cpts=recommended_cpts,
    )

    modifier_25_opportunity = is_modifier_25_review(
        status=modifier_25_status,
        documented_cpts=documented_cpts,
    )

    documentation_risk = classify_documentation_risk(row)

    revenue_opportunities = build_revenue_opportunities(
        missing_em=missing_em,
        missing_em_cpt=missing_em_cpt,
        missing_procedure_cpts=missing_procedure_cpts,
        undercoded_em=undercoded_em,
        overcoded_em=overcoded_em,
        modifier_25_opportunity=modifier_25_opportunity,
        recommended_em=recommended_em,
    )

    return {
        "encounter_id": encounter_id,
        "patient_name": patient_name,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source_type": "provider_action_summary",
        "source_file": str(source_file.relative_to(PROJECT_ROOT)),
        "documented_em": documented_em,
        "recommended_em": recommended_em,
        "em_comparison": em_comparison,
        "mdm": mdm,
        "modifier_25_status": modifier_25_status,
        "documented_cpts": documented_cpts,
        "recommended_cpts": recommended_cpts,
        "missing_em": missing_em,
        "missing_em_cpt": missing_em_cpt,
        "missing_procedure_cpts": missing_procedure_cpts,
        "missing_cpts": missing_procedure_cpts,
        "undercoded_em": undercoded_em,
        "overcoded_em": overcoded_em,
        "modifier_25_opportunity": modifier_25_opportunity,
        "documentation_risk": documentation_risk,
        "documentation_opportunities": row.get("documentation_opportunities") or [],
        "revenue_opportunities": revenue_opportunities,
        "guardrail": (
            "This extractor uses structured local audit outputs only. PubMed/literature evidence is not used "
            "to determine CPT, ICD, E/M, modifier, or billing decisions."
        ),
    }


def latest_provider_summary_json() -> Optional[Path]:
    if not PROVIDER_SUMMARY_DIR.exists():
        return None

    matches = sorted(
        PROVIDER_SUMMARY_DIR.rglob("provider_action_summary.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    return matches[0] if matches else None


def load_provider_rows() -> tuple[List[Dict[str, Any]], Optional[Path]]:
    path = latest_provider_summary_json()

    if not path:
        return [], None

    data = read_json(path)
    rows = data.get("provider_rows", [])

    if not isinstance(rows, list):
        return [], path

    return [row for row in rows if isinstance(row, dict)], path


def fallback_manifest_findings() -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []

    if not MANIFEST_DIR.exists():
        return findings

    for path in sorted(MANIFEST_DIR.glob("*_manifest.json")):
        data = read_json(path)
        if not data:
            continue

        note_name = str(data.get("note_name") or path.name.replace("_manifest.json", "")).strip()

        documented_cpts = normalize_code_list(data.get("documented_cpts"))
        recommended_cpts = normalize_code_list(data.get("recommended_cpts"))

        documented_em = get_documented_em(documented_cpts)
        recommended_em = get_recommended_em(data, recommended_cpts)

        em_comparison = compare_em(documented_em, recommended_em)

        missing_em = em_comparison == "MISSING_EM"
        undercoded_em = em_comparison == "UNDERCODED_EM"
        overcoded_em = em_comparison == "OVERCODED_EM_REVIEW"

        missing_em_cpt = recommended_em if missing_em else None
        missing_procedure_cpts = get_missing_procedure_cpts(documented_cpts, recommended_cpts)

        modifier_25_status = str(data.get("modifier_25") or "").upper()
        modifier_25_opportunity = is_modifier_25_review(modifier_25_status, documented_cpts)

        revenue_opportunities = build_revenue_opportunities(
            missing_em=missing_em,
            missing_em_cpt=missing_em_cpt,
            missing_procedure_cpts=missing_procedure_cpts,
            undercoded_em=undercoded_em,
            overcoded_em=overcoded_em,
            modifier_25_opportunity=modifier_25_opportunity,
            recommended_em=recommended_em,
        )

        findings.append({
            "encounter_id": note_name,
            "patient_name": "Unknown patient",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "source_type": "manifest_fallback",
            "source_file": str(path.relative_to(PROJECT_ROOT)),
            "documented_em": documented_em,
            "recommended_em": recommended_em,
            "em_comparison": em_comparison,
            "mdm": data.get("mdm_overall"),
            "modifier_25_status": modifier_25_status,
            "documented_cpts": documented_cpts,
            "recommended_cpts": recommended_cpts,
            "missing_em": missing_em,
            "missing_em_cpt": missing_em_cpt,
            "missing_procedure_cpts": missing_procedure_cpts,
            "missing_cpts": missing_procedure_cpts,
            "undercoded_em": undercoded_em,
            "overcoded_em": overcoded_em,
            "modifier_25_opportunity": modifier_25_opportunity,
            "documentation_risk": "UNKNOWN",
            "documentation_opportunities": [],
            "revenue_opportunities": revenue_opportunities,
            "guardrail": (
                "This extractor uses structured local audit outputs only. PubMed/literature evidence is not used "
                "to determine CPT, ICD, E/M, modifier, or billing decisions."
            ),
        })

    return findings


def build_summary(findings: List[Dict[str, Any]]) -> Dict[str, Any]:
    revenue_type_counts = Counter()
    missing_procedure_cpt_counts = Counter()
    missing_em_cpt_counts = Counter()
    recommended_em_counts = Counter()
    documented_em_counts = Counter()
    em_comparison_counts = Counter()
    documentation_risk_counts = Counter()

    for finding in findings:
        if finding.get("recommended_em"):
            recommended_em_counts[finding["recommended_em"]] += 1

        if finding.get("documented_em"):
            documented_em_counts[finding["documented_em"]] += 1

        if finding.get("em_comparison"):
            em_comparison_counts[finding["em_comparison"]] += 1

        if finding.get("documentation_risk"):
            documentation_risk_counts[finding["documentation_risk"]] += 1

        if finding.get("missing_em_cpt"):
            missing_em_cpt_counts[finding["missing_em_cpt"]] += 1

        for cpt in finding.get("missing_procedure_cpts", []):
            missing_procedure_cpt_counts[cpt] += 1

        for opp in finding.get("revenue_opportunities", []):
            revenue_type_counts[opp.get("type", "unknown")] += 1

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_encounters": len(findings),
        "undercoded_em_count": sum(1 for f in findings if f.get("undercoded_em")),
        "overcoded_em_count": sum(1 for f in findings if f.get("overcoded_em")),
        "missing_em_count": sum(1 for f in findings if f.get("missing_em")),
        "modifier_25_opportunity_count": sum(1 for f in findings if f.get("modifier_25_opportunity")),
        "encounters_with_missing_procedure_cpts": sum(
            1 for f in findings if f.get("missing_procedure_cpts")
        ),
        "encounters_with_revenue_opportunities": sum(
            1 for f in findings if f.get("revenue_opportunities")
        ),
        "documentation_risk_counts": dict(documentation_risk_counts),
        "documented_em_counts": dict(documented_em_counts),
        "recommended_em_counts": dict(recommended_em_counts),
        "em_comparison_counts": dict(em_comparison_counts),
        "missing_em_cpt_counts": dict(missing_em_cpt_counts),
        "missing_procedure_cpt_counts": dict(missing_procedure_cpt_counts),
        "revenue_opportunity_type_counts": dict(revenue_type_counts),
        "encounters": [
            {
                "encounter_id": f.get("encounter_id"),
                "patient_name": f.get("patient_name"),
                "documented_em": f.get("documented_em"),
                "recommended_em": f.get("recommended_em"),
                "em_comparison": f.get("em_comparison"),
                "mdm": f.get("mdm"),
                "missing_em": f.get("missing_em"),
                "missing_em_cpt": f.get("missing_em_cpt"),
                "undercoded_em": f.get("undercoded_em"),
                "overcoded_em": f.get("overcoded_em"),
                "modifier_25_opportunity": f.get("modifier_25_opportunity"),
                "missing_procedure_cpts": f.get("missing_procedure_cpts", []),
                "documentation_risk": f.get("documentation_risk"),
                "revenue_opportunity_count": len(f.get("revenue_opportunities", [])),
            }
            for f in findings
        ],
        "guardrail": (
            "This extractor uses structured local audit outputs only. PubMed/literature evidence is not used "
            "to determine CPT, ICD, E/M, modifier, or billing decisions."
        ),
    }


def print_console_summary(summary: Dict[str, Any], source_path: Optional[Path]) -> None:
    print()
    print("Audit Findings Extractor")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Output Dir:    {AUDIT_FINDINGS_DIR}")

    if source_path:
        print(f"Primary Source: {source_path}")
    else:
        print("Primary Source: manifest fallback")

    print()
    print("Summary")
    print("-" * 100)
    print(f"Total encounters:                       {summary['total_encounters']}")
    print(f"Undercoded E/M:                         {summary['undercoded_em_count']}")
    print(f"Overcoded E/M:                          {summary['overcoded_em_count']}")
    print(f"Missing E/M:                            {summary['missing_em_count']}")
    print(f"Modifier 25 opportunities:              {summary['modifier_25_opportunity_count']}")
    print(f"Encounters with missing procedure CPTs: {summary['encounters_with_missing_procedure_cpts']}")
    print(f"Encounters with revenue opportunity:    {summary['encounters_with_revenue_opportunities']}")
    print()
    print("E/M Comparison Counts")
    print("-" * 100)
    for key, value in summary["em_comparison_counts"].items():
        print(f"{key:<25} {value}")

    print()
    print("Revenue Opportunity Type Counts")
    print("-" * 100)
    for opp_type, count in summary["revenue_opportunity_type_counts"].items():
        print(f"{opp_type:<30} {count}")

    print()
    print("Saved:")
    print(f"  {AUDIT_FINDINGS_DIR / 'audit_findings_summary.json'}")


def main() -> None:
    AUDIT_FINDINGS_DIR.mkdir(parents=True, exist_ok=True)

    provider_rows, source_path = load_provider_rows()

    if provider_rows:
        findings = [
            build_finding_from_provider_row(row, source_path)
            for row in provider_rows
        ]
    else:
        findings = fallback_manifest_findings()

    if not findings:
        print()
        print("Audit Findings Extractor")
        print("=" * 100)
        print("No provider summary rows or manifest files found.")
        print()
        print("Checked:")
        print(f"  {PROVIDER_SUMMARY_DIR}")
        print(f"  {MANIFEST_DIR}")
        return

    for finding in findings:
        encounter_id = finding.get("encounter_id") or "unknown_encounter"
        output_path = AUDIT_FINDINGS_DIR / f"{encounter_id}_audit_findings.json"
        write_json(output_path, finding)

    summary = build_summary(findings)
    write_json(AUDIT_FINDINGS_DIR / "audit_findings_summary.json", summary)

    print_console_summary(summary, source_path)


if __name__ == "__main__":
    main()