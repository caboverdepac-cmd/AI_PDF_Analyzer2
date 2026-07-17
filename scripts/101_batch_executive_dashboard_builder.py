#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
101_batch_executive_dashboard_builder.py

Builds a batch executive dashboard from:
    output/batch_audit_runs/<run_id>/batch_audit_manifest.json

Outputs:
    output/batch_dashboards/<run_id>/
        batch_executive_dashboard.json
        batch_executive_dashboard.txt
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"
BATCH_DASHBOARD_ROOT = OUTPUT_DIR / "batch_dashboards"


def read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8", errors="ignore"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def safe_get(data: Dict[str, Any], key: str, default: Any = "") -> Any:
    value = data.get(key, default)
    return default if value is None else value


def build_dashboard(manifest: Dict[str, Any], manifest_path: Path) -> Dict[str, Any]:
    run_id = safe_get(manifest, "run_id", manifest_path.parent.name)
    encounters: List[Dict[str, Any]] = manifest.get("encounters", []) or []

    total = len(encounters)
    audited = int(manifest.get("audited_count", 0) or 0)
    excluded = int(manifest.get("excluded_count", 0) or 0)
    passed = int(manifest.get("passed", 0) or 0)
    failed = int(manifest.get("failed", 0) or 0)

    rows = []
    for enc in encounters:
        pipeline_result = enc.get("pipeline_result", {}) or {}
        outputs = enc.get("outputs", {}) or {}

        rows.append({
            "encounter_id": safe_get(enc, "encounter_id"),
            "note_id": safe_get(enc, "note_id"),
            "patient_name": safe_get(enc, "patient_name", "Unknown"),
            "dob": safe_get(enc, "dob", "unknown_dob"),
            "dos": safe_get(enc, "dos", "unknown_dos"),
            "page_count": safe_get(enc, "page_count", 0),
            "excluded_from_audit": bool(enc.get("excluded_from_audit", False)),
            "exclusion_reason": safe_get(enc, "exclusion_reason"),
            "success": bool(enc.get("success", False)),
            "pipeline_success": bool(pipeline_result.get("success", False)),
            "defense_packet_txt": outputs.get("defense_packet_txt", ""),
            "defense_packet_pdf": outputs.get("defense_packet_pdf", ""),
            "audit_binder_txt": outputs.get("audit_binder_txt", ""),
            "audit_binder_pdf": outputs.get("audit_binder_pdf", ""),
            "manifest_json": outputs.get("manifest_json", ""),
            "executive_summary_json": outputs.get("executive_summary_json", ""),
        })

    dashboard = {
        "dashboard_type": "batch_executive_dashboard",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "run_id": run_id,
        "batch_id": safe_get(manifest, "batch_id"),
        "source_file": safe_get(manifest, "source_file"),
        "manifest_path": str(manifest_path),
        "summary": {
            "total_encounters": total,
            "audited_count": audited,
            "excluded_count": excluded,
            "passed": passed,
            "failed": failed,
            "pass_rate_percent": round((passed / audited) * 100, 2) if audited else 0.0,
        },
        "encounters": rows,
    }

    return dashboard


def write_text_dashboard(path: Path, dashboard: Dict[str, Any]) -> None:
    summary = dashboard["summary"]
    lines = []

    lines.append("BATCH EXECUTIVE DASHBOARD")
    lines.append("=" * 100)
    lines.append(f"Generated: {dashboard.get('generated_at', '')}")
    lines.append(f"Run ID:    {dashboard.get('run_id', '')}")
    lines.append(f"Batch ID:  {dashboard.get('batch_id', '')}")
    lines.append(f"Source:    {dashboard.get('source_file', '')}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Total Encounters: {summary.get('total_encounters', 0)}")
    lines.append(f"Audited:          {summary.get('audited_count', 0)}")
    lines.append(f"Excluded:         {summary.get('excluded_count', 0)}")
    lines.append(f"Passed:           {summary.get('passed', 0)}")
    lines.append(f"Failed:           {summary.get('failed', 0)}")
    lines.append(f"Pass Rate:        {summary.get('pass_rate_percent', 0.0)}%")
    lines.append("")
    lines.append("Encounter Results")
    lines.append("-" * 100)

    for row in dashboard.get("encounters", []):
        status = "PASS" if row.get("success") else "FAIL"
        if row.get("excluded_from_audit"):
            status = "EXCLUDED"

        lines.append(
            f"{status} | {row.get('encounter_id', '')} | "
            f"{row.get('patient_name', 'Unknown')} | DOS {row.get('dos', '')} | "
            f"Note ID {row.get('note_id', '')}"
        )

    lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    print()
    print("Batch Executive Dashboard Builder")
    print("=" * 100)

    if len(sys.argv) < 2:
        print("Usage:")
        print('  python scripts\\101_batch_executive_dashboard_builder.py "output\\batch_audit_runs\\<run_id>\\batch_audit_manifest.json"')
        sys.exit(1)

    manifest_path = Path(sys.argv[1])
    if not manifest_path.is_absolute():
        manifest_path = PROJECT_ROOT / manifest_path

    if not manifest_path.exists():
        print(f"ERROR: Manifest not found: {manifest_path}")
        sys.exit(1)

    manifest = read_json(manifest_path)
    dashboard = build_dashboard(manifest, manifest_path)

    run_id = dashboard["run_id"]
    output_dir = BATCH_DASHBOARD_ROOT / run_id
    json_path = output_dir / "batch_executive_dashboard.json"
    txt_path = output_dir / "batch_executive_dashboard.txt"

    write_json(json_path, dashboard)
    write_text_dashboard(txt_path, dashboard)

    print("PASS: Batch executive dashboard generated.")
    print(f"Run ID: {run_id}")
    print(f"JSON:   {json_path}")
    print(f"TXT:    {txt_path}")


if __name__ == "__main__":
    main()